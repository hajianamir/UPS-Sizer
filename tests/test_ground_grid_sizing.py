"""Tests for the Ground Grid Sizing screening module (IEEE Std 80-2013)."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
from openpyxl import load_workbook

from phylax.core.ground_grid import (
    GroundGridInput,
    calculate_ground_grid,
    load_ground_grid_catalog,
    size_ground_grid,
)
from phylax.core.workspace import load_workspace, save_workspace
from phylax.diagrams.new_modules import ground_grid_diagram
from phylax.report.ground_grid_report import export_ground_grid_report
from phylax.validation.ground_grid_rules import validate_ground_grid


def test_known_answer_touch_voltage_no_surface_layer():
    """Dossier known answer (SparkShift): rho=100, Cs=1, ts=0.5s, 50kg -> 188.65 V (~189 V)."""
    cfg = GroundGridInput(
        soil_resistivity_ohm_m=100.0,
        surface_thickness_m=0.0,
        body_weight_kg=50,
        fault_duration_s=0.5,
    )
    res = calculate_ground_grid(cfg)
    assert res["cs_factor"] == pytest.approx(1.0)
    assert res["e_touch_limit_v"] == pytest.approx(188.65, abs=0.2)
    assert res["e_step_limit_v"] == pytest.approx((1000.0 + 600.0) * 0.116 / math.sqrt(0.5), abs=0.2)
    assert "Preliminary engineering screen" in res["disclaimer"]


def test_known_answer_conductor_sizing_and_70kg_basis():
    """Dossier known answer: annealed Cu, 20 kA, 0.5 s, Ta=40, Tm=1083 -> ~50.2 mm2 (99 kcmil)."""
    cfg = GroundGridInput(
        fault_current_ka=20.0,
        fault_duration_s=0.5,
        ambient_temp_c=40.0,
        material="copper_annealed",
        connection_type="exothermic",
        body_weight_kg=70,
    )
    res = size_ground_grid(cfg)
    assert res["min_conductor_mm2"] == pytest.approx(50.2, abs=0.5)
    assert res["min_conductor_kcmil"] == pytest.approx(99.0, abs=1.0)
    assert res["selected_conductor_mm2"] >= res["min_conductor_mm2"]
    assert res["e_touch_limit_v"] > size_ground_grid(cfg.model_copy(update={"body_weight_kg": 50}))["e_touch_limit_v"]


def test_known_answer_sverak_resistance():
    """Dossier known answer (corrected from ZY Power): 30x25 m, D=5 m -> LC=355 m, LT=373 m, Rg≈3.63 Ω."""
    cfg = GroundGridInput(
        soil_resistivity_ohm_m=200.0,
        grid_length_x_m=30.0,
        grid_width_y_m=25.0,
        mesh_spacing_m=5.0,
        burial_depth_m=0.6,
        num_rods=6,
        rod_length_m=3.0,
    )
    res = size_ground_grid(cfg)
    assert res["grid_area_m2"] == pytest.approx(750.0)
    assert res["lc_m"] == pytest.approx(355.0)
    assert res["lt_m"] == pytest.approx(373.0)
    assert res["grid_resistance_ohm"] == pytest.approx(3.63, abs=0.05)


def test_failure_warnings_and_no_rods_branch():
    bad = size_ground_grid(GroundGridInput(
        soil_resistivity_ohm_m=1000.0,
        surface_thickness_m=0.0,
        fault_current_ka=100.0,
        fault_duration_s=2.0,
        connection_type="bolted",
        burial_depth_m=0.3,
        num_rods=0,
    ))
    assert bad["cond_pass"] is False
    assert bad["touch_pass"] is False
    assert bad["pass"] is False
    assert any("bolted" in w.lower() for w in bad["warnings"])
    assert any("0.5 m" in w for w in bad["warnings"])
    assert any("5 ω" in w.lower() or "5 Ω" in w for w in bad["warnings"])
    _, vw = validate_ground_grid(bad)
    assert vw


def test_low_fault_gpr_safe_and_diagram_reports_workspace(tmp_path):
    assert validate_ground_grid(None)[0]
    assert load_ground_grid_catalog()["materials"]
    cfg = GroundGridInput(
        project_name="Low Fault Grid",
        fault_current_ka=0.1,
        soil_resistivity_ohm_m=20.0,
        surface_resistivity_ohm_m=3000.0,
    )
    res = size_ground_grid(cfg)
    assert res["gpr_safe"] is True
    assert res["touch_pass"] is True
    assert res["pass"] is True
    svg = ground_grid_diagram(res)
    assert "<svg" in svg and "Ground grid plan" in svg

    pdf = tmp_path / "grid.pdf"
    xlsx = tmp_path / "grid.xlsx"
    assert Path(export_ground_grid_report(pdf, "pdf", res)).stat().st_size > 1000
    assert Path(export_ground_grid_report(xlsx, "xlsx", res)).stat().st_size > 1000
    wb = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "BOM", "Assumptions", "References", "Warnings"} <= set(wb.sheetnames)

    ws = tmp_path / "grid.phylax"
    save_workspace(ws, ground_grid=cfg)
    assert load_workspace(ws)["modules"]["ground_grid"] == cfg
