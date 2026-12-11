"""Peak-sun-hour helpers and design-month selection for solar screening.

Peak sun hours (PSH) are daily plane-of-array irradiation in kWh/m2/day: one
hour at 1 kW/m2. Off-grid arrays are sized on the design-month PSH (the worst
month, or a month chosen with the owner) so the energy balance holds when the
sun is weakest. The cataloged city rows are illustrative screening values, not
site measurements.
"""
from __future__ import annotations

from typing import Any


_DAYS_PER_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def annual_psh_kwh_per_m2(monthly_psh: list[float]) -> float:
    """Annual plane-of-array irradiation from 12 monthly PSH values."""
    if len(monthly_psh) != 12:
        raise ValueError("Annual yield needs 12 monthly PSH values")
    if any(p <= 0 for p in monthly_psh):
        raise ValueError("Monthly PSH values must be positive")
    return sum(p * days for p, days in zip(monthly_psh, _DAYS_PER_MONTH))


def design_month_psh(*, monthly_psh: list[float], month_index: int | None) -> dict[str, Any]:
    """Select the design month and its PSH value."""
    if not monthly_psh:
        raise ValueError("Monthly PSH data are empty")
    if any(p <= 0 for p in monthly_psh):
        raise ValueError("Monthly PSH values must be positive")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    if len(monthly_psh) != 12:
        return {"design_month": "Custom", "design_psh": min(monthly_psh),
                "worst_month": "Custom", "worst_psh": min(monthly_psh),
                "custom_psh": True, "annual_psh": None,
                "note": "Fewer than 12 monthly values supplied; the minimum entered value is used as the design PSH."}
    worst = int(min(range(12), key=lambda i: monthly_psh[i]))
    chosen = worst if month_index is None else month_index
    annual_kwh_per_m2 = sum(p * days for p, days in zip(monthly_psh, _DAYS_PER_MONTH))
    if not 0 <= chosen <= 11:
        raise ValueError("Month index must be between 0 and 11")
    return {
        "design_month": months[chosen], "design_psh": monthly_psh[chosen],
        "worst_month": months[worst], "worst_psh": monthly_psh[worst],
        "custom_psh": False, "annual_psh": annual_kwh_per_m2,
        "note": ("Design month is the worst month."
                 if chosen == worst else
                 f"Design month {months[chosen]} chosen instead of worst month {months[worst]}: the owner accepts the weaker-month shortfall risk."),
    }
