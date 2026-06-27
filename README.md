# Wi-Fi Auto Recover

Wi-Fi Auto Recover is a small Windows utility for people whose router or Wi-Fi connection sometimes gets stuck as connected but unusable. It watches your Wi-Fi, and when Internet checks fail it can forget and reconnect the current network.

## Easy Install

The easiest option is to download `WiFiAutoRecoverSetup.bat` from the latest release and double-click it.

If Windows asks whether you trust the file, choose `More info`, then `Run anyway`.

The `.bat` installer keeps the window open so you can see whether the install worked.

If you prefer PowerShell, you can download `WiFiAutoRecoverSetup.ps1`, right-click it, and choose `Run with PowerShell`.

If you downloaded the source ZIP instead:

1. Click the green `Code` button on GitHub.
2. Click `Download ZIP`.
3. Right-click the ZIP and choose `Extract All`.
4. Open the extracted folder.
5. Double-click `INSTALL.bat`.

The installer will:

- install Python with `winget` if Python is missing
- copy the app to `%LOCALAPPDATA%\WifiAutoRecover`
- create Desktop and Start Menu shortcuts
- launch the UI

The app uses only built-in Python and Windows features. It does not need any `pip install` packages.

## How To Use

1. Pick your Wi-Fi network.
2. Type the Wi-Fi password.
3. Click `Save Profile`.
4. Click `Start Gaming Monitor`.

The default gaming settings check every 2 seconds and recover after 1 failed Internet check.

## Important

Generated Wi-Fi profile XML files may contain the Wi-Fi password. They are stored under:

```text
C:\ProgramData\WifiAutoRecover\profiles
```

Keep that folder private.

## Uninstall

Double-click `UNINSTALL.bat`.

## Manual Run

If Python is already installed, you can also run:

```powershell
py -3 .\src\wifi_auto_recover_ui.py
```

## Maintainers

To rebuild the single-file setup script after editing source files:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\build_setup.ps1
```

To publish this folder to GitHub from Windows, double-click:

```text
PUBLISH_TO_GITHUB.bat
```

It installs GitHub CLI if needed, asks you to log in, creates a public repo named `wifi-auto-recover`, pushes the code, and creates a release containing `WiFiAutoRecoverSetup.ps1`.
