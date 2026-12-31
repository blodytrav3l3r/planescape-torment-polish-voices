use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use crate::error::{ascii_name, checked_range, fail, u16_at, u32_at, Result};

const DLG_RESOURCE_TYPE: u16 = 0x03f3;
const VOICE_RESOURCE_TYPE: u16 = 4;

struct KeyData {
    archives: Vec<String>,
    resources: Vec<(String, u16, u32)>,
}

fn read_key(root: &Path) -> Result<KeyData> {
    let path = root.join("chitin.key");
    let data = fs::read(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    if data.len() < 24 || &data[..8] != b"KEY V1  " {
        return Err(fail("Nieprawidłowy plik chitin.key."));
    }

    let archive_count = u32_at(&data, 8, "liczba archiwów KEY")? as usize;
    let resource_count = u32_at(&data, 12, "liczba zasobów KEY")? as usize;
    let archive_offset = u32_at(&data, 16, "offset archiwów KEY")? as usize;
    let resource_offset = u32_at(&data, 20, "offset zasobów KEY")? as usize;
    checked_range(
        &data,
        archive_offset,
        archive_count
            .checked_mul(12)
            .ok_or_else(|| fail("Za dużo archiwów KEY."))?,
        "tabela archiwów KEY",
    )?;
    checked_range(
        &data,
        resource_offset,
        resource_count
            .checked_mul(14)
            .ok_or_else(|| fail("Za dużo zasobów KEY."))?,
        "tabela zasobów KEY",
    )?;

    let mut archives = Vec::with_capacity(archive_count);
    for index in 0..archive_count {
        let entry = archive_offset + index * 12;
        let name_offset = u32_at(&data, entry + 4, "offset nazwy BIFF")? as usize;
        let name_length = u16_at(&data, entry + 8, "długość nazwy BIFF")? as usize;
        checked_range(&data, name_offset, name_length, "nazwa BIFF")?;
        archives.push(ascii_name(
            &data[name_offset..name_offset + name_length],
            "archiwum BIFF",
        )?);
    }

    let mut resources = Vec::with_capacity(resource_count);
    for index in 0..resource_count {
        let entry = resource_offset + index * 14;
        let name = ascii_name(&data[entry..entry + 8], "ResRef KEY")?.to_ascii_uppercase();
        let kind = u16_at(&data, entry + 8, "typ zasobu KEY")?;
        let locator = u32_at(&data, entry + 10, "lokator zasobu KEY")?;
        resources.push((name, kind, locator));
    }
    Ok(KeyData {
        archives,
        resources,
    })
}

pub fn voice_resources(root: &Path) -> Result<BTreeMap<String, usize>> {
    let (archives, key_resources) = indexed_resources(root)?;
    voice_resource_names(&archives, &key_resources)
}

pub fn voice_resource_names(
    archives: &[String],
    key_resources: &[(String, u16, u32)],
) -> Result<BTreeMap<String, usize>> {
    let voice_archive = archives
        .iter()
        .position(|name| normalize_archive_name(name) == "data/voice.bif")
        .ok_or_else(|| fail("Brak indeksu voice.bif w chitin.key."))?
        as u32;
    let mut resources = BTreeMap::new();
    for (name, kind, locator) in key_resources {
        if *kind == VOICE_RESOURCE_TYPE && locator >> 20 == voice_archive {
            resources.insert(name.clone(), (locator & 0x3fff) as usize);
        }
    }
    Ok(resources)
}

pub fn dialogue_resources(
    root: &Path,
) -> Result<(Vec<String>, BTreeMap<usize, Vec<(String, usize)>>)> {
    let (archives, key_resources) = indexed_resources(root)?;
    let mut by_archive: BTreeMap<usize, Vec<(String, usize)>> = BTreeMap::new();
    for (name, kind, locator) in key_resources {
        if kind == DLG_RESOURCE_TYPE {
            let resref = name.split('\0').next().unwrap_or_default().to_owned();
            by_archive
                .entry((locator >> 20) as usize)
                .or_default()
                .push((resref, (locator & 0x3fff) as usize));
        }
    }
    Ok((archives, by_archive))
}

pub fn indexed_resources(root: &Path) -> Result<(Vec<String>, Vec<(String, u16, u32)>)> {
    let key = read_key(root)?;
    Ok((key.archives, key.resources))
}

pub fn resolve_archive_path(root: &Path, archive_name: &str) -> Result<std::path::PathBuf> {
    let normalized = archive_name.replace('\\', "/");
    if normalized.starts_with('/') || normalized.contains(':') {
        return Err(fail("Nieprawidłowa ścieżka archiwum w chitin.key."));
    }
    let parts: Vec<&str> = normalized.split('/').collect();
    if parts.iter().any(|part| *part == "..") {
        return Err(fail("Nieprawidłowa ścieżka archiwum w chitin.key."));
    }
    let root = root
        .canonicalize()
        .map_err(|error| fail(format!("Nie można ustalić katalogu gry: {error}")))?;
    let direct = root.join(&normalized);
    let fallback_name = parts.last().copied().unwrap_or_default();
    let fallback = root.join("data").join(fallback_name);
    for candidate in [&direct, &fallback] {
        if candidate.is_file() {
            let resolved = candidate
                .canonicalize()
                .map_err(|error| fail(format!("Nie można odczytać archiwum gry: {error}")))?;
            if !resolved.starts_with(&root) {
                return Err(fail("Ścieżka archiwum wychodzi poza katalog gry."));
            }
            return Ok(resolved);
        }
    }
    Ok(direct)
}

pub fn validate_voice_archive(root: &Path) -> Result<()> {
    let path = root.join("lang/pl_PL/data/voice.bif");
    fs::metadata(&path).map_err(|error| fail(format!("{}: {error}", path.display())))?;
    Ok(())
}

fn normalize_archive_name(name: &str) -> String {
    name.trim_end_matches('\0')
        .replace('\\', "/")
        .to_ascii_lowercase()
}
