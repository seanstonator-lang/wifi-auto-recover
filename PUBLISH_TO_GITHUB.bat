@echo off
setlocal

set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "PUBLISHER=%ROOT%\installer\publish_to_github.ps1"

if not exist "%PUBLISHER%" (
    echo Could not find installer\publish_to_github.ps1.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%PUBLISHER%" -RepoRoot "%ROOT%"
if %errorlevel% neq 0 (
    echo.
    echo Publishing failed. Read the error above, then run this again.
    pause
    exit /b %errorlevel%
)

pause
