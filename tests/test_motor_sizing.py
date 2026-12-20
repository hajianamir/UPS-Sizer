"""Motor-engine numeric, catalog and report regression coverage."""

from __future__ import annotations

import json
import math

import pytest

from phylax.core.motor import MotorInput, load_motor_catalog, size_motor
from phylax.core.motor.applications import (
    APPLICATIONS,
    application_power,
    load_torque_pu,
)
from phylax.core.motor.curves import integrate_start, kloss_torque_pu
from phylax.core.motor.frames import frame_for_rating, standard_rating
from phylax.core.motor.starting import METHODS
from phylax.report.motor_reports import export_motor_report


def test_motor_catalog_is_labeled_synthetic_and_covers_frequency_poles_class():
    path = __import__(
        "phylax.core.motor.sizing", fromlist=["CATALOG_PATH"]
    ).CATALOG_PATH
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["catalog_metadata"]["source_type"].startswith("synthetic")
    rows = load_motor_catalog()
    assert len(rows) >= 60
    assert {r["frequency_hz"] for r in rows} == {50, 60}
    assert {r["poles"] for r in rows} == {2, 4, 6, 8}
    assert {r["efficiency_class"] for r in rows} == {"IE2", "IE3", "IE4"}
    assert all(r["manufacturer"] == "none" for r in rows)


def test_application_models_cover_all_fifteen_and_report_positive_power():
    assert len(APPLICATIONS) == 15
    cfg = MotorInput()
    for key in APPLICATIONS:
        trial = cfg.model_copy(update={"application": key})
        result = application_power(trial)
        assert (
            math.isfinite(result["shaft_power_kw"]) and result["shaft_power_kw"] > 0
        ), key
        assert result["calculations"], key


def test_positive_displacement_pump_uses_pressure_rise_not_absolute_discharge_pressure():
    cfg = MotorInput(
        application="positive-displacement-pump", flow_m3_h=100,
        suction_pressure_kpa=100, discharge_pressure_kpa=600,
        volumetric_efficiency=.8, mechanical_efficiency=.9,
        transmission_efficiency=1, service_factor=1,
    )
    result = application_power(cfg)
    hydraulic_kw = (600 - 100) * (100 / 3600)
    assert result["calculations"][0]["value"] == pytest.approx(hydraulic_kw)
    assert result["shaft_power_kw"] == pytest.approx(hydraulic_kw / (.8 * .9))
    higher_suction = application_power(cfg.model_copy(update={"suction_pressure_kpa": 200}))
    assert higher_suction["shaft_power_kw"] < result["shaft_power_kw"]


def test_agitator_transmission_loss_is_applied_once():
    cfg = MotorInput(
        application="agitator-liquid", transmission_efficiency=.8,
        impeller_diameter_m=1.2, impeller_speed_rpm=90,
        fluid_density_kg_m3=1000, power_number=1.3,
    )
    result = size_motor(cfg)
    impeller_kw = (cfg.power_number * cfg.fluid_density_kg_m3
                   * (cfg.impeller_speed_rpm / 60) ** 3
                   * cfg.impeller_diameter_m ** 5 / 1000)
    assert result["shaft_power_kw"] == pytest.approx(impeller_kw)
    assert result["required_motor_kw"] == pytest.approx(impeller_kw / .8 * 1.15)


def test_motor_rating_is_shaft_output_and_current_uses_efficiency_pf():
    cfg = MotorInput(
        application="custom",
        custom_shaft_power_kw=20,
        motor_efficiency=0.9,
        power_factor=0.8,
        transmission_efficiency=1,
        service_factor=1,
    )
    result = size_motor(cfg)
    assert result["required_motor_kw"] == pytest.approx(20)
    assert result["selected_rating_kw"] >= 20
    expected = (
        result["selected_rating_kw"] * 1000 / (math.sqrt(3) * cfg.voltage_v * 0.9 * 0.8)
    )
    assert result["full_load_current_a"] == pytest.approx(expected)


def test_site_factor_override_precedes_fallback_and_records_calculation():
    default = size_motor(
        MotorInput(
            application="custom",
            custom_shaft_power_kw=20,
            altitude_m=3000,
            ambient_c=60,
        )
    )
    override = size_motor(
        MotorInput(
            application="custom",
            custom_shaft_power_kw=20,
            altitude_m=3000,
            ambient_c=60,
            site_derating_factor=0.8,
        )
    )
    assert override["calculations"][5]["value"] == pytest.approx(0.8)
    assert override["derated_required_kw"] == pytest.approx(
        override["required_motor_kw"] / 0.8
    )
    assert override["derated_required_kw"] < default["derated_required_kw"]
    assert any(
        "manufacturer site derating factor supplied" in x.lower()
        for x in override["warnings"]
    )
    assert any("approximate fallback" in x for x in default["warnings"])


def test_kloss_curve_is_rated_torque_normalized_and_breakdown_point_is_peak():
    sr, sb = 0.025, 0.2
    assert kloss_torque_pu(
        1 - sr, rated_slip=sr, breakdown_slip=sb, breakdown_torque_ratio=2.5
    ) == pytest.approx(1)
    assert (
        kloss_torque_pu(
            1 - sb, rated_slip=sr, breakdown_slip=sb, breakdown_torque_ratio=2.5
        )
        > 1
    )
    assert (
        kloss_torque_pu(
            0.0, rated_slip=sr, breakdown_slip=sb, breakdown_torque_ratio=2.5
        )
        > 0
    )


def test_auto_start_method_respects_breakaway_torque_and_accelerates_default():
    result = size_motor(MotorInput())
    assert result["starting_method"] == "Soft starter"
    assert any("breakaway requirement" in reason for reason in result["method_reasons"])
    assert result["starting"]["starts"]
    assert result["starting"]["starting_time_s"] > 0
    assert result["starting"]["stall_speed_rpm"] is None
    assert len(result["curves"]["speed_pu"]) == 101
    assert len(result["curves"]["current_a"]) == 101
    assert result["curves"]["current_a"][0] == pytest.approx(
        result["locked_rotor_current_a"]
    )


def test_start_integration_detects_stall_when_load_exceeds_available_torque():
    result = integrate_start(
        inertia_kg_m2=1,
        synchronous_speed_rpm=1500,
        rated_speed_rpm=1450,
        motor_torque_nm=100,
        load_model="constant",
        running_load_pct=250,
        breakaway_pct=250,
        torque_multiplier=1,
        rated_slip=1 - 1450 / 1500,
        breakdown_slip=0.2,
        breakdown_torque_ratio=2.5,
    )
    assert result["starts"] is False
    assert result["starting_time_s"] is None
    assert result["stall_speed_rpm"] is not None
    assert result["min_acceleration_margin_pct"] < 0
    assert result["margin_warning"] is True


def test_motor_start_integration_reaches_exact_rated_speed_boundary():
    rated_pu = .9 + 5e-11
    result = integrate_start(
        inertia_kg_m2=1, synchronous_speed_rpm=1000,
        rated_speed_rpm=1000 * rated_pu, motor_torque_nm=100,
        load_model="constant", running_load_pct=10, breakaway_pct=10,
        rated_slip=1 - rated_pu, breakdown_slip=.2,
        breakdown_torque_ratio=2.5,
    )
    assert result["starts"] is True
    assert result["speed_time"][-1]["speed_pu"] == rated_pu


def test_stall_after_torque_transition_reports_negative_minimum_margin():
    result = integrate_start(
        inertia_kg_m2=1, synchronous_speed_rpm=1500, rated_speed_rpm=1450,
        motor_torque_nm=100, load_model="constant", running_load_pct=10,
        breakaway_pct=10, rated_slip=1 - 1450 / 1500, breakdown_slip=.2,
        breakdown_torque_ratio=2.5, torque_transition_speed_pu=.5,
        torque_after_transition_multiplier=0, min_margin_pct=10,
    )
    assert result["starts"] is False
    assert result["stall_speed_rpm"] == pytest.approx(757.5)
    assert result["min_acceleration_margin_pct"] == pytest.approx(-10)
    assert result["margin_warning"] is True


def test_starting_method_multipliers_are_visible_and_consistent():
    assert set(METHODS) == {
        "DOL",
        "Star-delta",
        "Autotransformer 80%",
        "Autotransformer 65%",
        "Soft starter",
        "VFD",
    }
    assert METHODS["Star-delta"]["torque_ratio"] == pytest.approx(1 / 3, abs=0.01)
    assert (
        METHODS["Star-delta"]["current_multiplier"]
        < METHODS["DOL"]["current_multiplier"]
    )
    assert load_torque_pu(0.5, "quadratic", 100, 20) == pytest.approx(0.4)


def test_standard_rating_rounds_up_and_motor_reference_selection_is_frequency_aware():
    assert standard_rating(20) == 22
    # A genuine requirement just above a discrete rating must move upward.
    assert standard_rating(22 + 5e-13) == 30
    assert frame_for_rating(22 + 5e-10, 4, "IEC")["iec"] == frame_for_rating(30, 4, "IEC")["iec"]
    result = size_motor(
        MotorInput(
            application="custom",
            custom_shaft_power_kw=20,
            frequency_hz=60,
            poles=4,
            starting_method="DOL",
        )
    )
    assert result["selected_motor"]["frequency_hz"] == 60
    assert result["selected_motor"]["poles"] == 4


def test_validation_rejects_bad_pressure_intermit_duty_and_hoist_counterweight():
    with pytest.raises(ValueError):
        MotorInput(
            application="rotary-screw-compressor",
            discharge_pressure_kpa=100,
            suction_pressure_kpa=200,
        )
    with pytest.raises(ValueError):
        MotorInput(
            application="hoist-crane", hoist_load_mass_kg=100, counterweight_mass_kg=100
        )
    with pytest.raises(ValueError):
        MotorInput(duty_type="intermittent", off_load_minutes=0)


def test_motor_pdf_excel_bom_and_curve_outputs(tmp_path):
    result = size_motor(MotorInput())
    for fmt in ("pdf", "xlsx"):
        path = tmp_path / f"motor.{fmt}"
        assert export_motor_report(
            path,
            fmt,
            result,
            "<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>",
        ) == str(path)
        assert path.stat().st_size > 100
    from openpyxl import load_workbook

    book = load_workbook(tmp_path / "motor.xlsx", read_only=True)
    assert {"Motor sizing", "Calculations", "BOM", "Curves"} <= set(book.sheetnames)
    assert book["BOM"].max_row == len(result["bom"]) + 1


def test_catalog_locked_rotor_multiplier_and_annual_duty_are_used():
    catalog = [dict(row) for row in load_motor_catalog()]
    config = MotorInput(
        application="custom",
        custom_shaft_power_kw=8,
        starting_method="DOL",
        on_load_minutes=30,
        duty_type="continuous",
    )
    baseline = size_motor(config, catalog)
    selected_row = baseline["selected_motor"]
    for row in catalog:
        if (
            row["rated_kw"] == selected_row["rated_kw"]
            and row["poles"] == selected_row["poles"]
            and row["frequency_hz"] == selected_row["frequency_hz"]
            and row["efficiency_class"] == selected_row["efficiency_class"]
        ):
            row["locked_rotor_current_multiplier"] = 8.0
    changed = size_motor(config, catalog)
    assert changed["locked_rotor_current_a"] == pytest.approx(
        changed["full_load_current_a"] * 8
    )
    assert baseline["annual_energy_kwh"] == pytest.approx(
        baseline["input_power_kw"] * 8760
    )
    short = size_motor(config.model_copy(update={"duty_type": "short-time"}))
    assert short["annual_energy_kwh"] == pytest.approx(
        short["input_power_kw"] * 0.5 * 365
    )


def test_application_bond_energy_custom_and_invalid_physics_paths():
    bond_cfg = MotorInput(
        application="crusher-mill",
        specific_energy_kwh_t=None,
        bond_work_index_kwh_t=12,
        throughput_t_h=20,
        feed_size_microns=10000,
        product_size_microns=1000,
    )
    bond = application_power(bond_cfg)
    expected = 10 * 12 * (1 / math.sqrt(1000) - 1 / math.sqrt(10000)) * 20
    assert bond["shaft_power_kw"] == pytest.approx(expected)

    no_basis = bond_cfg.model_copy(update={"bond_work_index_kwh_t": None})
    with pytest.raises(ValueError, match="Enter specific energy or Bond"):
        application_power(no_basis)
    bad_sizes = bond_cfg.model_copy(update={"product_size_microns": 12000})
    with pytest.raises(ValueError, match="below feed size"):
        application_power(bad_sizes)
    bad_custom = MotorInput(application="custom").model_copy(
        update={"custom_shaft_power_kw": 0}
    )
    with pytest.raises(ValueError, match="finite and positive"):
        application_power(bad_custom)
    bad_hoist = MotorInput(application="hoist-crane").model_copy(
        update={"counterweight_mass_kg": 1000}
    )
    with pytest.raises(ValueError, match="counterweight"):
        application_power(bad_hoist)
    with pytest.raises(ValueError, match="Discharge pressure"):
        MotorInput(application="reciprocating-compressor", discharge_pressure_kpa=50)


def test_load_torque_models_and_frame_reference_boundaries():
    from phylax.core.motor.frames import frame_for_rating

    assert load_torque_pu(0.5, "linear", 100, 20) == pytest.approx(0.6)
    assert load_torque_pu(0.5, "constant-power", 100, 20) == pytest.approx(2.0)
    assert load_torque_pu(0.2, "constant", 90, 110) == pytest.approx(1.1)
    assert standard_rating(316) == 0
    assert frame_for_rating(15, 4, "IEC")["iec"] is not None
    assert frame_for_rating(15, 4, "IEC")["nema"] is None
    assert frame_for_rating(15, 6, "NEMA")["iec"] is None
    assert frame_for_rating(15, 6, "NEMA")["nema"] is not None
    with pytest.raises(ValueError, match="Pole count"):
        frame_for_rating(15, 10)
    with pytest.raises(ValueError, match="above 315"):
        frame_for_rating(316, 4)


def test_recommend_method_decision_paths():
    from phylax.core.motor.starting import recommend_method

    common = {
        "torque_model": "constant",
        "inertia_ratio": 1,
        "speed_control": False,
        "supply_dip_pct": None,
        "voltage_dip_limit_pct": 10,
    }
    assert recommend_method(preference="DOL", **common)[0] == "DOL"
    assert recommend_method(preference="Auto", **{**common, "speed_control": True})[0] == "VFD"
    assert recommend_method(
        preference="Auto",
        **{**common, "supply_dip_pct": 35, "torque_model": "constant"},
    )[0] == "VFD"
    assert recommend_method(
        preference="Auto",
        **{**common, "supply_dip_pct": 35, "torque_model": "quadratic"},
    )[0] == "Soft starter"
    assert recommend_method(
        preference="Auto", **{**common, "torque_model": "quadratic"}
    )[0] == "Star-delta"
    assert recommend_method(
        preference="Auto", **{**common, "inertia_ratio": 5}
    )[0] == "VFD"
    assert recommend_method(preference="Auto", **common)[0] == "DOL"


def test_engine_selection_errors_and_dol_voltage_dip_screen():
    with pytest.raises(ValueError, match="exceeds 315 kW"):
        size_motor(
            MotorInput(application="custom", custom_shaft_power_kw=1e7, service_factor=1)
        )
    with pytest.raises(ValueError, match="frequency/class"):
        size_motor(
            MotorInput(application="custom", starting_method="DOL"),
            catalog=[],
        )
    with pytest.raises(ValueError, match="Rated speed must be below"):
        size_motor(
            MotorInput(
                application="custom",
                starting_method="DOL",
                desired_speed_rpm=1500,
            )
        )

    dip = size_motor(
        MotorInput(
            application="custom",
            starting_method="DOL",
            custom_shaft_power_kw=8,
            supply_short_circuit_kva=100,
        )
    )
    assert dip["dol_voltage_dip_pct"] > 0
    assert any(row["item"] == "DOL voltage dip" for row in dip["calculations"])


def test_single_phase_current_and_safety_warnings_are_exposed():
    result = size_motor(
        MotorInput(
            application="custom",
            phases=1,
            voltage_v=230,
            custom_shaft_power_kw=5,
            hazardous_area=True,
            duty_type="short-time",
            on_load_minutes=15,
            permissible_locked_rotor_s=0.01,
            starting_method="DOL",
            custom_breakaway_torque_pct=250,
        )
    )
    expected = result["selected_rating_kw"] * 1000 / (
        230 * result["inputs"]["motor_efficiency"] * result["inputs"]["power_factor"]
    )
    assert result["full_load_current_a"] == pytest.approx(expected)
    assert any("Hazardous-area" in warning for warning in result["warnings"])
    assert any("thermal duty" in warning for warning in result["warnings"])
    assert result["starting"]["starts"] is False
    with pytest.raises(ValueError, match="three-phase"):
        MotorInput(phases=1, starting_method="Star-delta")
    star_delta = size_motor(
        MotorInput(
            application="custom",
            starting_method="Star-delta",
            custom_shaft_power_kw=5,
            custom_breakaway_torque_pct=250,
        )
    )
    assert any("Star-delta torque" in warning for warning in star_delta["warnings"])


def test_catalog_structure_and_transition_curve_validation(tmp_path):
    bad = tmp_path / "bad-motor-catalog.json"
    bad.write_text(json.dumps([{}] * 60), encoding="utf-8")
    with pytest.raises(ValueError, match="missing a required"):
        load_motor_catalog(bad)
    too_small = tmp_path / "too-small.json"
    too_small.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="at least 60"):
        load_motor_catalog(too_small)

    from phylax.core.motor.curves import curve_data

    base = {
        "synchronous_speed_rpm": 1500,
        "rated_speed_rpm": 1450,
        "rated_torque_nm": 100,
        "rated_current_a": 20,
        "locked_current_multiplier": 6.5,
        "method_torque_multiplier": 0.33,
        "load_model": "quadratic",
        "running_load_pct": 80,
        "breakaway_pct": 20,
        "rated_slip": 1 - 1450 / 1500,
        "breakdown_slip": 0.12,
        "breakdown_torque_ratio": 2.5,
        "speed_time": [],
    }
    transitioned = curve_data(**base, torque_transition_speed_pu=0.8)
    assert transitioned["motor_torque_pu"][79] < transitioned["motor_torque_pu"][80]
    assert transitioned["motor_torque_nm"][80] > 0
    assert transitioned["current_a"][0] == pytest.approx(20 * 6.5)
    assert transitioned["current_a"][-1] == pytest.approx(20)
    rated_index = math.ceil(base["rated_speed_rpm"] / base["synchronous_speed_rpm"] * 100)
    assert transitioned["current_a"][rated_index] == pytest.approx(20)
    assert transitioned["current_a"][rated_index - 1] > 20
    with pytest.raises(ValueError, match="finite numbers"):
        curve_data(**{**base, "rated_current_a": math.nan})
    with pytest.raises(ValueError, match="below synchronous"):
        curve_data(**{**base, "rated_speed_rpm": base["synchronous_speed_rpm"]})

    result = integrate_start(
        inertia_kg_m2=0.1,
        synchronous_speed_rpm=1500,
        rated_speed_rpm=1450,
        motor_torque_nm=100,
        load_model="quadratic",
        running_load_pct=50,
        breakaway_pct=10,
        torque_multiplier=0.33,
        rated_slip=1 - 1450 / 1500,
        breakdown_slip=0.12,
        breakdown_torque_ratio=2.5,
        torque_transition_speed_pu=0.5,
        torque_after_transition_multiplier=1,
    )
    assert result["starts"]
