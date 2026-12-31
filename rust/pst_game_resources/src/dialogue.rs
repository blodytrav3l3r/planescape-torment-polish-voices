use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use crate::error::{checked_range, fail, u32_at, Result};
use crate::key;

const DLG_RESOURCE_TYPE: u16 = 0x03f3;
const NO_STRING: u32 = u32::MAX;

pub fn json(root: &Path) -> Result<String> {
    let (archives, resources_by_archive) = key::dialogue_resources(root)?;
    let mut references: BTreeMap<u32, BTreeSet<String>> = BTreeMap::new();
    for (archive_index, resources) in resources_by_archive {
        let archive_name = archives
            .get(archive_index)
            .ok_or_else(|| fail("Nieprawidłowy indeks archiwum w chitin.key."))?;
        let archive_path = key::resolve_archive_path(root, archive_name)?;
        let data = fs::read(&archive_path)
            .map_err(|error| fail(format!("{}: {error}", archive_path.display())))?;
        read_archive_dialogues(
            &data,
            &archive_path.display().to_string(),
            &resources,
            &mut references,
        )?;
    }
    Ok(references_json(&references))
}

fn read_archive_dialogues(
    archive: &[u8],
    archive_name: &str,
    resources: &[(String, usize)],
    references: &mut BTreeMap<u32, BTreeSet<String>>,
) -> Result<()> {
    if archive.len() < 20 || &archive[..8] != b"BIFFV1  " {
        return Err(fail(format!(
            "Nieobsługiwany lub uszkodzony plik BIFF: {archive_name}"
        )));
    }
    let file_count = u32_at(archive, 8, "liczba zasobów BIFF")? as usize;
    let entries_offset = u32_at(archive, 16, "offset tabeli BIFF")? as usize;
    let entry_bytes = file_count
        .checked_mul(16)
        .ok_or_else(|| fail("Za dużo zasobów BIFF."))?;
    checked_range(archive, entries_offset, entry_bytes, "tabela zasobów BIFF")?;

    let mut entries = BTreeMap::new();
    for entry_index in 0..file_count {
        let entry = entries_offset + entry_index * 16;
        let locator = u32_at(archive, entry, "lokator zasobu BIFF")?;
        let offset = u32_at(archive, entry + 4, "offset zasobu BIFF")? as usize;
        let size = u32_at(archive, entry + 8, "rozmiar zasobu BIFF")? as usize;
        let kind = u16::from_le_bytes([archive[entry + 12], archive[entry + 13]]);
        if kind == DLG_RESOURCE_TYPE {
            entries.insert(locator & 0x3fff, (offset, size));
        }
    }

    for (resref, resource_index) in resources {
        let Some((offset, size)) = entries.get(&(*resource_index as u32)).copied() else {
            continue;
        };
        let end = offset.checked_add(size).ok_or_else(|| {
            fail(format!(
                "Przepełnienie offsetu DLG: {archive_name}/{resref}"
            ))
        })?;
        if end > archive.len() {
            return Err(fail(format!("Niepełny zasób DLG: {archive_name}/{resref}")));
        }
        let dlg = &archive[offset..end];
        if dlg.len() < 8 || &dlg[..8] != b"DLG V1.0" {
            continue;
        }
        if dlg.len() < 16 {
            return Err(fail(format!(
                "Niepełny nagłówek DLG: {archive_name}/{resref}"
            )));
        }
        let state_count = u32_at(dlg, 8, "liczba stanów DLG")? as usize;
        let state_offset = u32_at(dlg, 12, "offset stanów DLG")? as usize;
        let state_bytes = state_count
            .checked_mul(16)
            .ok_or_else(|| fail(format!("Za dużo stanów DLG: {archive_name}/{resref}")))?;
        checked_range(
            dlg,
            state_offset,
            state_bytes,
            &format!("tabela stanów DLG: {archive_name}/{resref}"),
        )?;
        for state_index in 0..state_count {
            let strref = u32_at(dlg, state_offset + state_index * 16, "StrRef stanu DLG")?;
            if strref != NO_STRING {
                references.entry(strref).or_default().insert(resref.clone());
            }
        }
    }
    Ok(())
}

fn references_json(references: &BTreeMap<u32, BTreeSet<String>>) -> String {
    let mut output = String::from("{");
    for (index, (strref, resrefs)) in references.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push('"');
        output.push_str(&strref.to_string());
        output.push_str("\":[");
        for (resref_index, resref) in resrefs.iter().enumerate() {
            if resref_index > 0 {
                output.push(',');
            }
            push_json_string(resref, &mut output);
        }
        output.push(']');
    }
    output.push('}');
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
