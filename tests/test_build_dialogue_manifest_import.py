import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_script_entrypoint_can_import_project_modules_when_run_from_scripts_directory():
    script_path = ROOT / "scripts" / "build_dialogue_manifest.py"
    scripts_directory = script_path.parent
    code = (
        "import runpy, sys; "
        f"root = {str(ROOT)!r}; scripts = {str(scripts_directory)!r}; script = {str(script_path)!r}; "
        "sys.path = [scripts] + [entry for entry in sys.path if entry and "
        "__import__('pathlib').Path(entry).resolve() != __import__('pathlib').Path(root).resolve()]; "
        "runpy.run_path(script, run_name='manifest_module'); "
        "from app.game_resources import run_native"
    )
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}

    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=environment, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
