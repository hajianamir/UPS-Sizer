"""Diesel generator screening page for the navigation shell."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton, QTableWidget, QTableWidgetItem, QWidget

from ...core.generator import GeneratorInput, MotorDefinition, load_generator_catalog, size_generator
from ...diagrams.block_diagram import generator_block_diagram
from ...validation.module_rules import validate_generator
from .base import ModulePage

MOTOR_METHOD_LABELS = {
    "dol": "DOL",
    "star-delta": "Star-delta",
    "soft-starter": "Soft starter",
    "vfd": "VFD",
    "custom": "Custom",
}
MOTOR_METHOD_DATA = {label: key for key, label in MOTOR_METHOD_LABELS.items()}


class GeneratorPage(ModulePage):
    module_key = "generator"
    module_title = "Diesel Generator"
    module_subtitle = "Generator screening: duty rating, starting steps, derating, voltage dip, fuel and tank."
    report_stem = "Generator_report"

    def build_form(self) -> None:
        self.catalog = load_generator_catalog()
        project = self._group("Project")
        self._line(project, "project_name", "Project name", "Untitled generator project")
        load = self._group("Running load")
        self._choice(load, "load_mode", "Enter load as", [("Apparent power (kVA)", "kva"), ("Active power (kW)", "kw")], "kva")
        self._number(load, "load_value", "Running load", 100, 0.1, 100000, "", 2, "Running load in the selected unit.")
        self._number(load, "power_factor", "Power factor", 0.8, 0.05, 1.0, "", 3)
        self._choice(load, "load_type", "Load type",
                     [("Mixed", "mixed"), ("Resistive", "resistive"), ("Inductive", "inductive"), ("Non-linear (UPS/VFD)", "non-linear")], "mixed")
        self._number(load, "diversity_factor", "Diversity factor", 1.0, 0.1, 1.0, "", 3)
        self._number(load, "genset_power_factor", "Genset rated PF", 0.8, 0.05, 1.0, "", 3,
                      tip="Engine kW = frame kVA × this PF. Both the alternator-kVA and engine-kW checks must pass.")
        motor = self._group("Motor starting")
        self._choice(motor, "motor_mode", "Single-motor input mode",
                     [("No motor starting", "none"), ("Motor FLC + starting method", "flc"), ("Starting kVA directly", "kva")], "none")
        self._number(motor, "motor_flc_a", "Motor full-load current", 60, 0.1, 100000, " A", 1)
        self._number(motor, "motor_voltage_v", "Motor voltage", 400, 1, 20000, " V", 0)
        self._choice(motor, "motor_phases", "Motor phases", [("Three-phase", 3), ("Single-phase", 1)], 3)
        self._number(motor, "motor_starting_kva", "Starting kVA", 250, 0.1, 100000, " kVA", 1)
        self._choice(motor, "starting_method", "Starting method",
                     [(row["label"], key) for key, row in self.catalog["starting_methods"].items()], "dol",
                     tip="Preset multiples: DOL 6×, star-delta 2×, soft starter 3×, VFD 1.5× FLC. Verify with the motor datasheet.")
        multiple = self._number(motor, "starting_multiple", "Multiple override (0 = preset)", 0, 0, 20.0, "× FLC", 1,
                                tip="0 uses the starting-method preset; otherwise enter the locked-rotor multiple from the motor datasheet.")
        multiple.setSpecialValueText("Preset")
        self.motor_table = QTableWidget(0, 6)
        self.motor_table.setHorizontalHeaderLabels(["Motor", "FLC (A)", "Voltage (V)", "Phases", "Method", "Multiple (0 = preset)"])
        self.motor_table.setToolTip("Multi-motor sequential starting list, largest starts first. When rows exist, this list replaces the single-motor inputs above.")
        motor.addRow("Sequential motors", self.motor_table)
        motor_buttons = QWidget()
        motor_button_row = QHBoxLayout(motor_buttons)
        motor_button_row.setContentsMargins(0, 0, 0, 0)
        add_motor = QPushButton("Add motor")
        remove_motor = QPushButton("Remove selected")
        add_motor.clicked.connect(self.add_motor_row)
        remove_motor.clicked.connect(self.remove_motor_row)
        motor_button_row.addWidget(add_motor)
        motor_button_row.addWidget(remove_motor)
        motor.addRow("", motor_buttons)
        app = self._group("Application & rating class")
        self._choice(app, "application_class", "Application class",
                     [(f"{key} — {row['label']}", key) for key, row in self.catalog["application_classes"].items()
                      if key.startswith("NEC")], "NEC702")
        self._choice(app, "rating_class", "ISO 8528 rating class",
                     [(f"{key} — {row['label']}", key) for key, row in self.catalog["rating_classes"].items()], "ESP",
                     tip="ESP ≤200 h/yr at 70% average; PRP unlimited hours at 70% average with 10% overload 1 h/12 h; LTP ≤500 h/yr constant; COP unlimited constant. No overload except PRP.")
        self._number(app, "dip_limit_pct", "Voltage-dip limit (0 = class default)", 0, 0, 100, " %", 1)
        self._number(app, "subtransient_reactance_pu", 'Subtransient reactance X"d', 0.15, 0.01, 1.0, " pu", 3,
                      tip="Screening default 0.15 pu; verify with the alternator datasheet.")
        self._number(app, "step_load_limit_pct", "Single-step limit", 50, 1, 100, " %", 0)
        self._number(app, "future_margin_pct", "Future margin", 15, 0, 100, " %", 0,
                      tip="Usual screening band 10–20%.")
        site = self._group("Site conditions")
        self._number(site, "altitude_m", "Altitude", 0, 0, 6000, " m", 0)
        self._number(site, "altitude_ref_m", "Derating reference altitude", 0, 0, 6000, " m", 0,
                      tip="Full rating holds to this altitude; derating applies above it. Turbocharged sets commonly hold rating higher than naturally aspirated sets — verify the manufacturer curve.")
        self._number(site, "ambient_c", "Ambient temperature", 40, -50, 70, " °C", 1)
        humidity = self._number(site, "humidity_pct", "Humidity (optional)", -1, -1, 100, " %", 0,
                                tip="Recorded in the report; no derating applied.")
        humidity.setSpecialValueText("Not entered")
        self._number(site, "altitude_derate_pct_per_1000ft", "Altitude derating slope", 3.5, 0, 10, " %/1000 ft", 2)
        self._number(site, "temp_derate_pct_per_c_above_40", "Temperature slope above 40 °C", 2.0, 0, 5, " %/°C", 2)
        fuel = self._group("Fuel and operation")
        self._choice(fuel, "fuel_type", "Fuel type",
                     [(row["label"], key) for key, row in self.catalog["fuel_defaults"].items()], "diesel")
        self._number(fuel, "operating_hours_per_day", "Operating hours/day", 24, 0.1, 24, " h", 1)
        self._number(fuel, "operating_days_per_year", "Operating days/year", 365, 1, 366, " d", 0)
        self._number(fuel, "sfc_override_g_per_kwh", "SFC override, diesel (0 = curve)", 0, 0, 1000, " g/kWh", 0,
                      tip="0 uses the part-load curve; otherwise a flat SFC is applied.")
        self._number(fuel, "fuel_no_load", "Diesel no-load coefficient", 0.025, 0, 1, " L/h/kW", 3,
                      tip="Part-load curve: L/h = rated kW × this + load kW × incremental coefficient.")
        self._number(fuel, "fuel_incremental", "Diesel incremental coefficient", 0.26, 0.01, 2, " L/kWh", 3)
        self._number(fuel, "fuel_autonomy_h", "Tank autonomy (0 = not sized)", 0, 0, 10000, " h", 0,
                      tip="NFPA 110 classes (48/72/96 h) are defined at rated load, not design load.")
        self._number(fuel, "tank_margin_pct", "Tank factor margin", 33, 0, 500, " %", 0,
                      tip="NFPA 110 5.5.3 requires a 133% main tank at full rated load.")
        self.fields["motor_mode"].currentIndexChanged.connect(self._refresh_motor_enabled)
        self.motor_table.itemChanged.connect(lambda *_: self._refresh_motor_enabled())
        self._refresh_motor_enabled()

    def add_motor_row(self, preset: dict[str, Any] | None = None) -> None:
        preset = preset or {}
        row = self.motor_table.rowCount()
        self.motor_table.insertRow(row)
        method_label = MOTOR_METHOD_LABELS.get(str(preset.get("starting_method", "dol")), "DOL")
        values = [str(preset.get("name", f"Motor {row + 1}")), str(preset.get("flc_a", 60)),
                  str(preset.get("voltage_v", 400)), str(preset.get("phases", 3)),
                  method_label, str(preset.get("starting_multiple", 0) or 0)]
        for column, value in enumerate(values):
            self.motor_table.setItem(row, column, QTableWidgetItem(value))
        self._refresh_motor_enabled()

    def remove_motor_row(self) -> None:
        current = self.motor_table.currentRow()
        if current >= 0:
            self.motor_table.removeRow(current)
        elif self.motor_table.rowCount():
            self.motor_table.removeRow(self.motor_table.rowCount() - 1)
        self._refresh_motor_enabled()

    def motor_rows(self) -> list[MotorDefinition]:
        rows: list[MotorDefinition] = []
        for row in range(self.motor_table.rowCount()):
            cells = [(self.motor_table.item(row, column).text().strip() if self.motor_table.item(row, column) else "")
                     for column in range(6)]
            if not any(cells):
                continue
            phases = int(float(cells[3] or 3))
            method = MOTOR_METHOD_DATA.get(cells[4], "dol")
            multiple = float(cells[5] or 0)
            rows.append(MotorDefinition(
                name=cells[0] or f"Motor {row + 1}", flc_a=float(cells[1] or 0),
                voltage_v=float(cells[2] or 0), phases=phases,  # type: ignore[arg-type]
                starting_method=method,  # type: ignore[arg-type]
                starting_multiple=multiple if multiple > 0 else None))
        return rows

    def _refresh_motor_enabled(self, *_: Any) -> None:
        mode = self.fields["motor_mode"].currentData()
        multi = self.motor_table.rowCount() > 0
        for key in ("motor_flc_a", "motor_voltage_v", "motor_phases", "starting_multiple", "starting_method"):
            self.fields[key].setEnabled(mode == "flc" and not multi)
        self.fields["motor_starting_kva"].setEnabled(mode == "kva" and not multi)
        self.fields["motor_mode"].setEnabled(not multi)

    def collect_model(self) -> BaseModel:
        mode = self.fields["motor_mode"].currentData()
        load_mode = self.fields["load_mode"].currentData()
        load_value = float(self.fields["load_value"].value())
        humidity = float(self.fields["humidity_pct"].value())
        dip_limit = float(self.fields["dip_limit_pct"].value())
        sfc = float(self.fields["sfc_override_g_per_kwh"].value())
        multiple = float(self.fields["starting_multiple"].value())
        motors = self.motor_rows()
        single = not motors
        return GeneratorInput(
            project_name=self.fields["project_name"].text().strip() or "Untitled generator project",
            load_kw=load_value if load_mode == "kw" else None,
            load_kva=load_value if load_mode == "kva" else None,
            power_factor=float(self.fields["power_factor"].value()),
            load_type=self.fields["load_type"].currentData(),
            diversity_factor=float(self.fields["diversity_factor"].value()),
            genset_power_factor=float(self.fields["genset_power_factor"].value()),
            motor_mode=mode if single else "none",
            motor_flc_a=float(self.fields["motor_flc_a"].value()) if single and mode == "flc" else None,
            motor_voltage_v=float(self.fields["motor_voltage_v"].value()),
            motor_phases=int(self.fields["motor_phases"].currentData()),
            motor_starting_kva=float(self.fields["motor_starting_kva"].value()) if single and mode == "kva" else None,
            starting_method=self.fields["starting_method"].currentData(),
            starting_multiple=multiple if multiple > 0 else None,
            motors=motors,
            application_class=self.fields["application_class"].currentData(),
            rating_class=self.fields["rating_class"].currentData(),
            altitude_m=float(self.fields["altitude_m"].value()),
            altitude_ref_m=float(self.fields["altitude_ref_m"].value()),
            ambient_c=float(self.fields["ambient_c"].value()),
            humidity_pct=humidity if humidity >= 0 else None,
            altitude_derate_pct_per_1000ft=float(self.fields["altitude_derate_pct_per_1000ft"].value()),
            temp_derate_pct_per_c_above_40=float(self.fields["temp_derate_pct_per_c_above_40"].value()),
            fuel_type=self.fields["fuel_type"].currentData(),
            future_margin_pct=float(self.fields["future_margin_pct"].value()),
            subtransient_reactance_pu=float(self.fields["subtransient_reactance_pu"].value()),
            dip_limit_pct=dip_limit if dip_limit > 0 else None,
            step_load_limit_pct=float(self.fields["step_load_limit_pct"].value()),
            operating_hours_per_day=float(self.fields["operating_hours_per_day"].value()),
            operating_days_per_year=float(self.fields["operating_days_per_year"].value()),
            sfc_override_g_per_kwh=sfc if sfc > 0 else None,
            fuel_no_load_l_per_h_per_rated_kw=float(self.fields["fuel_no_load"].value()),
            fuel_incremental_l_per_kwh=float(self.fields["fuel_incremental"].value()),
            fuel_autonomy_h=float(self.fields["fuel_autonomy_h"].value()),
            tank_margin_pct=float(self.fields["tank_margin_pct"].value()),
        )

    def run_engine(self, model: BaseModel) -> dict[str, Any]:
        assert isinstance(model, GeneratorInput)
        return size_generator(model, self.catalog)

    def render_diagram(self, results: dict[str, Any]) -> str:
        return generator_block_diagram(results)

    def summarize(self, results: dict[str, Any]) -> list[str]:
        dip = results["voltage_dip"]
        fuel = results["fuel"]
        lines = [
            f"Selected standard rating: {results['selected_rating_kva']:g} kVA / {results['selected_engine_kw']:g} kW engine ({results['application']['label']}, ISO 8528 {results['rating_class']})",
            f"Running load: {results['diversified_kva']:.1f} kVA / {results['diversified_kw']:.1f} kW — alternator {results['alternator_loading_pct']:.1f}% kVA / engine {results['engine_loading_pct']:.1f}% kW, governed by {results['governing_capacity']}",
            f"Starting: peak bus load {results['worst_step_kva']:.1f} kVA; transient increment {results['worst_step_increment_kva']:.1f} kVA ({results['starting_basis']})",
        ]
        for step in results["starting_steps"]:
            lines.append(f"  Step {step['order']}: {step['name']} → {step['step_kva']:.1f} kVA total bus, +{step['increment_kva']:.1f} kVA incremental ({step['note']})")
        lines.append(f"Site-derated output: {results['selected_rating_kva'] * results['combined_derate_factor']:.1f} kVA")
        lines.append(f"Voltage dip screen: {dip['estimated_dip_pct']:.1f}% vs {dip['dip_limit_pct']:g}% limit — {'PASS' if dip['within_limit'] else 'FAIL'}")
        lines.append(f"Incremental step screen: {results['step_load_pct']:.1f}% vs {results['inputs']['step_load_limit_pct']:g}% limit — {'PASS' if results['step_load_within_limit'] else 'REVIEW REQUIRED'}")
        lines.append(f"Fuel: {fuel['fuel_label']} {fuel['rate_per_hour']:.2f} {fuel['unit']}/h, {fuel['per_day']:.1f} {fuel['unit']}/day, {fuel['per_year']:.0f} {fuel['unit']}/year")
        tank = results.get("tank", {})
        if tank.get("sized"):
            lines.append(f"Tank screen: {tank['required_tank']:.0f} {tank['unit']} for {tank['autonomy_h']:g} h at rated load (× {1 + tank['tank_margin_pct'] / 100:g})")
        lines.extend(["", f"{len(results['warnings'])} warning(s) — see Warnings tab. PRELIMINARY SCREENING ONLY."])
        return lines

    def validate_for_export(self) -> tuple[list[str], list[str]]:
        return validate_generator(self.results)

    def _apply_dump(self, dump: dict[str, Any]) -> None:
        self.fields["project_name"].setText(dump.get("project_name", ""))
        if dump.get("load_kva") is not None:
            self._set_choice("load_mode", "kva")
            self.fields["load_value"].setValue(float(dump["load_kva"]))
        else:
            self._set_choice("load_mode", "kw")
            self.fields["load_value"].setValue(float(dump.get("load_kw") or 0))
        for key in ("power_factor", "diversity_factor", "genset_power_factor", "motor_flc_a", "motor_voltage_v",
                    "motor_starting_kva", "step_load_limit_pct",
                    "future_margin_pct", "altitude_m", "altitude_ref_m", "ambient_c",
                    "altitude_derate_pct_per_1000ft", "temp_derate_pct_per_c_above_40",
                    "subtransient_reactance_pu", "operating_hours_per_day",
                    "operating_days_per_year", "fuel_autonomy_h", "tank_margin_pct"):
            if dump.get(key) is not None:
                self.fields[key].setValue(float(dump[key]))
        if dump.get("fuel_no_load_l_per_h_per_rated_kw") is not None:
            self.fields["fuel_no_load"].setValue(float(dump["fuel_no_load_l_per_h_per_rated_kw"]))
        if dump.get("fuel_incremental_l_per_kwh") is not None:
            self.fields["fuel_incremental"].setValue(float(dump["fuel_incremental_l_per_kwh"]))
        app = dump.get("application_class")
        if app in ("PRP", "COP"):
            # Legacy pre-split value: NEC article plus the ISO rating class.
            self._set_choice("application_class", "NEC702")
            self._set_choice("rating_class", app)
        elif app is not None:
            self._set_choice("application_class", app)
        for key in ("load_type", "motor_mode", "motor_phases", "starting_method", "rating_class", "fuel_type"):
            if dump.get(key) is not None:
                self._set_choice(key, dump[key])
        self.fields["humidity_pct"].setValue(float(dump["humidity_pct"]) if dump.get("humidity_pct") is not None else -1)
        self.fields["dip_limit_pct"].setValue(float(dump["dip_limit_pct"]) if dump.get("dip_limit_pct") is not None else 0)
        self.fields["sfc_override_g_per_kwh"].setValue(float(dump["sfc_override_g_per_kwh"]) if dump.get("sfc_override_g_per_kwh") is not None else 0)
        self.fields["starting_multiple"].setValue(float(dump["starting_multiple"]) if dump.get("starting_multiple") is not None else 0)
        self.motor_table.setRowCount(0)
        for motor in dump.get("motors", []) or []:
            self.add_motor_row(motor)
        self._refresh_motor_enabled()
