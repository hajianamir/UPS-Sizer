"""Battery model, Peukert law, IEEE 485 sizing, catalog loader."""
from __future__ import annotations
import json
import math
import warnings
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from .standards import AGING_FACTOR, DOD_LIMITS, temp_correction_factor, DEFAULT_DESIGN_MARGIN

@dataclass
class BatteryModel:
    model: str
    brand: str
    chemistry: str
    nominal_voltage: float  # V per block
    capacity_c10_ah: float
    capacity_c20_ah: float
    peukert_exponent: float = 1.15
    internal_resistance_mohm: float = 5.0
    length_mm: float = 330.0
    width_mm: float = 172.0
    height_mm: float = 212.0
    weight_kg: float = 25.0
    terminal: str = "M6"
    design_life_years: int = 10
    float_voltage_per_cell: float = 2.27
    equalize_voltage_per_cell: float = 2.35

    def to_dict(self):
        return {
            "model": self.model, "brand": self.brand, "chemistry": self.chemistry,
            "nominal_voltage": self.nominal_voltage,
            "capacity_c10_ah": self.capacity_c10_ah, "capacity_c20_ah": self.capacity_c20_ah,
            "peukert_exponent": self.peukert_exponent,
            "internal_resistance_mohm": self.internal_resistance_mohm,
            "length_mm": self.length_mm, "width_mm": self.width_mm, "height_mm": self.height_mm,
            "weight_kg": self.weight_kg, "terminal": self.terminal,
            "design_life_years": self.design_life_years,
            "float_voltage_per_cell": self.float_voltage_per_cell,
            "equalize_voltage_per_cell": self.equalize_voltage_per_cell,
        }

    @classmethod
    def from_dict(cls, d: dict):
        return cls(
            model=d["model"], brand=d.get("brand","Custom"), chemistry=d.get("chemistry","VRLA/AGM"),
            nominal_voltage=float(d.get("nominal_voltage",12)),
            capacity_c10_ah=float(d.get("capacity_c10_ah", d.get("capacity_ah", 100))),
            capacity_c20_ah=float(d.get("capacity_c20_ah", d.get("capacity_ah", 100))),
            peukert_exponent=float(d.get("peukert_exponent",1.15)),
            internal_resistance_mohm=float(d.get("internal_resistance_mohm",5.0)),
            length_mm=float(d.get("length_mm",330)), width_mm=float(d.get("width_mm",172)),
            height_mm=float(d.get("height_mm",212)), weight_kg=float(d.get("weight_kg",25)),
            terminal=d.get("terminal","M6"), design_life_years=int(d.get("design_life_years",10)),
            float_voltage_per_cell=float(d.get("float_voltage_per_cell",2.27)),
            equalize_voltage_per_cell=float(d.get("equalize_voltage_per_cell",2.35)),
        )

def peukert_effective_capacity(rated_ah: float, rated_hours: float, discharge_hours: float, exponent: float) -> float:
    """Approximate delivered Ah at a specified discharge duration.

    From I**k * t = (C/H)**k * H, not a manufacturer discharge
    guarantee. Assumes constant current, fixed temperature and cutoff.
    """
    if not all(math.isfinite(x) for x in (rated_ah, rated_hours, discharge_hours, exponent)):
        raise ValueError("Peukert inputs must be finite")
    if rated_ah <= 0 or rated_hours <= 0 or discharge_hours <= 0 or exponent < 1:
        raise ValueError("Capacity and times must be positive and Peukert exponent >= 1")
    return rated_ah * (discharge_hours / rated_hours) ** ((exponent - 1) / exponent)

def ieee485_required_ah(
    load_w: float,
    autonomy_hours: float,
    string_voltage: float,
    chemistry: str,
    temp_c: float = 25.0,
    design_margin: float = DEFAULT_DESIGN_MARGIN,
    inverter_efficiency: float = 0.92,
    aging_factor: float = AGING_FACTOR,
    *, temperature_factor: float | None = None,
) -> dict:
    """Preliminary energy estimate; NOT full IEEE 485 or a runtime guarantee.

    The caller must supply a manufacturer-approved chemistry- and
    temperature-specific factor; placeholder factors are never applied.
    """
    if chemistry not in DOD_LIMITS:
        raise ValueError("Unknown chemistry; provide a supported, reviewed chemistry")
    if temperature_factor is None:
        raise ValueError("A verified manufacturer temperature factor is required")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (load_w, autonomy_hours, string_voltage, design_margin, inverter_efficiency, aging_factor, temperature_factor)):
        raise ValueError("Sizing inputs and factors must be finite and positive")
    if inverter_efficiency > 1:
        raise ValueError("Inverter efficiency must not exceed 1")
    if not math.isfinite(temp_c):
        raise ValueError("Temperature must be finite")
    dod = DOD_LIMITS[chemistry]
    k_temp = temperature_factor
    energy_wh = load_w * autonomy_hours
    required_ah = (energy_wh * aging_factor * k_temp * design_margin) / (string_voltage * dod * inverter_efficiency)
    return {
        "required_ah": required_ah,
        "dod": dod,
        "k_temp": k_temp,
        "k_aging": aging_factor,
        "design_margin": design_margin,
        "energy_wh": energy_wh,
        "string_voltage": string_voltage,
        "autonomy_hours": autonomy_hours,
        "load_w": load_w,
        "warning": "Preliminary energy estimate; does not verify discharge-rate capability or runtime.",
    }

def ieee485_section_sizing(
    sections: list[dict],
    capacity_factors: dict[float, float],
    *,
    temperature_factor: float,
    design_margin: float = 1.10,
    aging_factor: float = 1.25,
) -> dict:
    """Calculate governing duty-cycle section using supplied Kt factors.

    Each section has current_a and duration_h. Kt values, in hours, are
    nominal rated capacity (Ah) divided by discharge current (A), for the
    selected cell type and end voltage. Each cumulative duration needed by
    the calculation must have a factor supplied; there is no extrapolation
    or implicit interpolation. Factors and temperature correction must come
    from appropriate manufacturer data. This is a sizing calculation, not
    a substitute for verifying the complete standard and installation.
    """
    def positive(value, name):
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
        return float(value)

    positive(temperature_factor, "temperature_factor")
    positive(design_margin, "design_margin")
    positive(aging_factor, "aging_factor")
    if not sections or not capacity_factors:
        raise ValueError("Duty cycle and manufacturer capacity factors are required")
    points = [(positive(t, "factor duration"), positive(k, "capacity factor"))
              for t, k in capacity_factors.items()]
    currents, durations = [], []
    for section in sections:
        current = section["current_a"]
        if not isinstance(current, (int, float)) or not math.isfinite(current) or current < 0:
            raise ValueError("current_a must be finite and nonnegative")
        currents.append(float(current))
        durations.append(positive(section["duration_h"], "duration_h"))

    results = []
    for end in range(len(sections)):
        contributions = []
        for start in range(end + 1):
            duration = math.fsum(durations[start:end + 1])
            matches = [k for t, k in points if math.isclose(t, duration, rel_tol=1e-9, abs_tol=1e-9)]
            if len(matches) != 1:
                raise ValueError(f"Exactly one manufacturer Kt factor is required for {duration:g} h")
            change = currents[start] - (currents[start - 1] if start else 0.0)
            contributions.append({"period": start + 1, "duration_h": duration,
                                  "current_change_a": change, "kt_h": matches[0],
                                  "capacity_ah": change * matches[0]})
        results.append({"section": end + 1, "uncorrected_ah": math.fsum(c["capacity_ah"] for c in contributions),
                        "contributions": contributions})
    governing = max(results, key=lambda x: x["uncorrected_ah"])
    return {"required_ah": governing["uncorrected_ah"] * temperature_factor * design_margin * aging_factor,
            "uncorrected_ah": governing["uncorrected_ah"], "governing_section": governing["section"],
            "sections": results, "temperature_factor": temperature_factor,
            "design_margin": design_margin, "aging_factor": aging_factor}

def string_configuration(required_ah: float, block_ah: float, block_voltage: float, target_string_voltage: float) -> dict:
    """Compute series/parallel string config."""
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (required_ah, block_ah, block_voltage, target_string_voltage)):
        raise ValueError("Capacity and voltage must be finite and positive")
    n_series = max(1, math.ceil(target_string_voltage / block_voltage))
    actual_string_voltage = n_series * block_voltage
    # Parallel strings needed (accounting DOD already in required_ah, so compare directly)
    n_parallel = max(1, math.ceil(required_ah / block_ah))
    total_blocks = n_series * n_parallel
    total_ah_installed = n_parallel * block_ah
    return {
        "n_series": n_series,
        "n_parallel": n_parallel,
        "actual_string_voltage": actual_string_voltage,
        "total_blocks": total_blocks,
        "total_ah_installed": total_ah_installed,
        "target_string_voltage": target_string_voltage,
    }

def load_catalog(catalog_dir: Path | str) -> list[BatteryModel]:
    warnings.warn("Legacy catalog contains unverified placeholder values; do not use for engineering", UserWarning, stacklevel=2)
    catalog_dir = Path(catalog_dir)
    models = []
    for jf in sorted(catalog_dir.glob("*.json")):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            items = data if isinstance(data, list) else data.get("models", [])
            for item in items:
                models.append(BatteryModel.from_dict(item))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid catalog {jf}: {exc}") from exc
    return models

def filter_catalog(models: list[BatteryModel], brand: str = "All", chemistry: str = "All",
                   min_ah: float = 0, max_ah: float = 1e9, voltage: float | None = None) -> list[BatteryModel]:
    out = []
    for m in models:
        if brand != "All" and m.brand != brand:
            continue
        if chemistry != "All" and m.chemistry != chemistry:
            continue
        if not (min_ah <= m.capacity_c10_ah <= max_ah):
            continue
        if voltage is not None and abs(m.nominal_voltage - voltage) > 0.1:
            continue
        out.append(m)
    return out

def import_custom_catalog(path: Path | str) -> list[BatteryModel]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("models", [])
        return [BatteryModel.from_dict(x) for x in items]
    elif p.suffix.lower() == ".csv":
        import csv
        models = []
        with open(p, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # normalize keys
                models.append(BatteryModel.from_dict(row))
        return models
    else:
        raise ValueError("Only .json or .csv supported")
