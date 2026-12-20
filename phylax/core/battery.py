"""Battery data model, Peukert approximation, catalog and IEEE 485 helpers."""
from __future__ import annotations

import csv
import json
import math
import warnings
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .standards import AGING_FACTOR, DOD_LIMITS, DEFAULT_DESIGN_MARGIN


class PowerRow(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    runtime_minutes: float = Field(gt=0)
    end_voltage_per_cell: float = Field(gt=0)
    watts_per_block: float = Field(gt=0)


class CurrentRow(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    runtime_minutes: float = Field(gt=0)
    end_voltage_per_cell: float = Field(gt=0)
    current_a: float = Field(gt=0)


class BatteryModel(BaseModel):
    """A traceable monobloc/cell record.

    Capacity fields are optional because some high-rate UPS products publish
    watts/cell but not a C10 rating.  Missing values are never invented.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, validate_assignment=True)

    model: str = Field(min_length=1)
    brand: str = Field(min_length=1)
    chemistry: str
    nominal_voltage: float = Field(gt=0)
    capacity_c8_ah: float | None = Field(default=None, gt=0)
    capacity_c10_ah: float | None = Field(default=None, gt=0)
    capacity_c20_ah: float | None = Field(default=None, gt=0)
    peukert_exponent: float = Field(default=1.15, ge=1.0, le=2.0)
    internal_resistance_mohm: float | None = Field(default=None, ge=0)
    length_mm: float | None = Field(default=None, gt=0)
    width_mm: float | None = Field(default=None, gt=0)
    height_mm: float | None = Field(default=None, gt=0)
    weight_kg: float | None = Field(default=None, gt=0)
    terminal: str = "Not specified"
    design_life_years: int | None = Field(default=None, gt=0)
    float_voltage_per_cell: float = Field(default=2.27, gt=0)
    equalize_voltage_per_cell: float = Field(default=2.35, gt=0)
    cells_per_block: int = Field(default=6, gt=0)
    reference_temperature_c: float = 25.0
    max_charge_current_a: float | None = Field(default=None, gt=0)
    short_circuit_current_a: float | None = Field(default=None, gt=0)
    source_url: str = ""
    source_revision: str = "Not stated"
    data_status: str = "user-imported"
    notes: str = ""
    constant_power_rows: list[PowerRow] = Field(default_factory=list)
    discharge_current_rows: list[CurrentRow] = Field(default_factory=list)

    @field_validator("model", "brand", "chemistry", "terminal", "source_revision", "data_status", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("chemistry")
    @classmethod
    def supported_chemistry(cls, value: str) -> str:
        if value not in DOD_LIMITS:
            raise ValueError(f"Unsupported chemistry {value!r}; choose one of {', '.join(DOD_LIMITS)}")
        return value

    @model_validator(mode="after")
    def validate_record(self) -> "BatteryModel":
        if not self.model or not self.brand:
            raise ValueError("Model and brand must not be blank")
        if self.capacity_c8_ah is None and self.capacity_c10_ah is None and self.capacity_c20_ah is None:
            raise ValueError("At least one C8, C10 or C20 capacity is required")
        if self.equalize_voltage_per_cell < self.float_voltage_per_cell:
            raise ValueError("Equalize voltage must not be below float voltage")
        power_keys = [(r.runtime_minutes, r.end_voltage_per_cell) for r in self.constant_power_rows]
        current_keys = [(r.runtime_minutes, r.end_voltage_per_cell) for r in self.discharge_current_rows]
        if len(power_keys) != len(set(power_keys)) or len(current_keys) != len(set(current_keys)):
            raise ValueError("Duplicate discharge-table runtime/cutoff rows")
        for rows, value_name, table_name in (
            (self.constant_power_rows, "watts_per_block", "constant-power"),
            (self.discharge_current_rows, "current_a", "constant-current"),
        ):
            by_cutoff: dict[float, list[Any]] = {}
            for row in rows:
                by_cutoff.setdefault(row.end_voltage_per_cell, []).append(row)
            for cutoff, points in by_cutoff.items():
                points.sort(key=lambda row: row.runtime_minutes)
                if any(getattr(later, value_name) > getattr(earlier, value_name)
                       for earlier, later in zip(points, points[1:])):
                    raise ValueError(
                        f"{table_name} discharge capability must not increase with runtime "
                        f"at the same {cutoff:g} V/cell cutoff"
                    )
        return self

    @property
    def rated_ah(self) -> float:
        for value in (self.capacity_c10_ah, self.capacity_c20_ah, self.capacity_c8_ah):
            if value is not None:
                return float(value)
        raise ValueError("Battery has no capacity rating")

    @property
    def rated_hours(self) -> float:
        if self.capacity_c10_ah is not None:
            return 10.0
        if self.capacity_c20_ah is not None:
            return 20.0
        return 8.0

    @property
    def display_name(self) -> str:
        return f"{self.brand} — {self.model}"

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BatteryModel":
        if not isinstance(data, dict):
            raise ValueError("Battery record must be an object")
        aliases = {
            "capacity_ah": "capacity_c20_ah", "voltage": "nominal_voltage",
            "nominal_voltage_v": "nominal_voltage", "name": "model",
        }
        normalized = dict(data)
        for old, new in aliases.items():
            if old in normalized and new not in normalized:
                normalized[new] = normalized.pop(old)
        return cls.model_validate(normalized)


def peukert_effective_capacity(rated_ah: float, rated_hours: float, discharge_hours: float, exponent: float) -> float:
    """Delivered Ah at a constant-current duration (approximation only)."""
    values = (rated_ah, rated_hours, discharge_hours, exponent)
    if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) for x in values):
        raise ValueError("Peukert inputs must be finite numbers")
    if rated_ah <= 0 or rated_hours <= 0 or discharge_hours <= 0 or exponent < 1:
        raise ValueError("Capacity and times must be positive and Peukert exponent >= 1")
    try:
        capacity = rated_ah * (discharge_hours / rated_hours) ** ((exponent - 1) / exponent)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("Peukert capacity result exceeds the finite numeric range") from exc
    if not math.isfinite(capacity) or capacity <= 0:
        raise ValueError("Peukert capacity result exceeds the finite numeric range")
    return capacity


def peukert_runtime_hours(rated_ah: float, rated_hours: float, current_a: float, exponent: float) -> float:
    values = (rated_ah, rated_hours, current_a, exponent)
    if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) for x in values):
        raise ValueError("Peukert runtime inputs must be finite numbers")
    if rated_ah <= 0 or rated_hours <= 0 or current_a <= 0 or exponent < 1:
        raise ValueError("Peukert runtime capacities and current must be positive; exponent must be >= 1")
    try:
        runtime = rated_hours * (rated_ah / (current_a * rated_hours)) ** exponent
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("Peukert runtime result exceeds the finite numeric range") from exc
    if not math.isfinite(runtime) or runtime <= 0:
        raise ValueError("Peukert runtime result exceeds the finite numeric range")
    return runtime


def estimate_peukert_exponent(capacity_1: float, hours_1: float, capacity_2: float, hours_2: float) -> float:
    values = (capacity_1, hours_1, capacity_2, hours_2)
    if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x <= 0
           for x in values) or math.isclose(hours_1, hours_2):
        raise ValueError("Two distinct finite positive capacity/time points are required")
    current_1, current_2 = capacity_1 / hours_1, capacity_2 / hours_2
    if not math.isfinite(current_1) or not math.isfinite(current_2) or current_1 <= 0 or current_2 <= 0:
        raise ValueError("Discharge currents must be finite and positive")
    if math.isclose(current_1, current_2):
        raise ValueError("Discharge currents must differ")
    exponent = math.log(hours_1 / hours_2) / math.log(current_2 / current_1)
    if not math.isfinite(exponent) or exponent < 1:
        raise ValueError("Capacity/time points imply an invalid Peukert exponent below 1")
    return exponent


def ieee485_required_ah(
    load_w: float, autonomy_hours: float, string_voltage: float, chemistry: str,
    temp_c: float = 25.0, design_margin: float = DEFAULT_DESIGN_MARGIN,
    inverter_efficiency: float = 0.92, aging_factor: float = AGING_FACTOR,
    *, temperature_factor: float | None = None,
) -> dict:
    """Linear energy cross-check; temperature_factor is a required-Ah multiplier >=1.

    Convert a manufacturer remaining-capacity fraction below one to its
    reciprocal before calling; discharge-rate capability is checked separately.
    """
    if chemistry not in DOD_LIMITS:
        raise ValueError("Unknown chemistry; provide a supported, reviewed chemistry")
    if temperature_factor is None:
        raise ValueError("A verified manufacturer temperature factor is required")
    positive = (load_w, autonomy_hours, string_voltage, design_margin, inverter_efficiency, aging_factor, temperature_factor)
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0 for x in positive):
        raise ValueError("Sizing inputs and factors must be finite and positive")
    if inverter_efficiency > 1:
        raise ValueError("Inverter efficiency must not exceed 1")
    if temperature_factor < 1:
        raise ValueError("temperature_factor must be a required-Ah multiplier >= 1; invert any remaining-capacity fraction first")
    if not math.isfinite(temp_c):
        raise ValueError("Temperature must be finite")
    dod = DOD_LIMITS[chemistry]
    energy_wh = load_w * autonomy_hours
    required_ah = energy_wh * aging_factor * temperature_factor * design_margin / (string_voltage * dod * inverter_efficiency)
    return {
        "required_ah": required_ah, "dod": dod, "k_temp": temperature_factor,
        "k_aging": aging_factor, "design_margin": design_margin, "energy_wh": energy_wh,
        "string_voltage": string_voltage, "autonomy_hours": autonomy_hours,
        "load_w": load_w,
        "warning": "Preliminary energy estimate; does not verify discharge-rate capability or installed runtime.",
    }


def ieee485_section_sizing(
    sections: list[dict], capacity_factors: dict[float, float], *,
    temperature_factor: float, design_margin: float = 1.10, aging_factor: float = 1.25,
) -> dict:
    """IEEE 485 section method with explicit manufacturer Kt factors.

    ``temperature_factor`` is a required-Ah multiplier >=1; convert any
    manufacturer remaining-capacity fraction below one to its reciprocal.
    """
    def positive(value: Any, name: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
        return float(value)

    positive(temperature_factor, "temperature_factor")
    if temperature_factor < 1:
        raise ValueError("temperature_factor must be a required-Ah multiplier >= 1; invert any remaining-capacity fraction first")
    positive(design_margin, "design_margin")
    positive(aging_factor, "aging_factor")
    if not sections or not capacity_factors:
        raise ValueError("Duty cycle and manufacturer capacity factors are required")
    points = sorted(
        (positive(t, "factor duration"), positive(k, "capacity factor"))
        for t, k in capacity_factors.items()
    )
    if any(later_k < earlier_k for (_, earlier_k), (_, later_k) in zip(points, points[1:])):
        raise ValueError("manufacturer Kt factors must be nondecreasing with duration")
    currents, durations = [], []
    for section in sections:
        current = section["current_a"]
        if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(current) or current < 0:
            raise ValueError("current_a must be finite and nonnegative")
        currents.append(float(current))
        durations.append(positive(section["duration_h"], "duration_h"))
    results = []
    for end in range(len(sections)):
        contributions = []
        for start in range(end + 1):
            duration = math.fsum(durations[start:end + 1])
            matches = [k for t, k in points
                       if math.isclose(t, duration, rel_tol=1e-9, abs_tol=1e-9)
                       and t >= duration]
            if len(matches) != 1:
                raise ValueError(f"Exactly one manufacturer Kt factor is required for {duration:g} h")
            change = currents[start] - (currents[start - 1] if start else 0.0)
            contributions.append({"period": start + 1, "duration_h": duration, "current_change_a": change,
                                  "kt_h": matches[0], "capacity_ah": change * matches[0]})
        results.append({"section": end + 1, "uncorrected_ah": math.fsum(c["capacity_ah"] for c in contributions),
                        "contributions": contributions})
    governing = max(results, key=lambda x: x["uncorrected_ah"])
    return {"required_ah": governing["uncorrected_ah"] * temperature_factor * design_margin * aging_factor,
            "uncorrected_ah": governing["uncorrected_ah"], "governing_section": governing["section"],
            "sections": results, "temperature_factor": temperature_factor,
            "design_margin": design_margin, "aging_factor": aging_factor}


def string_configuration(required_ah: float, block_ah: float, block_voltage: float, target_string_voltage: float) -> dict:
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (required_ah, block_ah, block_voltage, target_string_voltage)):
        raise ValueError("Capacity and voltage must be finite and positive")
    n_series = max(1, math.ceil(target_string_voltage / block_voltage))
    n_parallel = max(1, math.ceil(required_ah / block_ah))
    actual_string_voltage = n_series * block_voltage
    installed_ah = n_parallel * block_ah
    return {
        "n_series": n_series, "n_parallel": n_parallel, "actual_string_voltage": actual_string_voltage,
        "total_blocks": n_series * n_parallel, "total_ah_installed": installed_ah,
        "installed_capacity_margin_pct": (installed_ah / required_ah - 1) * 100,
        "target_string_voltage": target_string_voltage,
    }


def catalog_directory() -> Path:
    return Path(__file__).resolve().parent.parent / "catalogs"


def load_catalog(catalog_dir: Path | str | None = None) -> list[BatteryModel]:
    directory = Path(catalog_dir) if catalog_dir else catalog_directory()
    models: list[BatteryModel] = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            records = data if isinstance(data, list) else data.get("models", data.get("records", []))
            if not isinstance(records, list):
                raise ValueError("catalog must contain a list of models")
            for record in records:
                models.append(BatteryModel.from_dict(record))
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError(f"Invalid catalog {path.name}: {exc}") from exc
    if not models:
        raise ValueError(f"No battery models found in {directory}")
    return models


def filter_catalog(models: list[BatteryModel], brand: str = "All", chemistry: str = "All",
                   min_ah: float = 0, max_ah: float = 1e9, voltage: float | None = None) -> list[BatteryModel]:
    if min_ah < 0 or max_ah < min_ah:
        raise ValueError("Invalid Ah filter range")
    return [m for m in models
            if (brand == "All" or m.brand == brand)
            and (chemistry == "All" or m.chemistry == chemistry)
            and min_ah <= m.rated_ah <= max_ah
            and (voltage is None or math.isclose(m.nominal_voltage, voltage, abs_tol=0.1))]


def import_custom_catalog(path: Path | str) -> list[BatteryModel]:
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        records = data if isinstance(data, list) else data.get("models", [])
        return [BatteryModel.from_dict(row) for row in records]
    if file_path.suffix.lower() == ".csv":
        models = []
        with file_path.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                cleaned = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
                models.append(BatteryModel.from_dict(cleaned))
        return models
    raise ValueError("Only .json or .csv catalog files are supported")
