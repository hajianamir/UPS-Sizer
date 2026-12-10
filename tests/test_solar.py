"""Unit tests for the off-grid solar screening engine."""
import pytest

from ups_sizer.core.solar import SolarInput, size_solar
from ups_sizer.core.solar.irradiance import design_month_psh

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
    assert result["system_efficiency"] == pytest.approx(0.95 * 0.98 * 0.98 * 0.98 * 0.9)
    assert result["required_array_wp"] == pytest.approx(8000 / (4.5 * result["system_efficiency"]))
    assert result["panel_count"] == 6
    assert result["installed_wp"] == pytest.approx(2400.0)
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
