import math

import pytest
from pydantic import ValidationError

from phylax.core.battery import load_catalog
from phylax.core.sizing import SizingError, SizingInput, calculate_sizing
from phylax.core.ups_sizing import (
    UPSOperatingPoint, UPSOverloadPoint, UPSProduct, UPSRequirements,
    ieee519_current_limits, size_ups,
)


def requirements(**updates):
    values = dict(
        project_name="UPS requirements test", load_kva=10, output_power_factor=.9,
        autonomy_hours=0, autonomy_minutes=30, redundancy="N+1",
        input_voltage=400, output_voltage=400, confirm_product_conditions=True,
    )
    values.update(updates)
    return UPSRequirements(**values)


def product(**updates):
    values = dict(
        manufacturer="Example Manufacturer", model="Evidence UPS 15",
        evidence="Example datasheet rev A, table 3", conditions="25 C, balanced load, normal mode",
        topology="transformerless", iec_class="VFI", iec_dynamic_class="1", pulses=12,
        rating_kva=15, rating_kw=15, input_phases=3, output_phases=3,
        input_voltage=400, output_voltage=400, frequency_hz=50,
        max_ambient_c=40, max_altitude_m=1000,
        operating_points=[UPSOperatingPoint(load_percent=100 / 3, efficiency=.96, input_power_factor=.99, input_thdi_percent=4)],
        overload_points=[UPSOverloadPoint(load_percent=120, duration_seconds=60, load_kw_percent=120)],
    )
    values.update(updates)
    return UPSProduct(**values)


def test_frame_screen_uses_load_autonomy_and_redundancy_without_product_claims():
    result = size_ups(requirements(growth_margin_pct=10, peak_kva=18, peak_duration_s=60))
    assert result["status"] == "frame-screen-only"
    assert result["product_backed"] is False
    assert result["demand"]["design_load_kva"] == pytest.approx(11)
    assert result["demand"]["autonomy_minutes"] == 30
    assert result["selected"]["module_kva"] == 15
    assert result["selected"]["total_modules"] == 2
    assert result["selected"]["post_failure_load_pct"] == pytest.approx(73.333333, abs=.001)
    assert result["ranked_products"] == []
    assert any("not a manufacturer product recommendation" in warning for warning in result["warnings"])
    assert any("Autonomy sizes the battery" in warning for warning in result["warnings"])


def test_vi_and_vfd_requirements_suggest_compatible_topology_screens():
    assert size_ups(requirements(required_iec_class="VI"))["suggested_topology"] == "line-interactive"
    assert size_ups(requirements(required_iec_class="VFD"))["suggested_topology"] == "offline"


def test_dynamic_class_screen_discloses_single_digit_simplification():
    result = size_ups(requirements(required_dynamic_class="1"))
    assert any("compares only the entered single digit" in warning
               and "mode-change/linear-load performance code" in warning
               for warning in result["warnings"])


def test_ups_module_count_rounds_up_at_just_above_rating_boundary():
    result = size_ups(requirements(
        load_kva=15.0 + 5e-13, output_power_factor=1.0, frame_output_pf=1.0,
        available_frames=[15], architecture_preference="modular", redundancy="N",
        growth_margin_pct=0,
    ))
    assert result["selected"]["base_modules_kva"] == 2
    assert result["selected"]["total_modules"] == 2


def test_frame_screen_can_select_multiple_modules_when_no_single_frame_is_large_enough():
    result = size_ups(requirements(load_kva=155, available_frames=[100, 200], architecture_preference="modular"))
    assert result["selected"]["module_kva"] == 100
    assert result["selected"]["base_modules"] == 2
    assert result["selected"]["total_modules"] == 3
    assert result["selected"]["post_failure_load_pct"] == pytest.approx(77.5)


def test_failure_states_use_kilowatt_governing_module_count():
    result = size_ups(requirements(
        load_kva=100, output_power_factor=1.0, frame_output_pf=.8,
        available_frames=[100], architecture_preference="modular", redundancy="N+1",
    ))
    selected = result["selected"]
    assert selected["base_modules_kva"] == 1
    assert selected["base_modules_kw"] == 2
    assert selected["total_modules"] == 3
    normal, failed = selected["states"]
    assert normal["available_modules"] == 3
    assert normal["load_kva_pct"] == pytest.approx(100 / 300 * 100)
    assert normal["load_kw_pct"] == pytest.approx(100 / (3 * 80) * 100)
    assert normal["load_pct"] == pytest.approx(normal["load_kw_pct"])
    assert failed["available_modules"] == 2
    assert failed["load_pct"] == pytest.approx(100 / (2 * 80) * 100)


def test_two_bus_failure_states_use_selected_module_counts():
    result = size_ups(requirements(
        load_kva=150, output_power_factor=.8, frame_output_pf=.8,
        available_frames=[100], architecture_preference="modular", redundancy="2N",
    ))
    selected = result["selected"]
    assert selected["base_modules"] == 2
    assert selected["total_modules"] == 4
    normal, one_module_failed, one_bus_failed = selected["states"]
    assert normal["available_modules"] == 4
    assert normal["load_pct"] == pytest.approx(37.5)
    assert one_module_failed["available_modules"] == 3
    assert one_module_failed["load_kva_pct"] == pytest.approx(75)
    assert one_module_failed["load_kw_pct"] == pytest.approx(75)
    assert one_module_failed["load_pct"] == pytest.approx(75)
    assert one_bus_failed["available_modules"] == 2
    assert one_bus_failed["load_pct"] == pytest.approx(75)


def test_product_backed_selection_uses_exact_evidence_and_auditable_ranking():
    efficient = product()
    lower_efficiency = product(
        model="Evidence UPS 20", rating_kva=20, rating_kw=20,
        operating_points=[UPSOperatingPoint(load_percent=25, efficiency=.93, input_power_factor=.98, input_thdi_percent=6)],
    )
    result = size_ups(requirements(), [lower_efficiency, efficient])
    assert result["status"] == "product-backed"
    assert result["product_backed"] is True
    assert result["selected"]["model"] == "Evidence UPS 15"
    assert result["selected"]["rank"] == 1
    assert result["selected"]["metrics"]["efficiency_pct"] == pytest.approx(96)
    assert result["selected"]["operating_point"]["input_thdi_percent"] == 4
    assert "balanced" in result["selection_basis"]


def test_product_conditions_require_explicit_confirmation():
    result = size_ups(requirements(confirm_product_conditions=False), [product()])
    assert result["status"] == "no-eligible-product"
    assert any("not been explicitly confirmed" in reason for reason in result["ranked_products"][0]["rejection_reasons"])


def test_product_without_exact_load_point_is_not_recommended():
    unverified = product(operating_points=[UPSOperatingPoint(load_percent=50, efficiency=.96, input_power_factor=.99, input_thdi_percent=4)])
    result = size_ups(requirements(), [unverified])
    assert result["status"] == "no-eligible-product"
    assert result["product_backed"] is False
    assert any("No exact manufacturer operating point" in reason for reason in result["ranked_products"][0]["rejection_reasons"])


def test_peak_requires_exact_overload_evidence():
    candidate = product()
    result = size_ups(requirements(peak_kva=18, peak_duration_s=60), [candidate])
    assert result["status"] == "product-backed"
    assert result["selected"]["overload_status"] == "within_exact_published_point"
    missing = size_ups(requirements(peak_kva=18, peak_duration_s=61), [candidate])
    assert missing["status"] == "no-eligible-product"
    assert missing["ranked_products"][0]["overload_status"] == "unknown"


def test_site_condition_product_rating_and_exact_transient_evidence_gate_selection():
    req = requirements(
        load_kva=200, output_power_factor=.9, peak_kva=360, peak_duration_s=60,
        redundancy="N", architecture_preference="monolithic", available_frames=[300],
        altitude_m=3000, max_ambient_c=45,
    )
    site_rated = product(
        model="Site-rated 300 kVA", rating_kva=300, rating_kw=270,
        max_ambient_c=45, max_altitude_m=3000,
        conditions="Manufacturer ratings at 45 C and 3000 m; stated voltage, frequency and load PF",
        operating_points=[UPSOperatingPoint(
            load_percent=200 / 300 * 100, efficiency=.96, input_power_factor=.99,
            input_thdi_percent=4)],
        overload_points=[UPSOverloadPoint(
            load_percent=120, load_kw_percent=120, duration_seconds=60)],
    )
    result = size_ups(req, [site_rated])
    assert result["status"] == "product-backed"
    selected = result["selected"]
    assert selected["conditions"] == site_rated.conditions
    assert selected["transient_duties"][0]["kva_load_pct"] == pytest.approx(120)
    assert selected["transient_duties"][0]["kw_load_pct"] == pytest.approx(120)
    assert selected["transient_duties"][0]["status"] == "within_exact_published_point"

    wrong_site = size_ups(req.model_copy(update={"altitude_m": 3000.1}), [site_rated])
    assert wrong_site["status"] == "no-eligible-product"
    assert any("maximum altitude rating" in reason
               for reason in wrong_site["ranked_products"][0]["rejection_reasons"])


def test_ieee_519_pcc_screen_is_not_ups_thdi_compliance():
    limits = ieee519_current_limits(pcc_voltage_v=400, short_circuit_current_a=10000, max_demand_current_a=100)
    assert limits["isc_il_ratio"] == 100
    assert limits["individual_limits_pct"]["2<=h<11"] == 12
    assert limits["tdd_limit_pct"] == 15
    assert "cannot prove IEEE 519 compliance" in limits["warning"]
    assert ieee519_current_limits(pcc_voltage_v=110000, short_circuit_current_a=10000, max_demand_current_a=100) is None


@pytest.mark.parametrize("updates", [
    {"autonomy_hours": 0, "autonomy_minutes": 0},
    {"peak_kva": 12},
    {"peak_kva": 5, "peak_duration_s": 10},
    {"pcc_voltage_v": 400},
    {"available_frames": [10, 10]},
    {"growth_margin_pct": -1},
])
def test_invalid_requirements_are_rejected(updates):
    with pytest.raises(ValidationError):
        requirements(**updates)


def test_product_requires_source_identity_and_consistent_ratings():
    with pytest.raises(ValidationError):
        product(evidence=" ")
    with pytest.raises(ValidationError):
        product(rating_kva=10, rating_kw=12)
    with pytest.raises(ValidationError):
        product(operating_points=product().operating_points * 2)


def test_reports_include_requirements_based_ups_selection(tmp_path):
    from openpyxl import load_workbook
    from phylax.report.pdf_builder import build_excel_report

    battery = next(model for model in load_catalog() if model.model == "CSB HR1234W")
    req = requirements(load_kva=10, output_power_factor=.9, input_phases=1, output_phases=1,
                       input_voltage=230, output_voltage=230, growth_margin_pct=20)
    config = SizingInput(
        project_name="UPS report", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        module_kva=15, ups_requirements=req, autonomy_hours=0, autonomy_minutes=30,
        chemistry=battery.chemistry, battery_model=battery.model, inverter_efficiency=.92,
        ac_efficiency=.95, input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35, charger_current_a=20,
    )
    results = calculate_sizing(config, battery)
    path = tmp_path / "ups-report.xlsx"
    build_excel_report(path, {"name": "UPS report", "inputs": results["inputs"]}, results)
    workbook = load_workbook(path)
    assert {"UPS Selection", "UPS Candidates"}.issubset(workbook.sheetnames)
    assert workbook["Summary"]["B9"].value == "frame-screen-only"
    properties = {row[0].value: row[1].value for row in workbook["UPS Selection"].iter_rows(min_row=2)}
    assert properties["module_kva"] == 15


def test_ups_growth_and_redundancy_do_not_change_battery_engine_results():
    battery = next(model for model in load_catalog() if model.model == "CSB HR1234W")
    common = dict(
        project_name="Battery invariance", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        autonomy_hours=0, autonomy_minutes=30, chemistry=battery.chemistry,
        battery_model=battery.model, inverter_efficiency=.92, ac_efficiency=.95,
        input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35,
        charger_current_a=20, module_kva=10,
    )
    legacy = calculate_sizing(SizingInput(**common), battery)
    req = requirements(load_kva=10, output_power_factor=.9, autonomy_minutes=30,
                       input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
                       growth_margin_pct=25, redundancy="N+1")
    modern = calculate_sizing(SizingInput(**common, ups_requirements=req), battery)
    assert modern["battery"] == legacy["battery"]
    assert modern["battery_sizing"] == legacy["battery_sizing"]
    assert modern["runtime"] == legacy["runtime"]
    assert modern["ups_selection"]["selected"]["module_kva"] == 15
    assert modern["ups"]["requirements_based"] is True


def test_requirements_drive_product_efficiency_and_battery_engine_remains_invariant():
    from phylax.core.ups_sizing import size_ups

    record = next(model for model in load_catalog() if model.model == "CSB HR1234W")
    base = dict(
        project_name="Product integration", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        autonomy_hours=0, autonomy_minutes=30, chemistry=record.chemistry,
        battery_model=record.model, inverter_efficiency=.92, ac_efficiency=.95,
        input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35,
        charger_current_a=20, module_kva=15,
    )
    cfg = SizingInput(**base, ups_requirements=requirements(
        load_kva=10, output_power_factor=.9, input_phases=1, output_phases=1,
        input_voltage=230, output_voltage=230, redundancy="N", available_frames=[15]))
    evidence = product(
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        topology="transformerless", operating_points=[UPSOperatingPoint(
            load_percent=66.66666666666667, efficiency=.97, input_power_factor=.99, input_thdi_percent=4)])
    results = calculate_sizing(cfg, record, ups_products=[evidence])
    assert results["ups_selection"]["status"] == "product-backed"
    assert results["ups"]["efficiency_at_normal_load_pct"] == pytest.approx(97)
    assert results["ups"]["requirements_based"] is True
    assert results["battery"]["parallel_strings"] > 0
    legacy = calculate_sizing(SizingInput(**base), record)
    assert results["battery"] == legacy["battery"]
    assert size_ups(cfg.ups_requirements, [evidence])["selected"]["metrics"]["efficiency_pct"] == pytest.approx(97)


def test_integrated_requirements_errors_and_legacy_fallback_warnings():
    record = next(model for model in load_catalog() if model.model == "CSB HR1234W")
    common = dict(
        project_name="Integration errors", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        autonomy_hours=0, autonomy_minutes=30, chemistry=record.chemistry,
        battery_model=record.model, inverter_efficiency=.92, ac_efficiency=.95,
        input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35,
        charger_current_a=20, module_kva=10,
    )
    req = requirements(load_kva=100, available_frames=[10], redundancy="N", architecture_preference="monolithic")
    with pytest.raises(SizingError, match="UPS requirements could not be satisfied"):
        calculate_sizing(SizingInput(**common, ups_requirements=req), record)
    legacy = calculate_sizing(SizingInput(**(common | {"load_kva": 10000})), record)
    assert any("exceeds the bundled frame list" in warning for warning in legacy["warnings"])
    assert legacy["ups"]["requirements_based"] is False


def test_frame_screen_checks_kw_rating_and_names_governing_capacity():
    # 10 kVA at unity PF: a 10 kVA / 9 kW frame needs two base modules for kW.
    result = size_ups(requirements(load_kva=10, output_power_factor=1.0, redundancy="N",
                                   available_frames=[10], architecture_preference="modular"))
    selected = result["selected"]
    assert selected["governing_capacity"] == "kW"
    assert selected["base_modules_kva"] == 1
    assert selected["base_modules_kw"] == 2
    assert selected["module_kw"] == pytest.approx(9.0)
    assert selected["surviving_kw"] == pytest.approx(18.0)
    assert any("Active power governs" in warning for warning in result["warnings"])


def test_frame_screen_rejects_kva_only_fit_that_exceeds_kw_rating():
    # Old kVA-only code picked the 10 kVA frame (post-failure kW would be 111%).
    result = size_ups(requirements(load_kva=10, output_power_factor=1.0, redundancy="N"))
    assert result["selected"]["module_kva"] == 15
    assert result["selected"]["post_failure_load_kw_pct"] <= 100.0


def test_frame_output_pf_override_rescales_kw_rating():
    result = size_ups(requirements(load_kva=10, output_power_factor=1.0, redundancy="N",
                                   frame_output_pf=1.0, available_frames=[10],
                                   architecture_preference="modular"))
    assert result["selected"]["module_kw"] == pytest.approx(10.0)
    assert result["selected"]["base_modules"] == 1


def test_site_derating_grosses_up_demand():
    result = size_ups(requirements(load_kva=10, output_power_factor=0.9, redundancy="N",
                                   altitude_m=2000, max_ambient_c=40))
    selected = result["selected"]
    assert selected["site_derating"]["combined_factor"] == pytest.approx(0.90)
    assert selected["derated_demand_kva"] == pytest.approx(10 / 0.90)
    assert selected["derated_demand_kw"] == pytest.approx(9 / 0.90)
    assert any("derates frame capacity to 90.0%" in warning for warning in result["warnings"])


def test_site_derating_applies_to_failure_states_and_transient_loading():
    result = size_ups(requirements(
        load_kva=100, output_power_factor=.9, peak_kva=120, peak_duration_s=60,
        redundancy="N+1", available_frames=[100], architecture_preference="modular",
        altitude_m=2000, max_ambient_c=40,
    ))
    selected = result["selected"]
    assert selected["site_derating"]["combined_factor"] == pytest.approx(.9)
    assert selected["surviving_kva"] == pytest.approx(200)
    assert selected["surviving_kva_site"] == pytest.approx(180)
    assert selected["governing_transient_pct_surviving_nameplate"] == pytest.approx(60)
    assert selected["governing_transient_pct_surviving_site"] == pytest.approx(120 / 180 * 100)
    assert selected["governing_transient_pct_surviving_site_kw"] == pytest.approx(108 / 162 * 100)
    failed_state = selected["states"][1]
    assert failed_state["load_kva_nameplate_pct"] == pytest.approx(50)
    assert failed_state["load_kva_pct"] == pytest.approx(100 / 180 * 100)
    assert failed_state["load_pct"] == pytest.approx(100 / 180 * 100)


def test_site_derating_transient_overload_is_reported_even_below_nameplate():
    result = size_ups(requirements(
        load_kva=200, output_power_factor=.9, peak_kva=249.4,
        peak_duration_s=60, redundancy="N", available_frames=[300],
        architecture_preference="monolithic", altitude_m=3000, max_ambient_c=45,
    ))
    selected = result["selected"]
    assert selected["governing_transient_pct_surviving_nameplate"] == pytest.approx(249.4 / 300 * 100)
    assert selected["governing_transient_pct_surviving_nameplate"] == pytest.approx(83.1333333)
    assert selected["governing_transient_pct_surviving_site"] == pytest.approx(112.3423423)
    assert selected["governing_transient_pct_surviving_site"] > 100
    assert selected["generic_overload_screen"]["status"] == "within_generic_envelope"
    assert any("surviving site-derated kVA" in warning for warning in result["warnings"])


def test_site_temperature_derating_applies_above_reference():
    result = size_ups(requirements(load_kva=10, redundancy="N", max_ambient_c=46))
    assert result["selected"]["site_derating"]["combined_factor"] == pytest.approx(1 - 6 * 0.015)


def test_site_derating_warning_is_not_hidden_by_small_epsilon():
    result = size_ups(requirements(
        load_kva=10, redundancy="N", altitude_m=1000.000005,
    ))
    factor = result["selected"]["site_derating"]["combined_factor"]
    assert factor < 1.0
    assert any("Site screen derates frame capacity" in warning for warning in result["warnings"])


def test_leading_power_factor_load_is_flagged():
    result = size_ups(requirements(load_pf_leading=True))
    assert any("Leading power-factor" in warning for warning in result["warnings"])


def test_generic_overload_envelope_screens_duties():
    from phylax.core.ups_sizing import generic_overload_screen
    assert generic_overload_screen(90, 60)["status"] == "not_required"
    within = generic_overload_screen(120, 300)
    assert within["status"] == "within_generic_envelope"
    assert (within["envelope_pct"], within["envelope_seconds"]) == (125.0, 600.0)
    assert generic_overload_screen(130, 700)["status"] == "exceeds_generic_envelope"
    assert generic_overload_screen(160, 1)["status"] == "beyond_generic_envelope"


def test_ups_overload_limits_do_not_accept_small_positive_excesses():
    from phylax.core.ups_sizing import _overload_evidence, generic_overload_screen

    # No positive overload or duration excess may be concealed by an absolute epsilon.
    assert generic_overload_screen(100 + 5e-7, 1)["status"] != "not_required"
    assert generic_overload_screen(150 + 5e-10, 60)["status"] == "beyond_generic_envelope"
    assert generic_overload_screen(150, 60 + 5e-10)["status"] == "exceeds_generic_envelope"

    row = product()
    status, evidence, rejection = _overload_evidence(
        row, kva_pct=120 + 5e-5, kw_pct=120, duration_s=60,
    )
    assert status == "unknown" and evidence is None and rejection
    status, evidence, rejection = _overload_evidence(
        row, kva_pct=120, kw_pct=120, duration_s=60 + 5e-10,
    )
    assert status == "unknown" and evidence is None and rejection
    status, evidence, rejection = _overload_evidence(
        row, kva_pct=120, kw_pct=120 + 5e-7, duration_s=60,
    )
    assert status == "unknown" and evidence is None and rejection


def test_product_kw_rating_must_not_exceed_kva_even_with_small_margin():
    with pytest.raises(ValidationError, match="kW rating cannot exceed"):
        product(rating_kva=10, rating_kw=10 + 5e-6)


def test_operating_point_below_required_load_is_not_used_as_exact_evidence():
    from phylax.core.ups_sizing import _operating_point
    assert _operating_point(product(), 100 / 3) is not None
    assert _operating_point(product(), 100 / 3 + 5e-9) is None


def test_governing_transient_records_kw_loading_and_overload_screen():
    result = size_ups(requirements(load_kva=10, output_power_factor=1.0, redundancy="N",
                                   peak_kva=20, peak_duration_s=30, available_frames=[15]))
    selected = result["selected"]
    assert selected["governing_transient_pct_surviving_kw"] == pytest.approx(20 / 13.5 * 100)
    assert selected["generic_overload_screen"]["status"] == "within_generic_envelope"
    assert any("surviving site-derated kW" in warning for warning in result["warnings"])


def test_generic_overload_summary_uses_kw_governing_transient_not_largest_kva():
    phase_current_a = 100_000 / (math.sqrt(3) * 400)
    result = size_ups(requirements(
        load_kva=50, output_power_factor=1, frame_output_pf=.5,
        available_frames=[100], architecture_preference="modular", redundancy="N",
        inrush_events=[
            {"name": "Larger kVA, low PF", "aggregate_current_a": phase_current_a * 1.24,
             "duration_s": 30, "power_factor": .1},
            {"name": "Smaller kVA, high PF", "aggregate_current_a": phase_current_a,
             "duration_s": 30, "power_factor": 1.0},
        ],
    ))
    selected = result["selected"]
    assert result["demand"]["governing_transient_name"] == "Larger kVA, low PF"
    assert selected["generic_overload_governing_duty"]["name"] == "Smaller kVA, high PF"
    assert selected["generic_overload_screen"]["status"] == "beyond_generic_envelope"
    assert any("Transient 'Smaller kVA, high PF'" in warning for warning in result["warnings"])


def test_ieee_519_above_69kv_is_reported_unevaluated():
    # F-6: out-of-table PCC voltages must say so, not silently skip the screen.
    result = size_ups(requirements(pcc_voltage_v=110000, pcc_short_circuit_current_a=10000,
                                   pcc_max_demand_current_a=100))
    assert any("not implemented for the entered PCC voltage" in warning for warning in result["warnings"])
