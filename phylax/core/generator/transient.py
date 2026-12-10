"""Motor-starting transient screening for generator selection.

The voltage-dip estimate is a subtransient-reactance screening model, not a
manufacturer transient study::

    dip_pct = 100 * S_start / (S_start + S_rated / X"d)

where ``S_start`` is the largest motor starting kVA, ``S_rated`` is the
selected generator rating, and ``X"d`` is the generator subtransient
reactance in per unit (typical screening value 0.12-0.20 pu).
"""
from __future__ import annotations

from typing import Any


def estimate_voltage_dip(*, starting_kva: float, rated_kva: float,
                         subtransient_reactance_pu: float,
                         dip_limit_pct: float) -> dict[str, Any]:
    """Estimate starting voltage dip and compare it with the application limit."""
    if rated_kva <= 0:
        raise ValueError("Rated kVA must be positive")
    if subtransient_reactance_pu <= 0:
        raise ValueError("Subtransient reactance must be positive")
    if starting_kva < 0:
        raise ValueError("Starting kVA cannot be negative")
    dip_pct = 100.0 * starting_kva / (starting_kva + rated_kva / subtransient_reactance_pu)
    within_limit = dip_pct <= dip_limit_pct + 1e-9
    return {
        "starting_kva": starting_kva,
        "rated_kva": rated_kva,
        "subtransient_reactance_pu": subtransient_reactance_pu,
        "dip_limit_pct": dip_limit_pct,
        "estimated_dip_pct": dip_pct,
        "within_limit": within_limit,
        "formula": "dip% = 100 * S_start / (S_start + S_rated / X''d)",
        "warning": (
            "Estimated starting dip is within the application screening limit; "
            "confirm with the manufacturer transient data."
            if within_limit else
            f"Estimated starting dip {dip_pct:.1f}% exceeds the {dip_limit_pct:g}% screening limit; "
            "increase the rating, add soft-start/VFD, split the motor, or obtain manufacturer transient analysis."
        ),
    }
