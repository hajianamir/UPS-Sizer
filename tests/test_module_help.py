"""Help coverage for the suite overview and the three new-module topics."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "phylax" / "help"


def test_new_module_topics_cover_parameters_formulas_and_limitations():
    required = {
        "suite-overview.html": [".phylax", "Four screening modules", "Module workflow", "conceptual screening drawings"],
        "generator-parameters.html": ["S<sub>start</sub>", "locked-rotor", "NEC 700", "wet-stacking", "dip%", "Fuel estimates"],
        "charger-parameters.html": ["I<sub>charger</sub>", "K × C / H", "NEMA standard", "downtime window", "P<sub>ac</sub>"],
        "solar-parameters.html": ["Peak sun hours", "loss budget", "PV<sub>Wp</sub>", "C<sub>Ah</sub>", "energy balance"],
    }
    for filename, phrases in required.items():
        text = (HELP / filename).read_text(encoding="utf-8")
        for phrase in phrases:
            assert phrase in text, (filename, phrase)


def test_new_module_topics_are_registered_in_project_contents_and_index():
    project = (HELP / "Phylax_Help.hhp").read_text(encoding="utf-8")
    contents = (HELP / "Phylax_Help.hhc").read_text(encoding="utf-8")
    index = (HELP / "Phylax_Help.hhk").read_text(encoding="utf-8")
    for filename in ("suite-overview.html", "generator-parameters.html",
                     "charger-parameters.html", "solar-parameters.html"):
        assert filename in project
        assert filename in contents
        assert (HELP / filename).is_file()
    for keyword in ("voltage dip", "NEMA charger current", "peak sun hours", "phylax workspace"):
        assert keyword in index
