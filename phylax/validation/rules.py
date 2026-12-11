"""Real-time and pre-export validation rules."""
from __future__ import annotations

import math
from typing import Any

from ..core.standards import DOD_LIMITS


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def validate_configuration(cfg: dict) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block report generation."""
    errors: list[str] = []
    warnings: list[str] = []
    if _number(cfg.get("kva", cfg.get("load_kva"))) <= 0:
        errors.append("Output kVA must be > 0.")
    if _number(cfg.get("input_voltage")) <= 0:
        errors.append("Input voltage must be > 0.")
    if _number(cfg.get("output_voltage")) <= 0:
        errors.append("Output voltage must be > 0.")
    total_min = _number(cfg.get("autonomy_hours")) * 60 + _number(cfg.get("autonomy_minutes"))
    if total_min <= 0:
        errors.append("Backup autonomy must be > 0 (enter hours and/or minutes).")
    if total_min > 24 * 60:
        warnings.append("Autonomy > 24 h: verify battery room, charger and manufacturer discharge data.")
    chemistry = cfg.get("chemistry")
    if chemistry and chemistry not in DOD_LIMITS:
        errors.append(f"Unsupported battery chemistry: {chemistry}.")
    batt_v = _number(cfg.get("battery_string_voltage"))
    dc_window = cfg.get("dc_window")
    if dc_window is None:
        errors.append("Manufacturer inverter DC voltage window is required.")
    else:
        try:
            dc_lo, dc_hi = (float(dc_window[0]), float(dc_window[1]))
            if dc_hi <= dc_lo:
                errors.append("Inverter DC maximum must exceed minimum.")
            elif batt_v > 0 and (batt_v < dc_lo or batt_v > dc_hi):
                errors.append(f"Battery nominal string voltage {batt_v:g} V outside inverter DC window {dc_lo:g}-{dc_hi:g} V.")
            elif batt_v > 0:
                warnings.append("Nominal string voltage alone is insufficient: verify end-discharge and maximum charge voltages.")
        except (TypeError, ValueError, IndexError):
            errors.append("Inverter DC voltage window is invalid.")
    charger_a = _number(cfg.get("charger_current_a"))
    batt_capacity = _number(cfg.get("battery_c10_ah", cfg.get("battery_capacity_ah")))
    if batt_capacity > 0 and charger_a > 0 and charger_a < batt_capacity / 10:
        warnings.append(f"Charger current {charger_a:g} A < C10/10 ({batt_capacity / 10:.1f} A). Actual recharge may exceed downtime.")
    if _number(cfg.get("post_failure_load_pct")) > 100:
        errors.append("Post-failure load exceeds continuous module kVA rating; product-specific overload and duration verification required.")
    if _number(cfg.get("post_failure_load_kw_pct")) > 100:
        errors.append("Post-failure load exceeds continuous module kW rating; neither the kVA nor the kW nameplate rating may be exceeded.")
    if cfg.get("transformer_based") is False and cfg.get("industrial") and cfg.get("load_type") == "inductive":
        warnings.append("Transformerless UPS for inductive industrial load: consider transformer-based.")
    temp = _number(cfg.get("ambient_temp_c"), 25)
    if temp < 10:
        warnings.append(f"Low ambient {temp:g} C: apply and verify manufacturer temperature correction.")
    if temp > 35:
        warnings.append(f"High ambient {temp:g} C: battery life reduced; verify ventilation and thermal design.")
    if cfg.get("industrial") and _number(cfg.get("kva")) >= 300 and _number(cfg.get("pulses"), 6) < 18:
        warnings.append("Industrial ≥300 kVA: consider 18-pulse; verify THDi using manufacturer data and a site PCC study.")
    if cfg.get("chemistry") in ("Li-ion (LiFePO4)", "Ni-Cd"):
        warnings.append("IEEE 485 lead-acid sizing does not establish lithium-ion or Ni-Cd capability; use chemistry-specific manufacturer data.")
    events = cfg.get("inrush_events", [])
    if not isinstance(events, list):
        errors.append("Inrush events must be a list.")
        events = []
    names: list[str] = []
    voltage = _number(cfg.get("output_voltage"))
    phases = _number(cfg.get("output_phases"), 3)
    phase_factor = math.sqrt(3.0) if phases == 3 else 1.0
    for event in events:
        if not isinstance(event, dict):
            errors.append("Each inrush event must be an object.")
            continue
        raw_name = str(event.get("name", "")).strip()
        if not raw_name:
            errors.append("Inrush event names must not be blank.")
        name = raw_name or "Unnamed startup"
        names.append(name.casefold())
        current_a = _number(event.get("aggregate_current_a"))
        duration_s = _number(event.get("duration_s"))
        power_factor = _number(event.get("power_factor"))
        if current_a <= 0:
            errors.append(f"Inrush '{name}' aggregate current must be > 0.")
        if duration_s <= 0:
            errors.append(f"Inrush '{name}' duration must be > 0.")
        if not 0 < power_factor <= 1:
            errors.append(f"Inrush '{name}' power factor must be > 0 and <= 1.")
        if voltage > 0 and current_a > 0:
            current_kva = phase_factor * voltage * current_a / 1000.0
            design_kva = _number(cfg.get("ups_design_kva", cfg.get("kva")))
            if design_kva > 0 and current_kva > design_kva * 1.000001:
                warnings.append(
                    f"Inrush '{name}' derives {current_kva:.3f} kVA, above design continuous load; "
                    "obtain exact UPS overload evidence for the resulting kVA/kW and duration."
                )
    if len(names) != len(set(names)):
        errors.append("Inrush event names must be unique.")
    if events:
        warnings.append("Inrush screening does not replace exact high-rate discharge data, BMS current limits, cable/connector ratings or DC protection studies.")
    return errors, warnings
