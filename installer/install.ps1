param(
    [string]$SourceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "==> $Message"
}

function Find-Python {
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        return @{ Exe = $py.Source; Args = @("-3") }
    }

    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python) {
        return @{ Exe = $python.Source; Args = @() }
    }

    return $null
}

function Update-PathFromRegistry {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = @($machinePath, $userPath) -join ";"
}

function Install-Python {
    Write-Step "Python was not found"

    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "Python is required, and winget is not available. Install Python from https://www.python.org/downloads/ and check 'Add python.exe to PATH'."
    }

    Write-Step "Installing Python with winget"
    $packages = @("Python.Python.3.14", "Python.Python.3.13", "Python.Python.3.12")
    foreach ($package in $packages) {
        & $winget.Source install --id $package --source winget --accept-source-agreements --accept-package-agreements | Out-Host
        if ($LASTEXITCODE -eq 0) {
            break
        }
    }

    Update-PathFromRegistry
    $python = Find-Python
    if (-not $python) {
        throw "Python install finished, but Python is not on PATH yet. Restart Windows, then run INSTALL.bat again."
    }
    return $python
}

function New-Shortcut {
    param(
        [string]$Path,
        [string]$TargetPath,
        [string]$Arguments,
        [string]$WorkingDirectory,
        [string]$Description
    )

    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($Path)
    $shortcut.TargetPath = $TargetPath
    $shortcut.Arguments = $Arguments
    $shortcut.WorkingDirectory = $WorkingDirectory
    $shortcut.Description = $Description
    $shortcut.Save()
}

$source = Resolve-Path -LiteralPath $SourceRoot
$srcDir = Join-Path $source "src"
if (-not (Test-Path -LiteralPath (Join-Path $srcDir "wifi_auto_recover_ui.py"))) {
    throw "Could not find src\wifi_auto_recover_ui.py. Extract the whole ZIP, then run INSTALL.bat again."
}

if ($env:OS -ne "Windows_NT") {
    throw "This installer only works on Windows."
}

$python = Find-Python
if (-not $python) {
    $python = Install-Python
}

Write-Step "Installing app files"
$installDir = Join-Path $env:LOCALAPPDATA "WifiAutoRecover"
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
Copy-Item -LiteralPath (Join-Path $srcDir "wifi_auto_recover.py") -Destination $installDir -Force
Copy-Item -LiteralPath (Join-Path $srcDir "wifi_auto_recover_ui.py") -Destination $installDir -Force

$launcher = Join-Path $installDir "Start Wi-Fi Auto Recover.bat"
$pythonExe = $python.Exe
$pythonArgs = ($python.Args -join " ")
$uiScript = Join-Path $installDir "wifi_auto_recover_ui.py"
@"
@echo off
cd /d "$installDir"
start "Wi-Fi Auto Recover" "$pythonExe" $pythonArgs "$uiScript"
"@ | Set-Content -LiteralPath $launcher -Encoding ASCII

Write-Step "Creating shortcuts"
$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$programs = [Environment]::GetFolderPath("Programs")
$startMenuDir = Join-Path $programs "Wi-Fi Auto Recover"
New-Item -ItemType Directory -Force -Path $startMenuDir | Out-Null

New-Shortcut `
    -Path (Join-Path $desktop "Wi-Fi Auto Recover.lnk") `
    -TargetPath $launcher `
    -Arguments "" `
    -WorkingDirectory $installDir `
    -Description "Open Wi-Fi Auto Recover"

New-Shortcut `
    -Path (Join-Path $startMenuDir "Wi-Fi Auto Recover.lnk") `
    -TargetPath $launcher `
    -Arguments "" `
    -WorkingDirectory $installDir `
    -Description "Open Wi-Fi Auto Recover"

Write-Step "Installed to $installDir"
Write-Host "Open it from the Desktop shortcut or Start Menu."

if (-not $NoLaunch) {
    Write-Step "Launching Wi-Fi Auto Recover"
    Start-Process -FilePath $launcher -WorkingDirectory $installDir
}
