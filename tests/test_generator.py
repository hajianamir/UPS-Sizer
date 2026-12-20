"""Unit tests for the diesel generator screening engine."""
import math

import pytest

from phylax.core.generator import GeneratorInput, size_generator
from phylax.core.generator.fuel import estimate_fuel
from phylax.core.generator.transient import estimate_voltage_dip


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
    assert "6x" in result["starting_steps"][0]["basis"]


def test_diversity_factor_does_not_remove_motor_share_of_other_running_load():
    motor_run = math.sqrt(3) * 400 * 100 / 1000
    result = size_generator(GeneratorInput(
        load_kva=100 + motor_run, power_factor=.8, diversity_factor=.8,
        motor_mode="flc", motor_flc_a=100,
    ))
    expected = (100 * .8) + 6 * motor_run
    assert result["starting_steps"][0]["step_kva"] == pytest.approx(expected)
    assert result["starting_steps"][0]["step_kva"] > .8 * (100 + motor_run) - motor_run + 6 * motor_run


def test_acceptance_b_motor_starting_uses_incremental_step_for_voltage_dip():
    # The motor contributes 207.8 kVA above its running load. Existing base
    # load is not part of the incremental transient step. Continuous sizing
    # governs at 200 kVA; the simplified 15% dip screen is under its limit.
    result = size_generator(GeneratorInput(
        load_kw=120, power_factor=0.8, motor_mode="flc", motor_flc_a=60,
        application_class="NEC700", fuel_type="diesel"))
    assert result["running_kva"] == pytest.approx(150.0)
    assert result["continuous_nameplate_kva"] == pytest.approx(150.0 * 1.15)
    assert result["governing_capacity"] == "kVA (alternator)"
    motor_run_kva = math.sqrt(3) * 400 * 60 / 1000
    assert result["worst_step_kva"] == pytest.approx(150.0 - motor_run_kva + 6 * motor_run_kva)
    assert result["worst_step_increment_kva"] == pytest.approx(5 * motor_run_kva)
    assert result["dip_driven_upsizing"] is False
    assert result["selected_rating_kva"] == 200
    expected_dip = 100 * (5 * motor_run_kva) / (5 * motor_run_kva + 200 / .15)
    assert result["voltage_dip"]["estimated_dip_pct"] == pytest.approx(expected_dip)
    assert result["voltage_dip"]["within_limit"] is True
    assert result["step_load_pct"] == pytest.approx(100 * 5 * motor_run_kva / 200)
    assert result["step_load_within_limit"] is False
    assert result["transient_screen_status"] == "review_required"
    assert result["fuel"]["rate_per_hour"] == pytest.approx(160 * 0.025 + 120 * 0.26)


def test_acceptance_c_light_running_load_warns_wet_stacking():
    # Motor-dominated plant: large frame forced by the starting dip screen, tiny running load.
    result = size_generator(GeneratorInput(
        load_kw=15, power_factor=0.8, motor_mode="flc", motor_flc_a=60, future_margin_pct=10))
    assert result["selected_rating_kva"] == 150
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


def test_dip_limit_drives_upsizing_and_warns():
    result = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=300,
        dip_limit_pct=5, step_load_limit_pct=100))
    assert result["dip_driven_upsizing"] is True
    assert result["selected_rating_kva"] == 1000
    assert result["voltage_dip"]["within_limit"] is True
    assert any("upsized from" in warning for warning in result["warnings"])


def test_unresolvable_dip_selects_largest_and_warns():
    result = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=300,
        dip_limit_pct=5, step_load_limit_pct=100, standard_ratings_kva=[100]))
    assert result["selected_rating_kva"] == 100
    assert result["voltage_dip"]["within_limit"] is False
    assert any("exceeds the 5% screening limit" in warning for warning in result["warnings"])


def test_step_load_violation_warns():
    result = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=300, step_load_limit_pct=50))
    assert result["step_load_pct"] > 50
    assert any("Incremental starting step" in warning for warning in result["warnings"])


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


def test_generator_rating_dip_and_step_checks_do_not_hide_small_excesses():
    rating = size_generator(GeneratorInput(
        load_kva=100 + 5e-10, power_factor=.8, future_margin_pct=0,
        standard_ratings_kva=[100, 150],
    ))
    assert rating["selected_rating_kva"] == 150

    step = size_generator(GeneratorInput(
        load_kw=10, motor_mode="kva", motor_starting_kva=50 + 5e-10,
        future_margin_pct=0, standard_ratings_kva=[100],
        step_load_limit_pct=50, dip_limit_pct=100,
    ))
    assert step["step_load_pct"] > 50
    assert step["step_load_within_limit"] is False
    assert step["transient_screen_status"] == "review_required"

    exact_limit = 15 + 5e-10
    start_kva = exact_limit * (100 / .15) / (100 - exact_limit)
    dip = estimate_voltage_dip(starting_kva=start_kva, rated_kva=100,
                               subtransient_reactance_pu=.15, dip_limit_pct=15)
    assert dip["estimated_dip_pct"] > 15
    assert dip["within_limit"] is False

    duty = size_generator(GeneratorInput(
        load_kva=70 + 5e-10, power_factor=.8, genset_power_factor=.8,
        future_margin_pct=0, standard_ratings_kva=[100], rating_class="ESP",
    ))
    assert duty["engine_loading_pct"] > 70
    assert any("average-load screening guideline" in warning for warning in duty["warnings"])

    hours = size_generator(GeneratorInput(
        load_kva=10, future_margin_pct=0, standard_ratings_kva=[100],
        rating_class="ESP", operating_hours_per_day=200 / 365 + 5e-13,
        operating_days_per_year=365,
    ))
    assert hours["annual_operating_hours"] > 200
    assert any("exceeds the ESP screening cap" in warning for warning in hours["warnings"])


def test_engine_kw_governs_at_high_power_factor():
    result = size_generator(GeneratorInput(load_kw=100, power_factor=1.0))
    assert result["governing_capacity"] == "kW (engine)"
    assert result["continuous_kw_check_kva"] == pytest.approx(100 * 1.15 / 0.8)
    assert result["selected_rating_kva"] == 150


def test_star_delta_preset_halves_dol_starting():
    dol = size_generator(GeneratorInput(load_kva=100, motor_mode="flc", motor_flc_a=60,
                                        starting_method="dol"))
    sd = size_generator(GeneratorInput(load_kva=100, motor_mode="flc", motor_flc_a=60,
                                       starting_method="star-delta"))
    assert sd["starting_kva"] == pytest.approx(dol["starting_kva"] / 3.0)
    assert "2x" in sd["starting_steps"][0]["basis"]


def test_custom_starting_method_requires_multiple():
    with pytest.raises(ValueError, match="custom starting multiple"):
        GeneratorInput(load_kw=100, motor_mode="flc", motor_flc_a=60, starting_method="custom")
    with pytest.raises(ValueError):
        GeneratorInput(load_kw=100, motor_mode="flc", motor_flc_a=60,
                       starting_method="custom", starting_multiple=.9)


@pytest.mark.parametrize("kwargs", [
    {"starting_kva": math.nan, "rated_kva": 100, "subtransient_reactance_pu": .15, "dip_limit_pct": 15},
    {"starting_kva": 10, "rated_kva": math.inf, "subtransient_reactance_pu": .15, "dip_limit_pct": 15},
    {"starting_kva": 10, "rated_kva": 100, "subtransient_reactance_pu": 0, "dip_limit_pct": 15},
    {"starting_kva": 10, "rated_kva": 100, "subtransient_reactance_pu": .15, "dip_limit_pct": 101},
])
def test_voltage_dip_rejects_nonphysical_or_nonfinite_inputs(kwargs):
    with pytest.raises(ValueError):
        estimate_voltage_dip(**kwargs)


def test_generator_engine_and_alternator_loading_use_correct_power_bases():
    light_engine_load = size_generator(GeneratorInput(
        load_kva=50, power_factor=.4, genset_power_factor=.8,
        future_margin_pct=0, standard_ratings_kva=[100], fuel_type="natural-gas"))
    assert light_engine_load["alternator_loading_pct"] == pytest.approx(50)
    assert light_engine_load["engine_loading_pct"] == pytest.approx(25)
    assert light_engine_load["loading_pct"] == pytest.approx(50)  # legacy kVA basis retained
    assert any("Engine loading 25.0%" in warning and "wet stacking" in warning
               for warning in light_engine_load["warnings"])
    assert any("part-load gas efficiency" in warning for warning in light_engine_load["warnings"])

    high_engine_load = size_generator(GeneratorInput(
        load_kva=65, power_factor=1.0, genset_power_factor=.8,
        future_margin_pct=0, standard_ratings_kva=[100], rating_class="PRP"))
    assert high_engine_load["alternator_loading_pct"] == pytest.approx(65)
    assert high_engine_load["engine_loading_pct"] == pytest.approx(81.25)
    assert any("Engine kW loading 81.2%" in warning and "PRP average-load" in warning
               for warning in high_engine_load["warnings"])


def test_multi_motor_sequential_steps_largest_first():
    result = size_generator(GeneratorInput(
        load_kva=200, power_factor=0.8,
        motors=[{"name": "M1", "flc_a": 100}, {"name": "M2", "flc_a": 60, "starting_method": "star-delta"}]))
    steps = result["starting_steps"]
    assert [s["name"] for s in steps] == ["M1", "M2"]
    m1_run = math.sqrt(3) * 400 * 100 / 1000
    m2_run = math.sqrt(3) * 400 * 60 / 1000
    base_other = 200 - m1_run - m2_run
    assert steps[0]["step_kva"] == pytest.approx(base_other + 6 * m1_run)
    assert steps[1]["step_kva"] == pytest.approx(base_other + m1_run + 2 * m2_run)
    assert steps[0]["increment_kva"] == pytest.approx(5 * m1_run)
    assert steps[1]["increment_kva"] == pytest.approx(m2_run)
    assert result["worst_step_kva"] == pytest.approx(steps[0]["step_kva"])
    assert result["worst_step_increment_kva"] == pytest.approx(steps[0]["increment_kva"])


def test_esp_rating_class_enforces_hours_and_average_load():
    esp = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, rating_class="ESP"))
    assert any("200 h/yr" in warning for warning in esp["warnings"])
    assert any("no overload allowance" in warning for warning in esp["warnings"])
    prp = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, rating_class="PRP"))
    assert not any("h/yr exceeds" in warning for warning in prp["warnings"])
    assert any("10%" in warning and "overload" in warning for warning in prp["warnings"])
    ltp = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, rating_class="LTP"))
    assert any("500 h/yr" in warning for warning in ltp["warnings"])


def test_legacy_prp_application_class_is_mapped():
    result = size_generator(GeneratorInput(load_kva=100, application_class="PRP"))
    assert result["inputs"]["application_class"] == "NEC702"
    assert result["rating_class"] == "PRP"
    assert any("Legacy application class" in warning for warning in result["warnings"])


def test_tank_sizing_uses_rated_load_and_margin():
    result = size_generator(GeneratorInput(load_kva=100, power_factor=0.8, fuel_autonomy_h=48))
    assert result["tank"]["sized"] is True
    full_rate = 120 * 0.025 + 120 * 0.26  # 150 kVA frame at 0.8 PF, full rated kW
    assert result["tank"]["full_load_rate"] == pytest.approx(full_rate)
    assert result["tank"]["required_tank"] == pytest.approx(full_rate * 48 * 1.33)
    assert any("legacy NFPA 110-2019 screening basis" in warning
               and "not a determination under the 2025 edition" in warning
               for warning in result["warnings"])


def test_generic_generator_temperature_slope_is_explicitly_not_oem_data():
    result = size_generator(GeneratorInput(load_kva=100, ambient_c=45))
    assert any("editable generic slope (default 2%/C above 40 C)" in warning
               and "may materially overstate derating" in warning
               for warning in result["warnings"])


def test_part_load_fuel_curve_adds_no_load_term():
    curve = size_generator(GeneratorInput(load_kva=50, power_factor=0.8, fuel_type="diesel"))
    flat = size_generator(GeneratorInput(load_kva=50, power_factor=0.8, fuel_type="diesel",
                                         sfc_override_g_per_kwh=260))
    assert "part-load curve" in curve["fuel"]["basis"]
    assert "flat SFC override" in flat["fuel"]["basis"]
    # 100 kVA frame = 80 kW engine at half load: fixed no-load burn applies.
    assert curve["fuel"]["rate_per_hour"] == pytest.approx(80 * 0.025 + 40 * 0.26)
    # Specific consumption rises at part load (0.31 L/kWh here vs 0.285 at full load).
    assert curve["fuel"]["rate_per_hour"] / 40 > 0.285


def test_altitude_reference_holds_rating_for_turbocharged_sets():
    ref = size_generator(GeneratorInput(load_kva=100, altitude_m=1500, altitude_ref_m=1500))
    assert ref["altitude_factor"] == pytest.approx(1.0)
    assert any("starts above 1500 m" in warning for warning in ref["warnings"])
