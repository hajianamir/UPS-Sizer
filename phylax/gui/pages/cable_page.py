"""Cable Sizing UI: ampacity, AC/DC drop and optional motor start screen."""
from __future__ import annotations
from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget
from ...core.cable import CableInput, size_cable
from ...diagrams.cable_schedule import cable_diagram
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from ..theme.manager import ThemeManager
from .screening_page_base import ScreeningPage

class CablePage(ScreeningPage):
    module_key="cable"; module_title="Cable Sizing (AC / DC)"
    module_subtitle="Conductor ampacity, voltage drop and motor-starting terminal-voltage screening. Catalog values are illustrative; verify code tables and manufacturer data."
    report_stem="Cable_report"; model_class=CableInput; metric_key="selected_size_mm2"; metric_label="Selected conductor"; metric_unit="mm²"; pass_key="selected_pass"
    def __init__(self,parent=None):
        super().__init__(parent)
        self.plot_canvas=PlotCanvas(); self.findChild(QTabWidget,"ModuleResultTabs").addTab(self.plot_canvas,"Cable sizing curve")
    def build_form(self):
        f=self._group("Circuit and load")
        self._line(f,"project_name","Project","Cable sizing"); self._line(f,"circuit_id","Circuit ID","C-001")
        self._choice(f,"circuit_type","Circuit type",[("AC single-phase","ac_single"),("AC three-phase","ac_three"),("DC unipolar","dc_unipolar"),("DC bipolar balanced","dc_bipolar")],"ac_three")
        self._number(f,"voltage_v","Nominal voltage",400,1,100000," V",1); self._number(f,"frequency_hz","Frequency",50,1,400," Hz",1)
        self._choice(f,"load_basis","Load entered as",[("Current","current"),("Active power","kw"),("Apparent power","kva")],"current")
        self._number(f,"load_current_a","Load current",100,.01,100000," A",2); self._number(f,"load_kw","Active load power",0,0,1e8," kW",2); self._number(f,"load_kva","Apparent load power",0,0,1e8," kVA",2)
        self._number(f,"power_factor","Power factor",.85,.05,1,"",3); self._number(f,"length_m","One-way route length",50,.01,100000," m",1)
        f=self._group("Cable and installation")
        self._choice(f,"conductor","Conductor",["copper","aluminium"],"copper"); self._choice(f,"insulation","Insulation",["PVC","XLPE","EPR"],"XLPE")
        self._choice(f,"installation_method","IEC reference method",["A1","A2","B1","B2","C","D1","D2","E","F","G"],"C")
        self._number(f,"ambient_c","Ambient temperature",30,0,70," °C",1); self._number(f,"grouped_circuits","Grouped circuits",1,1,20,"",0); self._number(f,"soil_resistivity_k_m_w","Soil thermal resistivity",2.5,.1,5," K·m/W",2)
        f=self._group("Voltage-drop criteria / motor start")
        self._number(f,"steady_drop_limit_pct","Steady drop limit",3,.1,20," %",2)
        self._choice(f,"starting_basis","Motor-start input",[("Omit starting check","none"),("Current multiplier","multiplier"),("Direct starting current","direct")],"none")
        self._number(f,"motor_start_multiplier","Starting-current multiplier",6,1.01,15," ×",2); self._number(f,"motor_start_current_a","Direct starting current",0,0,100000," A",1)
        self._number(f,"start_drop_limit_pct","Starting drop limit",15,.1,50," %",2); self._number(f,"minimum_motor_terminal_pct","Minimum motor terminal voltage",85,1,100," %",1)
        self.fields["load_basis"].currentIndexChanged.connect(self._sync_visibility)
        self.fields["circuit_type"].currentIndexChanged.connect(self._sync_visibility)
        self.fields["starting_basis"].currentIndexChanged.connect(self._sync_visibility)
        self._sync_visibility()
    def _sync_visibility(self,*_):
        basis=self.fields["load_basis"].currentData()
        self.set_input_visible("load_current_a",basis=="current"); self.set_input_visible("load_kw",basis=="kw"); self.set_input_visible("load_kva",basis=="kva")
        is_ac=self.fields["circuit_type"].currentData().startswith("ac_")
        self.set_input_visible("frequency_hz",is_ac); self.set_input_visible("power_factor",is_ac)
        start_basis=self.fields["starting_basis"].currentData()
        self.set_input_visible("motor_start_multiplier",start_basis=="multiplier"); self.set_input_visible("motor_start_current_a",start_basis=="direct")
        for key in ("start_drop_limit_pct","minimum_motor_terminal_pct"):self.set_input_visible(key,start_basis!="none")
    def collect_model(self)->BaseModel:
        v=lambda k:self.fields[k].value(); d=lambda k:self.fields[k].currentData(); t=lambda k:self.fields[k].text().strip()
        start_basis=d("starting_basis"); basis=d("load_basis")
        return CableInput(project_name=t("project_name") or "Cable sizing",circuit_id=t("circuit_id") or "C-001",circuit_type=d("circuit_type"),voltage_v=v("voltage_v"),frequency_hz=v("frequency_hz"),load_basis=basis,load_current_a=v("load_current_a"),load_kw=v("load_kw") if basis=="kw" and v("load_kw")>0 else None,load_kva=v("load_kva") if basis=="kva" and v("load_kva")>0 else None,power_factor=v("power_factor"),length_m=v("length_m"),conductor=d("conductor"),insulation=d("insulation"),installation_method=d("installation_method"),ambient_c=v("ambient_c"),grouped_circuits=int(v("grouped_circuits")),soil_resistivity_k_m_w=v("soil_resistivity_k_m_w"),steady_drop_limit_pct=v("steady_drop_limit_pct"),motor_start_multiplier=v("motor_start_multiplier") if start_basis=="multiplier" else None,motor_start_current_a=v("motor_start_current_a") if start_basis=="direct" else None,start_drop_limit_pct=v("start_drop_limit_pct"),minimum_motor_terminal_pct=v("minimum_motor_terminal_pct"))
    def run_engine(self,model):return size_cable(model)
    def render_diagram(self,r):return cable_diagram(r)
    def summarize(self,r):
        start="Not assessed" if r["starting_current_a"] is None else f"{r['starting_drop_pct']:.2f}% drop / {100-r['starting_drop_pct']:.1f}% terminal voltage — {'PASS' if r['starting_pass'] else 'FAIL'}"
        return [f"Selected: {r['selected_size_mm2']:g} mm² {r['inputs']['conductor']} (AWG equivalent {r['awg_equivalent'] or 'not tabulated'})",f"Derated ampacity: {r['ampacity_a']:.1f} A; utilisation {r['ampacity_utilization_pct']:.1f}%",f"Steady drop: {r['steady_drop_v']:.2f} V ({r['steady_drop_pct']:.2f}%) — {'PASS' if r['steady_pass'] else 'FAIL'}",f"Ampacity-only size: {r['ampacity_only_size_mm2'] or 'none'} mm²",f"Motor start: {start}","Preliminary screening only; exact cable construction, correction tables and route-specific thermal conditions are not certified."]
    def _apply_dump(self,d):
        for key in ("project_name","circuit_id"):
            self.fields[key].setText(d.get(key,""))
        for key in ("circuit_type","load_basis","conductor","insulation","installation_method"):
            self._set_choice(key,d.get(key))
        start_basis="direct" if d.get("motor_start_current_a") else "multiplier" if d.get("motor_start_multiplier") else "none"
        self._set_choice("starting_basis",start_basis)
        for key in ("voltage_v","frequency_hz","load_current_a","load_kw","load_kva","power_factor","length_m","ambient_c","grouped_circuits","soil_resistivity_k_m_w","steady_drop_limit_pct","start_drop_limit_pct","minimum_motor_terminal_pct","motor_start_current_a"):
            self.fields[key].setValue(d.get(key,0) or 0)
        self.fields["motor_start_multiplier"].setValue(d.get("motor_start_multiplier") or 6)
        self._sync_visibility()
    def refresh_plot(self):
        if not self.results:return
        fig=self.plot_canvas.figure; fig.clear(); ax=fig.add_subplot(111); curve=self.results["sizing_curve"]
        x=[r["size_mm2"] for r in curve]; ax.plot(x,[r["derated_ampacity_a"] for r in curve],marker="o",label="Derated ampacity (A)"); ax.axhline(self.results["inputs"]["load_current_a"],linestyle="--",label="Load (A)")
        ax.set_xscale("log"); ax.set_xlabel("Conductor area (mm²)"); ax.set_ylabel("Current (A)"); ax.set_title("Ampacity selection curve"); ax.grid(True,alpha=.3); ax.legend(); apply_plot_theme(fig,ThemeManager.instance().resolved_mode()); self.plot_canvas.canvas.draw_idle()
    def refresh_plot_theme(self):
        if self.plot_canvas.figure.axes:apply_plot_theme(self.plot_canvas.figure,ThemeManager.instance().resolved_mode()); self.plot_canvas.canvas.draw_idle()
