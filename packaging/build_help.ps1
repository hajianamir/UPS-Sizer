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
    $command = Get-Command chmcmd -ErrorAction SilentlyContinue
    if ($command) { $CompilerPath = $command.Source }
}
if (-not $CompilerPath) { throw "No CHM compiler found. Install HTML Help Workshop (hhc.exe) or Free Pascal (chmcmd), or pass -CompilerPath." }

Write-Host "Compiling HTML Help with $CompilerPath"
& $CompilerPath $project
if ($LASTEXITCODE -ne 0) { throw "CHM compiler failed with exit code $LASTEXITCODE" }

$compiled = Join-Path $HelpSource "UPS_Sizer_Help.chm"
if (-not (Test-Path $compiled)) { throw "Compiler did not create $compiled" }
$fullOutput = [System.IO.Path]::GetFullPath($OutputPath)
New-Item -ItemType Directory -Force -Path (Split-Path $fullOutput) | Out-Null
Copy-Item $compiled $fullOutput -Force
Write-Host "CHM HELP BUILD SUCCEEDED: $fullOutput"
