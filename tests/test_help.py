from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "ups_sizer" / "help"


def test_academic_help_sources_cover_parameters_formulas_and_limitations():
    required = {
        "index.html": ["S<sub>design</sub>", "N<sub>base</sub>", "No fabricated product data"],
        "ups-parameters.html": ["Protected load", "growth margin", "Peak load", "Redundancy", "IEC 62040-3", "THDi", "PCC", "TDD"],
        "battery-parameters.html": ["Peukert", "End voltage per cell", "DC voltage", "Aging factor", "IEEE 485"],
        "standards.html": ["IEEE 519-2022", "IEC 62040-3", "IEEE 485", "does not"],
        "product-evidence.html": ["Exact operating points", "Exact overload points", "site-condition confirmation", "schema documentation"],
    }
    for filename, phrases in required.items():
        text = (HELP / filename).read_text(encoding="utf-8")
        for phrase in phrases:
            assert phrase in text, (filename, phrase)


def test_html_help_project_lists_all_topics_and_packaging_bundles_help():
    project = (HELP / "UPS_Sizer_Help.hhp").read_text(encoding="utf-8")
    for filename in ("index.html", "ups-parameters.html", "battery-parameters.html", "standards.html", "product-evidence.html", "styles.css"):
        assert filename in project
        assert (HELP / filename).is_file()
    for relative in ("build/ups_sizer.spec", "packaging/ups_sizer.spec"):
        assert '"ups_sizer/help"' in (ROOT / relative).read_text(encoding="utf-8")
    assert "help/*.chm" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_compiled_chm_is_present_and_has_valid_container_signature():
    chm = HELP / "UPS_Sizer_Help.chm"
    assert chm.is_file()
    data = chm.read_bytes()
    assert data[:4] == b"ITSF"
    assert len(data) > 1024


def test_chm_build_workflow_and_script_exist():
    workflow = (ROOT / ".github" / "workflows" / "help-build.yml").read_text(encoding="utf-8")
    script = (ROOT / "packaging" / "build_help.ps1").read_text(encoding="utf-8")
    assert "html-help-workshop" in workflow
    assert "ITSF" in workflow
    assert "hhc.exe" in script and "chmcmd" in script
