@echo off
setlocal

set "ROOT=%~dp0"
set "INSTALLER=%ROOT%installer\install.ps1"

if not exist "%INSTALLER%" (
    echo Could not find installer\install.ps1.
    echo Make sure you extracted the whole ZIP before running INSTALL.bat.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%INSTALLER%" -SourceRoot "%ROOT%"
if %errorlevel% neq 0 (
    echo.
    echo Install failed. Please copy the error above and open an issue on GitHub.
    pause
    exit /b %errorlevel%
)

echo.
echo Wi-Fi Auto Recover installed.
pause
