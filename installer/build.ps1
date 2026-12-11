param(
    [string]$SourceDir = (Join-Path $PSScriptRoot "..\packaging-output\Phylax"),
    [string]$OutputDir = (Join-Path $PSScriptRoot "..\installer-output"),
    [string]$AppVersion = "",
    [switch]$Sign
)

<#
.SYNOPSIS
  Build installer/Phylax-Setup.exe from the ALREADY-BUILT portable folder.

.DESCRIPTION
  Thin Inno Setup 6.x wrapper: it compiles installer/phylax.iss against the
  portable output of packaging/build_windows.ps1. It never invokes
  PyInstaller itself (a second build would risk shipping a different binary
  than the verified portable); it fails fast when Phylax.exe is missing.
#>

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$sourcePath = if ([System.IO.Path]::IsPathRooted($SourceDir)) { $SourceDir } else { Join-Path $root $SourceDir }
$outputPath = if ([System.IO.Path]::IsPathRooted($OutputDir)) { $OutputDir } else { Join-Path $root $OutputDir }
$iss = Join-Path $root "installer\phylax.iss"

if (-not (Test-Path -LiteralPath $iss)) {
    throw "Installer script not found: $iss"
}

# The portable payload must already exist: this script wraps it, never rebuilds it.
$portableExe = Join-Path $sourcePath "Phylax.exe"
if (-not (Test-Path -LiteralPath $portableExe)) {
    throw "Portable output not found: $portableExe. Run packaging/build_windows.ps1 first; the installer bundles the same verified binary."
}

if ([string]::IsNullOrWhiteSpace($AppVersion)) {
    # Single source of truth: APP_VERSION in the application (== pyproject version).
    $mainWindow = Get-Content (Join-Path $root "phylax\gui\main_window.py") -Raw
    $match = [regex]::Match($mainWindow, 'APP_VERSION\s*=\s*"([^"]+)"')
    if (-not $match.Success) {
        throw "Unable to determine APP_VERSION from phylax/gui/main_window.py"
    }
    $AppVersion = $match.Groups[1].Value
    Write-Host "Detected AppVersion: $AppVersion"
}

$iscc = $null
foreach ($candidate in @(
    "C:\Program Files (x86)\Inno Setup 6\iscc.exe",
    "C:\Program Files\Inno Setup 6\iscc.exe"
)) {
    if (Test-Path -LiteralPath $candidate) { $iscc = $candidate; break }
}
if (-not $iscc) {
    $found = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($found) { $iscc = $found.Source }
}
if (-not $iscc) {
    throw "Inno Setup 6 compiler (iscc.exe) not found. Install Inno Setup 6 or add iscc.exe to PATH."
}
Write-Host "Inno compiler: $iscc"

New-Item -ItemType Directory -Force -Path $outputPath | Out-Null
Write-Host "Compiling installer from portable payload: $sourcePath"
Write-Host "Command: $iscc /DAppVersion=$AppVersion /DSourceDir=$sourcePath /O$outputPath $iss"
$isccLog = Join-Path $outputPath "iscc-output.log"
& $iscc "/DAppVersion=$AppVersion" "/DSourceDir=$sourcePath" "/O$outputPath" $iss > $isccLog 2>&1
$code = $LASTEXITCODE
Get-Content -LiteralPath $isccLog
if ($code -ne 0) { throw "iscc failed with exit code $code (full output above and in $isccLog)" }

$setup = Join-Path $outputPath "Phylax-Setup.exe"
if (-not (Test-Path -LiteralPath $setup)) {
    throw "Compilation completed but the expected installer was not found: $setup"
}
$setupItem = Get-Item -LiteralPath $setup
Write-Host ""
Write-Host "INSTALLER BUILD SUCCEEDED" -ForegroundColor Green
Write-Host "Installer: $($setupItem.FullName)"
Write-Host "Version: $AppVersion"
Write-Host "Size: $($setupItem.Length) bytes"

if ($Sign) {
    & (Join-Path $root "scripts\sign.ps1") -File $setupItem.FullName
}
