"""Unit tests for the off-grid solar screening engine."""
import pytest

from phylax.core.solar import SolarInput, size_solar
from phylax.core.solar.irradiance import design_month_psh

PANEL = "Mono 400W template"
BATTERY = "GEL 12V 200Ah template"
INVERTER = "Off-grid 5 kVA template"


def test_design_month_defaults_to_worst():
    selected = design_month_psh(monthly_psh=[4.5, 4.5, 4.5, 3.2] + [4.5] * 8, month_index=None)
    assert (selected["design_month"], selected["design_psh"]) == ("Apr", 3.2)


def test_explicit_design_month_is_flagged():
    selected = design_month_psh(monthly_psh=[3.0] + [5.0] * 11, month_index=6)
    assert selected["design_month"] == "Jul"
    assert "shortfall risk" in selected["note"]


def test_custom_psh_uses_minimum():
    selected = design_month_psh(monthly_psh=[4.2, 3.9], month_index=None)
    assert selected["design_psh"] == 3.9
    with pytest.raises(ValueError, match="Month index"):
        design_month_psh(monthly_psh=[4.0] * 12, month_index=12)


def test_acceptance_f_8kwh_day_sizing():
    result = size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=2, system_voltage_v=48,
        panel_model=PANEL, inverter_model=INVERTER, battery_model=BATTERY,
        peak_load_kw=3, depth_of_discharge=0.5, monthly_psh=[4.5] * 12))
    assert result["system_efficiency"] == pytest.approx(0.95 * 0.98 * 0.98 * 0.98 * 0.9 * 0.94 * 0.98)
    assert result["required_array_wp"] == pytest.approx(8000 / (4.5 * result["system_efficiency"]))
    assert result["required_array_wp"] == pytest.approx(2398.17, rel=1e-4)
    assert result["panel_count"] == 6
    assert result["installed_wp"] == pytest.approx(2400.0)
    assert result["daily_surplus_wh"] == pytest.approx(6.12, rel=1e-2)
    assert result["required_battery_ah"] == pytest.approx(16000 / (48 * 0.5 * 0.94 * 0.98))
    assert (result["battery_series"], result["battery_parallel"]) == (4, 4)
    assert result["battery_units"] == 16
    assert result["inverter_check"]["passes"] is True
    assert result["daily_surplus_wh"] > 0


def test_acceptance_g_design_month_psh_change_rescales_array():
    mild = size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, battery_model=BATTERY, depth_of_discharge=0.5,
        monthly_psh=[4.5] * 12))
    harsh = size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, battery_model=BATTERY, depth_of_discharge=0.5,
        monthly_psh=[4.5, 4.5, 4.5, 3.2] + [4.5] * 8))
    assert harsh["psh"]["design_month"] == "Apr"
    assert harsh["required_array_wp"] == pytest.approx(mild["required_array_wp"] * 4.5 / 3.2)
    assert harsh["panel_count"] > mild["panel_count"]


def test_schedule_mode_totals_energy():
    result = size_solar(SolarInput(
        schedule_loads=[{"name": "Lights", "power_w": 200, "hours": 5},
                        {"name": "Pump", "power_w": 1500, "hours": 2}],
        autonomy_days=1, system_voltage_v=48, panel_model=PANEL,
        battery_model=BATTERY, depth_of_discharge=0.5, monthly_psh=[5.0] * 12))
    assert result["daily_energy_wh"] == pytest.approx(4000.0)


def test_missing_energy_is_rejected():
    with pytest.raises(ValueError, match="Wh/day or a load schedule"):
        SolarInput(system_voltage_v=48, panel_model=PANEL, battery_model=BATTERY,
                   depth_of_discharge=0.5, monthly_psh=[5.0])


def test_unknown_models_are_rejected():
    with pytest.raises(ValueError, match="Unknown PV panel"):
        size_solar(SolarInput(daily_energy_wh=1000, system_voltage_v=48, panel_model="Nope",
                              battery_model=BATTERY, depth_of_discharge=0.5, monthly_psh=[5.0]))


def test_system_voltage_must_match_unit_voltage():
    with pytest.raises(ValueError, match="not a multiple"):
        size_solar(SolarInput(daily_energy_wh=1000, system_voltage_v=36, panel_model=PANEL,
                              battery_model="LiFePO4 48V 100Ah template",
                              depth_of_discharge=0.5, monthly_psh=[5.0]))


def test_peak_overload_and_dod_violations_warn():
    result = size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, inverter_model="Off-grid 3 kVA template",
        battery_model=BATTERY, peak_load_kw=4, depth_of_discharge=0.9,
        monthly_psh=[5.0] * 12))
    assert result["inverter_check"]["passes"] is False
    assert any("exceeds inverter" in warning for warning in result["warnings"])
    assert any("DOD" in warning for warning in result["warnings"])


BERLIN_PSH = [1.0, 1.6, 2.7, 3.8, 4.6, 4.9, 4.8, 4.3, 3.3, 2.1, 1.2, 0.8]
GRID_INVERTER = "Grid 5 kW template"


def _on_grid(**overrides):
    inputs = dict(system_type="on-grid", panel_model=PANEL, monthly_psh=BERLIN_PSH,
                  annual_consumption_kwh=4000)
    inputs.update(overrides)
    return size_solar(SolarInput(**inputs))


def test_on_grid_requires_annual_consumption_and_12_months():
    with pytest.raises(ValueError, match="Annual consumption"):
        SolarInput(system_type="on-grid", panel_model=PANEL, monthly_psh=BERLIN_PSH)
    with pytest.raises(ValueError, match="12 monthly PSH"):
        SolarInput(system_type="on-grid", panel_model=PANEL, monthly_psh=[4.0],
                   annual_consumption_kwh=4000)


def test_acceptance_h_berlin_house_sizing():
    result = _on_grid()
    assert result["annual_psh"] == pytest.approx(1070.1, rel=1e-4)
    assert result["required_array_wp"] == pytest.approx(4000 / (1070.1 * 0.80) * 1000, rel=1e-4)
    assert result["panel_count"] == 12
    assert result["installed_kwp"] == pytest.approx(4.8)
    assert result["annual_yield_kwh"] == pytest.approx(4.8 * 1070.1 * 0.80, rel=1e-4)
    assert result["inverter"]["model"] == GRID_INVERTER
    assert result["dc_ac_ratio"] == pytest.approx(4.8 / 5.0)


def test_on_grid_string_window_uses_temperature_correction():
    result = _on_grid()
    check = result["string_check"]
    assert check["voc_cold_v"] == pytest.approx(49.2 * (1 + 0.0027 * 35), rel=1e-6)
    assert check["vmp_hot_v"] == pytest.approx(40.5 * (1 - 0.0035 * 45), rel=1e-6)
    assert (check["min_panels"], check["max_panels"]) == (5, 18)
    assert check["passes"] is True
    assert (check["strings"], check["panels_per_string"]) == (1, 12)


def test_on_grid_area_cap_warns_and_limits_array():
    result = _on_grid(available_area_m2=10)
    assert result["panel_count"] == 5  # 400W panel is ~1.95 m2
    assert any("caps the array" in warning for warning in result["warnings"])


def test_on_grid_nec690_current_screens():
    result = _on_grid()
    code = result["code_checks"]
    assert code["pv_source_max_a"] == pytest.approx(10.45 * 1.25)
    assert code["pv_conductor_basis_a"] == pytest.approx(10.45 * 1.25 * 1.25)
    assert code["inverter_circuit_a"] == pytest.approx(5000 / 230 * 1.25)


def test_on_grid_self_consumption_and_payback():
    result = _on_grid(import_price=0.30, feed_in_tariff=0.08, cost_per_kwp=1200,
                      fixed_cost=500, currency="EUR")
    econ = result["economics"]
    assert econ["self_kwh"] == pytest.approx(result["annual_yield_kwh"] * 0.35)
    assert econ["feed_kwh"] == pytest.approx(result["annual_yield_kwh"] - econ["self_kwh"])
    assert econ["import_kwh"] == pytest.approx(4000 - econ["self_kwh"])
    assert econ["capex"] == pytest.approx(4.8 * 1200 + 500)
    assert econ["annual_savings"] == pytest.approx(econ["self_kwh"] * 0.30 + econ["feed_kwh"] * 0.08)
    assert econ["payback_years"] == pytest.approx(econ["capex"] / econ["annual_savings"])
    assert any("Simple payback" in warning for warning in result["warnings"])


def test_on_grid_missing_tariffs_skip_economics():
    result = _on_grid()
    assert result["economics"]["payback_years"] is None
    assert any("simple-payback" in warning for warning in result["warnings"])


def test_on_grid_impossible_string_window_fails():
    result = _on_grid(grid_inverter_model="Grid 3 kW template", min_ambient_c=-10,
                      max_cell_temp_c=70, offset_target_pct=10)
    # 2-panel array cannot reach the 3 kW tracker's MPPT minimum.
    assert result["panel_count"] == 2
    assert result["string_check"]["passes"] is False
