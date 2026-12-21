"""Automated gate checks for G4 (catalog audit annotations) and G5 (disclaimer consistency)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from phylax.core.busbar import BusbarInput, calculate_busbar
from phylax.core.cable_tray import CableTrayInput, calculate_cable_tray
from phylax.core.conduit import ConduitInput, calculate_conduit
from phylax.core.ground_grid import GroundGridInput, calculate_ground_grid
from phylax.core.protection_coordination import (
    ProtectionCoordinationInput,
    calculate_protection_coordination,
)
from phylax.report.busbar_report import export_busbar_report
from phylax.report.cable_tray_report import export_cable_tray_report
from phylax.report.conduit_report import export_conduit_report
from phylax.report.electrical_screening import DISCLAIMER as REPORT_DISCLAIMER
from phylax.report.ground_grid_report import export_ground_grid_report
from phylax.report.protection_coordination_report import export_protection_coordination_report

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_DISCLAIMER = (
    "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
)

HELP_TOPICS = [
    "phylax/help/extension/conduit-parameters.html",
    "phylax/help/extension/cable-tray-parameters.html",
    "phylax/help/extension/ground-grid-parameters.html",
    "phylax/help/extension/protection-coordination-parameters.html",
    "phylax/help/extension/busbar-parameters.html",
]

CATALOGS = [
    "phylax/catalogs/conduits.json",
    "phylax/catalogs/cable_trays.json",
    "phylax/catalogs/ground_grid.json",
    "phylax/catalogs/protection_devices.json",
    "phylax/catalogs/busbars.json",
]

GUI_PAGES = [
    "phylax/gui/pages/conduit_page.py",
    "phylax/gui/pages/cable_tray_page.py",
    "phylax/gui/pages/ground_grid_page.py",
    "phylax/gui/pages/protection_coordination_page.py",
    "phylax/gui/pages/busbar_page.py",
]


@pytest.mark.parametrize("rel_path", HELP_TOPICS)
def test_g5_help_topics_carry_exact_disclaimer_and_audit_status(rel_path: str) -> None:
    html = (ROOT / rel_path).read_text(encoding="utf-8")
    assert REQUIRED_DISCLAIMER in html
    assert "illustrative, pending licensed verification" in html


@pytest.mark.parametrize("rel_path", GUI_PAGES)
def test_g5_gui_pages_carry_exact_disclaimer(rel_path: str) -> None:
    source = (ROOT / rel_path).read_text(encoding="utf-8")
    assert REQUIRED_DISCLAIMER in source


def test_g5_report_disclaimer_and_engines_and_xlsx_footer(tmp_path: Path) -> None:
    assert REPORT_DISCLAIMER == REQUIRED_DISCLAIMER
    cases = [
        (calculate_conduit(ConduitInput()), export_conduit_report, "cnd.xlsx"),
        (calculate_cable_tray(CableTrayInput()), export_cable_tray_report, "tray.xlsx"),
        (calculate_ground_grid(GroundGridInput()), export_ground_grid_report, "gg.xlsx"),
        (calculate_protection_coordination(ProtectionCoordinationInput()), export_protection_coordination_report, "pc.xlsx"),
        (calculate_busbar(BusbarInput()), export_busbar_report, "bb.xlsx"),
    ]
    for result, exporter, filename in cases:
        assert result["disclaimer"] == REQUIRED_DISCLAIMER
        out = tmp_path / filename
        exporter(out, "xlsx", result)
        wb = load_workbook(out)
        assert wb["Summary"]["A2"].value == REQUIRED_DISCLAIMER


@pytest.mark.parametrize("rel_path", CATALOGS)
def test_g4_catalog_metadata_documents_verification_status(rel_path: str) -> None:
    data = json.loads((ROOT / rel_path).read_text(encoding="utf-8"))
    meta = data["catalog_metadata"]
    assert REQUIRED_DISCLAIMER in meta["disclaimer"]
    assert isinstance(meta.get("verification_status"), dict)
    assert meta["verification_status"]
    assert any("illustrative, pending licensed verification" in v for v in meta["verification_status"].values())


def test_g4_audited_catalog_corrections() -> None:
    conduits = json.loads((ROOT / "phylax/catalogs/conduits.json").read_text(encoding="utf-8"))
    imc_4 = next(r for r in conduits["conduit_types"]["imc_nec"]["sizes"] if r["nominal"] == "4 in")
    assert imc_4["id_mm"] == pytest.approx(105.40)

    gg = json.loads((ROOT / "phylax/catalogs/ground_grid.json").read_text(encoding="utf-8"))
    assert gg["materials"]["ccs_30"]["tm_fusing_c"] == pytest.approx(700.0)

    bb = json.loads((ROOT / "phylax/catalogs/busbars.json").read_text(encoding="utf-8"))
    by_label = {r["label"]: r["cu_rating_a"] for r in bb["bars"]}
    assert by_label["50 × 5 mm"] == pytest.approx(583.0)
    assert by_label["160 × 10 mm"] == pytest.approx(2220.0)
    assert by_label["200 × 10 mm"] == pytest.approx(2690.0)

    pc = json.loads((ROOT / "phylax/catalogs/protection_devices.json").read_text(encoding="utf-8"))
    assert "IEC 60255-3" in pc["curves"]["IEC_LTI"]["label"]
