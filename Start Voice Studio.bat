@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv-voices\Scripts\python.exe" (
    echo ERROR: The .venv-voices environment is missing.
    echo Prepare it by following README.md, then run this file again.
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_voice_studio.ps1" -Port 8765
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo The voice studio stopped with an error.
    pause
)

exit /b %EXIT_CODE%
