"""IEEE 485-2020 / IEC 62040 constants, DOD limits, temperature tables."""
from __future__ import annotations

# Aging factor (end-of-life capacity) per IEEE 485
AGING_FACTOR = 1.25

# Design margin default
DEFAULT_DESIGN_MARGIN = 1.10

# DOD limits by chemistry
DOD_LIMITS = {
    "VRLA/AGM": 0.80,
    "GEL": 0.80,
    "Li-ion (LiFePO4)": 0.90,
    "Ni-Cd": 0.80,
    "Flooded Lead-Acid": 0.75,
}

# UNVERIFIED placeholder temperature correction factors — not a standards table
# Key: ambient temp C -> factor to multiply required capacity
IEEE485_TEMP_TABLE = {
    0: 1.40,
    5: 1.30,
    10: 1.22,
    15: 1.14,
    20: 1.07,
    25: 1.00,
    30: 0.96,
    35: 0.93,
    40: 0.90,
}

def temp_correction_factor(temp_c: float) -> float:
    """Interpolate unverified placeholder factors; not for engineering use."""
    keys = sorted(IEEE485_TEMP_TABLE.keys())
    if temp_c <= keys[0]:
        return IEEE485_TEMP_TABLE[keys[0]]
    if temp_c >= keys[-1]:
        return IEEE485_TEMP_TABLE[keys[-1]]
    for i in range(len(keys) - 1):
        lo, hi = keys[i], keys[i + 1]
        if lo <= temp_c <= hi:
            f_lo, f_hi = IEEE485_TEMP_TABLE[lo], IEEE485_TEMP_TABLE[hi]
            frac = (temp_c - lo) / (hi - lo)
            return f_lo + frac * (f_hi - f_lo)
    return 1.0

# Float / equalize voltages per cell (V)
FLOAT_VOLTAGE_PER_CELL = {
    "VRLA/AGM": 2.27,
    "GEL": 2.25,
    "Li-ion (LiFePO4)": 3.30,  # per cell nominal ~3.2, float equiv
    "Ni-Cd": 1.40,
    "Flooded Lead-Acid": 2.25,
}
EQUALIZE_VOLTAGE_PER_CELL = {
    "VRLA/AGM": 2.35,
    "GEL": 2.35,
    "Li-ion (LiFePO4)": 3.60,
    "Ni-Cd": 1.55,
    "Flooded Lead-Acid": 2.40,
}

# Inverter DC window defaults (V)
DEFAULT_DC_WINDOW = (180.0, 480.0)

# Pulse rectifier THDi / PF (typical)
PULSE_CHARACTERISTICS = {
    6: {"thdi_pct": 30.0, "pf": 0.95, "label": "6-pulse"},
    12: {"thdi_pct": 10.0, "pf": 0.97, "label": "12-pulse"},
    18: {"thdi_pct": 5.0, "pf": 0.99, "label": "18-pulse"},
}

# Efficiency models: (topology, industrial) -> (base_eff, curve params)
# Efficiency vs load fraction: eff = base - k*(load-0.4)^2 approx
def efficiency_at_load(load_frac: float, transformer_based: bool, industrial: bool) -> float:
    """Return UPS efficiency (0-1) at given load fraction 0..1.2."""
    if transformer_based:
        base = 0.90 if industrial else 0.91
    else:
        base = 0.95 if not industrial else 0.93
    # Sweet spot 30-50%
    penalty = 0.06 * ((load_frac - 0.40) ** 2) * 4  # parabolic
    eff = base - penalty
    # Low load penalty
    if load_frac < 0.2:
        eff -= (0.2 - load_frac) * 0.15
    return max(0.70, min(0.97, eff))

def dc_bus_voltage(ac_line_voltage: float, phases: int) -> float:
    """Estimate DC bus voltage from AC line voltage."""
    if phases == 3:
        return ac_line_voltage * 1.35  # 400V -> 540V
    else:
        return ac_line_voltage * 1.41  # 230V -> ~325V

def recommended_string_voltage(dc_bus: float) -> float:
    """Suggest battery string voltage ~ 0.85 * DC bus."""
    return round(dc_bus * 0.85 / 12.0) * 12.0  # round to 12V blocks
