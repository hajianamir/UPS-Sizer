from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_windows_spec_is_onefile_windowed_with_icon_and_data():
    spec = (ROOT / "build" / "ups_sizer.spec").read_text(encoding="utf-8")
    assert "console=False" in spec
    assert "name='UPSSizer'" in spec or 'name="UPSSizer"' in spec
    assert "assets" in spec and "app.ico" in spec
    assert "catalogs" in spec and "resources" in spec


def test_icon_is_valid_and_workflow_builds_windows():
    icon = ROOT / "assets" / "app.ico"
    assert icon.read_bytes().startswith(b"\x00\x00\x01\x00")
    workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
    assert "windows-latest" in workflow
    assert "UPSSizer.exe" in workflow
    assert "smoke-test" in workflow


def test_packaging_specs_bundle_resvg_and_launcher_freezes_multiprocessing():
    for relative in ("build/ups_sizer.spec", "packaging/ups_sizer.spec"):
        spec = (ROOT / relative).read_text(encoding="utf-8")
        assert 'collect_data_files("resvg_py")' in spec
        assert "run_app.py" in spec
    launcher = (ROOT / "run_app.py").read_text(encoding="utf-8")
    assert "multiprocessing.freeze_support()" in launcher
    builder = (ROOT / "packaging" / "build_windows.ps1").read_text(encoding="utf-8")
    assert '"-m", "PyInstaller"' in builder
    assert "--noconfirm" in builder and "--clean" in builder
    assert "dist\\UPSSizer.exe" in builder
    assert "BUILD SUCCEEDED" in builder
    verifier = (ROOT / "packaging" / "verify_windows.ps1").read_text(encoding="utf-8")
    assert "help_chm_present" in verifier
    assert "UPS_Sizer_Help.chm" in verifier


def test_required_source_layout_exists():
    for relative in [
        "ups_sizer/core/standards.py", "ups_sizer/core/battery.py", "ups_sizer/core/ups.py",
        "ups_sizer/core/redundancy.py", "ups_sizer/core/charger.py", "ups_sizer/core/ventilation.py",
        "ups_sizer/diagrams/curves.py", "ups_sizer/diagrams/sld.py", "ups_sizer/gui/main_window.py",
        "ups_sizer/report/pdf_builder.py", "ups_sizer/validation/rules.py",
        "ups_sizer/catalogs/csb.json", "ups_sizer/catalogs/yuasa.json",
        "ups_sizer/catalogs/enersys.json", "ups_sizer/catalogs/panasonic.json",
        "CONFIRMATION_MANIFEST.md", "packaging/build_windows.ps1",
    ]:
        assert (ROOT / relative).is_file(), relative
