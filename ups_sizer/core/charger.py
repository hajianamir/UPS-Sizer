"""Charger current and recharge screening."""
from __future__ import annotations

import math


def charger_check(battery_c10_ah: float, charger_current_a: float, required_recharge_h: float = 24.0) -> dict:
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (battery_c10_ah, charger_current_a, required_recharge_h)):
        raise ValueError("Capacity, charger current, and available time must be finite and positive")
    min_current = battery_c10_ah / 10.0
    recharge_h = battery_c10_ah * 1.2 / charger_current_a
    # Preferred C10/10 screen is distinct from the simplified recharge-time
    # estimate: reaching exactly the nominal window does not prove adequacy
    # because real charging tapers and incurs losses.
    ok = charger_current_a >= min_current
    messages = []
    if not ok:
        messages.append(f"Charger current {charger_current_a:.1f} A < C10/10 ({min_current:.1f} A).")
    if recharge_h > required_recharge_h:
        messages.append(f"1.2C/I recharge estimate {recharge_h:.1f} h exceeds {required_recharge_h:g} h downtime.")
    elif recharge_h == required_recharge_h:
        messages.append(f"1.2C/I estimate is {recharge_h:.1f} h; actual recharge exceeds this because current tapers.")
    elif not ok:
        messages.append(f"Actual recharge may exceed the {required_recharge_h:g} h downtime.")
    return {
        "min_charger_current_a": min_current,
        "recommended_charger_current_a": min_current,
        "charger_current_a": charger_current_a,
        "ok": ok,
        "recharge_time_h": recharge_h,
        "required_recharge_h": required_recharge_h,
        "warning": " ".join(messages) if messages else None,
        "battery_c10_ah": battery_c10_ah,
        "estimate_warning": "Simplified 1.2C/I estimate, not a verified recharge time; charging taper, temperature and manufacturer limits are not modeled.",
    }


def recommended_charger_current(battery_c10_ah: float) -> float:
    if not math.isfinite(battery_c10_ah) or battery_c10_ah <= 0:
        raise ValueError("Battery capacity must be finite and positive")
    return battery_c10_ah / 10.0
