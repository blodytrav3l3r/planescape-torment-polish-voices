use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::fs;
use std::path::{Component, Path, PathBuf};
use tauri::{AppHandle, Emitter};

#[derive(Clone, Deserialize, Serialize)]
struct RuntimeFileState {
    relative: String,
    existed: bool,
}

#[derive(Deserialize, Serialize)]
struct InstallState {
    schema_version: u32,
    files: Vec<RuntimeFileState>,
}

struct RuntimeFile {
    source: PathBuf,
    relative: String,
}

fn io_error(error: std::io::Error) -> String {
    error.to_string()
}

fn runtime_backup(game_dir: &Path) -> PathBuf {
    game_dir
        .join("PlanescapeVoiceStudio")
        .join("runtime-backup")
}

fn safe_relative(value: &str) -> Result<PathBuf, String> {
    let path = Path::new(value);
    if value.is_empty()
        || value.contains('\0')
        || value.contains(':')
        || path.is_absolute()
        || path
            .components()
            .any(|part| !matches!(part, Component::Normal(_)))
    {
        return Err(
            "Nieprawidłowa ścieżka w stanie runtime'u; pliki nie zostały zmienione.".into(),
        );
    }
    Ok(path.to_path_buf())
}

fn contained(root: &Path, relative: &str) -> Result<PathBuf, String> {
    let root = fs::canonicalize(root).map_err(|error| {
        format!(
            "Nie można odnaleźć katalogu runtime’u {}: {error}",
            root.display()
        )
    })?;
    let target = root.join(safe_relative(relative)?);
    let mut existing = target.clone();
    let mut missing = Vec::new();
    while !existing.exists() {
        missing.push(
            existing
                .file_name()
                .ok_or("Nieprawidłowa ścieżka w stanie runtime'u.")?
                .to_os_string(),
        );
        if !existing.pop() {
            return Err("Nieprawidłowa ścieżka w stanie runtime'u.".into());
        }
    }
    let mut resolved = fs::canonicalize(existing).map_err(io_error)?;
    for part in missing.into_iter().rev() {
        resolved.push(part);
    }
    if resolved.starts_with(root) {
        Ok(resolved)
    } else {
        Err("Ścieżka runtime'u wychodzi poza dozwolony katalog.".into())
    }
}

fn list_files(root: &Path) -> Result<Vec<RuntimeFile>, String> {
    fn walk(root: &Path, directory: &Path, found: &mut Vec<RuntimeFile>) -> Result<(), String> {
        let entries = fs::read_dir(directory).map_err(|error| {
            format!(
                "Nie można odczytać folderu runtime’u {}: {error}",
                directory.display()
            )
        })?;
        for entry in entries {
            let entry = entry.map_err(|error| {
                format!(
                    "Nie można odczytać wpisu w folderze runtime’u {}: {error}",
                    directory.display()
                )
            })?;
            let path = entry.path();
            let metadata = fs::symlink_metadata(&path).map_err(io_error)?;
            if metadata.file_type().is_symlink() {
                return Err(format!(
                    "Runtime zawiera niedozwolone dowiązanie: {}",
                    path.display()
                ));
            }
            if metadata.is_dir() {
                if path
                    .file_name()
                    .is_some_and(|name| name == "THIRD_PARTY_LICENSES")
                {
                    continue;
                }
                walk(root, &path, found)?;
            } else if metadata.is_file() {
                let relative = path
                    .strip_prefix(root)
                    .map_err(|error| error.to_string())?
                    .to_string_lossy()
                    .replace('\\', "/");
                found.push(RuntimeFile {
                    source: path,
                    relative,
                });
            }
        }
        Ok(())
    }

    let root = fs::canonicalize(root).map_err(|error| {
        format!(
            "Nie można odnaleźć folderu źródłowego runtime’u {}: {error}",
            root.display()
        )
    })?;
    let mut files = Vec::new();
    walk(&root, &root, &mut files)?;
    if files.is_empty() {
        return Err(format!(
            "Folder źródłowy runtime’u {} nie zawiera plików.",
            root.display()
        ));
    }
    Ok(files)
}

fn read_state(path: &Path) -> Result<InstallState, String> {
    let state: InstallState = serde_json::from_slice(&fs::read(path).map_err(io_error)?)
        .map_err(|error| format!("Nie można odczytać kopii stanu runtime'u: {error}"))?;
    if state.schema_version != 1 {
        return Err("Plik stanu runtime'u ma nieobsługiwaną wersję.".into());
    }
    for file in &state.files {
        safe_relative(&file.relative)?;
    }
    Ok(state)
}

fn save_state(path: &Path, state: &InstallState) -> Result<(), String> {
    let parent = path.parent().ok_or("Brak katalogu kopii runtime'u.")?;
    fs::create_dir_all(parent).map_err(|error| {
        format!(
            "Nie można przygotować folderu stanu runtime’u {}: {error}",
            parent.display()
        )
    })?;
    fs::write(
        path,
        serde_json::to_vec_pretty(state).map_err(|error| error.to_string())?,
    )
    .map_err(|error| {
        format!(
            "Nie można zapisać stanu runtime’u {}: {error}",
            path.display()
        )
    })
}

fn backup_original(
    game_dir: &Path,
    backup_root: &Path,
    file: &RuntimeFileState,
) -> Result<(), String> {
    if !file.existed {
        return Ok(());
    }
    let source = contained(game_dir, &file.relative)?;
    let destination = contained(backup_root, &file.relative)?;
    let parent = destination
        .parent()
        .ok_or("Brak folderu kopii runtime'u.")?;
    fs::create_dir_all(parent).map_err(|error| {
        format!(
            "Nie można przygotować kopii runtime’u {}: {error}",
            parent.display()
        )
    })?;
    fs::copy(&source, &destination).map_err(|error| {
        format!(
            "Nie można skopiować istniejącego pliku {} do kopii {}: {error}",
            source.display(),
            destination.display()
        )
    })?;
    Ok(())
}

fn file_state(game_dir: &Path, relative: &str) -> Result<RuntimeFileState, String> {
    let target = contained(game_dir, relative)?;
    Ok(RuntimeFileState {
        relative: relative.into(),
        existed: target.is_file(),
    })
}

fn ensure_install_state(
    game_dir: &Path,
    backup_root: &Path,
    state_path: &Path,
    files: &[RuntimeFile],
) -> Result<(), String> {
    fs::create_dir_all(backup_root).map_err(io_error)?;
    if state_path.exists() {
        let mut state = read_state(state_path)?;
        let tracked = state
            .files
            .iter()
            .map(|file| file.relative.clone())
            .collect::<HashSet<_>>();
        let mut additions = Vec::new();
        for file in files
            .iter()
            .filter(|file| !tracked.contains(&file.relative))
        {
            let original = file_state(game_dir, &file.relative)?;
            backup_original(game_dir, backup_root, &original)?;
            additions.push(original);
        }
        state.files.extend(additions);
        save_state(state_path, &state)
    } else {
        let mut originals = Vec::with_capacity(files.len());
        for file in files {
            let original = file_state(game_dir, &file.relative)?;
            backup_original(game_dir, backup_root, &original)?;
            originals.push(original);
        }
        save_state(
            state_path,
            &InstallState {
                schema_version: 1,
                files: originals,
            },
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn first_install_creates_backup_root_before_copying_existing_files() {
        let unique = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("clock should be after Unix epoch")
            .as_nanos();
        let root = std::env::temp_dir().join(format!("pst-runtime-test-{unique}"));
        let game_dir = root.join("game");
        let backup_root = game_dir.join("PlanescapeVoiceStudio/runtime-backup");
        let state_path = backup_root.join("install-state.json");
        fs::create_dir_all(&game_dir).expect("game fixture should be created");
        fs::write(game_dir.join("version.dll"), b"original loader")
            .expect("original runtime file should be created");
        let files = vec![RuntimeFile {
            source: PathBuf::from("unused-source"),
            relative: "version.dll".into(),
        }];

        ensure_install_state(&game_dir, &backup_root, &state_path, &files)
            .expect("first install should back up existing files");

        assert_eq!(
            fs::read(backup_root.join("version.dll")).unwrap(),
            b"original loader"
        );
        assert!(state_path.is_file());
        fs::remove_dir_all(root).expect("test fixture should be removed");
    }
}

fn snapshot(
    game_dir: &Path,
    pending_root: &Path,
    files: &[RuntimeFile],
) -> Result<Vec<RuntimeFileState>, String> {
    fs::create_dir_all(pending_root).map_err(io_error)?;
    let mut result = Vec::with_capacity(files.len());
    for file in files {
        let original = file_state(game_dir, &file.relative)?;
        backup_original(game_dir, pending_root, &original)?;
        result.push(original);
    }
    fs::write(
        pending_root.join("snapshot.json"),
        serde_json::to_vec(&result).map_err(|error| error.to_string())?,
    )
    .map_err(io_error)?;
    Ok(result)
}

fn rollback(
    game_dir: &Path,
    pending_root: &Path,
    files: &[RuntimeFileState],
) -> Result<(), String> {
    for file in files {
        let target = contained(game_dir, &file.relative)?;
        if file.existed {
            let backup = contained(pending_root, &file.relative)?;
            if !backup.is_file() {
                return Err(format!("Brakuje kopii zapasowej {}.", file.relative));
            }
            if let Some(parent) = target.parent() {
                fs::create_dir_all(parent).map_err(io_error)?;
            }
            fs::copy(backup, target).map_err(io_error)?;
        } else if target.exists() {
            fs::remove_file(target).map_err(io_error)?;
        }
    }
    Ok(())
}

pub fn install(app: &AppHandle, game_dir: &Path, source_root: &Path) -> Result<(), String> {
    let files = list_files(source_root)?;
    if !files
        .iter()
        .any(|file| file.relative.eq_ignore_ascii_case("version.dll"))
        || !files
            .iter()
            .any(|file| file.relative.eq_ignore_ascii_case("pst_forever.dll"))
    {
        return Err("Paczka runtime'u PST:EE jest niekompletna.".into());
    }
    let backup_root = runtime_backup(game_dir);
    let state_path = backup_root.join("install-state.json");
    ensure_install_state(game_dir, &backup_root, &state_path, &files)?;
    let pending_root = backup_root.join("pending-install");
    let previous = snapshot(game_dir, &pending_root, &files)?;
    let result = (|| {
        for (index, file) in files.iter().enumerate() {
            let target = contained(game_dir, &file.relative)?;
            if let Some(parent) = target.parent() {
                fs::create_dir_all(parent).map_err(io_error)?;
            }
            fs::copy(&file.source, &target).map_err(|error| {
                format!(
                    "Nie można skopiować pliku runtime’u {} do {}: {error}",
                    file.source.display(),
                    target.display()
                )
            })?;
            let _ = app.emit(
                "launcher-progress",
                serde_json::json!({
                    "title_key": "progressInstalling",
                    "status": format!("Runtime PST:EE · {} / {}", index + 1, files.len()),
                    "percent": ((index + 1) * 100 / files.len().max(1)) as u8
                }),
            );
        }
        Ok(())
    })();
    if let Err(error) = result {
        if let Err(rollback_error) = rollback(game_dir, &pending_root, &previous) {
            return Err(format!("Instalacja runtime'u nie powiodła się, a cofnięcie zmian wymaga uwagi: {rollback_error}"));
        }
        let _ = fs::remove_dir_all(&pending_root);
        return Err(error);
    }
    fs::remove_dir_all(&pending_root).map_err(io_error)?;
    let _ = app.emit("launcher-log", serde_json::json!({ "message": format!("Runtime PST:EE zainstalowany: {} plików.", files.len()), "kind": "ok" }));
    Ok(())
}

pub fn restore(app: &AppHandle, game_dir: &Path) -> Result<(), String> {
    let backup_root = runtime_backup(game_dir);
    let state_path = backup_root.join("install-state.json");
    if !state_path.exists() {
        return Ok(());
    }
    let state = read_state(&state_path)?;
    for (index, file) in state.files.iter().enumerate() {
        let target = contained(game_dir, &file.relative)?;
        if file.existed {
            let backup = contained(&backup_root, &file.relative)?;
            if !backup.is_file() {
                return Err(format!(
                    "Brakuje kopii zapasowej {}; plików runtime'u nie usunięto.",
                    file.relative
                ));
            }
            if let Some(parent) = target.parent() {
                fs::create_dir_all(parent).map_err(io_error)?;
            }
            fs::copy(backup, target).map_err(io_error)?;
        } else if target.exists() {
            fs::remove_file(target).map_err(io_error)?;
        }
        let _ = app.emit(
            "launcher-progress",
            serde_json::json!({
                "title_key": "progressUninstalling",
                "status": format!("Przywracanie runtime'u · {} / {}", index + 1, state.files.len()),
                "percent": ((index + 1) * 100 / state.files.len().max(1)) as u8
            }),
        );
    }
    fs::remove_file(state_path).map_err(io_error)?;
    let _ = app.emit("launcher-log", serde_json::json!({ "message": "Przywrócono pliki runtime'u sprzed instalacji.", "kind": "ok" }));
    Ok(())
}
