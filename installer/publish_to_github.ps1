param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$RepoName = "wifi-auto-recover",
    [switch]$Private
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "==> $Message"
}

function Ensure-Command {
    param(
        [string]$Name,
        [string]$WingetId
    )

    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) {
        return ($command | Select-Object -First 1).Source
    }

    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "$Name was not found, and winget is unavailable. Install $Name manually, then run this again."
    }

    Write-Step "Installing $Name with winget"
    & $winget.Source install --id $WingetId --source winget --accept-source-agreements --accept-package-agreements | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "winget could not install $Name."
    }

    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = @($machinePath, $userPath) -join ";"

    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $command -and $Name -eq "gh.exe") {
        $knownGh = "C:\Program Files\GitHub CLI\gh.exe"
        if (Test-Path -LiteralPath $knownGh) {
            return $knownGh
        }
    }
    if (-not $command) {
        throw "$Name installed, but it is not on PATH yet. Restart PowerShell, then run this again."
    }
    return ($command | Select-Object -First 1).Source
}

$repo = Resolve-Path -LiteralPath $RepoRoot
Set-Location $repo

$git = Ensure-Command -Name "git.exe" -WingetId "Git.Git"
$gh = Ensure-Command -Name "gh.exe" -WingetId "GitHub.cli"

Write-Step "Checking GitHub login"
& $gh auth status
if ($LASTEXITCODE -ne 0) {
    Write-Host "A browser login will open. Choose GitHub.com and HTTPS when asked."
    & $gh auth login -w
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub login failed."
    }
}

if (-not (Test-Path -LiteralPath ".git")) {
    Write-Step "Initializing git repository"
    & $git init
}

& $git add .
& $git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Step "Creating local commit"
    & $git -c user.name="WiFiAutoRecover Installer" -c user.email="installer@example.local" commit -m "Publish Wi-Fi Auto Recover"
}

if (-not (Test-Path -LiteralPath "WiFiAutoRecoverSetup.ps1")) {
    Write-Step "Building standalone setup script"
    powershell -NoProfile -ExecutionPolicy Bypass -File ".\installer\build_setup.ps1"
    & $git add WiFiAutoRecoverSetup.ps1
    & $git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        & $git -c user.name="WiFiAutoRecover Installer" -c user.email="installer@example.local" commit -m "Build standalone setup"
    }
}

$visibility = if ($Private) { "--private" } else { "--public" }
$hasOrigin = (& $git remote) -contains "origin"
if (-not $hasOrigin) {
    Write-Step "Creating GitHub repository $RepoName"
    & $gh repo create $RepoName $visibility --source . --remote origin --push
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create GitHub repository."
    }
} else {
    Write-Step "Pushing to existing origin"
    & $git push -u origin HEAD
}

Write-Step "Creating release with installer download"
& $gh release create v0.1.0 ".\WiFiAutoRecoverSetup.ps1" --title "Wi-Fi Auto Recover v0.1.0" --notes "Download WiFiAutoRecoverSetup.ps1, right-click it, and choose Run with PowerShell."
if ($LASTEXITCODE -ne 0) {
    Write-Host "Release creation may have failed because v0.1.0 already exists. The repository was still pushed."
}

Write-Step "Done"
& $gh repo view --web
