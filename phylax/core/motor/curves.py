"""Kloss motor curves, load curves and swing-equation integration."""

from __future__ import annotations

import math
from typing import Any

from .applications import load_torque_pu


def kloss_torque_pu(
    speed_pu: float,
    *,
    rated_slip: float,
    breakdown_slip: float,
    breakdown_torque_ratio: float,
) -> float:
    """Kloss torque normalized to rated torque (single-cage reference curve)."""
    s = max(1e-6, 1.0 - min(1.0, max(0.0, speed_pu)))
    sr = max(1e-6, rated_slip)
    sb = max(1e-4, breakdown_slip)
    raw = lambda slip: 2.0 / (slip / sb + sb / slip)
    # Normalize the Kloss curve to rated torque at rated slip. The requested
    # peak-torque ratio and slip are independent inputs, but a physical Kloss
    # curve cannot satisfy arbitrary combinations of both; the engine uses
    # the slip-defined curve and reports its implied peak ratio.
    _ = breakdown_torque_ratio
    return raw(s) / raw(sr)


def integrate_start(
    *,
    inertia_kg_m2: float,
    synchronous_speed_rpm: float,
    rated_speed_rpm: float,
    motor_torque_nm: float,
    load_model: str,
    running_load_pct: float,
    breakaway_pct: float,
    torque_multiplier: float = 1.0,
    rated_slip: float = 0.04,
    breakdown_slip: float = 0.2,
    breakdown_torque_ratio: float = 2.3,
    speed_step: float = 0.01,
    min_margin_pct: float = 10.0,
    torque_transition_speed_pu: float | None = None,
    torque_after_transition_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Integrate J*dω/dt=Tnet over per-unit synchronous speed increments."""
    if inertia_kg_m2 <= 0 or synchronous_speed_rpm <= 0 or motor_torque_nm <= 0:
        raise ValueError("Inertia, speed and rated torque must be positive")
    step = min(0.05, max(0.002, speed_step))
    omega_sync = synchronous_speed_rpm * 2 * math.pi / 60
    points: list[dict[str, float]] = [
        {
            "time_s": 0.0,
            "speed_pu": 0.0,
            "slip": 1.0,
            "motor_torque_pu": 0.0,
            "load_torque_pu": 0.0,
            "margin_pct": 0.0,
        }
    ]
    time_s = 0.0
    min_margin = math.inf
    stall_speed = None
    speed = 0.0
    rated_pu = min(0.999, rated_speed_rpm / synchronous_speed_rpm)
    while speed < rated_pu:
        next_speed = min(rated_pu, speed + step)
        mid = (speed + next_speed) / 2
        active_multiplier = (
            torque_after_transition_multiplier
            if torque_transition_speed_pu is not None
            and mid >= torque_transition_speed_pu
            else torque_multiplier
        )
        motor_pu = (
            kloss_torque_pu(
                mid,
                rated_slip=rated_slip,
                breakdown_slip=breakdown_slip,
                breakdown_torque_ratio=breakdown_torque_ratio,
            )
            * active_multiplier
        )
        load_pu = load_torque_pu(mid, load_model, running_load_pct, breakaway_pct)
        net_pu = motor_pu - load_pu
        margin_pct = net_pu * 100
        min_margin = min(min_margin, margin_pct)
        if net_pu <= 0:
            stall_speed = mid * synchronous_speed_rpm
            break
        # Midpoint-rule swing equation: dω = omega_sync*Δpu.
        time_s += (
            inertia_kg_m2
            * omega_sync
            * (next_speed - speed)
            / (motor_torque_nm * net_pu)
        )
        speed = next_speed
        point_multiplier = (
            torque_after_transition_multiplier
            if torque_transition_speed_pu is not None
            and speed >= torque_transition_speed_pu
            else torque_multiplier
        )
        points.append(
            {
                "time_s": time_s,
                "speed_pu": speed,
                "slip": 1 - speed,
                "motor_torque_pu": kloss_torque_pu(
                    speed,
                    rated_slip=rated_slip,
                    breakdown_slip=breakdown_slip,
                    breakdown_torque_ratio=breakdown_torque_ratio,
                )
                * point_multiplier,
                "load_torque_pu": load_torque_pu(
                    speed, load_model, running_load_pct, breakaway_pct
                ),
                "margin_pct": margin_pct,
            }
        )
        if len(points) > 1000:
            raise RuntimeError("Starting integration exceeded the numerical step limit")
    reported_min_margin = min_margin if math.isfinite(min_margin) else -100.0
    return {
        "starts": stall_speed is None,
        "starting_time_s": time_s if stall_speed is None else None,
        "stall_speed_rpm": stall_speed,
        "min_acceleration_margin_pct": reported_min_margin,
        "margin_warning": reported_min_margin < min_margin_pct,
        "speed_time": points,
        "speed_step_pu": step,
    }


def curve_data(
    *,
    synchronous_speed_rpm: float,
    rated_speed_rpm: float,
    rated_torque_nm: float,
    rated_current_a: float,
    locked_current_multiplier: float,
    method_torque_multiplier: float,
    load_model: str,
    running_load_pct: float,
    breakaway_pct: float,
    rated_slip: float,
    breakdown_slip: float,
    breakdown_torque_ratio: float,
    speed_time: list[dict[str, float]],
    torque_transition_speed_pu: float | None = None,
) -> dict[str, list[float]]:
    values = (synchronous_speed_rpm, rated_speed_rpm, rated_torque_nm, rated_current_a,
              locked_current_multiplier, method_torque_multiplier)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
           for value in values):
        raise ValueError("Motor curve inputs must be finite numbers")
    if synchronous_speed_rpm <= 0 or not 0 < rated_speed_rpm < synchronous_speed_rpm:
        raise ValueError("Rated speed must be positive and below synchronous speed")
    if rated_torque_nm <= 0 or rated_current_a <= 0 or locked_current_multiplier < 1 or method_torque_multiplier < 0:
        raise ValueError("Rated torque/current must be positive, locked current multiplier >= 1, and torque multiplier nonnegative")
    speeds = [i / 100 for i in range(101)]
    motor = [
        kloss_torque_pu(
            v,
            rated_slip=rated_slip,
            breakdown_slip=breakdown_slip,
            breakdown_torque_ratio=breakdown_torque_ratio,
        )
        * (
            1.0
            if torque_transition_speed_pu is not None
            and v >= torque_transition_speed_pu
            else method_torque_multiplier
        )
        for v in speeds
    ]
    load = [
        load_torque_pu(v, load_model, running_load_pct, breakaway_pct) for v in speeds
    ]
    slip = [1 - v for v in speeds]
    rated_slip_from_speed = 1.0 - rated_speed_rpm / synchronous_speed_rpm
    current = [
        1.0 + (locked_current_multiplier - 1.0)
        * (max(0.0, (1.0 - v - rated_slip_from_speed) / (1.0 - rated_slip_from_speed)) ** 1.15)
        for v in speeds
    ]
    return {
        "speed_pu": speeds,
        "speed_rpm": [v * synchronous_speed_rpm for v in speeds],
        "motor_torque_pu": motor,
        "motor_torque_nm": [v * rated_torque_nm for v in motor],
        "load_torque_pu": load,
        "current_pu": current,
        "current_a": [v * rated_current_a for v in current],
        "slip": slip,
        "speed_time": speed_time,
    }
