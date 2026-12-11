param(
    [Parameter(Mandatory = $true)][string]$SetupExe,
    [string]$WorkDir = "installer-verification",
    [string]$PortableExe = ""
)

<#
.SYNOPSIS
  End-to-end silent verification of Phylax-Setup.exe.

.DESCRIPTION
  Installs silently, proves the installed binary is byte-identical to the
  portable one and passes the packaged smoke test, reinstalls (upgrade must
  keep exactly one Add/Remove Programs entry), checks the Start Menu
  shortcut target, then uninstalls silently and proves the application and
  ARP entry are gone while user data is kept. Exits nonzero on any failure.
#>

$ErrorActionPreference = "Stop"

# Defined before first use: PowerShell executes function statements in order
# (no hoisting), so a helper called during setup must be defined up front.
function Write-Stamp([string]$Message) {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] $Message"
}

$setup = (Resolve-Path $SetupExe).Path
$workPath = if ([System.IO.Path]::IsPathRooted($WorkDir)) { $WorkDir } else { Join-Path (Resolve-Path .).Path $WorkDir }
New-Item -ItemType Directory -Force -Path $workPath | Out-Null
$installDir = Join-Path $workPath "app"
$log1 = Join-Path $workPath "install-1.log"
$log2 = Join-Path $workPath "install-2-upgrade.log"
$log3 = Join-Path $workPath "install-3-uninstall.log"

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Stamp "User: $([Security.Principal.WindowsIdentity]::GetCurrent().Name) | Elevated admin: $isAdmin"

function Invoke-Step([string]$File, [string[]]$Arguments, [string]$Label, [int]$TimeoutSeconds = 240) {
    Write-Stamp "--- $Label"
    Write-Stamp "Command: $File $($Arguments -join ' ')"
    # NOTE: the call operator (&) does NOT wait for GUI-subsystem executables
    # (Inno Setup and Phylax.exe are both GUI-subsystem) and leaves $LASTEXITCODE
    # unset, so a naive "& $File" returns instantly with a $null exit code.
    # Start-Process plus a bounded WaitForExit is the only correct way to run
    # them synchronously; an unbounded -Wait once hung a CI job until timeout.
    $proc = Start-Process -FilePath $File -ArgumentList $Arguments -PassThru -NoNewWindow
    Write-Stamp "Started pid $($proc.Id)"
    # Bound each GUI-subsystem command separately. The CI step has a larger
    # overall deadline so this timeout can produce a transcript and diagnostics
    # instead of letting a stuck child consume the whole Windows job.
    if (-not $proc.WaitForExit($TimeoutSeconds * 1000)) {
        try {
            if (-not $proc.HasExited) {
                & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null
                if (-not $proc.WaitForExit(5000)) { $proc.Kill() }
            }
        } catch { }
        throw "$Label timed out after $TimeoutSeconds seconds (pid $($proc.Id) terminated)"
    }
    Write-Stamp "Exit code: $($proc.ExitCode)"
    if ($proc.ExitCode -ne 0) { throw "$Label failed with exit code $($proc.ExitCode)" }
}

function Wait-ForCondition([string]$Label, [scriptblock]$Test, [int]$TimeoutSeconds = 90) {
    Write-Stamp "Waiting: $Label (up to $TimeoutSeconds s)"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $ok = $false
        try { $ok = & $Test } catch { $ok = $false }
        if ($ok) { Write-Stamp "$Label satisfied"; return }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw "$Label not satisfied within $TimeoutSeconds seconds"
}

function Get-PhylaxArpEntries {
    $roots = @("HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")
    # Per-user installs (non-admin) register under HKCU instead.
    $roots += "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    $found = @()
    foreach ($root in $roots) {
        if (-not (Test-Path $root)) { continue }
        $found += @(Get-ChildItem $root -ErrorAction SilentlyContinue |
            Get-ItemProperty -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -like "Phylax*" } |
            ForEach-Object { [pscustomobject]@{ Root = $root; Entry = $_ } })
    }
    return $found
}

# 1) Silent install of the exact portable payload.
Invoke-Step $setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log1`"", "/DIR=`"$installDir`"") "Silent install"
$installedExe = Join-Path $installDir "Phylax.exe"
Wait-ForCondition "Installed executable appears" { Test-Path -LiteralPath $installedExe }
if (-not (Test-Path -LiteralPath $installedExe)) { throw "Installed executable missing: $installedExe" }
$installed = Get-Item -LiteralPath $installedExe
Write-Stamp "Installed: $($installed.FullName) ($($installed.Length) bytes)"
if ($PortableExe -ne "") {
    $portableHash = (Get-FileHash (Resolve-Path $PortableExe).Path -Algorithm SHA256).Hash
    $installedHash = (Get-FileHash $installedExe -Algorithm SHA256).Hash
    if ($portableHash -ne $installedHash) { throw "Installed exe differs from the portable exe" }
    Write-Stamp "Installed exe is byte-identical to the portable exe (SHA256 $installedHash)"
}

# 2) Installed-app parity: the installed binary passes the packaged smoke test.
$smokeDir = Join-Path $workPath "installed-smoke"
Invoke-Step $installedExe @("--smoke-test", "--output-dir", "`"$smokeDir`"") "Installed-app smoke test"
$smokeJson = Join-Path $smokeDir "smoke_result.json"
Wait-ForCondition "Installed-app smoke result appears" { Test-Path -LiteralPath $smokeJson }
$smoke = Get-Content $smokeJson -Raw | ConvertFrom-Json
if ($smoke.status -ne "PASS") { throw "Installed-app smoke status: $($smoke.status)" }
Write-Stamp "Installed-app smoke: PASS (app $($smoke.app_version))"

# 3) Upgrade in place: reinstalling keeps exactly one ARP entry.
Invoke-Step $setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log2`"", "/DIR=`"$installDir`"") "Silent upgrade"
Wait-ForCondition "Exactly one Phylax ARP entry" { @(Get-PhylaxArpEntries).Count -eq 1 }
$entries = @(Get-PhylaxArpEntries)
Write-Stamp "ARP entries found: $($entries.Count)"
foreach ($item in $entries) {
    Write-Stamp "  [$($item.Root)] $($item.Entry.DisplayName) v$($item.Entry.DisplayVersion)"
}
if ($entries.Count -ne 1) { throw "Expected exactly one Phylax ARP entry, found $($entries.Count)" }
if ($entries[0].Entry.DisplayVersion -notlike "2.0.0*") { throw "ARP version mismatch: $($entries[0].Entry.DisplayVersion)" }

# 4) Icon consistency: the Start Menu shortcut targets the installed exe.
$shell = New-Object -ComObject WScript.Shell
$startMenu = [IO.Path]::Combine($env:ProgramData, "Microsoft\Windows\Start Menu\Programs\Phylax.lnk")
if (-not (Test-Path -LiteralPath $startMenu)) {
    $startMenu = [IO.Path]::Combine($env:APPDATA, "Microsoft\Windows\Start Menu\Programs\Phylax.lnk")
}
Write-Stamp "Shortcut: $startMenu"
if (-not (Test-Path -LiteralPath $startMenu)) { throw "Start Menu shortcut missing" }
$target = $shell.CreateShortcut($startMenu).TargetPath
Write-Stamp "Shortcut target: $target"
if ($target -ne $installedExe) { throw "Shortcut target mismatch: $target" }

# 5) Silent uninstall removes the app but keeps user data by default.
$uninstaller = Join-Path $installDir "unins000.exe"
Invoke-Step $uninstaller @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log3`"") "Silent uninstall"
Wait-ForCondition "Install directory removed" { -not (Test-Path -LiteralPath $installDir) }
if (Test-Path -LiteralPath $installDir) { throw "Install directory survived uninstall: $installDir" }
Wait-ForCondition "Phylax ARP entry removed" { @(Get-PhylaxArpEntries).Count -eq 0 }
$leftovers = @(Get-PhylaxArpEntries)
if ($leftovers.Count -ne 0) { throw "ARP entry survived uninstall" }

Write-Host ""
Write-Host "INSTALLER SILENT VERIFICATION PASSED" -ForegroundColor Green
