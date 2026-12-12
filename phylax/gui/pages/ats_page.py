"""ATS sizing page for continuous rating and generic WCR screening."""
from __future__ import annotations
from pydantic import BaseModel
from ...core.ats import ATSInput,size_ats
from ...diagrams.ats_block import ats_diagram
from .screening_page_base import ScreeningPage

class ATSPage(ScreeningPage):
    module_key="ats"; module_title="ATS Sizing"
    module_subtitle="Continuous-current frame and fault WCR screening. WCR is equipment/OCPD-specific; this embedded envelope is not a UL 1008 product rating."
    report_stem="ATS_report"; model_class=ATSInput; metric_key="frame_a"; metric_label="ATS frame"; metric_unit="A"; pass_key="selection_pass"
    def build_form(self):
        f=self._group("System and load")
        self._line(f,"project_name","Project","ATS sizing"); self._number(f,"voltage_v","System voltage",400,1,100000," V",0); self._choice(f,"phases","Phases",[("Single-phase",1),("Three-phase",3)],3)
        self._number(f,"frequency_hz","Frequency",50,1,400," Hz",1); self._choice(f,"poles","Poles",[("2-pole",2),("3-pole",3),("4-pole",4)],3)
        self._choice(f,"load_type","Load duty",[("Continuous","continuous"),("Non-continuous","noncontinuous"),("Mixed","mixed")],"continuous")
        self._number(f,"load_current_a","Connected load current",400,.01,100000," A",2); self._number(f,"continuous_fraction","Continuous share (mixed only)",1,0,1," pu",3); self._number(f,"power_factor","Power factor",.9,.05,1,"",3)
        f=self._group("Fault, protection and application")
        self._number(f,"available_fault_ka","Available fault current",25,.001,500," kA",2); self._choice(f,"upstream_device","Upstream protection",[("Circuit breaker","breaker"),("Fuse","fuse")],"breaker")
        self._choice(f,"application","NEC application",["Article 700","Article 701","Article 702"],"Article 700"); self._check(f,"short_time_coordination_required","Short-time selective coordination required",False)
        f=self._group("Largest motor (informational momentary contribution)")
        self._number(f,"largest_motor_flc_a","Motor FLC (0 = omit)",0,0,100000," A",2); self._number(f,"motor_start_multiplier","Starting multiplier",6,1,15," ×",2); self._number(f,"motor_lra_a","Direct motor LRA (0 = use FLC × multiplier)",0,0,1e6," A",1)
        self.fields["load_type"].currentIndexChanged.connect(self._sync_visibility); self._sync_visibility()
    def _sync_visibility(self,*_): self.set_input_visible("continuous_fraction",self.fields["load_type"].currentData()=="mixed")
    def collect_model(self)->BaseModel:
        v=lambda k:self.fields[k].value(); d=lambda k:self.fields[k].currentData(); t=lambda k:self.fields[k].text().strip()
        flc=v("largest_motor_flc_a"); lra=v("motor_lra_a")
        return ATSInput(project_name=t("project_name") or "ATS sizing",voltage_v=v("voltage_v"),phases=d("phases"),poles=d("poles"),frequency_hz=v("frequency_hz"),load_type=d("load_type"),load_current_a=v("load_current_a"),continuous_fraction=v("continuous_fraction"),power_factor=v("power_factor"),largest_motor_flc_a=flc if flc>0 and lra<=0 else None,motor_start_multiplier=v("motor_start_multiplier"),motor_lra_a=lra if lra>0 else None,available_fault_ka=v("available_fault_ka"),upstream_device=d("upstream_device"),application=d("application"),short_time_coordination_required=self.fields["short_time_coordination_required"].isChecked())
    def run_engine(self,model):return size_ats(model)
    def render_diagram(self,r):return ats_diagram(r)
    def summarize(self,r):
        return [f"Required continuous rating: {r['required_current_a']:.1f} A; selected frame {r['frame_a']} A, {r['poles']} pole",f"Available fault current: {r['fault_ka']:.1f} kA; screening WCR ({r['inputs']['upstream_device']}): {r['wcr_ka']:.1f} kA — {'PASS' if r['wcr_pass'] else 'FAIL'}",f"NEC application: {r['inputs']['application']}",f"Largest motor LRA screen: {r['motor_lra_a']:.1f} A" if r['motor_lra_a'] else "Largest motor not entered",f"Highest generic catalog WCR: {r['maximum_catalog_wcr_ka']:g} kA","Not a UL 1008 listing or selective-coordination study. Confirm the exact manufacturer/OCPD combination and fault duration."]
    def _apply_dump(self,d):
        self.fields["project_name"].setText(d.get("project_name",""))
        for key in ("phases","poles","load_type","upstream_device","application"): self._set_choice(key,d.get(key))
        for key in ("voltage_v","frequency_hz","load_current_a","continuous_fraction","power_factor","available_fault_ka","motor_start_multiplier"): self.fields[key].setValue(d.get(key,0))
        self.fields["largest_motor_flc_a"].setValue(d.get("largest_motor_flc_a") or 0); self.fields["motor_lra_a"].setValue(d.get("motor_lra_a") or 0); self.fields["short_time_coordination_required"].setChecked(d.get("short_time_coordination_required",False)); self._sync_visibility()
