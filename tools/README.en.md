# Local tools

## Available on this computer

| Tool | Status | Purpose |
|---|---|---|
| Python 3.11.9 | Available | Scripts and TTS environment |
| Git 2.56.1 | Available | Project history |
| Git LFS 3.8.1 | Available | Optional large files; not used for raw game or mod assets |
| FFmpeg/FFprobe 8.1.1 | Available | Audio inspection and conversion |
| FFplay | Available | Quick sample playback |

## Installed locally

- VoxCPM2 2.0.3 — the intended local cross-lingual synthesis engine. Each character uses English mod audio as the reference and the Polish line as input. Apache-2.0 weights are downloaded to `.tools/huggingface/`.
- PyTorch 2.11.0 + CUDA 12.8 — installed in `.venv-voices` for the RTX 4090. A compatible NVIDIA driver is required; a system-wide CUDA Toolkit installation is unnecessary.
- WeiDU 250.01 — downloaded from the [official release](https://github.com/The-Mod-Elephant/weidu/releases/tag/v250.01) to `.tools/weidu-v250/WeiDU-Windows/`. The local installer is required to build the ZIP.
- FFmpeg/FFprobe — available for inspection and manual audio conversion. The package compiler uses `soundfile` and `scipy`, already listed in `requirements-lock.txt`.
- Near Infinity 2.4-20260616 — portable Windows package in `.tools/nearinfinity/package`; it includes Java and requires no system installation.

Binary files in `.tools/` are local and ignored by Git.

## Machine configuration

Actual paths are in the Git-ignored `config/local.toml`. A template for other computers is in `config/project.example.toml`.
