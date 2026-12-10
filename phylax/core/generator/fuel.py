"""Fuel-consumption screening estimates for generator selection.

All fuel figures are preliminary estimates from generic specific fuel
consumption or thermal efficiency. They are not manufacturer fuel curves and
must not be used for tank sizing or emissions compliance without verification.
"""
from __future__ import annotations

from typing import Any


def estimate_fuel(*, load_kw: float, fuel_type: str, fuel_defaults: dict[str, Any],
                  operating_hours_per_day: float, operating_days_per_year: float,
                  sfc_override_g_per_kwh: float | None = None) -> dict[str, Any]:
    """Estimate hourly, daily and annual fuel consumption at the running load."""
    if load_kw <= 0:
        raise ValueError("Load kW must be positive")
    if operating_hours_per_day <= 0 or operating_days_per_year <= 0:
        raise ValueError("Operating hours/days must be positive")
    if fuel_type not in fuel_defaults:
        raise ValueError(f"Unknown fuel type: {fuel_type}")
    defaults = fuel_defaults[fuel_type]
    unit = defaults["unit"]
    if fuel_type in ("diesel", "dual-fuel"):
        sfc = sfc_override_g_per_kwh if sfc_override_g_per_kwh is not None else defaults["sfc_g_per_kwh"]
        density = defaults["density_kg_per_l"]
        rate = load_kw * sfc / 1000.0 / density  # L/h
        basis = f"{load_kw:g} kW x {sfc:g} g/kWh / {density:g} kg/L"
    elif fuel_type == "natural-gas":
        rate = load_kw / defaults["thermal_efficiency"] / defaults["energy_kwh_per_m3"]  # m3/h
        basis = f"{load_kw:g} kW / {defaults['thermal_efficiency']:g} efficiency / {defaults['energy_kwh_per_m3']:g} kWh/m3"
    else:  # lpg
        rate = load_kw / defaults["thermal_efficiency"] / defaults["energy_kwh_per_l"]  # L/h
        basis = f"{load_kw:g} kW / {defaults['thermal_efficiency']:g} efficiency / {defaults['energy_kwh_per_l']:g} kWh/L"
    daily = rate * operating_hours_per_day
    annual = daily * operating_days_per_year
    return {
        "fuel_type": fuel_type,
        "fuel_label": defaults["label"],
        "unit": unit,
        "rate_per_hour": rate,
        "per_day": daily,
        "per_year": annual,
        "basis": basis,
        "warning": "Fuel estimate is a generic screening value. Verify against manufacturer fuel curves at the actual load profile before tank sizing or runtime claims.",
    }
