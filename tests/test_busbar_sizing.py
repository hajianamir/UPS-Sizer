"""Tests for the Busbar Sizing screening module (IEC 61439-1 / DIN 43671 / IEC 60865-1)."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
from openpyxl import load_workbook

from phylax.core.busbar import (
    BusbarInput,
    calculate_busbar,
    load_busbar_catalog,
    size_busbar,
)
from phylax.core.workspace import load_workspace, save_workspace
from phylax.diagrams.new_modules import busbar_diagram
from phylax.report.busbar_report import export_busbar_report
from phylax.validation.busbar_rules import validate_busbar


def test_known_answer_din_43671_and_thermal_and_force():
    """Dossier known answers: Isc=50kA, t=1s, k=143 -> 349.7 mm2; ip=100kA, a=0.1m -> F3p=17321 N/m."""
    cat = load_busbar_catalog()
    by_label = {r["label"]: r["cu_rating_a"] for r in cat["bars"]}
    assert by_label["40 × 5 mm"] == 482.0
    assert by_label["60 × 10 mm"] == 985.0
    assert by_label["80 × 10 mm"] == 1240.0
    assert by_label["100 × 10 mm"] == 1490.0
    assert by_label["120 × 10 mm"] == 1740.0

    cfg = BusbarInput(
        material="copper",
        rated_current_a=800.0,
        ambient_temp_c=35.0,
        max_operating_temp_c=65.0,
        enclosure="open_air",
        short_circuit_ka=50.0,
        fault_duration_s=1.0,
        k_mode="tabulated",
        phase_spacing_mm=100.0,
        support_span_mm=200.0,
    )
    res = calculate_busbar(cfg)
    assert res["k_used"] == pytest.approx(143.0)
    assert res["min_sc_area_mm2"] == pytest.approx(50_000.0 / 143.0, abs=0.2)
    assert res["selected_area_mm2"] >= res["min_sc_area_mm2"]
    assert res["derated_rating_a"] >= 800.0
    assert "Preliminary engineering screen" in res["disclaimer"]

    # Check exact force formula: F_2p = 0.2 * ip^2 / a, F_3p = sqrt(3)/2 * F_2p
    expected_f2p = 0.2 * (res["peak_current_ka"] ** 2) / 0.1
    assert res["force_per_m_n"] == pytest.approx(expected_f2p * math.sqrt(3.0) / 2.0, rel=1e-4)


def test_k_modes_aluminium_parallel_bars_and_multi_span():
    res_calc = size_busbar(BusbarInput(k_mode="calculated", max_sc_temp_c=250.0))
    res_cons = size_busbar(BusbarInput(k_mode="conservative", max_sc_temp_c=250.0))
    assert res_cons["k_used"] == min(res_cons["k_tab"], res_cons["k_calc"])
    assert res_calc["k_used"] == res_calc["k_calc"]

    res_al = size_busbar(BusbarInput(
        material="aluminium",
        bars_per_phase=2,
        orientation="flat",
        span_model="multi_span",
        fault_type="two_phase",
        rated_current_a=1200.0,
        support_span_mm=300.0,
    ))
    assert any("spacer clamping" in w.lower() for w in res_al["warnings"])
    assert res_al["selected_area_mm2"] > 0


def test_invalid_sc_temp_and_failure_warnings():
    with pytest.raises(ValueError, match="max_sc_temp_c"):
        size_busbar(BusbarInput(max_operating_temp_c=100.0, max_sc_temp_c=90.0))

    fail = size_busbar(BusbarInput(
        rated_current_a=15000.0,
        short_circuit_ka=150.0,
        fault_duration_s=6.0,
        ambient_temp_c=30.0,
        max_operating_temp_c=110.0,
        support_span_mm=1500.0,
    ))
    assert fail["pass"] is False
    assert fail["meets_amp"] is False
    assert fail["meets_mech"] is False
    assert any("5 s" in w for w in fail["warnings"])
    assert any("70 k" in w.lower() for w in fail["warnings"])
    _, vw = validate_busbar(fail)
    assert len(vw) >= 2


def test_busbar_diagram_reports_and_workspace(tmp_path):
    assert validate_busbar(None)[0]
    cfg = BusbarInput(project_name="Busbar Test", busbar_id="BB-99")
    res = size_busbar(cfg)
    svg = busbar_diagram(res)
    assert "<svg" in svg and "3-phase busbar" in svg

    pdf = tmp_path / "busbar.pdf"
    xlsx = tmp_path / "busbar.xlsx"
    assert Path(export_busbar_report(pdf, "pdf", res)).stat().st_size > 1000
    assert Path(export_busbar_report(xlsx, "xlsx", res)).stat().st_size > 1000
    wb = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "BOM", "Assumptions", "References", "Warnings"} <= set(wb.sheetnames)

    ws = tmp_path / "busbar.phylax"
    save_workspace(ws, busbar=cfg)
    assert load_workspace(ws)["modules"]["busbar"] == cfg
