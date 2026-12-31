use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::path::Path;

use crate::error::{ascii_name, checked_range, fail, u16_at, u32_at, Result};
use crate::{biff, key};

const CRE_TYPE: u16 = 1009;
const DLG_TYPE: u16 = 1011;

pub fn json(root: &Path) -> Result<String> {
    let (archives, key_resources) = key::indexed_resources(root)?;
    let voices: BTreeSet<String> = key::voice_resource_names(&archives, &key_resources)?
        .into_keys()
        .collect();
    let talk_path = root.join("lang/pl_PL/dialog.tlk");
    let talk =
        fs::read(&talk_path).map_err(|error| fail(format!("{}: {error}", talk_path.display())))?;
    let (string_count, text_base) = talk_header(&talk, "polski dialog.tlk")?;
    let sounds = sound_slots(&talk, string_count, &voices)?;
    let mut links = BTreeSet::new();
    let mut dialogue_actors: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();

    let cre_resources = biff::named_resources_from_index(
        root,
        "data/crefiles.bif",
        CRE_TYPE,
        &archives,
        &key_resources,
    )?;
    for (_name, data) in cre_resources {
        if data.len() < 0x2d4 || &data[..8] != b"CRE V1.0" {
            continue;
        }
        let strref = u32_at(&data, 8, "CRE actor StrRef")? as usize;
        if strref >= string_count {
            continue;
        }
        let entry = 18 + strref * 26;
        let relative_offset = u32_at(&talk, entry + 18, "offset nazwy CRE w TLK")? as usize;
        let length = u32_at(&talk, entry + 22, "długość nazwy CRE w TLK")? as usize;
        let Some(start) = text_base.checked_add(relative_offset) else {
            continue;
        };
        let Some(end) = start.checked_add(length) else {
            continue;
        };
        if end > talk.len() {
            continue;
        }
        let actor = std::str::from_utf8(&talk[start..end])
            .map_err(|error| fail(format!("Nieprawidłowa nazwa postaci w TLK: {error}")))?
            .trim()
            .to_owned();
        if actor.is_empty() {
            continue;
        }
        let dialogue = ascii_name(&data[0x2cc..0x2d4], "ResRef dialogu CRE")?.to_ascii_uppercase();
        dialogue_actors
            .entry(dialogue)
            .or_default()
            .insert(actor.clone());
        for slot in 0..100 {
            let sound = u32_at(&data, 0xa4 + slot * 4, "slot głosu CRE")?;
            if let Some(voice) = sounds.get(&sound) {
                links.insert((voice.clone(), actor.clone(), "cre".to_owned()));
            }
        }
    }

    let mut dialogue_sounds = restored_dialogue_sounds(root, &talk, string_count, &voices)?;
    dialogue_sounds.extend(sounds);
    let dlg_path = root.join("data/DLGFiles.bif");
    if dlg_path.is_file() {
        let dlg_resources = biff::named_resources_from_index(
            root,
            "data/DLGFiles.bif",
            DLG_TYPE,
            &archives,
            &key_resources,
        )?;
        for (name, data) in dlg_resources {
            let Some(actors) = dialogue_actors.get(&name) else {
                continue;
            };
            if data.len() < 16 || &data[..8] != b"DLG V1.0" {
                continue;
            }
            let state_count = u32_at(&data, 8, "liczba stanów DLG")? as usize;
            let state_offset = u32_at(&data, 12, "offset stanów DLG")? as usize;
            let state_bytes = state_count
                .checked_mul(16)
                .ok_or_else(|| fail(format!("Za dużo stanów DLG: {name}")))?;
            checked_range(
                &data,
                state_offset,
                state_bytes,
                &format!("tabela stanów DLG: {name}"),
            )?;
            for state in 0..state_count {
                let strref = u32_at(&data, state_offset + state * 16, "StrRef stanu DLG")?;
                if let Some(voice) = dialogue_sounds.get(&strref) {
                    for actor in actors {
                        links.insert((voice.clone(), actor.clone(), "dlg".to_owned()));
                    }
                }
            }
        }
    }
    Ok(links_json(&links))
}

fn talk_header(data: &[u8], label: &str) -> Result<(usize, usize)> {
    if data.len() < 18 || &data[..8] != b"TLK V1  " {
        return Err(fail(format!("Nieprawidłowy {label}.")));
    }
    let count = u32_at(data, 10, "liczba wpisów TLK")? as usize;
    let base = u32_at(data, 14, "offset tekstów TLK")? as usize;
    let table_size = count
        .checked_mul(26)
        .ok_or_else(|| fail("Za dużo wpisów TLK."))?;
    let table_end = 18usize
        .checked_add(table_size)
        .ok_or_else(|| fail("Przepełnienie tabeli TLK."))?;
    if table_end > data.len() || base < table_end || base > data.len() {
        return Err(fail(format!("Nieprawidłowa tabela {label}.")));
    }
    Ok((count, base))
}

fn tlk_resref(data: &[u8], entry: usize) -> Result<String> {
    Ok(ascii_name(&data[entry + 2..entry + 10], "ResRef TLK")?.to_ascii_uppercase())
}

fn sound_slots(
    data: &[u8],
    count: usize,
    voices: &BTreeSet<String>,
) -> Result<HashMap<u32, String>> {
    let mut sounds = HashMap::new();
    for index in 0..count {
        let entry = 18 + index * 26;
        if u16_at(data, entry, "flagi TLK")? & 2 == 0 {
            continue;
        }
        let resref = tlk_resref(data, entry)?;
        if voices.contains(&resref) {
            sounds.insert(index as u32, resref);
        }
    }
    Ok(sounds)
}

fn restored_dialogue_sounds(
    root: &Path,
    polish: &[u8],
    count: usize,
    voices: &BTreeSet<String>,
) -> Result<HashMap<u32, String>> {
    let path = root.join("lang/en_US/dialog.tlk");
    if !path.is_file() {
        return Ok(HashMap::new());
    }
    let source = fs::read(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    let Ok((source_count, _)) = talk_header(&source, "angielski dialog.tlk") else {
        return Ok(HashMap::new());
    };
    if source_count != count {
        return Ok(HashMap::new());
    }
    let mut restored = HashMap::new();
    for index in 0..count {
        let source_entry = 18 + index * 26;
        if u16_at(&source, source_entry, "flagi angielskiego TLK")? & 2 == 0 {
            continue;
        }
        let original = tlk_resref(&source, source_entry)?;
        if !voices.contains(&original)
            || u16_at(polish, source_entry, "flagi polskiego TLK")? & 2 == 0
        {
            continue;
        }
        let local = tlk_resref(polish, source_entry)?;
        let suffix = format!("{index:04}V");
        if local.len() >= suffix.len() + 2
            && local[..2].bytes().all(|byte| byte.is_ascii_uppercase())
            && local[2..] == suffix
            && !voices.contains(&local)
        {
            restored.insert(index as u32, original);
        }
    }
    Ok(restored)
}

fn links_json(links: &BTreeSet<(String, String, String)>) -> String {
    let mut output = String::from("[");
    for (index, (voice, actor, evidence)) in links.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push('[');
        push_json_string(voice, &mut output);
        output.push(',');
        push_json_string(actor, &mut output);
        output.push(',');
        push_json_string(evidence, &mut output);
        output.push(']');
    }
    output.push(']');
    output
}

fn push_json_string(value: &str, output: &mut String) {
    output.push('"');
    for character in value.chars() {
        match character {
            '"' => output.push_str("\\\""),
            '\\' => output.push_str("\\\\"),
            '\n' => output.push_str("\\n"),
            '\r' => output.push_str("\\r"),
            '\t' => output.push_str("\\t"),
            character if character <= '\u{1f}' => {
                output.push_str(&format!("\\u{:04x}", character as u32));
            }
            character => output.push(character),
        }
    }
    output.push('"');
}
