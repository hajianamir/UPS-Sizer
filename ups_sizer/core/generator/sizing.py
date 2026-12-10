"""Diesel generator sizing screen per ISO 8528 / NEC / NFPA 110 methods.

Method (documented screening, not a manufacturer selection)::

    running kVA -> diversity -> + largest motor starting kVA
    -> future margin -> altitude/temperature derating -> standard rating

Motor starting kVA uses the locked-rotor multiple (default 6x FLC)::

    S_start = multiple x sqrt(3) x V x FLC / 1000   (three-phase)
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .fuel import estimate_fuel
from .transient import estimate_voltage_dip

CATALOG_PATH = Path(__file__).resolve().parent.parent.parent / "catalogs" / "screening" / "generators.json"


def load_generator_catalog(path: Path | str = CATALOG_PATH) -> dict[str, Any]:
    """Load standard ratings, application classes and fuel screening defaults."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


class GeneratorInput(BaseModel):
    """Validated inputs for the generator sizing screen."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    project_name: str = "Untitled generator project"
    load_kw: float | None = Field(default=None, gt=0, le=100000)
    load_kva: float | None = Field(default=None, gt=0, le=100000)
    power_factor: float = Field(default=0.8, gt=0, le=1)
    load_type: Literal["resistive", "inductive", "mixed", "non-linear"] = "mixed"
    diversity_factor: float = Field(default=1.0, gt=0, le=1)
    motor_mode: Literal["none", "flc", "kva"] = "none"
    motor_flc_a: float | None = Field(default=None, gt=0, le=100000)
    motor_voltage_v: float = Field(default=400, gt=0, le=20000)
    motor_phases: Literal[1, 3] = 3
    motor_starting_kva: float | None = Field(default=None, gt=0, le=100000)
    starting_multiple: float = Field(default=6.0, gt=0, le=20)
    application_class: Literal["NEC700", "NEC701", "NEC702", "PRP", "COP"] = "NEC702"
    altitude_m: float = Field(default=0, ge=0, le=6000)
    ambient_c: float = Field(default=40, ge=-50, le=70)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    altitude_derate_pct_per_1000ft: float = Field(default=3.5, ge=0, le=10)
    temp_derate_pct_per_c_above_40: float = Field(default=2.0, ge=0, le=5)
    fuel_type: Literal["diesel", "natural-gas", "lpg", "dual-fuel"] = "diesel"
    future_margin_pct: float = Field(default=15, ge=0, le=100)
    standard_ratings_kva: list[float] = Field(default_factory=lambda: [20, 30, 50, 100, 150, 200, 250, 300, 400, 500, 750, 1000])
    subtransient_reactance_pu: float = Field(default=0.15, gt=0, le=1)
    dip_limit_pct: float | None = Field(default=None, gt=0, le=100)
    step_load_limit_pct: float = Field(default=50, gt=0, le=100)
    operating_hours_per_day: float = Field(default=24, gt=0, le=24)
    operating_days_per_year: float = Field(default=365, gt=0, le=366)
    sfc_override_g_per_kwh: float | None = Field(default=None, gt=0, le=1000)

    @model_validator(mode="after")
    def validate_inputs(self) -> "GeneratorInput":
        if self.load_kw is None and self.load_kva is None:
            raise ValueError("Enter the running load in kW or kVA")
        if self.motor_mode == "flc" and self.motor_flc_a is None:
            raise ValueError("Motor full-load current is required in FLC mode")
        if self.motor_mode == "kva" and self.motor_starting_kva is None:
            raise ValueError("Motor starting kVA is required in starting-kVA mode")
        if not self.standard_ratings_kva or any(r <= 0 for r in self.standard_ratings_kva):
            raise ValueError("Standard ratings must be a non-empty list of positive values")
        return self


def _starting_kva(cfg: GeneratorInput) -> tuple[float, str]:
    if cfg.motor_mode == "none":
        return 0.0, "No motor starting transient entered"
    if cfg.motor_mode == "kva":
        value = float(cfg.motor_starting_kva or 0.0)
        return value, f"User-entered starting kVA {value:g}"
    flc = float(cfg.motor_flc_a or 0.0)
    factor = math.sqrt(3.0) if cfg.motor_phases == 3 else 1.0
    value = cfg.starting_multiple * factor * cfg.motor_voltage_v * flc / 1000.0
    basis = (f"{cfg.starting_multiple:g}x locked-rotor multiple x "
             f"{'sqrt(3) x ' if cfg.motor_phases == 3 else ''}{cfg.motor_voltage_v:g} V x {flc:g} A FLC / 1000")
    return value, basis


def size_generator(cfg: GeneratorInput, catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the generator sizing screen and return JSON-safe results."""
    catalog = catalog if catalog is not None else load_generator_catalog()
    warnings: list[str] = []
    calculations: list[dict[str, Any]] = []

    if cfg.load_kva is not None:
        running_kva = float(cfg.load_kva)
        running_kw = running_kva * cfg.power_factor
        load_basis = "User-entered running kVA"
    else:
        running_kw = float(cfg.load_kw or 0.0)
        running_kva = running_kw / cfg.power_factor
        load_basis = "Running kW / power factor"
    calculations.append({"item": "Running apparent load", "formula": load_basis, "value": running_kva, "unit": "kVA"})
    diversified_kva = running_kva * cfg.diversity_factor
    calculations.append({"item": "Diversified running load", "formula": "S_running x diversity factor",
                         "value": diversified_kva, "unit": "kVA"})
    diversified_kw = diversified_kva * cfg.power_factor

    starting_kva, starting_basis = _starting_kva(cfg)
    calculations.append({"item": "Largest motor starting kVA", "formula": starting_basis,
                         "value": starting_kva, "unit": "kVA"})

    before_margin = diversified_kva + starting_kva
    required_kva = before_margin * (1.0 + cfg.future_margin_pct / 100.0)
    calculations.append({"item": "Required kVA with margin",
                         "formula": "(S_diversified + S_start) x (1 + future margin)",
                         "value": required_kva, "unit": "kVA"})
    if not 10 <= cfg.future_margin_pct <= 20:
        warnings.append(f"Future margin {cfg.future_margin_pct:g}% is outside the usual 10-20% screening band; record the planning basis.")

    altitude_ft = cfg.altitude_m * 3.28084
    altitude_derate_pct = altitude_ft / 1000.0 * cfg.altitude_derate_pct_per_1000ft
    altitude_factor = max(0.0, 1.0 - altitude_derate_pct / 100.0)
    if altitude_factor < 0.5:
        altitude_factor = 0.5
        warnings.append("Altitude derating is beyond the screening range (factor floored at 0.50); obtain manufacturer altitude data.")
    calculations.append({"item": "Altitude derating factor",
                         "formula": f"1 - {cfg.altitude_derate_pct_per_1000ft:g}%/1000 ft x {altitude_ft:.0f} ft",
                         "value": altitude_factor, "unit": "ratio"})
    temp_excess = max(0.0, cfg.ambient_c - 40.0)
    temp_factor = max(0.0, 1.0 - temp_excess * cfg.temp_derate_pct_per_c_above_40 / 100.0)
    calculations.append({"item": "Temperature derating factor",
                         "formula": f"1 - {cfg.temp_derate_pct_per_c_above_40:g}%/C above 40 C x {temp_excess:g} C",
                         "value": temp_factor, "unit": "ratio"})
    if temp_excess > 0:
        warnings.append("Temperature derating uses a generic screening slope; verify with the manufacturer temperature curve.")
    if cfg.humidity_pct is not None:
        warnings.append("Humidity is recorded for the report; no humidity derating is applied by this screen.")
    combined_factor = altitude_factor * temp_factor
    if combined_factor <= 0:
        raise ValueError("Derating factors leave no usable capacity; check altitude and temperature")
    nameplate_required = required_kva / combined_factor
    calculations.append({"item": "Required ISO nameplate", "formula": "S_required / (altitude factor x temperature factor)",
                         "value": nameplate_required, "unit": "kVA"})

    ratings = sorted(set(cfg.standard_ratings_kva))
    selected = next((r for r in ratings if r + 1e-9 >= nameplate_required), None)
    if selected is None:
        raise ValueError(f"No standard rating covers the required {nameplate_required:.1f} kVA nameplate")
    loading_pct = diversified_kva / selected * 100.0
    calculations.append({"item": "Running loading on selected set", "formula": "S_diversified / S_selected x 100",
                         "value": loading_pct, "unit": "%"})
    if loading_pct < 30.0:
        warnings.append(f"Running loading {loading_pct:.1f}% is below 30%: risk of wet stacking and engine degradation; consider a smaller set, load banking, or manufacturer guidance.")
    step_pct = starting_kva / selected * 100.0 if selected else 0.0
    calculations.append({"item": "Largest single step", "formula": "S_start / S_selected x 100",
                         "value": step_pct, "unit": "%"})
    if starting_kva > 0 and step_pct > cfg.step_load_limit_pct:
        warnings.append(f"Single step {step_pct:.1f}% exceeds the {cfg.step_load_limit_pct:g}% screening limit; verify NFPA 110 step-load and transient recovery with the manufacturer.")

    app_class = catalog["application_classes"][cfg.application_class]
    dip_limit = cfg.dip_limit_pct if cfg.dip_limit_pct is not None else app_class["dip_limit_pct"]
    dip = estimate_voltage_dip(starting_kva=starting_kva, rated_kva=selected,
                               subtransient_reactance_pu=cfg.subtransient_reactance_pu,
                               dip_limit_pct=dip_limit)
    calculations.append({"item": "Estimated starting voltage dip", "formula": dip["formula"],
                         "value": dip["estimated_dip_pct"], "unit": "%"})
    if starting_kva > 0:
        warnings.append(dip["warning"])
    if cfg.load_type == "non-linear":
        warnings.append("Non-linear load: verify alternator heating, AVR stability, and harmonic distortion with the manufacturer; oversizing may be required.")

    fuel = estimate_fuel(load_kw=diversified_kw, fuel_type=cfg.fuel_type,
                         fuel_defaults=catalog["fuel_defaults"],
                         operating_hours_per_day=cfg.operating_hours_per_day,
                         operating_days_per_year=cfg.operating_days_per_year,
                         sfc_override_g_per_kwh=cfg.sfc_override_g_per_kwh)
    calculations.append({"item": f"Fuel rate ({fuel['unit']}/h)", "formula": fuel["basis"],
                         "value": fuel["rate_per_hour"], "unit": f"{fuel['unit']}/h"})
    warnings.append(fuel["warning"])
    if cfg.application_class in ("NEC700", "NEC701"):
        warnings.append(f"{app_class['label']}: transfer within {app_class['transfer_seconds']} s and monthly testing per NEC/NFPA 110 are installation requirements, not proven by this screen.")

    return {
        "inputs": cfg.model_dump(mode="json"),
        "running_kva": running_kva, "running_kw": running_kw,
        "diversified_kva": diversified_kva, "diversified_kw": diversified_kw,
        "starting_kva": starting_kva, "starting_basis": starting_basis,
        "required_kva": required_kva, "altitude_ft": altitude_ft,
        "altitude_factor": altitude_factor, "temperature_factor": temp_factor,
        "combined_derate_factor": combined_factor,
        "nameplate_required_kva": nameplate_required,
        "selected_rating_kva": selected, "loading_pct": loading_pct,
        "step_load_pct": step_pct, "application": app_class,
        "voltage_dip": dip, "fuel": fuel,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "Generator set", "qty": 1, "spec": f"{selected:g} kVA, {app_class['label']}, {catalog['fuel_defaults'][cfg.fuel_type]['label']}; derated output {selected * combined_factor:.1f} kVA at site conditions", "unit_price": "", "total": ""},
            {"item": "Automatic transfer switch", "qty": 1, "spec": f"Rating and {app_class['transfer_seconds'] if app_class['transfer_seconds'] else 'design'} s transfer to be engineered" if app_class["transfer_seconds"] else "Rating and transfer timing to be engineered", "unit_price": "", "total": ""},
            {"item": "Fuel storage", "qty": 1, "spec": f"Consumption screen {fuel['rate_per_hour']:.2f} {fuel['unit']}/h; tank autonomy to be engineered", "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }
