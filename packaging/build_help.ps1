[CmdletBinding()]
param(
    [string]$HelpSource = (Join-Path $PSScriptRoot "..\ups_sizer\help"),
    [string]$OutputPath = (Join-Path $HelpSource "UPS_Sizer_Help.chm"),
    [string]$CompilerPath = ""
)

$ErrorActionPreference = "Stop"
$project = Join-Path $HelpSource "UPS_Sizer_Help.hhp"
if (-not (Test-Path $project)) { throw "HTML Help project not found: $project" }

if (-not $CompilerPath) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\HTML Help Workshop\hhc.exe",
        "$env:ProgramFiles\HTML Help Workshop\hhc.exe"
    )
    $CompilerPath = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $CompilerPath) {
    $command = Get-Command hhc.exe, chmcmd -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { $CompilerPath = $command.Source }
}
if (-not $CompilerPath) { throw "No CHM compiler found. Install HTML Help Workshop (hhc.exe) or Free Pascal (chmcmd), or pass -CompilerPath." }

$compiled = Join-Path $HelpSource "UPS_Sizer_Help.chm"
if (Test-Path $compiled) { Remove-Item $compiled -Force }
Write-Host "Compiling HTML Help with $CompilerPath"
$compilerOutput = & $CompilerPath $project 2>&1
$compilerExit = $LASTEXITCODE
$compilerOutput | ForEach-Object { Write-Host $_ }
$compilerOutput | Set-Content (Join-Path $HelpSource "chm-build.log") -Encoding UTF8
if ($compilerExit -ne 0) {
    Write-Warning "CHM compiler returned exit code $compilerExit; validating whether a fresh CHM was produced."
}
if (-not (Test-Path $compiled)) {
    $details = ($compilerOutput | Out-String).Trim()
    throw "Compiler did not create $compiled (exit code $compilerExit).`n$details"
}
$fullOutput = [System.IO.Path]::GetFullPath($OutputPath)
if (-not [string]::Equals([System.IO.Path]::GetFullPath($compiled), $fullOutput, [System.StringComparison]::OrdinalIgnoreCase)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $fullOutput) | Out-Null
    Copy-Item $compiled $fullOutput -Force
}
Write-Host "CHM HELP BUILD SUCCEEDED: $fullOutput"
