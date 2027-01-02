mod runtime;
mod voice_settings;

use serde::Serialize;
use std::fs;
use std::io::{BufRead, BufReader, Read, Seek, SeekFrom, Write};
#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_opener::OpenerExt;

#[derive(Serialize)]
struct FileStats {
    size: u64,
    is_directory: bool,
    is_file: bool,
}

#[derive(Serialize)]
struct DirectoryEntry {
    entry: String,
    #[serde(rename = "type")]
    entry_type: &'static str,
}

struct LauncherState {
    launcher_dir: PathBuf,
    game_dir: Mutex<Option<PathBuf>>,
    storage_lock: Mutex<()>,
}

fn io_error(error: std::io::Error) -> String {
    error.to_string()
}

fn checked_path(path: &str, state: &LauncherState) -> Result<PathBuf, String> {
    let requested = PathBuf::from(path);
    if requested.as_os_str().is_empty()
        || requested
            .components()
            .any(|component| matches!(component, Component::ParentDir | Component::CurDir))
    {
        return Err(format!("Nieprawidłowa ścieżka: {path}"));
    }
    let absolute = if requested.is_absolute() {
        requested
    } else {
        std::env::current_dir().map_err(io_error)?.join(requested)
    };
    let mut existing = absolute.clone();
    let mut missing = Vec::new();
    while !existing.exists() {
        missing.push(
            existing
                .file_name()
                .ok_or_else(|| format!("Nieprawidłowa ścieżka: {path}"))?
                .to_os_string(),
        );
        if !existing.pop() {
            return Err(format!("Nieprawidłowa ścieżka: {path}"));
        }
    }
    let mut resolved = fs::canonicalize(existing).map_err(io_error)?;
    for component in missing.into_iter().rev() {
        resolved.push(component);
    }
    let launcher_root = fs::canonicalize(&state.launcher_dir).map_err(io_error)?;
    let game_root = state
        .game_dir
        .lock()
        .map_err(|_| "Nie można odczytać stanu launchera.".to_owned())?
        .clone()
        .map(|path| fs::canonicalize(path).map_err(io_error))
        .transpose()?;
    if resolved.starts_with(launcher_root)
        || game_root
            .as_ref()
            .is_some_and(|root| resolved.starts_with(root))
    {
        return Ok(resolved);
    }
    Err(format!(
        "Odmowa dostępu poza folderem launchera i gry: {path}"
    ))
}

fn checked_relative(root: &Path, relative: &str) -> Result<PathBuf, String> {
    let child = safe_child_path(root, relative)?;
    let canonical_root = fs::canonicalize(root).map_err(io_error)?;
    let mut existing = child.clone();
    let mut missing = Vec::new();
    while !existing.exists() {
        missing.push(
            existing
                .file_name()
                .ok_or_else(|| format!("Nieprawidłowa ścieżka: {relative}"))?
                .to_os_string(),
        );
        if !existing.pop() {
            return Err(format!("Nieprawidłowa ścieżka: {relative}"));
        }
    }
    let mut resolved = fs::canonicalize(existing).map_err(io_error)?;
    for component in missing.into_iter().rev() {
        resolved.push(component);
    }
    if resolved.starts_with(canonical_root) {
        Ok(resolved)
    } else {
        Err(format!(
            "Ścieżka wychodzi poza dozwolony katalog: {relative}"
        ))
    }
}

#[tauri::command]
fn launcher_dir() -> Result<String, String> {
    std::env::current_exe()
        .map_err(io_error)?
        .parent()
        .map(|path| path.to_string_lossy().into_owned())
        .ok_or_else(|| "Nie można ustalić katalogu launchera.".into())
}

#[tauri::command]
fn fs_stats(state: State<'_, LauncherState>, path: String) -> Result<FileStats, String> {
    let metadata = fs::metadata(checked_path(&path, &state)?).map_err(io_error)?;
    Ok(FileStats {
        size: metadata.len(),
        is_directory: metadata.is_dir(),
        is_file: metadata.is_file(),
    })
}

#[tauri::command]
fn fs_read_text(
    state: State<'_, LauncherState>,
    path: String,
    pos: Option<u64>,
    size: Option<u64>,
) -> Result<String, String> {
    let mut file = fs::File::open(checked_path(&path, &state)?).map_err(io_error)?;
    if let Some(offset) = pos {
        file.seek(SeekFrom::Start(offset)).map_err(io_error)?;
    }
    let mut bytes = Vec::new();
    match size {
        Some(limit) => {
            file.take(limit).read_to_end(&mut bytes).map_err(io_error)?;
        }
        None => {
            file.read_to_end(&mut bytes).map_err(io_error)?;
        }
    }
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}

#[tauri::command]
fn fs_read_binary(state: State<'_, LauncherState>, path: String) -> Result<Vec<u8>, String> {
    fs::read(checked_path(&path, &state)?).map_err(io_error)
}

#[tauri::command]
fn fs_write_text(
    state: State<'_, LauncherState>,
    path: String,
    contents: String,
) -> Result<(), String> {
    let target = checked_path(&path, &state)?;
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent).map_err(io_error)?;
    }
    fs::write(target, contents).map_err(io_error)
}

#[tauri::command]
fn fs_write_binary(
    state: State<'_, LauncherState>,
    path: String,
    contents: Vec<u8>,
) -> Result<(), String> {
    let target = checked_path(&path, &state)?;
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent).map_err(io_error)?;
    }
    fs::write(target, contents).map_err(io_error)
}

#[tauri::command]
fn fs_read_directory(
    state: State<'_, LauncherState>,
    path: String,
) -> Result<Vec<DirectoryEntry>, String> {
    fs::read_dir(checked_path(&path, &state)?)
        .map_err(io_error)?
        .map(|result| {
            let entry = result.map_err(io_error)?;
            let metadata = entry.metadata().map_err(io_error)?;
            Ok(DirectoryEntry {
                entry: entry.file_name().to_string_lossy().into_owned(),
                entry_type: if metadata.is_dir() {
                    "DIRECTORY"
                } else {
                    "FILE"
                },
            })
        })
        .collect()
}

#[tauri::command]
fn fs_create_directory(state: State<'_, LauncherState>, path: String) -> Result<(), String> {
    fs::create_dir_all(checked_path(&path, &state)?).map_err(io_error)
}

#[tauri::command]
fn fs_remove(state: State<'_, LauncherState>, path: String) -> Result<(), String> {
    let target = checked_path(&path, &state)?;
    if target == state.launcher_dir
        || state
            .game_dir
            .lock()
            .ok()
            .and_then(|root| root.clone())
            .is_some_and(|root| target == root)
    {
        return Err("Odmowa usunięcia katalogu głównego launchera lub gry.".into());
    }
    if !target.exists() {
        return Ok(());
    }
    if target.is_dir() {
        fs::remove_dir_all(target).map_err(io_error)
    } else {
        fs::remove_file(target).map_err(io_error)
    }
}

#[tauri::command]
fn fs_copy(
    state: State<'_, LauncherState>,
    source: String,
    destination: String,
    recursive: bool,
) -> Result<(), String> {
    let source_path = checked_path(&source, &state)?;
    let destination_path = checked_path(&destination, &state)?;
    if source_path.is_dir() {
        if !recursive {
            return Err("Kopiowanie katalogu wymaga trybu rekurencyjnego.".into());
        }
        copy_tree(&source_path, &destination_path)
    } else {
        if let Some(parent) = destination_path.parent() {
            fs::create_dir_all(parent).map_err(io_error)?;
        }
        fs::copy(source_path, destination_path)
            .map(|_| ())
            .map_err(io_error)
    }
}

fn copy_tree(source: &Path, destination: &Path) -> Result<(), String> {
    fs::create_dir_all(destination).map_err(io_error)?;
    for entry in fs::read_dir(source).map_err(io_error)? {
        let entry = entry.map_err(io_error)?;
        let source_child = entry.path();
        let destination_child = destination.join(entry.file_name());
        let metadata = fs::symlink_metadata(&source_child).map_err(io_error)?;
        if metadata.file_type().is_symlink() {
            return Err(format!(
                "Odmowa kopiowania dowiązania: {}",
                source_child.display()
            ));
        }
        if metadata.is_dir() {
            copy_tree(&source_child, &destination_child)?;
        } else if metadata.is_file() {
            fs::copy(&source_child, &destination_child).map_err(io_error)?;
        }
    }
    Ok(())
}

#[tauri::command]
fn fs_absolute(path: String) -> Result<String, String> {
    let path = PathBuf::from(path);
    let absolute = if path.is_absolute() {
        path
    } else {
        std::env::current_dir().map_err(io_error)?.join(path)
    };
    Ok(absolute.to_string_lossy().into_owned())
}

fn safe_child_path(root: &Path, relative: &str) -> Result<PathBuf, String> {
    let relative_path = Path::new(relative);
    if relative.is_empty()
        || relative_path.is_absolute()
        || relative_path
            .components()
            .any(|component| !matches!(component, std::path::Component::Normal(_)))
    {
        return Err(format!("Nieprawidłowa ścieżka w manifeście: {relative}"));
    }
    Ok(root.join(relative_path))
}

fn selected_game_dir(state: &LauncherState) -> Result<PathBuf, String> {
    state
        .game_dir
        .lock()
        .map_err(|_| "Nie można odczytać wybranego folderu gry.".to_owned())?
        .clone()
        .ok_or_else(|| "Najpierw wybierz folder gry.".to_owned())
}

#[tauri::command]
fn read_voice_settings(
    app: AppHandle,
    state: State<'_, LauncherState>,
) -> Result<voice_settings::VoiceSettings, String> {
    let documents = app
        .path()
        .document_dir()
        .map_err(|error| error.to_string())?;
    voice_settings::read_managed(&selected_game_dir(&state)?, &documents)
}

#[tauri::command]
fn write_voice_settings(
    app: AppHandle,
    state: State<'_, LauncherState>,
    settings: voice_settings::VoiceSettings,
) -> Result<(), String> {
    let documents = app
        .path()
        .document_dir()
        .map_err(|error| error.to_string())?;
    voice_settings::write_managed(&selected_game_dir(&state)?, &documents, &settings)
}

#[tauri::command]
fn validate_game_dir(
    state: State<'_, LauncherState>,
    game_dir: String,
    launcher_dir: String,
    manifest: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let game = PathBuf::from(game_dir);
    let launcher = PathBuf::from(launcher_dir);
    let tp2_file = manifest
        .get("tp2_file")
        .and_then(serde_json::Value::as_str)
        .ok_or("Manifest nie zawiera tp2_file.")?;
    let mod_folder = manifest
        .get("mod_folder")
        .and_then(serde_json::Value::as_str)
        .ok_or("Manifest nie zawiera mod_folder.")?;
    let key = game.join("chitin.key").is_file();
    let tlk = game.join("lang").join("pl_PL").join("dialog.tlk").is_file();
    let tp2_in_game = safe_child_path(&game, tp2_file)?.is_file();
    let tp2_beside = safe_child_path(&launcher, tp2_file)?.is_file();
    let payload_source = if tp2_in_game && safe_child_path(&game, mod_folder)?.is_dir() {
        game.clone()
    } else if tp2_beside && safe_child_path(&launcher, mod_folder)?.is_dir() {
        launcher
    } else {
        PathBuf::new()
    };
    let installed = if key {
        let log_path = game.join("weidu.log");
        let tp2_lower = tp2_file.to_lowercase();
        fs::read_to_string(log_path)
            .map(|contents| {
                contents.lines().any(|line| {
                    let line = line.trim();
                    !line.starts_with("//") && line.to_lowercase().contains(&tp2_lower)
                })
            })
            .unwrap_or(false)
    } else {
        false
    };
    if let Ok(canonical) = fs::canonicalize(&game) {
        *state
            .game_dir
            .lock()
            .map_err(|_| "Nie można zapisać stanu launchera.")? = Some(canonical);
    }
    Ok(serde_json::json!({
        "key": key,
        "tlk": tlk,
        "payload": !payload_source.as_os_str().is_empty(),
        "payload_source": payload_source.to_string_lossy(),
        "installed": installed,
        "checked": true
    }))
}

#[tauri::command]
fn stage_payload(
    app: AppHandle,
    state: State<'_, LauncherState>,
    source_dir: String,
    game_dir: String,
    payload: Vec<String>,
) -> Result<(), String> {
    let source_root = checked_path(&source_dir, &state)?;
    let destination_root = checked_path(&game_dir, &state)?;
    if source_root == destination_root {
        return Ok(());
    }
    for (index, item) in payload.iter().enumerate() {
        let source = checked_relative(&source_root, item)?;
        let destination = checked_relative(&destination_root, item)?;
        if !source.exists() {
            continue;
        }
        let _ = app.emit(
            "launcher-log",
            serde_json::json!({ "key": "copyingItem", "item": item }),
        );
        let _ = app.emit(
            "launcher-progress",
            serde_json::json!({
                "indeterminate": true,
                "title_key": "progressCopying",
                "status_key": "copyingItem",
                "item": item,
            }),
        );
        if source.is_dir() {
            #[cfg(windows)]
            copy_payload_directory(
                source.to_string_lossy().into_owned(),
                destination.to_string_lossy().into_owned(),
            )?;
            #[cfg(not(windows))]
            copy_tree(&source, &destination)?;
        } else {
            if let Some(parent) = destination.parent() {
                fs::create_dir_all(parent).map_err(io_error)?;
            }
            fs::copy(source, destination).map_err(io_error)?;
        }
        let _ = app.emit(
            "launcher-progress",
            serde_json::json!({
                "indeterminate": false,
                "title_key": "progressCopying",
                "status_key": "copyingItem",
                "item": item,
                "percent": ((index + 1) * 100 / payload.len().max(1)) as u8
            }),
        );
    }
    Ok(())
}

#[tauri::command]
fn install_native_runtime(
    app: AppHandle,
    state: State<'_, LauncherState>,
    game_dir: String,
    source_root: String,
) -> Result<(), String> {
    let game_dir = checked_path(&game_dir, &state)?;
    let source_root = checked_path(&source_root, &state)?;
    runtime::install(&app, &game_dir, &source_root)
}

#[tauri::command]
fn restore_native_runtime(
    app: AppHandle,
    state: State<'_, LauncherState>,
    game_dir: String,
) -> Result<(), String> {
    let game_dir = checked_path(&game_dir, &state)?;
    runtime::restore(&app, &game_dir)
}

fn copy_payload_directory(source: String, destination: String) -> Result<(), String> {
    #[cfg(windows)]
    {
        let mut command = Command::new("robocopy");
        command.arg(&source).arg(&destination).args([
            "/E", "/MT:8", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/R:2", "/W:1",
        ]);
        command.creation_flags(0x08000000);
        let output = command.output().map_err(io_error)?;
        return if output.status.code().unwrap_or(16) < 8 {
            Ok(())
        } else {
            Err(format!(
                "robocopy exit {}: {} {}",
                output.status.code().unwrap_or(16),
                String::from_utf8_lossy(&output.stdout).trim(),
                String::from_utf8_lossy(&output.stderr).trim()
            ))
        };
    }
    #[cfg(not(windows))]
    copy_tree(Path::new(&source), Path::new(&destination))
}

#[tauri::command]
async fn run_weidu(
    app: AppHandle,
    state: State<'_, LauncherState>,
    executable: String,
    args: Vec<String>,
    cwd: String,
) -> Result<i32, String> {
    let working_dir = checked_path(&cwd, &state)?;
    let executable = checked_path(&executable, &state)?;
    if !executable.is_file() || executable.parent() != Some(working_dir.as_path()) {
        return Err("WeiDU musi być plikiem EXE w wybranym folderze gry.".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let mut command = Command::new(&executable);
        command
            .args(args)
            .current_dir(working_dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        command.creation_flags(0x08000000);
        let mut child = command.spawn().map_err(io_error)?;

        if let Some(mut stdin) = child.stdin.take() {
            stdin.write_all(b"\n\n\n\n").map_err(io_error)?;
        }
        let stdout = child
            .stdout
            .take()
            .ok_or("Nie można odczytać stdout WeiDU.")?;
        let stderr = child
            .stderr
            .take()
            .ok_or("Nie można odczytać stderr WeiDU.")?;
        let stdout_app = app.clone();
        let stderr_app = app;
        let out_thread = std::thread::spawn(move || emit_lines(stdout_app, "stdout", stdout));
        let err_thread = std::thread::spawn(move || emit_lines(stderr_app, "stderr", stderr));
        let status = child.wait().map_err(io_error)?;
        out_thread
            .join()
            .map_err(|_| "Wątek stdout WeiDU zakończył się błędem.")?;
        err_thread
            .join()
            .map_err(|_| "Wątek stderr WeiDU zakończył się błędem.")?;
        Ok(status.code().unwrap_or(-1))
    })
    .await
    .map_err(|error| error.to_string())?
}

fn emit_lines<R: Read + Send + 'static>(app: AppHandle, stream: &'static str, reader: R) {
    let mut batch = String::new();
    let mut count = 0;
    for line in BufReader::new(reader).lines() {
        let Ok(line) = line else { break };
        batch.push_str(&line);
        batch.push('\n');
        count += 1;
        if count >= 50 || batch.len() >= 32 * 1024 {
            let _ = app.emit(
                "weidu-output",
                serde_json::json!({ "stream": stream, "data": batch }),
            );
            batch = String::new();
            count = 0;
        }
    }
    if !batch.is_empty() {
        let _ = app.emit(
            "weidu-output",
            serde_json::json!({ "stream": stream, "data": batch }),
        );
    }
}

#[tauri::command]
fn storage_get(
    app: AppHandle,
    state: State<'_, LauncherState>,
    key: String,
) -> Result<serde_json::Value, String> {
    let _guard = state
        .storage_lock
        .lock()
        .map_err(|_| "Nie można odczytać ustawień launchera.".to_owned())?;
    let path = app
        .path()
        .app_config_dir()
        .map_err(|error| error.to_string())?
        .join("launcher-state.json");
    let store = if path.exists() {
        serde_json::from_slice::<serde_json::Value>(&fs::read(path).map_err(io_error)?)
            .map_err(|error| error.to_string())?
    } else {
        serde_json::json!({})
    };
    Ok(store.get(&key).cloned().unwrap_or(serde_json::Value::Null))
}

#[tauri::command]
fn storage_set(
    app: AppHandle,
    state: State<'_, LauncherState>,
    key: String,
    value: serde_json::Value,
) -> Result<(), String> {
    let _guard = state
        .storage_lock
        .lock()
        .map_err(|_| "Nie można zapisać ustawień launchera.".to_owned())?;
    let path = app
        .path()
        .app_config_dir()
        .map_err(|error| error.to_string())?
        .join("launcher-state.json");
    fs::create_dir_all(path.parent().ok_or("Brak katalogu konfiguracji.")?).map_err(io_error)?;
    let mut store = if path.exists() {
        serde_json::from_slice::<serde_json::Value>(&fs::read(&path).map_err(io_error)?)
            .map_err(|error| error.to_string())?
    } else {
        serde_json::json!({})
    };
    let object = store
        .as_object_mut()
        .ok_or("Nieprawidłowy plik ustawień launchera.")?;
    object.insert(key, value);
    fs::write(
        path,
        serde_json::to_vec_pretty(&store).map_err(|error| error.to_string())?,
    )
    .map_err(io_error)
}

#[tauri::command]
fn pick_game_folder(title: String, default_path: Option<String>) -> Option<String> {
    let mut dialog = rfd::FileDialog::new().set_title(title);
    if let Some(path) = default_path.filter(|value| !value.is_empty()) {
        dialog = dialog.set_directory(path);
    }
    dialog
        .pick_folder()
        .map(|path| path.to_string_lossy().into_owned())
}

#[tauri::command]
fn show_message(title: String, message: String) {
    let _ = rfd::MessageDialog::new()
        .set_title(title)
        .set_description(message)
        .set_level(rfd::MessageLevel::Info)
        .show();
}

#[tauri::command]
fn open_url(app: AppHandle, url: String) -> Result<(), String> {
    app.opener()
        .open_url(url, None::<&str>)
        .map_err(|error| error.to_string())
}

#[tauri::command]
fn exit_app(app: AppHandle) {
    app.exit(0);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let launcher_dir = std::env::current_exe()
                .map_err(|error| Box::<dyn std::error::Error>::from(error))?
                .parent()
                .ok_or("Nie można ustalić katalogu launchera.")?
                .to_path_buf();
            app.manage(LauncherState {
                launcher_dir,
                game_dir: Mutex::new(None),
                storage_lock: Mutex::new(()),
            });
            Ok(())
        })
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            launcher_dir,
            fs_stats,
            fs_read_text,
            fs_read_binary,
            fs_write_text,
            fs_write_binary,
            fs_read_directory,
            fs_create_directory,
            fs_remove,
            fs_copy,
            fs_absolute,
            validate_game_dir,
            read_voice_settings,
            write_voice_settings,
            stage_payload,
            install_native_runtime,
            restore_native_runtime,
            run_weidu,
            storage_get,
            storage_set,
            pick_game_folder,
            show_message,
            open_url,
            exit_app
        ])
        .run(tauri::generate_context!())
        .expect("Błąd uruchamiania launchera Tauri");
}
