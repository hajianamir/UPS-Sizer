"""Off-grid solar PV screening page for the navigation shell."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...core.solar import SolarInput, load_solar_catalogs, size_solar
from ...diagrams.block_diagram import solar_block_diagram
from ...validation.module_rules import validate_solar
from .base import ModulePage

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
VOLTAGE_PRESETS_V = [12, 24, 48, 96, 110, 220]


class SolarPage(ModulePage):
    module_key = "solar"
    module_title = "Solar PV Off-Grid"
    module_subtitle = "Off-grid solar screening: array, battery and energy balance."
    report_stem = "Solar_report"

    def build_form(self) -> None:
        self.catalogs = load_solar_catalogs()
        project = self._group("Project")
        self._line(project, "project_name", "Project name", "Untitled solar project")
        energy = self._group("Daily energy demand")
        self._choice(energy, "energy_mode", "Entry mode",
                     [("Daily energy (Wh/day)", "daily"), ("Load schedule", "schedule")], "daily")
        self._number(energy, "daily_energy_wh", "Daily energy", 8000, 1, 100_000_000, " Wh/day", 0)
        schedule_host = QWidget()
        schedule_layout = QVBoxLayout(schedule_host)
        schedule_layout.setContentsMargins(0, 0, 0, 0)
        self.schedule = QTableWidget(0, 3)
        self.schedule.setHorizontalHeaderLabels(["Load", "Power W", "Hours/day"])
        self.schedule.horizontalHeader().setStretchLastSection(True)
        schedule_buttons = QHBoxLayout()
        add_button = QPushButton("Add load")
        remove_button = QPushButton("Remove selected")
        add_button.clicked.connect(lambda: self._add_schedule_row("Load", 100, 5))
        remove_button.clicked.connect(self._remove_schedule_row)
        schedule_buttons.addWidget(add_button)
        schedule_buttons.addWidget(remove_button)
        schedule_layout.addWidget(self.schedule)
        schedule_layout.addLayout(schedule_buttons)
        energy.addRow("Schedule", schedule_host)
        system = self._group("System")
        self._number(system, "autonomy_days", "Autonomy", 2, 0.1, 30, " days", 1,
                      tip="Cloudy-day reserve covered by the battery bank.")
        voltage = QComboBox()
        voltage.setEditable(True)
        for preset in VOLTAGE_PRESETS_V:
            voltage.addItem(f"{preset} V", float(preset))
        voltage.setCurrentIndex(2)
        voltage.setToolTip("DC system voltage. Presets or type a custom value; must be a multiple of the battery unit voltage.")
        self.fields["system_voltage_v"] = voltage
        system.addRow("System voltage", voltage)
        self._number(system, "depth_of_discharge", "Depth of discharge", 0.5, 0.05, 1.0, "", 2)
        equipment = self._group("Equipment")
        self._choice(equipment, "panel_model", "PV panel",
                     [(f"{p['brand']} — {p['model']} ({p['wp']:g} Wp)", p["model"]) for p in self.catalogs["pv_panels"]["panels"]])
        inverters = [("None (DC-only screen)", None)] + [
            (f"{i['brand']} — {i['model']} ({i['continuous_kva']:g} kVA)", i["model"]) for i in self.catalogs["pv_inverters"]["inverters"]]
        self._choice(equipment, "inverter_model", "Inverter", inverters, self.catalogs["pv_inverters"]["inverters"][1]["model"])
        self._choice(equipment, "battery_model", "Battery",
                     [(f"{b['brand']} — {b['model']} ({b['voltage_v']:g} V, {b['capacity_ah']:g} Ah)", b["model"])
                      for b in self.catalogs["pv_batteries"]["batteries"]])
        self._number(equipment, "peak_load_kw", "Peak AC load (0 = not checked)", 3, 0, 100000, " kW", 2)
        losses = self._group("Loss budget (efficiency factors)")
        self._number(losses, "loss_soiling", "Soiling", 0.95, 0.5, 1.0, "", 3)
        self._number(losses, "loss_mismatch", "Mismatch", 0.98, 0.5, 1.0, "", 3)
        self._number(losses, "loss_wiring", "Array wiring", 0.98, 0.5, 1.0, "", 3)
        self._number(losses, "loss_controller", "Charge controller", 0.98, 0.5, 1.0, "", 3)
        self._number(losses, "loss_battery_roundtrip", "Battery round-trip", 0.90, 0.5, 1.0, "", 3)
        self._number(losses, "inverter_efficiency", "Inverter", 0.94, 0.5, 1.0, "", 3)
        self._number(losses, "wire_efficiency", "Distribution wiring", 0.98, 0.5, 1.0, "", 3)
        sun = self._group("Irradiation (peak sun hours)")
        self._choice(sun, "site", "Screening site",
                     [(site["city"], index) for index, site in enumerate(self.catalogs["irradiance"]["sites"])] + [("Custom", -1)], 0)
        self._line(sun, "site_name", "Site name", self.catalogs["irradiance"]["sites"][0]["city"])
        psh_host = QWidget()
        psh_grid = QGridLayout(psh_host)
        psh_grid.setContentsMargins(0, 0, 0, 0)
        for index, month in enumerate(MONTHS):
            spin = QDoubleSpinBox()
            spin.setRange(0.1, 12.0)
            spin.setValue(4.5)
            spin.setDecimals(2)
            spin.setSuffix(" PSH")
            spin.setToolTip(f"{month} peak sun hours (kWh/m²/day). Illustrative catalog values — verify with site data.")
            self.fields[f"psh_{index}"] = spin
            psh_grid.addWidget(QLabel(month), index // 6, (index % 6) * 2)
            psh_grid.addWidget(spin, index // 6, (index % 6) * 2 + 1)
        sun.addRow("Monthly PSH", psh_host)
        self._choice(sun, "design_month_index", "Design month",
                     [("Auto (worst month)", None)] + [(month, index) for index, month in enumerate(MONTHS)], None)
        self.fields["energy_mode"].currentIndexChanged.connect(self._refresh_energy_enabled)
        self.fields["site"].currentIndexChanged.connect(self._fill_site_psh)
        self._fill_site_psh()
        self._refresh_energy_enabled()

    # ------------------------------------------------------- schedule rows
    def _add_schedule_row(self, name: str = "", power_w: float = 0.0, hours: float = 0.0) -> None:
        row = self.schedule.rowCount()
        self.schedule.insertRow(row)
        self.schedule.setItem(row, 0, QTableWidgetItem(name))
        self.schedule.setItem(row, 1, QTableWidgetItem(str(power_w)))
        self.schedule.setItem(row, 2, QTableWidgetItem(str(hours)))

    def _remove_schedule_row(self) -> None:
        rows = sorted({index.row() for index in self.schedule.selectedIndexes()}, reverse=True)
        for row in rows or ([self.schedule.rowCount() - 1] if self.schedule.rowCount() else []):
            self.schedule.removeRow(row)

    def _schedule_loads(self) -> list[dict[str, Any]]:
        loads = []
        for row in range(self.schedule.rowCount()):
            name = (self.schedule.item(row, 0).text() if self.schedule.item(row, 0) else "") or f"Load {row + 1}"
            try:
                power = float(self.schedule.item(row, 1).text()) if self.schedule.item(row, 1) else 0.0
                hours = float(self.schedule.item(row, 2).text()) if self.schedule.item(row, 2) else 0.0
            except ValueError as exc:
                raise ValueError(f"Schedule row {row + 1}: power and hours must be numbers") from exc
            loads.append({"name": name, "power_w": power, "hours": hours})
        if not loads:
            raise ValueError("Schedule mode needs at least one load row")
        return loads

    def _refresh_energy_enabled(self, *_: Any) -> None:
        schedule_mode = self.fields["energy_mode"].currentData() == "schedule"
        self.fields["daily_energy_wh"].setEnabled(not schedule_mode)
        self.schedule.setEnabled(schedule_mode)

    def _fill_site_psh(self, *_: Any) -> None:
        index = self.fields["site"].currentData()
        if index is None or index < 0:
            return
        site = self.catalogs["irradiance"]["sites"][index]
        self.fields["site_name"].setText(site["city"])
        for position, value in enumerate(site["psh_monthly"]):
            self.fields[f"psh_{position}"].setValue(float(value))

    def _system_voltage(self) -> float:
        combo = self.fields["system_voltage_v"]
        assert isinstance(combo, QComboBox)
        data = combo.currentData()
        if data is not None:
            return float(data)
        return float(combo.currentText().replace("V", "").strip())

    # ------------------------------------------------------------- engine
    def collect_model(self) -> BaseModel:
        schedule_mode = self.fields["energy_mode"].currentData() == "schedule"
        peak = float(self.fields["peak_load_kw"].value())
        return SolarInput(
            project_name=self.fields["project_name"].text().strip() or "Untitled solar project",
            daily_energy_wh=None if schedule_mode else float(self.fields["daily_energy_wh"].value()),
            schedule_loads=self._schedule_loads() if schedule_mode else None,
            autonomy_days=float(self.fields["autonomy_days"].value()),
            system_voltage_v=self._system_voltage(),
            panel_model=self.fields["panel_model"].currentData(),
            inverter_model=self.fields["inverter_model"].currentData(),
            battery_model=self.fields["battery_model"].currentData(),
            peak_load_kw=peak if peak > 0 else None,
            loss_soiling=float(self.fields["loss_soiling"].value()),
            loss_mismatch=float(self.fields["loss_mismatch"].value()),
            loss_wiring=float(self.fields["loss_wiring"].value()),
            loss_controller=float(self.fields["loss_controller"].value()),
            loss_battery_roundtrip=float(self.fields["loss_battery_roundtrip"].value()),
            inverter_efficiency=float(self.fields["inverter_efficiency"].value()),
            wire_efficiency=float(self.fields["wire_efficiency"].value()),
            depth_of_discharge=float(self.fields["depth_of_discharge"].value()),
            monthly_psh=[float(self.fields[f"psh_{index}"].value()) for index in range(12)],
            design_month_index=self.fields["design_month_index"].currentData(),
            site_name=self.fields["site_name"].text().strip() or "Custom site",
        )

    def run_engine(self, model: BaseModel) -> dict[str, Any]:
        assert isinstance(model, SolarInput)
        return size_solar(model, self.catalogs)

    def render_diagram(self, results: dict[str, Any]) -> str:
        return solar_block_diagram(results)

    def summarize(self, results: dict[str, Any]) -> list[str]:
        inputs = results["inputs"]
        inverter = results["inverter"]["model"] if results["inverter"] else "not selected"
        return [
            f"Array: {results['panel_count']} x {results['panel']['model']} = {results['installed_wp']:g} Wp (required {results['required_array_wp']:.0f} Wp)",
            f"Battery: {results['battery_series']}S x {results['battery_parallel']}P {results['battery']['model']} = {results['installed_battery_kwh']:.2f} kWh",
            f"Inverter: {inverter}",
            f"Design month: {results['psh']['design_month']} at {results['psh']['design_psh']:g} PSH ({inputs['site_name']})",
            f"Energy balance: {results['daily_produced_wh']:.0f} Wh/day produced vs {results['daily_energy_wh']:g} Wh/day demand",
            "",
            f"{len(results['warnings'])} warning(s) — see Warnings tab. PRELIMINARY SCREENING ONLY.",
        ]

    def validate_for_export(self) -> tuple[list[str], list[str]]:
        return validate_solar(self.results)

    def _apply_dump(self, dump: dict[str, Any]) -> None:
        self.fields["project_name"].setText(dump.get("project_name", ""))
        if dump.get("daily_energy_wh") is not None:
            self._set_choice("energy_mode", "daily")
            self.fields["daily_energy_wh"].setValue(float(dump["daily_energy_wh"]))
        else:
            self._set_choice("energy_mode", "schedule")
            self.schedule.setRowCount(0)
            for row in dump.get("schedule_loads") or []:
                self._add_schedule_row(row.get("name", ""), row.get("power_w", 0), row.get("hours", 0))
        for key in ("autonomy_days", "depth_of_discharge", "loss_soiling", "loss_mismatch",
                    "loss_wiring", "loss_controller", "loss_battery_roundtrip",
                    "inverter_efficiency", "wire_efficiency"):
            if dump.get(key) is not None:
                self.fields[key].setValue(float(dump[key]))
        voltage = self.fields["system_voltage_v"]
        assert isinstance(voltage, QComboBox)
        index = voltage.findData(float(dump.get("system_voltage_v", 0)))
        if index >= 0:
            voltage.setCurrentIndex(index)
        else:
            voltage.setCurrentText(str(dump.get("system_voltage_v", "")))
        for key in ("panel_model", "battery_model"):
            if dump.get(key) is not None:
                self._set_choice(key, dump[key])
        inverter_combo = self.fields["inverter_model"]
        assert isinstance(inverter_combo, QComboBox)
        if dump.get("inverter_model"):
            index = inverter_combo.findData(dump["inverter_model"])
            inverter_combo.setCurrentIndex(index if index >= 0 else 0)
        else:
            inverter_combo.setCurrentIndex(0)
        self.fields["peak_load_kw"].setValue(float(dump["peak_load_kw"]) if dump.get("peak_load_kw") is not None else 0)
        for position, value in enumerate(dump.get("monthly_psh") or []):
            if position < 12:
                self.fields[f"psh_{position}"].setValue(float(value))
        design = self.fields["design_month_index"]
        assert isinstance(design, QComboBox)
        target = dump.get("design_month_index")
        design.setCurrentIndex(design.findData(target) if target is not None else 0)
        self.fields["site_name"].setText(dump.get("site_name", ""))
        site_combo = self.fields["site"]
        assert isinstance(site_combo, QComboBox)
        site_index = site_combo.findText(dump.get("site_name", ""))
        site_combo.blockSignals(True)
        site_combo.setCurrentIndex(site_index if site_index >= 0 else site_combo.findData(-1))
        site_combo.blockSignals(False)
        self._refresh_energy_enabled()
