import json
import math

import pytest
from pydantic import ValidationError

from phylax.core.battery import (
    BatteryModel, estimate_peukert_exponent, import_custom_catalog, ieee485_required_ah,
    ieee485_section_sizing, load_catalog, peukert_effective_capacity, peukert_runtime_hours,
)
from phylax.core.charger import battery_charge_limit_screen, charger_check, recommended_charger_current
from phylax.core.discharge import size_constant_power
from phylax.core.performance import OperatingPoint, OverloadPoint, UPSPerformance, assess_performance, check_overload
from phylax.core.project import load_project, save_project
from phylax.core.recharge import RechargeInputs, screen_recharge
from phylax.core.redundancy import modules_needed, redundancy_summary
from phylax.core.sizing import SizingInput, _interpolate_power
from phylax.core.standards import (
    DEFAULT_DC_WINDOW, dc_bus_voltage, efficiency_at_load, recommended_string_voltage,
    temperature_assessment, temp_correction_factor,
)
from phylax.core.transfer import check_dual_bus
from phylax.core.ups import (
    annual_energy_loss, harmonic_spectrum, iec_classification, input_current, output_current,
    overload_capability, pulse_characteristics, recommend_pulses, suggest_frame_size,
    ups_efficiency_curve, validate_topology,
)
from phylax.core.ventilation import estimate_float_current, required_airflow, ventilation_screen


def model(**updates):
    values = dict(model="Test", brand="User", chemistry="VRLA/AGM", nominal_voltage=12,
                  capacity_c10_ah=100, capacity_c20_ah=120)
    values.update(updates)
    return BatteryModel(**values)


def ups_product():
    return UPSPerformance(
        manufacturer="Maker", model="Model", evidence="Datasheet rev A", conditions="25 C, unity PF",
        rating_kva=100, points=[OperatingPoint(load_percent=50, efficiency=.94, input_power_factor=.99, input_thdi_percent=4)],
        overload_points=[OverloadPoint(load_percent=150, duration_seconds=60)],
    )


@pytest.mark.parametrize("chemistry,temp,expected", [
    ("Flooded Lead-Acid", 0, 1.399), ("VRLA/AGM", -15, 1.538), ("GEL", 0, 1.176),
    ("VRLA/AGM", 40, 1.0), ("Li-ion (LiFePO4)", 0, 1.0), ("Ni-Cd", -5, 1.0),
])
def test_temperature_tables_and_credits(chemistry, temp, expected):
    assert temp_correction_factor(temp, chemistry) == pytest.approx(expected, abs=.005)


@pytest.mark.parametrize("temp,chemistry,override", [(True, "VRLA/AGM", None), (math.nan, "VRLA/AGM", None), (0, "unknown", None), (0, "VRLA/AGM", 0), (0, "VRLA/AGM", 1e-320)])
def test_temperature_rejects_invalid_values(temp, chemistry, override):
    with pytest.raises(ValueError):
        temperature_assessment(temp, chemistry, override)


def test_temperature_out_of_table_requires_override():
    with pytest.raises(ValueError, match="outside"):
        temp_correction_factor(-20, "VRLA/AGM")
    assert temperature_assessment(-20, "VRLA/AGM", 2.0)["override"] is True
    hot_override = temperature_assessment(35, "VRLA/AGM", 1.1)
    assert hot_override["override"] is True
    assert hot_override["factor"] == pytest.approx(1.1)
    assert "halves per +10 K" in hot_override["heat_warning"]
    remaining_capacity = temperature_assessment(-10, "VRLA/AGM", 0.8)
    assert remaining_capacity["entered_factor"] == pytest.approx(0.8)
    assert remaining_capacity["factor"] == pytest.approx(1.25)
    assert "remaining-capacity fraction" in remaining_capacity["basis"]
    assert "cannot grant an unsupported capacity credit" in remaining_capacity["warning"]


@pytest.mark.parametrize("fn,args", [
    (dc_bus_voltage, (230, 2)), (dc_bus_voltage, (0, 3)), (recommended_string_voltage, (0, 12)),
    (efficiency_at_load, (-.1, False, False)), (input_current, (10, 230, 1, 0)),
    (input_current, (10, 230, 1, 0)), (output_current, (10, 230, 1, 1.1)),
    (pulse_characteristics, (24,)), (harmonic_spectrum, (3,)), (recommend_pulses, (-1, False)),
    (suggest_frame_size, (0,)), (annual_energy_loss, (10, -.1)),
    (iec_classification, ("unknown",)),
])
def test_ups_validation(fn, args):
    with pytest.raises(ValueError):
        fn(*args)


def test_ups_screening_and_frame_fallbacks():
    assert input_current(10, 400, 3, .9) == pytest.approx(10000 / (math.sqrt(3) * 400 * .9))
    assert output_current(10, 230, 1) == pytest.approx(43.478, abs=.001)
    assert pulse_characteristics(12)["thdi_pct"] == 12
    assert 5 in harmonic_spectrum(6) and 13 in harmonic_spectrum(18)
    assert recommend_pulses(350, True)[0] == 18
    assert recommend_pulses(120, False)[0] == 12
    assert recommend_pulses(20, False)[0] == 6
    assert len(ups_efficiency_curve(False, False, 5)) == 5
    with pytest.raises(ValueError): ups_efficiency_curve(False, False, 1)
    loss = annual_energy_loss(100, .5, 8760, True, True, .9)
    assert loss["loss_kw"] > 0 and loss["annual_kwh"] == pytest.approx(loss["loss_kw"] * 8760)
    with pytest.raises(ValueError): annual_energy_loss(100, .5, 9000)
    assert suggest_frame_size(200) == 200
    assert suggest_frame_size(155, [100, 200]) == 200
    with pytest.raises(ValueError): suggest_frame_size(201, [100, 200])
    assert iec_classification("transformerless")["typical_class"] == "VFI"
    assert iec_classification("line-interactive", False)["typical_class"] == "VI"
    assert iec_classification("offline", False)["typical_class"] == "VFD"
    assert validate_topology(False, True, "inductive")
    assert validate_topology(True, False)
    assert validate_topology(True, True)
    assert validate_topology(False, False) == []
    with pytest.raises(ValueError): overload_capability(True, True)


@pytest.mark.parametrize("scheme,total,buses", [("N", 1, 1), ("N+1", 2, 1), ("N+2", 3, 1), ("2N", 2, 2), ("2(N+1)", 4, 2)])
def test_all_redundancy_schemes(scheme, total, buses):
    result = modules_needed(100, 100, scheme)
    assert result["total_modules"] == total and result["buses"] == buses
    assert result["normal_load_pct"] == pytest.approx(100 / total)
    if scheme == "N":
        assert result["single_module_fail_pct"] is None and result["post_failure_survives"] is False
    else:
        assert result["post_failure_survives"] is True


def test_n_scheme_with_multiple_modules_marks_single_failure_as_outage():
    result = modules_needed(200, 100, "N")
    assert result["base_modules"] == 2
    assert result["states"][1]["load_pct"] == pytest.approx(200)
    assert result["post_failure_load_pct"] == pytest.approx(200)
    assert result["overload"] is True
    assert result["post_failure_survives"] is False


def test_redundancy_bad_inputs_and_summary():
    for scheme in ("n+1", "2 (n + 1)"):
        assert modules_needed(100, 100, scheme)["scheme"] == scheme.replace(" ", "").upper()
    for args in [(0, 100, "N"), (100, 0, "N"), (math.inf, 100, "N"), (100, 100, "bad")]:
        with pytest.raises(ValueError): modules_needed(*args)
    assert len(redundancy_summary(100, 100)) == 5
    # N at multiple module counts still has no spare unit; the post-failure
    # state must use N-1 capacity rather than normal nameplate capacity.
    n_multi = modules_needed(250, 100, "N")
    assert n_multi["base_modules"] == 3
    assert n_multi["single_module_fail_pct"] == pytest.approx(125)
    assert n_multi["post_failure_survives"] is False
    over = modules_needed(100, 25, "N+1")
    assert over["post_failure_survives"] is True
    # N+1 is sized to the rounded-up N capacity, so it cannot exceed 100%
    # after one failure when load <= that same capacity.
    assert modules_needed(100, 50, "N+1")["post_failure_survives"] is True
    assert modules_needed(100, 50, "2(N+1)")["post_failure_survives"] is True
    two_n_one = modules_needed(100, 100, "2N")
    assert two_n_one["single_module_fail_pct"] is None
    two_n_two = modules_needed(100, 50, "2N")
    assert two_n_two["single_module_fail_pct"] == 100


def test_dual_bus_transfer_evidence():
    kwargs = dict(load_kva=100, modules_per_bus=2, module_kva=100, normal_a_fraction=.5)
    assert check_dual_bus(**kwargs, can_transfer_all_load=True, transfer_verified=True)["bus_loss_survives_screening"] is True
    assert check_dual_bus(**kwargs, can_transfer_all_load=None, transfer_verified=True)["bus_loss_survives_screening"] is None
    assert check_dual_bus(**kwargs, can_transfer_all_load=False, transfer_verified=True)["bus_loss_survives_screening"] is False
    for key, value in [("load_kva", 0), ("module_kva", math.nan), ("modules_per_bus", 0), ("normal_a_fraction", 1.1), ("can_transfer_all_load", 1), ("transfer_verified", None)]:
        bad = {**kwargs, "can_transfer_all_load": True, "transfer_verified": True, key: value}
        with pytest.raises(ValueError): check_dual_bus(**bad)


def test_ventilation_branches_and_validation():
    legacy = required_airflow(120, 2, 50)
    assert legacy["airflow_m3h"] == 12 and legacy["air_changes_per_h"] == .24
    assert required_airflow(120, 2)["air_changes_per_h"] is None
    lithium = ventilation_screen(chemistry="Li-ion (LiFePO4)", total_cells=120, block_capacity_ah=100, room_volume_m3=50)
    assert lithium["airflow_m3h"] == 0 and lithium["air_changes_per_h"] == 0
    v = ventilation_screen(chemistry="Flooded Lead-Acid", total_cells=120, block_capacity_ah=100, room_volume_m3=50, gassing_current_ma_per_ah=20)
    assert v["airflow_m3h"] > 0 and v["natural_opening_each_cm2"] == 28 * v["airflow_m3h"]
    assert "applies the 1.095 gas-volume factor at all modeled temperatures" in v["warning"]
    assert "Flooded/Ni-Cd current defaults are unverified generic assumptions" in v["warning"]
    with pytest.raises(NotImplementedError): estimate_float_current(100)
    for call in (
        lambda: required_airflow(100, True),
        lambda: required_airflow(100, 1e308),
        lambda: ventilation_screen(chemistry="VRLA/AGM", total_cells=120,
                                   block_capacity_ah=True),
        lambda: ventilation_screen(chemistry="VRLA/AGM", total_cells=120,
                                   block_capacity_ah=100, gassing_current_ma_per_ah=True),
        lambda: ventilation_screen(chemistry="VRLA/AGM", total_cells=10**400,
                                   block_capacity_ah=100),
    ):
        with pytest.raises(ValueError): call()
    for kwargs in [
        dict(chemistry="VRLA/AGM", total_cells=0, block_capacity_ah=100),
        dict(chemistry="VRLA/AGM", total_cells=120, block_capacity_ah=0),
        dict(chemistry="VRLA/AGM", total_cells=120, block_capacity_ah=100, room_volume_m3=-1),
        dict(chemistry="unknown", total_cells=120, block_capacity_ah=100),
        dict(chemistry="VRLA/AGM", total_cells=120, block_capacity_ah=100, gassing_current_ma_per_ah=-1),
    ]:
        with pytest.raises(ValueError): ventilation_screen(**kwargs)


def test_charger_boundaries_and_validation():
    exact = charger_check(200, 10)
    assert exact["ok"] is False and exact["recharge_time_h"] == 24 and "tapers" in exact["warning"]
    fast = charger_check(200, 50)
    assert fast["ok"] is True and fast["warning"] is None
    assert recommended_charger_current(200) == 20
    c20 = charger_check(200, 10, capacity_rating_hours=20)
    assert c20["capacity_rating_current_reference_a"] == pytest.approx(10)
    assert c20["ok"] is True and c20["capacity_rating_hours"] == 20
    assert recommended_charger_current(200, 20) == 10
    limit = battery_charge_limit_screen(20, 3.4, 5)
    assert limit["bank_limit_a"] == pytest.approx(17)
    assert limit["status"] == "exceeds_limit"
    assert battery_charge_limit_screen(10 + 5e-10, 10, 1)["status"] == "exceeds_limit"
    assert battery_charge_limit_screen(10, None, 5)["status"] == "unknown"
    with pytest.raises(ValueError): battery_charge_limit_screen(10, 3.4, 0)
    for args in [(0, 10), (100, 0), (100, 10, 0), (math.nan, 10)]:
        with pytest.raises(ValueError): charger_check(*args)
    with pytest.raises(ValueError): recommended_charger_current(-1)


def test_manufacturer_constant_power_branches():
    table = [{"runtime_minutes": 30, "end_voltage_per_cell": 1.67, "watts_per_block": 200}]
    kwargs = dict(output_power_w=1000, inverter_efficiency=.9, runtime_minutes=30, blocks_per_string=20,
                  cells_per_block=6, end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35,
                  inverter_min_dc_voltage=180, inverter_max_dc_voltage=400,
                  manufacturer_table=table, age_factor=1.25, temperature_factor=1, design_factor=1.1)
    result = size_constant_power(**kwargs)
    assert result["parallel_strings"] == 1 and result["total_blocks"] == 20
    for key, value in [("runtime_minutes", 31), ("end_voltage_per_cell", 1.8), ("inverter_efficiency", 1.2),
                       ("inverter_min_dc_voltage", 401), ("age_factor", .9), ("blocks_per_string", True),
                       ("manufacturer_table", table * 2)]:
        with pytest.raises(ValueError): size_constant_power(**{**kwargs, key: value})


def test_manufacturer_performance_and_overload():
    product = ups_product()
    result = assess_performance(product, load_kva=50, output_power_factor=.9, annual_hours=8760, conditions_match=True)
    assert result["loss_kw"] > 0 and result["annual_loss_kwh"] > 0
    assert check_overload(product, load_percent=150, duration_seconds=60, conditions_match=True)["status"] == "within_published_duration"
    assert check_overload(product, load_percent=150, duration_seconds=61, conditions_match=True)["status"] == "exceeds_published_duration"
    assert check_overload(product, load_percent=150, duration_seconds=60, conditions_match=False)["status"] == "unknown"
    assert check_overload(product, load_percent=120, duration_seconds=60, conditions_match=True)["status"] == "unknown"
    assert check_overload(product, load_percent=150 + 5e-10, duration_seconds=60,
                          conditions_match=True)["status"] == "unknown"
    with pytest.raises(ValueError, match="exactly one matching"):
        assess_performance(product, load_kva=50 + 5e-10, output_power_factor=.9,
                           annual_hours=1, conditions_match=True)
    for kwargs in [dict(load_kva=150, output_power_factor=.9, annual_hours=8760, conditions_match=True),
                   dict(load_kva=50, output_power_factor=.9, annual_hours=8760, conditions_match=False),
                   dict(load_kva=50, output_power_factor=2, annual_hours=8760, conditions_match=True)]:
        with pytest.raises(ValueError): assess_performance(product, **kwargs)
    for kwargs in [dict(load_percent=100, duration_seconds=60, conditions_match=True),
                   dict(load_percent=150, duration_seconds=0, conditions_match=True)]:
        with pytest.raises(ValueError): check_overload(product, **kwargs)


def test_pydantic_model_validation_branches():
    with pytest.raises(ValidationError): OperatingPoint(load_percent=101, efficiency=1.1, input_power_factor=1, input_thdi_percent=0)
    product = ups_product()
    with pytest.raises(ValidationError): UPSPerformance(**{**product.model_dump(), "points": product.points * 2})
    with pytest.raises(ValidationError): UPSPerformance(**{**product.model_dump(), "overload_points": product.overload_points * 2})
    with pytest.raises(ValidationError): UPSPerformance(**{**product.model_dump(), "manufacturer": " "})


def recharge_data(**updates):
    values = dict(bank_capacity_ah=200, discharged_fraction=.8, charger_max_a=20, simultaneous_dc_load_a=0,
                  battery_max_charge_a=20, available_recharge_h=24, manufacturer_recharge_time_h=None,
                  manufacturer_conditions_match=None, evidence="Datasheet and charger limits")
    values.update(updates)
    return RechargeInputs(**values)


def test_recharge_status_branches():
    assert screen_recharge(recharge_data())["status"] == "unknown"
    assert screen_recharge(recharge_data(manufacturer_recharge_time_h=12, manufacturer_conditions_match=True))["status"] == "manufacturer_time_within_available"
    assert screen_recharge(recharge_data(manufacturer_recharge_time_h=25, manufacturer_conditions_match=True))["status"] == "manufacturer_time_exceeds_available"
    assert screen_recharge(recharge_data(manufacturer_recharge_time_h=1, manufacturer_conditions_match=True))["status"] == "inconsistent_evidence"
    assert screen_recharge(recharge_data(manufacturer_recharge_time_h=12, manufacturer_conditions_match=False))["status"] == "unknown"
    assert screen_recharge(recharge_data(charger_max_a=5))["status"] == "cannot_meet_under_assumptions"
    assert screen_recharge(recharge_data(simultaneous_dc_load_a=20))["theoretical_minimum_h"] is None
    with pytest.raises(ValidationError): RechargeInputs(**{**recharge_data().model_dump(), "evidence": " "})


def test_battery_aliases_peukert_and_ieee_helpers():
    aliased = BatteryModel.from_dict({"name": "Alias", "brand": "User", "chemistry": "GEL", "voltage": 12, "capacity_ah": 50})
    assert aliased.rated_ah == 50 and aliased.rated_hours == 20
    with pytest.raises(ValueError): BatteryModel.from_dict([])
    with pytest.raises(ValueError): BatteryModel(model="", brand="", chemistry="VRLA/AGM", nominal_voltage=12, capacity_c20_ah=10)
    with pytest.raises(ValueError): BatteryModel(model="X", brand="Y", chemistry="VRLA/AGM", nominal_voltage=12)
    with pytest.raises(ValueError): model(equalize_voltage_per_cell=2.0)
    assert peukert_effective_capacity(100, 20, 5, 1.2) > 50
    assert peukert_runtime_hours(100, 20, 5, 1.2) == pytest.approx(20)
    for args in [(0, 20, 5, 1.2), (100, 0, 5, 1.2), (100, 20, 5, .9),
                 (True, 20, 5, 1.2), (100, 20, 5, math.nan),
                 (1e308, 1e-308, 1e308, 2)]:
        with pytest.raises(ValueError): peukert_effective_capacity(*args)
    for args in [(True, 20, 5, 1.2), (100, 20, 5, math.nan), (100, 20, 5, math.inf),
                 (1e308, 1e-308, 1e-308, 2)]:
        with pytest.raises(ValueError): peukert_runtime_hours(*args)
    with pytest.raises(ValueError): estimate_peukert_exponent(True, 10, 20, 20)
    energy = ieee485_required_ah(1000, 1, 240, "VRLA/AGM", temperature_factor=1)
    assert energy["required_ah"] > 0
    with pytest.raises(ValueError): ieee485_required_ah(1000, 1, 240, "VRLA/AGM")


def test_ieee485_energy_screen_rejects_a_subunity_ah_multiplier():
    with pytest.raises(ValueError, match="required-Ah multiplier >= 1"):
        ieee485_required_ah(1000, 1, 240, "VRLA/AGM", temperature_factor=.8)


def test_ieee485_sections_validation_and_zero_section():
    sections = [{"current_a": 10, "duration_h": 1}, {"current_a": 5, "duration_h": 1}]
    result = ieee485_section_sizing(sections, {1: 2, 2: 3}, temperature_factor=1)
    with pytest.raises(ValueError, match="Exactly one manufacturer Kt factor"):
        ieee485_section_sizing([{"current_a": 10, "duration_h": 1 + 5e-10}],
                               {1: 2}, temperature_factor=1)
    assert result["governing_section"] == 1 and result["required_ah"] > 0
    for args in [([], {1: 1}, 1), (sections, {}, 1), (sections, {1: 0, 2: 3}, 1),
                 (sections, {1: 2, 3: 3}, 1), ([{"current_a": -1, "duration_h": 1}], {1: 2}, 1),
                 ([{"current_a": 1, "duration_h": 0}], {1: 2}, 1),
                 (sections, {1: 2, 2: 3}, .8)]:
        with pytest.raises(ValueError): ieee485_section_sizing(args[0], args[1], temperature_factor=args[2])


def test_catalog_corruption_and_csv_whitespace(tmp_path):
    bad = tmp_path / "bad.json"; bad.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError): load_catalog(tmp_path)
    bad.write_text(json.dumps({"models": "not a list"}), encoding="utf-8")
    with pytest.raises(ValueError): load_catalog(tmp_path)
    bad.unlink(); (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError): load_catalog(tmp_path)
    (tmp_path / "broken.json").unlink()
    csv_path = tmp_path / "data.csv"
    csv_path.write_text(" model , brand , chemistry , voltage , capacity_ah \n Legacy , User , GEL , 12 , 50 \n", encoding="utf-8")
    assert import_custom_catalog(csv_path)[0].model == "Legacy"
    unsupported = tmp_path / "data.yaml"; unsupported.write_text("models: []", encoding="utf-8")
    with pytest.raises(ValueError): import_custom_catalog(unsupported)


def test_project_rejects_malformed_documents(tmp_path):
    for content in ["not json", "[]", '{"inputs": {}}', '{"version": 1, "inputs": {}}']:
        path = tmp_path / "bad.upsproj"; path.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError): load_project(path)


def test_interpolation_exact_loglog_and_missing_rows():
    rows = [{"runtime_minutes": 10, "end_voltage_per_cell": 1.67, "watts_per_block": 300},
            {"runtime_minutes": 20, "end_voltage_per_cell": 1.67, "watts_per_block": 200}]
    assert _interpolate_power(rows, 10, 1.67)[0] == 300
    assert 200 < _interpolate_power(rows, 14, 1.67)[0] < 300
    assert _interpolate_power(rows, 30, 1.67)[0] is None
    assert _interpolate_power(rows, 15, 1.8)[0] is None
    assert _interpolate_power(rows, 5, 1.67)[0] is None


def test_per_module_normal_load_matches_normal_load_pct():
    # F-4: each module carries load/total, i.e. normal_load_pct — not 100/total.
    result = modules_needed(200, 100, "N+1")
    assert result["total_modules"] == 3
    assert result["per_module_normal_load_pct"] == pytest.approx(200 / 300 * 100)
    assert result["per_module_normal_load_pct"] == pytest.approx(result["normal_load_pct"])


def test_dc_bus_uses_rectifier_mean_values():
    # F-7: 3-phase 6-pulse mean 1.35; single-phase full-bridge mean 0.9003.
    assert dc_bus_voltage(400, 3) == pytest.approx(540.0)
    assert dc_bus_voltage(230, 1) == pytest.approx(207.07, rel=1e-4)
