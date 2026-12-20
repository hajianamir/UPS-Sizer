"""Reference constants and transparent screening assumptions.

The application is an engineering screening aid, not a substitute for the full
standards, manufacturer sizing software, installation rules or a qualified
engineer.  IEEE 485 applies to vented lead-acid stationary batteries.  Its
published temperature table is NOT a universal VRLA table; VRLA values below
are a clearly identified Panasonic screening basis and can be overridden.
"""
from __future__ import annotations

import math

AGING_FACTOR = 1.25
DEFAULT_DESIGN_MARGIN = 1.10

DOD_LIMITS = {
    "VRLA/AGM": 0.80,
    "GEL": 0.80,
    "Li-ion (LiFePO4)": 0.90,
    "Ni-Cd": 0.80,
    "Flooded Lead-Acid": 0.75,
}

# IEEE 485-2020 Table 1 as transcribed in UFC 3-520-01, Table E-1.
# Basis: vented lead-acid cells, nominal 1.215 specific gravity.  Values above
# 25 C are retained for reference but sizing takes no capacity credit.
IEEE485_VENTED_TEMP_TABLE = {
    -3.9: 1.520, -1.1: 1.430, 1.7: 1.350, 4.4: 1.300, 7.2: 1.250,
    10.0: 1.190, 12.8: 1.150, 15.6: 1.110, 18.3: 1.080, 18.9: 1.072,
    19.4: 1.064, 20.0: 1.056, 20.6: 1.048, 21.1: 1.040, 21.7: 1.034,
    22.2: 1.029, 22.8: 1.023, 23.4: 1.017, 23.9: 1.011, 24.5: 1.006,
    25.0: 1.000, 25.6: 0.994, 26.1: 0.987, 26.7: 0.980, 27.2: 0.976,
    27.8: 0.972, 28.3: 0.968, 28.9: 0.964, 29.4: 0.960, 30.0: 0.956,
    30.6: 0.952, 31.1: 0.948, 31.6: 0.944, 32.2: 0.940, 35.0: 0.930,
    37.8: 0.910, 40.6: 0.890, 43.3: 0.880, 46.1: 0.870, 48.9: 0.860,
    51.7: 0.850,
}

# Panasonic LC-P / LC-X datasheets publish remaining 20 h capacity at -15 C
# (65%), 0 C (85%), 25 C (100%) and 40 C (102%).  This is a screening basis,
# not a generic VRLA standard table.  No credit is taken above 25 C.
# NOTE: these factors are remaining-capacity reciprocals, while the IEEE 485
# flooded table above holds duty-cycle capacity factors.  Both are applied as
# capacity multipliers in the same slot, which is conservative for screening
# but mixes two quantity definitions; interpolation between the sparse VRLA
# anchors (notably 5-20 C) must be verified against the manufacturer curve.
VRLA_SCREENING_TEMP_TABLE = {-15.0: 1.538, 0.0: 1.176, 25.0: 1.000, 40.0: 1.000}

# Backwards-compatible name used by older callers.
IEEE485_TEMP_TABLE = IEEE485_VENTED_TEMP_TABLE


def _interpolate(table: dict[float, float], temp_c: float) -> float:
    keys = sorted(table)
    if temp_c < keys[0] or temp_c > keys[-1]:
        raise ValueError(f"Temperature {temp_c:g} C is outside the reference table ({keys[0]:g} to {keys[-1]:g} C); supply a manufacturer factor")
    for lo, hi in zip(keys, keys[1:]):
        if lo <= temp_c <= hi:
            if hi == lo:
                return table[lo]
            fraction = (temp_c - lo) / (hi - lo)
            return table[lo] + fraction * (table[hi] - table[lo])
    return table[keys[-1]]


def temp_correction_factor(temp_c: float, chemistry: str = "Flooded Lead-Acid") -> float:
    """Return a conservative capacity multiplier for the selected chemistry.

    Flooded lead-acid uses IEEE 485 Table 1.  VRLA/GEL use the documented
    Panasonic screening basis.  Lithium and Ni-Cd have no generic factor here;
    1.0 is returned and the caller must show a manufacturer-factor warning.
    No capacity credit is taken above 25 C.
    """
    if isinstance(temp_c, bool) or not isinstance(temp_c, (int, float)) or not math.isfinite(temp_c):
        raise ValueError("Temperature must be finite")
    if chemistry in ("VRLA/AGM", "GEL"):
        value = _interpolate(VRLA_SCREENING_TEMP_TABLE, temp_c)
        basis = "Panasonic LC-P/LC-X remaining-capacity screening basis; verify chosen manufacturer"
    elif chemistry == "Flooded Lead-Acid":
        value = _interpolate(IEEE485_VENTED_TEMP_TABLE, temp_c)
        basis = "IEEE 485-2020 Table 1, vented lead-acid 1.215 SG"
    elif chemistry in DOD_LIMITS:
        value = 1.0
        basis = "No generic temperature table; manufacturer correction required"
    else:
        raise ValueError(f"Unknown chemistry: {chemistry}")
    return max(1.0, value) if value != 1.0 else value


LEAD_ACID_CHEMISTRIES = ("VRLA/AGM", "GEL", "Flooded Lead-Acid")


def temperature_assessment(temp_c: float, chemistry: str, override: float | None = None) -> dict:
    if override is not None:
        if isinstance(override, bool) or not isinstance(override, (int, float)) or not math.isfinite(override) or override <= 0:
            raise ValueError("Temperature factor override must be finite and positive")
        entered_factor = float(override)
        # Values below unity are interpreted as remaining-capacity fractions;
        # convert them to a required-Ah multiplier instead of applying a
        # capacity credit. Values >= 1 are already correction multipliers.
        try:
            factor = 1.0 / entered_factor if entered_factor < 1.0 else entered_factor
        except OverflowError as exc:
            raise ValueError("Temperature factor correction exceeds the finite numeric range") from exc
        if not math.isfinite(factor):
            raise ValueError("Temperature factor correction exceeds the finite numeric range")
        heat_warning = None
        if temp_c >= 30 and chemistry in LEAD_ACID_CHEMISTRIES:
            heat_warning = (f"Battery ambient {temp_c:g} C is at or above 30 C: lead-acid life roughly halves per +10 K; a "
                            "capacity-factor override does not waive accelerated aging, cooling, ventilation or manufacturer high-temperature limits.")
        warning = "User factor applicability and definition must be verified against the selected battery datasheet."
        basis = "User-supplied manufacturer required-Ah multiplier"
        if entered_factor < 1.0:
            warning += (f" Entered {entered_factor:g} as a remaining-capacity fraction; applied reciprocal "
                        f"{factor:g} to required Ah so the override cannot grant an unsupported capacity credit.")
            basis = "User-supplied manufacturer remaining-capacity fraction; inverted for required-Ah correction"
        return {"factor": factor, "entered_factor": entered_factor, "basis": basis, "override": True,
                "warning": warning, "heat_warning": heat_warning}
    factor = temp_correction_factor(temp_c, chemistry)
    if chemistry in ("Li-ion (LiFePO4)", "Ni-Cd"):
        warning = "No generic temperature correction is bundled for this chemistry; obtain manufacturer low-temperature discharge and BMS data."
        basis = "Unity placeholder — manufacturer data required"
    elif chemistry in ("VRLA/AGM", "GEL"):
        warning = ("VRLA screening factor uses Panasonic LC-P/LC-X data with linear interpolation between the "
                   "-15/0/25 C published anchors; verify the selected manufacturer's temperature curve, especially the 5-20 C band.")
        basis = "Panasonic LC-P/LC-X screening basis"
    else:
        warning = "IEEE 485 Table 1 applies to vented lead-acid 1.215 SG; confirm electrolyte temperature and specific gravity."
        basis = "IEEE 485-2020 Table 1"
    heat_warning = None
    if temp_c >= 30 and chemistry in LEAD_ACID_CHEMISTRIES:
        heat_warning = (f"Battery ambient {temp_c:g} C is at or above 30 C: lead-acid life roughly halves per +10 K and no "
                        "capacity credit is taken above 25 C; verify cooling, ventilation and the manufacturer high-temperature ratings.")
    return {"factor": factor, "basis": basis, "override": False, "warning": warning, "heat_warning": heat_warning}


FLOAT_VOLTAGE_PER_CELL = {
    "VRLA/AGM": 2.27, "GEL": 2.25, "Li-ion (LiFePO4)": 3.30,
    "Ni-Cd": 1.40, "Flooded Lead-Acid": 2.25,
}
EQUALIZE_VOLTAGE_PER_CELL = {
    "VRLA/AGM": 2.35, "GEL": 2.35, "Li-ion (LiFePO4)": 3.60,
    "Ni-Cd": 1.55, "Flooded Lead-Acid": 2.40,
}
END_VOLTAGE_PER_CELL = {
    "VRLA/AGM": 1.67, "GEL": 1.70, "Li-ion (LiFePO4)": 2.50,
    "Ni-Cd": 1.00, "Flooded Lead-Acid": 1.75,
}
DEFAULT_DC_WINDOW = (180.0, 480.0)

PULSE_CHARACTERISTICS = {
    6: {"thdi_pct": 35.0, "thdi_min_pct": 30.0, "thdi_max_pct": 40.0, "pf": 0.80, "label": "6-pulse"},
    12: {"thdi_pct": 12.0, "thdi_min_pct": 8.0, "thdi_max_pct": 14.0, "pf": 0.90, "label": "12-pulse"},
    18: {"thdi_pct": 4.5, "thdi_min_pct": 2.5, "thdi_max_pct": 5.5, "pf": 0.95, "label": "18-pulse"},
}


def efficiency_at_load(load_frac: float, transformer_based: bool, industrial: bool) -> float:
    """Illustrative efficiency model; never a product rating."""
    if isinstance(load_frac, bool) or not isinstance(load_frac, (int, float)) or not math.isfinite(load_frac) or load_frac < 0:
        raise ValueError("Load fraction must be finite and nonnegative")
    base = (0.90 if industrial else 0.91) if transformer_based else (0.93 if industrial else 0.95)
    penalty = 0.24 * ((load_frac - 0.40) ** 2)
    eff = base - penalty
    if load_frac < 0.2:
        eff -= (0.2 - load_frac) * 0.15
    return max(0.70, min(0.97, eff))


def dc_bus_voltage(ac_line_voltage: float, phases: int) -> float:
    """Approximate rectifier DC bus (mean values); product topology must be confirmed."""
    if phases not in (1, 3) or not math.isfinite(ac_line_voltage) or ac_line_voltage <= 0:
        raise ValueError("Invalid AC voltage or phase count")
    # 3-phase 6-pulse mean 3*sqrt(2)/pi = 1.3505; single-phase full-bridge
    # mean 2*sqrt(2)/pi = 0.9003 (F-7: never the sqrt(2) peak).
    return ac_line_voltage * (1.35 if phases == 3 else 0.9003)


def recommended_string_voltage(dc_bus: float, block_voltage: float = 12.0) -> float:
    if dc_bus <= 0 or block_voltage <= 0:
        raise ValueError("Voltages must be positive")
    return max(block_voltage, round(dc_bus * 0.85 / block_voltage) * block_voltage)
