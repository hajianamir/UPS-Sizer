"""Unit tests for the diesel generator screening engine."""
import math

import pytest

from ups_sizer.core.generator import GeneratorInput, size_generator
from ups_sizer.core.generator.fuel import estimate_fuel
from ups_sizer.core.generator.transient import estimate_voltage_dip


def test_missing_load_is_rejected():
    with pytest.raises(ValueError, match="kW or kVA"):
        GeneratorInput()


def test_motor_flc_mode_requires_current():
    with pytest.raises(ValueError, match="full-load current"):
        GeneratorInput(load_kw=100, motor_mode="flc")


def test_motor_kva_mode_requires_starting_kva():
    with pytest.raises(ValueError, match="starting kVA"):
        GeneratorInput(load_kw=100, motor_mode="kva")


def test_starting_kva_uses_six_times_flc_default():
    result = size_generator(GeneratorInput(load_kw=120, power_factor=0.8, motor_mode="flc", motor_flc_a=60))
    assert result["starting_kva"] == pytest.approx(6 * math.sqrt(3) * 400 * 60 / 1000)
    assert "6x" in result["starting_basis"]


def test_acceptance_b_motor_starting_selects_500kva_frame():
    result = size_generator(GeneratorInput(
        load_kw=120, power_factor=0.8, motor_mode="flc", motor_flc_a=60,
        application_class="NEC700", fuel_type="diesel"))
    assert result["running_kva"] == pytest.approx(150.0)
    assert result["required_kva"] == pytest.approx((150.0 + 6 * math.sqrt(3) * 400 * 60 / 1000) * 1.15)
    assert result["selected_rating_kva"] == 500
    assert result["voltage_dip"]["estimated_dip_pct"] == pytest.approx(6.96, rel=1e-2)
    assert result["voltage_dip"]["within_limit"] is True
    assert result["fuel"]["rate_per_hour"] == pytest.approx(120 * 260 / 1000 / 0.85)


def test_acceptance_c_light_running_load_warns_wet_stacking():
    # Motor-dominated plant: large frame forced by starting kVA, tiny running load.
    result = size_generator(GeneratorInput(
        load_kw=15, power_factor=0.8, motor_mode="flc", motor_flc_a=60, future_margin_pct=10))
    assert result["selected_rating_kva"] == 300
    assert result["loading_pct"] < 30.0
    assert any("wet stacking" in warning for warning in result["warnings"])


def test_no_motor_mode_has_zero_starting_and_no_dip_warning():
    result = size_generator(GeneratorInput(load_kva=100, power_factor=0.9))
    assert result["starting_kva"] == 0.0
    assert result["voltage_dip"]["estimated_dip_pct"] == 0.0
    assert not any("dip" in warning for warning in result["warnings"])


def test_altitude_and_temperature_derating():
    sea = size_generator(GeneratorInput(load_kva=100, power_factor=0.8))
    site = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, altitude_m=1500, ambient_c=45))
    assert site["altitude_factor"] == pytest.approx(1 - 1500 * 3.28084 / 1000 * 3.5 / 100)
    assert site["temperature_factor"] == pytest.approx(1 - 5 * 2.0 / 100)
    assert site["nameplate_required_kva"] > sea["nameplate_required_kva"]
    assert site["selected_rating_kva"] >= sea["selected_rating_kva"]


def test_future_margin_outside_band_warns():
    result = size_generator(GeneratorInput(load_kva=100, future_margin_pct=5))
    assert any("10-20%" in warning for warning in result["warnings"])


def test_dip_limit_violation_selects_and_warns():
    result = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=300,
        dip_limit_pct=5, step_load_limit_pct=100))
    assert result["voltage_dip"]["within_limit"] is False
    assert any("exceeds the 5% screening limit" in warning for warning in result["warnings"])


def test_step_load_violation_warns():
    result = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=300, step_load_limit_pct=50))
    assert result["step_load_pct"] > 50
    assert any("Single step" in warning for warning in result["warnings"])


def test_nonlinear_load_warns():
    result = size_generator(GeneratorInput(load_kva=100, load_type="non-linear"))
    assert any("Non-linear load" in warning for warning in result["warnings"])


def test_nec700_notes_transfer_requirement():
    result = size_generator(GeneratorInput(load_kva=100, application_class="NEC700"))
    assert any("10 s" in warning for warning in result["warnings"])
    assert result["application"]["label"] == "Emergency (NEC 700)"


def test_fuel_types_cover_all_units():
    liquid = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, fuel_type="lpg"))
    assert liquid["fuel"]["unit"] == "L"
    gas = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, fuel_type="natural-gas"))
    assert gas["fuel"]["unit"] == "m3"
    assert gas["fuel"]["per_year"] == pytest.approx(gas["fuel"]["rate_per_hour"] * 24 * 365)


def test_fuel_estimate_rejects_bad_inputs():
    with pytest.raises(ValueError, match="positive"):
        estimate_fuel(load_kw=0, fuel_type="diesel", fuel_defaults={"diesel": {"unit": "L"}},
                      operating_hours_per_day=24, operating_days_per_year=365)
    with pytest.raises(ValueError, match="Unknown fuel"):
        estimate_fuel(load_kw=10, fuel_type="coal", fuel_defaults={}, operating_hours_per_day=24,
                      operating_days_per_year=365)


def test_transient_rejects_bad_inputs():
    with pytest.raises(ValueError, match="Rated kVA"):
        estimate_voltage_dip(starting_kva=10, rated_kva=0, subtransient_reactance_pu=0.15, dip_limit_pct=15)
    with pytest.raises(ValueError, match="reactance"):
        estimate_voltage_dip(starting_kva=10, rated_kva=100, subtransient_reactance_pu=0, dip_limit_pct=15)


def test_no_standard_rating_raises():
    with pytest.raises(ValueError, match="No standard rating"):
        size_generator(GeneratorInput(load_kva=5000, standard_ratings_kva=[100]))
