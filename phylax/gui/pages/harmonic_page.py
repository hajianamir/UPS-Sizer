"""Harmonic filter design page with themed frequency-scan curve."""
from __future__ import annotations
from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget
from ...core.harmonic import HarmonicInput,design_filter
from ...diagrams.harmonic_filter_sld import harmonic_diagram
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from ..theme.manager import ThemeManager
from .screening_page_base import ScreeningPage

class HarmonicPage(ScreeningPage):
    module_key="harmonic"; module_title="Harmonic & Filter Sizing"
    module_subtitle="Single-tuned / damped high-pass branch screening, frequency scan and IEEE 519 PCC estimate. Detailed network study required."
    report_stem="Harmonic_report"; model_class=HarmonicInput; metric_key="post_filter_tdd_pct"; metric_label="Estimated post-filter TDD"; metric_unit="%"; pass_key="pass"
    def __init__(self,parent=None):
        super().__init__(parent)
        self.plot_canvas=PlotCanvas(); self.findChild(QTabWidget,"ModuleResultTabs").addTab(self.plot_canvas,"Frequency scan")
    def build_form(self):
        f=self._group("Supply and nonlinear load")
        self._line(f,"project_name","Project","Harmonic filter sizing"); self._number(f,"voltage_v","PCC line-line voltage",400,1,100000," V",1); self._number(f,"frequency_hz","System frequency",50,1,400," Hz",1)
        self._number(f,"short_circuit_mva","Short-circuit power at PCC",20,.001,1e7," MVA",2); self._number(f,"fundamental_current_a","Fundamental current I1",100,.01,100000," A",2); self._number(f,"maximum_demand_current_a","Maximum demand current IL",100,.01,100000," A",2)
        self._choice(f,"spectrum_type","Load spectrum",[("6-pulse rectifier","six_pulse"),("12-pulse rectifier","twelve_pulse"),("VFD","vfd"),("IT load","it_load"),("Custom","custom")],"six_pulse")
        g=self._group("Custom harmonic current (% of fundamental)")
        for h in (3,5,7,9,11,13,17,19,23,25): self._number(g,f"ih_{h}",f"I{h} / I1",0,0,300," %",2)
        f=self._group("Filter and compliance target")
        self._choice(f,"filter_type","Filter type",[("Single tuned","single_tuned"),("Damped high-pass","high_pass")],"single_tuned")
        self._number(f,"tuning_harmonic","Tune / cutoff order",5,2,25,"th",0); self._number(f,"capacitor_kvar","Filter capacitor reactive power",50,.01,1e6," kVAr",2); self._number(f,"quality_factor","Quality factor",40,5,200,"",1)
        self._number(f,"thdv_limit_pct","THDv limit (0 = IEEE 519 voltage row)",0,0,20," %",2); self._number(f,"tdd_limit_pct","TDD limit (0 = IEEE 519 Isc/IL row)",0,0,100," %",2)
        self.fields["spectrum_type"].currentIndexChanged.connect(self._sync_visibility); self._sync_visibility()
    def _sync_visibility(self,*_):
        visible=self.fields["spectrum_type"].currentData()=="custom"
        for h in (3,5,7,9,11,13,17,19,23,25):self.set_input_visible(f"ih_{h}",visible)
    def collect_model(self)->BaseModel:
        v=lambda k:self.fields[k].value(); d=lambda k:self.fields[k].currentData(); t=lambda k:self.fields[k].text().strip()
        spectrum={h:v(f"ih_{h}") for h in (3,5,7,9,11,13,17,19,23,25) if v(f"ih_{h}")>0}
        return HarmonicInput(project_name=t("project_name") or "Harmonic filter sizing",voltage_v=v("voltage_v"),frequency_hz=v("frequency_hz"),short_circuit_mva=v("short_circuit_mva"),fundamental_current_a=v("fundamental_current_a"),maximum_demand_current_a=v("maximum_demand_current_a"),spectrum_type=d("spectrum_type"),harmonic_spectrum_pct=spectrum,filter_type=d("filter_type"),tuning_harmonic=int(v("tuning_harmonic")),capacitor_kvar=v("capacitor_kvar"),quality_factor=v("quality_factor"),thdv_limit_pct=v("thdv_limit_pct") or None,tdd_limit_pct=v("tdd_limit_pct") or None)
    def run_engine(self,model):return design_filter(model)
    def render_diagram(self,r):return harmonic_diagram(r)
    def summarize(self,r):
        return [
            f"Filter: {r['filter_type']} tuned/cutoff at h={r['tuning_harmonic']} ({r['tuning_frequency_hz']:.1f} Hz)",
            f"Per-phase components (screen): R={r['resistance_ohm']:.5g} Ω, L={r['inductance_h']:.5g} H, C={r['capacitance_f']:.5g} F",
            f"Pre-filter THDi {r['pre_filter_thdi_pct']:.2f}%; estimated post-filter THDi {r['post_filter_thdi_pct']:.2f}%",
            f"Estimated TDD {r['post_filter_tdd_pct']:.2f}% vs {r['tdd_limit_pct']:g}% — {'PASS' if r['tdd_pass'] else 'FAIL'}",
            f"Individual current harmonics (% IL): {'PASS' if r['individual_current_pass'] else 'FAIL'}",
            f"Estimated THDv {r['thdv_pct']:.2f}% vs {r['thdv_limit_pct']:g}% — {'PASS' if r['thdv_pct'] <= r['thdv_limit_pct'] else 'FAIL'}",
            f"Individual voltage harmonics: {'PASS' if r['individual_voltage_pass'] else 'FAIL'}",
            f"Dominant spectrum order: {r['dominant_harmonic']}; selected tune present: {r['tuning_present']}",
            "IEEE 519 screening estimates only. Limits apply at PCC; perform a network harmonic impedance study with measured or validated spectra.",
        ]
    def _apply_dump(self,d):
        self.fields["project_name"].setText(d.get("project_name",""))
        for key in ("spectrum_type","filter_type"):self._set_choice(key,d.get(key))
        for key in ("voltage_v","frequency_hz","short_circuit_mva","fundamental_current_a","maximum_demand_current_a","tuning_harmonic","capacitor_kvar","quality_factor"):self.fields[key].setValue(d.get(key,0))
        self.fields["thdv_limit_pct"].setValue(d.get("thdv_limit_pct") or 0);self.fields["tdd_limit_pct"].setValue(d.get("tdd_limit_pct") or 0)
        harmonic=d.get("harmonic_spectrum_pct",{})
        for h in (3,5,7,9,11,13,17,19,23,25): self.fields[f"ih_{h}"].setValue(harmonic.get(str(h),harmonic.get(h,0)))
        self._sync_visibility()
    def refresh_plot(self):
        if not self.results:return
        fig=self.plot_canvas.figure; fig.clear(); ax=fig.add_subplot(111); scan=self.results["frequency_scan"]
        orders=[x["order"] for x in scan]; ax.plot(orders,[x["filter_impedance_ohm"] for x in scan],label="Filter branch |Z|",linewidth=2); ax.plot(orders,[x["source_impedance_ohm"] for x in scan],label="Source |Z|",linewidth=1.5)
        ax.axvline(self.results["tuning_harmonic"],linestyle="--",label="Tune / cutoff"); ax.set_yscale("log"); ax.set_xlabel("Harmonic order"); ax.set_ylabel("Impedance magnitude (Ω)"); ax.set_title("Reduced-order frequency scan"); ax.grid(True,which="both",alpha=.3);ax.legend();apply_plot_theme(fig,ThemeManager.instance().resolved_mode());self.plot_canvas.canvas.draw_idle()
    def refresh_plot_theme(self):
        if self.plot_canvas.figure.axes:apply_plot_theme(self.plot_canvas.figure,ThemeManager.instance().resolved_mode());self.plot_canvas.canvas.draw_idle()
