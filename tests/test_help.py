import posixpath
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "phylax" / "help"


def test_academic_help_sources_cover_parameters_formulas_and_limitations():
    required = {
        "index.html": ["S<sub>design</sub>", "N<sub>base</sub>", "No fabricated product data", "quick-help.html"],
        "quick-help.html": ["Five-minute workflow", "Input checklist", "Quick formula card", "Inrush / startup"],
        "ups-parameters.html": ["Protected load", "growth margin", "Peak load", "Redundancy", "IEC 62040-3", "THDi", "PCC", "TDD", "Load inrush and startup events", "aggregate current", "startup PF"],
        "battery-parameters.html": ["Peukert", "End voltage per cell", "DC voltage", "Aging factor", "IEEE 485", "Startup/inrush energy", "C-rate", "voltage sag", "Avoid double-counting"],
        "standards.html": ["IEEE 519-2022", "IEC 62040-3", "IEEE 485", "does not"],
        "product-evidence.html": ["Exact operating points", "Exact overload points", "site-condition confirmation", "schema documentation"],
    }
    for filename, phrases in required.items():
        text = (HELP / filename).read_text(encoding="utf-8")
        for phrase in phrases:
            assert phrase in text, (filename, phrase)


def test_html_help_project_lists_all_topics_and_packaging_bundles_help():
    project = (HELP / "Phylax_Help.hhp").read_text(encoding="utf-8")
    for filename in ("index.html", "quick-help.html", "ups-parameters.html", "battery-parameters.html", "standards.html", "product-evidence.html", "styles.css"):
        assert filename in project
        assert (HELP / filename).is_file()
    extension_topics = (
        "extension/motor-parameters.html",
        "extension/cable-parameters.html",
        "extension/transformer-parameters.html",
        "extension/ats-parameters.html",
        "extension/capacitor-parameters.html",
        "extension/harmonic-parameters.html",
    )
    contents = (HELP / "Phylax_Help.hhc").read_text(encoding="utf-8")
    index = (HELP / "Phylax_Help.hhk").read_text(encoding="utf-8")
    for topic in extension_topics:
        assert topic in project, f"CHM project does not compile {topic}"
        assert (HELP / topic).is_file(), topic
        assert f'VALUE="{topic}"' in contents, f"CHM contents omit {topic}"
        assert f'VALUE="{topic}"' in index, f"CHM index omits {topic}"
    for relative in ("build/phylax.spec", "packaging/phylax.spec"):
        assert '"phylax/help"' in (ROOT / relative).read_text(encoding="utf-8")
    assert "help/*.chm" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_html_help_links_anchors_and_chm_maps_resolve():
    pages = {
        path.relative_to(HELP).as_posix(): path.read_text(encoding="utf-8")
        for path in HELP.rglob("*.html")
    }
    assets = {path.relative_to(HELP).as_posix() for path in HELP.rglob("*.css")}
    for filename, text in pages.items():
        targets = re.findall(r'(?:href|src)="([^"]+)"', text)
        for target in targets:
            if target.startswith(("http:", "https:", "mailto:")):
                continue
            path_part, _, anchor = unquote(target).partition("#")
            if not path_part:
                assert anchor in re.findall(r'\bid="([^"]+)"', text), (filename, target)
                continue
            resolved = posixpath.normpath(str(PurePosixPath(filename).parent / path_part))
            assert resolved in pages or resolved in assets, (filename, target)
            if anchor:
                assert resolved in pages, (filename, target)
                assert anchor in re.findall(r'\bid="([^"]+)"', pages[resolved]), (filename, target)
    project = (HELP / "Phylax_Help.hhp").read_text(encoding="utf-8")
    for filename in pages:
        assert filename in project
    for map_name in ("Phylax_Help.hhc", "Phylax_Help.hhk"):
        mapping = (HELP / map_name).read_text(encoding="utf-8")
        for target in re.findall(r'VALUE="([^"]+\.html(?:#[^"]+)?)"', mapping):
            path_part, _, anchor = unquote(target).partition("#")
            assert path_part in pages, (map_name, target)
            if anchor:
                assert anchor in re.findall(r'\bid="([^"]+)"', pages[path_part]), (map_name, target)


def test_compiled_chm_is_present_and_has_valid_container_signature():
    chm = HELP / "Phylax_Help.chm"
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
