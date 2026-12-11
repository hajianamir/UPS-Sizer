param(
    [Parameter(Mandatory = $true)][string]$File,
    [string]$CertThumbprint = $env:PHYLAX_CERT_THUMBPRINT,
    [string]$TimestampServer = "http://timestamp.digicert.com"
)

<#
.SYNOPSIS
  Authenticode-sign a Phylax artifact (installer or portable exe).

.DESCRIPTION
  Uses the Windows SDK signtool with a SHA256 certificate selected by
  thumbprint. When no certificate is configured the script warns and exits 0
  so unsigned local/CI builds keep working; release builds must pass a
  certificate (or set PHYLAX_CERT_THUMBPRINT) to produce signed output.
#>

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $File)) {
    throw "File to sign was not found: $File"
}

if ([string]::IsNullOrWhiteSpace($CertThumbprint)) {
    Write-Warning "PHYLAX_CERT_THUMBPRINT is not set; skipping Authenticode signing for $File."
    exit 0
}

$signtool = $null
$kits = "C:\Program Files (x86)\Windows Kits\10\bin"
if (Test-Path -LiteralPath $kits) {
    $signtool = Get-ChildItem -Path $kits -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
}
if (-not $signtool) {
    $found = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($found) { $signtool = $found.Source }
}
if (-not $signtool) {
    throw "signtool.exe not found. Install the Windows SDK or add signtool.exe to PATH."
}

& $signtool sign /sha1 $CertThumbprint /tr $TimestampServer /td sha256 /fd sha256 /v $File
if ($LASTEXITCODE -ne 0) { throw "signtool failed with exit code $LASTEXITCODE" }
& $signtool verify /pa /v $File
if ($LASTEXITCODE -ne 0) { throw "signtool verify failed with exit code $LASTEXITCODE" }
Write-Host "Signed and verified: $File"
