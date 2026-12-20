"""Transformer sizing GUI page."""
from __future__ import annotations
from pydantic import BaseModel
from ...core.transformer import TransformerInput,TransformerLoad,size_transformer
from ...diagrams.transformer_sld import transformer_diagram
from .screening_page_base import ScreeningPage

class TransformerPage(ScreeningPage):
    module_key="transformer"; module_title="Transformer Sizing"
    module_subtitle="Demand, growth, ambient/altitude and harmonic K-factor screening. Generic assumptions require vendor thermal verification."
    report_stem="Transformer_report"; model_class=TransformerInput; metric_key="selected_kva"; metric_label="Selected transformer"; metric_unit="kVA"; pass_key="special_transformer_required"; pass_invert=True
    def build_form(self):
        f=self._group("Load method")
        self._line(f,"project_name","Project","Transformer sizing")
        self._choice(f,"method","Method",[("Connected load list","connected"),("Operating maximum demand","operating")],"connected")
        self._choice(f,"operating_basis","Operating-load unit",[("kW","kw"),("kVA","kva")],"kw")
        self._number(f,"operating_value","Operating load",300,0,1e8,"",2); self._number(f,"operating_pf","Operating power factor",.9,.05,1,"",3)
        for i,default in enumerate((300,150,100),1):
            g=self._group(f"Connected load {i}")
            self._line(g,f"load_name_{i}","Description",f"Load {i}")
            self._number(g,f"load_kw_{i}","Connected kW",default,0,1e7," kW",2)
            self._number(g,f"load_pf_{i}","Power factor",.9,.05,1,"",3)
            self._number(g,f"load_df_{i}","Demand factor",.8,0,1,"",3)
        f=self._group("Growth, environment and nameplate")
        self._number(f,"growth_pct","Future growth",20,0,200," %",1); self._number(f,"ambient_c","Ambient temperature",45,-20,100," °C",1); self._number(f,"altitude_m","Altitude",1500,0,6000," m",0)
        self._choice(f,"phases","Phase count",[("Single phase","1"),("Three phase","3")],"3")
        self._number(f,"primary_voltage_v","Primary voltage",11000,1,500000," V",0); self._number(f,"secondary_voltage_v","Secondary voltage",400,1,100000," V",0)
        self._number(f,"impedance_pct","Transformer impedance",5.75,.1,25," %",2); self._choice(f,"vector_group","Vector group",["Dyn11","Dyn1","Yyn0","Yd1","YNd11"],"Dyn11"); self._choice(f,"cooling","Cooling",["ONAN","ONAF","AN","AF"],"ONAN")
        self._number(f,"source_short_circuit_mva","Source fault MVA (same phase basis; 0 = omit)",0,0,1e6," MVA",1)
        f=self._group("Harmonic load spectrum (pu of fundamental)")
        for h in (3,5,7,11,13): self._number(f,f"harmonic_{h}",f"I{h} / I1",0,0,10," pu",3)
        self.fields["method"].currentIndexChanged.connect(self._sync_visibility); self.fields["operating_basis"].currentIndexChanged.connect(self._sync_visibility); self._sync_visibility()
    def _sync_visibility(self,*_):
        connected=self.fields["method"].currentData()=="connected"
        self.set_input_visible("operating_basis",not connected); self.set_input_visible("operating_value",not connected)
        self.set_input_visible("operating_pf",not connected and self.fields["operating_basis"].currentData()=="kw")
        for i in range(1,4):
            for suffix in ("name","kw","pf","df"):self.set_input_visible(f"load_{suffix}_{i}",connected)
    def collect_model(self)->BaseModel:
        v=lambda k:self.fields[k].value(); d=lambda k:self.fields[k].currentData(); t=lambda k:self.fields[k].text().strip()
        method=d("method"); loads=[]
        if method=="connected":
            for i in range(1,4):
                kw=v(f"load_kw_{i}")
                if kw>0: loads.append(TransformerLoad(name=t(f"load_name_{i}") or f"Load {i}",kw=kw,power_factor=v(f"load_pf_{i}"),demand_factor=v(f"load_df_{i}")))
        basis=d("operating_basis"); op_kw=v("operating_value") if method=="operating" and basis=="kw" and v("operating_value")>0 else None
        op_kva=v("operating_value") if method=="operating" and basis=="kva" and v("operating_value")>0 else None
        harm={h:v(f"harmonic_{h}") for h in (3,5,7,11,13) if v(f"harmonic_{h}")>0}
        source=v("source_short_circuit_mva")
        return TransformerInput(project_name=t("project_name") or "Transformer sizing",phases=int(d("phases")),method=method,loads=loads,operating_kw=op_kw,operating_kva=op_kva,operating_power_factor=v("operating_pf"),growth_pct=v("growth_pct"),ambient_c=v("ambient_c"),altitude_m=v("altitude_m"),primary_voltage_v=v("primary_voltage_v"),secondary_voltage_v=v("secondary_voltage_v"),impedance_pct=v("impedance_pct"),vector_group=d("vector_group"),cooling=d("cooling"),harmonics=harm,source_short_circuit_mva=source if source>0 else None)
    def run_engine(self,model):return size_transformer(model)
    def render_diagram(self,r):return transformer_diagram(r)
    def summarize(self,r):
        return [f"Phase basis: {r['phases']}-phase",f"Load basis: {r['load_basis']}",f"Demand: {r['demand_kw']:.2f} kW / {r['demand_kva']:.2f} kVA at PF {r['average_power_factor']:.3f}",f"Required nameplate: {r['required_kva']:.2f} kVA; selected standard: {r['selected_kva']:g} kVA ({r['utilization_pct']:.1f}% of frame)",f"Derating factors: temperature {r['temperature_factor']:.3f}, altitude {r['altitude_factor']:.3f}; growth ×{r['growth_factor']:.3f}",f"Harmonic K-factor {r['k_factor']:.2f}; recommended rating {r['recommended_k_rating'] or 'SPECIAL transformer required'}",f"Secondary fault estimate: {r['secondary_fault_ka']:.2f} kA",f"Configuration: {r['vector_group']}, {r['cooling']}, Z={r['impedance_pct']:g}%","Screening approximation only; manufacturer loss, temperature and short-circuit data governs."]
    def _apply_dump(self,d):
        self.fields["project_name"].setText(d.get("project_name","")); self._set_choice("method",d.get("method","connected")); self._set_choice("phases",str(d.get("phases",3)) )
        vals=d.get("operating_kw"); basis="kw"
        if vals is None: vals=d.get("operating_kva"); basis="kva"
        self._set_choice("operating_basis",basis); self.fields["operating_value"].setValue(vals or 0); self.fields["operating_pf"].setValue(d.get("operating_power_factor",.9))
        loads=d.get("loads",[])
        for i in range(1,4):
            row=loads[i-1] if i<=len(loads) else {}
            self.fields[f"load_name_{i}"].setText(row.get("name",f"Load {i}")); self.fields[f"load_kw_{i}"].setValue(row.get("kw",0)); self.fields[f"load_pf_{i}"].setValue(row.get("power_factor",.9)); self.fields[f"load_df_{i}"].setValue(row.get("demand_factor",1))
        for key in ("growth_pct","ambient_c","altitude_m","primary_voltage_v","secondary_voltage_v","impedance_pct"): self.fields[key].setValue(d.get(key,0))
        self._set_choice("vector_group",d.get("vector_group","Dyn11")); self._set_choice("cooling",d.get("cooling","ONAN")); self.fields["source_short_circuit_mva"].setValue(d.get("source_short_circuit_mva") or 0)
        for h in (3,5,7,11,13): self.fields[f"harmonic_{h}"].setValue(d.get("harmonics",{}).get(str(h),d.get("harmonics",{}).get(h,0)))
        self._sync_visibility()
