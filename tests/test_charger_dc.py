"""Unit tests for the DC battery charger screening engine."""
import pytest

from ups_sizer.core.charger_dc import ChargerInput, size_charger, snap_to_nema


def test_nema_snap_points():
    assert snap_to_nema(0.5) == 1.0
    assert snap_to_nema(12.0) == 12.0
    assert snap_to_nema(37.5) == 50.0
    assert snap_to_nema(200.0) == 200.0
    assert snap_to_nema(201.0) == 300.0
    with pytest.raises(ValueError, match="positive"):
        snap_to_nema(0)


def test_acceptance_d_37_5_snaps_to_50a():
    result = size_charger(ChargerInput(
        dc_voltage_v=110, load_current_a=10, battery_ah=200, recharge_hours=8))
    assert result["efficiency_factor_k"] == 1.1
    assert result["recharge_component_a"] == pytest.approx(27.5)
    assert result["calculated_current_a"] == pytest.approx(37.5)
    assert result["selected_current_a"] == 50.0
    assert result["actual_recharge_hours"] == pytest.approx(1.1 * 200 / 40)
    assert result["ac"]["dc_power_w"] == pytest.approx(110 * 50)
    assert result["ac"]["ac_power_w"] == pytest.approx(110 * 50 / 0.88)


def test_three_phase_is_preferred_and_single_phase_noted():
    three = size_charger(ChargerInput(dc_voltage_v=48, load_current_a=5, battery_ah=100, recharge_hours=10))
    assert "preferred" in three["ac"]["note"]
    one = size_charger(ChargerInput(dc_voltage_v=48, load_current_a=5, battery_ah=100,
                                   recharge_hours=10, ac_phases=1, ac_voltage_v=230))
    assert "Single-phase" in one["ac"]["note"]
    assert one["ac"]["ac_current_a"] == pytest.approx(one["ac"]["ac_power_w"] / (230 * 0.85))


def test_acceptance_e_downtime_window_violation():
    result = size_charger(ChargerInput(
        dc_voltage_v=48, load_current_a=25, battery_ah=600,
        recharge_hours=10, downtime_window_h=4))
    assert result["calculated_current_a"] == pytest.approx(91.0)
    assert result["selected_current_a"] == 100.0
    assert result["actual_recharge_hours"] == pytest.approx(8.8)
    assert any("within the 4 h downtime window" in warning for warning in result["warnings"])


def test_window_pass_is_recorded():
    result = size_charger(ChargerInput(
        dc_voltage_v=48, load_current_a=5, battery_ah=100,
        recharge_hours=10, downtime_window_h=10))
    assert not any("downtime window" in warning for warning in result["warnings"])
    assert any(item["item"] == "Downtime window check" for item in result["calculations"])


def test_large_continuous_load_still_snaps_above_it():
    result = size_charger(ChargerInput(
        dc_voltage_v=24, load_current_a=250, battery_ah=10, recharge_hours=10))
    assert result["calculated_current_a"] == pytest.approx(251.1)
    assert result["selected_current_a"] == 300.0
    assert result["actual_recharge_hours"] == pytest.approx(1.1 * 10 / 50)


def test_liion_and_nicd_assumption_is_flagged():
    li = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10,
                                  battery_chemistry="Li-ion (LiFePO4)"))
    assert li["efficiency_factor_k"] == 1.05
    assert any("screening assumption" in warning for warning in li["warnings"])
    nicd = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10,
                                    battery_chemistry="Ni-Cd"))
    assert nicd["efficiency_factor_k"] == 1.2


def test_blank_battery_model_rejected():
    with pytest.raises(ValueError, match="blank"):
        ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10, battery_model="  ")
