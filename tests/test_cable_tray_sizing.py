"""Tests for the Cable Tray / Ladder Sizing screening module."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
from openpyxl import load_workbook

from phylax.core.cable_tray import (
    CableTrayInput,
    TrayCableEntry,
    calculate_cable_tray,
    load_cable_tray_catalog,
    size_cable_tray,
)
from phylax.core.workspace import load_workspace, save_workspace
from phylax.diagrams.new_modules import cable_tray_diagram
from phylax.report.cable_tray_report import export_cable_tray_report
from phylax.validation.cable_tray_rules import validate_cable_tray


def test_known_answer_twelve_38mm_power_cables():
    """Dossier known answer: 12× OD 38 mm, multi-layer 40% -> A_req=34023 mm2 -> 400×100 tray."""
    cfg = CableTrayInput(
        tray_type="cable_ladder",
        arrangement="multi_layer",
        standard="iec_61537",
        support_span_m=2.0,
        cables=[TrayCableEntry(name="LV Power", outer_diameter_mm=38.0, weight_kg_m=2.5, quantity=12)],
    )
    res = calculate_cable_tray(cfg)
    expected_area = 12 * math.pi * 38.0 ** 2 / 4.0
    assert res["area_design_mm2"] == pytest.approx(expected_area, rel=1e-4)
    assert res["required_usable_area_mm2"] == pytest.approx(expected_area / 0.40, rel=1e-4)
    assert res["fill_limit_pct"] == 40.0
    assert res["usable_area_mm2"] >= res["required_usable_area_mm2"]
    assert res["long_deflection_limit_iec_mm"] == pytest.approx(20.0)
    assert res["long_deflection_limit_strict_mm"] == pytest.approx(10.0)
    assert res["pass"] is True
    assert "Preliminary engineering screen" in res["disclaimer"]


def test_single_layer_solid_bottom_and_nema_ve1():
    single = size_cable_tray(CableTrayInput(
        tray_type="perforated_tray",
        arrangement="single_layer",
        standard="nema_ve1",
        support_span_m=3.66,
        cables=[TrayCableEntry(name="Power", outer_diameter_mm=40.0, weight_kg_m=3.0, quantity=10)],
    ))
    assert single["fill_limit_pct"] == 50.0
    assert single["usable_width_mm"] >= 400.0
    assert single["safety_factor"] == 1.5

    solid = size_cable_tray(CableTrayInput(
        tray_type="solid_bottom_tray",
        arrangement="single_layer",
        cables=[TrayCableEntry(name="Control", outer_diameter_mm=12.0, weight_kg_m=0.3, quantity=10)],
    ))
    assert solid["fill_limit_pct"] == 40.0
    assert any("solid-bottom" in w.lower() for w in solid["warnings"])


def test_overload_and_fill_failure_and_long_span_warning():
    overload = size_cable_tray(CableTrayInput(
        support_span_m=6.0,
        cables=[TrayCableEntry(name="Heavy", outer_diameter_mm=50.0, weight_kg_m=15.0, quantity=20)],
    ))
    assert overload["swl_pass"] is False
    assert overload["pass"] is False
    assert any("reduce support spacing" in w.lower() for w in overload["warnings"])
    assert any("long" in w.lower() for w in overload["warnings"])
    _, vw = validate_cable_tray(overload)
    assert vw

    overfill = size_cable_tray(CableTrayInput(
        arrangement="multi_layer",
        cables=[TrayCableEntry(name="Massive", outer_diameter_mm=100.0, weight_kg_m=1.0, quantity=20)],
    ))
    assert overfill["geom_pass"] is False
    assert overfill["pass"] is False
    _, vw2 = validate_cable_tray(overfill)
    assert any("parallel trays" in w.lower() for w in vw2)


def test_fill_above_40_emits_thermal_derating_warning():
    res = size_cable_tray(CableTrayInput(
        tray_type="perforated_tray",
        arrangement="control_signal",
        cables=[TrayCableEntry(name="Ctrl", outer_diameter_mm=18.0, weight_kg_m=0.4, quantity=11)],
    ))
    assert res["fill_limit_pct"] == 50.0
    assert res["fill_pct"] > 40.0
    assert any("thermal ampacity derating" in w.lower() for w in res["warnings"])


def test_cable_tray_diagram_reports_and_workspace(tmp_path):
    assert validate_cable_tray(None)[0]
    assert load_cable_tray_catalog()["widths_mm"]
    cfg = CableTrayInput(project_name="Tray Test", run_id="TR-99")
    res = size_cable_tray(cfg)
    svg = cable_tray_diagram(res)
    assert "<svg" in svg and "Tray cross-section" in svg

    pdf = tmp_path / "tray.pdf"
    xlsx = tmp_path / "tray.xlsx"
    assert Path(export_cable_tray_report(pdf, "pdf", res)).stat().st_size > 1000
    assert Path(export_cable_tray_report(xlsx, "xlsx", res)).stat().st_size > 1000
    wb = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "BOM", "Assumptions", "References", "Warnings"} <= set(wb.sheetnames)

    ws = tmp_path / "tray.phylax"
    save_workspace(ws, cable_tray=cfg)
    assert load_workspace(ws)["modules"]["cable_tray"] == cfg
