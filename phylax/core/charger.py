"""Charger current and recharge screening."""
from __future__ import annotations

import math


def charger_check(battery_capacity_ah: float, charger_current_a: float, required_recharge_h: float = 24.0,
                  *, capacity_rating_hours: float | None = 10.0) -> dict:
    """Return a coarse capacity-rate reference and optimistic recharge screen.

    The capacity-rate current is not a universal minimum or charge-limit
    recommendation; manufacturer charge profiles/limits govern. ``capacity_rating_hours``
    must match the selected capacity basis (for example, a C20 rating uses 20).
    """
    values = (battery_capacity_ah, charger_current_a, required_recharge_h)
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in values):
        raise ValueError("Capacity, charger current and available time must be finite and positive")
    if capacity_rating_hours is not None and (
            isinstance(capacity_rating_hours, bool) or not isinstance(capacity_rating_hours, (int, float))
            or not math.isfinite(capacity_rating_hours) or capacity_rating_hours <= 0):
        raise ValueError("Capacity rating duration must be finite and positive when supplied")
    rate_reference = (battery_capacity_ah / capacity_rating_hours
                      if capacity_rating_hours is not None else None)
    recharge_h = battery_capacity_ah * 1.2 / charger_current_a
    ok = charger_current_a >= rate_reference if rate_reference is not None else None
    messages = []
    if rate_reference is None:
        messages.append("Capacity-rating current reference is unknown because the custom Ah rating duration was not supplied.")
    elif not ok:
        messages.append(
            f"Charger current {charger_current_a:.1f} A is below the capacity-rating current reference "
            f"({rate_reference:.1f} A at C{capacity_rating_hours:g}); this is not a manufacturer charge requirement."
        )
    if recharge_h > required_recharge_h:
        messages.append(f"Idealized 1.2C/I recharge estimate {recharge_h:.1f} h exceeds {required_recharge_h:g} h downtime.")
    elif math.isclose(recharge_h, required_recharge_h, rel_tol=1e-12, abs_tol=1e-12):
        messages.append(f"Idealized 1.2C/I estimate is {recharge_h:.1f} h; actual recharge may exceed this because current tapers.")
    elif not ok:
        messages.append(f"Actual recharge may exceed the {required_recharge_h:g} h downtime.")
    return {
        # Keep legacy keys for saved projects/report compatibility; they now
        # explicitly carry a capacity-rating reference, not a universal minimum.
        "min_charger_current_a": rate_reference,
        "recommended_charger_current_a": rate_reference,
        "capacity_rating_current_reference_a": rate_reference,
        "capacity_rating_hours": capacity_rating_hours,
        "charger_current_a": charger_current_a,
        "ok": ok,
        "recharge_time_h": recharge_h,
        "required_recharge_h": required_recharge_h,
        "warning": " ".join(messages) if messages else None,
        "battery_capacity_ah": battery_capacity_ah,
        "estimate_warning": "Idealized 1.2C/I recharge estimate is only a screen, not a verified recharge time; charging taper, temperature, simultaneous load and manufacturer limits are not modeled.",
    }


def recommended_charger_current(battery_capacity_ah: float, capacity_rating_hours: float | None = 10.0) -> float | None:
    if not math.isfinite(battery_capacity_ah) or battery_capacity_ah <= 0:
        raise ValueError("Battery capacity must be finite and positive")
    if capacity_rating_hours is None:
        return None
    if not math.isfinite(capacity_rating_hours) or capacity_rating_hours <= 0:
        raise ValueError("Rating duration must be finite and positive")
    return battery_capacity_ah / capacity_rating_hours


def battery_charge_limit_screen(charger_current_a: float, max_charge_current_per_block_a: float | None,
                                parallel_strings: int) -> dict:
    """Compare bank charger output with per-block limit scaled by parallel strings.

    Series-connected blocks carry the same current; parallel strings add their
    allowable current. The catalog value must be an applicable manufacturer
    maximum for the installed block and charging conditions.
    """
    if (not math.isfinite(charger_current_a) or charger_current_a < 0
            or isinstance(parallel_strings, bool) or not isinstance(parallel_strings, int)
            or parallel_strings < 1):
        raise ValueError("Charger current must be finite/nonnegative and parallel strings a positive integer")
    if max_charge_current_per_block_a is None:
        return {"status": "unknown", "bank_limit_a": None,
                "warning": "Battery maximum charge-current evidence is unavailable; verify the charger against the manufacturer limit."}
    if (not math.isfinite(max_charge_current_per_block_a) or max_charge_current_per_block_a <= 0):
        raise ValueError("Per-block maximum charge current must be finite and positive")
    bank_limit = max_charge_current_per_block_a * parallel_strings
    exceeded = charger_current_a > bank_limit
    return {"status": "exceeds_limit" if exceeded else "within_limit", "bank_limit_a": bank_limit,
            "max_charge_current_per_block_a": max_charge_current_per_block_a,
            "parallel_strings": parallel_strings,
            "warning": (f"Available charger current {charger_current_a:.1f} A exceeds the catalog-derived bank limit "
                        f"{bank_limit:.1f} A; confirm maximum current and block/string interpretation." if exceeded else None)}
