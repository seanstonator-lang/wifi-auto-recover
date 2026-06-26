$ErrorActionPreference = "Stop"

$installDir = Join-Path $env:LOCALAPPDATA "WifiAutoRecover"
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("DesktopDirectory")) "Wi-Fi Auto Recover.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "Wi-Fi Auto Recover"

Remove-Item -LiteralPath $desktopShortcut -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $startMenuDir -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $installDir -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "Wi-Fi Auto Recover was removed."
