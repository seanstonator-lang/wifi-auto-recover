@echo off
setlocal

set "ROOT=%~dp0"
set "UNINSTALLER=%ROOT%installer\uninstall.ps1"

if not exist "%UNINSTALLER%" (
    echo Could not find installer\uninstall.ps1.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%UNINSTALLER%"
pause
