"""Help coverage for the suite overview and the three new-module topics."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "phylax" / "help"


def test_new_module_topics_cover_parameters_formulas_and_limitations():
    required = {
        "suite-overview.html": [".phylax", "Four screening modules", "Module workflow", "conceptual screening drawings"],
        "generator-parameters.html": ["S<sub>start</sub>", "locked-rotor", "NEC 700", "wet-stacking", "dip%", "Fuel estimates",
                                        "ISO 8528", "engine-kW", "starting method", "worst step", "NFPA 110"],
        "charger-parameters.html": ["I<sub>charger</sub>", "K × C / H", "frame rating", "downtime window", "P<sub>ac</sub>",
                                    "NEMA PE 5", "taper", "4:1"],
        "solar-parameters.html": ["Peak sun hours", "loss budget", "PV<sub>Wp</sub>", "C<sub>Ah</sub>", "energy balance",
                                  "On-grid", "DC/AC", "string", "NEC 690", "payback"],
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
    for keyword in ("voltage dip", "charger frame rating", "peak sun hours", "phylax workspace",
                    "ISO 8528 rating class", "on-grid solar", "simple payback", "blank help pages"):
        assert keyword in index
