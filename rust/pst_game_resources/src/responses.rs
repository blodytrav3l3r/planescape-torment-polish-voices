use std::collections::BTreeSet;
use std::path::Path;

use crate::biff;
use crate::error::{ascii_name, checked_range, fail, u32_at, Result};
use crate::key;

const CRE_TYPE: u16 = 1009;
const DLG_TYPE: u16 = 1011;

pub fn json(root: &Path) -> Result<String> {
    let (archives, resources) = key::indexed_resources(root)?;
    let mut creatures = Vec::new();
    let mut dialogues = Vec::new();
    for (resource_type, archive_list) in [(CRE_TYPE, &mut creatures), (DLG_TYPE, &mut dialogues)] {
        let expected_archive = if resource_type == CRE_TYPE {
            "data/crefiles.bif"
        } else {
            "data/dlgfiles.bif"
        };
        let mut processed_archives = BTreeSet::new();
        for archive_index in 0..archives.len() {
            let archive_name = archives[archive_index]
                .trim_end_matches('\0')
                .replace('\\', "/")
                .to_ascii_lowercase();
            if archive_name != expected_archive || !processed_archives.insert(archive_name) {
                continue;
            }
            if !resources.iter().any(|(_, kind, locator)| {
                *kind == resource_type && (locator >> 20) as usize == archive_index
            }) {
                continue;
            }
            archive_list.extend(biff::named_resources_from_index(
                root,
                &archives[archive_index],
                resource_type,
                &archives,
                &resources,
            )?);
        }
    }

    let mut state_refs = BTreeSet::new();
    for (_, data) in &dialogues {
        if data.len() < 56 || &data[..8] != b"DLG V1.0" {
            continue;
        }
        let count = u32_at(data, 8, "liczba stanów DLG")? as usize;
        let offset = u32_at(data, 12, "offset stanów DLG")? as usize;
        checked_range(
            data,
            offset,
            count
                .checked_mul(16)
                .ok_or_else(|| fail("Za dużo stanów DLG."))?,
            "tabela stanów DLG",
        )?;
        for state in 0..count {
            let reference = u32_at(data, offset + state * 16, "StrRef stanu DLG")?;
            if reference != u32::MAX {
                state_refs.insert(reference);
            }
        }
    }

    let mut output = String::from("{\"cre\":[");
    for (index, (name, data)) in creatures.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push('[');
        push_string(name, &mut output);
        output.push(',');
        if data.len() < 0x2d4 || &data[..8] != b"CRE V1.0" {
            output.push_str("null,[]]");
            continue;
        }
        output.push_str(&u32_at(data, 8, "StrRef nazwy CRE")?.to_string());
        output.push(',');
        output.push('[');
        for slot in 0..100 {
            if slot > 0 {
                output.push(',');
            }
            output.push_str(&u32_at(data, 0xa4 + slot * 4, "StrRef głosu CRE")?.to_string());
        }
        output.push_str("]]");
    }
    output.push_str("],\"state_refs\":[");
    for (index, reference) in state_refs.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push_str(&reference.to_string());
    }
    output.push_str("],\"choices\":[");
    let mut first_choice = true;
    for (name, data) in dialogues {
        if data.len() < 56 || &data[..8] != b"DLG V1.0" || name == "DTEST" || name == "ROBTEST" {
            continue;
        }
        let state_count = u32_at(&data, 8, "liczba stanów DLG")? as usize;
        let state_offset = u32_at(&data, 12, "offset stanów DLG")? as usize;
        let transition_count = u32_at(&data, 16, "liczba przejść DLG")? as usize;
        let transition_offset = u32_at(&data, 20, "offset przejść DLG")? as usize;
        let trigger_offset = u32_at(&data, 32, "offset warunków DLG")? as usize;
        let trigger_count = u32_at(&data, 36, "liczba warunków DLG")? as usize;
        checked_range(
            &data,
            state_offset,
            state_count
                .checked_mul(16)
                .ok_or_else(|| fail("Za dużo stanów DLG."))?,
            "tabela stanów DLG",
        )?;
        checked_range(
            &data,
            transition_offset,
            transition_count
                .checked_mul(32)
                .ok_or_else(|| fail("Za dużo przejść DLG."))?,
            "tabela przejść DLG",
        )?;
        checked_range(
            &data,
            trigger_offset,
            trigger_count
                .checked_mul(8)
                .ok_or_else(|| fail("Za dużo warunków DLG."))?,
            "tabela warunków DLG",
        )?;
        for state in 0..state_count {
            let state_entry = state_offset + state * 16;
            let first_transition =
                u32_at(&data, state_entry + 4, "pierwsze przejście DLG")? as usize;
            let state_transitions =
                u32_at(&data, state_entry + 8, "liczba przejść stanu DLG")? as usize;
            let end = first_transition
                .checked_add(state_transitions)
                .ok_or_else(|| fail("Przepełnienie przejść DLG."))?;
            if end > transition_count {
                continue;
            }
            for transition in first_transition..end {
                let entry = transition_offset + transition * 32;
                let flags = u32_at(&data, entry, "flagi przejścia DLG")?;
                if flags & 1 == 0 {
                    continue;
                }
                let strref = u32_at(&data, entry + 4, "StrRef przejścia DLG")?;
                let actor_ref = u32_at(&data, entry + 8, "StrRef aktora DLG")?;
                let condition_index = u32_at(&data, entry + 12, "warunek przejścia DLG")? as usize;
                let (condition_start, condition_size) =
                    if flags & 2 != 0 && condition_index < trigger_count {
                        let trigger = trigger_offset + condition_index * 8;
                        (
                            u32_at(&data, trigger, "offset tekstu warunku DLG")? as usize,
                            u32_at(&data, trigger + 4, "rozmiar tekstu warunku DLG")? as usize,
                        )
                    } else {
                        (0, 0)
                    };
                if condition_start
                    .checked_add(condition_size)
                    .is_none_or(|end| end > data.len())
                {
                    return Err(fail("Nieprawidłowy warunek odpowiedzi DLG."));
                }
                let target = ascii_name(&data[entry + 20..entry + 28], "cel przejścia DLG")?;
                let target_state = u32_at(&data, entry + 28, "stan docelowy DLG")?;
                if !first_choice {
                    output.push(',');
                }
                first_choice = false;
                output.push('[');
                push_string(&name, &mut output);
                output.push_str(&format!(",{state},{transition},{strref},{actor_ref},\""));
                for byte in &data[condition_start..condition_start + condition_size] {
                    output.push_str(&format!("{byte:02x}"));
                }
                output.push_str("\",");
                push_string(&target, &mut output);
                output.push_str(&format!(",{target_state}]"));
            }
        }
    }
    output.push_str("]}");
    Ok(output)
}

fn push_string(value: &str, output: &mut String) {
    output.push('"');
    for character in value.chars() {
        match character {
            '"' => output.push_str("\\\""),
            '\\' => output.push_str("\\\\"),
            character if character <= '\u{1f}' => {
                output.push_str(&format!("\\u{:04x}", character as u32))
            }
            character => output.push(character),
        }
    }
    output.push('"');
}
