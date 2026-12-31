use std::collections::BTreeSet;
use std::fs;
use std::path::Path;

use crate::biff;
use crate::error::{ascii_name, fail, u16_at, u32_at, Result};
use crate::key;

const CRE_TYPE: u16 = 1009;

pub fn json(root: &Path) -> Result<String> {
    let voices: BTreeSet<String> = key::voice_resources(root)?.into_keys().collect();
    let path = root.join("lang/pl_PL/dialog.tlk");
    let talk = fs::read(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    if talk.len() < 18 || &talk[..8] != b"TLK V1  " {
        return Err(fail("Nieprawidłowy polski dialog.tlk."));
    }
    let count = u32_at(&talk, 10, "liczba wpisów TLK")? as usize;
    let mut samples = Vec::new();
    for (name, data) in biff::named_resources(root, "data/crefiles.bif", CRE_TYPE)? {
        if name != "CHARBASE" || data.len() < 0x2d4 || &data[..8] != b"CRE V1.0" {
            continue;
        }
        for slot in 0..100 {
            let strref = u32_at(&data, 0xa4 + slot * 4, "slot głosu CRE")? as usize;
            if strref == 0 || strref >= count {
                continue;
            }
            let entry = 18 + strref * 26;
            if u16_at(&talk, entry, "flagi TLK")? & 2 == 0 {
                continue;
            }
            let resref =
                ascii_name(&talk[entry + 2..entry + 10], "ResRef TLK")?.to_ascii_uppercase();
            if voices.contains(&resref) {
                samples.push((resref, slot, strref));
            }
        }
        break;
    }
    Ok(samples_json(&samples))
}

fn samples_json(samples: &[(String, usize, usize)]) -> String {
    let mut output = String::from("[");
    for (index, (resref, slot, strref)) in samples.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push('[');
        push_json_string(resref, &mut output);
        output.push(',');
        output.push_str(&slot.to_string());
        output.push(',');
        output.push_str(&strref.to_string());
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
