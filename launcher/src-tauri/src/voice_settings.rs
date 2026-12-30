use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct VoiceSettings {
    pub(crate) examine: bool,
    pub(crate) cut: bool,
    pub(crate) quests: bool,
    pub(crate) journal: bool,
    pub(crate) bestiary: bool,
    pub(crate) items: bool,
    pub(crate) spells: bool,
    pub(crate) biography: bool,
    pub(crate) character_help: bool,
    pub(crate) narration: bool,
    pub(crate) narration_journal: bool,
    pub(crate) narration_bestiary: bool,
    pub(crate) narration_delay_ms: u32,
}

impl Default for VoiceSettings {
    fn default() -> Self {
        Self {
            examine: true,
            cut: false,
            quests: true,
            journal: true,
            bestiary: true,
            items: true,
            spells: true,
            biography: true,
            character_help: true,
            narration: true,
            narration_journal: true,
            narration_bestiary: true,
            narration_delay_ms: 3000,
        }
    }
}

impl VoiceSettings {
    pub(crate) fn from_ini(contents: &str) -> Self {
        let mut settings = Self::default();
        let mut in_voice = false;
        for line in contents.lines() {
            let trimmed = line.trim();
            if trimmed.starts_with('[') && trimmed.ends_with(']') {
                in_voice = trimmed[1..trimmed.len() - 1].eq_ignore_ascii_case("voice");
                continue;
            }
            if !in_voice {
                continue;
            }
            let Some((key, value)) = trimmed.split_once('=') else {
                continue;
            };
            let key = key.trim().to_ascii_lowercase();
            let value = value.trim();
            if let Some(parsed) = parse_bool(value) {
                match key.as_str() {
                    "examine" => settings.examine = parsed,
                    "cut" => settings.cut = parsed,
                    "quests" => settings.quests = parsed,
                    "journal" => settings.journal = parsed,
                    "bestiary" => settings.bestiary = parsed,
                    "items" => settings.items = parsed,
                    "spells" => settings.spells = parsed,
                    "biography" => settings.biography = parsed,
                    "character_help" => settings.character_help = parsed,
                    "narration" => settings.narration = parsed,
                    "narration_journal" => settings.narration_journal = parsed,
                    "narration_bestiary" => settings.narration_bestiary = parsed,
                    _ => {}
                }
            } else if key == "narration_delay_ms" {
                if let Ok(delay) = value.parse::<u32>() {
                    settings.narration_delay_ms = delay.min(10_000);
                }
            }
        }
        settings
    }

    fn ini_values(&self) -> [(&'static str, String); 13] {
        [
            ("examine", bool_value(self.examine)),
            ("cut", bool_value(self.cut)),
            ("quests", bool_value(self.quests)),
            ("journal", bool_value(self.journal)),
            ("bestiary", bool_value(self.bestiary)),
            ("items", bool_value(self.items)),
            ("spells", bool_value(self.spells)),
            ("biography", bool_value(self.biography)),
            ("character_help", bool_value(self.character_help)),
            ("narration", bool_value(self.narration)),
            ("narration_journal", bool_value(self.narration_journal)),
            ("narration_bestiary", bool_value(self.narration_bestiary)),
            (
                "narration_delay_ms",
                self.narration_delay_ms.min(10_000).to_string(),
            ),
        ]
    }
}

fn parse_bool(value: &str) -> Option<bool> {
    match value.trim().to_ascii_lowercase().as_str() {
        "1" | "true" | "yes" | "on" => Some(true),
        "0" | "false" | "no" | "off" => Some(false),
        _ => None,
    }
}

fn bool_value(value: bool) -> String {
    if value {
        "1".into()
    } else {
        "0".into()
    }
}

fn update_ini(contents: &str, settings: &VoiceSettings) -> String {
    let values = settings.ini_values();
    let newline = if contents.contains("\r\n") {
        "\r\n"
    } else {
        "\n"
    };
    let mut output = String::with_capacity(contents.len() + 256);
    let mut in_voice = false;
    let mut has_voice = false;
    let mut seen = std::collections::HashSet::new();
    let mut inserted_missing = false;

    for line in contents.split_inclusive('\n') {
        let content = line.trim_end_matches(['\r', '\n']);
        let ending = &line[content.len()..];
        if content.trim().starts_with('[') && content.trim().ends_with(']') {
            if in_voice && !inserted_missing {
                append_missing(&mut output, &values, &seen, newline);
                inserted_missing = true;
            }
            let section = content.trim();
            in_voice = section[1..section.len() - 1].eq_ignore_ascii_case("voice");
            has_voice |= in_voice;
            output.push_str(line);
            continue;
        }
        if !in_voice {
            output.push_str(line);
            continue;
        }
        let Some((key, _)) = content.trim().split_once('=') else {
            output.push_str(line);
            continue;
        };
        let normalized = key.trim().to_ascii_lowercase();
        let Some((name, value)) = values.iter().find(|(name, _)| *name == normalized) else {
            output.push_str(line);
            continue;
        };
        if seen.insert(*name) {
            output.push_str(name);
            output.push('=');
            output.push_str(value);
            output.push_str(if ending.is_empty() { newline } else { ending });
        }
    }

    if in_voice && !inserted_missing {
        if !output.is_empty() && !output.ends_with('\n') {
            output.push_str(newline);
        }
        append_missing(&mut output, &values, &seen, newline);
    }
    if !has_voice {
        if !output.is_empty() && !output.ends_with('\n') {
            output.push_str(newline);
        }
        output.push_str("[voice]");
        output.push_str(newline);
        append_missing(&mut output, &values, &seen, newline);
    }
    output
}

fn append_missing(
    output: &mut String,
    values: &[(&str, String); 13],
    seen: &std::collections::HashSet<&str>,
    newline: &str,
) {
    for (name, value) in values {
        if !seen.contains(name) {
            output.push_str(name);
            output.push('=');
            output.push_str(value);
            output.push_str(newline);
        }
    }
}

pub(crate) fn read_managed(game_dir: &Path) -> Result<VoiceSettings, String> {
    let path = managed_config_path(game_dir)?;
    let contents = fs::read_to_string(path).map_err(|error| error.to_string())?;
    Ok(VoiceSettings::from_ini(&contents))
}

pub(crate) fn write_managed(game_dir: &Path, settings: &VoiceSettings) -> Result<(), String> {
    let path = managed_config_path(game_dir)?;
    let contents = fs::read_to_string(&path).map_err(|error| error.to_string())?;
    fs::write(&path, update_ini(&contents, settings)).map_err(|error| error.to_string())
}

fn managed_config_path(game_dir: &Path) -> Result<PathBuf, String> {
    let root = fs::canonicalize(game_dir).map_err(|error| error.to_string())?;
    let state_path = root.join("PlanescapeVoiceStudio/runtime-backup/install-state.json");
    let state: serde_json::Value = serde_json::from_slice(
        &fs::read(state_path)
            .map_err(|_| "Najpierw zainstaluj runtime głosowy z launchera.".to_owned())?,
    )
    .map_err(|_| "Nie można odczytać stanu instalacji runtime’u.".to_owned())?;
    let managed = state
        .get("files")
        .and_then(serde_json::Value::as_array)
        .is_some_and(|files| {
            files.iter().any(|file| {
                file.get("relative")
                    .and_then(serde_json::Value::as_str)
                    .is_some_and(|relative| {
                        relative.eq_ignore_ascii_case("pst_forever/pst_forever.ini")
                    })
            })
        });
    if !managed {
        return Err("Konfiguracja runtime’u nie jest zarządzana przez ten launcher.".into());
    }

    let path = root.join("pst_forever/pst_forever.ini");
    let resolved = fs::canonicalize(&path).map_err(|error| error.to_string())?;
    if !resolved.starts_with(&root) || !resolved.is_file() {
        return Err("Plik ustawień głosu znajduje się poza folderem gry.".into());
    }
    Ok(resolved)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_voice_options_without_touching_runtime_settings() {
        let contents = "[runtime]\nvoice_only=1\n\n[voice]\nexamine=0\nquests=0\njournal=1\nnarration_delay_ms=1750\n";
        let settings = VoiceSettings::from_ini(contents);

        assert!(!settings.examine);
        assert!(!settings.cut);
        assert!(!settings.quests);
        assert!(settings.journal);
        assert_eq!(settings.narration_delay_ms, 1750);
        assert!(settings.bestiary);
    }

    #[test]
    fn updates_only_voice_keys_and_preserves_other_sections() {
        let original = "[runtime]\nvoice_only=1\n\n[voice]\nexamine=0\nquests=0\ncustom_voice_key=keep\n\n[other]\nvalue=untouched\n";
        let settings = VoiceSettings {
            examine: true,
            cut: true,
            quests: true,
            journal: false,
            ..VoiceSettings::default()
        };

        let updated = update_ini(original, &settings);

        assert!(updated.contains("[runtime]\nvoice_only=1\n"));
        assert!(updated.contains("custom_voice_key=keep"));
        assert!(updated.contains("[other]\nvalue=untouched\n"));
        assert!(updated.contains("examine=1"));
        assert!(updated.contains("cut=1"));
        assert!(updated.contains("quests=1"));
        assert!(updated.contains("journal=0"));
        assert_eq!(updated.matches("examine=").count(), 1);
        assert_eq!(updated.matches("cut=").count(), 1);
        assert_eq!(updated.matches("quests=").count(), 1);
    }

    #[test]
    fn adds_voice_section_when_runtime_config_has_none() {
        let settings = VoiceSettings::default();

        let updated = update_ini("[runtime]\nvoice_only=1\n", &settings);

        assert!(updated.contains("[runtime]\nvoice_only=1\n"));
        assert!(updated.contains("[voice]\n"));
        assert!(updated.contains("narration_delay_ms=3000"));
    }

    #[test]
    fn adds_newline_before_missing_values_after_unterminated_voice_header() {
        let updated = update_ini(
            "[runtime]\nvoice_only=1\n[voice]",
            &VoiceSettings::default(),
        );

        assert!(updated.contains("[voice]\nexamine=1\n"));
        assert!(!updated.contains("[voice]examine"));
    }

    #[test]
    fn managed_write_updates_installed_runtime_config_and_preserves_backup_scope() {
        let root = std::env::temp_dir().join(format!(
            "sigil-voice-settings-{}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .expect("clock should be after Unix epoch")
                .as_nanos()
        ));
        let config = root.join("pst_forever/pst_forever.ini");
        let state = root.join("PlanescapeVoiceStudio/runtime-backup/install-state.json");
        fs::create_dir_all(config.parent().expect("config parent should exist")).unwrap();
        fs::create_dir_all(state.parent().expect("state parent should exist")).unwrap();
        fs::write(&config, "[runtime]\nvoice_only=1\n\n[voice]\njournal=1\n").unwrap();
        fs::write(
            &state,
            r#"{"schema_version":1,"files":[{"relative":"pst_forever/pst_forever.ini","existed":false}]}"#,
        )
        .unwrap();
        let settings = VoiceSettings {
            journal: false,
            ..VoiceSettings::default()
        };

        write_managed(&root, &settings).expect("managed voice config should be writable");
        let saved = fs::read_to_string(&config).unwrap();
        assert!(saved.contains("voice_only=1"));
        assert!(saved.contains("journal=0"));
        assert!(read_managed(&root).unwrap().eq(&settings));

        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn refuses_to_change_an_unmanaged_runtime_config() {
        let root = std::env::temp_dir().join(format!(
            "sigil-voice-settings-unmanaged-{}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .expect("clock should be after Unix epoch")
                .as_nanos()
        ));
        let config = root.join("pst_forever/pst_forever.ini");
        fs::create_dir_all(config.parent().expect("config parent should exist")).unwrap();
        fs::write(&config, "[voice]\njournal=1\n").unwrap();

        let result = read_managed(&root);

        assert!(result.is_err());
        fs::remove_dir_all(root).unwrap();
    }
}
