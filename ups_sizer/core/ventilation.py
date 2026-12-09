"""Preliminary gas-dilution arithmetic; not a ventilation design."""
from __future__ import annotations
import math

def required_airflow(n_cells: int, float_current_a: float, room_volume_m3: float | None = None) -> dict:
    """
    Unverified illustrative formula only, not certified to IEC or AS/NZS.
    Simplified hydrogen dilution: Q (m3/h) = 0.05 * n_cells * I_float
    Also air changes per hour.
    """
    if isinstance(n_cells, bool) or not isinstance(n_cells, int) or n_cells <= 0:
        raise ValueError("n_cells must be a positive integer")
    if not math.isfinite(float_current_a) or float_current_a <= 0:
        raise ValueError("gas-generating current must be finite and positive")
    if room_volume_m3 is not None and (not math.isfinite(room_volume_m3) or room_volume_m3 <= 0):
        raise ValueError("room volume must be positive")
    q_m3h = 0.05 * n_cells * float_current_a
    # Report resulting air changes; no minimum ventilation is inferred.
    if room_volume_m3:
        ach = q_m3h / room_volume_m3 if room_volume_m3 else 0
    else:
        ach = None
    # Fan size recommendation
    return {
        "airflow_m3h": q_m3h,
        "airflow_l_s": q_m3h * 1000 / 3600,
        "n_cells": n_cells,
        "float_current_a": float_current_a,
        "room_volume_m3": room_volume_m3,
        "air_changes_per_h": ach,
        "standard": "Unverified preliminary estimate; NOT a code-compliant ventilation design",
    }

def estimate_float_current(battery_c10_ah: float, chemistry: str = "VRLA/AGM") -> float:
    """No reliable gas-generating current can be inferred from Ah alone."""
    raise NotImplementedError("Provide manufacturer gas-generating current and have ventilation independently designed")
