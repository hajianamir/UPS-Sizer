"""Protective Device Coordination UI (IEEE 242 / IEC 60255-151 / IEEE C37.112)."""
from __future__ import annotations

from pydantic import BaseModel
from PySide6.QtWidgets import QTabWidget

from ...core.protection_coordination import (
    DeviceSpec,
    ProtectionCoordinationInput,
    size_protection_coordination,
)
from ...diagrams.new_modules import protection_coordination_diagram
from ..theme.manager import ThemeManager
from ..widgets.plot_canvas import PlotCanvas
from ..widgets.plot_theme import apply_plot_theme
from .screening_page_base import ScreeningPage

DEVICE_TYPES = [
    ("Static / numerical relay", "static_relay"),
    ("Electromechanical relay", "electromechanical_relay"),
    ("LV circuit breaker", "lv_breaker"),
    ("Fuse", "fuse"),
]
CURVES = [
    ("IEC Standard Inverse (SI)", "IEC_SI"),
    ("IEC Very Inverse (VI)", "IEC_VI"),
    ("IEC Extremely Inverse (EI)", "IEC_EI"),
    ("IEC Long-Time Inverse (LTI)", "IEC_LTI"),
    ("IEEE Moderately Inverse (MI)", "IEEE_MI"),
    ("IEEE Very Inverse (VI)", "IEEE_VI"),
    ("IEEE Extremely Inverse (EI)", "IEEE_EI"),
    ("Definite Time (DT)", "DEFINITE_TIME"),
    ("Generic Fuse (illustrative)", "GENERIC_FUSE"),
    ("Generic LV Breaker (illustrative)", "GENERIC_LVCB"),
]


class ProtectionCoordinationPage(ScreeningPage):
    module_key = "protection_coordination"
    module_title = "Protection Coordination"
    module_subtitle = "Relay/breaker TCC curve sweep, IEEE 242 Table 15-3 CTI check, curve-crossing detection and sensitivity screening. Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
    report_stem = "Protection_coordination_report"
    model_class = ProtectionCoordinationInput
    metric_key = "min_cti_s"
    metric_label = "Minimum CTI"
    metric_unit = "s"
    pass_key = "pass"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plot_canvas = PlotCanvas()
        self.findChild(QTabWidget, "ModuleResultTabs").addTab(self.plot_canvas, "TCC coordination curve")

    def build_form(self):
        f = self._group("System & fault window")
        self._line(f, "project_name", "Project", "Protection coordination")
        self._line(f, "pair_id", "Pair ID", "PC-001")
        self._number(f, "system_voltage_v", "System voltage", 11000.0, 100.0, 500000.0, " V", 0)
        self._number(f, "max_load_current_a", "Max load current", 250.0, 1.0, 100000.0, " A", 1)
        self._number(f, "fault_min_a", "Min fault current", 1200.0, 1.0, 500000.0, " A", 1)
        self._number(f, "fault_max_a", "Max fault current", 6000.0, 1.0, 500000.0, " A", 1)
        self._number(f, "cti_override_s", "CTI override (0 = IEEE 242 Table)", 0.0, 0.0, 5.0, " s", 2)

        f = self._group("Downstream device (primary)")
        self._line(f, "d_name", "Name", "Feeder R2 (Downstream)")
        self._choice(f, "d_type", "Type", DEVICE_TYPES, "static_relay")
        self._choice(f, "d_curve", "Curve", CURVES, "IEC_EI")
        self._number(f, "d_pickup_a", "Pickup current", 400.0, 1.0, 200000.0, " A", 1)
        self._number(f, "d_tms", "TMS / Time dial", 0.20, 0.01, 20.0, "", 3)
        self._number(f, "d_dt_s", "Definite time (if DT)", 0.50, 0.01, 60.0, " s", 2)

        f = self._group("Upstream device (backup)")
        self._line(f, "u_name", "Name", "Incomer R1 (Upstream)")
        self._choice(f, "u_type", "Type", DEVICE_TYPES, "static_relay")
        self._choice(f, "u_curve", "Curve", CURVES, "IEC_SI")
        self._number(f, "u_pickup_a", "Pickup current", 600.0, 1.0, 200000.0, " A", 1)
        self._number(f, "u_tms", "TMS / Time dial", 0.25, 0.01, 20.0, "", 3)
        self._number(f, "u_dt_s", "Definite time (if DT)", 1.00, 0.01, 60.0, " s", 2)

    def collect_model(self) -> BaseModel:
        v = lambda k: self.fields[k].value()
        d = lambda k: self.fields[k].currentData()
        t = lambda k: self.fields[k].text().strip()
        override = v("cti_override_s")
        return ProtectionCoordinationInput(
            project_name=t("project_name") or "Protection coordination",
            pair_id=t("pair_id") or "PC-001",
            system_voltage_v=v("system_voltage_v"),
            max_load_current_a=v("max_load_current_a"),
            fault_min_a=v("fault_min_a"),
            fault_max_a=v("fault_max_a"),
            cti_override_s=override if override > 0 else None,
            downstream=DeviceSpec(
                name=t("d_name") or "Downstream",
                device_type=d("d_type"),
                curve=d("d_curve"),
                pickup_a=v("d_pickup_a"),
                tms_or_td=v("d_tms"),
                definite_time_s=v("d_dt_s"),
            ),
            upstream=DeviceSpec(
                name=t("u_name") or "Upstream",
                device_type=d("u_type"),
                curve=d("u_curve"),
                pickup_a=v("u_pickup_a"),
                tms_or_td=v("u_tms"),
                definite_time_s=v("u_dt_s"),
            ),
        )

    def run_engine(self, model):
        return size_protection_coordination(model)

    def render_diagram(self, r):
        return protection_coordination_diagram(r)

    def summarize(self, r):
        cti_txt = "N/A" if r["min_cti_s"] is None else f"{r['min_cti_s']:.3f} s @ {r['critical_current_a']:.0f} A"
        lines = [
            f"Required CTI: {r['required_cti_s']:.2f} s (IEEE 242 Table 15-3 ref: {r['table_cti_s']:.2f} s)",
            f"Minimum CTI in fault window: {cti_txt} — {'PASS' if r['cti_pass'] else 'FAIL'}",
            f"Curve crossing detected: {'YES — MISCOORDINATED' if r['crossing_detected'] else 'No'}",
            f"Load margin (D / U): {r['downstream_load_margin']:.2f}× / {r['upstream_load_margin']:.2f}× (rec ≥ 1.25×)",
            f"Fault sensitivity (D / U): {r['downstream_sensitivity']:.2f}× / {r['upstream_sensitivity']:.2f}× (rec ≥ 1.50×)",
        ]
        if r.get("recommended_min_tms") is not None and not r["cti_pass"]:
            lines.append(f"Suggested min upstream TMS/TD: {r['recommended_min_tms']:.3f}")
        lines.extend(["", "References:", *[f"  - {ref}" for ref in r.get("references", [])], "", r["disclaimer"]])
        return lines

    def _apply_dump(self, d):
        self.fields["project_name"].setText(d.get("project_name", "Protection coordination"))
        self.fields["pair_id"].setText(d.get("pair_id", "PC-001"))
        for key in ("system_voltage_v", "max_load_current_a", "fault_min_a", "fault_max_a"):
            self.fields[key].setValue(d.get(key, 0))
        self.fields["cti_override_s"].setValue(d.get("cti_override_s") or 0.0)
        for prefix, dev in (("d", d.get("downstream") or {}), ("u", d.get("upstream") or {})):
            self.fields[f"{prefix}_name"].setText(dev.get("name", ""))
            self._set_choice(f"{prefix}_type", dev.get("device_type", "static_relay"))
            self._set_choice(f"{prefix}_curve", dev.get("curve", "IEC_SI"))
            self.fields[f"{prefix}_pickup_a"].setValue(dev.get("pickup_a", 400.0))
            self.fields[f"{prefix}_tms"].setValue(dev.get("tms_or_td", 0.2))
            self.fields[f"{prefix}_dt_s"].setValue(dev.get("definite_time_s", 0.5))

    def refresh_plot(self):
        if not self.results:
            return
        fig = self.plot_canvas.figure
        fig.clear()
        ax = fig.add_subplot(111)
        rows = self.results["sizing_curve"]
        xd = [r["current_a"] for r in rows if r["t_downstream_s"] is not None]
        yd = [r["t_downstream_s"] for r in rows if r["t_downstream_s"] is not None]
        xu = [r["current_a"] for r in rows if r["t_upstream_s"] is not None]
        yu = [r["t_upstream_s"] for r in rows if r["t_upstream_s"] is not None]
        if xd:
            ax.loglog(xd, yd, label=f"Downstream: {self.results['inputs']['downstream']['name']}", linewidth=2)
        if xu:
            ax.loglog(xu, yu, label=f"Upstream: {self.results['inputs']['upstream']['name']}", linewidth=2, linestyle="--")
        ax.set_xlabel("Fault current (A)")
        ax.set_ylabel("Operating time (s)")
        ax.set_title("Time-current coordination curves (log-log)")
        ax.grid(True, which="both", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        apply_plot_theme(fig, ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
