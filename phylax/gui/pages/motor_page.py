"""Motor sizing page: engineering screening, curves, diagram and reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from matplotlib.figure import Figure
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QTabWidget,
)

from ...core.motor import MotorInput, size_motor
from ...diagrams.block_diagram import render_block_diagram
from ...report.motor_reports import export_motor_report
from ..widgets.plot_canvas import PlotCanvas
from .base import ModulePage

APPLICATIONS = [
    ("Centrifugal pump", "centrifugal-pump"),
    ("Positive-displacement pump", "positive-displacement-pump"),
    ("Centrifugal fan", "centrifugal-fan"),
    ("Positive-displacement fan", "positive-displacement-fan"),
    ("Reciprocating compressor", "reciprocating-compressor"),
    ("Rotary-screw compressor", "rotary-screw-compressor"),
    ("Centrifugal compressor", "centrifugal-compressor"),
    ("Belt conveyor", "belt-conveyor"),
    ("Screw conveyor", "screw-conveyor"),
    ("Drag conveyor", "drag-conveyor"),
    ("Liquid agitator", "agitator-liquid"),
    ("Solids agitator", "agitator-solids"),
    ("Crusher / mill", "crusher-mill"),
    ("Hoist / crane", "hoist-crane"),
    ("Custom duty", "custom"),
]


class MotorPage(ModulePage):
    module_key = "motor"
    module_title = "Motor Sizing"
    module_subtitle = "Process-duty motor selection, starter screening, torque-speed curves and site derating. Manufacturer verification required."
    report_stem = "Motor_report"

    def __init__(self, parent=None):
        self.curve_canvas = None
        super().__init__(parent)
        self.curve_canvas = PlotCanvas()
        self.result_tabs = self.findChild(QTabWidget, "ModuleResultTabs")
        if self.result_tabs is None:
            raise RuntimeError("Motor curve tab host was not created")
        self.result_tabs.addTab(self.curve_canvas, "Motor curves")

    def build_form(self) -> None:
        project = self._group("Project and motor supply")
        self._line(project, "project_name", "Project name", "Untitled motor project")
        self._choice(
            project, "application", "Application", APPLICATIONS, "centrifugal-pump"
        )
        self._number(project, "voltage_v", "Supply voltage", 400, 1, 20000, " V", 0)
        self._choice(
            project, "phases", "Phases", [("Three-phase", 3), ("Single-phase", 1)], 3
        )
        self._number(project, "frequency_hz", "Frequency", 50, 1, 400, " Hz", 1)
        self._choice(
            project, "poles", "Poles", [(f"{x}-pole", x) for x in (2, 4, 6, 8)], 4
        )
        self._number(
            project,
            "desired_speed_rpm",
            "Desired rated speed (0 = catalog reference)",
            0,
            0,
            20000,
            " rpm",
            0,
        )
        self._number(
            project,
            "motor_efficiency",
            "Motor efficiency estimate",
            0.91,
            0.5,
            1,
            "",
            3,
        )
        self._number(project, "power_factor", "Power factor", 0.86, 0.1, 1, "", 3)
        self._choice(
            project,
            "efficiency_class",
            "Efficiency class",
            ["IE2", "IE3", "IE4"],
            "IE3",
        )
        self._choice(
            project,
            "preferred_frame_standard",
            "Frame reference",
            ["Both", "IEC", "NEMA"],
            "Both",
        )
        application = self._group("Application load and transmission")
        for key, label, val, lo, hi, unit, d in [
            ("transmission_ratio", "Transmission ratio", 1, 0.001, 1000, "", 3),
            ("transmission_efficiency", "Transmission efficiency", 0.98, 0.1, 1, "", 3),
            (
                "load_inertia_kg_m2",
                "Driven-load inertia",
                0.5,
                0.000001,
                1e8,
                " kg·m²",
                3,
            ),
            ("flow_m3_h", "Pump flow", 100, 0.001, 1e7, " m³/h", 2),
            ("head_m", "Pump head", 40, 0.001, 1e5, " m", 2),
            ("fluid_density_kg_m3", "Fluid density", 1000, 0.001, 30000, " kg/m³", 1),
            ("pump_efficiency", "Pump efficiency", 0.75, 0.05, 1, "", 3),
            ("air_flow_m3_s", "Fan air flow", 10, 0.001, 1e6, " m³/s", 2),
            ("pressure_rise_pa", "Fan pressure rise", 1000, 0.001, 1e8, " Pa", 1),
            ("fan_efficiency", "Fan efficiency", 0.75, 0.05, 1, "", 3),
            (
                "discharge_pressure_kpa",
                "Discharge pressure",
                600,
                0.001,
                1e7,
                " kPa",
                1,
            ),
            ("suction_pressure_kpa", "Suction pressure", 100, 0.001, 1e7, " kPa", 1),
            ("compressor_flow_m3_h", "Compressor flow", 100, 0.001, 1e7, " m³/h", 2),
            ("compressor_stages", "Compressor stages", 2, 1, 10, "", 0),
            ("belt_speed_m_s", "Belt speed", 1.5, 0.001, 100, " m/s", 2),
            ("mass_per_m_kg_m", "Belt mass per metre", 80, 0.001, 1e7, " kg/m", 1),
            ("conveyor_length_m", "Conveyor length", 120, 0.001, 1e6, " m", 1),
            ("capacity_t_h", "Screw/drag capacity", 20, 0.001, 1e7, " t/h", 2),
            ("incline_angle_deg", "Incline angle", 8, -45, 75, "°", 1),
            ("impeller_diameter_m", "Impeller diameter", 1, 0.001, 50, " m", 3),
            ("impeller_speed_rpm", "Impeller speed", 120, 0.001, 20000, " rpm", 1),
            ("throughput_t_h", "Crusher throughput", 20, 0.001, 1e7, " t/h", 2),
            ("specific_energy_kwh_t", "Specific energy", 8, 0, 1e6, " kWh/t", 2),
            ("hoist_load_mass_kg", "Hoist load mass", 1000, 0.001, 1e9, " kg", 1),
            ("counterweight_mass_kg", "Counterweight mass", 0, 0, 1e9, " kg", 1),
            ("lift_speed_m_s", "Lift speed", 0.2, 0.001, 100, " m/s", 2),
            ("custom_shaft_power_kw", "Custom shaft power", 10, 0.001, 1e7, " kW", 2),
            (
                "custom_running_torque_pct",
                "Custom running torque",
                80,
                0.1,
                300,
                " %",
                1,
            ),
            (
                "custom_breakaway_torque_pct",
                "Custom breakaway torque",
                100,
                0.1,
                300,
                " %",
                1,
            ),
            ("coupling_efficiency", "Coupling efficiency", 0.98, 0.1, 1, "", 3),
            ("volumetric_efficiency", "Volumetric efficiency", 0.85, 0.05, 1, "", 3),
            ("mechanical_efficiency", "Mechanical efficiency", 0.9, 0.05, 1, "", 3),
            ("gas_gamma", "Gas heat-capacity ratio", 1.4, 1.01, 2, "", 3),
            (
                "rotor_profile_efficiency",
                "Screw rotor-profile efficiency",
                0.85,
                0.05,
                1,
                "",
                3,
            ),
            ("polytropic_exponent", "Polytropic exponent", 1.3, 1.01, 2, "", 3),
            ("polytropic_efficiency", "Polytropic efficiency", 0.82, 0.05, 1, "", 3),
            (
                "screw_drag_efficiency",
                "Screw/drag conveyor efficiency",
                0.65,
                0.05,
                1,
                "",
                3,
            ),
            (
                "friction_coefficient",
                "Conveyor friction coefficient",
                0.03,
                0,
                2,
                "",
                3,
            ),
            ("pulley_diameter_m", "Pulley diameter", 0.5, 0.001, 20, " m", 3),
            (
                "fluid_viscosity_pa_s",
                "Fluid viscosity",
                0.01,
                0.000001,
                1e7,
                " Pa·s",
                4,
            ),
            ("power_number", "Agitator power number", 1.3, 0.001, 1000, "", 3),
            (
                "bond_work_index_kwh_t",
                "Bond work index (0 = unused)",
                0,
                0,
                1000,
                " kWh/t",
                2,
            ),
            ("feed_size_microns", "Feed size F80", 10000, 0.001, 1e9, " μm", 1),
            ("product_size_microns", "Product size P80", 1000, 0.001, 1e9, " μm", 1),
        ]:
            self._number(application, key, label, val, lo, hi, unit, d)
        self._choice(
            application,
            "custom_torque_model",
            "Custom torque curve",
            [
                ("Constant", "constant"),
                ("Quadratic", "quadratic"),
                ("Constant power", "constant-power"),
                ("Linear", "linear"),
            ],
            "constant",
        )
        start = self._group("Starting, duty and site")
        self._choice(
            start,
            "starting_method",
            "Starting method",
            [
                (x, x)
                for x in (
                    "Auto",
                    "DOL",
                    "Star-delta",
                    "Autotransformer 80%",
                    "Autotransformer 65%",
                    "Soft starter",
                    "VFD",
                )
            ],
            "Auto",
        )
        self._number(
            start, "voltage_dip_limit_pct", "Voltage dip limit", 10, 0.1, 50, " %", 1
        )
        self._number(
            start,
            "supply_short_circuit_kva",
            "Supply short-circuit level (0 = not entered)",
            0,
            0,
            1e9,
            " kVA",
            1,
        )
        self._check(
            start, "speed_control_required", "Variable speed control required", False
        )
        self._number(
            start,
            "breakdown_torque_ratio",
            "Breakdown torque ratio",
            2.5,
            1.1,
            4,
            " × rated",
            2,
        )
        self._number(
            start, "breakdown_slip", "Breakdown slip", 0.12, 0.0201, 0.799, " pu", 3
        )
        self._number(
            start,
            "permissible_locked_rotor_s",
            "Permissible locked-rotor time",
            15,
            0.1,
            600,
            " s",
            1,
        )
        self._number(
            start,
            "service_factor",
            "Service factor (0 = application default)",
            0,
            0,
            2.5,
            "",
            2,
        )
        self._choice(
            start,
            "duty_type",
            "Duty",
            [
                ("Continuous", "continuous"),
                ("Short-time", "short-time"),
                ("Intermittent", "intermittent"),
            ],
            "continuous",
        )
        self._number(
            start, "on_load_minutes", "On-load period", 60, 0.1, 1440, " min", 1
        )
        self._number(
            start, "off_load_minutes", "Off-load period", 0, 0, 1440, " min", 1
        )
        self._number(start, "ambient_c", "Ambient temperature", 30, -50, 80, " °C", 1)
        self._number(start, "altitude_m", "Altitude", 500, 0, 6000, " m", 0)
        self._number(
            start,
            "site_derating_factor",
            "Manufacturer combined derating factor (0 = fallback)",
            0,
            0,
            1,
            "",
            3,
            tip="Enter a combined manufacturer factor when available. The fallback is an approximate heuristic, not a universal IEC table.",
        )
        self._choice(
            start,
            "enclosure",
            "Enclosure",
            ["Open", "TEFC/IP54", "IP55", "IP56", "IP65"],
            "TEFC/IP54",
        )
        self._check(
            start,
            "hazardous_area",
            "Hazardous area (supplier approval required)",
            False,
        )

    def collect_model(self) -> MotorInput:
        values = {}
        for key, w in self.fields.items():
            if isinstance(w, QDoubleSpinBox):
                v = w.value()
                if (
                    key
                    in (
                        "desired_speed_rpm",
                        "supply_short_circuit_kva",
                        "service_factor",
                        "site_derating_factor",
                        "bond_work_index_kwh_t",
                        "specific_energy_kwh_t",
                    )
                    and v == 0
                ):
                    v = None
                values[key] = v
            elif isinstance(w, QComboBox):
                values[key] = w.currentData()
            elif isinstance(w, QLineEdit):
                values[key] = w.text().strip()
            elif isinstance(w, QCheckBox):
                values[key] = w.isChecked()
        return MotorInput.model_validate(values)

    def current_inputs(self) -> MotorInput:
        return self.collect_model()

    def apply_inputs(self, values: dict[str, Any]) -> None:
        values = MotorInput.model_validate(values).model_dump(mode="json")
        for key, value in values.items():
            w = self.fields.get(key)
            if w is None:
                continue
            if isinstance(w, QDoubleSpinBox):
                w.setValue(float(value or 0))
            elif isinstance(w, QComboBox):
                i = w.findData(value)
                if i >= 0:
                    w.setCurrentIndex(i)
            elif isinstance(w, QLineEdit):
                w.setText(str(value))
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(value))
        self.results = None
        self.output.setPlainText(
            "Motor inputs restored. Click Calculate to regenerate results and curves."
        )

    def run_engine(self, model: MotorInput) -> dict[str, Any]:
        return size_motor(model)

    def render_diagram(self, r: dict[str, Any]) -> str:
        return render_block_diagram(
            "Motor sizing — conceptual powertrain",
            [
                (
                    "Supply",
                    f"{r['inputs']['voltage_v']:g} V, {r['inputs']['frequency_hz']:g} Hz",
                ),
                ("Starter", r["starting_method"]),
                (
                    "Motor",
                    f"{r['selected_rating_kw']:g} kW / {r['frame'].get('iec') or r['frame'].get('nema')}",
                ),
                ("Transmission", f"{r['inputs']['transmission_ratio']:g}:1"),
                ("Process load", r["application"]["label"]),
            ],
            footer="Preliminary screening only — NOT FOR WIRING OR PROCUREMENT",
        )

    def summarize(self, r: dict[str, Any]) -> list[str]:
        lines = [
            "MOTOR SIZING SCREEN — PRELIMINARY / VERIFY WITH MOTOR MANUFACTURER",
            "",
            f"Application: {r['application']['label']}",
            f"Calculated driven-shaft power: {r['shaft_power_kw']:.2f} kW",
            f"Required motor before site adjustment: {r['required_motor_kw']:.2f} kW",
            f"Site-adjusted requirement: {r['derated_required_kw']:.2f} kW",
            f"Selected standard output: {r['selected_rating_kw']:g} kW",
            f"Reference frame: IEC {r['frame'].get('iec') or '—'} / NEMA {r['frame'].get('nema') or '—'}",
            f"Rated speed / synchronous speed: {r['rated_speed_rpm']:.1f} / {r['synchronous_speed_rpm']:.1f} rpm",
            f"Full-load current estimate: {r['full_load_current_a']:.1f} A",
            f"Starting method recommendation: {r['starting_method']}",
            f"Starting current estimate: {r['locked_rotor_current_a']:.1f} A",
            f"Starting torque estimate: {r['starting_torque_nm']:.1f} N·m",
            f"Acceleration margin: {r['acceleration_margin_pct']:.1f}%",
            f"Start time: {r['starting']['starting_time_s'] if r['starting']['starting_time_s'] is not None else 'STALL'} s",
            f"Annual energy screen: {r['annual_energy_kwh']:.0f} kWh",
            "",
            "Method recommendation:",
        ]
        lines.extend("• " + x for x in r["method_reasons"])
        lines.extend(["", "Bill of materials (conceptual):"])
        lines.extend(
            f"• {item['qty']} × {item['item']}: {item['spec']}" for item in r["bom"]
        )
        lines.extend(["", "Warnings:"])
        lines.extend("• " + x for x in r["warnings"])
        return lines

    def calculate(self) -> None:
        super().calculate()
        if self.results:
            self._plot(self.results["curves"])

    def _plot(self, curves: dict) -> None:
        fig = Figure(figsize=(10, 7), constrained_layout=True)
        axes = fig.subplots(2, 3)
        axes[0, 0].plot(curves["speed_rpm"], curves["motor_torque_pu"])
        axes[0, 0].set_title("Motor torque-speed (pu)")
        axes[0, 1].plot(curves["speed_rpm"], curves["load_torque_pu"])
        axes[0, 1].set_title("Load torque-speed (pu)")
        axes[0, 2].plot(curves["speed_rpm"], curves["current_a"])
        axes[0, 2].set_title("Current-speed (A)")
        axes[1, 0].plot(curves["speed_rpm"], curves["slip"])
        axes[1, 0].set_title("Slip-speed")
        st = curves["speed_time"]
        axes[1, 1].plot([p["time_s"] for p in st], [p["speed_pu"] for p in st])
        axes[1, 1].set_title("Speed-time")
        axes[1, 1].set_xlabel("s")
        axes[1, 2].plot(curves["speed_rpm"], curves["motor_torque_nm"])
        axes[1, 2].set_title("Motor torque-speed (N·m)")
        for ax in axes.flat:
            if ax.has_data():
                ax.set_xlabel(ax.get_xlabel() or "Speed (rpm)")
                ax.grid(True, alpha=0.25)
        self.curve_canvas.set_figure(fig)

    def validate_for_export(self):
        errors = []
        if self.results and not self.results["starting"]["starts"]:
            errors.append("Starting calculation stalls before rated speed.")
        return errors, self.results.get("warnings", []) if self.results else []

    def export(self, fmt: str) -> None:
        if self.results is None:
            QMessageBox.warning(
                self, "Calculate first", "A current successful calculation is required."
            )
            return
        errors, _ = self.validate_for_export()
        if errors:
            QMessageBox.warning(self, "Export blocked", "\n".join(errors))
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export {fmt.upper()}",
            str(Path.home() / self.report_stem),
            f"{fmt.upper()} (*.{fmt})",
        )
        if not path:
            return
        try:
            export_motor_report(path, fmt, self.results, self.diagram_svg)
            self.output.appendPlainText(f"\nExported: {path}")
        except Exception as exc:  # noqa: BLE001 -- exporter backends expose multiple exception types at the UI boundary.
            QMessageBox.warning(self, "Export failed", str(exc))


# Keep the literal available to UI tooling without importing the engine's internal mapping.
APPLICATION = APPLICATIONS
