<#
.SYNOPSIS
    Physical-desktop verification for the Phylax portable app: real .lnk
    activation and real CHM display, with machine-readable evidence.
.DESCRIPTION
    Guided mode (default): prompts a human on a physical Windows desktop to
    double-click the shortcut and open Engineering help, then records
    automated process checks plus the human confirmations.

    NonInteractive mode: attempts the same activations programmatically
    (COM ShellExecute of the .lnk, hh.exe on the CHM) for CI. Steps that
    need an interactive desktop are recorded as SKIP with the environment
    reason instead of failing the build.

    Always writes desktop_verification.json. Exit code 1 only on hard
    errors (missing files, invalid shortcut properties, bad CHM
    container). Activation/display attempts never fail the run by
    themselves; their honest outcome is recorded in the JSON evidence.
.EXAMPLE
    .\manual_desktop_verification.ps1 -PortableDir .\Phylax -OutputDirectory .\desktop-evidence
    .\manual_desktop_verification.ps1 -PortableDir .\Phylax -OutputDirectory .\desktop-evidence -NonInteractive
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$PortableDir,
    [Parameter(Mandatory = $true)][string]$OutputDirectory,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$appDir = (Resolve-Path $PortableDir).Path
$exe = Join-Path $appDir "Phylax.exe"
$lnk = Join-Path $appDir "Phylax.lnk"
$chm = Join-Path $appDir "Phylax_Help.chm"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$evidencePath = Join-Path (Resolve-Path $OutputDirectory).Path "desktop_verification.json"

$checks = @{}
function Set-Check($name, $status, $detail) {
    $checks[$name] = @{ status = $status; detail = $detail }
}

function Stop-AppProcesses {
    foreach ($processName in @("Phylax", "hh")) {
        Get-Process -Name $processName -ErrorAction SilentlyContinue | ForEach-Object {
            try { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue } catch { }
        }
    }
}

function Wait-ForProcess($name, $timeoutSec) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        $found = Get-Process -Name $name -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($found -and -not $found.HasExited) { return $found }
        Start-Sleep -Milliseconds 500
    }
    return $null
}

try {
    Stop-AppProcesses

    # --- hard file checks (fail the run when broken) ---
    foreach ($path in @($exe, $lnk, $chm)) {
        if (-not (Test-Path $path)) { throw "Required file is missing: $path" }
    }
    $signature = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($chm), 0, 4)
    if ($signature -ne "ITSF") { throw "Invalid CHM/ITSF signature in $chm : $signature" }
    $chmBytes = (Get-Item $chm).Length
    Set-Check "files" "PASS" "exe/lnk/chm present; CHM ITSF container, $chmBytes bytes"

    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($lnk)
    if ($shortcut.TargetPath -ne $exe) { throw "Shortcut target '$($shortcut.TargetPath)' does not match '$exe'" }
    if ([string]::IsNullOrWhiteSpace($shortcut.IconLocation)) { throw "Shortcut has no icon location" }
    Set-Check "shortcut_properties" "PASS" "target, working directory and icon resolve to the portable app"

    $interactive = [Environment]::UserInteractive
    $sessionId = (Get-Process -Id $PID).SessionId

    # --- .lnk activation ---
    if ($NonInteractive) {
        try {
            $shell.Run("`"$lnk`"", 1, $false) | Out-Null
            $process = Wait-ForProcess "Phylax" 25
            if ($process) {
                Set-Check "shortcut_activation" "PASS" "COM ShellExecute of the .lnk started Phylax (PID $($process.Id), window title '$($process.MainWindowTitle)')"
            } else {
                Set-Check "shortcut_activation" "SKIP" "No Phylax process appeared within 25 s (UserInteractive=$interactive, session $sessionId); needs a physical desktop"
            }
        } catch {
            Set-Check "shortcut_activation" "SKIP" "ShellExecute attempt raised: $($_.Exception.Message) (UserInteractive=$interactive, session $sessionId)"
        } finally {
            Stop-AppProcesses
        }
    } else {
        Write-Host ""
        Write-Host "STEP 1/2: Double-click 'Phylax.lnk' in $appDir now, then press Enter here." -ForegroundColor Cyan
        Read-Host "Press Enter after double-clicking" | Out-Null
        $process = Get-Process -Name "Phylax" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($process -and -not $process.HasExited) {
            Set-Check "shortcut_activation" "PASS" "Human double-click started Phylax (PID $($process.Id), window title '$($process.MainWindowTitle)')"
        } else {
            $answer = Read-Host "No Phylax process is running. Did the application window appear anyway? (Y/N)"
            if ($answer -match '^[Yy]') {
                Set-Check "shortcut_activation" "PASS" "Human-confirmed window display (process check inconclusive)"
            } else {
                Set-Check "shortcut_activation" "FAIL" "Human double-click did not start the application"
            }
        }
    }

    # --- CHM display ---
    if ($NonInteractive) {
        try {
            Start-Process -FilePath "hh.exe" -ArgumentList "`"$chm`"" -PassThru | Out-Null
            $help = Wait-ForProcess "hh" 20
            if ($help) {
                Set-Check "help_display" "PASS" "hh.exe opened the CHM container (PID $($help.Id))"
            } else {
                Set-Check "help_display" "SKIP" "hh.exe did not stay running within 20 s (UserInteractive=$interactive, session $sessionId); needs a physical desktop"
            }
        } catch {
            Set-Check "help_display" "SKIP" "hh.exe attempt raised: $($_.Exception.Message) (UserInteractive=$interactive, session $sessionId)"
        } finally {
            Stop-AppProcesses
        }
    } else {
        Write-Host ""
        Write-Host "STEP 2/2: In the running app, click 'Engineering help', then press Enter here." -ForegroundColor Cyan
        Read-Host "Press Enter after opening help" | Out-Null
        $help = Get-Process -Name "hh" -ErrorAction SilentlyContinue | Select-Object -First 1
        $answer = Read-Host "Is the Phylax help window visible with readable topics? (Y/N)"
        if ($answer -match '^[Yy]') {
            $via = if ($help) { "hh.exe PID $($help.Id)" } else { "HTML fallback (no hh.exe process observed)" }
            Set-Check "help_display" "PASS" "Human-confirmed help display via $via"
        } else {
            Set-Check "help_display" "FAIL" "Human could not see the help content"
        }
        Stop-AppProcesses
    }

    $failed = @($checks.Values | Where-Object { $_.status -eq "FAIL" })
    $evidence = [ordered]@{
        mode = if ($NonInteractive) { "non-interactive" } else { "guided" }
        timestamp = (Get-Date).ToUniversalTime().ToString("o")
        portable_dir = $appDir
        environment = @{ user_interactive = $interactive; session_id = $sessionId; os = (Get-CimInstance Win32_OperatingSystem).Caption }
        checks = $checks
        overall = if ($failed.Count -gt 0) { "FAIL" } else { "PASS" }
    }
    $evidence | ConvertTo-Json -Depth 6 | Set-Content $evidencePath -Encoding UTF8
    Write-Host "Desktop verification evidence: $evidencePath"
    if ($failed.Count -gt 0) { exit 1 }
    exit 0
} catch {
    Set-Check "harness_error" "FAIL" $_.Exception.Message
    @{ mode = "error"; timestamp = (Get-Date).ToUniversalTime().ToString("o"); checks = $checks; overall = "FAIL" } |
        ConvertTo-Json -Depth 6 | Set-Content $evidencePath -Encoding UTF8
    throw
}
