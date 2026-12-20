"""ATS continuous-current and WCR screening; not a UL-listed product table."""
from __future__ import annotations
import json, math
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

CATALOG_PATH=Path(__file__).resolve().parents[2]/"catalogs"/"ats.json"
class ATSInput(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    project_name:str="ATS sizing"
    voltage_v:float=Field(default=400,gt=0,le=100000)
    phases:Literal[1,3]=3
    poles:Literal[2,3,4]=3
    frequency_hz:float=Field(default=50,gt=0,le=400)
    load_type:Literal["continuous","noncontinuous","mixed"]="continuous"
    load_current_a:float=Field(default=400,gt=0,le=100000)
    continuous_fraction:float=Field(default=1,ge=0,le=1)
    power_factor:float=Field(default=.9,gt=.05,le=1)
    largest_motor_flc_a:float|None=Field(default=None,gt=0)
    motor_start_multiplier:float=Field(default=6,gt=1,le=15)
    motor_lra_a:float|None=Field(default=None,gt=0)
    available_fault_ka:float=Field(default=25,gt=0,le=500)
    upstream_device:Literal["breaker","fuse"]="breaker"
    application:Literal["Article 700","Article 701","Article 702"]="Article 700"
    short_time_coordination_required:bool=False

@lru_cache(maxsize=1)
def load_ats_catalog(): return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def size_ats(cfg:ATSInput,catalog:dict|None=None)->dict:
    data=catalog or load_ats_catalog()
    noncont_factor=.8
    if cfg.load_type=="continuous": required=cfg.load_current_a
    elif cfg.load_type=="noncontinuous": required=cfg.load_current_a/noncont_factor
    else:
        continuous=cfg.load_current_a*cfg.continuous_fraction
        noncontinuous=cfg.load_current_a-continuous
        required=continuous+noncontinuous/noncont_factor
    frames=data["frames"]
    if not frames:
        raise ValueError("ATS screening catalog contains no frame ratings")
    wcr_key="wcr_breaker_ka" if cfg.upstream_device=="breaker" else "wcr_fuse_ka"
    pole_candidates=[r for r in frames if cfg.poles in r.get("poles", [])]
    ampacity_candidate=next((r for r in pole_candidates if r["frame_a"]>=required),None)
    selected=next((r for r in pole_candidates
                   if r["frame_a"]>=required and r[wcr_key]>=cfg.available_fault_ka),
                  ampacity_candidate or next((r for r in frames if r["frame_a"]>=required),frames[-1]))
    poles_ok=cfg.poles in selected.get("poles", [])
    wcr=selected[wcr_key]
    wcr_ok=cfg.available_fault_ka<=wcr
    lra=cfg.motor_lra_a or (cfg.largest_motor_flc_a*cfg.motor_start_multiplier if cfg.largest_motor_flc_a else None)
    warnings=["WCR values are generic synthetic screening envelopes, not UL 1008 ratings. Verify exact listed ATS/OCPD combination, voltage and clearing time.","Selective coordination requires a project-specific time-current and manufacturer-tested-combination study."]
    if not poles_ok: warnings.append(f"No screening frame is listed for the requested {cfg.poles}-pole configuration; verify compatible ATS construction.")
    if not wcr_ok: warnings.append("No suitable WCR at the selected frame: reduce fault current or use a listed current-limiting upstream combination.")
    if cfg.short_time_coordination_required: warnings.append("Short-time rating/coordination cannot be confirmed by this generic catalog; obtain a manufacturer-specific rating.")
    if lra: warnings.append("Motor LRA is shown as a momentary load screen; it is not a substitute for a listed motor-load transfer rating.")
    calcs=[{"item":"Required continuous rating","formula":"Iload (continuous), or Icont + Inoncont/0.8","value":required,"unit":"A"},
      {"item":"Catalog withstand/close rating","formula":f"generic {cfg.upstream_device} envelope by frame","value":wcr,"unit":"kA"},
      {"item":"Available fault current","formula":"user-entered bus short-circuit study value","value":cfg.available_fault_ka,"unit":"kA"}]
    return {"module":"ats","inputs":cfg.model_dump(mode="json"),"required_current_a":required,"frame_a":selected["frame_a"],"poles":cfg.poles,
      "wcr_ka":wcr,"fault_ka":cfg.available_fault_ka,"wcr_pass":wcr_ok,"poles_pass":poles_ok,"motor_lra_a":lra,"selection_pass":bool(selected["frame_a"]>=required and wcr_ok and poles_ok),
      "maximum_catalog_wcr_ka":max(x["wcr_breaker_ka" if cfg.upstream_device=="breaker" else "wcr_fuse_ka"] for x in frames),
      "schedule":[{"application":cfg.application,"rating_a":selected["frame_a"],"poles":cfg.poles,"wcr_ka":wcr,"device":cfg.upstream_device}],"calculations":calcs,"warnings":warnings}
