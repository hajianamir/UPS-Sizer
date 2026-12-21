"""Protective device coordination (relay & breaker) screening engine.

Implements IEC 60255-151 IDMT curves, IEEE C37.112 inverse-time curves,
definite-time and generic fuse/LV breaker screening curves, IEEE 242-2001
Table 15-3 CTI matrix, full fault-range CTI sweep (catching curve crossings),
pickup load/sensitivity checks, and minimum upstream TMS/TD solver.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "protection_devices.json"
DISCLAIMER = "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."

DeviceType = Literal["fuse", "lv_breaker", "electromechanical_relay", "static_relay"]
CurveCode = Literal[
    "IEC_SI",
    "IEC_VI",
    "IEC_EI",
    "IEC_LTI",
    "IEEE_MI",
    "IEEE_VI",
    "IEEE_EI",
    "DEFINITE_TIME",
    "GENERIC_FUSE",
    "GENERIC_LVCB",
]


class DeviceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = "Device"
    device_type: DeviceType = "static_relay"
    curve: CurveCode = "IEC_SI"
    pickup_a: float = Field(gt=0, le=200000)
    tms_or_td: float = Field(default=0.2, gt=0, le=20.0)
    definite_time_s: float = Field(default=0.5, gt=0, le=60.0)
    inst_pickup_a: float | None = Field(default=None, gt=0, le=500000)
    inst_time_s: float = Field(default=0.03, gt=0, le=5.0)
    breaker_icu_ka: float | None = Field(default=None, gt=0, le=300)


class ProtectionCoordinationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Protection coordination"
    pair_id: str = "PC-001"
    system_voltage_v: float = Field(default=11000.0, gt=0, le=500000)
    max_load_current_a: float = Field(default=250.0, gt=0, le=100000)
    fault_min_a: float = Field(default=1200.0, gt=0, le=500000)
    fault_max_a: float = Field(default=6000.0, gt=0, le=500000)
    cti_override_s: float | None = Field(default=None, ge=0.0, le=5.0)
    sweep_points: int = Field(default=60, ge=10, le=500)
    downstream: DeviceSpec = Field(
        default_factory=lambda: DeviceSpec(
            name="Feeder R2 (Downstream)",
            device_type="static_relay",
            curve="IEC_EI",
            pickup_a=400.0,
            tms_or_td=0.20,
        )
    )
    upstream: DeviceSpec = Field(
        default_factory=lambda: DeviceSpec(
            name="Incomer R1 (Upstream)",
            device_type="static_relay",
            curve="IEC_SI",
            pickup_a=600.0,
            tms_or_td=0.25,
        )
    )

    @model_validator(mode="after")
    def validate_fault_range(self):
        if self.fault_min_a > self.fault_max_a:
            raise ValueError("fault_min_a must be less than or equal to fault_max_a")
        return self


@lru_cache(maxsize=1)
def load_protection_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def curve_trip_time(device: DeviceSpec, current_a: float, catalog: dict | None = None) -> float | None:
    """Compute operating time (s) for a device at fault current `current_a`, or None if no trip."""
    data = catalog or load_protection_catalog()
    spec = data["curves"][device.curve]
    m = current_a / device.pickup_a
    if m <= 1.0:
        return None
    family = spec["family"]
    if family == "iec":
        base_t = device.tms_or_td * float(spec["k"]) / (m ** float(spec["alpha"]) - 1.0)
    elif family == "ieee":
        base_t = device.tms_or_td * (float(spec["b"]) + float(spec["k"]) / (m ** float(spec["alpha"]) - 1.0))
    elif family == "dt":
        base_t = device.definite_time_s
    elif family == "generic_i2t":
        base_t = max(float(spec["min_time_s"]), device.tms_or_td * float(spec["k"]) / (m ** float(spec["alpha"]) - 1.0))
    else:
        raise ValueError(f"Unsupported curve family: {family}")

    if device.inst_pickup_a is not None and current_a >= device.inst_pickup_a:
        return min(base_t, device.inst_time_s)
    return base_t


def _lookup_table_cti(down_type: DeviceType, up_type: DeviceType, catalog: dict) -> tuple[float, bool]:
    raw = catalog["cti_table_s"][down_type][up_type]
    if raw is None:
        return 0.05, True  # Clear-space screening floor
    return float(raw), False


def _unit_curve_time(curve_spec: dict, m: float) -> float | None:
    if m <= 1.0:
        return None
    family = curve_spec["family"]
    if family == "iec":
        return float(curve_spec["k"]) / (m ** float(curve_spec["alpha"]) - 1.0)
    if family == "ieee":
        return float(curve_spec["b"]) + float(curve_spec["k"]) / (m ** float(curve_spec["alpha"]) - 1.0)
    if family == "generic_i2t":
        return float(curve_spec["k"]) / (m ** float(curve_spec["alpha"]) - 1.0)
    return None


def size_protection_coordination(cfg: ProtectionCoordinationInput, catalog: dict | None = None) -> dict:
    """Evaluate selectivity/CTI across the full fault range and check sensitivity & load margins."""
    data = catalog or load_protection_catalog()
    table_cti_s, is_clear_space = _lookup_table_cti(cfg.downstream.device_type, cfg.upstream.device_type, data)
    required_cti_s = table_cti_s if cfg.cti_override_s is None else cfg.cti_override_s

    # Logarithmic current sweep covering [fault_min, fault_max]
    if cfg.fault_min_a == cfg.fault_max_a:
        currents = [cfg.fault_min_a]
    else:
        log_min = math.log10(cfg.fault_min_a)
        log_max = math.log10(cfg.fault_max_a)
        currents = [10.0 ** (log_min + (log_max - log_min) * i / (cfg.sweep_points - 1)) for i in range(cfg.sweep_points)]

    # Build TCC curve rows & find worst-case CTI
    tcc_rows = []
    min_cti_s = float("inf")
    critical_current_a = None
    crossing_detected = False
    both_trip_count = 0

    up_spec = data["curves"][cfg.upstream.curve]
    recommended_min_tms = None
    if up_spec["family"] in ("iec", "ieee", "generic_i2t"):
        max_req_tms = 0.0
    else:
        max_req_tms = None

    for current in currents:
        t_down = curve_trip_time(cfg.downstream, current, data)
        t_up = curve_trip_time(cfg.upstream, current, data)
        delta_t = None
        if t_down is not None and t_up is not None:
            both_trip_count += 1
            delta_t = t_up - t_down
            if delta_t < min_cti_s:
                min_cti_s = delta_t
                critical_current_a = current
            if delta_t <= 0.0:
                crossing_detected = True
            if max_req_tms is not None:
                unit_t = _unit_curve_time(up_spec, current / cfg.upstream.pickup_a)
                if unit_t and unit_t > 0:
                    req_tms = (t_down + required_cti_s) / unit_t
                    if req_tms > max_req_tms:
                        max_req_tms = req_tms
        tcc_rows.append({
            "current_a": round(current, 2),
            "t_downstream_s": round(t_down, 5) if t_down is not None else None,
            "t_upstream_s": round(t_up, 5) if t_up is not None else None,
            "cti_s": round(delta_t, 5) if delta_t is not None else None,
        })

    if both_trip_count == 0:
        min_cti_s = None  # type: ignore[assignment]
        cti_pass = False
    else:
        cti_pass = (not crossing_detected) and (min_cti_s >= required_cti_s)

    if max_req_tms is not None and max_req_tms > 0:
        recommended_min_tms = max_req_tms

    # Specific endpoint values for audit clarity
    t_down_min_f = curve_trip_time(cfg.downstream, cfg.fault_min_a, data)
    t_up_min_f = curve_trip_time(cfg.upstream, cfg.fault_min_a, data)
    t_down_max_f = curve_trip_time(cfg.downstream, cfg.fault_max_a, data)
    t_up_max_f = curve_trip_time(cfg.upstream, cfg.fault_max_a, data)
    cti_at_min_f = (t_up_min_f - t_down_min_f) if (t_up_min_f is not None and t_down_min_f is not None) else None
    cti_at_max_f = (t_up_max_f - t_down_max_f) if (t_up_max_f is not None and t_down_max_f is not None) else None

    # Load margin, fault sensitivity, and breaker interrupting checks
    down_load_ratio = cfg.downstream.pickup_a / cfg.max_load_current_a
    up_load_ratio = cfg.upstream.pickup_a / cfg.max_load_current_a
    down_sens_ratio = cfg.fault_min_a / cfg.downstream.pickup_a
    up_sens_ratio = cfg.fault_min_a / cfg.upstream.pickup_a

    load_margin_ok = down_load_ratio >= 1.25 and up_load_ratio >= 1.25
    sensitivity_ok = down_sens_ratio >= 1.5 and up_sens_ratio >= 1.5
    icu_ok = True
    fault_max_ka = cfg.fault_max_a / 1000.0
    if cfg.downstream.breaker_icu_ka is not None and fault_max_ka > cfg.downstream.breaker_icu_ka:
        icu_ok = False
    if cfg.upstream.breaker_icu_ka is not None and fault_max_ka > cfg.upstream.breaker_icu_ka:
        icu_ok = False

    overall_pass = bool(cti_pass and sensitivity_ok and icu_ok)

    warnings = [DISCLAIMER]
    if cfg.downstream.curve.startswith("GENERIC_") or cfg.upstream.curve.startswith("GENERIC_"):
        warnings.append("Generic fuse/LV-breaker curve is illustrative only — substitute manufacturer TCC band before final coordination.")
    if is_clear_space and cfg.cti_override_s is None:
        warnings.append("IEEE 242 Table 15-3 specifies 'CS' (clear space) for this device pair; a 0.05 s screening floor is applied. For fuse-fuse pairs, check the 75% minimum-melt rule.")
    if cfg.cti_override_s is not None and cfg.cti_override_s < table_cti_s:
        warnings.append(f"Entered CTI override ({cfg.cti_override_s:.2f} s) is below IEEE 242 Table 15-3 reference ({table_cti_s:.2f} s).")
    if both_trip_count == 0:
        warnings.append("One or both devices do not pick up inside the specified fault-current range.")
    if crossing_detected:
        warnings.append(
            f"Curve crossing / miscoordination detected! Upstream trips before downstream inside fault range "
            f"(worst Δt = {min_cti_s:.3f} s at {critical_current_a:.0f} A)."
        )
    elif not cti_pass and min_cti_s is not None:
        warnings.append(
            f"Minimum CTI ({min_cti_s:.3f} s at {critical_current_a:.0f} A) is below required {required_cti_s:.2f} s."
        )
    if recommended_min_tms is not None and not cti_pass:
        warnings.append(
            f"Estimated minimum upstream TMS/TD to achieve {required_cti_s:.2f} s CTI across evaluated range: {recommended_min_tms:.3f}."
        )
    if not load_margin_ok:
        warnings.append(
            f"Pickup load margin below recommended 1.25× (downstream={down_load_ratio:.2f}×, upstream={up_load_ratio:.2f}×)."
        )
    if not sensitivity_ok:
        warnings.append(
            f"Fault sensitivity ratio (I_fault_min / I_pickup) below recommended 1.5× "
            f"(downstream={down_sens_ratio:.2f}×, upstream={up_sens_ratio:.2f}×)."
        )
    if not icu_ok:
        warnings.append("Maximum fault current exceeds breaker interrupting capacity (Icu) for one or both devices.")

    calculations = [
        {"item": "IEEE 242 Table 15-3 CTI", "formula": f"{cfg.downstream.device_type} → {cfg.upstream.device_type}", "value": table_cti_s, "unit": "s"},
        {"item": "Applied required CTI", "formula": "override or Table 15-3", "value": required_cti_s, "unit": "s"},
        {"item": "Downstream time @ I_min", "formula": cfg.downstream.curve, "value": round(t_down_min_f, 4) if t_down_min_f is not None else "No trip", "unit": "s"},
        {"item": "Upstream time @ I_min", "formula": cfg.upstream.curve, "value": round(t_up_min_f, 4) if t_up_min_f is not None else "No trip", "unit": "s"},
        {"item": "CTI @ I_fault_min", "formula": "t_up - t_down", "value": round(cti_at_min_f, 4) if cti_at_min_f is not None else "N/A", "unit": "s"},
        {"item": "Downstream time @ I_max", "formula": cfg.downstream.curve, "value": round(t_down_max_f, 4) if t_down_max_f is not None else "No trip", "unit": "s"},
        {"item": "Upstream time @ I_max", "formula": cfg.upstream.curve, "value": round(t_up_max_f, 4) if t_up_max_f is not None else "No trip", "unit": "s"},
        {"item": "CTI @ I_fault_max", "formula": "t_up - t_down", "value": round(cti_at_max_f, 4) if cti_at_max_f is not None else "N/A", "unit": "s"},
        {"item": "Worst-case (minimum) CTI", "formula": "min(t_up - t_down) over sweep", "value": round(min_cti_s, 4) if min_cti_s is not None else "N/A", "unit": "s"},
        {"item": "Critical fault current", "formula": "I at min CTI", "value": round(critical_current_a, 1) if critical_current_a is not None else "N/A", "unit": "A"},
        {"item": "Downstream load margin", "formula": "I_pickup / I_load_max", "value": round(down_load_ratio, 2), "unit": "×"},
        {"item": "Upstream load margin", "formula": "I_pickup / I_load_max", "value": round(up_load_ratio, 2), "unit": "×"},
        {"item": "Downstream sensitivity", "formula": "I_fault_min / I_pickup", "value": round(down_sens_ratio, 2), "unit": "×"},
        {"item": "Upstream sensitivity", "formula": "I_fault_min / I_pickup", "value": round(up_sens_ratio, 2), "unit": "×"},
    ]
    if recommended_min_tms is not None:
        calculations.append({"item": "Recommended min upstream TMS/TD", "formula": "max((t_down + CTI)/t_unit)", "value": round(recommended_min_tms, 3), "unit": "-"})

    assumptions = [
        "Ideal IEC 60255-151 / IEEE C37.112 equations without CT saturation, relay reset delay, or breaker contact-bounce modeling.",
        "Phase overcurrent coordination only; do not mix phase and earth-fault (50N/51N) curves on a single pair check.",
        "CTI Table 15-3 assumes field-tested, calibrated relays with a 5-cycle circuit breaker.",
    ]
    references = [
        "IEEE Std 242-2001 (Buff Book) Table 15-2 & Table 15-3 (https://pacbasics.org/understanding-time-current-curves/)",
        "CSE Magazine selective coordination summary (https://www.csemag.com/articles/following-selective-coordination-best-practices/)",
        "Voltenertec curve-crossing analysis (https://voltenertec.com/en/ocr-ocgr-protection-coordination-curve-crossing-en/)",
        "IEC 60255-151 & IEEE C37.112 constants (https://procalclab.com/overcurrent-relay-calculation-setting-tool)",
        "Research dossier: research/protection_coordination.md",
    ]
    schedule = [
        {
            "role": "Downstream",
            "name": cfg.downstream.name,
            "type": cfg.downstream.device_type,
            "curve": cfg.downstream.curve,
            "pickup_a": cfg.downstream.pickup_a,
            "tms_or_td": cfg.downstream.tms_or_td,
            "t_min_f_s": round(t_down_min_f, 3) if t_down_min_f is not None else "No trip",
            "t_max_f_s": round(t_down_max_f, 3) if t_down_max_f is not None else "No trip",
        },
        {
            "role": "Upstream",
            "name": cfg.upstream.name,
            "type": cfg.upstream.device_type,
            "curve": cfg.upstream.curve,
            "pickup_a": cfg.upstream.pickup_a,
            "tms_or_td": cfg.upstream.tms_or_td,
            "t_min_f_s": round(t_up_min_f, 3) if t_up_min_f is not None else "No trip",
            "t_max_f_s": round(t_up_max_f, 3) if t_up_max_f is not None else "No trip",
        },
    ]
    return {
        "module": "protection_coordination",
        "disclaimer": DISCLAIMER,
        "inputs": cfg.model_dump(mode="json"),
        "table_cti_s": table_cti_s,
        "is_clear_space": is_clear_space,
        "required_cti_s": required_cti_s,
        "min_cti_s": min_cti_s,
        "critical_current_a": critical_current_a,
        "cti_at_min_fault_s": cti_at_min_f,
        "cti_at_max_fault_s": cti_at_max_f,
        "crossing_detected": crossing_detected,
        "recommended_min_tms": recommended_min_tms,
        "downstream_load_margin": down_load_ratio,
        "upstream_load_margin": up_load_ratio,
        "downstream_sensitivity": down_sens_ratio,
        "upstream_sensitivity": up_sens_ratio,
        "load_margin_ok": load_margin_ok,
        "sensitivity_ok": sensitivity_ok,
        "icu_ok": icu_ok,
        "cti_pass": cti_pass,
        "pass": overall_pass,
        "sizing_curve": tcc_rows,
        "schedule": schedule,
        "bom": [],
        "calculations": calculations,
        "assumptions": assumptions,
        "references": references,
        "warnings": warnings,
    }


calculate_protection_coordination = size_protection_coordination
