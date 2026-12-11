"""AC input power screening for DC battery chargers.

P_ac = V_dc x I_charger / efficiency_charger

Three-phase input is preferred: lower ripple, smaller filter capacitors and
less waveform distortion than single-phase input.
"""
from __future__ import annotations

import math
from typing import Any, Literal


def ac_input_power(*, dc_voltage_v: float, charger_current_a: float,
                   efficiency: float, ac_phases: Literal[1, 3],
                   ac_voltage_v: float, ac_input_pf: float) -> dict[str, Any]:
    """Compute AC input power and current for the selected charger rating."""
    if dc_voltage_v <= 0 or charger_current_a <= 0:
        raise ValueError("DC voltage and charger current must be positive")
    if not 0 < efficiency < 1:
        raise ValueError("Charger efficiency must be between 0 and 1")
    if ac_voltage_v <= 0 or not 0 < ac_input_pf <= 1:
        raise ValueError("AC voltage must be positive and AC power factor within (0, 1]")
    dc_power_w = dc_voltage_v * charger_current_a
    ac_power_w = dc_power_w / efficiency
    factor = math.sqrt(3.0) if ac_phases == 3 else 1.0
    ac_current_a = ac_power_w / (factor * ac_voltage_v * ac_input_pf)
    note = ("Three-phase input preferred: lower ripple, smaller filtering, less distortion. "
            "AC input is screened at nominal DC voltage; float/equalize voltage raises input power."
            if ac_phases == 3 else
            "Single-phase input selected: expect higher ripple and larger filtering; prefer three-phase where available. "
            "AC input is screened at nominal DC voltage; float/equalize voltage raises input power.")
    return {
        "dc_power_w": dc_power_w, "ac_power_w": ac_power_w,
        "ac_current_a": ac_current_a, "ac_phases": ac_phases,
        "formula": "P_ac = V_dc x I_charger / efficiency",
        "note": note,
    }
