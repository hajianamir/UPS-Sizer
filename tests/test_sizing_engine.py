import math

import pytest

from phylax.core.battery import load_catalog
from phylax.core.sizing import SizingError, SizingInput, calculate_sizing
from phylax.core.standards import temperature_assessment


def battery(model):
    return next(item for item in load_catalog() if item.model == model)


def config(model="CSB HR1234W", **updates):
    record = battery(model)
    values = dict(
        project_name="Acceptance test", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        industrial=False, load_type="it", topology="transformerless", iec_class="VFI", pulses=6,
        redundancy="N", module_kva=10, autonomy_hours=0, autonomy_minutes=30,
        chemistry=record.chemistry, battery_model=record.model, inverter_efficiency=.92,
        ac_efficiency=.95, input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35, charger_current_a=20,
    )
    values.update(updates)
    return SizingInput(**values)


def test_acceptance_a_single_phase_commercial():
    result = calculate_sizing(config(), battery("CSB HR1234W"))
    assert result["autonomy"]["total_minutes"] == 30
    assert result["battery"]["sizing_method"] == "manufacturer-power"
    assert result["runtime"]["minutes_by_load_percent"]["100"] >= 30
    assert result["battery"]["end_string_voltage_v"] >= 180
    assert result["battery"]["max_charge_string_voltage_v"] <= 480
    assert result["battery"]["total_blocks"] == result["battery"]["series_blocks"] * result["battery"]["parallel_strings"]


def test_heuristic_battery_voltage_outside_manual_window_is_disclosed():
    result = calculate_sizing(config(), battery("CSB HR1234W"))
    assert any("heuristic" in warning and "clamped to a feasible series count" in warning
               for warning in result["warnings"])
    assert 180 <= result["battery"]["end_string_voltage_v"] <= 480
    assert result["battery"]["max_charge_string_voltage_v"] <= 480


def test_acceptance_b_three_phase_industrial():
    cfg = config("EnerSys DataSafe 12HX540", load_kva=200, input_phases=3, output_phases=3,
                 input_voltage=400, output_voltage=400, industrial=True, topology="transformer-based",
                 pulses=18, module_kva=200, autonomy_hours=1, autonomy_minutes=0,
                 dc_min_voltage=300, dc_max_voltage=600, charger_current_a=100)
    result = calculate_sizing(cfg, battery("EnerSys DataSafe 12HX540"))
    assert result["ups"]["pulse"]["thdi_pct"] < 5
    assert 300 <= result["battery"]["string_voltage_v"] <= 600
    assert result["runtime"]["minutes_by_load_percent"]["100"] >= 60
    assert any("overload" in warning.lower() for warning in result["warnings"])


def test_acceptance_c_redundant_dual_bus_lithium():
    cfg = config("LiFePO4 51.2V 100Ah BMS template", load_kva=500, input_phases=3, output_phases=3,
                 input_voltage=400, output_voltage=400, redundancy="2N", module_kva=250,
                 autonomy_minutes=10, dc_min_voltage=180, dc_max_voltage=800,
                 end_voltage_per_cell=2.5, max_charge_voltage_per_cell=3.6, charger_current_a=100)
    result = calculate_sizing(cfg, battery("LiFePO4 51.2V 100Ah BMS template"))
    assert result["redundancy"]["total_modules"] == 4
    assert result["redundancy"]["normal_load_pct"] <= 50
    assert result["redundancy"]["post_failure_survives"] is True
    assert result["redundancy"]["buses"] == 2
    assert result["runtime"]["minutes_by_load_percent"]["100"] >= 10


def test_acceptance_d_autonomy_hours_and_linear_energy_scaling():
    model = "Panasonic LC-P12200BP"
    two = calculate_sizing(config(model, load_kva=50, input_phases=3, output_phases=3,
                                  input_voltage=400, output_voltage=400, module_kva=50,
                                  autonomy_hours=2, autonomy_minutes=0, sizing_method="energy-linear",
                                  dc_min_voltage=300, dc_max_voltage=600, charger_current_a=100), battery(model))
    four = calculate_sizing(config(model, load_kva=50, input_phases=3, output_phases=3,
                                   input_voltage=400, output_voltage=400, module_kva=50,
                                   autonomy_hours=4, autonomy_minutes=0, sizing_method="energy-linear",
                                   dc_min_voltage=300, dc_max_voltage=600, charger_current_a=100), battery(model))
    assert four["battery_sizing"]["energy_required_ah"] == pytest.approx(2 * two["battery_sizing"]["energy_required_ah"])
    assert four["runtime"]["minutes_by_load_percent"]["100"] >= 240
    assert four["curves"]["discharge"][-1]["minutes"] >= 240


def test_acceptance_e_undersized_charger_warns_and_actual_time_is_unknown():
    result = calculate_sizing(config(charger_current_a=10, custom_block_ah=200,
                                     custom_capacity_rating_hours=20), battery("CSB HR1234W"))
    assert result["charger"]["ok"] is False
    assert result["charger"]["capacity_rating_hours"] == 20
    assert result["charger"]["min_charger_current_a"] == pytest.approx(200 * result["battery_sizing"]["parallel_strings"] / 20)
    assert result["charger"]["min_charger_current_a"] > 10
    assert result["charger"]["recharge_time_h"] >= 24
    assert "Unknown" in result["charger"]["actual_recharge_time"]
    assert any("charger" in warning.lower() for warning in result["warnings"])


def test_custom_capacity_without_rating_duration_does_not_claim_rate_reference():
    result = calculate_sizing(config(charger_current_a=10, custom_block_ah=200), battery("CSB HR1234W"))
    assert result["charger"]["capacity_rating_hours"] is None
    assert result["charger"]["capacity_rating_current_reference_a"] is None
    assert result["charger"]["ok"] is None
    assert any("rating duration was not supplied" in warning for warning in result["warnings"])


def test_acceptance_f_temperature_derating_increases_ah():
    model = "Panasonic LC-P12200BP"
    warm = calculate_sizing(config(model, load_kva=50, input_phases=3, output_phases=3,
                                   input_voltage=400, output_voltage=400, module_kva=50,
                                   autonomy_hours=1, autonomy_minutes=0, ambient_temp_c=25,
                                   dc_min_voltage=300, dc_max_voltage=600, charger_current_a=100), battery(model))
    cold = calculate_sizing(config(model, load_kva=50, input_phases=3, output_phases=3,
                                   input_voltage=400, output_voltage=400, module_kva=50,
                                   autonomy_hours=1, autonomy_minutes=0, ambient_temp_c=0,
                                   dc_min_voltage=300, dc_max_voltage=600, charger_current_a=100), battery(model))
    assert cold["battery_sizing"]["temperature_factor"] > warm["battery_sizing"]["temperature_factor"]
    assert cold["battery_sizing"]["energy_required_ah"] > warm["battery_sizing"]["energy_required_ah"]


def test_runtime_decreases_monotonically_with_load():
    result = calculate_sizing(config(), battery("CSB HR1234W"))
    values = [result["runtime"]["minutes_by_load_percent"][key] for key in ("25", "50", "75", "100")]
    assert all(left > right for left, right in zip(values, values[1:]))


def test_enersys_hx400_uses_exact_published_sixty_minute_datum():
    model = battery("EnerSys DataSafe 12HX400")
    result = calculate_sizing(
        config(model.model, autonomy_hours=1, autonomy_minutes=0, sizing_method="manufacturer-power"), model,
    )
    evidence = result["battery"]["manufacturer_power"]
    assert evidence["runtime_minutes"] == 60
    assert evidence["watts_per_block"] == pytest.approx(136.1 * 6)
    assert evidence["basis"] == "Exact manufacturer power datum"
    assert "EMEA-EN-PD-DS-HX-HX-0223" in evidence["source_revision"]


def test_csb_gp_catalog_rows_drive_exact_manufacturer_power_sizing():
    models = ["CSB GP1272", "CSB GP12120", "CSB GP12170", "CSB GP12260",
              "CSB GP12340", "CSB GP12400", "CSB GP121000"]
    for model in models:
        result = calculate_sizing(
            config(model, autonomy_minutes=15, sizing_method="manufacturer-power"),
            battery(model),
        )
        evidence = result["battery"]["manufacturer_power"]
        assert evidence["runtime_minutes"] == 15
        assert evidence["basis"] == "Exact manufacturer power datum"
        assert evidence["source_revision"] == "RA240531 GP Extended Discharge Tables"
        assert result["battery"]["sizing_method"] == "manufacturer-power"
        assert any("manufacturer transcribed with rating caveat" in warning
                   for warning in result["warnings"])
        assert "20-hour table endpoint differs" in result["battery"]["selected"]["notes"]


def test_manufacturer_runtime_outside_table_falls_back_in_auto():
    result = calculate_sizing(config(autonomy_hours=4, autonomy_minutes=0), battery("CSB HR1234W"))
    assert result["battery"]["sizing_method"] == "energy-peukert"
    assert any("falling back" in warning for warning in result["warnings"])


def test_manufacturer_power_datum_does_not_round_runtime_or_cutoff_to_exact():
    from phylax.core.sizing import _interpolate_power

    rows = [
        {"runtime_minutes": 15.0, "end_voltage_per_cell": 1.67, "watts_per_block": 206.0},
        {"runtime_minutes": 30.0, "end_voltage_per_cell": 1.67, "watts_per_block": 119.0},
        {"runtime_minutes": 60.0, "end_voltage_per_cell": 1.67, "watts_per_block": 68.9},
    ]
    watts, basis = _interpolate_power(rows, 60 + 5e-7, 1.67)
    assert watts is None and "outside published" in basis
    watts, basis = _interpolate_power(rows, 30 + 5e-7, 1.67)
    assert basis == "Log-log interpolation between manufacturer power rows"
    assert watts < 119
    assert _interpolate_power(rows, 30, 1.671)[0] is None


def test_interpolated_manufacturer_runtime_is_disclosed_as_estimate():
    result = calculate_sizing(
        # 22 minutes is intentionally between the newly transcribed 20- and
        # 30-minute manufacturer test points.
        config(autonomy_minutes=22, sizing_method="manufacturer-power"),
        battery("CSB HR1234W"),
    )
    assert result["battery"]["manufacturer_power"]["basis"] == "Log-log interpolation between manufacturer power rows"
    assert any("not an exact manufacturer test point" in warning
               and "Confirm the interpolated capacity" in warning
               for warning in result["warnings"])


def test_manufacturer_method_blocks_unpublished_runtime():
    with pytest.raises(SizingError, match="outside published"):
        calculate_sizing(config(autonomy_hours=4, autonomy_minutes=0, sizing_method="manufacturer-power"), battery("CSB HR1234W"))


def test_impossible_dc_window_is_blocked():
    with pytest.raises(SizingError, match="No integer series count"):
        calculate_sizing(config(dc_min_voltage=470, dc_max_voltage=480), battery("CSB HR1234W"))


def test_zero_autonomy_is_rejected_by_model():
    with pytest.raises(ValueError):
        config(autonomy_hours=0, autonomy_minutes=0)


def test_ieee485_duty_cycle_with_user_kt_factors():
    cfg = config(autonomy_hours=1, autonomy_minutes=0, sizing_method="ieee485-duty-cycle",
                 duty_cycle=[{"load_kva": 8, "duration_min": 30}, {"load_kva": 10, "duration_min": 30}],
                 kt_factors={"30": 1.2, "60": 2.2})
    result = calculate_sizing(cfg, battery("CSB HR1234W"))
    assert result["battery"]["sizing_method"] == "ieee485-duty-cycle"
    assert result["battery"]["duty_cycle"]["governing_section"] == 2
    assert result["battery"]["duty_cycle"]["required_ah"] > 0


def test_duty_cycle_cannot_be_shorter_than_autonomy_within_float_tolerance():
    with pytest.raises(ValueError, match="durations must add up"):
        config(autonomy_hours=1, autonomy_minutes=0, sizing_method="ieee485-duty-cycle",
               duty_cycle=[{"load_kva": 10, "duration_min": 60 - 5e-7}],
               kt_factors={"60": 2.2})


def test_temperature_override_and_basis():
    assessment = temperature_assessment(0, "VRLA/AGM")
    assert assessment["factor"] == pytest.approx(1.176)
    override = temperature_assessment(0, "VRLA/AGM", 1.4)
    assert override["factor"] == 1.4 and override["override"] is True
    remaining = temperature_assessment(0, "VRLA/AGM", .8)
    assert remaining["factor"] == pytest.approx(1.25)
    assert remaining["entered_factor"] == pytest.approx(.8)
    lithium = temperature_assessment(0, "Li-ion (LiFePO4)")
    assert lithium["factor"] == 1.0
    assert "manufacturer" in lithium["warning"].lower()


def test_remaining_capacity_temperature_override_increases_required_ah():
    model = "CSB HR1234W"
    baseline = calculate_sizing(config(model, sizing_method="energy-linear"), battery(model))
    corrected = calculate_sizing(config(model, sizing_method="energy-linear",
                                        temperature_factor_override=.8), battery(model))
    assert corrected["battery_sizing"]["temperature_factor"] == pytest.approx(1.25)
    assert corrected["battery_sizing"]["temperature_factor_input"] == pytest.approx(.8)
    temperature_calc = next(row for row in corrected["calculations"] if row["item"] == "Temperature factor")
    assert "entered 0.8, applied required-Ah multiplier 1.25" in temperature_calc["formula"]
    assert corrected["battery_sizing"]["required_ah"] == pytest.approx(
        baseline["battery_sizing"]["required_ah"] / .8)


def test_autonomy_label_hours_and_minutes():
    assert config(autonomy_hours=2, autonomy_minutes=30).autonomy_label == "2 h 30 min"
    assert config(autonomy_hours=2, autonomy_minutes=30).autonomy_total_minutes == 150


def test_string_configuration_never_undersizes():
    from phylax.core.battery import string_configuration
    result = string_configuration(101, 100, 12, 240)
    assert result["n_series"] == 20
    assert result["n_parallel"] == 2
    assert result["total_ah_installed"] >= 101


def test_peukert_exponent_from_two_ratings():
    from phylax.core.battery import estimate_peukert_exponent
    exponent = estimate_peukert_exponent(100, 20, 80, 10)
    assert 1 < exponent < 2
    with pytest.raises(ValueError):
        estimate_peukert_exponent(100, 20, 100, 20)


def test_lc_p12200bp_auto_sizing_uses_energy_path_without_bogus_power_rows():
    # F-3: the removed power rows drove auto sizing to 15 strings (2805 Ah);
    # without them auto must fall back to the energy/Peukert path (~2 strings).
    model = "Panasonic LC-P12200BP"
    result = calculate_sizing(config(model, load_kva=50, input_phases=3, output_phases=3,
                                     input_voltage=400, output_voltage=400, module_kva=50,
                                     autonomy_hours=1, autonomy_minutes=0,
                                     dc_min_voltage=300, dc_max_voltage=600,
                                     charger_current_a=100), battery(model))
    assert result["battery"]["sizing_method"] == "energy-peukert"
    assert result["battery"]["parallel_strings"] <= 3


def test_runtime_cross_check_applies_efficiency_exactly_once():
    # F-2: usable DC Wh must equal P_dc x t with no second efficiency factor.
    cfg = config()
    model = battery("CSB HR1234W")
    result = calculate_sizing(cfg, model)
    hours = result["runtime"]["minutes_by_load_percent"]["100"] / 60
    exponent = model.peukert_exponent
    fraction = (hours / model.rated_hours) ** ((exponent - 1) / exponent)
    correction = (result["battery_sizing"]["aging_factor"]
                  * result["battery_sizing"]["temperature_factor"]
                  * result["battery_sizing"]["design_margin"])
    usable_wh = (result["battery_sizing"]["installed_ah"] * fraction
                 * result["battery_sizing"]["string_voltage"]
                 * result["battery_sizing"]["dod"] / correction)
    p_dc_w = cfg.load_kva * 1000 * cfg.output_power_factor / cfg.inverter_efficiency
    assert usable_wh == pytest.approx(p_dc_w * hours, rel=1e-6)


def test_battery_heat_warning_fires_at_30c_for_lead_acid():
    # F-5: the temperature model takes no hot-side credit, so it must say so.
    hot = calculate_sizing(config(ambient_temp_c=35), battery("CSB HR1234W"))
    assert any("halves per +10 K" in warning for warning in hot["warnings"])
    mild = calculate_sizing(config(ambient_temp_c=25), battery("CSB HR1234W"))
    assert not any("halves per +10 K" in warning for warning in mild["warnings"])
    lithium = calculate_sizing(config("LiFePO4 51.2V 100Ah BMS template", ambient_temp_c=35,
                                      end_voltage_per_cell=2.5, max_charge_voltage_per_cell=3.6),
                               battery("LiFePO4 51.2V 100Ah BMS template"))
    assert not any("halves per +10 K" in warning for warning in lithium["warnings"])


def test_vrla_warning_discloses_sparse_anchor_interpolation():
    assert "5-20 C band" in temperature_assessment(10, "VRLA/AGM")["warning"]


def test_charge_curve_has_no_post_absorption_equalize_bump():
    # F-9: bulk -> one absorption hold -> float; never back up to equalize.
    from phylax.core.sizing import estimate_charge_curve
    curve = estimate_charge_curve(string_voltage=456, cells=228, chemistry="VRLA/AGM",
                                  float_vpc=2.27, max_charge_vpc=2.35, recharge_hours=10)
    voltages = [point["voltage_v"] for point in curve]
    assert curve[-1]["voltage_v"] == pytest.approx(228 * 2.27)
    assert curve[0]["voltage_v"] >= 456 * 0.95
    first_float = next(i for i, v in enumerate(voltages) if v == pytest.approx(228 * 2.27))
    assert all(v < 228 * 2.35 for v in voltages[first_float + 1:])


def test_theoretical_recharge_minimum_is_plain_c_over_i():
    # F-10: the ideal floor is exactly C/I with no hidden terms.
    result = calculate_sizing(config(), battery("CSB HR1234W"))
    charger = result["charger"]
    assert charger["theoretical_minimum_recharge_h"] == pytest.approx(
        result["battery_sizing"]["installed_ah"] / charger["charger_current_a"])
