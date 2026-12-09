param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$ShortcutPath
)
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($ShortcutPath)
$shortcut.TargetPath = $Executable
$shortcut.WorkingDirectory = Split-Path -Parent $Executable
$shortcut.IconLocation = "$Executable,0"
$shortcut.Description = "UPS Sizer - preliminary UPS and battery engineering screening"
$shortcut.Save()
Write-Output "Created $ShortcutPath"
