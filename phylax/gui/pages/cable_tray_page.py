"""Cable Tray / Ladder Sizing UI."""
from __future__ import annotations

from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget

from ...core.cable_tray import CableTrayInput, TrayCableEntry, size_cable_tray
from ...diagrams.new_modules import cable_tray_diagram
from ..theme.manager import ThemeManager
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from .screening_page_base import ScreeningPage


class CableTrayPage(ScreeningPage):
    module_key = "cable_tray"
    module_title = "Cable Tray / Ladder"
    module_subtitle = "Usable cross-section fill, single-layer width, SWL load-span and deflection screening (IEC 61537 / NEMA VE 1). Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
    report_stem = "Cable_tray_report"
    model_class = CableTrayInput
    metric_key = "selected_width_mm"
    metric_label = "Selected width"
    metric_unit = "mm"
    pass_key = "pass"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plot_canvas = PlotCanvas()
        self.findChild(QTabWidget, "ModuleResultTabs").addTab(self.plot_canvas, "Fill vs tray size")

    def build_form(self):
        f = self._group("Tray system & span")
        self._line(f, "project_name", "Project", "Cable tray sizing")
        self._line(f, "run_id", "Run ID", "TR-001")
        self._choice(f, "tray_type", "Tray type", [
            ("Cable ladder", "cable_ladder"),
            ("Perforated tray", "perforated_tray"),
            ("Solid-bottom tray", "solid_bottom_tray"),
        ], "cable_ladder")
        self._choice(f, "arrangement", "Cable arrangement", [
            ("Multi-layer / mixed (40%)", "multi_layer"),
            ("Single-layer power (50%)", "single_layer"),
            ("Control / signal (50%)", "control_signal"),
        ], "multi_layer")
        self._choice(f, "standard", "Load standard", [
            ("IEC 61537 (SF 1.7)", "iec_61537"),
            ("NEMA VE 1 (SF 1.5)", "nema_ve1"),
        ], "iec_61537")
        self._number(f, "support_span_m", "Support span", 2.0, 0.25, 8.0, " m", 2)
        self._number(f, "route_length_m", "Route length", 30.0, 0.5, 10000.0, " m", 1)
        self._number(f, "rail_flange_deduction_mm", "Rail flange deduction", 25.0, 0.0, 100.0, " mm", 1)
        self._number(f, "spare_pct", "Spare allowance", 0.0, 0.0, 100.0, " %", 1)
        self._number(f, "accessory_weight_kg_m", "Covers / accessories", 0.0, 0.0, 100.0, " kg/m", 2)

        f = self._group("Cable group 1 (primary)")
        self._line(f, "c1_name", "Description", "LV Power 3C×185 mm²")
        self._number(f, "c1_od", "Overall diameter", 38.0, 1.0, 300.0, " mm", 1)
        self._number(f, "c1_wt", "Unit weight", 2.5, 0.01, 200.0, " kg/m", 2)
        self._integer(f, "c1_qty", "Quantity", 12, 1, 500, " ea")

        f = self._group("Cable group 2 (optional)")
        self._line(f, "c2_name", "Description", "Control cable")
        self._number(f, "c2_od", "Overall diameter", 14.0, 1.0, 300.0, " mm", 1)
        self._number(f, "c2_wt", "Unit weight", 0.4, 0.01, 200.0, " kg/m", 2)
        self._integer(f, "c2_qty", "Quantity (0 = omit)", 0, 0, 500, " ea")

    def collect_model(self) -> BaseModel:
        v = lambda k: self.fields[k].value()
        d = lambda k: self.fields[k].currentData()
        t = lambda k: self.fields[k].text().strip()
        cables = [TrayCableEntry(name=t("c1_name") or "Cable 1", outer_diameter_mm=v("c1_od"), weight_kg_m=v("c1_wt"), quantity=int(v("c1_qty")))]
        if int(v("c2_qty")) > 0:
            cables.append(TrayCableEntry(name=t("c2_name") or "Cable 2", outer_diameter_mm=v("c2_od"), weight_kg_m=v("c2_wt"), quantity=int(v("c2_qty"))))
        return CableTrayInput(
            project_name=t("project_name") or "Cable tray sizing",
            run_id=t("run_id") or "TR-001",
            tray_type=d("tray_type"),
            arrangement=d("arrangement"),
            standard=d("standard"),
            support_span_m=v("support_span_m"),
            route_length_m=v("route_length_m"),
            rail_flange_deduction_mm=v("rail_flange_deduction_mm"),
            spare_pct=v("spare_pct"),
            accessory_weight_kg_m=v("accessory_weight_kg_m"),
            cables=cables,
        )

    def run_engine(self, model):
        return size_cable_tray(model)

    def render_diagram(self, r):
        return cable_tray_diagram(r)

    def summarize(self, r):
        return [
            f"Selected: {r['selected_width_mm']:.0f}×{r['selected_depth_mm']:.0f} mm — {r['selected_class']}",
            f"Fill ratio: {r['fill_pct']:.2f}% (limit {r['fill_limit_pct']:g}%) — {'PASS' if r['geom_pass'] else 'FAIL'}",
            f"Design load: {r['design_load_kg_m']:.2f} kg/m ({r['design_load_n_m']:.1f} N/m)",
            f"Estimated SWL @ {r['inputs']['support_span_m']:g} m: {r['swl_at_span_kg_m']:.1f} kg/m ({r['swl_utilization_pct']:.1f}% util) — {'PASS' if r['swl_pass'] else 'FAIL'}",
            f"IEC deflection limits: L/100 = {r['long_deflection_limit_iec_mm']:.1f} mm, W/20 = {r['transverse_deflection_limit_mm']:.1f} mm",
            "",
            "References:",
            *[f"  - {ref}" for ref in r.get("references", [])],
            "",
            r["disclaimer"],
        ]

    def _apply_dump(self, d):
        self.fields["project_name"].setText(d.get("project_name", "Cable tray sizing"))
        self.fields["run_id"].setText(d.get("run_id", "TR-001"))
        self._set_choice("tray_type", d.get("tray_type", "cable_ladder"))
        self._set_choice("arrangement", d.get("arrangement", "multi_layer"))
        self._set_choice("standard", d.get("standard", "iec_61537"))
        for key in ("support_span_m", "route_length_m", "rail_flange_deduction_mm", "spare_pct", "accessory_weight_kg_m"):
            self.fields[key].setValue(d.get(key, 0.0))
        cables = d.get("cables") or []
        if cables:
            self.fields["c1_name"].setText(cables[0].get("name", "Cable 1"))
            self.fields["c1_od"].setValue(cables[0].get("outer_diameter_mm", 38.0))
            self.fields["c1_wt"].setValue(cables[0].get("weight_kg_m", 2.5))
            self.fields["c1_qty"].setValue(cables[0].get("quantity", 12))
        if len(cables) > 1:
            self.fields["c2_name"].setText(cables[1].get("name", "Cable 2"))
            self.fields["c2_od"].setValue(cables[1].get("outer_diameter_mm", 14.0))
            self.fields["c2_wt"].setValue(cables[1].get("weight_kg_m", 0.4))
            self.fields["c2_qty"].setValue(cables[1].get("quantity", 0))
        else:
            self.fields["c2_qty"].setValue(0)

    def refresh_plot(self):
        if not self.results:
            return
        fig = self.plot_canvas.figure
        fig.clear()
        ax = fig.add_subplot(111)
        curve = self.results["sizing_curve"]
        labels = [f"{int(c['width_mm'])}×{int(c['depth_mm'])}" for c in curve]
        fills = [c["fill_pct"] for c in curve]
        colors = ["#16a34a" if c["meets_fill"] and c["meets_width"] else "#dc2626" for c in curve]
        ax.bar(labels, fills, color=colors)
        ax.axhline(self.results["fill_limit_pct"], linestyle="--", color="#0f172a", label=f"Limit ({self.results['fill_limit_pct']:g}%)")
        ax.set_ylabel("Fill ratio (%)")
        ax.set_title("Fill ratio across candidate tray sizes")
        ax.tick_params(axis="x", rotation=40)
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        apply_plot_theme(fig, ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
