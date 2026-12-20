"""Transformer rating, simplified thermal derating and harmonic K screening."""
from __future__ import annotations
import json, math
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "transformers.json"

class TransformerLoad(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = "Load"
    kw: float = Field(gt=0, le=1e7)
    power_factor: float = Field(gt=0.05, le=1)
    demand_factor: float = Field(default=1, ge=0, le=1)

class TransformerInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Transformer sizing"
    phases: Literal[1, 3] = 3
    method: Literal["connected", "operating"] = "connected"
    loads: list[TransformerLoad] = Field(default_factory=lambda:[TransformerLoad(name="Load 1", kw=100, power_factor=.9)])
    operating_kw: float | None = Field(default=None, gt=0, le=1e8)
    operating_kva: float | None = Field(default=None, gt=0, le=1e8)
    operating_power_factor: float = Field(default=.9, gt=.05, le=1)
    growth_pct: float = Field(default=20, ge=0, le=200)
    ambient_c: float = Field(default=40, ge=-20, le=100)
    altitude_m: float = Field(default=0, ge=0, le=6000)
    primary_voltage_v: float = Field(default=11000, gt=0, le=500000)
    secondary_voltage_v: float = Field(default=400, gt=0, le=100000)
    impedance_pct: float = Field(default=5.75, gt=0.1, le=25)
    vector_group: str = "Dyn11"
    cooling: str = "ONAN"
    harmonics: dict[int, float] = Field(default_factory=dict)
    source_short_circuit_mva: float | None = Field(default=None, gt=0, le=1e6)

    @model_validator(mode="after")
    def inputs_match_method(self):
        if self.method == "connected" and not self.loads:
            raise ValueError("Connected-load method requires at least one load")
        if self.method == "operating" and (self.operating_kw is None) == (self.operating_kva is None):
            raise ValueError("Operating-load method requires exactly one of operating kW or kVA")
        if any(h < 2 or h > 50 or i < 0 for h,i in self.harmonics.items()):
            raise ValueError("Harmonic orders must be 2–50 with nonnegative current magnitudes")
        return self

@lru_cache(maxsize=1)
def load_transformer_catalog():
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def calculate_k_factor(harmonics: dict[int,float]) -> float:
    spectrum={1:1.0, **{int(h):float(i) for h,i in harmonics.items()}}
    denominator=sum(i*i for i in spectrum.values())
    if denominator <= 0: return 1.0
    return sum(i*i*h*h for h,i in spectrum.items())/denominator

def size_transformer(cfg: TransformerInput, catalog: dict|None=None) -> dict:
    data=catalog or load_transformer_catalog()
    if cfg.method == "connected":
        kw=sum(x.kw*x.demand_factor for x in cfg.loads)
        kva=sum(x.kw*x.demand_factor/x.power_factor for x in cfg.loads)
        pf=kw/kva if kva else 1.0
        load_basis=f"{len(cfg.loads)} connected load(s), demand weighted"
    else:
        kva=cfg.operating_kva if cfg.operating_kva is not None else cfg.operating_kw/cfg.operating_power_factor
        kw=cfg.operating_kw if cfg.operating_kw is not None else kva*cfg.operating_power_factor
        pf=kw/kva
        load_basis="operating maximum demand"
    f_temp=max(.5,1-max(0,cfg.ambient_c-40)*.01)
    f_alt=max(.5,1-max(0,cfg.altitude_m-1000)/1000*.03)
    growth=1+cfg.growth_pct/100
    required=kva*growth/(f_temp*f_alt)
    selected=next((x for x in data["ratings_kva"] if x>=required),None)
    selected_meets_requirement = selected is not None
    if selected is None:
        selected = data["ratings_kva"][-1]
    k=calculate_k_factor(cfg.harmonics)
    standard_k=next((x for x in data["k_ratings"] if x>=k),None)
    special=standard_k is None
    phase_factor = math.sqrt(3.0) if cfg.phases == 3 else 1.0
    rated_secondary_a=selected*1000/(phase_factor*cfg.secondary_voltage_v)
    z_transformer=cfg.impedance_pct/100*cfg.secondary_voltage_v**2/(selected*1000)
    source_z_pu=selected/(cfg.source_short_circuit_mva*1000) if cfg.source_short_circuit_mva else 0.0
    fault_kA=(rated_secondary_a/(cfg.impedance_pct/100 + source_z_pu))/1000
    warnings=["Simplified 1%/°C and 3%/1000 m derating are screening assumptions, not IEC/IEEE thermal guarantees.","K-rating is a selection screen; IEEE C57.110 capability requires transformer loss/test data."]
    source_impedance_basis = (f"User-entered {cfg.phases}-phase-basis source short-circuit MVA referred to transformer base"
                              if cfg.source_short_circuit_mva else
                              "Source impedance assumed zero (infinite bus); transformer-terminal upper-bound estimate")
    if cfg.source_short_circuit_mva is None:
        warnings.append("Source short-circuit MVA was not provided; source impedance is assumed zero, so the secondary fault estimate is an ideal-source upper bound at the transformer terminals, not a downstream fault study.")
    elif cfg.phases == 1:
        warnings.append("For the single-phase fault screen, source short-circuit MVA is assumed to use the corresponding single-phase fault basis at the primary; verify the utility/source datum and return path.")
    if special: warnings.append("Calculated K-factor exceeds the catalog's highest standard K-rating; special transformer or thermal study required.")
    if required>data["ratings_kva"][-1]: warnings.append("No standard rating in the catalog meets the calculated requirement.")
    calcs=[{"item":"Demand kVA","formula":"Σ(kW × demand factor / load PF), or operating demand","value":kva,"unit":"kVA"},
      {"item":"Temperature factor","formula":"max(0.5, 1 − 0.01 × max(0, Tamb−40°C))","value":f_temp,"unit":"pu"},
      {"item":"Altitude factor","formula":"max(0.5, 1 − 0.03 × max(0, altitude−1000 m)/1000)","value":f_alt,"unit":"pu"},
      {"item":"Required nameplate rating","formula":"Sdesign × (1 + growth) / (f_temp × f_alt)","value":required,"unit":"kVA"},
      {"item":"Harmonic K-factor","formula":"Σ(Ih²h²)/Σ(Ih²), with fundamental I1=1 pu","value":k,"unit":"K"},
      {"item":"Secondary fault estimate","formula":"In / (Ztransformer + source impedance pu)","value":fault_kA,"unit":"kA"}]
    return {"module":"transformer","inputs":cfg.model_dump(mode="json"),"phases":cfg.phases,"load_basis":load_basis,"demand_kw":kw,"demand_kva":kva,"average_power_factor":pf,
      "temperature_factor":f_temp,"altitude_factor":f_alt,"growth_factor":growth,"required_kva":required,"selected_kva":selected,
      "selected_rating_meets_requirement":selected_meets_requirement,
      "capacity_screen_status":"within_catalog_range" if selected_meets_requirement else "exceeds_catalog_range",
      "utilization_pct":100*required/selected,"impedance_pct":cfg.impedance_pct,"vector_group":cfg.vector_group,"cooling":cfg.cooling,
      "k_factor":k,"recommended_k_rating":None if special else f"K-{standard_k}","special_transformer_required":special,
      "secondary_rated_current_a":rated_secondary_a,"secondary_fault_ka":fault_kA,
      "transformer_impedance_ohm_equivalent":z_transformer,
      "source_impedance_ohm_equivalent":z_transformer,  # legacy alias; this is transformer impedance, not upstream source impedance
      "source_impedance_pu_on_transformer_base":source_z_pu,
      "source_impedance_basis":source_impedance_basis,
      "schedule":[{"project":cfg.project_name,"rating_kva":selected,"phases":cfg.phases,"voltage":f"{cfg.primary_voltage_v:g}/{cfg.secondary_voltage_v:g} V","vector_group":cfg.vector_group,"cooling":cfg.cooling}],"calculations":calcs,"warnings":warnings}
