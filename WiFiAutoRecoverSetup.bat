@echo off
setlocal
title Wi-Fi Auto Recover Setup

set "SETUP_URL=https://github.com/seanstonator-lang/wifi-auto-recover/releases/latest/download/WiFiAutoRecoverSetup.ps1"
set "SETUP_PS1=%TEMP%\WiFiAutoRecoverSetup.ps1"

echo Wi-Fi Auto Recover Setup
echo ==========================
echo.
echo This will install Python if needed, install Wi-Fi Auto Recover,
echo create Desktop and Start Menu shortcuts, and open the app.
echo.

where powershell.exe >nul 2>nul
if %errorlevel% neq 0 (
    echo PowerShell was not found. This installer only works on Windows.
    pause
    exit /b 1
)

echo Downloading installer...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%SETUP_URL%' -OutFile '%SETUP_PS1%' -UseBasicParsing } catch { Write-Host $_; exit 1 }"
if %errorlevel% neq 0 (
    echo.
    echo Download failed. Check your Internet connection and try again.
    pause
    exit /b 1
)

echo.
echo Running installer...
powershell -NoProfile -ExecutionPolicy Bypass -File "%SETUP_PS1%"
if %errorlevel% neq 0 (
    echo.
    echo Install failed. Copy the error above if you need help.
    pause
    exit /b %errorlevel%
)

echo.
echo Done. Wi-Fi Auto Recover should now be on your Desktop and Start Menu.
echo If the app did not open, double-click the Desktop shortcut named Wi-Fi Auto Recover.
pause
