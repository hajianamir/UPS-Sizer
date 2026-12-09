param(
    [string]$Python = "py",
    [string]$Spec = (Join-Path $PSScriptRoot "..\build\ups_sizer.spec"),
    [switch]$SkipInstall,
    [switch]$CreateShortcut,
    [switch]$Verify
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$specPath = if ([System.IO.Path]::IsPathRooted($Spec)) { $Spec } else { Join-Path $root $Spec }
$exe = Join-Path $root "dist\UPSSizer.exe"
$shortcut = Join-Path $root "dist\UPSSizer.lnk"

if ($Python -eq "py" -and -not (Get-Command py -ErrorAction SilentlyContinue)) {
    if (Get-Command python -ErrorAction SilentlyContinue) { $Python = "python" }
}

Push-Location $root
try {
    Write-Host "Python: $Python"
    & $Python --version
    if ($LASTEXITCODE -ne 0) { throw "Unable to run Python interpreter '$Python'." }

    if (-not $SkipInstall) {
        Write-Host "Installing UPS Sizer and packaging dependencies..."
        # The Scripts directory is intentionally not required on PATH because all
        # commands below use `python -m`. Suppress only that benign pip notice.
        $pipArgs = @("-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "-e", ".[dev,packaging]")
        & $Python @pipArgs
        if ($LASTEXITCODE -ne 0) { throw "pip install failed with exit code $LASTEXITCODE" }
    }

    Write-Host "Building one-file windowed executable with PyInstaller..."
    $pyinstallerArgs = @("-m", "PyInstaller", "--noconfirm", "--clean", $specPath)
    & $Python @pyinstallerArgs
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

    if (-not (Test-Path -LiteralPath $exe)) {
        throw "Build completed but the expected executable was not found: $exe"
    }
    $executable = Get-Item -LiteralPath $exe
    Write-Host ""
    Write-Host "BUILD SUCCEEDED" -ForegroundColor Green
    Write-Host "Executable: $($executable.FullName)"
    Write-Host "Size: $($executable.Length) bytes"

    if ($CreateShortcut) {
        Write-Host "Creating desktop shortcut next to the executable..."
        & (Join-Path $PSScriptRoot "create_shortcut.ps1") -Executable $executable.FullName -ShortcutPath $shortcut
    }

    if ($Verify) {
        Write-Host "Running packaged smoke, GUI, and shortcut-target verification..."
        $verificationArgs = @{
            Executable      = $executable.FullName
            OutputDirectory = (Join-Path $root "windows-verification")
        }
        if (Test-Path -LiteralPath $shortcut) {
            $verificationArgs.ShortcutPath = $shortcut
        }
        & (Join-Path $PSScriptRoot "verify_windows.ps1") @verificationArgs
    }
}
finally {
    Pop-Location
}
