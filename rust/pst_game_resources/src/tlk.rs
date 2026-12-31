use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use crate::error::{ascii_name, fail, u16_at, u32_at, Result};

pub fn sound_index(path: &Path) -> Result<String> {
    let data = fs::read(path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    if data.len() < 18 || &data[..8] != b"TLK V1  " {
        return Err(fail(format!(
            "Nieprawidłowy plik dialog.tlk ({}).",
            path.display()
        )));
    }
    let count = u32_at(&data, 10, "liczba wpisów TLK")? as usize;
    let text_offset = u32_at(&data, 14, "offset tekstów TLK")? as usize;
    let table_end = 18usize
        .checked_add(
            count
                .checked_mul(26)
                .ok_or_else(|| fail("Za dużo wpisów TLK."))?,
        )
        .ok_or_else(|| fail("Przepełnienie tabeli TLK."))?;
    if table_end > data.len() || text_offset < table_end || text_offset > data.len() {
        return Err(fail(format!(
            "Nieprawidłowa tabela dialog.tlk ({}).",
            path.display()
        )));
    }

    let mut output = String::from("{\"count\":");
    output.push_str(&count.to_string());
    output.push_str(",\"links\":{");
    let mut first = true;
    for reference in 0..count {
        let entry = 18 + reference * 26;
        if u16_at(&data, entry, "flagi TLK")? & 2 == 0 {
            continue;
        }
        let name = &data[entry + 2..entry + 10];
        let end = name
            .iter()
            .position(|byte| *byte == 0)
            .unwrap_or(name.len());
        if end == 0 || !name[..end].iter().all(u8::is_ascii) {
            continue;
        }
        if !first {
            output.push(',');
        }
        first = false;
        output.push('"');
        output.push_str(&reference.to_string());
        output.push_str("\":\"");
        for byte in &name[..end] {
            let character = (*byte as char).to_ascii_uppercase();
            if character == '"' || character == '\\' {
                output.push('\\');
            }
            output.push(character);
        }
        output.push('"');
    }
    output.push_str("}}");
    Ok(output)
}

pub fn labels(root: &Path) -> Result<BTreeMap<String, String>> {
    let path = root.join("lang/pl_PL/dialog.tlk");
    let data = fs::read(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    if data.len() < 18 || &data[..8] != b"TLK V1  " {
        return Err(fail("Nieprawidłowy polski dialog.tlk."));
    }

    let string_count = u32_at(&data, 10, "liczba wpisów TLK")? as usize;
    let text_base = u32_at(&data, 14, "offset tekstów TLK")? as usize;
    let table_size = string_count
        .checked_mul(26)
        .ok_or_else(|| fail("Za dużo wpisów TLK."))?;
    let table_end = 18usize
        .checked_add(table_size)
        .ok_or_else(|| fail("Przepełnienie tabeli TLK."))?;
    if table_end > data.len() || text_base < table_end || text_base > data.len() {
        return Err(fail("Nieprawidłowa tabela dialog.tlk."));
    }

    let mut candidates = Vec::new();
    for index in 0..string_count {
        let entry = 18 + index * 26;
        if u16_at(&data, entry, "flagi TLK")? & 2 == 0 {
            continue;
        }
        let name = ascii_name(&data[entry + 2..entry + 10], "ResRef TLK")?.to_ascii_uppercase();
        let relative_offset = u32_at(&data, entry + 18, "offset tekstu TLK")? as usize;
        let length = u32_at(&data, entry + 22, "długość tekstu TLK")? as usize;
        if length == 0 {
            continue;
        }
        let Some(start) = text_base.checked_add(relative_offset) else {
            continue;
        };
        let Some(end) = start.checked_add(length) else {
            continue;
        };
        if end > data.len() {
            continue;
        }
        let text = std::str::from_utf8(&data[start..end])
            .map_err(|error| fail(format!("Nieprawidłowy tekst UTF-8 TLK: {error}")))?
            .trim()
            .to_owned();
        candidates.push((length, name, start, text));
    }

    candidates.sort_by(|left, right| (right.0, &right.1, right.2).cmp(&(left.0, &left.1, left.2)));
    let mut labels = BTreeMap::new();
    for (_, name, _, text) in candidates {
        labels.insert(name, text);
    }
    Ok(labels)
}
