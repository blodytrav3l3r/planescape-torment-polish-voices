use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use crate::error::{fail, u16_at, u32_at, Result};
use crate::{catalog, key};

pub fn json(root: &Path, resource_type: u16, signature: &[u8]) -> Result<String> {
    let (archives, resources) = key::indexed_resources(root)?;
    let mut by_archive: BTreeMap<usize, Vec<(String, usize)>> = BTreeMap::new();
    for (name, kind, locator) in resources {
        if kind == resource_type {
            by_archive
                .entry((locator >> 20) as usize)
                .or_default()
                .push((name, (locator & 0x3fff) as usize));
        }
    }
    let mut records: Vec<(String, Vec<u8>)> = Vec::new();
    for (archive_index, entries) in by_archive {
        let Some(archive_name) = archives.get(archive_index) else {
            continue;
        };
        let path = key::resolve_archive_path(root, archive_name)?;
        let Ok(data) = fs::read(&path) else { continue };
        if data.len() < 20 || &data[..8] != b"BIFFV1  " {
            continue;
        }
        let count = u32_at(&data, 8, "liczba zasobów BIFF")? as usize;
        let table_offset = u32_at(&data, 16, "offset tabeli BIFF")? as usize;
        let table_size = count
            .checked_mul(16)
            .ok_or_else(|| fail("Za dużo zasobów BIFF."))?;
        crate::error::checked_range(&data, table_offset, table_size, "tabela zasobów BIFF")?;
        let mut indexed = BTreeMap::new();
        for index in 0..count {
            let offset = table_offset + index * 16;
            let locator = u32_at(&data, offset, "lokator zasobu BIFF")?;
            let data_offset = u32_at(&data, offset + 4, "offset zasobu BIFF")? as usize;
            let size = u32_at(&data, offset + 8, "rozmiar zasobu BIFF")? as usize;
            let kind = u16_at(&data, offset + 12, "typ zasobu BIFF")?;
            if kind == resource_type
                && data_offset
                    .checked_add(size)
                    .is_some_and(|end| end <= data.len())
            {
                indexed.insert((locator & 0x3fff) as usize, (data_offset, size));
            }
        }
        for (name, index) in entries {
            let Some((offset, size)) = indexed.get(&index) else {
                continue;
            };
            let resource = &data[*offset..*offset + *size];
            if !resource.starts_with(signature) {
                continue;
            }
            records.push((name, resource.to_vec()));
        }
    }
    let mut output = String::from("[");
    for (index, (name, data)) in records.into_iter().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push_str("{\"resref\":");
        catalog::push_json_string(&name, &mut output);
        output.push_str(",\"data_hex\":\"");
        for byte in data {
            output.push_str(&format!("{byte:02x}"));
        }
        output.push_str("\"}");
    }
    output.push(']');
    Ok(output)
}
