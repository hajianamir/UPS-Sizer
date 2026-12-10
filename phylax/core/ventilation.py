"""Battery-room gas dilution screening.

IEC 62485-2 screening: Q = 0.05 × n × I_gas × C_rt × 10^-3 m³/h.
The factor includes dilution to 4% LEL and a safety factor of five.  Final
ventilation, hazardous-area classification and thermal design require a
qualified engineer and the current local edition of the standard.
"""
from __future__ import annotations

import math


def required_airflow(n_cells: int, float_current_a: float, room_volume_m3: float | None = None) -> dict:
    """Legacy gas-current arithmetic retained for API compatibility."""
    if isinstance(n_cells, bool) or not isinstance(n_cells, int) or n_cells <= 0:
        raise ValueError("n_cells must be a positive integer")
    if not math.isfinite(float_current_a) or float_current_a <= 0:
        raise ValueError("gas-generating current must be finite and positive")
    if room_volume_m3 is not None and (not math.isfinite(room_volume_m3) or room_volume_m3 <= 0):
        raise ValueError("room_volume_m3 must be positive")
    q_m3h = 0.05 * n_cells * float_current_a
    return {
        "airflow_m3h": q_m3h, "airflow_l_s": q_m3h * 1000 / 3600,
        "n_cells": n_cells, "float_current_a": float_current_a,
        "room_volume_m3": room_volume_m3,
        "air_changes_per_h": q_m3h / room_volume_m3 if room_volume_m3 else None,
        "standard": "Preliminary arithmetic; NOT a code-compliant ventilation design",
    }


def estimate_float_current(battery_c10_ah: float, chemistry: str = "VRLA/AGM") -> float:
    """No reliable gas-generating current can be inferred from Ah alone."""
    raise NotImplementedError("Provide manufacturer gas-generating current and have ventilation independently designed")


def ventilation_screen(*, chemistry: str, total_cells: int, block_capacity_ah: float,
                      room_volume_m3: float | None = None,
                      gassing_current_ma_per_ah: float | None = None) -> dict:
    if isinstance(total_cells, bool) or not isinstance(total_cells, int) or total_cells <= 0:
        raise ValueError("total_cells must be a positive integer")
    if not math.isfinite(block_capacity_ah) or block_capacity_ah <= 0:
        raise ValueError("block_capacity_ah must be finite and positive")
    if room_volume_m3 is not None and (not math.isfinite(room_volume_m3) or room_volume_m3 <= 0):
        raise ValueError("room_volume_m3 must be positive")
    if chemistry == "Li-ion (LiFePO4)":
        return {
            "chemistry": chemistry, "airflow_m3h": 0.0, "airflow_l_s": 0.0,
            "natural_opening_each_cm2": 0.0, "air_changes_per_h": 0.0 if room_volume_m3 else None,
            "gassing_current_ma_per_ah": 0, "basis": "Hydrogen formula not applicable to lithium-ion",
            "warning": "Lithium-ion requires separate thermal-runaway, fire/explosion and BMS ventilation assessment; zero hydrogen does not mean zero ventilation risk.",
        }
    defaults = {"VRLA/AGM": 8.0, "GEL": 8.0, "Flooded Lead-Acid": 20.0, "Ni-Cd": 20.0}
    if chemistry not in defaults:
        raise ValueError(f"No ventilation screening basis for {chemistry}")
    igas = float(gassing_current_ma_per_ah) if gassing_current_ma_per_ah is not None else defaults[chemistry]
    if not math.isfinite(igas) or igas < 0:
        raise ValueError("gassing_current_ma_per_ah must be finite and nonnegative")
    # 0.42e-3 m³/Ah at 0 C; IEC remark multiplies by 1.095 at 25 C.
    temperature_factor = 1.095
    q = 0.05 * total_cells * igas * block_capacity_ah * 1e-3 * temperature_factor
    opening = 28 * q
    warning = (
        f"IEC 62485-2 screening uses I_gas={igas:g} mA/Ah for boost/equalize and a 1.095 gas-volume factor. "
        "Verify manufacturer gassing current, charger fault case, room geometry, inlet/outlet locations and local code."
    )
    return {
        "chemistry": chemistry, "airflow_m3h": q, "airflow_l_s": q * 1000 / 3600,
        "natural_opening_each_cm2": opening, "air_changes_per_h": q / room_volume_m3 if room_volume_m3 else None,
        "gassing_current_ma_per_ah": igas, "temperature_factor": temperature_factor,
        "basis": "IEC 62485-2 Q=0.05·n·I_gas·C_rt·10^-3; A=28·Q", "warning": warning,
    }
