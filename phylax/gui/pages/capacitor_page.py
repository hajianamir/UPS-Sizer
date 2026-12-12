"""Power factor correction capacitor-bank UI."""
from __future__ import annotations
from pydantic import BaseModel
from ...core.capacitor import CapacitorInput,size_capacitor
from ...diagrams.capacitor_bank_diagram import capacitor_diagram
from .screening_page_base import ScreeningPage

class CapacitorPage(ScreeningPage):
    module_key="capacitor"; module_title="Capacitor Bank Sizing"
    module_subtitle="PF correction, voltage-adjusted kVAr, parallel resonance and detuned-reactor recommendation. IEEE 18 limits are contingency checks, not normal design targets."
    report_stem="Capacitor_report"; model_class=CapacitorInput; metric_key="selected_rated_kvar"; metric_label="Selected bank"; metric_unit="kVAr"; pass_key="pass"
    def build_form(self):
        f=self._group("Load and PF target")
        self._line(f,"project_name","Project","Capacitor bank sizing"); self._number(f,"active_power_kw","Active power",500,.01,1e8," kW",2)
        self._number(f,"initial_pf","Initial power factor",.75,.05,.999,"",3); self._number(f,"target_pf","Target power factor",.95,.05,.999,"",3)
        self._number(f,"voltage_v","System voltage",400,1,100000," V",1); self._number(f,"frequency_hz","Frequency",50,1,400," Hz",1)
        f=self._group("Capacitor selection and resonance")
        self._number(f,"capacitor_rated_voltage_v","Capacitor rated voltage",440,1,100000," V",1); self._number(f,"capacitor_rated_frequency_hz","Capacitor rated frequency",50,1,400," Hz",1)
        self._number(f,"short_circuit_mva","Bus short-circuit power (0 = omit)",20,0,1e7," MVA",2)
        self._choice(f,"harmonic_mode","Harmonic environment",[("Linear load","linear"),("Dominant harmonics entered","harmonic")],"harmonic")
        for h in (3,5,7,11,13): self._check(f,f"harmonic_{h}",f"{h}th harmonic present",h in (5,7))
        self._choice(f,"detuning_pct","Detuned reactor",[("None / evaluate","0"),("5.67%","5.67"),("7%","7.0"),("14%","14.0")],"0")
        f=self._group("IEEE 18 operating screen")
        self._number(f,"operating_rms_voltage_pct","RMS voltage utilization",100,0,200," %",1); self._number(f,"operating_peak_voltage_pct","Peak voltage utilization",100,0,250," %",1); self._number(f,"operating_current_pct","RMS current utilization",100,0,300," %",1)
        self.fields["harmonic_mode"].currentIndexChanged.connect(self._sync_visibility); self._sync_visibility()
    def _sync_visibility(self,*_):
        visible=self.fields["harmonic_mode"].currentData()=="harmonic"
        for h in (3,5,7,11,13):self.set_input_visible(f"harmonic_{h}",visible)
    def collect_model(self)->BaseModel:
        v=lambda k:self.fields[k].value(); d=lambda k:self.fields[k].currentData(); t=lambda k:self.fields[k].text().strip()
        harmonics=[] if d("harmonic_mode")=="linear" else [h for h in (3,5,7,11,13) if self.fields[f"harmonic_{h}"].isChecked()]
        det=float(d("detuning_pct"))
        return CapacitorInput(project_name=t("project_name") or "Capacitor bank sizing",active_power_kw=v("active_power_kw"),initial_pf=v("initial_pf"),target_pf=v("target_pf"),voltage_v=v("voltage_v"),frequency_hz=v("frequency_hz"),capacitor_rated_voltage_v=v("capacitor_rated_voltage_v"),capacitor_rated_frequency_hz=v("capacitor_rated_frequency_hz"),short_circuit_mva=v("short_circuit_mva") if v("short_circuit_mva")>0 else None,dominant_harmonics=harmonics,detuning_pct=det,operating_rms_voltage_pct=v("operating_rms_voltage_pct"),operating_peak_voltage_pct=v("operating_peak_voltage_pct"),operating_current_pct=v("operating_current_pct"))
    def run_engine(self,model):return size_capacitor(model)
    def render_diagram(self,r):return capacitor_diagram(r)
    def summarize(self,r):
        return [f"Required correction: {r['required_kvar']:.2f} kVAr; selected {r['selected_rated_kvar']:g} kVAr nameplate; voltage/frequency-adjusted output {r['actual_kvar']:.2f} kVAr",f"PF: {r['inputs']['initial_pf']:.3f} → {r['corrected_pf']:.3f} {'leading' if r['leading'] else 'lagging'}",f"Parallel resonance order: {r['resonance_order']:.2f}" if r['resonance_order'] is not None else "Parallel resonance not assessed (short-circuit power omitted)",f"Detuning: {r['detuning_pct']:g}% at {r['detuning_frequency_hz']:.1f} Hz" if r['detuning_pct'] else "No detuned reactor selected",f"IEEE 18 screening: RMS voltage {r['voltage_utilization_pct']:.1f}%, peak {r['peak_voltage_utilization_pct']:.1f}%, current {r['current_utilization_pct']:.1f}% — {'PASS' if r['ieee18_pass'] else 'FAIL'}","Screening only; harmonic spectrum, switching duty, fuse/protection and capacitor element voltage class require engineering review."]
    def _apply_dump(self,d):
        self.fields["project_name"].setText(d.get("project_name",""))
        for key in ("active_power_kw","initial_pf","target_pf","voltage_v","frequency_hz","capacitor_rated_voltage_v","capacitor_rated_frequency_hz","operating_rms_voltage_pct","operating_peak_voltage_pct","operating_current_pct"): self.fields[key].setValue(d.get(key,0))
        self.fields["short_circuit_mva"].setValue(d.get("short_circuit_mva") or 0); self._set_choice("harmonic_mode","harmonic" if d.get("dominant_harmonics") else "linear"); self._set_choice("detuning_pct",str(d.get("detuning_pct",0)))
        for h in (3,5,7,11,13): self.fields[f"harmonic_{h}"].setChecked(h in d.get("dominant_harmonics",[]))
        self._sync_visibility()
