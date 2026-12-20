"""Cable screening engine; catalog values are illustrative, not code tables."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "cables.json"
CircuitType = Literal["ac_single", "ac_three", "dc_unipolar", "dc_bipolar"]


class CableInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Cable sizing"
    circuit_id: str = "C-001"
    circuit_type: CircuitType = "ac_three"
    voltage_v: float = Field(default=400, gt=0, le=100000)
    frequency_hz: float = Field(default=50, gt=0, le=400)
    load_basis: Literal["current", "kw", "kva"] = "current"
    load_current_a: float = Field(default=100, gt=0, le=100000)
    load_kw: float | None = Field(default=None, gt=0, le=1e8)
    load_kva: float | None = Field(default=None, gt=0, le=1e8)
    power_factor: float = Field(default=0.85, gt=0.05, le=1)
    length_m: float = Field(default=50, gt=0, le=100000)
    conductor: Literal["copper", "aluminium"] = "copper"
    insulation: Literal["PVC", "XLPE", "EPR"] = "XLPE"
    installation_method: Literal["A1", "A2", "B1", "B2", "C", "D1", "D2", "E", "F", "G"] = "C"
    ambient_c: float = Field(default=30, ge=0, le=70)
    grouped_circuits: int = Field(default=1, ge=1, le=20)
    soil_resistivity_k_m_w: float = Field(default=2.5, gt=0.1, le=5)
    steady_drop_limit_pct: float = Field(default=3, gt=0, le=20)
    motor_start_multiplier: float | None = Field(default=None, gt=1, le=15)
    motor_start_current_a: float | None = Field(default=None, gt=0, le=100000)
    start_drop_limit_pct: float = Field(default=15, gt=0, le=50)
    minimum_motor_terminal_pct: float = Field(default=85, gt=0, le=100)

    @model_validator(mode="after")
    def one_start_basis(self):
        if self.load_basis == "kw" and self.load_kw is None:
            raise ValueError("Enter load power in kW")
        if self.load_basis == "kva" and self.load_kva is None:
            raise ValueError("Enter load apparent power in kVA")
        if self.motor_start_multiplier is not None and self.motor_start_current_a is not None:
            raise ValueError("Specify starting-current multiplier or direct starting current, not both")
        if self.circuit_type.startswith("dc_") and self.load_basis == "kva":
            raise ValueError("kVA is not a valid load basis for DC circuits; enter kW or current")
        if self.circuit_type.startswith("dc_") and self.frequency_hz != 50:
            # Frequency is not used for DC; keep the field benign and make this explicit.
            pass
        return self


@lru_cache(maxsize=1)
def load_cable_catalog() -> dict:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return data


def _factors(cfg: CableInput) -> dict[str, float]:
    # IEC reference is 30 °C air; apply insulation thermal limit approximation.
    conductor_limit = 70 if cfg.insulation == "PVC" else 90
    ambient_factor = math.sqrt(max(0.01, (conductor_limit - cfg.ambient_c) / (conductor_limit - 30)))
    if cfg.ambient_c < 30:
        ambient_factor = min(1.35, ambient_factor)
    grouping = {1: 1.0, 2: .80, 3: .70, 4: .65, 5: .60, 6: .57,
                7: .54, 8: .52, 9: .50}.get(cfg.grouped_circuits, max(.38, .50 - .012*(cfg.grouped_circuits-9)))
    soil = 1.0
    if cfg.installation_method in ("D1", "D2"):
        # Approximate average factors referenced to 2.5 K·m/W; site-specific thermal analysis required.
        soil = min(1.35, max(.80, math.sqrt(2.5 / cfg.soil_resistivity_k_m_w)))
    return {"ambient": ambient_factor, "grouping": grouping, "soil": soil}


def _voltage_drop(cfg: CableInput, row: dict, current_a: float) -> float:
    r_key = "r_cu_ohm_km_at_90c" if cfg.conductor == "copper" else "r_al_ohm_km_at_90c"
    r = row[r_key]
    x = row["x_ohm_km"] if cfg.circuit_type.startswith("ac_") else 0.0
    length_km = cfg.length_m / 1000
    if cfg.circuit_type == "ac_three":
        return math.sqrt(3) * current_a * length_km * (r * cfg.power_factor + x * math.sqrt(1-cfg.power_factor**2))
    if cfg.circuit_type == "ac_single":
        return 2 * current_a * length_km * (r * cfg.power_factor + x * math.sqrt(1-cfg.power_factor**2))
    if cfg.circuit_type in ("dc_unipolar", "dc_bipolar"):
        # Both DC circuit types use one-way route length and conductor
        # resistance per core; load current returns through the other core.
        return 2 * current_a * length_km * r
    raise ValueError(f"Unsupported circuit type: {cfg.circuit_type}")


def effective_load_current(cfg: CableInput) -> float:
    if cfg.load_basis == "current":
        return cfg.load_current_a
    power = (cfg.load_kw or 0) * 1000 if cfg.load_basis == "kw" else (cfg.load_kva or 0) * 1000
    if cfg.circuit_type == "ac_three":
        return power / (math.sqrt(3) * cfg.voltage_v * (cfg.power_factor if cfg.load_basis == "kw" else 1))
    if cfg.circuit_type == "ac_single":
        return power / (cfg.voltage_v * (cfg.power_factor if cfg.load_basis == "kw" else 1))
    return power / cfg.voltage_v


def size_cable(cfg: CableInput, catalog: dict | None = None) -> dict:
    """Choose first catalog conductor meeting ampacity, steady drop and optional start voltage."""
    data = catalog or load_cable_catalog()
    rows = data["sizes"]
    factors = _factors(cfg)
    current_a = effective_load_current(cfg)
    amp_key = "ampacity_cu_a" if cfg.conductor == "copper" else "ampacity_al_a"
    factor = factors["ambient"] * factors["grouping"] * factors["soil"]
    start_a = cfg.motor_start_current_a or (current_a * cfg.motor_start_multiplier if cfg.motor_start_multiplier else None)
    evaluated = []
    for row in rows:
        ampacity = row[amp_key][cfg.installation_method] * factor
        steady_v = _voltage_drop(cfg, row, current_a)
        steady_pct = 100 * steady_v / cfg.voltage_v
        start_v = _voltage_drop(cfg, row, start_a) if start_a else None
        start_pct = 100 * start_v / cfg.voltage_v if start_v is not None else None
        meets_amp = ampacity >= current_a
        meets_drop = steady_pct <= cfg.steady_drop_limit_pct
        meets_start = start_pct is None or (start_pct <= cfg.start_drop_limit_pct and 100-start_pct >= cfg.minimum_motor_terminal_pct)
        evaluated.append((row, ampacity, steady_v, steady_pct, start_v, start_pct, meets_amp, meets_drop, meets_start))
    amp_only = next((x for x in evaluated if x[6]), None)
    chosen = next((x for x in evaluated if x[6] and x[7] and x[8]), None)
    fallback = evaluated[-1]
    selected = chosen or fallback
    row, ampacity, steady_v, steady_pct, start_v, start_pct, meets_amp, meets_drop, meets_start = selected
    warnings = ["Catalog ampacity values are screening interpolations, not certified IEC/NEC tabulations."]
    if not chosen:
        warnings.append("No standard cable in the embedded catalog satisfies all requested ampacity and voltage-drop checks.")
    if start_a is None:
        warnings.append("Motor starting voltage drop was not checked; no starting current was entered.")
    elif not meets_start:
        warnings.append("Starting voltage-drop/minimum terminal-voltage check fails at the largest catalog size.")
    if cfg.installation_method in ("D1", "D2"):
        warnings.append("Buried-cable soil/grouping corrections are simplified; use a route-specific thermal calculation.")
    ampacity_only_size = amp_only[0]["mm2"] if amp_only else None
    calcs = [
        {"item":"Derated ampacity","formula":"Ibase × Kθ × Kg × Ks","value":ampacity,"unit":"A"},
        {"item":"Steady voltage drop","formula":"circuit topology × I × L × (R cosφ + X sinφ), or DC I·R","value":steady_v,"unit":"V"},
        {"item":"Steady voltage drop percent","formula":"100 × ΔV / Vnom","value":steady_pct,"unit":"%"},
    ]
    if start_a is not None:
        calcs.append({"item":"Starting voltage drop","formula":"same conductor model at starting current","value":start_v,"unit":"V"})
    inputs=cfg.model_dump(mode="json")
    inputs["load_current_a"]=current_a
    return {"module":"cable","inputs":inputs,"load_current_a":current_a,"selected_size_mm2":row["mm2"],
            "awg_equivalent":row.get("awg_equivalent"),"ampacity_a":ampacity,"ampacity_utilization_pct":100*current_a/ampacity,
            "ampacity_only_size_mm2":ampacity_only_size,"steady_drop_v":steady_v,"steady_drop_pct":steady_pct,
            "steady_pass":bool(meets_amp and meets_drop),"starting_current_a":start_a,"starting_drop_v":start_v,
            "starting_drop_pct":start_pct,"starting_pass":None if start_a is None else bool(meets_start),
            "selected_pass":bool(chosen),"no_standard_size_available":not bool(chosen),"factors":factors,
            "schedule":[{"circuit_id":cfg.circuit_id,"length_m":cfg.length_m,"size_mm2":row["mm2"],"derated_ampacity_a":ampacity,"drop_pct":steady_pct}],
            "calculations":calcs,"warnings":warnings,
            "sizing_curve":[{"size_mm2":x[0]["mm2"],"derated_ampacity_a":x[1],"steady_drop_pct":x[3],"starting_drop_pct":x[5]} for x in evaluated]}
