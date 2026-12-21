"""Busbar Sizing UI (IEC 61439-1 / DIN 43671 / IEC 60865-1)."""
from __future__ import annotations

from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget

from ...core.busbar import BusbarInput, size_busbar
from ...diagrams.new_modules import busbar_diagram
from ..theme.manager import ThemeManager
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from .screening_page_base import ScreeningPage


class BusbarPage(ScreeningPage):
    module_key = "busbar"
    module_title = "Busbar Sizing"
    module_subtitle = "Continuous rating (DIN 43671), short-circuit thermal withstand and IEC 60865-1 electrodynamic force/stress screening. Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
    report_stem = "Busbar_report"
    model_class = BusbarInput
    metric_key = "selected_area_mm2"
    metric_label = "Selected area"
    metric_unit = "mm²"
    pass_key = "pass"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plot_canvas = PlotCanvas()
        self.findChild(QTabWidget, "ModuleResultTabs").addTab(self.plot_canvas, "Rating & stress")

    def build_form(self):
        f = self._group("Continuous load & installation")
        self._line(f, "project_name", "Project", "Busbar sizing")
        self._line(f, "busbar_id", "Busbar ID", "BB-001")
        self._choice(f, "material", "Material", [("Copper (E-Cu F30)", "copper"), ("Aluminium (EC)", "aluminium")], "copper")
        self._number(f, "rated_current_a", "Rated current In", 1000.0, 10.0, 20000.0, " A", 1)
        self._number(f, "ambient_temp_c", "Ambient temperature", 35.0, -20.0, 70.0, " °C", 1)
        self._number(f, "max_operating_temp_c", "Max continuous bar temp", 65.0, 40.0, 140.0, " °C", 1)
        self._choice(f, "bars_per_phase", "Parallel bars / phase", [("1 bar", 1), ("2 bars", 2), ("3 bars", 3), ("4 bars", 4)], 1)
        self._choice(f, "orientation", "Orientation", [("Vertical (on edge)", "edge"), ("Horizontal (flat)", "flat")], "edge")
        self._choice(f, "enclosure", "Enclosure cooling", [("Open air", "open_air"), ("Ventilated enclosure", "ventilated"), ("Sealed / IP54+", "sealed")], "ventilated")

        f = self._group("Short-circuit & mechanical geometry")
        self._number(f, "short_circuit_ka", "RMS fault current Isc", 35.0, 0.5, 200.0, " kA", 1)
        self._number(f, "fault_duration_s", "Fault duration t", 1.0, 0.02, 10.0, " s", 2)
        self._number(f, "xr_ratio", "X/R ratio", 10.0, 0.1, 100.0, "", 1)
        self._choice(f, "fault_type", "Fault type", [("Three-phase (√3/2)", "three_phase"), ("Two-phase (1.0)", "two_phase")], "three_phase")
        self._number(f, "phase_spacing_mm", "Phase spacing a", 100.0, 15.0, 1000.0, " mm", 1)
        self._number(f, "support_span_mm", "Support span l", 400.0, 50.0, 3000.0, " mm", 1)
        self._choice(f, "span_model", "Beam span model", [("Single span (β=1.0)", "single_span"), ("Multi-span (β=0.73)", "multi_span")], "single_span")
        self._choice(f, "k_mode", "Adiabatic k basis", [
            ("Conservative min(tab, calc)", "conservative"),
            ("Tabulated (Cu=143 / Al=91)", "tabulated"),
            ("Calculated from temps", "calculated"),
        ], "conservative")

    def collect_model(self) -> BaseModel:
        v = lambda k: self.fields[k].value()
        d = lambda k: self.fields[k].currentData()
        t = lambda k: self.fields[k].text().strip()
        return BusbarInput(
            project_name=t("project_name") or "Busbar sizing",
            busbar_id=t("busbar_id") or "BB-001",
            material=d("material"),
            rated_current_a=v("rated_current_a"),
            ambient_temp_c=v("ambient_temp_c"),
            max_operating_temp_c=v("max_operating_temp_c"),
            bars_per_phase=int(d("bars_per_phase")),
            orientation=d("orientation"),
            enclosure=d("enclosure"),
            short_circuit_ka=v("short_circuit_ka"),
            fault_duration_s=v("fault_duration_s"),
            xr_ratio=v("xr_ratio"),
            fault_type=d("fault_type"),
            phase_spacing_mm=v("phase_spacing_mm"),
            support_span_mm=v("support_span_mm"),
            span_model=d("span_model"),
            k_mode=d("k_mode"),
        )

    def run_engine(self, model):
        return size_busbar(model)

    def render_diagram(self, r):
        return busbar_diagram(r)

    def summarize(self, r):
        return [
            f"Selected busbar: {r['selected_label']} {r['inputs']['material']} ({r['selected_area_mm2']:.0f} mm²/phase)",
            f"Derated continuous rating: {r['derated_rating_a']:.1f} A ({r['ampacity_util_pct']:.1f}% util) — {'PASS' if r['meets_amp'] else 'FAIL'}",
            f"SC thermal withstand: {r['selected_area_mm2']:.0f} vs min {r['min_sc_area_mm2']:.1f} mm² (k={r['k_used']:.1f}, post-fault ≈ {r['theta_post_sc_c']:.1f} °C) — {'PASS' if r['meets_sc'] else 'FAIL'}",
            f"Peak force: {r['force_per_m_n']:.1f} N/m ({r['force_per_span_n']:.1f} N/span) at ip = {r['peak_current_ka']:.2f} kA",
            f"Bending stress: {r['stress_mpa']:.1f} MPa vs yield {r['yield_mpa']:g} MPa (max span {r['max_span_mm']:.0f} mm) — {'PASS' if r['meets_mech'] else 'FAIL'}",
            "",
            "References:",
            *[f"  - {ref}" for ref in r.get("references", [])],
            "",
            r["disclaimer"],
        ]

    def _apply_dump(self, d):
        self.fields["project_name"].setText(d.get("project_name", "Busbar sizing"))
        self.fields["busbar_id"].setText(d.get("busbar_id", "BB-001"))
        for key in ("material", "bars_per_phase", "orientation", "enclosure", "fault_type", "span_model", "k_mode"):
            self._set_choice(key, d.get(key))
        for key in ("rated_current_a", "ambient_temp_c", "max_operating_temp_c", "short_circuit_ka", "fault_duration_s", "xr_ratio", "phase_spacing_mm", "support_span_mm"):
            self.fields[key].setValue(d.get(key, 0))

    def refresh_plot(self):
        if not self.results:
            return
        fig = self.plot_canvas.figure
        fig.clear()
        ax = fig.add_subplot(111)
        curve = self.results["sizing_curve"]
        labels = [c["bar_label"] for c in curve]
        ratings = [c["derated_rating_a"] for c in curve]
        colors = ["#16a34a" if c["fits_all"] else "#dc2626" for c in curve]
        ax.bar(labels, ratings, color=colors)
        ax.axhline(self.results["inputs"]["rated_current_a"], linestyle="--", color="#0f172a", label="Rated current (A)")
        ax.set_ylabel("Derated rating (A)")
        ax.set_title("Busbar rating & combined pass/fail across catalog")
        ax.tick_params(axis="x", rotation=45)
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        apply_plot_theme(fig, ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
