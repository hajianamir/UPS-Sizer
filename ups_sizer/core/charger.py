"""Charger sizing and recharge time."""
from __future__ import annotations
import math

def charger_check(battery_c10_ah: float, charger_current_a: float, required_recharge_h: float = 24.0) -> dict:
    if not all(math.isfinite(x) and x > 0 for x in (battery_c10_ah, charger_current_a, required_recharge_h)):
        raise ValueError("Capacity, charger current, and available time must be finite and positive")
    min_current = battery_c10_ah / 10.0
    ok = charger_current_a >= min_current
    # Recharge time: Ah to replenish ~ 1.2 * capacity / current (account efficiency)
    recharge_h = (battery_c10_ah * 1.2) / charger_current_a if charger_current_a > 0 else float("inf")
    warning = None
    if not ok:
        warning = f"Charger current {charger_current_a:.1f} A < C10/10 ({min_current:.1f} A). Recharge may exceed {required_recharge_h} h."
    if recharge_h > required_recharge_h:
        warning = (warning + " " if warning else "") + f"Recharge time {recharge_h:.1f} h > {required_recharge_h} h downtime."
    return {
        "min_charger_current_a": min_current,
        "charger_current_a": charger_current_a,
        "ok": ok,
        "recharge_time_h": recharge_h,
        "warning": warning,
        "battery_c10_ah": battery_c10_ah,
        "estimate_warning": "Simplified estimate, not a verified recharge time; charging taper and manufacturer limits are not modeled.",
    }

def recommended_charger_current(battery_c10_ah: float) -> float:
    return battery_c10_ah / 10.0
