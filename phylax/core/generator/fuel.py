"""Fuel-consumption screening estimates for generator selection.

Diesel figures use a generic two-coefficient part-load curve (a fixed no-load
term plus an incremental term), because flat specific fuel consumption
understates light-load burn and overstates full-load burn. Gas figures use
rated thermal efficiency with an explicit part-load warning. None of these
are manufacturer fuel curves and they must not be used for tank sizing or
emissions compliance without verification.
"""
from __future__ import annotations

from typing import Any


def diesel_part_load_rate_l_per_h(*, load_kw: float, rated_kw: float,
                                  no_load_l_per_h_per_rated_kw: float,
                                  incremental_l_per_kwh: float) -> tuple[float, str]:
    """Generic diesel part-load screening curve.

    F = P_rated x a + P_load x b with a = 0.025 L/h per rated kW and
    b = 0.26 L/kWh: a 100 kW set burns about 27.0 L/h at full load,
    15.5 L/h at half load and 9.0 L/h at quarter load, tracking typical
    manufacturer curves. Both coefficients are user-editable.
    """
    if load_kw <= 0 or rated_kw <= 0:
        raise ValueError("Load kW and rated kW must be positive")
    if no_load_l_per_h_per_rated_kw < 0 or incremental_l_per_kwh <= 0:
        raise ValueError("Fuel-curve coefficients must be non-negative with a positive incremental term")
    rate = rated_kw * no_load_l_per_h_per_rated_kw + load_kw * incremental_l_per_kwh
    basis = (f"{rated_kw:g} kW rated x {no_load_l_per_h_per_rated_kw:g} L/h/kW + "
             f"{load_kw:g} kW load x {incremental_l_per_kwh:g} L/kWh")
    return rate, basis


def estimate_fuel(*, load_kw: float, fuel_type: str, fuel_defaults: dict[str, Any],
                  operating_hours_per_day: float, operating_days_per_year: float,
                  sfc_override_g_per_kwh: float | None = None,
                  rated_kw: float | None = None,
                  no_load_l_per_h_per_rated_kw: float | None = None,
                  incremental_l_per_kwh: float | None = None,
                  loading_pct: float | None = None) -> dict[str, Any]:
    """Estimate hourly, daily and annual fuel consumption at the running load."""
    if load_kw <= 0:
        raise ValueError("Load kW must be positive")
    if operating_hours_per_day <= 0 or operating_days_per_year <= 0:
        raise ValueError("Operating hours/days must be positive")
    if fuel_type not in fuel_defaults:
        raise ValueError(f"Unknown fuel type: {fuel_type}")
    defaults = fuel_defaults[fuel_type]
    unit = defaults["unit"]
    part_load_note = ""
    if fuel_type in ("diesel", "dual-fuel"):
        if rated_kw is not None and sfc_override_g_per_kwh is None:
            a = defaults["no_load_l_per_h_per_rated_kw"] if no_load_l_per_h_per_rated_kw is None else no_load_l_per_h_per_rated_kw
            b = defaults["incremental_l_per_kwh"] if incremental_l_per_kwh is None else incremental_l_per_kwh
            rate, basis = diesel_part_load_rate_l_per_h(
                load_kw=load_kw, rated_kw=rated_kw,
                no_load_l_per_h_per_rated_kw=a, incremental_l_per_kwh=b)
            basis = f"part-load curve: {basis}"
        else:
            sfc = sfc_override_g_per_kwh if sfc_override_g_per_kwh is not None else defaults["sfc_g_per_kwh"]
            density = defaults["density_kg_per_l"]
            rate = load_kw * sfc / 1000.0 / density  # L/h
            basis = f"{load_kw:g} kW x {sfc:g} g/kWh / {density:g} kg/L"
            if sfc_override_g_per_kwh is not None:
                basis = f"flat SFC override: {basis}"
                part_load_note = " Flat-SFC override ignores part-load effects."
    elif fuel_type == "natural-gas":
        rate = load_kw / defaults["thermal_efficiency"] / defaults["energy_kwh_per_m3"]  # m3/h
        basis = f"{load_kw:g} kW / {defaults['thermal_efficiency']:g} efficiency / {defaults['energy_kwh_per_m3']:g} kWh/m3"
    else:  # lpg
        rate = load_kw / defaults["thermal_efficiency"] / defaults["energy_kwh_per_l"]  # L/h
        basis = f"{load_kw:g} kW / {defaults['thermal_efficiency']:g} efficiency / {defaults['energy_kwh_per_l']:g} kWh/L"
    if fuel_type in ("natural-gas", "lpg") and loading_pct is not None and loading_pct < 50.0:
        part_load_note = (f" Set loading is {loading_pct:.1f}%; part-load gas efficiency is below the rated "
                          f"{defaults['thermal_efficiency']:g}, so consumption is understated.")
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
        "warning": ("Fuel estimate is a generic screening value. Verify against manufacturer fuel curves "
                    "at the actual load profile before tank sizing or runtime claims." + part_load_note),
    }
