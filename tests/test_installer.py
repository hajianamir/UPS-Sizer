"""Installer/packaging contract: thin Inno wrapper around the same portable.

Static verification of ``installer/phylax.iss``, ``installer/build.ps1``,
``scripts/sign.ps1``, the wizard art, and the version/icon consistency
between the application, the specs, and the installer. The installer must
never run PyInstaller again and must never fetch or bundle Python, drivers,
or third-party runtimes.
"""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ISS = ROOT / "installer" / "phylax.iss"
BUILD_PS1 = ROOT / "installer" / "build.ps1"
SIGN_PS1 = ROOT / "scripts" / "sign.ps1"
APP_ID = "{1A51358F-EC57-4648-A4CF-6146D7DB1F59}"

FORBIDDEN_PAYLOAD_WORDS = (
    "python", "pip install", "pyinstaller", "vcredist", "dotnet", ".net",
    "driver", "jre", "jdk", "http://", "https://",
)


def _app_version() -> str:
    source = (ROOT / "phylax" / "gui" / "main_window.py").read_text(encoding="utf-8")
    return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', source).group(1)


def test_installer_files_exist():
    for path in (ISS, BUILD_PS1, SIGN_PS1,
                 ROOT / "installer" / "LICENSE.txt",
                 ROOT / "installer" / "wizard.bmp",
                 ROOT / "installer" / "wizard-small.bmp",
                 ROOT / "LICENSES.md"):
        assert path.is_file(), path


def test_app_id_is_stable_and_versions_agree():
    iss = ISS.read_text(encoding="utf-8")
    assert f"AppId={{{APP_ID}}}" in iss  # Inno doubles literal braces
    # /D overrides are processed before the script: defaults must be guarded.
    assert "#ifndef AppVersion" in iss
    assert "#ifndef SourceDir" in iss
    app_version = _app_version()
    with (ROOT / "pyproject.toml").open("rb") as handle:
        assert tomllib.load(handle)["project"]["version"] == app_version
    assert f'#define AppVersion "{app_version}"' in iss


def test_installer_supports_per_machine_and_per_user_modes():
    iss = ISS.read_text(encoding="utf-8")
    assert "PrivilegesRequired=admin" in iss
    assert "PrivilegesRequiredOverridesAllowed=dialog" in iss
    for token in ("{autopf}", "{autoprograms}", "{autodesktop}"):
        assert token in iss, token
    assert "ArchitecturesInstallIn64BitMode" in iss
    assert "UsePreviousAppDir=yes" in iss


def _iss_code() -> str:
    """ISS source without `;` line comments and `{ }` block comments."""
    text = re.sub(r"\{[^}]*\}", "", ISS.read_text(encoding="utf-8"))
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(";"))


def _ps1_code(path: Path) -> str:
    """PowerShell source without `<# #>` blocks and `#` line comments."""
    text = re.sub(r"<#.*?#>", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def test_installer_bundles_no_python_drivers_or_runtimes():
    payload = _iss_code().lower()
    for word in FORBIDDEN_PAYLOAD_WORDS:
        assert word not in payload, word


def test_installer_wraps_portable_output_and_prompts_on_uninstall():
    iss = ISS.read_text(encoding="utf-8")
    assert 'Source: "{#SourceDir}' in iss
    assert "Excludes:" in iss and ".lnk" in iss
    assert "CurUninstallStepChanged" in iss
    assert "Keep your Phylax projects and settings?" in iss
    # Desktop icon is an explicit opt-in task, not forced.
    assert 'Name: "{autodesktop}\\Phylax"' in iss
    assert "Tasks: desktopicon" in iss
    # Launch-after-install never blocks silent installs.
    assert "skipifsilent" in iss
    # /SUPPRESSMSGBOXES does not silence [Code] MsgBox calls, so the settings
    # prompt must sit behind an UninstallSilent() guard or silent uninstalls
    # hang forever on the modal dialog (proven by CI run 48646619463).
    code = _iss_code()
    guard = code.index("UninstallSilent()")
    prompt = code.index("MsgBox(")
    assert guard < prompt


def test_installer_branding_is_consistent():
    iss = ISS.read_text(encoding="utf-8")
    # Paths are relative to installer/ (Inno SourceDir default); both must resolve.
    assert "SetupIconFile=..\\assets\\app.ico" in iss
    assert (ROOT / "assets" / "app.ico").is_file()
    assert "UninstallDisplayIcon={app}\\Phylax.exe" in iss
    assert "LicenseFile=LICENSE.txt" in iss
    assert (ROOT / "installer" / "LICENSE.txt").is_file()
    assert "WizardImageFile=wizard.bmp" in iss
    assert "WizardSmallImageFile=wizard-small.bmp" in iss
    assert "OutputBaseFilename=Phylax-Setup" in iss
    for name in ("wizard.bmp", "wizard-small.bmp"):
        data = (ROOT / "installer" / name).read_bytes()
        assert data[:2] == b"BM", name
    license_text = (ROOT / "installer" / "LICENSE.txt").read_text(encoding="utf-8")
    assert "preliminary engineering-screening software" in license_text
    assert "Lucide" in license_text and "SIL Open Font License" in license_text


def test_build_script_reuses_portable_output_without_rebuilding():
    script = BUILD_PS1.read_text(encoding="utf-8")
    assert "Phylax.exe" in script
    assert "Run packaging/build_windows.ps1 first" in script
    assert "iscc" in script
    assert "/DAppVersion=" in script and "APP_VERSION" in script
    assert "INSTALLER BUILD SUCCEEDED" in script
    lowered = _ps1_code(BUILD_PS1).lower()
    assert "pyinstaller" not in lowered
    assert "pip install" not in lowered


def test_installer_verification_proves_byte_identity_with_portable():
    script = (ROOT / "packaging" / "verify_installer.ps1").read_text(encoding="utf-8")
    assert "PortableExe" in script
    assert "Get-FileHash" in script
    assert "Installed exe differs from the portable exe" in script
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert workflow.count("-PortableExe") == 2  # build job and clean-VM job


def test_sign_script_supports_optional_authenticode_signing():
    script = SIGN_PS1.read_text(encoding="utf-8")
    assert "signtool" in script.lower()
    assert "PHYLAX_CERT_THUMBPRINT" in script
    assert "timestamp" in script.lower()
    assert "sha256" in script.lower()
