"""Diesel generator sizing screen per ISO 8528 / NEC / NFPA 110 methods.

Method (documented screening, not a manufacturer selection):

    running kVA/kW -> diversity -> site derating -> continuous nameplate
    (max of the alternator-kVA check and the engine-kW check)
    -> motor-starting sequence -> worst step -> smallest standard rating
    that covers the continuous nameplate AND the starting voltage dip
    -> ISO 8528 rating-class behaviour checks -> part-load fuel + tank

Motor starting kVA uses the starting-method multiple on full-load current
(DOL default 6x FLC)::

    S_start = multiple x sqrt(3) x V x FLC / 1000   (three-phase)

The voltage dip screen uses subtransient reactance::

    dip_pct = 100 x S_step / (S_step + S_rated / X"d)

where S_step is the incremental kVA added by starting a motor (starting
kVA minus its running kVA). Total bus kVA during the step remains reported
separately; using that total as the voltage step double-counts pre-existing load.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .fuel import diesel_part_load_rate_l_per_h, estimate_fuel
from .transient import estimate_voltage_dip

CATALOG_PATH = Path(__file__).resolve().parent.parent.parent / "catalogs" / "screening" / "generators.json"

STARTING_METHODS = ("dol", "star-delta", "soft-starter", "vfd", "custom")
STARTING_PRESET_MULTIPLES = {"dol": 6.0, "star-delta": 2.0, "soft-starter": 3.0, "vfd": 1.5}
GENSET_POWER_FACTOR = 0.8


def load_generator_catalog(path: Path | str = CATALOG_PATH) -> dict[str, Any]:
    """Load standard ratings, application/rating classes and fuel screening defaults."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


class MotorDefinition(BaseModel):
    """One motor in a sequential-starting list (largest starts first)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    name: str = "Motor"
    flc_a: float = Field(gt=0, le=100000)
    voltage_v: float = Field(default=400, gt=0, le=20000)
    phases: Literal[1, 3] = 3
    starting_method: Literal["dol", "star-delta", "soft-starter", "vfd", "custom"] = "dol"
    starting_multiple: float | None = Field(default=None, ge=1, le=20)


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
    starting_method: Literal["dol", "star-delta", "soft-starter", "vfd", "custom"] = "dol"
    starting_multiple: float | None = Field(default=None, ge=1, le=20)
    motors: list[MotorDefinition] = Field(default_factory=list)
    application_class: Literal["NEC700", "NEC701", "NEC702", "PRP", "COP"] = "NEC702"
    rating_class: Literal["ESP", "PRP", "LTP", "COP"] = "ESP"
    genset_power_factor: float = Field(default=GENSET_POWER_FACTOR, gt=0, le=1)
    altitude_m: float = Field(default=0, ge=0, le=6000)
    altitude_ref_m: float = Field(default=0, ge=0, le=6000)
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
    fuel_no_load_l_per_h_per_rated_kw: float = Field(default=0.025, ge=0, le=1)
    fuel_incremental_l_per_kwh: float = Field(default=0.26, gt=0, le=2)
    fuel_autonomy_h: float = Field(default=0, ge=0, le=10000)
    tank_margin_pct: float = Field(default=33, ge=0, le=500)
    application_class_mapped: bool = False

    @model_validator(mode="after")
    def validate_inputs(self) -> "GeneratorInput":
        if self.load_kw is None and self.load_kva is None:
            raise ValueError("Enter the running load in kW or kVA")
        if self.motor_mode == "flc" and self.motor_flc_a is None:
            raise ValueError("Motor full-load current is required in FLC mode")
        if self.motor_mode == "kva" and self.motor_starting_kva is None:
            raise ValueError("Motor starting kVA is required in starting-kVA mode")
        if self.motor_mode == "flc" and self.starting_method == "custom" and self.starting_multiple is None:
            raise ValueError("A custom starting multiple is required with the custom starting method")
        if self.application_class in ("PRP", "COP"):
            # Deprecated pre-split alias: the NEC article governs transfer and
            # transient expectations; the ISO rating governs duty behaviour.
            if self.rating_class == "ESP":
                self.rating_class = self.application_class  # type: ignore[assignment]
            self.application_class = "NEC702"
            self.application_class_mapped = True
        if self.altitude_ref_m > self.altitude_m:
            raise ValueError("Altitude derating reference must not exceed the site altitude")
        if not self.standard_ratings_kva or any(r <= 0 for r in self.standard_ratings_kva):
            raise ValueError("Standard ratings must be a non-empty list of positive values")
        return self

    def effective_starting_multiple(self) -> float:
        if self.starting_method == "custom":
            if self.starting_multiple is None:
                raise ValueError("A custom starting multiple is required with the custom starting method")
            return float(self.starting_multiple)
        if self.starting_multiple is not None:
            return float(self.starting_multiple)
        return STARTING_PRESET_MULTIPLES[self.starting_method]


def _motor_running_kva(flc_a: float, voltage_v: float, phases: int) -> float:
    factor = math.sqrt(3.0) if phases == 3 else 1.0
    return factor * voltage_v * flc_a / 1000.0


def _motor_multiple(method: str, override: float | None) -> tuple[float, str]:
    if method == "custom":
        if override is None:
            raise ValueError("A custom starting multiple is required with the custom starting method")
        return float(override), f"custom {override:g}x multiple"
    if override is not None:
        return float(override), f"user override {override:g}x (preset {STARTING_PRESET_MULTIPLES[method]:g}x not used)"
    preset = STARTING_PRESET_MULTIPLES[method]
    return preset, f"{method} preset {preset:g}x"


def _starting_steps(cfg: GeneratorInput, diversified_kva: float) -> tuple[list[dict[str, Any]], str]:
    """Build the sequential-starting steps, largest motor first.

    Each step is the total bus kVA while that motor starts: other running
    load plus the starting motor. Previously started motors rejoin the base
    at running kVA. Starting-kVA mode cannot separate the motor running kVA
    from the base load, so the full starting kVA is added (conservative).
    """
    entries: list[dict[str, Any]] = []
    if cfg.motors:
        for motor in cfg.motors:
            multiple, basis = _motor_multiple(motor.starting_method, motor.starting_multiple)
            run = _motor_running_kva(motor.flc_a, motor.voltage_v, motor.phases)
            entries.append({"name": motor.name, "run_kva": run,
                            "start_kva": run * multiple, "basis": basis})
        mode_note = f"{len(entries)}-motor sequential list"
    elif cfg.motor_mode == "none":
        return [], "No motor starting transient entered"
    elif cfg.motor_mode == "kva":
        value = float(cfg.motor_starting_kva or 0.0)
        entries.append({"name": "Motor 1", "run_kva": None,
                        "start_kva": value, "basis": f"User-entered starting kVA {value:g}"})
        mode_note = "Single-motor starting-kVA mode"
    else:
        multiple = cfg.effective_starting_multiple()
        run = _motor_running_kva(float(cfg.motor_flc_a or 0.0), cfg.motor_voltage_v, cfg.motor_phases)
        entries.append({"name": "Motor 1", "run_kva": run, "start_kva": run * multiple,
                        "basis": (f"{multiple:g}x starting multiple x "
                                  f"{'sqrt(3) x ' if cfg.motor_phases == 3 else ''}"
                                  f"{cfg.motor_voltage_v:g} V x {float(cfg.motor_flc_a or 0.0):g} A FLC / 1000")})
        mode_note = f"Single-motor FLC mode ({cfg.starting_method})"
    entries.sort(key=lambda e: e["start_kva"], reverse=True)
    known_running = math.fsum(e["run_kva"] for e in entries if e["run_kva"] is not None)
    # The entered diversity factor applies to the aggregate running load,
    # including the motors' running contribution. Remove only that diversified
    # motor share when forming the non-motor base; subtracting full motor kVA
    # can erase legitimate non-motor load and understate the starting step.
    diversified_motor_running = known_running * cfg.diversity_factor
    base_other = max(0.0, diversified_kva - diversified_motor_running)
    steps: list[dict[str, Any]] = []
    running_so_far = base_other
    for order, entry in enumerate(entries, start=1):
        if entry["run_kva"] is None:
            step_kva = diversified_kva + entry["start_kva"]
            increment_kva = entry["start_kva"]
            note = "conservative: motor running kVA not separable from base load"
        else:
            step_kva = running_so_far + entry["start_kva"]
            increment_kva = max(0.0, entry["start_kva"] - entry["run_kva"])
            running_so_far += entry["run_kva"]
            note = f"base {running_so_far - entry['run_kva']:.1f} kVA + starting {entry['start_kva']:.1f} kVA"
        steps.append({"order": order, "name": entry["name"], "running_kva": entry["run_kva"],
                      "starting_kva": entry["start_kva"], "step_kva": step_kva,
                      "increment_kva": increment_kva,
                      "basis": entry["basis"], "note": note})
    return steps, mode_note


def size_generator(cfg: GeneratorInput, catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the generator sizing screen and return JSON-safe results."""
    catalog = catalog if catalog is not None else load_generator_catalog()
    warnings: list[str] = []
    calculations: list[dict[str, Any]] = []

    if cfg.application_class_mapped:
        warnings.append("Legacy application class was split into Optional standby (NEC 702) with the equivalent ISO 8528 rating class; confirm the duty.")

    if cfg.load_kva is not None:
        running_kva = float(cfg.load_kva)
        running_kw = running_kva * cfg.power_factor
        load_basis = "User-entered running kVA"
    else:
        running_kw = float(cfg.load_kw or 0.0)
        running_kva = running_kw / cfg.power_factor
        load_basis = "Running kW / power factor"
    calculations.append({"item": "Running apparent load", "formula": load_basis, "value": running_kva, "unit": "kVA"})
    calculations.append({"item": "Running active load", "formula": "S_running x power factor" if cfg.load_kva is not None else "User-entered running kW",
                         "value": running_kw, "unit": "kW"})
    diversified_kva = running_kva * cfg.diversity_factor
    calculations.append({"item": "Diversified running load", "formula": "S_running x diversity factor",
                         "value": diversified_kva, "unit": "kVA"})
    diversified_kw = diversified_kva * cfg.power_factor

    altitude_ft = max(0.0, (cfg.altitude_m - cfg.altitude_ref_m)) * 3.28084
    altitude_derate_pct = altitude_ft / 1000.0 * cfg.altitude_derate_pct_per_1000ft
    altitude_factor = max(0.0, 1.0 - altitude_derate_pct / 100.0)
    if altitude_factor < 0.5:
        altitude_factor = 0.5
        warnings.append("Altitude derating is beyond the screening range (factor floored at 0.50); obtain manufacturer altitude data.")
    calculations.append({"item": "Altitude derating factor",
                         "formula": f"1 - {cfg.altitude_derate_pct_per_1000ft:g}%/1000 ft x {altitude_ft:.0f} ft above {cfg.altitude_ref_m:g} m",
                         "value": altitude_factor, "unit": "ratio"})
    temp_excess = max(0.0, cfg.ambient_c - 40.0)
    temp_factor = max(0.0, 1.0 - temp_excess * cfg.temp_derate_pct_per_c_above_40 / 100.0)
    calculations.append({"item": "Temperature derating factor",
                         "formula": f"1 - {cfg.temp_derate_pct_per_c_above_40:g}%/C above 40 C x {temp_excess:g} C",
                         "value": temp_factor, "unit": "ratio"})
    if temp_excess > 0:
        warnings.append(
            f"Temperature derating uses an editable generic slope (default {cfg.temp_derate_pct_per_c_above_40:g}%/C above 40 C), "
            "not a universal or manufacturer curve; it may materially overstate derating for some sets. "
            "Replace it with the selected engine/alternator manufacturer's site-rating data."
        )
    if cfg.altitude_ref_m > 0:
        warnings.append(f"Altitude derating starts above {cfg.altitude_ref_m:g} m; confirm the reference against the manufacturer altitude curve (turbocharged sets commonly hold rating higher than naturally aspirated sets).")
    if cfg.humidity_pct is not None:
        warnings.append("Humidity is recorded for the report; no humidity derating is applied by this screen.")
    combined_factor = altitude_factor * temp_factor
    if combined_factor <= 0:
        raise ValueError("Derating factors leave no usable capacity; check altitude and temperature")

    # Continuous nameplate: the set must satisfy the alternator-kVA check and
    # the engine-kW check independently; the larger governs.
    kva_nameplate = diversified_kva * (1.0 + cfg.future_margin_pct / 100.0) / combined_factor
    kw_nameplate = diversified_kw * (1.0 + cfg.future_margin_pct / 100.0) / combined_factor
    kva_nameplate_for_kw = kw_nameplate / cfg.genset_power_factor
    continuous_nameplate = max(kva_nameplate, kva_nameplate_for_kw)
    governing = "kW (engine)" if kva_nameplate_for_kw > kva_nameplate else "kVA (alternator)"
    calculations.append({"item": "Continuous nameplate for kVA",
                         "formula": "S_diversified x (1 + future margin) / site derating",
                         "value": kva_nameplate, "unit": "kVA"})
    calculations.append({"item": "Continuous nameplate for kW",
                         "formula": "P_diversified x (1 + future margin) / site derating / genset PF",
                         "value": kva_nameplate_for_kw, "unit": "kVA"})
    if not 10 <= cfg.future_margin_pct <= 20:
        warnings.append(f"Future margin {cfg.future_margin_pct:g}% is outside the usual 10-20% screening band; record the planning basis.")
    if governing == "kW (engine)":
        warnings.append(f"Engine kW governs the continuous nameplate ({kva_nameplate_for_kw:.1f} kVA equivalent vs {kva_nameplate:.1f} kVA for alternator kVA at genset PF {cfg.genset_power_factor:g}).")

    steps, mode_note = _starting_steps(cfg, diversified_kva)
    worst_step = max((s["step_kva"] for s in steps), default=0.0)
    worst_increment = max((s["increment_kva"] for s in steps), default=0.0)
    largest_start = max((s["starting_kva"] for s in steps), default=0.0)
    calculations.append({"item": "Worst total bus load during start", "formula": f"{mode_note}; pre-existing running load + starting motor",
                         "value": worst_step, "unit": "kVA"})
    calculations.append({"item": "Worst incremental starting step", "formula": "max(starting kVA − that motor's running kVA); full start kVA when running kVA is unknown",
                         "value": worst_increment, "unit": "kVA"})
    if steps and any(s["running_kva"] is None for s in steps):
        warnings.append("Starting-kVA mode adds the full starting kVA to the diversified base because the motor running kVA cannot be separated; FLC mode with the starting method is less conservative.")

    app_class = catalog["application_classes"][cfg.application_class]
    rating = catalog["rating_classes"][cfg.rating_class]
    dip_limit = cfg.dip_limit_pct if cfg.dip_limit_pct is not None else app_class["dip_limit_pct"]

    ratings = sorted(set(cfg.standard_ratings_kva))
    continuous_pick = next((r for r in ratings if r >= continuous_nameplate), None)
    if continuous_pick is None:
        raise ValueError(f"No standard rating covers the required {continuous_nameplate:.1f} kVA continuous nameplate")
    # Dip-driven upsizing: the selected set must also start the worst step
    # within the application dip limit.
    selected = continuous_pick
    dip_driven = False
    dip = estimate_voltage_dip(starting_kva=worst_increment, rated_kva=selected,
                               subtransient_reactance_pu=cfg.subtransient_reactance_pu,
                               dip_limit_pct=dip_limit)
    if worst_increment > 0:
        while not dip["within_limit"]:
            larger = next((r for r in ratings if r > selected), None)
            if larger is None:
                break
            selected = larger
            dip_driven = True
            dip = estimate_voltage_dip(starting_kva=worst_increment, rated_kva=selected,
                                       subtransient_reactance_pu=cfg.subtransient_reactance_pu,
                                       dip_limit_pct=dip_limit)
    calculations.append({"item": "Selected standard rating",
                         "formula": "smallest standard rating covering the continuous nameplate and the incremental-starting dip limit",
                         "value": selected, "unit": "kVA"})
    if dip_driven:
        warnings.append(f"Rating was upsized from {continuous_pick:g} kVA to {selected:g} kVA so the incremental starting step ({worst_increment:.1f} kVA) stays within the {dip_limit:g}% dip screen; confirm with manufacturer transient data.")
    calculations.append({"item": "Estimated starting voltage dip", "formula": dip["formula"],
                         "value": dip["estimated_dip_pct"], "unit": "%"})
    if worst_increment > 0:
        warnings.append(dip["warning"])
    engine_kw = selected * cfg.genset_power_factor
    alternator_loading_pct = diversified_kva / selected * 100.0
    engine_loading_pct = diversified_kw / engine_kw * 100.0
    # Keep the legacy loading_pct output on its original kVA basis, but expose
    # the engine kW basis separately. Engine duty, wet-stacking and ISO average
    # load-factor checks must use active power against rated engine kW.
    loading_pct = alternator_loading_pct
    calculations.append({"item": "Alternator apparent-power loading", "formula": "S_diversified / S_selected x 100",
                         "value": alternator_loading_pct, "unit": "% kVA"})
    calculations.append({"item": "Engine active-power loading", "formula": "P_diversified / (S_selected x genset PF) x 100",
                         "value": engine_loading_pct, "unit": "% kW"})
    if engine_loading_pct < 30.0:
        warnings.append(f"Engine loading {engine_loading_pct:.1f}% of rated kW is below the 30% screening threshold: risk of wet stacking and engine degradation; consider a smaller set, load banking, or manufacturer guidance.")
    step_pct = worst_increment / selected * 100.0 if selected else 0.0
    calculations.append({"item": "Worst incremental step loading", "formula": "S_incremental / S_selected x 100",
                         "value": step_pct, "unit": "%"})
    if worst_increment > 0 and step_pct > cfg.step_load_limit_pct:
        warnings.append(f"Incremental starting step {step_pct:.1f}% exceeds the {cfg.step_load_limit_pct:g}% screening limit; verify NFPA 110 step-load and transient recovery with the manufacturer.")
    if cfg.load_type == "non-linear":
        warnings.append("Non-linear load: verify alternator heating, AVR stability, and harmonic distortion with the manufacturer; oversizing may be required.")

    # ISO 8528 rating-class behaviour: operating profile against class caps.
    annual_hours = cfg.operating_hours_per_day * cfg.operating_days_per_year
    calculations.append({"item": "Operating profile", "formula": "hours/day x days/year",
                         "value": annual_hours, "unit": "h/yr"})
    max_hours = rating["max_hours_per_year"]
    if max_hours is not None and annual_hours > max_hours:
        warnings.append(f"Operating profile {annual_hours:.0f} h/yr exceeds the {cfg.rating_class} screening cap of {max_hours:g} h/yr (ISO 8528-1); select a higher-duty rating class or revise the profile.")
    avg_limit = rating["avg_load_factor_limit_pct"]
    if engine_loading_pct > avg_limit:
        warnings.append(f"Engine kW loading {engine_loading_pct:.1f}% exceeds the {cfg.rating_class} average-load screening guideline of {avg_limit:g}% (ISO 8528-1, 24 h average); verify the load profile with the manufacturer.")
    if rating["overload"] == "none":
        warnings.append(f"{cfg.rating_class} rating: no overload allowance; {rating['note']}")
    else:
        warnings.append(f"{cfg.rating_class} rating: {rating['overload']}; {rating['note']}")

    fuel = estimate_fuel(load_kw=diversified_kw, fuel_type=cfg.fuel_type,
                         fuel_defaults=catalog["fuel_defaults"],
                         operating_hours_per_day=cfg.operating_hours_per_day,
                         operating_days_per_year=cfg.operating_days_per_year,
                         sfc_override_g_per_kwh=cfg.sfc_override_g_per_kwh,
                         rated_kw=engine_kw,
                         no_load_l_per_h_per_rated_kw=cfg.fuel_no_load_l_per_h_per_rated_kw,
                         incremental_l_per_kwh=cfg.fuel_incremental_l_per_kwh,
                         loading_pct=engine_loading_pct)
    calculations.append({"item": f"Fuel rate ({fuel['unit']}/h)", "formula": fuel["basis"],
                         "value": fuel["rate_per_hour"], "unit": f"{fuel['unit']}/h"})
    warnings.append(fuel["warning"])

    tank: dict[str, Any] = {"sized": False}
    fuel_storage_spec = f"Consumption screen {fuel['rate_per_hour']:.2f} {fuel['unit']}/h; tank autonomy to be engineered"
    if cfg.fuel_autonomy_h > 0:
        # NFPA 110 classes and the 133% main-tank rule are defined at rated
        # load, not design load: size the tank from the full-load burn rate.
        full_rate = estimate_fuel(load_kw=engine_kw, fuel_type=cfg.fuel_type,
                                  fuel_defaults=catalog["fuel_defaults"],
                                  operating_hours_per_day=1, operating_days_per_year=1,
                                  sfc_override_g_per_kwh=cfg.sfc_override_g_per_kwh,
                                  rated_kw=engine_kw,
                                  no_load_l_per_h_per_rated_kw=cfg.fuel_no_load_l_per_h_per_rated_kw,
                                  incremental_l_per_kwh=cfg.fuel_incremental_l_per_kwh,
                                  loading_pct=100.0)["rate_per_hour"]
        tank_factor = 1.0 + cfg.tank_margin_pct / 100.0
        tank_liters = full_rate * cfg.fuel_autonomy_h * tank_factor
        tank = {"sized": True, "autonomy_h": cfg.fuel_autonomy_h,
                "full_load_rate": full_rate, "unit": fuel["unit"],
                "tank_margin_pct": cfg.tank_margin_pct,
                "required_tank": tank_liters,
                "basis": (f"full-load burn {full_rate:.2f} {fuel['unit']}/h x {cfg.fuel_autonomy_h:g} h "
                          f"x {tank_factor:g} tank factor")}
        calculations.append({"item": f"Required fuel storage ({fuel['unit']})", "formula": tank["basis"],
                             "value": tank_liters, "unit": fuel["unit"]})
        warnings.append(f"Tank screen: {tank_liters:.0f} {fuel['unit']} for {cfg.fuel_autonomy_h:g} h at rated load with a {cfg.tank_margin_pct:g}% factor. The default 133% is a legacy NFPA 110-2019 screening basis, not a determination under the 2025 edition or the locally adopted code; verify class-specific current requirements and manufacturer burn rates. Day tanks and pipe volume do not count toward the main-tank rule.")
        fuel_storage_spec = (f"Screened storage {tank_liters:.0f} {fuel['unit']} for {cfg.fuel_autonomy_h:g} h "
                             f"at rated load x {tank_factor:g}; verify against manufacturer fuel curves")
    if cfg.application_class in ("NEC700", "NEC701"):
        warnings.append(f"{app_class['label']}: transfer within {app_class['transfer_seconds']} s and monthly testing per NEC/NFPA 110 are installation requirements, not proven by this screen.")

    return {
        "inputs": cfg.model_dump(mode="json"),
        "running_kva": running_kva, "running_kw": running_kw,
        "diversified_kva": diversified_kva, "diversified_kw": diversified_kw,
        "starting_kva": largest_start, "starting_basis": mode_note,
        "starting_steps": steps,
        "worst_step_kva": worst_step,
        "worst_step_increment_kva": worst_increment,
        "required_kva": continuous_nameplate, "continuous_nameplate_kva": continuous_nameplate,
        "continuous_kva_check": kva_nameplate, "continuous_kw_check_kva": kva_nameplate_for_kw,
        "engine_kw_required": kw_nameplate, "governing_capacity": governing,
        "altitude_ft": altitude_ft,
        "altitude_factor": altitude_factor, "temperature_factor": temp_factor,
        "combined_derate_factor": combined_factor,
        "nameplate_required_kva": continuous_nameplate,
        "selected_rating_kva": selected, "selected_engine_kw": engine_kw,
        "dip_driven_upsizing": dip_driven,
        "loading_pct": loading_pct,  # legacy alternator kVA loading percentage
        "alternator_loading_pct": alternator_loading_pct,
        "engine_loading_pct": engine_loading_pct,
        "step_load_pct": step_pct,
        "step_load_within_limit": step_pct <= cfg.step_load_limit_pct,
        "transient_screen_status": ("within_user_screen_limits"
                                    if dip["within_limit"] and step_pct <= cfg.step_load_limit_pct
                                    else "review_required"),
        "application": app_class,
        "rating_class": cfg.rating_class, "rating": rating,
        "annual_operating_hours": annual_hours,
        "voltage_dip": dip, "fuel": fuel, "tank": tank,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "Generator set", "qty": 1, "spec": f"{selected:g} kVA / {engine_kw:g} kW engine, {app_class['label']}, ISO 8528 {cfg.rating_class}, {catalog['fuel_defaults'][cfg.fuel_type]['label']}; derated output {selected * combined_factor:.1f} kVA at site conditions", "unit_price": "", "total": ""},
            {"item": "Automatic transfer switch", "qty": 1, "spec": f"Rating and {app_class['transfer_seconds'] if app_class['transfer_seconds'] else 'design'} s transfer to be engineered" if app_class["transfer_seconds"] else "Rating and transfer timing to be engineered", "unit_price": "", "total": ""},
            {"item": "Fuel storage", "qty": 1, "spec": fuel_storage_spec, "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }
