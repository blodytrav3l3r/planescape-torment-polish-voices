use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs::{self, File};
use std::io::{ErrorKind, Read, Seek, SeekFrom};
use std::path::Path;

use crate::error::{fail, u16_at, u32_at, Result};
use crate::key;

pub fn named_resources(
    root: &Path,
    archive_path: &str,
    resource_type: u16,
) -> Result<Vec<(String, Vec<u8>)>> {
    let (archives, resources) = key::indexed_resources(root)?;
    named_resources_from_index(root, archive_path, resource_type, &archives, &resources)
}

pub fn named_resources_from_index(
    root: &Path,
    archive_path: &str,
    resource_type: u16,
    archives: &[String],
    resources: &[(String, u16, u32)],
) -> Result<Vec<(String, Vec<u8>)>> {
    let expected_archive = normalize_archive_path(archive_path);
    let archive_indices: BTreeSet<usize> = archives
        .iter()
        .enumerate()
        .filter_map(|(index, name)| {
            (normalize_archive_path(name) == expected_archive).then_some(index)
        })
        .collect();
    let mut names = HashMap::new();
    for (name, kind, locator) in resources {
        if *kind == resource_type && archive_indices.contains(&((locator >> 20) as usize)) {
            names.insert((locator & 0x3fff) as usize, name.clone());
        }
    }

    let path = key::resolve_archive_path(root, archive_path)?;
    let archive = fs::read(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    if archive.len() < 20 || &archive[..8] != b"BIFFV1  " {
        return Err(fail(format!("Niepoprawne archiwum {}.", path.display())));
    }
    let count = u32_at(&archive, 8, "liczba zasobów BIFF")? as usize;
    let table_offset = u32_at(&archive, 16, "offset tabeli BIFF")? as usize;
    let table_bytes = count
        .checked_mul(16)
        .ok_or_else(|| fail("Za dużo zasobów BIFF."))?;
    crate::error::checked_range(&archive, table_offset, table_bytes, "tabela zasobów BIFF")?;
    let mut result = Vec::new();
    for index in 0..count {
        let entry = table_offset + index * 16;
        let locator = u32_at(&archive, entry, "lokator zasobu BIFF")?;
        let offset = u32_at(&archive, entry + 4, "offset zasobu BIFF")? as usize;
        let size = u32_at(&archive, entry + 8, "rozmiar zasobu BIFF")? as usize;
        let kind = u16_at(&archive, entry + 12, "typ zasobu BIFF")?;
        if kind != resource_type {
            continue;
        }
        let Some(name) = names.get(&((locator & 0x3fff) as usize)) else {
            continue;
        };
        let Some(end) = offset.checked_add(size) else {
            continue;
        };
        if end <= archive.len() {
            result.push((name.clone(), archive[offset..end].to_vec()));
        }
    }
    Ok(result)
}

fn normalize_archive_path(path: &str) -> String {
    path.trim_end_matches('\0')
        .replace('\\', "/")
        .to_ascii_lowercase()
}

pub fn durations_json(root: &Path) -> Result<String> {
    let resources = key::voice_resources(root)?;
    key::validate_voice_archive(root)?;
    let path = root.join("lang/pl_PL/data/voice.bif");
    let mut archive =
        File::open(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    let archive_length = archive
        .metadata()
        .map_err(|error| fail(format!("{}: {error}", path.display())))?
        .len();
    let mut header = [0u8; 20];
    archive
        .read_exact(&mut header)
        .map_err(|error| fail(format!("Nieprawidłowy nagłówek voice.bif: {error}")))?;
    if &header[..8] != b"BIFFV1  " {
        return Err(fail("Nieprawidłowe polskie archiwum voice.bif."));
    }
    let entry_count = u32_at(&header, 8, "liczba zasobów BIFF")? as usize;
    let table_offset = u32_at(&header, 16, "offset tabeli BIFF")? as u64;
    let table_length = (entry_count as u64)
        .checked_mul(16)
        .ok_or_else(|| fail("Za dużo zasobów BIFF."))?;
    let table_end = table_offset
        .checked_add(table_length)
        .ok_or_else(|| fail("Przepełnienie tabeli voice.bif."))?;
    if table_end > archive_length {
        return Err(fail("Niepełna tabela voice.bif."));
    }

    let mut durations = BTreeMap::new();
    for (name, index) in resources {
        if index >= entry_count {
            return Err(fail("Brak wpisu w archiwum voice.bif."));
        }
        let duration = read_duration(&mut archive, index, table_offset, archive_length)?;
        durations.insert(name, duration);
    }
    Ok(format_durations_json(&durations))
}

fn read_duration(
    archive: &mut File,
    index: usize,
    table_offset: u64,
    archive_length: u64,
) -> Result<f64> {
    let entry_offset = table_offset
        .checked_add((index as u64) * 16)
        .ok_or_else(|| fail("Przepełnienie offsetu zasobu BIFF."))?;
    archive
        .seek(SeekFrom::Start(entry_offset))
        .map_err(|error| fail(format!("Nie można odczytać tabeli voice.bif: {error}")))?;
    let mut entry = [0u8; 16];
    archive
        .read_exact(&mut entry)
        .map_err(|error| fail(format!("Niepełny wpis voice.bif: {error}")))?;
    let start = u32_at(&entry, 4, "offset audio BIFF")? as u64;
    let size = u32_at(&entry, 8, "rozmiar audio BIFF")? as usize;
    let kind = u16_at(&entry, 12, "typ audio BIFF")?;
    if start >= archive_length {
        return Ok(0.0);
    }
    archive
        .seek(SeekFrom::Start(start))
        .map_err(|error| fail(format!("Nie można odczytać nagłówka audio: {error}")))?;
    let mut clip = [0u8; 28];
    let complete_clip = match archive.read_exact(&mut clip) {
        Ok(()) => true,
        Err(error) if error.kind() == ErrorKind::UnexpectedEof => false,
        Err(error) => return Err(fail(format!("Nie można odczytać nagłówka audio: {error}"))),
    };
    if kind != 4 || size < 28 || !complete_clip || &clip[..8] != b"WAVCV1.0" {
        return Ok(0.0);
    }
    let pcm_size = u32_at(&clip, 8, "rozmiar PCM WAVC")?;
    let channels = u16_at(&clip, 20, "liczba kanałów WAVC")?;
    let bits = u16_at(&clip, 22, "głębia WAVC")?;
    let rate = u16_at(&clip, 24, "częstotliwość WAVC")?;
    if channels != 1 || bits != 16 || rate != 22050 {
        return Ok(0.0);
    }
    Ok(pcm_size as f64 / 44100.0)
}

fn format_durations_json(durations: &BTreeMap<String, f64>) -> String {
    let mut output = String::from("{");
    for (index, (name, seconds)) in durations.iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push('"');
        output.push_str(name);
        output.push_str("\":");
        output.push_str(&seconds.to_string());
    }
    output.push('}');
    output
}
