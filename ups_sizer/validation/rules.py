"""Real-time validation rules."""
from __future__ import annotations

def validate_configuration(cfg: dict) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block report generation."""
    errors, warnings = [], []
    kva = cfg.get("kva", 0)
    if kva <= 0:
        errors.append("Output kVA must be > 0.")
    if cfg.get("input_voltage", 0) <= 0:
        errors.append("Input voltage must be > 0.")
    if cfg.get("output_voltage", 0) <= 0:
        errors.append("Output voltage must be > 0.")
    autonomy_h = cfg.get("autonomy_hours", 0)
    autonomy_m = cfg.get("autonomy_minutes", 0)
    total_min = autonomy_h * 60 + autonomy_m
    if total_min <= 0:
        errors.append("Backup autonomy must be > 0 (enter hours and/or minutes).")
    if total_min > 24 * 60:
        warnings.append("Autonomy > 24 h: verify battery room and charger sizing.")
    batt_v = cfg.get("battery_string_voltage", 0)
    dc_window = cfg.get("dc_window")
    if dc_window is None:
        errors.append("Manufacturer inverter DC voltage window is required.")
    else:
        dc_lo, dc_hi = dc_window
        if batt_v < dc_lo or batt_v > dc_hi:
            errors.append(f"Battery nominal string voltage {batt_v} V outside inverter DC window {dc_lo}-{dc_hi} V.")
        warnings.append("Nominal string voltage alone is insufficient: verify end-discharge and maximum charge voltages.")
    # Charger
    charger_a = cfg.get("charger_current_a", 0)
    batt_c10 = cfg.get("battery_c10_ah", 0)
    if batt_c10 and charger_a:
        if charger_a < batt_c10 / 10.0:
            warnings.append(f"Charger current {charger_a} A < C10/10 ({batt_c10/10:.1f} A). Recharge may exceed downtime.")
    # Redundancy overload
    if cfg.get("post_failure_load_pct", 0) > 100:
        errors.append("Post-failure load exceeds continuous module rating; product-specific overload and duration verification required.")
    # Topology
    if cfg.get("transformer_based") is False and cfg.get("industrial") and cfg.get("load_type") == "inductive":
        warnings.append("Transformerless UPS for inductive industrial load: consider transformer-based.")
    # Temperature
    temp = cfg.get("ambient_temp_c", 25)
    if temp < 10:
        warnings.append(f"Low ambient {temp}°C: temperature correction must be verified from manufacturer data.")
    if temp > 35:
        warnings.append(f"High ambient {temp}°C: battery life reduced; verify ventilation.")
    # Pulse recommendation
    if cfg.get("industrial") and kva >= 300 and cfg.get("pulses", 6) < 18:
        warnings.append("Industrial ≥300 kVA: consider 18-pulse; verify THDi using manufacturer data.")
    return errors, warnings
