"""Ground Grid Sizing UI (IEEE Std 80-2013 uniform-soil screen)."""
from __future__ import annotations

from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget

from ...core.ground_grid import GroundGridInput, size_ground_grid
from ...diagrams.new_modules import ground_grid_diagram
from ..theme.manager import ThemeManager
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from .screening_page_base import ScreeningPage


class GroundGridPage(ScreeningPage):
    module_key = "ground_grid"
    module_title = "Ground Grid Sizing"
    module_subtitle = "IEEE Std 80-2013 uniform-soil screen: touch/step limits, conductor sizing, Sverak Rg, GPR and mesh/step voltages. Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
    report_stem = "Ground_grid_report"
    model_class = GroundGridInput
    metric_key = "grid_resistance_ohm"
    metric_label = "Grid resistance"
    metric_unit = "Ω"
    pass_key = "pass"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plot_canvas = PlotCanvas()
        self.findChild(QTabWidget, "ModuleResultTabs").addTab(self.plot_canvas, "Touch / step voltages")

    def build_form(self):
        f = self._group("Soil & surface layer")
        self._line(f, "project_name", "Project", "Ground grid sizing")
        self._line(f, "grid_id", "Grid ID", "GG-001")
        self._number(f, "soil_resistivity_ohm_m", "Soil resistivity ρ", 100.0, 1.0, 50000.0, " Ω·m", 1)
        self._number(f, "surface_resistivity_ohm_m", "Surface layer ρs", 2500.0, 1.0, 50000.0, " Ω·m", 1)
        self._number(f, "surface_thickness_m", "Surface thickness hs", 0.15, 0.0, 2.0, " m", 2)
        self._choice(f, "body_weight_kg", "Body weight basis", [("50 kg (conservative)", 50), ("70 kg", 70)], 50)

        f = self._group("Fault parameters & conductor")
        self._number(f, "fault_current_ka", "Symmetrical earth fault If", 20.0, 0.1, 200.0, " kA", 2)
        self._number(f, "split_factor_sf", "Current division Sf", 0.6, 0.05, 1.0, "", 2)
        self._number(f, "projection_factor_cp", "Projection factor Cp", 1.0, 1.0, 2.0, "", 2)
        self._number(f, "xr_ratio", "X/R ratio", 15.0, 0.1, 200.0, "", 1)
        self._choice(f, "frequency_hz", "System frequency", [("50 Hz", 50), ("60 Hz", 60)], 50)
        self._number(f, "fault_duration_s", "Fault duration (tf = ts = tc)", 0.5, 0.02, 5.0, " s", 2)
        self._number(f, "ambient_temp_c", "Ambient temperature Ta", 40.0, -20.0, 80.0, " °C", 1)
        self._choice(f, "material", "Conductor material", [
            ("Annealed copper (100%)", "copper_annealed"),
            ("Hard-drawn copper (97%)", "copper_hard_drawn"),
            ("CCS wire (40%)", "ccs_40"),
            ("CCS wire (30%)", "ccs_30"),
            ("Aluminium EC (61%)", "aluminium_ec"),
            ("Stainless steel 304", "stainless_304"),
        ], "copper_annealed")
        self._choice(f, "connection_type", "Joint type (Tm limit)", [
            ("Exothermic (1050 °C)", "exothermic"),
            ("Crimped (450 °C)", "crimped"),
            ("Bolted (250 °C)", "bolted"),
        ], "exothermic")

        f = self._group("Grid geometry & rods")
        self._number(f, "grid_length_x_m", "Grid length Lx", 30.0, 2.0, 500.0, " m", 1)
        self._number(f, "grid_width_y_m", "Grid width Ly", 25.0, 2.0, 500.0, " m", 1)
        self._number(f, "mesh_spacing_m", "Target mesh spacing D", 5.0, 1.0, 50.0, " m", 1)
        self._number(f, "burial_depth_m", "Burial depth h", 0.6, 0.2, 3.0, " m", 2)
        self._integer(f, "num_rods", "Number of rods", 8, 0, 500, " ea")
        self._number(f, "rod_length_m", "Rod length", 3.0, 1.0, 30.0, " m", 1)

    def collect_model(self) -> BaseModel:
        v = lambda k: self.fields[k].value()
        d = lambda k: self.fields[k].currentData()
        t = lambda k: self.fields[k].text().strip()
        return GroundGridInput(
            project_name=t("project_name") or "Ground grid sizing",
            grid_id=t("grid_id") or "GG-001",
            soil_resistivity_ohm_m=v("soil_resistivity_ohm_m"),
            surface_resistivity_ohm_m=v("surface_resistivity_ohm_m"),
            surface_thickness_m=v("surface_thickness_m"),
            body_weight_kg=int(d("body_weight_kg")),
            fault_current_ka=v("fault_current_ka"),
            split_factor_sf=v("split_factor_sf"),
            projection_factor_cp=v("projection_factor_cp"),
            xr_ratio=v("xr_ratio"),
            frequency_hz=int(d("frequency_hz")),
            fault_duration_s=v("fault_duration_s"),
            ambient_temp_c=v("ambient_temp_c"),
            material=d("material"),
            connection_type=d("connection_type"),
            grid_length_x_m=v("grid_length_x_m"),
            grid_width_y_m=v("grid_width_y_m"),
            mesh_spacing_m=v("mesh_spacing_m"),
            burial_depth_m=v("burial_depth_m"),
            num_rods=int(v("num_rods")),
            rod_length_m=v("rod_length_m"),
        )

    def run_engine(self, model):
        return size_ground_grid(model)

    def render_diagram(self, r):
        return ground_grid_diagram(r)

    def summarize(self, r):
        return [
            f"Conductor: {r['selected_conductor_mm2']:.0f} mm² (min Eq. 37 = {r['min_conductor_mm2']:.1f} mm² / {r['min_conductor_kcmil']:.1f} kcmil)",
            f"Grid resistance Rg: {r['grid_resistance_ohm']:.3f} Ω | GPR: {r['gpr_v']:.1f} V (IG = {r['max_grid_current_a']:.0f} A, Df = {r['decrement_factor_df']:.3f})",
            f"Touch voltage Em: {r['e_mesh_v']:.1f} V vs limit {r['e_touch_limit_v']:.1f} V — {'PASS' if r['touch_pass'] else 'FAIL'}",
            f"Step voltage Es: {r['e_step_v']:.1f} V vs limit {r['e_step_limit_v']:.1f} V — {'PASS' if r['step_pass'] else 'FAIL'}",
            f"Mesh layout: {r['nx']}×{r['ny']} conductors (D_eff = {r['effective_spacing_m']:.2f} m, LC = {r['lc_m']:.1f} m, LR = {r['lr_m']:.1f} m)",
            "",
            "References:",
            *[f"  - {ref}" for ref in r.get("references", [])],
            "",
            r["disclaimer"],
        ]

    def _apply_dump(self, d):
        self.fields["project_name"].setText(d.get("project_name", "Ground grid sizing"))
        self.fields["grid_id"].setText(d.get("grid_id", "GG-001"))
        for key in ("body_weight_kg", "frequency_hz", "material", "connection_type"):
            self._set_choice(key, d.get(key))
        for key in (
            "soil_resistivity_ohm_m", "surface_resistivity_ohm_m", "surface_thickness_m",
            "fault_current_ka", "split_factor_sf", "projection_factor_cp", "xr_ratio",
            "fault_duration_s", "ambient_temp_c", "grid_length_x_m", "grid_width_y_m",
            "mesh_spacing_m", "burial_depth_m", "num_rods", "rod_length_m",
        ):
            self.fields[key].setValue(d.get(key, 0))

    def refresh_plot(self):
        if not self.results:
            return
        fig = self.plot_canvas.figure
        fig.clear()
        ax = fig.add_subplot(111)
        labels = ["Touch (Em vs limit)", "Step (Es vs limit)"]
        actual = [self.results["e_mesh_v"], self.results["e_step_v"]]
        limits = [self.results["e_touch_limit_v"], self.results["e_step_limit_v"]]
        x = [0, 1]
        w = 0.34
        ax.bar([i - w / 2 for i in x], actual, width=w, label="Calculated (V)", color="#ea580c")
        ax.bar([i + w / 2 for i in x], limits, width=w, label="Tolerable limit (V)", color="#0d9488")
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylabel("Voltage (V)")
        ax.set_title("IEEE 80 touch & step voltage comparison")
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        apply_plot_theme(fig, ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
