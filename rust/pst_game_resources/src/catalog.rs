use std::path::Path;

use crate::error::Result;
use crate::{key, tlk};

pub fn json(root: &Path) -> Result<String> {
    let resources = key::voice_resources(root)?;
    key::validate_voice_archive(root)?;
    let labels = tlk::labels(root)?;
    let mut output = String::from("[");
    for (index, name) in resources.keys().enumerate() {
        if index > 0 {
            output.push(',');
        }
        output.push_str("{\"id\":");
        push_json_string(name, &mut output);
        output.push_str(",\"text\":");
        push_json_string(
            labels.get(name).map(String::as_str).unwrap_or(""),
            &mut output,
        );
        output.push('}');
    }
    output.push(']');
    Ok(output)
}

pub(crate) fn push_json_string(value: &str, output: &mut String) {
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
