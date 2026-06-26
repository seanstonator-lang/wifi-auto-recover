$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$src = Join-Path $root "src"
$output = Join-Path $root "WiFiAutoRecoverSetup.ps1"

$coreBytes = [IO.File]::ReadAllBytes((Join-Path $src "wifi_auto_recover.py"))
$uiBytes = [IO.File]::ReadAllBytes((Join-Path $src "wifi_auto_recover_ui.py"))
$coreB64 = [Convert]::ToBase64String($coreBytes)
$uiB64 = [Convert]::ToBase64String($uiBytes)

$template = @'
param(
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"

$CoreSourceBase64 = "__CORE_B64__"
$UiSourceBase64 = "__UI_B64__"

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
        throw "Python install finished, but Python is not on PATH yet. Restart Windows, then run this installer again."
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

if ($env:OS -ne "Windows_NT") {
    throw "This installer only works on Windows."
}

$python = Find-Python
if (-not $python) {
    $python = Install-Python
}

Write-Step "Installing Wi-Fi Auto Recover"
$installDir = Join-Path $env:LOCALAPPDATA "WifiAutoRecover"
New-Item -ItemType Directory -Force -Path $installDir | Out-Null

[IO.File]::WriteAllBytes((Join-Path $installDir "wifi_auto_recover.py"), [Convert]::FromBase64String($CoreSourceBase64))
[IO.File]::WriteAllBytes((Join-Path $installDir "wifi_auto_recover_ui.py"), [Convert]::FromBase64String($UiSourceBase64))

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
Write-Host "Open Wi-Fi Auto Recover from the Desktop shortcut or Start Menu."

if (-not $NoLaunch) {
    Write-Step "Launching Wi-Fi Auto Recover"
    Start-Process -FilePath $launcher -WorkingDirectory $installDir
}
'@

$setup = $template.Replace("__CORE_B64__", $coreB64).Replace("__UI_B64__", $uiB64)
Set-Content -LiteralPath $output -Value $setup -Encoding ASCII
Write-Host "Wrote $output"
