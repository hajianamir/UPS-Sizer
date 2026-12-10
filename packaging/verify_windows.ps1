param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [string]$ShortcutPath
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$exe = (Resolve-Path $Executable).Path

# Run the packaged executable with an empty dedicated PATH. Windows continues to
# load system DLLs from its normal locations, but no Python command can resolve.
$originalPath = $env:PATH
$originalQtPlatform = $env:QT_QPA_PLATFORM
$originalPythonHome = $env:PYTHONHOME
$originalPythonPath = $env:PYTHONPATH
$originalGuiHook = $env:PHYLAX_GUI_TEST_OUTPUT
$isolatedPath = Join-Path $OutputDirectory "isolated-path"
New-Item -ItemType Directory -Force -Path $isolatedPath | Out-Null
$env:PATH = $isolatedPath
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null
$env:PHYLAX_DATA_DIR = Join-Path $OutputDirectory "user-data"

function Assert-GuiLaunchResult {
    param([Parameter(Mandatory=$true)][string]$Path, [Parameter(Mandatory=$true)][string]$Label)
    if (-not (Test-Path $Path)) { throw "$Label did not produce $Path" }
    $launch = Get-Content $Path -Raw | ConvertFrom-Json
    if ($launch.status -ne "PASS" -or -not $launch.main_window_created -or -not $launch.visible) {
        throw "$Label did not create a visible main window: $($launch | ConvertTo-Json -Compress)"
    }
    if ($launch.platform_name -eq "offscreen") {
        throw "$Label used the offscreen Qt platform instead of the native Windows plugin"
    }
    return $launch
}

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
    $result = Get-Content (Join-Path $smokeOutput "smoke_result.json") -Raw | ConvertFrom-Json
    if ($result.status -ne "PASS") { throw "Packaged smoke result was not PASS" }
    if (-not $result.help_chm_present) { throw "Packaged application did not include Phylax_Help.chm" }
    if (-not $result.help_resolved_exists) { throw "Packaged smoke could not resolve its bundled help file ($($result.help_resolved))" }
    $missingArtifacts = @($result.artifacts.PSObject.Properties | Where-Object { $_.Value -le 0 })
    if ($missingArtifacts.Count -gt 0) { throw "Packaged smoke reported empty artifacts" }

    Write-Host "VERIFY_STAGE gui"
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    $guiOutputDirectory = Join-Path $OutputDirectory "gui-launch"
    $guiOutput = Join-Path $guiOutputDirectory "gui_launch_result.json"
    $gui = Start-Process -FilePath $exe -ArgumentList @("--gui-launch-test", "--output-dir", "`"$guiOutputDirectory`"") -Wait -PassThru -NoNewWindow
    if ($gui.ExitCode -ne 0) {
        $errorPath = Join-Path $guiOutputDirectory "launch_error.txt"
        $detail = if (Test-Path $errorPath) { Get-Content $errorPath -Raw } else { "No launch_error.txt was produced" }
        throw "Packaged GUI launch test failed with exit code $($gui.ExitCode): $detail"
    }
    $guiResult = Assert-GuiLaunchResult -Path $guiOutput -Label "Packaged GUI"
    $missingModules = @(@("ups", "generator", "charger", "solar") | Where-Object { $guiResult.modules_navigated -notcontains $_ })
    if ($missingModules.Count -gt 0) { throw "Packaged GUI did not navigate all modules: $($missingModules -join ', ')" }
    if (-not $guiResult.theme_toggle_restored) { throw "Packaged GUI theme toggle did not restore the original theme" }
    if (-not $guiResult.help_resolved_exists) { throw "Packaged GUI could not resolve its bundled help file ($($guiResult.help_resolved))" }
    $result | Add-Member -NotePropertyName gui_launch -NotePropertyValue "PASS"
    $result | Add-Member -NotePropertyName gui_platform -NotePropertyValue $guiResult.platform_name
    $result | Add-Member -NotePropertyName gui_window_title -NotePropertyValue $guiResult.window_title
    $result | Add-Member -NotePropertyName gui_modules_navigated -NotePropertyValue ($guiResult.modules_navigated -join ",")
    $result | Add-Member -NotePropertyName gui_help_resolved -NotePropertyValue $guiResult.help_resolved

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

        # Headless Windows runners do not reliably execute .lnk files through
        # ShellExecute. Validate the serialized shortcut properties, then launch
        # its exact target normally to confirm startup remains alive.
        if ([string]::IsNullOrWhiteSpace($shortcut.IconLocation)) {
            throw "Shortcut has no icon location"
        }
        $normalShortcut = Start-Process -FilePath $shortcut.TargetPath -WorkingDirectory $shortcut.WorkingDirectory -PassThru
        Start-Sleep -Seconds 5
        if ($normalShortcut.HasExited) { throw "Ordinary shortcut target launch exited during startup" }
        Stop-Process -Id $normalShortcut.Id -Force
        $normalShortcut.WaitForExit()
        $shortcutResult = "PASS"
        $result | Add-Member -NotePropertyName shortcut_target -NotePropertyValue $shortcut.TargetPath
        $result | Add-Member -NotePropertyName shortcut_platform -NotePropertyValue $guiResult.platform_name
        $result | Add-Member -NotePropertyName shortcut_launch_method -NotePropertyValue "validated .lnk target, working directory, and icon; launched exact target"
        $result | Add-Member -NotePropertyName shortcut_normal_launch -NotePropertyValue "PASS"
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
    if ($null -ne $originalPythonHome) { $env:PYTHONHOME = $originalPythonHome } else { Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue }
    if ($null -ne $originalPythonPath) { $env:PYTHONPATH = $originalPythonPath } else { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
    if ($null -ne $originalGuiHook) { $env:PHYLAX_GUI_TEST_OUTPUT = $originalGuiHook } else { Remove-Item Env:PHYLAX_GUI_TEST_OUTPUT -ErrorAction SilentlyContinue }
}
