import math

import pytest

from ups_sizer.core.battery import load_catalog
from ups_sizer.core.sizing import SizingError, SizingInput, calculate_sizing
from ups_sizer.core.standards import temperature_assessment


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
    result = calculate_sizing(config(charger_current_a=10, custom_block_ah=200), battery("CSB HR1234W"))
    assert result["charger"]["ok"] is False
    assert result["charger"]["min_charger_current_a"] > 10
    assert result["charger"]["recharge_time_h"] >= 24
    assert "Unknown" in result["charger"]["actual_recharge_time"]
    assert any("charger" in warning.lower() for warning in result["warnings"])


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


def test_manufacturer_runtime_outside_table_falls_back_in_auto():
    result = calculate_sizing(config(autonomy_hours=4, autonomy_minutes=0), battery("CSB HR1234W"))
    assert result["battery"]["sizing_method"] == "energy-peukert"
    assert any("falling back" in warning for warning in result["warnings"])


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


def test_temperature_override_and_basis():
    assessment = temperature_assessment(0, "VRLA/AGM")
    assert assessment["factor"] == pytest.approx(1.176)
    override = temperature_assessment(0, "VRLA/AGM", 1.4)
    assert override["factor"] == 1.4 and override["override"] is True
    lithium = temperature_assessment(0, "Li-ion (LiFePO4)")
    assert lithium["factor"] == 1.0
    assert "manufacturer" in lithium["warning"].lower()


def test_autonomy_label_hours_and_minutes():
    assert config(autonomy_hours=2, autonomy_minutes=30).autonomy_label == "2 h 30 min"
    assert config(autonomy_hours=2, autonomy_minutes=30).autonomy_total_minutes == 150


def test_string_configuration_never_undersizes():
    from ups_sizer.core.battery import string_configuration
    result = string_configuration(101, 100, 12, 240)
    assert result["n_series"] == 20
    assert result["n_parallel"] == 2
    assert result["total_ah_installed"] >= 101


def test_peukert_exponent_from_two_ratings():
    from ups_sizer.core.battery import estimate_peukert_exponent
    exponent = estimate_peukert_exponent(100, 20, 80, 10)
    assert 1 < exponent < 2
    with pytest.raises(ValueError):
        estimate_peukert_exponent(100, 20, 100, 20)
