"""Pre-export validation rules for the generator, charger and solar modules.

Same contract as the UPS ``validate_configuration``: returns
``(errors, warnings)`` and errors block report generation. The engine
``results['warnings']`` are screening notes; these rules gate the export
action in the GUI.
"""
from __future__ import annotations

from typing import Any


def _positive(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def validate_generator(results: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    """Gate generator report export: calculated, rating covers load, checks pass."""
    if not results:
        return (["Run the generator calculation before exporting a report."], [])
    errors: list[str] = []
    warnings: list[str] = []
    inputs = results.get("inputs", {})
    if not _positive(results.get("selected_rating_kva")):
        errors.append("No generator rating was selected.")
    if inputs.get("motor_mode") == "flc" and not _positive(inputs.get("motor_flc_a")):
        errors.append("Motor full-load current is required in FLC starting mode.")
    if inputs.get("motor_mode") == "kva" and not _positive(inputs.get("motor_starting_kva")):
        errors.append("Motor starting kVA is required in starting-kVA mode.")
    dip = results.get("voltage_dip", {})
    if results.get("starting_kva", 0) > 0 and not dip.get("within_limit", True):
        errors.append(f"Starting voltage dip {dip.get('estimated_dip_pct', 0):.1f}% exceeds the {dip.get('dip_limit_pct', 0):g}% limit: resolve before export.")
    if results.get("loading_pct", 100) < 30:
        warnings.append("Running load below 30%: wet-stacking risk is recorded in the report.")
    return (errors, warnings)


def validate_charger(results: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    """Gate charger report export: calculated, window check passes."""
    if not results:
        return (["Run the charger calculation before exporting a report."], [])
    errors: list[str] = []
    warnings: list[str] = []
    inputs = results.get("inputs", {})
    if not _positive(results.get("selected_current_a")):
        errors.append("No charger rating was selected.")
    actual = results.get("theoretical_recharge_hours")
    window = inputs.get("downtime_window_h")
    if window is not None and actual is not None and actual > float(window) + 1e-9:
        errors.append(f"Recharge time {actual:.2f} h exceeds the {float(window):g} h downtime window: resolve before export.")
    if actual is not None and actual > float(inputs.get("recharge_hours", actual)) + 1e-9:
        warnings.append("Actual recharge time exceeds the recharge input; the shortfall is recorded in the report.")
    if inputs.get("ac_phases") == 1:
        warnings.append("Single-phase AC input: ripple and filtering notes are recorded in the report.")
    return (errors, warnings)


def validate_solar(results: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    """Gate solar report export: calculated, energy balance and inverter pass."""
    if not results:
        return (["Run the solar calculation before exporting a report."], [])
    errors: list[str] = []
    warnings: list[str] = []
    if not _positive(results.get("panel_count")):
        errors.append("No PV array was sized.")
    if results.get("system_type") == "on-grid":
        string = results.get("string_check") or {}
        if string.get("passes") is False:
            errors.append(f"MPPT string window fails ({string.get('detail', '')}): resolve before export.")
        if results.get("economics", {}).get("payback_years") is None:
            warnings.append("Payback screening was skipped: tariffs or installed cost are missing.")
        return (errors, warnings)
    if results.get("daily_surplus_wh", 0) < -1e-6:
        errors.append("Design-month production is below daily demand: resolve before export.")
    check = results.get("inverter_check") or {}
    if check.get("passes") is False:
        errors.append("Peak load exceeds the inverter continuous rating: resolve before export.")
    if results.get("inverter") is None:
        warnings.append("No inverter selected: peak-load screening was skipped.")
    return (errors, warnings)


VALIDATORS = {
    "generator": validate_generator,
    "charger": validate_charger,
    "solar": validate_solar,
}
