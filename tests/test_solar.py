"""Unit tests for the off-grid solar screening engine."""
import pytest

from phylax.core.solar import SolarInput, load_solar_catalogs, size_solar
from phylax.core.solar.irradiance import design_month_psh
from phylax.core.solar.sizing import _ceil_count

PANEL = "Mono 400W template"
BATTERY = "GEL 12V 200Ah template"
INVERTER = "Off-grid 5 kVA template"


@pytest.mark.parametrize(("required", "expected"), [
    (1e-20, 1),
    (1.0, 1),
    (1.0 + 5e-13, 2),
    (2.0 + 5e-13, 3),
])
def test_solar_required_component_counts_round_up_without_fixed_epsilon(required, expected):
    assert _ceil_count(required) == expected


def test_solar_component_count_rejects_nonfinite_or_unrepresentable_values():
    for value in (0, -1, float("nan"), float("inf"), 2**54):
        with pytest.raises(ValueError, match="Required component count"):
            _ceil_count(value)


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


def test_tiny_positive_off_grid_load_still_requires_one_panel_and_battery_string():
    result = size_solar(SolarInput(
        daily_energy_wh=1e-12, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, battery_model=BATTERY, depth_of_discharge=0.5,
        monthly_psh=[5.0]))
    assert result["panel_count"] == 1
    assert result["battery_parallel"] == 1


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


@pytest.mark.parametrize("row, message", [
    ({"power_w": True, "hours": 1}, "power_w must be a finite"),
    ({"power_w": 100, "hours": float("nan")}, "hours must be a finite"),
    ({"power_w": float("inf"), "hours": 1}, "power_w must be a finite"),
    ({"power_w": 100, "hours": 24.01}, "must not exceed 24"),
    ({"power_w": 1e308, "hours": 2}, "energy must be finite"),
    ({"power_w": 100_000_001, "hours": 1}, "must not exceed 100,000,000"),
])
def test_schedule_rejects_invalid_daily_load_rows(row, message):
    with pytest.raises(ValueError, match=message):
        SolarInput(
            schedule_loads=[row], system_voltage_v=48, panel_model=PANEL,
            battery_model=BATTERY, depth_of_discharge=0.5, monthly_psh=[5.0] * 12)


def test_schedule_rejects_overflowing_total_energy():
    with pytest.raises(ValueError, match="Total schedule energy must be finite"):
        SolarInput(
            schedule_loads=[{"power_w": 1e308, "hours": 1},
                            {"power_w": 1e308, "hours": 1}],
            system_voltage_v=48, panel_model=PANEL, battery_model=BATTERY,
            depth_of_discharge=0.5, monthly_psh=[5.0] * 12)


def test_schedule_rejects_energy_above_supported_input_limit():
    with pytest.raises(ValueError, match="must not exceed 100,000,000"):
        SolarInput(
            schedule_loads=[{"power_w": 60_000_000, "hours": 1},
                            {"power_w": 60_000_000, "hours": 1}],
            system_voltage_v=48, panel_model=PANEL, battery_model=BATTERY,
            depth_of_discharge=0.5, monthly_psh=[5.0] * 12)


def test_off_grid_rejects_underflowing_psh_basis():
    with pytest.raises(ValueError, match="outside the finite numeric range"):
        size_solar(SolarInput(
            daily_energy_wh=1000, system_voltage_v=48, panel_model=PANEL,
            battery_model=BATTERY, depth_of_discharge=0.5, monthly_psh=[5e-324]))


def test_on_grid_rejects_nonfinite_required_array_size():
    with pytest.raises(ValueError, match="outside the finite numeric range"):
        _on_grid(monthly_psh=[5e-324] * 12)


def test_missing_energy_is_rejected():
    with pytest.raises(ValueError, match="Wh/day or a load schedule"):
        SolarInput(system_voltage_v=48, panel_model=PANEL, battery_model=BATTERY,
                   depth_of_discharge=0.5, monthly_psh=[5.0])


@pytest.mark.parametrize("monthly_psh", [
    [0.0] * 12,
    [-1.0] + [5.0] * 11,
    [1e308] * 12,
])
def test_monthly_psh_rejects_nonpositive_or_overflowing_annual_resource(monthly_psh):
    expected = "positive" if any(value <= 0 for value in monthly_psh) else "finite"
    with pytest.raises(ValueError, match=expected):
        _on_grid(monthly_psh=monthly_psh)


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


def test_off_grid_inverter_and_dod_checks_do_not_hide_small_excesses():
    catalogs = load_solar_catalogs()
    inverter = next(row for row in catalogs["pv_inverters"]["inverters"]
                    if row["model"] == "Off-grid 5 kVA template")
    inverter["continuous_kva"] = 4 - 5e-10
    battery = next(row for row in catalogs["pv_batteries"]["batteries"]
                   if row["model"] == BATTERY)
    battery["max_dod"] = .5
    result = size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, inverter_model=inverter["model"], battery_model=BATTERY,
        peak_load_kw=4, peak_load_power_factor=1, depth_of_discharge=.5 + 5e-10,
        monthly_psh=[5.0] * 12), catalogs)
    assert result["inverter_check"]["passes"] is False
    assert any("exceeds inverter continuous rating" in warning for warning in result["warnings"])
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


def test_on_grid_string_window_uses_conservative_integer_boundaries():
    catalogs = load_solar_catalogs()
    panel = next(x for x in catalogs["pv_panels"]["panels"] if x["model"] == PANEL)
    inverter = next(x for x in catalogs["pv_grid_inverters"]["inverters"]
                    if x["model"] == GRID_INVERTER)
    inverter.update({"ac_kw": 10, "max_dc_v": 1200, "mppt_min_v": 100,
                     "mppt_max_v": 1000})
    voc_cold = panel["voc_v"] * (1 + panel["voc_temp_coeff_pct_per_c"] / 100 * (-10 - 25))
    vmp_cold = panel["vmp_v"] * (1 - .0035 * (-10 - 25))
    vmp_hot = panel["vmp_v"] * (1 - .0035 * (70 - 25))
    cfg = dict(system_type="on-grid", annual_consumption_kwh=4000,
               panel_model=PANEL, grid_inverter_model=GRID_INVERTER,
               monthly_psh=BERLIN_PSH, min_ambient_c=-10, max_cell_temp_c=70)

    # A voltage upper bound just below 10 whole panels must floor to 9;
    # a fixed +epsilon incorrectly permits 10.
    inverter["max_dc_v"] = voc_cold * (10 - 5e-10)
    inverter["mppt_max_v"] = 1000
    assert size_solar(SolarInput(**cfg), catalogs)["string_check"]["max_panels"] == 9

    # The MPPT upper bound independently applies the same cold-Vmp ceiling.
    inverter["max_dc_v"] = 1200
    inverter["mppt_max_v"] = vmp_cold * (10 - 5e-10)
    assert size_solar(SolarInput(**cfg), catalogs)["string_check"]["max_panels"] == 9

    # The MPPT lower bound just above 5 panels must ceil to 6; a fixed -epsilon
    # incorrectly admits 5 panels.
    inverter["mppt_max_v"] = 1000
    inverter["mppt_min_v"] = vmp_hot * (5 + 5e-10)
    assert size_solar(SolarInput(**cfg), catalogs)["string_check"]["min_panels"] == 6


def test_on_grid_string_window_uses_temperature_correction():
    result = _on_grid()
    check = result["string_check"]
    assert check["voc_cold_v"] == pytest.approx(49.2 * (1 + 0.0027 * 35), rel=1e-6)
    assert check["vmp_cold_v"] == pytest.approx(40.5 * (1 + 0.0035 * 35), rel=1e-6)
    assert check["vmp_hot_v"] == pytest.approx(40.5 * (1 - 0.0035 * 45), rel=1e-6)
    assert (check["min_panels"], check["max_panels"]) == (5, 17)
    assert check["passes"] is True
    assert (check["strings"], check["panels_per_string"]) == (1, 12)


def test_off_grid_peak_kva_uses_entered_power_factor():
    cfg = SolarInput(
        daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
        panel_model=PANEL, inverter_model=INVERTER, battery_model=BATTERY,
        peak_load_kw=4.5, peak_load_power_factor=.8, depth_of_discharge=.5,
        monthly_psh=[4.5] * 12)
    result = size_solar(cfg)
    assert result["inverter_check"]["peak_load_kva"] == pytest.approx(5.625)
    assert result["inverter_check"]["passes"] is False
    assert any("5.62 kVA" in warning for warning in result["warnings"])


def test_auto_grid_inverter_rejects_a_rating_just_below_dc_ac_requirement():
    cfg = SolarInput(system_type="on-grid", annual_consumption_kwh=4000,
                     panel_model=PANEL, monthly_psh=[4.5] * 12)
    baseline = size_solar(cfg)
    required_ac_kw = baseline["installed_kwp"] / cfg.max_dc_ac_ratio
    catalogs = load_solar_catalogs()
    inverter = catalogs["pv_grid_inverters"]["inverters"][0]
    catalogs["pv_grid_inverters"]["inverters"] = [inverter]
    inverter["ac_kw"] = required_ac_kw - 5e-10
    result = size_solar(cfg, catalogs)
    assert result["dc_ac_ratio"] > cfg.max_dc_ac_ratio
    assert any("exceeds the largest screening inverter" in warning for warning in result["warnings"])
    assert any("DC/AC ratio" in warning and "exceeds the" in warning
               for warning in result["warnings"])


def test_on_grid_parallel_strings_are_aggregated_per_mppt_tracker():
    catalogs = load_solar_catalogs()
    inverter = next(x for x in catalogs["pv_grid_inverters"]["inverters"]
                    if x["model"] == "Grid 8 kW template")
    inverter["max_input_a_per_tracker"] = 2 * 11.4 * 1.25 - 5e-10
    cfg = SolarInput(
        system_type="on-grid", annual_consumption_kwh=21_500,
        panel_model="Mono 450W template", grid_inverter_model=inverter["model"],
        monthly_psh=[4.5] * 12)
    result = size_solar(cfg, catalogs)
    check = result["string_check"]
    assert check["strings"] == 3
    assert check["tracker_string_counts"] == [1, 2]
    assert check["tracker_string_lengths_compatible"] is True
    assert check["tracker_string_panel_counts"] == [[13], [12, 12]]
    assert check["tracker_input_current_a"][1] == pytest.approx(2 * 11.4 * 1.25)
    assert check["tracker_input_current_a"][1] > check["tracker_input_current_limit_a"]
    assert check["passes"] is False
    assert any("parallel-string input current" in warning for warning in result["warnings"])


def test_parallel_mppt_strings_are_grouped_by_equal_string_length():
    catalogs = load_solar_catalogs()
    inverter = next(x for x in catalogs["pv_grid_inverters"]["inverters"]
                    if x["model"] == "Grid 8 kW template")
    inverter.update({"ac_kw": 50, "max_dc_v": 1200, "mppt_max_v": 1000,
                     "mppt_trackers": 3, "max_strings_per_tracker": 2,
                     "max_input_a_per_tracker": 100})
    cfg = SolarInput(
        system_type="on-grid", annual_consumption_kwh=57_900,
        panel_model="Mono 450W template", grid_inverter_model=inverter["model"],
        monthly_psh=[4.5] * 12, max_dc_ac_ratio=2,
        min_ambient_c=-10, max_cell_temp_c=70,
    )
    result = size_solar(cfg, catalogs)
    check = result["string_check"]
    assert result["panel_count"] == 98
    assert check["string_panel_counts"] == [20, 20, 20, 19, 19]
    assert check["tracker_string_lengths_compatible"] is True
    assert check["tracker_string_counts"] == [2, 1, 2]
    assert check["tracker_string_panel_counts"] == [[20, 20], [20], [19, 19]]
    assert check["passes"] is True


def test_parallel_tracker_rejects_unplaceable_unequal_string_lengths():
    catalogs = load_solar_catalogs()
    inverter = next(x for x in catalogs["pv_grid_inverters"]["inverters"]
                    if x["model"] == "Grid 8 kW template")
    inverter.update({"ac_kw": 60, "max_dc_v": 1200, "mppt_max_v": 1000,
                     "mppt_trackers": 3, "max_strings_per_tracker": 2,
                     "max_input_a_per_tracker": 100})
    cfg = SolarInput(
        system_type="on-grid", annual_consumption_kwh=70_364,
        panel_model="Mono 450W template", grid_inverter_model=inverter["model"],
        monthly_psh=[4.5] * 12, max_dc_ac_ratio=2,
        min_ambient_c=-10, max_cell_temp_c=70,
    )
    result = size_solar(cfg, catalogs)
    check = result["string_check"]
    assert result["panel_count"] == 119
    assert check["string_panel_counts"] == [20, 20, 20, 20, 20, 19]
    assert check["tracker_string_assignment_valid"] is False
    assert check["tracker_string_panel_counts"] is None
    assert check["passes"] is False
    assert "equal-length parallel strings cannot be allocated" in check["detail"]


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
