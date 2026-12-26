from difflib import unified_diff
from pathlib import Path
import subprocess

ROOT = Path.cwd()


def head_text(path: str) -> str:
    return subprocess.check_output(["git", "show", f"HEAD:{path}"], text=True, encoding="utf-8")


def region(text: str, start: str, end: str) -> str:
    first = text.index(start)
    last = text.index(end, first)
    return text[first:last]


def replace_region(base: str, current: str, start: str, end: str) -> str:
    old = region(base, start, end)
    new = region(current, start, end)
    if old not in base:
        raise RuntimeError(f"HEAD region missing: {start}")
    return base.replace(old, new, 1)


paths = {
    "app/server.py": head_text("app/server.py"),
    "web/app.js": head_text("web/app.js"),
    "web/index.html": head_text("web/index.html"),
    "web/styles.css": head_text("web/styles.css"),
}
current = {path: (ROOT / path).read_text(encoding="utf-8") for path in paths}

paths["app/server.py"] = replace_region(
    paths["app/server.py"], current["app/server.py"],
    "def resolve_audio_conversion_lines(", "\ndef converted_variant_filename(",
)
paths["app/server.py"] = replace_region(
    paths["app/server.py"], current["app/server.py"],
    "def start_audio_conversion(", '\n\n@app.get("/api/audio/conversions/{job_id}")',
)
paths["web/app.js"] = replace_region(
    paths["web/app.js"], current["web/app.js"],
    "async function startAudioConversion(", "\nasync function saveAudioOutputSettings(",
)
paths["web/index.html"] = replace_region(
    paths["web/index.html"], current["web/index.html"],
    '<section class="audio-batch-group" aria-labelledby="audioConversionHeading">',
    "\n              </section>",
)
for marker in ('  <link rel="stylesheet" href="/static/styles.css?v=', '  <script src="/static/app.js?v='):
    base_line = next(line for line in paths["web/index.html"].splitlines(keepends=True) if line.startswith(marker))
    current_line = next(line for line in current["web/index.html"].splitlines(keepends=True) if line.startswith(marker))
    paths["web/index.html"] = paths["web/index.html"].replace(base_line, current_line, 1)

css_anchor = next(line for line in paths["web/styles.css"].splitlines(keepends=True) if line.startswith(".audio-batch-group{"))
css_current = current["web/styles.css"]
css_new_line = next(line for line in css_current.splitlines(keepends=True) if line.startswith(".audio-batch-group>small{"))
paths["web/styles.css"] = paths["web/styles.css"].replace(css_anchor, css_anchor + css_new_line, 1)

chunks = []
for path, base in paths.items():
    diff = unified_diff(
        base.splitlines(keepends=True),
        paths[path].splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}", n=3,
    )
    chunks.extend(diff)
patch_text = "".join(chunks)
if not patch_text:
    raise RuntimeError("No feature changes found to stage.")
subprocess.run(["git", "apply", "--cached", "-"], input=patch_text, text=True, check=True)
print("Staged only the missing-OGG conversion feature.")
