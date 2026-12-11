from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_windows_spec_is_onefile_windowed_with_icon_and_data():
    spec = (ROOT / "build" / "phylax.spec").read_text(encoding="utf-8")
    assert "console=False" in spec
    assert "name='Phylax'" in spec or 'name="Phylax"' in spec
    assert "assets" in spec and "app.ico" in spec
    assert "catalogs" in spec and "resources" in spec


def test_icon_is_valid_and_workflow_builds_windows():
    icon = ROOT / "assets" / "app.ico"
    assert icon.read_bytes().startswith(b"\x00\x00\x01\x00")
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "windows-latest" in workflow
    assert "Phylax.exe" in workflow
    assert "smoke-test" in workflow


def test_packaging_specs_bundle_resvg_and_launcher_freezes_multiprocessing():
    for relative in ("build/phylax.spec", "packaging/phylax.spec"):
        spec = (ROOT / relative).read_text(encoding="utf-8")
        assert 'collect_data_files("resvg_py")' in spec
        assert "run_app.py" in spec
    launcher = (ROOT / "run_app.py").read_text(encoding="utf-8")
    assert "multiprocessing.freeze_support()" in launcher
    builder = (ROOT / "packaging" / "build_windows.ps1").read_text(encoding="utf-8")
    assert '"-m", "PyInstaller"' in builder
    assert "--noconfirm" in builder and "--clean" in builder
    assert "dist\\Phylax.exe" in builder
    assert "BUILD SUCCEEDED" in builder
    verifier = (ROOT / "packaging" / "verify_windows.ps1").read_text(encoding="utf-8")
    assert "help_chm_present" in verifier
    assert "Phylax_Help.chm" in verifier


def test_desktop_verification_script_is_wired_into_packaging():
    script = (ROOT / "packaging" / "manual_desktop_verification.ps1").read_text(encoding="utf-8")
    assert "NonInteractive" in script
    assert "desktop_verification.json" in script
    assert "shortcut_activation" in script and "help_display" in script
    assert "ITSF" in script
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "manual_desktop_verification.ps1" in workflow
    assert "Phylax_Help.chm packaging-output/Phylax/Phylax_Help.chm" in workflow
    assert "Desktop verification evidence (windows-build)" in workflow
    assert "Desktop verification evidence (clean-vm)" in workflow


def test_installer_verification_waits_for_gui_exes_with_bounded_timeout():
    script = (ROOT / "packaging" / "verify_installer.ps1").read_text(encoding="utf-8")
    # GUI-subsystem exes (Inno Setup, Phylax.exe): & returns instantly with a
    # $null $LASTEXITCODE, and an unbounded -Wait once hung CI until timeout.
    assert "Start-Process" in script and "-PassThru" in script
    assert "WaitForExit(" in script
    assert "WaitForExit()" not in script  # no unbounded waits: hang must fail fast
    code = [line for line in script.splitlines()
            if line.strip() and not line.strip().startswith("#")]
    assert not any(line.strip().startswith("& $File") for line in code)
    assert not any(line.strip().startswith("& $installedExe") for line in code)
    assert not any(line.strip().startswith("& $setup") for line in code)
    assert not any(line.strip().startswith("& $uninstaller") for line in code)
    # PowerShell has no function hoisting: helpers must be defined above use.
    lines = script.splitlines()
    stamp_def = next(i for i, line in enumerate(lines) if line.strip().startswith("function Write-Stamp"))
    first_use = next(i for i, line in enumerate(lines) if line.strip().startswith("Write-Stamp "))
    assert stamp_def < first_use
    assert "Wait-ForCondition" in script
    for step in ("Silent install", "Installed-app smoke test", "Silent upgrade",
                 "Silent uninstall", "INSTALLER SILENT VERIFICATION PASSED"):
        assert step in script
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "verify_installer.ps1" in workflow
    assert "Installer verification diagnostics" in workflow
    assert "Clean-VM installer verification diagnostics" in workflow


def test_required_source_layout_exists():
    for relative in [
        "phylax/core/standards.py", "phylax/core/battery.py", "phylax/core/ups.py",
        "phylax/core/redundancy.py", "phylax/core/charger.py", "phylax/core/ventilation.py",
        "phylax/diagrams/curves.py", "phylax/diagrams/sld.py", "phylax/gui/main_window.py",
        "phylax/report/pdf_builder.py", "phylax/validation/rules.py",
        "phylax/catalogs/csb.json", "phylax/catalogs/yuasa.json",
        "phylax/catalogs/enersys.json", "phylax/catalogs/panasonic.json",
        "CONFIRMATION_MANIFEST.md", "packaging/build_windows.ps1",
    ]:
        assert (ROOT / relative).is_file(), relative
