; Phylax thin installer (Inno Setup 6.x).
;
; This script wraps the SAME single-file PyInstaller output that ships as the
; portable folder (installer/build.ps1 fails unless packaging-output/Phylax/
; already contains the PyInstaller-built Phylax.exe). It never runs
; PyInstaller a second time and never downloads or bundles Python, drivers,
; or third-party runtimes: the payload is the portable folder verbatim
; (minus the build-machine shortcut).
;
; Compile from the repository root with installer/build.ps1, or directly:
;   iscc /DAppVersion=2.0.0 /DSourceDir=packaging-output\Phylax /Oinstaller-output installer\phylax.iss

; Defaults when iscc runs without /D overrides. Command-line /D defines are
; processed BEFORE the script, so these must be #ifndef-guarded — a plain
; #define would silently overwrite the /D value passed by build.ps1.
#ifndef AppVersion
#define AppVersion "2.0.0"
#endif
#ifndef SourceDir
#define SourceDir "packaging-output\Phylax"
#endif

[Setup]
AppId={{1A51358F-EC57-4648-A4CF-6146D7DB1F59}}
AppName=Phylax
AppVersion={#AppVersion}
AppVerName=Phylax {#AppVersion}
AppPublisher=Phylax
DefaultDirName={autopf}\Phylax
DefaultGroupName=Phylax
UsePreviousAppDir=yes
DirExistsWarning=auto
; Dual per-machine / per-user install: admins get Program Files + all-users
; shortcuts, standard users get a per-user install without a UAC prompt.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; NOTE: relative paths below resolve against this script's directory
; (installer/), per Inno's SourceDir default -- not the repository root.
LicenseFile=LICENSE.txt
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\Phylax.exe
WizardStyle=modern
WizardImageFile=wizard.bmp
WizardSmallImageFile=wizard-small.bmp
OutputDir=installer-output
OutputBaseFilename=Phylax-Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardImageStretch=no
DisableProgramGroupPage=yes
UninstallDisplayName=Phylax {#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Additional icons:"

[Files]
; The portable payload verbatim. The build-machine .lnk is excluded (its
; target path only exists on the build agent); shortcuts are created below.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "*.lnk"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\Phylax"; Filename: "{app}\Phylax.exe"
Name: "{autodesktop}\Phylax"; Filename: "{app}\Phylax.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Phylax.exe"; Description: "Launch Phylax"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  DataDirName = 'Phylax';

{ On uninstall, offer to keep the per-user projects/settings (registry theme
  keys plus %APPDATA%\Phylax). Silent uninstalls always keep the data:
  deleting user projects without asking is never the default. NOTE:
  /SUPPRESSMSGBOXES does NOT suppress MsgBox calls in [Code] (only Inno's
  own message boxes), so the silent guard below is mandatory — without it a
  silent uninstall hangs forever on the prompt. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep <> usUninstall then
    Exit;
  if UninstallSilent() then
    Exit;
  DataDir := ExpandConstant('{userappdata}\' + DataDirName);
  if not DirExists(DataDir) then
    Exit;
  if MsgBox(
    'Keep your Phylax projects and settings?' + #13#10 + #13#10 +
    'Choose No to delete ' + DataDir + ' as well.',
    mbConfirmation, MB_YESNO) = IDNO then
    DelTree(DataDir, True, True, True);
end;
