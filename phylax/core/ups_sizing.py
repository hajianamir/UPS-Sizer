"""Auditable UPS requirement screening and evidence-based product selection.

This module does not invent manufacturer performance.  With no product catalog
it returns a mathematical frame/module screen.  Product-backed selection is
only possible from source-identified records containing exact operating and
overload points.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .redundancy import modules_needed

STANDARD_FRAME_KVA = [
    1, 3, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 150, 200, 250,
    300, 400, 500, 600, 800, 1000,
]
IEC_CLASS_RANK = {"VFD": 1, "VI": 2, "VFI": 3}
DYNAMIC_CLASS_RANK = {"3": 1, "2": 2, "1": 3}

# Generic frame-screen defaults. A UPS has independent kVA and kW ratings and
# neither may be exceeded (APC White Paper 15; Schneider/Eaton sizing guides):
# size on kW, then check kVA. Mathematical frames carry a generic output power
# factor (0.9 is typical for three-phase double-conversion; older units are
# often 0.8, modern IT units often unity) so the kW rating governs when it
# should. Site derating follows the documented-typical UPS practice of full
# rating to 1000 m / 40 C, 1%/100 m above, 1.5%/C above (editable overrides).
GENERIC_FRAME_OUTPUT_PF = 0.9
GENERIC_UPS_ALTITUDE_REF_M = 1000.0
GENERIC_UPS_ALTITUDE_DERATE_PCT_PER_100M = 1.0
GENERIC_UPS_TEMP_REF_C = 40.0
GENERIC_UPS_TEMP_DERATE_PCT_PER_C = 1.5
# Generic double-conversion inverter overload screen (Eaton 93E-class and
# LAWA-style guide-spec envelopes: 125% for 10 min, 150% for 1 min). This is a
# screening envelope only; the manufacturer overload curve always governs.
GENERIC_INVERTER_OVERLOAD = ((125.0, 600.0), (150.0, 60.0))


class InrushEvent(BaseModel):
    """Aggregate UPS-output current during one simultaneous startup event.

    ``aggregate_current_a`` is the total line current at the UPS output during
    the event, including all simultaneously starting and already-running load.
    It is not a per-motor nameplate current.  For three-phase systems it is the
    line current; for single-phase systems it is the total current.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

    name: str = Field(min_length=1, max_length=120)
    aggregate_current_a: float = Field(gt=0, le=10_000_000)
    duration_s: float = Field(gt=0, le=86400)
    power_factor: float = Field(gt=0, le=1)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Inrush event name must not be blank")
        return value


class UPSRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, validate_assignment=True)

    project_name: str = "Untitled UPS project"
    load_kva: float = Field(gt=0, le=100000)
    output_power_factor: float = Field(gt=0, le=1)
    autonomy_hours: int = Field(default=0, ge=0, le=1000)
    autonomy_minutes: int = Field(default=30, ge=0, le=59)
    growth_margin_pct: float = Field(default=0, ge=0, le=500)
    peak_kva: float | None = Field(default=None, gt=0, le=100000)
    peak_duration_s: float | None = Field(default=None, gt=0, le=86400)
    inrush_events: list[InrushEvent] = Field(default_factory=list, max_length=100)
    redundancy: Literal["N", "N+1", "N+2", "2N", "2(N+1)"] = "N"
    required_iec_class: Literal["VFI", "VI", "VFD"] = "VFI"
    required_dynamic_class: Literal["1", "2", "3"] | None = None
    topology_preference: Literal["auto", "transformerless", "transformer-based", "line-interactive", "offline"] = "auto"
    requires_isolation: bool = False
    input_phases: Literal[1, 3] = 3
    output_phases: Literal[1, 3] = 3
    input_voltage: float = Field(gt=0, le=2000)
    output_voltage: float = Field(gt=0, le=2000)
    frequency_hz: float = Field(default=50, gt=0, le=400)
    industrial: bool = False
    load_type: Literal["it", "mixed", "inductive"] = "it"
    pulses_preference: Literal["auto", "6", "12", "18"] = "auto"
    min_efficiency_pct: float = Field(default=0, ge=0, lt=100)
    max_input_thdi_pct: float = Field(default=100, gt=0, le=100)
    max_ambient_c: float = Field(default=40, ge=-50, le=80)
    altitude_m: float = Field(default=0, ge=0, le=10000)
    pcc_voltage_v: float | None = Field(default=None, gt=0, le=200000)
    pcc_short_circuit_current_a: float | None = Field(default=None, gt=0)
    pcc_max_demand_current_a: float | None = Field(default=None, gt=0)
    selection_priority: Literal["balanced", "efficiency", "footprint", "cost"] = "balanced"
    architecture_preference: Literal["auto", "modular", "monolithic"] = "auto"
    preferred_module_kva: float | None = Field(default=None, gt=0, le=100000)
    available_frames: list[float] = Field(default_factory=lambda: list(STANDARD_FRAME_KVA))
    frame_output_pf: float = Field(default=GENERIC_FRAME_OUTPUT_PF, ge=0.5, le=1.0)
    load_pf_leading: bool = False
    ups_altitude_ref_m: float = Field(default=GENERIC_UPS_ALTITUDE_REF_M, ge=0, le=10000)
    ups_altitude_derate_pct_per_100m: float = Field(default=GENERIC_UPS_ALTITUDE_DERATE_PCT_PER_100M, ge=0, le=20)
    ups_temp_ref_c: float = Field(default=GENERIC_UPS_TEMP_REF_C, ge=-50, le=80)
    ups_temp_derate_pct_per_c: float = Field(default=GENERIC_UPS_TEMP_DERATE_PCT_PER_C, ge=0, le=20)
    require_product_evidence: bool = True
    confirm_product_conditions: bool = False
    dc_min_voltage: float | None = Field(default=None, gt=0)
    dc_max_voltage: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_requirements(self) -> "UPSRequirements":
        if self.autonomy_hours * 60 + self.autonomy_minutes <= 0:
            raise ValueError("Backup autonomy must be greater than zero")
        if self.peak_kva is not None and self.peak_kva < self.load_kva:
            raise ValueError("Peak load cannot be below the continuous load")
        if (self.peak_kva is None) != (self.peak_duration_s is None):
            raise ValueError("Peak kVA and peak duration must be supplied together")
        if len({event.name.casefold() for event in self.inrush_events}) != len(self.inrush_events):
            raise ValueError("Inrush event names must be unique")
        if self.dc_min_voltage is not None and self.dc_max_voltage is not None and self.dc_max_voltage <= self.dc_min_voltage:
            raise ValueError("Maximum DC voltage must exceed minimum DC voltage")
        if (self.dc_min_voltage is None) != (self.dc_max_voltage is None):
            raise ValueError("Both DC voltage limits must be supplied together")
        if any(frame <= 0 or not math.isfinite(frame) for frame in self.available_frames):
            raise ValueError("Available frame ratings must be finite and positive")
        if len(set(self.available_frames)) != len(self.available_frames):
            raise ValueError("Available frame ratings must be unique")
        if self.preferred_module_kva is not None and self.preferred_module_kva not in self.available_frames:
            raise ValueError("Preferred module rating must be included in available frame ratings")
        pcc_values = (self.pcc_voltage_v, self.pcc_short_circuit_current_a, self.pcc_max_demand_current_a)
        if any(value is not None for value in pcc_values) and not all(value is not None for value in pcc_values):
            raise ValueError("PCC voltage, short-circuit current and maximum demand current must be supplied together")
        return self

    @property
    def autonomy_total_minutes(self) -> float:
        return float(self.autonomy_hours * 60 + self.autonomy_minutes)

    @property
    def design_kva(self) -> float:
        return self.load_kva * (1.0 + self.growth_margin_pct / 100.0)

    @property
    def design_kw(self) -> float:
        return self.design_kva * self.output_power_factor

    @property
    def peak_required_kva(self) -> float:
        return self.peak_kva if self.peak_kva is not None else self.design_kva

    @property
    def peak_required_duration_s(self) -> float:
        return self.peak_duration_s if self.peak_duration_s is not None else 0.0

    @property
    def inrush_duties(self) -> list[dict[str, Any]]:
        """Return current-derived startup duties with explicit units."""
        phase_factor = math.sqrt(3.0) if self.output_phases == 3 else 1.0
        duties: list[dict[str, Any]] = []
        for event in self.inrush_events:
            kva = phase_factor * self.output_voltage * event.aggregate_current_a / 1000.0
            duties.append({
                "source": "inrush",
                "name": event.name,
                "aggregate_current_a": event.aggregate_current_a,
                "duration_s": event.duration_s,
                "power_factor": event.power_factor,
                "kva": kva,
                "kw": kva * event.power_factor,
                "phase_factor": phase_factor,
                "output_voltage_v": self.output_voltage,
                "output_phases": self.output_phases,
            })
        return duties

    @property
    def transient_duties(self) -> list[dict[str, Any]]:
        """Return every explicit non-continuous duty that needs UPS screening."""
        duties: list[dict[str, Any]] = []
        if self.peak_kva is not None and self.peak_duration_s is not None:
            duties.append({
                "source": "peak",
                "name": "Entered peak load",
                "aggregate_current_a": None,
                "duration_s": self.peak_duration_s,
                "power_factor": self.output_power_factor,
                "kva": self.peak_kva,
                "kw": self.peak_kva * self.output_power_factor,
                "phase_factor": None,
                "output_voltage_v": self.output_voltage,
                "output_phases": self.output_phases,
            })
        duties.extend(self.inrush_duties)
        return duties

    @property
    def governing_transient(self) -> dict[str, Any]:
        """Return the highest-kVA transient, else continuous design duty.

        The governing *screen* is selected by kVA because module sizing and the
        mathematical frame screen are current/kVA-led.  Product eligibility
        still checks every event independently against both kVA and kW.
        """
        duties = self.transient_duties
        if not duties:
            return {
                "source": "continuous", "name": "Continuous design load",
                "duration_s": 0.0, "power_factor": self.output_power_factor,
                "kva": self.design_kva, "kw": self.design_kw,
                "aggregate_current_a": None,
            }
        return max(duties, key=lambda duty: (duty["kva"], duty["duration_s"]))


class UPSOperatingPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    load_percent: float = Field(gt=0, le=100)
    efficiency: float = Field(gt=0, le=1)
    input_power_factor: float = Field(gt=0, le=1)
    input_thdi_percent: float = Field(ge=0, le=100)


class UPSOverloadPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    # Percentage of continuous rated kVA.  Values below 100 are permitted when
    # the kW rating governs before the kVA rating.
    load_percent: float = Field(gt=0, le=1000)
    # Optional published percentage of continuous rated kW.  When supplied it
    # must cover required kW overload; absence leaves the independent kW
    # overload envelope unproven and is reported as an evidence limitation.
    load_kw_percent: float | None = Field(default=None, gt=0, le=1000)
    duration_seconds: float = Field(gt=0, le=86400)


class UPSProduct(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

    manufacturer: str = Field(min_length=1)
    model: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    conditions: str = Field(min_length=1)
    topology: Literal["transformerless", "transformer-based", "line-interactive", "offline"]
    iec_class: Literal["VFI", "VI", "VFD"]
    iec_dynamic_class: Literal["1", "2", "3"]
    pulses: Literal[6, 12, 18]
    rating_kva: float = Field(gt=0, le=100000)
    rating_kw: float = Field(gt=0, le=100000)
    input_phases: Literal[1, 3]
    output_phases: Literal[1, 3]
    input_voltage: float = Field(gt=0, le=2000)
    output_voltage: float = Field(gt=0, le=2000)
    frequency_hz: float = Field(gt=0, le=400)
    max_ambient_c: float = Field(ge=-50, le=80)
    max_altitude_m: float = Field(ge=0, le=10000)
    operating_points: list[UPSOperatingPoint] = Field(min_length=1)
    overload_points: list[UPSOverloadPoint] = Field(default_factory=list)
    battery_dc_min_v: float | None = Field(default=None, gt=0)
    battery_dc_max_v: float | None = Field(default=None, gt=0)
    footprint_m2: float | None = Field(default=None, gt=0)
    weight_kg: float | None = Field(default=None, gt=0)
    acquisition_cost: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_product(self) -> "UPSProduct":
        if any(not text.strip() for text in (self.manufacturer, self.model, self.evidence, self.conditions)):
            raise ValueError("Manufacturer, model, evidence and conditions must not be blank")
        if self.rating_kw > self.rating_kva:
            raise ValueError("UPS kW rating cannot exceed its kVA rating")
        if len({point.load_percent for point in self.operating_points}) != len(self.operating_points):
            raise ValueError("Duplicate operating load percentage")
        if len({point.load_percent for point in self.overload_points}) != len(self.overload_points):
            raise ValueError("Duplicate overload load percentage")
        if (self.battery_dc_min_v is None) != (self.battery_dc_max_v is None):
            raise ValueError("Both battery DC voltage limits must be supplied together")
        if self.battery_dc_min_v is not None and self.battery_dc_max_v is not None and self.battery_dc_max_v <= self.battery_dc_min_v:
            raise ValueError("Battery DC maximum must exceed minimum")
        if self.acquisition_cost is not None and self.currency is None:
            raise ValueError("Currency is required when acquisition cost is supplied")
        return self


def load_ups_catalog(path: Path | str) -> list[UPSProduct]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("products") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("UPS catalog must be a list or an object containing a 'products' list")
    return [UPSProduct.model_validate(row) for row in rows]


def _module_counts(base: int, scheme: str) -> tuple[int, int, int]:
    normalized = scheme.upper().replace(" ", "")
    if normalized == "N":
        return base, 1, base
    if normalized == "N+1":
        return base + 1, 1, base
    if normalized == "N+2":
        return base + 2, 1, base
    if normalized == "2N":
        return base * 2, 2, base
    if normalized == "2(N+1)":
        return (base + 1) * 2, 2, base + 1
    raise ValueError(f"Unknown redundancy scheme: {scheme}")


def _configuration_states(req: UPSRequirements, *, total_modules: int,
                          buses: int, module_kva: float, module_kw: float,
                          site_derating_factor: float) -> list[dict[str, Any]]:
    """Build failure-state loads from the selected kVA-and-kW module count."""
    scheme = req.redundancy.upper().replace(" ", "")

    def state(name: str, available: int, kva_load: float, kw_load: float,
              kva_capacity: int) -> dict[str, Any]:
        if kva_capacity <= 0:
            kva_pct = kw_pct = kva_nameplate_pct = kw_nameplate_pct = None
            governing_pct = None
        else:
            kva_nameplate_pct = kva_load / (kva_capacity * module_kva) * 100.0
            kw_nameplate_pct = kw_load / (kva_capacity * module_kw) * 100.0
            kva_pct = kva_load / (kva_capacity * module_kva * site_derating_factor) * 100.0
            kw_pct = kw_load / (kva_capacity * module_kw * site_derating_factor) * 100.0
            governing_pct = max(kva_pct, kw_pct)
        return {"state": name, "available_modules": available, "load_pct": governing_pct,
                "load_kva_pct": kva_pct, "load_kw_pct": kw_pct,
                "load_kva_nameplate_pct": kva_nameplate_pct,
                "load_kw_nameplate_pct": kw_nameplate_pct,
                "capacity_basis": "site-derated module rating",
                "state_load_kva": kva_load, "state_load_kw": kw_load}

    states = [state("Normal" if buses == 1 else "Normal (balanced A/B)", total_modules,
                    req.design_kva, req.design_kw, total_modules)]
    normalized = scheme
    if buses == 1:
        remaining = total_modules - 1
        states.append(state("One module failed", remaining, req.design_kva, req.design_kw, remaining))
        if normalized == "N+2":
            remaining = total_modules - 2
            states.append(state("Two modules failed", remaining, req.design_kva, req.design_kw, remaining))
    else:
        per_bus = total_modules // 2
        surviving_on_failed_bus = per_bus - 1
        states.append(state("One module failed, no bus transfer", total_modules - 1,
                            req.design_kva / 2, req.design_kw / 2, surviving_on_failed_bus))
        states.append(state("One complete bus lost, all load transferred", per_bus,
                            req.design_kva, req.design_kw, per_bus))
    return states


def ups_site_derating(req: UPSRequirements) -> dict[str, Any]:
    """Return generic UPS site-derating factors with an auditable basis.

    Documented-typical practice holds full UPS rating to 1000 m and 40 C and
    derates 1% per 100 m above and 1.5% per C above (editable on the
    requirements model). Product datasheets always override this screen.
    """
    altitude_excess_m = max(0.0, req.altitude_m - req.ups_altitude_ref_m)
    altitude_factor = max(0.0, 1.0 - altitude_excess_m / 100.0 * req.ups_altitude_derate_pct_per_100m / 100.0)
    temp_excess_c = max(0.0, req.max_ambient_c - req.ups_temp_ref_c)
    temp_factor = max(0.0, 1.0 - temp_excess_c * req.ups_temp_derate_pct_per_c / 100.0)
    combined = altitude_factor * temp_factor
    return {
        "altitude_factor": altitude_factor,
        "temperature_factor": temp_factor,
        "combined_factor": combined,
        "altitude_excess_m": altitude_excess_m,
        "temperature_excess_c": temp_excess_c,
        "basis": (
            f"Generic UPS screen: full rating to {req.ups_altitude_ref_m:g} m / {req.ups_temp_ref_c:g} C, "
            f"{req.ups_altitude_derate_pct_per_100m:g}%/100 m above, {req.ups_temp_derate_pct_per_c:g}%/C above; "
            "confirm the manufacturer derating curves."
        ),
    }


def generic_overload_screen(load_pct: float, duration_s: float) -> dict[str, Any]:
    """Screen one duty against the generic inverter overload envelope.

    Returns the envelope point used and whether the duty fits inside it. Any
    fit is provisional: only the manufacturer overload curve for the exact
    operating point establishes capability, and duties above 150% rely on
    static-bypass transfer and fault clearing, which this screen never proves.
    """
    if load_pct <= 100.0:
        return {"status": "not_required", "envelope_pct": None, "envelope_seconds": None,
                "detail": "Within continuous rating; no overload evidence needed."}
    for envelope_pct, envelope_s in GENERIC_INVERTER_OVERLOAD:
        if load_pct <= envelope_pct:
            fits = duration_s <= envelope_s
            return {"status": "within_generic_envelope" if fits else "exceeds_generic_envelope",
                    "envelope_pct": envelope_pct, "envelope_seconds": envelope_s,
                    "detail": (f"{load_pct:.1f}% for {duration_s:g} s vs generic {envelope_pct:g}% / {envelope_s:g} s envelope")}
    return {"status": "beyond_generic_envelope", "envelope_pct": None, "envelope_seconds": None,
            "detail": (f"{load_pct:.1f}% exceeds the 150% generic envelope; relies on bypass transfer/fault "
                       "clearing, which requires manufacturer evidence.")}


def _screen_configuration(req: UPSRequirements) -> dict[str, Any]:
    frames = sorted(set(req.available_frames))
    candidates: list[dict[str, Any]] = []
    governing_transient = req.governing_transient
    derating = ups_site_derating(req)
    if derating["combined_factor"] <= 0:
        raise ValueError("UPS site derating leaves no usable capacity; check altitude and ambient against the derating references")
    # Site-derated demand: the frame must cover the load after derating.
    demand_kva = req.design_kva / derating["combined_factor"]
    demand_kw = req.design_kw / derating["combined_factor"]
    for frame in frames:
        if req.preferred_module_kva is not None and not math.isclose(frame, req.preferred_module_kva):
            continue
        frame_kw = frame * req.frame_output_pf
        base_kva = max(1, math.ceil(demand_kva / frame))
        base_kw = max(1, math.ceil(demand_kw / frame_kw))
        base = max(base_kva, base_kw)
        governing = "kW" if base_kw > base_kva else ("kW" if math.isclose(base_kw, base_kva) and demand_kw / frame_kw >= demand_kva / frame else "kVA")
        if req.architecture_preference == "monolithic" and base != 1:
            continue
        total, buses, surviving = _module_counts(base, req.redundancy)
        installed_kva = total * frame
        installed_kw = total * frame_kw
        post_kva_pct = req.design_kva / (surviving * frame) * 100.0
        post_kw_pct = req.design_kw / (surviving * frame_kw) * 100.0
        post_site_kva_pct = req.design_kva / (surviving * frame * derating["combined_factor"]) * 100.0
        post_site_kw_pct = req.design_kw / (surviving * frame_kw * derating["combined_factor"]) * 100.0
        if post_site_kva_pct > 100.0 or post_site_kw_pct > 100.0:
            continue
        architecture_rank = 0 if req.architecture_preference == "monolithic" or (req.architecture_preference == "auto" and base == 1) else 1
        candidates.append({
            "module_kva": float(frame),
            "module_kw": float(frame_kw),
            "frame_output_pf": req.frame_output_pf,
            "base_modules": base,
            "base_modules_kva": base_kva,
            "base_modules_kw": base_kw,
            "governing_capacity": governing,
            "total_modules": total,
            "buses": buses,
            "surviving_modules": surviving,
            "installed_kva": installed_kva,
            "installed_kw": installed_kw,
            "normal_load_pct": req.design_kva / installed_kva * 100.0,
            "normal_load_kw_pct": req.design_kw / installed_kw * 100.0,
            "normal_load_site_pct": req.design_kva / (installed_kva * derating["combined_factor"]) * 100.0,
            "normal_load_site_kw_pct": req.design_kw / (installed_kw * derating["combined_factor"]) * 100.0,
            "post_failure_load_pct": post_kva_pct,
            "post_failure_load_kw_pct": post_kw_pct,
            "post_failure_load_site_pct": post_site_kva_pct,
            "post_failure_load_site_kw_pct": post_site_kw_pct,
            "required_module_kw": req.design_kw / surviving,
            "surviving_kva": surviving * frame,
            "surviving_kw": surviving * frame_kw,
            "surviving_kva_site": surviving * frame * derating["combined_factor"],
            "surviving_kw_site": surviving * frame_kw * derating["combined_factor"],
            "governing_transient_kva": governing_transient["kva"],
            "governing_transient_kw": governing_transient["kw"],
            "governing_transient_duration_s": governing_transient["duration_s"],
            "governing_transient_source": governing_transient["source"],
            "governing_transient_name": governing_transient["name"],
            "governing_transient_pct_installed": governing_transient["kva"] / installed_kva * 100.0,
            "governing_transient_pct_surviving": governing_transient["kva"] / (surviving * frame) * 100.0,
            "governing_transient_pct_surviving_site": governing_transient["kva"] / (surviving * frame * derating["combined_factor"]) * 100.0,
            "governing_transient_pct_surviving_site_kw": governing_transient["kw"] / (surviving * frame_kw * derating["combined_factor"]) * 100.0,
            "selection_score": [architecture_rank, installed_kva, total, float(frame)],
        })
    if not candidates:
        raise ValueError("No frame/module combination in the available frame list satisfies the load and redundancy")
    selected = min(candidates, key=lambda row: tuple(row["selection_score"]))
    selected.pop("selection_score")
    selected["post_failure_worst_pct"] = max(selected["post_failure_load_pct"], selected["post_failure_load_kw_pct"])
    selected["post_failure_site_worst_pct"] = max(selected["post_failure_load_site_pct"], selected["post_failure_load_site_kw_pct"])
    selected["site_derating"] = derating
    selected["derated_demand_kva"] = demand_kva
    selected["derated_demand_kw"] = demand_kw
    selected["states"] = _configuration_states(
        req, total_modules=selected["total_modules"],
        buses=selected["buses"], module_kva=selected["module_kva"], module_kw=selected["module_kw"],
        site_derating_factor=selected["site_derating"]["combined_factor"],
    )
    if req.architecture_preference == "auto" and selected["base_modules"] == 1:
        selected["basis"] = ("Single-base-module frame preferred when available, then smallest total installed kVA "
                             "that satisfies both kVA and kW nameplate ratings after site derating; mathematical screen only")
    else:
        selected["basis"] = "Smallest total installed kVA in the mathematical frame list under the requested architecture; not a manufacturer product recommendation"
    return selected


def ieee519_current_limits(*, pcc_voltage_v: float, short_circuit_current_a: float,
                           max_demand_current_a: float) -> dict[str, Any] | None:
    """Return IEEE 519-2022 Table 2 current-distortion screening limits.

    The table applies at the PCC for systems from 120 V through 69 kV.  It does
    not establish compliance without the harmonic spectrum and complete site.
    """
    values = (pcc_voltage_v, short_circuit_current_a, max_demand_current_a)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("PCC voltage and currents must be finite and positive")
    if pcc_voltage_v < 120 or pcc_voltage_v > 69000:
        return None
    ratio = short_circuit_current_a / max_demand_current_a
    if ratio < 20:
        row = (4.0, 2.0, 1.5, 0.6, 0.3, 5.0)
    elif ratio < 50:
        row = (7.0, 3.5, 2.5, 1.0, 0.5, 8.0)
    elif ratio < 100:
        row = (10.0, 4.5, 4.0, 1.5, 0.7, 12.0)
    elif ratio <= 1000:
        # IEEE 519's printed bands leave exactly 1000 ambiguous (the adjacent
        # intervals are <1000 and >1000); use the stricter lower-ratio row.
        row = (12.0, 5.5, 5.0, 2.0, 1.0, 15.0)
    else:
        row = (15.0, 7.0, 6.0, 2.5, 1.4, 20.0)
    return {
        "standard": "IEEE 519-2022 Table 2 (120 V through 69 kV at the PCC)",
        "pcc_voltage_v": pcc_voltage_v,
        "isc_il_ratio": ratio,
        "individual_limits_pct": {"2<=h<11": row[0], "11<=h<17": row[1], "17<=h<23": row[2],
                                  "23<=h<35": row[3], "35<=h<=50": row[4]},
        "tdd_limit_pct": row[5],
        "warning": "PCC screening limit only. UPS terminal THDi is not TDD and cannot prove IEEE 519 compliance.",
    }


def _suggest_topology(req: UPSRequirements) -> tuple[str, list[str]]:
    warnings: list[str] = []
    if req.topology_preference != "auto":
        topology = req.topology_preference
    elif req.required_iec_class == "VFI":
        topology = "transformer-based" if req.requires_isolation or (req.industrial and req.load_type == "inductive") else "transformerless"
    elif req.required_iec_class == "VI":
        topology = "line-interactive"
    else:
        topology = "offline"
    typical = {"VFI": "transformerless or transformer-based double conversion",
               "VI": "line-interactive or equivalent voltage-independent design",
               "VFD": "offline/standby or equivalent voltage/frequency-dependent design"}[req.required_iec_class]
    if req.topology_preference == "auto":
        warnings.append(f"Topology '{topology}' is a requirements-based screening suggestion for IEC {req.required_iec_class}; only the manufacturer's IEC 62040-3 declaration establishes classification.")
    else:
        warnings.append(f"Selected topology '{topology}' must be checked against the manufacturer's IEC 62040-3 declaration; typical {req.required_iec_class} designs are {typical}.")
    if req.requires_isolation and topology != "transformer-based":
        warnings.append("Galvanic isolation is required but the selected/suggested topology is not transformer-based; no product can satisfy both without compatible evidence.")
    if req.required_iec_class == "VFI" and topology in ("line-interactive", "offline"):
        warnings.append(f"Topology '{topology}' is not normally consistent with VFI; require an explicit manufacturer IEC 62040-3 VFI declaration or revise the requirement.")
    return topology, warnings


def _operating_point(product: UPSProduct, load_percent: float) -> UPSOperatingPoint | None:
    matches = [point for point in product.operating_points
               if math.isclose(point.load_percent, load_percent, rel_tol=1e-9, abs_tol=1e-8)
               and point.load_percent >= load_percent]
    return matches[0] if len(matches) == 1 else None


def _overload_evidence(product: UPSProduct, *, kva_pct: float, kw_pct: float,
                       duration_s: float) -> tuple[str, dict[str, Any] | None, str | None]:
    """Return exact overload status without interpolation or extrapolation."""
    if kva_pct <= 100.0 and kw_pct <= 100.0:
        return "not_required", None, None
    # Catalog percentages are normally published to finite precision (for
    # example 125 or 150%).  This tolerance only absorbs arithmetic rounding of
    # that recorded percentage; it is not interpolation between curve points.
    matches = [row for row in product.overload_points
               if math.isclose(row.load_percent, kva_pct, rel_tol=1e-6, abs_tol=1e-4)
               and row.load_percent >= kva_pct
               and row.duration_seconds >= duration_s]
    if len(matches) != 1:
        return "unknown", None, (
            f"No exact manufacturer overload point at {kva_pct:.3f}% kVA for {duration_s:g} s"
        )
    evidence = matches[0]
    if kw_pct > 100.0:
        if evidence.load_kw_percent is None:
            return "unknown", None, (
                f"No published overload kW point for the required {kw_pct:.3f}% kW at {duration_s:g} s"
            )
        if evidence.load_kw_percent < kw_pct:
            return "unknown", None, (
                f"Exact manufacturer overload kW point ({evidence.load_kw_percent:g}%) is below "
                f"required {kw_pct:.3f}% for {duration_s:g} s"
            )
    return "within_exact_published_point", evidence.model_dump(), None


def _evaluate_product(product: UPSProduct, req: UPSRequirements) -> dict[str, Any]:
    reasons: list[str] = []
    base = max(1, math.ceil(req.design_kva / product.rating_kva),
               math.ceil(req.design_kw / product.rating_kw))
    if req.architecture_preference == "monolithic" and base != 1:
        reasons.append("Monolithic architecture requested but multiple base modules are required")
    if req.preferred_module_kva is not None and not math.isclose(product.rating_kva, req.preferred_module_kva):
        reasons.append("Product module rating does not match the legacy/preferred module rating")
    total, buses, surviving = _module_counts(base, req.redundancy)
    normal_pct = req.design_kva / (total * product.rating_kva) * 100.0
    post_kva_pct = req.design_kva / (surviving * product.rating_kva) * 100.0
    post_kw_pct = req.design_kw / (surviving * product.rating_kw) * 100.0
    if post_kva_pct > 100.0 or post_kw_pct > 100.0:
        reasons.append("Post-failure load exceeds continuous kVA or kW rating")

    if IEC_CLASS_RANK[product.iec_class] < IEC_CLASS_RANK[req.required_iec_class]:
        reasons.append(f"Product IEC class {product.iec_class} does not meet required {req.required_iec_class}")
    if req.required_dynamic_class and DYNAMIC_CLASS_RANK[product.iec_dynamic_class] < DYNAMIC_CLASS_RANK[req.required_dynamic_class]:
        reasons.append("Product dynamic performance class does not meet the requirement")
    if req.topology_preference != "auto" and product.topology != req.topology_preference:
        reasons.append("Product topology does not match the requested preference")
    if req.requires_isolation and product.topology != "transformer-based":
        reasons.append("Galvanic isolation requested but product is not transformer-based")
    for label, required, actual in (
        ("input phase", req.input_phases, product.input_phases),
        ("output phase", req.output_phases, product.output_phases),
        ("input voltage", req.input_voltage, product.input_voltage),
        ("output voltage", req.output_voltage, product.output_voltage),
        ("frequency", req.frequency_hz, product.frequency_hz),
    ):
        if not math.isclose(float(required), float(actual), rel_tol=1e-9, abs_tol=1e-9):
            reasons.append(f"Product {label} {actual:g} does not match required {required:g}")
    if req.max_ambient_c > product.max_ambient_c:
        reasons.append("Product maximum ambient rating is below the site requirement")
    if req.altitude_m > product.max_altitude_m:
        reasons.append("Product maximum altitude rating is below the site requirement")
    if req.dc_min_voltage is not None and req.dc_max_voltage is not None:
        if product.battery_dc_min_v is None or product.battery_dc_max_v is None:
            reasons.append("Product battery DC voltage window is not documented")
        elif product.battery_dc_min_v > req.dc_min_voltage or product.battery_dc_max_v < req.dc_max_voltage:
            reasons.append("Product DC voltage window does not cover the battery requirement")
    if req.pulses_preference != "auto" and product.pulses != int(req.pulses_preference):
        reasons.append("Product rectifier pulse count does not match the requested preference")
    if not req.confirm_product_conditions:
        reasons.append("Manufacturer operating conditions have not been explicitly confirmed for the site")

    point = _operating_point(product, normal_pct)
    if point is None:
        reasons.append(f"No exact manufacturer operating point at normal load {normal_pct:.3f}%")
    else:
        if point.efficiency * 100 < req.min_efficiency_pct:
            reasons.append("Manufacturer efficiency is below the specified minimum")
        if point.input_thdi_percent > req.max_input_thdi_pct:
            reasons.append("Manufacturer input THDi exceeds the specified terminal screen limit")

    transient_results: list[dict[str, Any]] = []
    overload_status = "not_required"
    overload_evidence: dict[str, Any] | None = None
    for duty in req.transient_duties:
        kva_pct = duty["kva"] / (surviving * product.rating_kva) * 100.0
        kw_pct = duty["kw"] / (surviving * product.rating_kw) * 100.0
        status, evidence, rejection = _overload_evidence(
            product, kva_pct=kva_pct, kw_pct=kw_pct, duration_s=duty["duration_s"],
        )
        if rejection:
            reasons.append(f"{duty['name']}: {rejection}")
        if status != "not_required":
            if overload_status == "not_required":
                overload_status = status
                overload_evidence = evidence
            elif status == "unknown":
                overload_status = "unknown"
        transient_results.append({
            "source": duty["source"],
            "name": duty["name"],
            "required_kva": duty["kva"],
            "required_kw": duty["kw"],
            "duration_s": duty["duration_s"],
            "kva_load_pct": kva_pct,
            "kw_load_pct": kw_pct,
            "status": status,
            "evidence": evidence,
        })

    metrics = {
        "efficiency_pct": None if point is None else point.efficiency * 100,
        "input_thdi_percent": None if point is None else point.input_thdi_percent,
        "footprint_m2": product.footprint_m2,
        "acquisition_cost": product.acquisition_cost,
        "currency": product.currency,
    }
    return {
        "manufacturer": product.manufacturer,
        "model": product.model,
        "evidence": product.evidence,
        "conditions": product.conditions,
        "eligible": not reasons,
        "rejection_reasons": reasons,
        "module_kva": product.rating_kva,
        "module_kw": product.rating_kw,
        "base_modules": base,
        "total_modules": total,
        "buses": buses,
        "surviving_modules": surviving,
        "installed_kva": total * product.rating_kva,
        "normal_load_pct": normal_pct,
        "post_failure_kva_pct": post_kva_pct,
        "post_failure_kw_pct": post_kw_pct,
        "operating_point": None if point is None else point.model_dump(),
        "overload_status": overload_status,
        "overload_evidence": overload_evidence,
        "transient_duties": transient_results,
        "metrics": metrics,
        "topology": product.topology,
        "iec_class": product.iec_class,
        "iec_dynamic_class": product.iec_dynamic_class,
        "pulses": product.pulses,
    }


def _rank_candidates(candidates: list[dict[str, Any]], priority: str) -> list[dict[str, Any]]:
    eligible = [candidate for candidate in candidates if candidate["eligible"]]
    if priority == "efficiency":
        eligible.sort(key=lambda row: (-(row["metrics"]["efficiency_pct"] or 0), row["installed_kva"], row["manufacturer"], row["model"]))
    elif priority == "footprint":
        eligible.sort(key=lambda row: (row["metrics"]["footprint_m2"] if row["metrics"]["footprint_m2"] is not None else math.inf,
                                       row["installed_kva"], row["manufacturer"], row["model"]))
    elif priority == "cost":
        eligible.sort(key=lambda row: (row["metrics"]["acquisition_cost"] if row["metrics"]["acquisition_cost"] is not None else math.inf,
                                       row["installed_kva"], row["manufacturer"], row["model"]))
    else:
        def balanced_key(row: dict[str, Any]) -> tuple:
            efficiency = row["metrics"]["efficiency_pct"]
            footprint = row["metrics"]["footprint_m2"]
            cost = row["metrics"]["acquisition_cost"]
            return (row["installed_kva"], -(efficiency or 0), footprint if footprint is not None else math.inf,
                    cost if cost is not None else math.inf, row["manufacturer"], row["model"])
        eligible.sort(key=balanced_key)
    for index, candidate in enumerate(eligible, start=1):
        candidate["rank"] = index
    return eligible + [candidate for candidate in candidates if not candidate["eligible"]]


def size_ups(requirements: UPSRequirements, products: list[UPSProduct] | None = None) -> dict[str, Any]:
    """Size the UPS power path from load, autonomy and explicit requirements."""
    req = requirements
    screen = _screen_configuration(req)
    topology, warnings = _suggest_topology(req)
    if req.required_dynamic_class is not None:
        warnings.append(
            "Dynamic-class screening compares only the entered single digit; IEC 62040-3 performance "
            "classification also uses the mode-change/linear-load performance code. Confirm the complete "
            "manufacturer declaration and required load classes."
        )
    if req.pulses_preference == "auto":
        pulses = 6
        warnings.append("Rectifier pulse count is a 6-pulse placeholder for battery/report compatibility; select it from manufacturer THDi data, not from load alone.")
    else:
        pulses = int(req.pulses_preference)
    if req.autonomy_total_minutes > 0:
        warnings.append("Autonomy sizes the battery and charger; it does not increase the UPS power rating once the load is known.")
    for duty in req.inrush_duties:
        relation = "above" if duty["kva"] > req.design_kva else "at or below"
        warnings.append(
            f"Inrush event '{duty['name']}' derives {duty['kva']:.3f} kVA / {duty['kw']:.3f} kW "
            f"from {duty['aggregate_current_a']:g} A for {duty['duration_s']:g} s at PF {duty['power_factor']:g}; "
            f"this is {relation} continuous design kVA. Exact manufacturer overload evidence is required when the "
            "surviving continuous kVA or kW rating is exceeded."
        )
    governing_transient = req.governing_transient
    derate_factor = screen["site_derating"]["combined_factor"]
    if derate_factor < 1.0:
        warnings.append(
            f"Site screen derates frame capacity to {derate_factor * 100:.1f}% of nameplate "
            f"({screen['site_derating']['basis']}); design demand is grossed up to "
            f"{screen['derated_demand_kva']:.2f} kVA / {screen['derated_demand_kw']:.2f} kW. "
            "This generic screen never replaces the manufacturer derating curves."
        )
    if req.load_pf_leading:
        warnings.append(
            "Leading power-factor load declared: verify the frame kW rating and any leading-PF "
            "derating or capacitive-load limit with the manufacturer; the generic kVA/kW screen "
            "does not prove capacitive-load capability."
        )
    if screen["governing_capacity"] == "kW":
        warnings.append(
            f"Active power governs the frame screen: {screen['base_modules_kw']} base module(s) are needed "
            f"for {req.design_kw:.2f} kW at frame output PF {req.frame_output_pf:g} versus "
            f"{screen['base_modules_kva']} for {req.design_kva:.2f} kVA. Neither the kVA nor the kW "
            "nameplate rating may be exceeded."
        )
    gov_kva_nameplate_pct = governing_transient["kva"] / screen["surviving_kva"] * 100.0
    gov_kw_nameplate_pct = governing_transient["kw"] / screen["surviving_kw"] * 100.0
    gov_kva_pct = governing_transient["kva"] / screen["surviving_kva_site"] * 100.0
    gov_kw_pct = governing_transient["kw"] / screen["surviving_kw_site"] * 100.0
    screen["governing_transient_pct_surviving_kw"] = gov_kw_nameplate_pct
    screen["governing_transient_pct_surviving_nameplate"] = max(gov_kva_nameplate_pct, gov_kw_nameplate_pct)
    screen["governing_transient_pct_surviving_site"] = gov_kva_pct
    screen["governing_transient_pct_surviving_site_kw"] = gov_kw_pct
    transient_duties = req.transient_duties or [governing_transient]
    duty_screens = []
    for duty in transient_duties:
        kva_pct_site = duty["kva"] / screen["surviving_kva_site"] * 100.0
        kw_pct_site = duty["kw"] / screen["surviving_kw_site"] * 100.0
        kva_pct_nameplate = duty["kva"] / screen["surviving_kva"] * 100.0
        kw_pct_nameplate = duty["kw"] / screen["surviving_kw"] * 100.0
        duty_screens.append({
            "name": duty["name"], "source": duty["source"],
            "duration_s": duty["duration_s"], "kva": duty["kva"], "kw": duty["kw"],
            "kva_load_pct_site": kva_pct_site, "kw_load_pct_site": kw_pct_site,
            "kva_load_pct_nameplate": kva_pct_nameplate,
            "kw_load_pct_nameplate": kw_pct_nameplate,
            "worst_site_loading_pct": max(kva_pct_site, kw_pct_site),
        })
    for duty_screen in duty_screens:
        duty_screen["generic_overload_screen"] = generic_overload_screen(
            duty_screen["worst_site_loading_pct"], duty_screen["duration_s"],
        )
    screen["transient_duty_screens"] = duty_screens
    overload_duty = max(duty_screens, key=lambda row: (row["worst_site_loading_pct"], row["duration_s"]))
    gov_screen = generic_overload_screen(
        overload_duty["worst_site_loading_pct"], overload_duty["duration_s"],
    )
    screen["generic_overload_governing_duty"] = overload_duty
    screen["generic_overload_screen"] = gov_screen
    exceeded_duties = [row for row in duty_screens
                       if row["kva_load_pct_site"] > 100.0 or row["kw_load_pct_site"] > 100.0]
    if exceeded_duties:
        warnings.append(
            f"Transient '{overload_duty['name']}' reaches "
            f"{overload_duty['kva_load_pct_site']:.1f}% of surviving site-derated kVA and "
            f"{overload_duty['kw_load_pct_site']:.1f}% of surviving site-derated kW. "
            f"Generic overload screen: {gov_screen['detail']}. The mathematical frame screen never proves "
            "overload or inrush capability; exact manufacturer overload evidence is required."
        )

    harmonic_limits = None
    if req.pcc_voltage_v is not None and req.pcc_short_circuit_current_a is not None and req.pcc_max_demand_current_a is not None:
        harmonic_limits = ieee519_current_limits(
            pcc_voltage_v=req.pcc_voltage_v,
            short_circuit_current_a=req.pcc_short_circuit_current_a,
            max_demand_current_a=req.pcc_max_demand_current_a,
        )
        if harmonic_limits is None:
            warnings.append("IEEE 519 Table 2 is not implemented for the entered PCC voltage; use the applicable standard table and utility requirements.")
        else:
            warnings.append(harmonic_limits["warning"])

    required_data = [
        "Manufacturer continuous kVA and kW ratings at site voltage, frequency, ambient and altitude",
        "IEC 62040-3 classification declaration and dynamic performance",
        "Exact efficiency/input-PF/THDi operating points at the calculated normal load",
        "Overload curve for every peak and inrush event, including exact kVA/kW percentage, duration, recovery, input current/PF/efficiency and post-failure duty",
        "Battery DC voltage/current window, high-rate discharge capability and charger/recharge compatibility",
        "PCC harmonic study and utility limits where IEEE 519 applies",
    ]
    result: dict[str, Any] = {
        "status": "frame-screen-only",
        "product_backed": False,
        "requirements": req.model_dump(mode="json"),
        "demand": {
            "connected_load_kva": req.load_kva,
            "growth_margin_pct": req.growth_margin_pct,
            "design_load_kva": req.design_kva,
            "design_load_kw": req.design_kw,
            "equivalent_power_factor": req.output_power_factor,
            "peak_load_kva": req.peak_required_kva,
            "peak_duration_s": req.peak_required_duration_s,
            "inrush_events": req.inrush_duties,
            "transient_duties": req.transient_duties,
            "governing_transient_kva": governing_transient["kva"],
            "governing_transient_kw": governing_transient["kw"],
            "governing_transient_duration_s": governing_transient["duration_s"],
            "governing_transient_source": governing_transient["source"],
            "governing_transient_name": governing_transient["name"],
            "autonomy_minutes": req.autonomy_total_minutes,
            "autonomy_effect": "Battery/charger sizing only; UPS power rating is governed by load and duty requirements",
        },
        "screen": screen,
        "selected": screen,
        "suggested_topology": topology,
        "suggested_pulses": pulses,
        "harmonic_limits": harmonic_limits,
        "ranked_products": [],
        "required_manufacturer_data": required_data,
        "warnings": warnings,
        "calculations": [
            {"item": "Design apparent power", "formula": "S_design = S_load × (1 + growth margin)", "value": req.design_kva, "unit": "kVA"},
            {"item": "Design active power", "formula": "P_design = S_design × output power factor", "value": req.design_kw, "unit": "kW"},
            {"item": "Required peak duty", "formula": "S_peak = entered peak, or S_design if no peak", "value": req.peak_required_kva, "unit": "kVA"},
            {"item": "Governing transient duty", "formula": "max(continuous design, entered peak, all current-derived inrush events)", "value": governing_transient["kva"], "unit": "kVA"},
            {"item": "Governing transient duration", "formula": "Duration associated with the governing kVA duty", "value": governing_transient["duration_s"], "unit": "s"},
            {"item": "Site derating factor", "formula": "altitude factor × temperature factor (generic frame screen)", "value": screen["site_derating"]["combined_factor"], "unit": "×"},
            {"item": "Derated design demand", "formula": "S_design / site derating factor", "value": screen["derated_demand_kva"], "unit": "kVA"},
            {"item": "Derated design active power", "formula": "P_design / site derating factor", "value": screen["derated_demand_kw"], "unit": "kW"},
            {"item": "Frame kW rating", "formula": "module kVA × frame output PF", "value": screen["module_kw"], "unit": "kW"},
            {"item": "Installed UPS capacity", "formula": "N_installed = total modules × module kVA", "value": screen["installed_kva"], "unit": "kVA"},
            {"item": "Installed UPS active capacity", "formula": "N_installed,kW = total modules × module kW", "value": screen["installed_kw"], "unit": "kW"},
            {"item": "Normal UPS loading", "formula": "S_design / N_installed × 100", "value": screen["normal_load_pct"], "unit": "%"},
            {"item": "Normal UPS active loading", "formula": "P_design / N_installed,kW × 100", "value": screen["normal_load_kw_pct"], "unit": "%"},
            {"item": "Post-failure UPS loading", "formula": "S_design / surviving capacity × 100", "value": screen["post_failure_load_pct"], "unit": "%"},
            {"item": "Post-failure UPS active loading", "formula": "P_design / surviving kW capacity × 100", "value": screen["post_failure_load_kw_pct"], "unit": "%"},
        ],
    }
    for duty in req.inrush_duties:
        result["calculations"].extend([
            {
                "item": f"Inrush '{duty['name']}' apparent power",
                "formula": "S = phase factor × V_output × I_aggregate / 1000",
                "value": duty["kva"], "unit": "kVA",
            },
            {
                "item": f"Inrush '{duty['name']}' active power",
                "formula": "P = S_inrush × startup PF",
                "value": duty["kw"], "unit": "kW",
            },
        ])

    if products:
        evaluated = [_evaluate_product(product, req) for product in products]
        ranking_priority = req.selection_priority
        if ranking_priority == "cost":
            currencies = {candidate["metrics"]["currency"] for candidate in evaluated if candidate["metrics"]["acquisition_cost"] is not None}
            if len(currencies) > 1:
                warnings.append("Acquisition costs use multiple currencies; cost ranking was not used. Convert to one currency or choose another ranking priority.")
                ranking_priority = "balanced"
        ranked = _rank_candidates(evaluated, ranking_priority)
        result["ranked_products"] = ranked
        eligible = [candidate for candidate in ranked if candidate["eligible"]]
        if eligible:
            selected = eligible[0]
            result["status"] = "product-backed"
            result["product_backed"] = True
            result["selected"] = selected
            result["selection_basis"] = f"Ranked eligible source-identified products by {ranking_priority}; no unverified performance was substituted"
            result["warnings"].append("Product-backed screening still requires current datasheet confirmation, site conditions, harmonic study and engineering review.")
        else:
            result["status"] = "no-eligible-product"
            result["warnings"].append("No imported product satisfies every explicit requirement with exact manufacturer evidence; the mathematical frame screen is retained.")
    elif req.require_product_evidence:
        result["warnings"].append("No UPS product catalog was supplied. This is a frame screen, not a manufacturer product recommendation.")
    return result
