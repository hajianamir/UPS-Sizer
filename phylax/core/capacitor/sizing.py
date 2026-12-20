"""Power-factor capacitor bank and resonance screening."""
from __future__ import annotations
import json, math
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH=Path(__file__).resolve().parents[2]/"catalogs"/"capacitors.json"
class CapacitorInput(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    project_name:str="Capacitor bank sizing"
    active_power_kw:float=Field(default=100,gt=0,le=1e8)
    initial_pf:float=Field(default=.8,gt=0.05,lt=1)
    target_pf:float=Field(default=.95,gt=0.05,lt=1)
    voltage_v:float=Field(default=400,gt=0,le=100000)
    frequency_hz:float=Field(default=50,gt=0,le=400)
    capacitor_rated_voltage_v:float=Field(default=440,gt=0,le=100000)
    capacitor_rated_frequency_hz:float=Field(default=50,gt=0,le=400)
    short_circuit_mva:float|None=Field(default=None,gt=0,le=1e7)
    dominant_harmonics:list[int]=Field(default_factory=list)
    detuning_pct:Literal[0,5.67,7.0,14.0]=0
    operating_rms_voltage_pct:float=Field(default=100,ge=0,le=200)
    operating_peak_voltage_pct:float=Field(default=100,ge=0,le=250)
    operating_current_pct:float=Field(default=100,ge=0,le=300)
    @model_validator(mode="after")
    def valid_target(self):
        if self.target_pf<=self.initial_pf: raise ValueError("Target PF must be greater than initial PF")
        if any(h<2 or h>50 for h in self.dominant_harmonics): raise ValueError("Harmonic orders must be between 2 and 50")
        return self

@lru_cache(maxsize=1)
def load_capacitor_catalog(): return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def detuning_for_harmonics(harmonics:list[int])->float:
    if not harmonics: return 0.0
    low=min(harmonics)
    if low<=3: return 14.0
    if low<=5: return 7.0
    return 5.67

def size_capacitor(cfg:CapacitorInput,catalog:dict|None=None)->dict:
    data=catalog or load_capacitor_catalog()
    q1=cfg.active_power_kw*math.tan(math.acos(cfg.initial_pf))
    q2=cfg.active_power_kw*math.tan(math.acos(cfg.target_pf))
    q_required=max(0,q1-q2)
    detune=cfg.detuning_pct or detuning_for_harmonics(cfg.dominant_harmonics)
    frequency_factor=cfg.frequency_hz/cfg.capacitor_rated_frequency_hz
    voltage_factor=(cfg.voltage_v/cfg.capacitor_rated_voltage_v)**2*frequency_factor
    # A series reactor with p = XL/XC raises element voltage to V/(1-p).
    # Net bank kvar at the bus is element kvar minus reactor kvar, i.e. the
    # unreactored capacitor output divided by (1-p).
    net_factor=voltage_factor/(1-detune/100) if detune else voltage_factor
    rated=next((q for q in data["ratings_kvar"] if q*net_factor>=q_required),data["ratings_kvar"][-1])
    actual=rated*net_factor
    cap_element_kvar=rated*voltage_factor/(1-detune/100)**2 if detune else rated*voltage_factor
    kvar_after=q1-actual
    corrected_pf=cfg.active_power_kw/math.hypot(cfg.active_power_kw,kvar_after)
    leading=kvar_after<0
    tune_order=1/math.sqrt(detune/100) if detune else None
    tune_hz=tune_order*cfg.frequency_hz if tune_order else None
    cap_element_v=cfg.voltage_v/(1-detune/100) if detune else cfg.voltage_v
    voltage_pct=max(cfg.operating_rms_voltage_pct,100*cap_element_v/cfg.capacitor_rated_voltage_v)
    peak_pct=cfg.operating_peak_voltage_pct
    current_pct=cfg.operating_current_pct
    hr=math.sqrt(cfg.short_circuit_mva*1000/max(actual,.001)) if cfg.short_circuit_mva else None
    nearest_gap=min((abs(hr-h) for h in cfg.dominant_harmonics),default=float("inf")) if hr is not None else float("inf")
    resonance_risk=bool(hr is not None and cfg.dominant_harmonics and (nearest_gap<=.25 or detune==0))
    limits=data["ieee18_screening_limits_pct"]
    ieee18_pass=(voltage_pct<=limits["rms_voltage"] and peak_pct<=limits["peak_voltage"] and current_pct<=limits["rms_current"] and cap_element_kvar<=rated*limits["kvar"]/100)
    warnings=["Capacitor standard sizes and IEEE 18 limits are screening aids; select tested capacitor units and application per IEEE 1036/IEC 60831."]
    if actual<q_required: warnings.append("Selected catalog bank is below required kVAr after voltage/frequency derating.")
    if resonance_risk: warnings.append("Parallel resonance is near an entered dominant harmonic; a detuned bank or study is required.")
    if cfg.dominant_harmonics and not cfg.detuning_pct: warnings.append(f"Suggested detuned reactor: {detune:g}% (series-tuned near {tune_hz:.1f} Hz); verify capacitor voltage class.")
    if not ieee18_pass: warnings.append("Overstressed capacitor screen: select a higher voltage/current class or a detuned bank.")
    calcs=[{"item":"Required correction","formula":"P × (tan(acos PF1) − tan(acos PF2))","value":q_required,"unit":"kVAr"},
      {"item":"Capacitor element kvar","formula":"Qrated × (Velement/Vrated)² × (f/f_rated)","value":cap_element_kvar,"unit":"kVAr"},
      {"item":"Net bank output at bus","formula":"Qelement × (1 − p), where p = XL/XC; equivalently Qrated × (V/Vrated)² × (f/f_rated)/(1 − p)","value":actual,"unit":"kVAr"},
      {"item":"Parallel resonance order","formula":"sqrt(Ssc [MVA] × 1000 / Qc [kVAr])","value":hr or 0,"unit":"harmonic order"},
      {"item":"Series detuning order","formula":"1/sqrt(p), p = Xreactor/Xcapacitor","value":tune_order or 0,"unit":"harmonic order"}]
    return {"module":"capacitor","inputs":cfg.model_dump(mode="json"),"required_kvar":q_required,"selected_rated_kvar":rated,"actual_kvar":actual,
      "corrected_pf":corrected_pf,"leading":leading,"resonance_order":hr,"resonance_frequency_hz":hr*cfg.frequency_hz if hr else None,
      "resonance_risk":resonance_risk,"detuning_pct":detune,"detuning_frequency_hz":tune_hz,"capacitor_element_voltage_v":cap_element_v,"capacitor_element_kvar":cap_element_kvar,
      "voltage_utilization_pct":voltage_pct,"peak_voltage_utilization_pct":peak_pct,"current_utilization_pct":current_pct,"ieee18_pass":ieee18_pass,
      "pass":actual>=q_required and ieee18_pass and not resonance_risk,"calculations":calcs,"warnings":warnings}
