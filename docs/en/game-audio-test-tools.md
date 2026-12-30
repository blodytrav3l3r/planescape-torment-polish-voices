# Capturing game audio for tests

These tools record the default Windows audio output through WASAPI loopback. They do not change game or system volume. The capture contains all audio routed to the default output device, including other applications.

## Setup

Install the test dependencies. `PyAudioWPatch` exposes WASAPI loopback devices on Windows.

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
```

Optionally list available loopback outputs:

```powershell
.\.venv-tests\Scripts\python.exe scripts\capture_game_audio.py --list-devices
```

## Capture a dialogue test

Prepare a dialogue in the game, start the recorder, then return to the game during the countdown. Select a response, wait for the next NPC line, and the recorder will stop after the requested duration. Press `Ctrl+C` to stop early.

```powershell
.\.venv-tests\Scripts\python.exe scripts\capture_game_audio.py `
  --output local-test-captures\dak-kon-59168.wav `
  --seconds 25 `
  --start-delay 5 `
  --strref 59168 `
  --label "Nameless response before the next Dak'kon line"
```

A JSON file is created beside the WAV with UTC time, duration, device, audio parameters, STRREF and test label. Audio sample offsets are relative to the beginning of the WAV file.

## Signal activity report

```powershell
.\.venv-tests\Scripts\python.exe scripts\analyze_game_audio_capture.py `
  local-test-captures\dak-kon-59168.wav `
  --json-out local-test-captures\dak-kon-59168.analysis.json
```

The report lists regions above the default `-48 dBFS` threshold. CLI options can adjust the threshold, window size and short-gap merging. It detects signal only; it **does not identify the speaker or verify dialogue text**. Compare each region with the known Nameless audio file and the dialogue sequence.

Analysis logic can be tested without launching the game or an audio device:

```powershell
python -m pytest tests\test_game_audio_diagnostics.py -q
```

`local-test-captures` is ignored by Git and intended for local diagnostics only.
