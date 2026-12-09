param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$ShortcutPath
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$exe = (Resolve-Path $Executable).Path

function Assert-MainWindow {
    param([Parameter(Mandatory=$true)]$Process, [Parameter(Mandatory=$true)][string]$Label)
    $deadline = (Get-Date).AddSeconds(30)
    do {
        Start-Sleep -Milliseconds 500
        $Process.Refresh()
        if ($Process.HasExited) { throw "$Label exited before creating a window" }
        $handle = $Process.MainWindowHandle
    } while ($handle -eq 0 -and (Get-Date) -lt $deadline)
    if ($handle -eq 0) { throw "$Label did not create a main window within 30 seconds" }
    return $handle
}

$env:UPS_SIZER_DATA_DIR = Join-Path $OutputDirectory "user-data"
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null
$originalQtPlatform = $env:QT_QPA_PLATFORM

# Run the packaged executable with an empty dedicated PATH. Windows continues to
# load system DLLs from its normal locations, but no Python command can resolve.
$originalPath = $env:PATH
$isolatedPath = Join-Path $OutputDirectory "isolated-path"
New-Item -ItemType Directory -Force -Path $isolatedPath | Out-Null
$env:PATH = $isolatedPath
try {
    foreach ($commandName in @("python", "python3", "py")) {
        if (Get-Command $commandName -ErrorAction SilentlyContinue) {
            throw "Python command '$commandName' is still resolvable on the isolated PATH"
        }
    }
    Write-Host "VERIFY_STAGE smoke"
    $smokeOutput = Join-Path $OutputDirectory "smoke"
    $env:QT_QPA_PLATFORM = "offscreen"
    $smoke = Start-Process -FilePath $exe -ArgumentList @("--smoke-test", "--output-dir", "`"$smokeOutput`"") -Wait -PassThru -NoNewWindow
    if ($smoke.ExitCode -ne 0) {
        $errorPath = Join-Path $smokeOutput "smoke_error.txt"
        $detail = if (Test-Path $errorPath) { Get-Content $errorPath -Raw } else { "No smoke_error.txt was produced" }
        throw "Packaged smoke test failed with exit code $($smoke.ExitCode): $detail"
    }
    $result = Get-Content (Join-Path $OutputDirectory "smoke\smoke_result.json") -Raw | ConvertFrom-Json
    if ($result.status -ne "PASS") { throw "Packaged smoke result was not PASS" }
    $missingArtifacts = @($result.artifacts.PSObject.Properties | Where-Object { $_.Value -le 0 })
    if ($missingArtifacts.Count -gt 0) { throw "Packaged smoke reported empty artifacts" }

    # Normal desktop launch uses the Windows platform plugin rather than offscreen.
    Write-Host "VERIFY_STAGE gui"
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    $process = Start-Process -FilePath $exe -PassThru
    $window = Assert-MainWindow -Process $process -Label "Packaged GUI"
    $process.CloseMainWindow() | Out-Null
    Start-Sleep -Seconds 2
    if (-not $process.HasExited) { Stop-Process -Id $process.Id -Force }
    $result | Add-Member -NotePropertyName gui_launch -NotePropertyValue "PASS"
    $result | Add-Member -NotePropertyName gui_main_window_handle -NotePropertyValue $window

    $shortcutResult = "NOT_REQUESTED"
    if ($ShortcutPath) {
        Write-Host "VERIFY_STAGE shortcut"
        $shortcutFile = (Resolve-Path $ShortcutPath).Path
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($shortcutFile)
        if ($shortcut.TargetPath -ne $exe) {
            throw "Shortcut target '$($shortcut.TargetPath)' does not match '$exe'"
        }
        $expectedWorkingDirectory = [System.IO.Path]::GetFullPath((Split-Path -Parent $exe)).TrimEnd('\')
        $actualWorkingDirectory = [System.IO.Path]::GetFullPath($shortcut.WorkingDirectory).TrimEnd('\')
        if ($actualWorkingDirectory -ne $expectedWorkingDirectory) {
            throw "Shortcut working directory does not match the portable application folder"
        }
        $shortcutProcess = Start-Process -FilePath $shortcutFile -PassThru
        $shortcutWindow = Assert-MainWindow -Process $shortcutProcess -Label "Shortcut GUI"
        $shortcutProcess.CloseMainWindow() | Out-Null
        Start-Sleep -Seconds 2
        if (-not $shortcutProcess.HasExited) { Stop-Process -Id $shortcutProcess.Id -Force }
        $shortcutResult = "PASS"
        $result | Add-Member -NotePropertyName shortcut_target -NotePropertyValue $shortcut.TargetPath
        $result | Add-Member -NotePropertyName shortcut_main_window_handle -NotePropertyValue $shortcutWindow
    }
    $result | Add-Member -NotePropertyName path_isolated_from_python -NotePropertyValue $true
    $result | Add-Member -NotePropertyName python_environment_cleared -NotePropertyValue $true
    $result | Add-Member -NotePropertyName shortcut_test -NotePropertyValue $shortcutResult
    $result | ConvertTo-Json -Depth 8 | Set-Content (Join-Path $OutputDirectory "smoke\windows_verification.json") -Encoding UTF8
    Write-Output "WINDOWS_VERIFICATION_PASS"
}
finally {
    $env:PATH = $originalPath
    if ($null -ne $originalQtPlatform) { $env:QT_QPA_PLATFORM = $originalQtPlatform } else { Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue }
}
