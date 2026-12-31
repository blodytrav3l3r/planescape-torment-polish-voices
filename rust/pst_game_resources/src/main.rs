mod biff;
mod catalog;
mod dialogue;
mod error;
mod key;
mod nameless;
mod resources;
mod responses;
mod tlk;
mod voice_links;

use std::env;
use std::path::Path;
use std::process;

fn run() -> error::Result<()> {
    let arguments: Vec<String> = env::args().skip(1).collect();
    let command = arguments.first().map(String::as_str).unwrap_or_default();
    let expected_arguments = match command {
        "tlk-sounds" => 3,
        "resources" => 4,
        _ => 2,
    };
    if arguments.len() != expected_arguments
        || !matches!(
            command,
            "catalog"
                | "dialogue-refs"
                | "voice-links"
                | "voice-durations"
                | "nameless-samples"
                | "tlk-sounds"
                | "response-structure"
                | "resources"
        )
    {
        return Err(error::fail(
            "Użycie: pst-game-resources <catalog|dialogue-refs|voice-links|voice-durations|nameless-samples|response-structure> <katalog-gry> lub pst-game-resources tlk-sounds <katalog-gry> <locale>",
        ));
    }
    let root = Path::new(&arguments[1]);
    let output = match command {
        "catalog" => catalog::json(root)?,
        "dialogue-refs" => dialogue::json(root)?,
        "voice-links" => voice_links::json(root)?,
        "voice-durations" => biff::durations_json(root)?,
        "nameless-samples" => nameless::json(root)?,
        "tlk-sounds" => {
            if !arguments[2]
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
            {
                return Err(error::fail("Nieprawidłowy język pliku TLK."));
            }
            tlk::sound_index(&root.join("lang").join(&arguments[2]).join("dialog.tlk"))?
        }
        "response-structure" => responses::json(root)?,
        "resources" => {
            let resource_type = arguments[2]
                .parse::<u16>()
                .map_err(|_| error::fail("Nieprawidłowy typ zasobu."))?;
            let signature = decode_hex(&arguments[3])?;
            resources::json(root, resource_type, &signature)?
        }
        _ => unreachable!(),
    };
    println!("{output}");
    Ok(())
}

fn decode_hex(value: &str) -> error::Result<Vec<u8>> {
    if value.len() % 2 != 0 {
        return Err(error::fail("Nieprawidłowy podpis zasobu."));
    }
    value
        .as_bytes()
        .chunks_exact(2)
        .map(|pair| {
            let digits = std::str::from_utf8(pair)
                .map_err(|_| error::fail("Nieprawidłowy podpis zasobu."))?;
            u8::from_str_radix(digits, 16).map_err(|_| error::fail("Nieprawidłowy podpis zasobu."))
        })
        .collect()
}

fn main() {
    if let Err(error) = run() {
        eprintln!("{}", error.0);
        process::exit(1);
    }
}
