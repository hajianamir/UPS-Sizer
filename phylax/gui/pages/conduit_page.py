"""Conduit / Flexible Conduit Sizing UI."""
from __future__ import annotations

from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget

from ...core.conduit import ConduitCableEntry, ConduitInput, size_conduit
from ...diagrams.new_modules import conduit_diagram
from ..theme.manager import ThemeManager
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from .screening_page_base import ScreeningPage


class ConduitPage(ScreeningPage):
    module_key = "conduit"
    module_title = "Conduit / Flexible Conduit"
    module_subtitle = "Space-factor fill, 3-conductor jamming ratio and bend-angle screening (IEC 60364-5-52 / IEC 61386 / NEC Ch. 9). Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
    report_stem = "Conduit_report"
    model_class = ConduitInput
    metric_key = "fill_pct"
    metric_label = "Space factor"
    metric_unit = "%"
    pass_key = "pass"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plot_canvas = PlotCanvas()
        self.findChild(QTabWidget, "ModuleResultTabs").addTab(self.plot_canvas, "Fill comparison")

    def build_form(self):
        f = self._group("Conduit run")
        self._line(f, "project_name", "Project", "Conduit sizing")
        self._line(f, "run_id", "Run ID", "CND-001")
        self._choice(f, "conduit_type", "Conduit type", [
            ("Rigid PVC (IEC 61386-21)", "rigid_pvc_iec"),
            ("Rigid UPVC heavy-duty", "rigid_pvc_heavy_duty"),
            ("Flexible corrugated (IEC 61386-23)", "flexible_iec_61386_23"),
            ("EMT (NEC Ch. 9)", "emt_nec"),
            ("IMC (NEC Ch. 9)", "imc_nec"),
            ("FMC / LFMC (NEC Art. 348/350)", "fmc_lfmc_nec"),
        ], "rigid_pvc_iec")
        self._choice(f, "standard_mode", "Fill standard", [
            ("IEC 60364 / 61386 (flat 40%)", "iec_60364_40"),
            ("NEC Ch. 9 Table 1 (53/31/40%)", "nec_ch9"),
            ("AS/NZS 3000 (50/33/40%)", "as_nzs_3000"),
        ], "iec_60364_40")
        self._number(f, "run_length_m", "Run length", 10.0, 0.05, 1000.0, " m", 2)
        self._number(f, "total_bend_degrees", "Cumulative bends", 180.0, 0.0, 1080.0, " °", 0)
        self._number(f, "spare_pct", "Spare area allowance", 0.0, 0.0, 100.0, " %", 1)
        self._check(f, "is_nipple", "Conduit nipple (≤ 0.6 m, NEC 60%)", False)
        self._check(f, "flexible_has_internal_egc", "Internal EGC installed (if flex > 1.83 m)", True)

        f = self._group("Cable group 1 (primary)")
        self._line(f, "c1_name", "Description", "3C+E Power cable")
        self._number(f, "c1_od", "Overall diameter", 12.0, 0.5, 500.0, " mm", 2)
        self._integer(f, "c1_qty", "Quantity", 1, 1, 200, " ea")

        f = self._group("Cable group 2 (optional)")
        self._line(f, "c2_name", "Description", "Control cable")
        self._number(f, "c2_od", "Overall diameter", 8.5, 0.5, 500.0, " mm", 2)
        self._integer(f, "c2_qty", "Quantity (0 = omit)", 2, 0, 200, " ea")

    def collect_model(self) -> BaseModel:
        v = lambda k: self.fields[k].value()
        d = lambda k: self.fields[k].currentData()
        t = lambda k: self.fields[k].text().strip()
        cables = [ConduitCableEntry(name=t("c1_name") or "Cable 1", outer_diameter_mm=v("c1_od"), quantity=int(v("c1_qty")))]
        if int(v("c2_qty")) > 0:
            cables.append(ConduitCableEntry(name=t("c2_name") or "Cable 2", outer_diameter_mm=v("c2_od"), quantity=int(v("c2_qty"))))
        return ConduitInput(
            project_name=t("project_name") or "Conduit sizing",
            run_id=t("run_id") or "CND-001",
            conduit_type=d("conduit_type"),
            standard_mode=d("standard_mode"),
            run_length_m=v("run_length_m"),
            total_bend_degrees=v("total_bend_degrees"),
            spare_pct=v("spare_pct"),
            is_nipple=self.fields["is_nipple"].isChecked(),
            flexible_has_internal_egc=self.fields["flexible_has_internal_egc"].isChecked(),
            cables=cables,
        )

    def run_engine(self, model):
        return size_conduit(model)

    def render_diagram(self, r):
        return conduit_diagram(r)

    def summarize(self, r):
        jam_txt = "N/A" if r["jam_ratio"] is None else f"{r['jam_ratio']:.2f} ({'RISK' if r['jam_risk'] else 'OK'})"
        lines = [
            f"Selected conduit: {r['selected_nominal']} (ID {r['selected_id_mm']:.2f} mm)",
            f"Space factor: {r['fill_pct']:.2f}% (limit {r['fill_limit_pct']:g}%) — {'PASS' if r['fits_fill'] else 'FAIL'}",
            f"Cable area (design): {r['cable_area_total_mm2']:.1f} mm² ({r['total_cable_count']} cables)",
            f"Minimum required ID: {r['min_id_mm']:.2f} mm | Min bend radius: {r['min_bend_radius_mm']:.0f} mm",
            f"3-conductor jamming ratio: {jam_txt}",
            "",
            "References:",
            *[f"  - {ref}" for ref in r.get("references", [])],
            "",
            r["disclaimer"],
        ]
        return lines

    def _apply_dump(self, d):
        self.fields["project_name"].setText(d.get("project_name", "Conduit sizing"))
        self.fields["run_id"].setText(d.get("run_id", "CND-001"))
        self._set_choice("conduit_type", d.get("conduit_type", "rigid_pvc_iec"))
        self._set_choice("standard_mode", d.get("standard_mode", "iec_60364_40"))
        self.fields["run_length_m"].setValue(d.get("run_length_m", 10.0))
        self.fields["total_bend_degrees"].setValue(d.get("total_bend_degrees", 180.0))
        self.fields["spare_pct"].setValue(d.get("spare_pct", 0.0))
        self.fields["is_nipple"].setChecked(bool(d.get("is_nipple", False)))
        self.fields["flexible_has_internal_egc"].setChecked(bool(d.get("flexible_has_internal_egc", True)))
        cables = d.get("cables") or []
        if cables:
            self.fields["c1_name"].setText(cables[0].get("name", "Cable 1"))
            self.fields["c1_od"].setValue(cables[0].get("outer_diameter_mm", 12.0))
            self.fields["c1_qty"].setValue(cables[0].get("quantity", 1))
        if len(cables) > 1:
            self.fields["c2_name"].setText(cables[1].get("name", "Cable 2"))
            self.fields["c2_od"].setValue(cables[1].get("outer_diameter_mm", 8.5))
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
        labels = [c["nominal"] for c in curve]
        fills = [c["fill_pct"] for c in curve]
        colors = ["#16a34a" if c["fits"] and not c["jam_risk"] else "#dc2626" for c in curve]
        ax.bar(labels, fills, color=colors)
        ax.axhline(self.results["fill_limit_pct"], linestyle="--", color="#0f172a", label=f"Limit ({self.results['fill_limit_pct']:g}%)")
        ax.set_ylabel("Space factor (%)")
        ax.set_title("Conduit fill across catalog sizes")
        ax.tick_params(axis="x", rotation=35)
        ax.grid(True, axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        apply_plot_theme(fig, ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
