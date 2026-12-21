"""Tests for the Conduit / Flexible Conduit Sizing screening module."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from phylax.core.conduit import (
    ConduitCableEntry,
    ConduitInput,
    calculate_conduit,
    load_conduit_catalog,
    size_conduit,
)
from phylax.core.workspace import load_workspace, save_workspace
from phylax.diagrams.new_modules import conduit_diagram
from phylax.report.conduit_report import export_conduit_report
from phylax.validation.conduit_rules import validate_conduit


def test_iec_61386_23_known_answer_fill():
    """Dossier known answer: A_total=108.9 mm2 @ 40% -> ID_min=18.62 mm -> 25 mm flexible."""
    d_eq = math.sqrt(4.0 * 108.9 / math.pi)
    cfg = ConduitInput(
        conduit_type="flexible_iec_61386_23",
        standard_mode="iec_60364_40",
        cables=[ConduitCableEntry(name="Equiv", outer_diameter_mm=d_eq, quantity=1)],
    )
    res = calculate_conduit(cfg)
    assert res["required_area_mm2"] == pytest.approx(272.25, rel=1e-3)
    assert res["min_id_mm"] == pytest.approx(18.62, rel=1e-3)
    assert res["selected_nominal"] == "25 mm"
    assert res["fill_pct"] == pytest.approx(100.0 * 108.9 / (math.pi * 23.2 ** 2 / 4.0), rel=1e-3)
    assert res["pass"] is True
    assert "Preliminary engineering screen" in res["disclaimer"]


def test_nec_three_conductor_jamming_warning():
    """3 identical 8.5 mm cables in 1 in EMT (ID=26.64 mm) -> J=3.13 inside 2.8..3.2."""
    cfg = ConduitInput(
        conduit_type="emt_nec",
        standard_mode="nec_ch9",
        cables=[ConduitCableEntry(name="1C", outer_diameter_mm=8.5, quantity=3)],
    )
    res = size_conduit(cfg)
    assert res["fill_limit_pct"] == 40.0
    assert res["selected_nominal"] == "1 in"
    assert res["jam_ratio"] == pytest.approx(26.64 / 8.5, rel=1e-3)
    assert res["jam_risk"] is True
    assert res["pass"] is False
    assert res["recommended_non_jam_size"] is not None
    assert any("jamming risk" in w.lower() for w in res["warnings"])
    _, val_warnings = validate_conduit(res)
    assert any("jamming" in w.lower() for w in val_warnings)


def test_nec_and_as_nzs_fill_modes_and_nipple_validation():
    c1 = [ConduitCableEntry(name="Single", outer_diameter_mm=10.0, quantity=1)]
    c2 = [ConduitCableEntry(name="Pair", outer_diameter_mm=7.0, quantity=2)]
    assert size_conduit(ConduitInput(standard_mode="nec_ch9", cables=c1))["fill_limit_pct"] == 53.0
    assert size_conduit(ConduitInput(standard_mode="nec_ch9", cables=c2))["fill_limit_pct"] == 31.0
    nipple = size_conduit(ConduitInput(standard_mode="nec_ch9", is_nipple=True, run_length_m=0.5, cables=c2))
    assert nipple["fill_limit_pct"] == 60.0

    assert size_conduit(ConduitInput(standard_mode="as_nzs_3000", cables=c1))["fill_limit_pct"] == 50.0
    assert size_conduit(ConduitInput(standard_mode="as_nzs_3000", cables=c2))["fill_limit_pct"] == 33.0
    assert size_conduit(ConduitInput(standard_mode="as_nzs_3000", cables=[ConduitCableEntry(outer_diameter_mm=5.0, quantity=3)]))["fill_limit_pct"] == 40.0

    with pytest.raises(ValidationError, match="0.6 m"):
        ConduitInput(is_nipple=True, run_length_m=1.0)


def test_iec_two_cable_above_31pct_and_long_run_and_bend_and_flex_egc():
    cfg_2 = ConduitInput(
        conduit_type="rigid_pvc_iec",
        standard_mode="iec_60364_40",
        run_length_m=45.0,
        total_bend_degrees=400.0,
        cables=[ConduitCableEntry(name="Twin", outer_diameter_mm=8.0, quantity=2)],
    )
    res_2 = size_conduit(cfg_2)
    assert res_2["bend_ok"] is False
    assert res_2["pass"] is False
    assert any("360°" in w for w in res_2["warnings"])
    assert any("31%" in w for w in res_2["warnings"])
    assert any("30–35%" in w for w in res_2["warnings"])
    _, vw = validate_conduit(res_2)
    assert any("360°" in w for w in vw)

    flex = size_conduit(ConduitInput(conduit_type="fmc_lfmc_nec", run_length_m=3.0, flexible_has_internal_egc=False))
    assert flex["flex_egc_ok"] is False
    assert any("internal EGC" in w for w in flex["warnings"])


def test_no_standard_size_available_and_mixed_3_cables_no_jam():
    huge = size_conduit(ConduitInput(cables=[ConduitCableEntry(name="Huge", outer_diameter_mm=200.0, quantity=2)]))
    assert huge["no_standard_size_available"] is True
    assert huge["fits_fill"] is False
    assert huge["pass"] is False
    _, vw = validate_conduit(huge)
    assert any("parallel" in w.lower() for w in vw)

    mixed = size_conduit(ConduitInput(cables=[
        ConduitCableEntry(name="A", outer_diameter_mm=12.0, quantity=1),
        ConduitCableEntry(name="B", outer_diameter_mm=6.0, quantity=2),
    ]))
    assert mixed["jam_ratio"] is None
    assert mixed["jam_risk"] is False


def test_conduit_diagram_validation_reports_and_workspace(tmp_path):
    assert validate_conduit(None)[0]
    cfg = ConduitInput(project_name="Conduit Test", run_id="CND-99")
    res = size_conduit(cfg)
    assert load_conduit_catalog()["conduit_types"]
    svg = conduit_diagram(res)
    assert "<svg" in svg and "Conduit fill" in svg

    pdf = tmp_path / "conduit.pdf"
    xlsx = tmp_path / "conduit.xlsx"
    assert Path(export_conduit_report(pdf, "pdf", res)).stat().st_size > 1000
    assert Path(export_conduit_report(xlsx, "xlsx", res)).stat().st_size > 1000
    wb = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "BOM", "Assumptions", "References", "Warnings"} <= set(wb.sheetnames)

    ws = tmp_path / "cnd.phylax"
    save_workspace(ws, conduit=cfg)
    loaded = load_workspace(ws)
    assert loaded["modules"]["conduit"] == cfg
