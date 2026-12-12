@echo off
setlocal
cd /d "%~dp0"

if not exist "%~dp0VERSION" (
    echo ERROR: The project VERSION file is missing.
    pause
    exit /b 1
)

set /p "PROJECT_VERSION="<"%~dp0VERSION"
if not defined PROJECT_VERSION (
    echo ERROR: The project VERSION file is empty.
    pause
    exit /b 1
)

echo.
echo Planescape Torment Voice Studio v%PROJECT_VERSION%
echo Starting the local web app and API on port 8765, or the next available port.
echo VoxCPM2 is loaded from the app after you enable the model in the interface.
echo.

if not exist ".venv-voices\Scripts\python.exe" (
    echo ERROR: The .venv-voices environment is missing.
    echo Prepare it by following README.md, then run this file again.
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0scripts\run_voice_studio.ps1" -Port 8765
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo The voice studio stopped with an error.
    pause
)

exit /b %EXIT_CODE%
