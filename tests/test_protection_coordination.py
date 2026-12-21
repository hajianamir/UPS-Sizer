"""Tests for the Protective Device Coordination screening module."""
from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from phylax.core.protection_coordination import (
    DeviceSpec,
    ProtectionCoordinationInput,
    calculate_protection_coordination,
    curve_trip_time,
    load_protection_catalog,
    size_protection_coordination,
)
from phylax.core.workspace import load_workspace, save_workspace
from phylax.diagrams.new_modules import protection_coordination_diagram
from phylax.report.protection_coordination_report import export_protection_coordination_report
from phylax.validation.protection_coordination_rules import validate_protection_coordination


def test_known_answer_voltenertec_curve_crossing():
    """Dossier known answer: EI down (400A, TMS 0.2) vs SI up (600A, TMS 0.15) crosses at 1200 A!"""
    cfg = ProtectionCoordinationInput(
        max_load_current_a=250.0,
        fault_min_a=1200.0,
        fault_max_a=6000.0,
        cti_override_s=0.30,
        downstream=DeviceSpec(name="R2", device_type="static_relay", curve="IEC_EI", pickup_a=400.0, tms_or_td=0.2),
        upstream=DeviceSpec(name="R1", device_type="static_relay", curve="IEC_SI", pickup_a=600.0, tms_or_td=0.15),
    )
    res = calculate_protection_coordination(cfg)
    assert res["cti_at_max_fault_s"] == pytest.approx(0.374, abs=0.005)
    assert res["cti_at_min_fault_s"] == pytest.approx(-0.496, abs=0.01)
    assert res["crossing_detected"] is True
    assert res["cti_pass"] is False
    assert res["pass"] is False
    assert res["recommended_min_tms"] == pytest.approx(0.229, abs=0.005)
    assert any("crossing" in w.lower() for w in res["warnings"])
    _, vw = validate_protection_coordination(res)
    assert any("crossing" in w.lower() for w in vw)


def test_raising_upstream_tms_resolves_coordination():
    cfg = ProtectionCoordinationInput(
        max_load_current_a=250.0,
        fault_min_a=1200.0,
        fault_max_a=6000.0,
        cti_override_s=0.30,
        downstream=DeviceSpec(name="R2", device_type="static_relay", curve="IEC_EI", pickup_a=400.0, tms_or_td=0.2),
        upstream=DeviceSpec(name="R1", device_type="static_relay", curve="IEC_SI", pickup_a=600.0, tms_or_td=0.24),
    )
    res = size_protection_coordination(cfg)
    assert res["crossing_detected"] is False
    assert res["min_cti_s"] >= 0.30
    assert res["cti_pass"] is True
    assert res["pass"] is True
    assert "Preliminary engineering screen" in res["disclaimer"]


def test_ieee_242_table_15_3_values_and_curve_families():
    cat = load_protection_catalog()
    assert cat["cti_table_s"]["electromechanical_relay"]["electromechanical_relay"] == 0.30
    assert cat["cti_table_s"]["static_relay"]["static_relay"] == 0.20
    assert cat["cti_table_s"]["fuse"]["electromechanical_relay"] == 0.22
    assert cat["cti_table_s"]["lv_breaker"]["static_relay"] == 0.12

    # IEEE curves, DT, generic fuse/LVCB, instantaneous override, and below-pickup None
    assert curve_trip_time(DeviceSpec(curve="IEEE_MI", pickup_a=100, tms_or_td=0.5), 100) is None
    assert curve_trip_time(DeviceSpec(curve="IEEE_VI", pickup_a=100, tms_or_td=0.5), 500) > 0
    assert curve_trip_time(DeviceSpec(curve="IEEE_EI", pickup_a=100, tms_or_td=0.5), 500) > 0
    assert curve_trip_time(DeviceSpec(curve="DEFINITE_TIME", pickup_a=100, definite_time_s=0.4), 500) == pytest.approx(0.4)
    assert curve_trip_time(DeviceSpec(curve="GENERIC_FUSE", pickup_a=100, tms_or_td=0.1), 5000) >= 0.01
    # Instantaneous pickup clamps slower inverse curve (0.5*80/399 = 0.1003 s -> 0.025 s)
    assert curve_trip_time(DeviceSpec(curve="GENERIC_LVCB", pickup_a=100, tms_or_td=0.5, inst_pickup_a=1000, inst_time_s=0.025), 2000) == pytest.approx(0.025)
    # Faster inverse curve (0.02005 s) governs over 0.025 s instantaneous floor
    assert curve_trip_time(DeviceSpec(curve="GENERIC_LVCB", pickup_a=100, tms_or_td=0.1, inst_pickup_a=1000, inst_time_s=0.025), 2000) == pytest.approx(0.1 * 80.0 / (20.0 ** 2 - 1.0))


def test_clear_space_override_icu_sensitivity_and_no_trip_branches():
    with pytest.raises(ValidationError, match="fault_min_a"):
        ProtectionCoordinationInput(fault_min_a=5000, fault_max_a=1000)

    cs = size_protection_coordination(ProtectionCoordinationInput(
        max_load_current_a=500.0,
        fault_min_a=700.0,
        fault_max_a=10000.0,
        downstream=DeviceSpec(device_type="fuse", curve="GENERIC_FUSE", pickup_a=400.0, tms_or_td=0.2, breaker_icu_ka=5.0),
        upstream=DeviceSpec(device_type="lv_breaker", curve="GENERIC_LVCB", pickup_a=600.0, tms_or_td=0.3),
    ))
    assert cs["is_clear_space"] is True
    assert cs["load_margin_ok"] is False
    assert cs["sensitivity_ok"] is False
    assert cs["icu_ok"] is False
    assert any("clear space" in w.lower() for w in cs["warnings"])
    assert any("illustrative" in w.lower() for w in cs["warnings"])
    _, vw = validate_protection_coordination(cs)
    assert any("icu" in w.lower() for w in vw)

    low_cti = size_protection_coordination(ProtectionCoordinationInput(cti_override_s=0.05))
    assert any("below ieee 242" in w.lower() for w in low_cti["warnings"])

    no_trip = size_protection_coordination(ProtectionCoordinationInput(
        fault_min_a=100.0, fault_max_a=200.0,
        downstream=DeviceSpec(pickup_a=400.0),
        upstream=DeviceSpec(pickup_a=600.0),
    ))
    assert no_trip["min_cti_s"] is None
    assert no_trip["cti_pass"] is False


def test_protection_diagram_reports_and_workspace(tmp_path):
    assert validate_protection_coordination(None)[0]
    cfg = ProtectionCoordinationInput(project_name="PC Test", pair_id="PC-99")
    res = size_protection_coordination(cfg)
    svg = protection_coordination_diagram(res)
    assert "<svg" in svg and "PC-99" in svg

    pdf = tmp_path / "pc.pdf"
    xlsx = tmp_path / "pc.xlsx"
    assert Path(export_protection_coordination_report(pdf, "pdf", res)).stat().st_size > 1000
    assert Path(export_protection_coordination_report(xlsx, "xlsx", res)).stat().st_size > 1000
    wb = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "Schedule", "Assumptions", "References", "Warnings"} <= set(wb.sheetnames)

    ws = tmp_path / "pc.phylax"
    save_workspace(ws, protection_coordination=cfg)
    assert load_workspace(ws)["modules"]["protection_coordination"] == cfg
