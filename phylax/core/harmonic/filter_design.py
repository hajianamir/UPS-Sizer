"""Passive harmonic filter screening, frequency scan and IEEE 519 estimate."""
from __future__ import annotations
import json, math
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH=Path(__file__).resolve().parents[2]/"catalogs"/"harmonic_spectra.json"
class HarmonicInput(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    project_name:str="Harmonic filter sizing"
    voltage_v:float=Field(default=400,gt=0,le=100000)
    frequency_hz:float=Field(default=50,gt=0,le=400)
    short_circuit_mva:float=Field(default=20,gt=0,le=1e7)
    fundamental_current_a:float=Field(default=100,gt=0,le=100000)
    maximum_demand_current_a:float=Field(default=100,gt=0,le=100000)
    spectrum_type:Literal["six_pulse","twelve_pulse","vfd","it_load","custom"]="six_pulse"
    harmonic_spectrum_pct:dict[int,float]=Field(default_factory=dict)
    filter_type:Literal["single_tuned","high_pass"]="single_tuned"
    tuning_harmonic:int=Field(default=5,ge=2,le=25)
    capacitor_kvar:float=Field(default=50,gt=0,le=1e6)
    quality_factor:float=Field(default=40,ge=5,le=200)
    thdv_limit_pct:float|None=Field(default=None,gt=0,le=20)
    tdd_limit_pct:float|None=Field(default=None,gt=0,le=100)
    @model_validator(mode="after")
    def valid_spectrum(self):
        if self.spectrum_type=="custom" and not self.harmonic_spectrum_pct:
            raise ValueError("Custom harmonic spectrum must contain at least one harmonic")
        if any(h<2 or h>50 or i<0 for h,i in self.harmonic_spectrum_pct.items()):
            raise ValueError("Harmonic orders must be 2–50 with nonnegative magnitudes")
        return self

@lru_cache(maxsize=1)
def load_harmonic_catalog(): return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def ieee519_limits(voltage_v:float, isc_il:float)->dict:
    if voltage_v<=1000: thdv=8.0; individual=5.0
    elif voltage_v<=69000: thdv=5.0; individual=3.0
    elif voltage_v<=161000: thdv=2.5; individual=1.5
    else: thdv=1.5; individual=1.0
    if voltage_v<=69000:
        if isc_il<20: band=(4.0,2.0,1.5,.6,.3); tdd=5.0
        elif isc_il<50: band=(7.0,3.5,2.5,1.0,.5); tdd=8.0
        elif isc_il<100: band=(10.0,4.5,4.0,1.5,.7); tdd=12.0
        elif isc_il<1000: band=(12.0,5.5,5.0,2.0,1.0); tdd=15.0
        else: band=(15.0,7.0,6.0,2.5,1.4); tdd=20.0
        current_table="120 V through 69 kV"
    elif voltage_v<=161000:
        if isc_il<20: band=(2.0,1.0,.75,.3,.15); tdd=2.5
        elif isc_il<50: band=(3.5,1.75,1.25,.5,.25); tdd=4.0
        elif isc_il<100: band=(5.0,2.25,2.0,.75,.35); tdd=6.0
        elif isc_il<1000: band=(6.0,2.75,2.5,1.0,.5); tdd=7.5
        else: band=(7.5,3.5,3.0,1.25,.7); tdd=10.0
        current_table="above 69 kV through 161 kV"
    else:
        if isc_il<25: band=(1.0,.5,.38,.15,.1); tdd=1.5
        elif isc_il<50: band=(2.0,1.0,.75,.3,.15); tdd=2.5
        else: band=(3.0,1.5,1.15,.45,.22); tdd=3.75
        current_table="above 161 kV"
    return {"thdv_limit_pct":thdv,"individual_voltage_limit_pct":individual,
            "current_bands_pct":band,"tdd_limit_pct":tdd,
            "current_table":current_table}

def design_filter(cfg:HarmonicInput,catalog:dict|None=None)->dict:
    data=catalog or load_harmonic_catalog()
    if cfg.spectrum_type=="custom": spectrum={int(h):float(v) for h,v in cfg.harmonic_spectrum_pct.items()}
    else: spectrum={int(h):float(v) for h,v in data["spectra"][cfg.spectrum_type].items()}
    dominant=max(spectrum,key=spectrum.get)
    h_tune=cfg.tuning_harmonic if cfg.filter_type=="single_tuned" else cfg.tuning_harmonic
    f1=cfg.frequency_hz; ft=h_tune*f1; omega=2*math.pi*f1
    # Three-phase total capacitor kVAr; VLL²/Qtotal gives per-phase Xc in a wye model.
    xc=cfg.voltage_v**2/(cfg.capacitor_kvar*1000)
    c_f=1/(omega*xc)
    if cfg.filter_type=="single_tuned":
        # Xc is the capacitor reactance at fundamental frequency f1.
        # At h*f1, series resonance requires XL = Xc / h; therefore
        # L = Xc / (2*pi*f1*h**2).
        l_h=xc/(h_tune*h_tune*omega)
    else:
        # Damped second-order high-pass branch; tuning harmonic represents the corner.
        l_h=1/((2*math.pi*ft)**2*c_f)
    r_ohm=(2*math.pi*ft*l_h)/cfg.quality_factor
    x_source=cfg.voltage_v**2/(cfg.short_circuit_mva*1e6)
    isc=cfg.short_circuit_mva*1e6/(math.sqrt(3)*cfg.voltage_v)
    ratio=isc/cfg.maximum_demand_current_a
    limits=ieee519_limits(cfg.voltage_v,ratio)
    scan=[]; filtered_sq=0.0; pre_sq=0.0; voltage_sq=0.0
    individual_after={}; current_pct_il={}; voltage_harmonics_pct={}
    for h in range(1,51):
        freq=h*f1; w=2*math.pi*freq
        zf=complex(r_ohm,w*l_h-1/(w*c_f))
        zs=complex(0,h*x_source)
        mag=max(abs(zf+zs),1e-12)
        share=abs(zf)/mag
        inj_a=cfg.fundamental_current_a*spectrum.get(h,0)/100
        grid_a=inj_a*share
        pre_sq+=inj_a*inj_a; filtered_sq+=grid_a*grid_a
        voltage_pct=100*grid_a*abs(zs)/(cfg.voltage_v/math.sqrt(3))
        voltage_sq+=voltage_pct*voltage_pct
        individual_after[h]=100*grid_a/cfg.fundamental_current_a
        current_pct_il[h]=100*grid_a/cfg.maximum_demand_current_a
        voltage_harmonics_pct[h]=voltage_pct
        scan.append({"order":h,"frequency_hz":freq,"filter_impedance_ohm":abs(zf),"source_impedance_ohm":abs(zs),"grid_current_a":grid_a,"current_pct_il":current_pct_il[h],"voltage_distortion_pct":voltage_pct})
    pre_thdi=100*math.sqrt(pre_sq)/cfg.fundamental_current_a
    post_thdi=100*math.sqrt(filtered_sq)/cfg.fundamental_current_a
    post_tdd=100*math.sqrt(filtered_sq)/cfg.maximum_demand_current_a
    thdv=math.sqrt(voltage_sq)
    thdv_limit=cfg.thdv_limit_pct if cfg.thdv_limit_pct is not None else limits["thdv_limit_pct"]
    tdd_limit=cfg.tdd_limit_pct if cfg.tdd_limit_pct is not None else limits["tdd_limit_pct"]

    def individual_current_limit(order:int)->float:
        band_index=0 if order<11 else 1 if order<17 else 2 if order<23 else 3 if order<35 else 4
        limit=limits["current_bands_pct"][band_index]
        # IEEE 519-2022 Table 2: even orders through the sixth are limited
        # to 50% of the corresponding table value.
        return limit*0.5 if order in (2,4,6) else limit

    per_order_current_limits={h:individual_current_limit(h) for h in range(2,51)}
    per_order_current_pass={h:current_pct_il[h]<=per_order_current_limits[h] for h in range(2,51)}
    per_order_voltage_pass={h:voltage_harmonics_pct[h]<=limits["individual_voltage_limit_pct"] for h in range(2,51)}
    tdd_pass=post_tdd<=tdd_limit
    individual_current_pass=all(per_order_current_pass.values())
    individual_voltage_pass=all(per_order_voltage_pass.values())
    current_pass=tdd_pass and individual_current_pass
    voltage_pass=thdv<=thdv_limit and individual_voltage_pass
    tuned_present=h_tune in spectrum
    warnings=["Frequency scan and harmonic current division are simplified screening estimates; not a validated network harmonic study or IEEE 519 compliance certification.","IEEE 519 limits apply at the PCC with the applicable measurement/statistical procedure; project applicability and statistical aggregation are not modeled."]
    if not tuned_present: warnings.append("Selected tuning harmonic is absent from the entered/catalog spectrum; the branch may be ineffective.")
    if not tdd_pass: warnings.append("Estimated TDD exceeds its entered/screening limit.")
    if not individual_current_pass: warnings.append("One or more estimated individual current harmonics exceed the IEEE 519-2022 screening band (% of IL).")
    if not individual_voltage_pass: warnings.append("One or more estimated individual voltage harmonics exceed the voltage distortion screening limit.")
    if thdv>thdv_limit: warnings.append("Estimated THDv exceeds its entered/screening limit.")
    if not(current_pass and voltage_pass): warnings.append("Harmonic screen fails one or more TDD, individual-current, THDv or individual-voltage checks; obtain a detailed PCC study.")
    calculations=[{"item":"Capacitor reactance","formula":"Xc1 = VLL² / Qc","value":xc,"unit":"Ω/phase"},{"item":"Capacitance","formula":"C = 1/(2πf1Xc1)","value":c_f,"unit":"F/phase"},{"item":"Filter inductance","formula":"single tuned: L = Xc1/(2πf1h²); high-pass: L = 1/((2πft)²C)","value":l_h,"unit":"H/phase"},{"item":"Filter resistance","formula":"R = 2πft L / Qquality","value":r_ohm,"unit":"Ω/phase"},{"item":"Short circuit ratio","formula":"Isc / IL","value":ratio,"unit":"pu"},{"item":"TDD after filter","formula":"100 × sqrt(sum(Ih,grid²)) / IL","value":post_tdd,"unit":"%"},{"item":"THDv estimate","formula":"RSS of filtered harmonic source drops","value":thdv,"unit":"%"}]
    return {"module":"harmonic","inputs":cfg.model_dump(mode="json"),"spectrum_pct":spectrum,"dominant_harmonic":dominant,"filter_type":cfg.filter_type,"tuning_harmonic":h_tune,"tuning_frequency_hz":ft,
      "resistance_ohm":r_ohm,"inductance_h":l_h,"capacitance_f":c_f,"capacitor_kvar":cfg.capacitor_kvar,"pre_filter_thdi_pct":pre_thdi,"post_filter_thdi_pct":post_thdi,"post_filter_tdd_pct":post_tdd,"thdv_pct":thdv,
      "tdd_limit_pct":tdd_limit,"thdv_limit_pct":thdv_limit,"tdd_pass":tdd_pass,
      "individual_current_pass":individual_current_pass,"individual_voltage_pass":individual_voltage_pass,
      "individual_current_harmonics_pct_il":current_pct_il,
      "individual_current_limits_pct_il":per_order_current_limits,
      "individual_current_order_pass":per_order_current_pass,
      "individual_voltage_harmonics_pct":voltage_harmonics_pct,
      "individual_voltage_order_pass":per_order_voltage_pass,
      "current_pass":current_pass,"voltage_pass":voltage_pass,"pass":current_pass and voltage_pass,
      "tuning_present":tuned_present,"frequency_scan":scan,"individual_harmonics_pct":individual_after,
      "ieee519_limits":limits,"calculations":calculations,"warnings":warnings}
