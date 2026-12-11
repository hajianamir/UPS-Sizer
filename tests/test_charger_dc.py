"""Unit tests for the DC battery charger screening engine."""
import pytest

from phylax.core.charger_dc import ChargerInput, size_charger, snap_to_standard


def test_frame_snap_points():
    assert snap_to_standard(0.5) == 1.0
    assert snap_to_standard(12.0) == 12.0
    assert snap_to_standard(37.5) == 40.0
    assert snap_to_standard(200.0) == 200.0
    assert snap_to_standard(201.0) == 250.0
    assert snap_to_standard(1001.0) == 1100.0
    with pytest.raises(ValueError, match="positive"):
        snap_to_standard(0)


def test_acceptance_d_38_75_snaps_to_40a():
    result = size_charger(ChargerInput(
        dc_voltage_v=110, load_current_a=10, battery_ah=200, recharge_hours=8))
    assert result["efficiency_factor_k"] == 1.15
    assert result["recharge_component_a"] == pytest.approx(28.75)
    assert result["calculated_current_a"] == pytest.approx(38.75)
    assert result["selected_current_a"] == 40.0
    assert result["theoretical_recharge_hours"] == pytest.approx(1.15 * 200 / 30)
    assert result["ac"]["dc_power_w"] == pytest.approx(110 * 40)
    assert result["ac"]["ac_power_w"] == pytest.approx(110 * 40 / 0.88)
    assert any("taper" in warning for warning in result["warnings"])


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
    assert result["calculated_current_a"] == pytest.approx(94.0)
    assert result["selected_current_a"] == 100.0
    assert result["theoretical_recharge_hours"] == pytest.approx(1.15 * 600 / 75)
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
    assert result["calculated_current_a"] == pytest.approx(251.15)
    assert result["selected_current_a"] == 300.0
    assert result["theoretical_recharge_hours"] == pytest.approx(1.15 * 10 / 50)


def test_k_factors_carry_provenance():
    li = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10,
                                  battery_chemistry="Li-ion (LiFePO4)"))
    assert li["efficiency_factor_k"] == 1.05
    assert any("screening assumption" in warning for warning in li["warnings"])
    nicd = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10,
                                    battery_chemistry="Ni-Cd"))
    assert nicd["efficiency_factor_k"] == 1.4
    assert not any("screening assumption" in warning for warning in nicd["warnings"])
    vrla = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10))
    assert vrla["efficiency_factor_k"] == 1.15


def test_recharge_window_and_ratio_guidelines_warn():
    fast = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=4))
    assert any("8 h minimum" in warning for warning in fast["warnings"])
    slow = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=48))
    assert any("8–24 h" in warning for warning in slow["warnings"])
    oversized = size_charger(ChargerInput(dc_voltage_v=48, load_current_a=40, battery_ah=100,
                                         recharge_hours=10))
    assert any("4:1" in warning for warning in oversized["warnings"])


def test_blank_battery_model_rejected():
    with pytest.raises(ValueError, match="blank"):
        ChargerInput(dc_voltage_v=48, battery_ah=100, recharge_hours=10, battery_model="  ")


def test_large_snap_up_margin_warns():
    # F-11: 601 A calculated snaps to the 800 A frame (+33%) with a warning.
    result = size_charger(ChargerInput(dc_voltage_v=110, battery_ah=5220, recharge_hours=10))
    assert result["calculated_current_a"] == pytest.approx(1.15 * 5220 / 10)
    assert result["selected_current_a"] == 800.0
    assert any("snap-up adds 33%" in warning for warning in result["warnings"])
    margin = next(c for c in result["calculations"] if c["item"] == "Frame snap-up margin")
    assert margin["value"] == pytest.approx((800 - 1.15 * 522) / (1.15 * 522) * 100)


def test_window_shorter_than_h_is_noted():
    # F-11: a window below H explains itself instead of blaming the battery.
    result = size_charger(ChargerInput(dc_voltage_v=48, battery_ah=200, recharge_hours=10,
                                       downtime_window_h=6))
    assert any("shorter than the recharge target H" in warning for warning in result["warnings"])
