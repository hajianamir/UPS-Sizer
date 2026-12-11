"""DC battery charger screening page for the navigation shell.

Battery Ah/chemistry selection reuses the UPS battery catalog
(``core.battery.load_catalog``); the catalog combo fills the Ah field but the
value stays editable and is what the engine sizes from.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from PySide6.QtWidgets import QComboBox

from ...core.battery import BatteryModel, filter_catalog, load_catalog
from ...core.charger_dc import ChargerInput, size_charger
from ...diagrams.block_diagram import charger_block_diagram
from ...validation.module_rules import validate_charger
from .base import ModulePage

DC_PRESETS_V = [24, 48, 110, 125, 220]
CHARGER_CHEMISTRIES = ["VRLA/AGM", "GEL", "Li-ion (LiFePO4)", "Ni-Cd"]
CUSTOM_ENTRY = "Custom (manual Ah entry)"


class ChargerPage(ModulePage):
    module_key = "charger"
    module_title = "Battery Charger DC"
    module_subtitle = "DC charger screening: IEEE 946 current sizing and AC input."
    report_stem = "Charger_report"

    def build_form(self) -> None:
        self.battery_models = load_catalog()
        project = self._group("Project")
        self._line(project, "project_name", "Project name", "Untitled charger project")
        dc = self._group("DC system and load")
        dc_combo = QComboBox()
        dc_combo.setEditable(True)
        for preset in DC_PRESETS_V:
            dc_combo.addItem(f"{preset} V", float(preset))
        dc_combo.setCurrentIndex(2)
        dc_combo.setToolTip("Nominal DC bus voltage. Presets 24/48/110/125/220 V or type a custom value.")
        self.fields["dc_voltage_v"] = dc_combo
        dc.addRow("DC voltage", dc_combo)
        self._number(dc, "load_current_a", "Continuous DC load Lc", 10, 0, 100000, " A", 1,
                      tip="Continuous load current the charger must carry while recharging.")
        battery = self._group("Battery")
        self._choice(battery, "battery_chemistry", "Chemistry", CHARGER_CHEMISTRIES, "VRLA/AGM",
                      tip="K = 1.1 for lead-acid; Li-ion/Ni-Cd use documented screening K values.")
        self._choice(battery, "battery_model", "Catalog model (fills Ah)", [], None,
                      tip="UPS battery catalog filtered by chemistry; fills the Ah field.")
        self._number(battery, "battery_ah", "Battery capacity C", 200, 0.1, 1000000, " Ah", 1,
                      tip="Amp-hour capacity the charger must restore. Editable after catalog fill.")
        self._number(battery, "recharge_hours", "Required recharge time H", 8, 0.1, 1000, " h", 1)
        self._number(battery, "downtime_window_h", "Downtime window (0 = none)", 0, 0, 1000, " h", 1,
                      tip="Available outage window. A shorter window than the actual recharge time blocks export.")
        ac = self._group("AC input")
        self._number(ac, "efficiency", "Charger efficiency", 0.88, 0.5, 0.99, "", 3,
                      tip="Typical 0.85–0.90 for verification against the manufacturer.")
        self._choice(ac, "ac_phases", "AC phases", [("Three-phase (preferred)", 3), ("Single-phase", 1)], 3)
        self._number(ac, "ac_voltage_v", "AC voltage", 400, 1, 20000, " V", 0)
        self._number(ac, "ac_input_pf", "AC input power factor", 0.85, 0.1, 1.0, "", 2)
        self.fields["battery_chemistry"].currentIndexChanged.connect(self._refresh_models)
        self.fields["battery_model"].currentIndexChanged.connect(self._fill_ah_from_model)
        self._refresh_models()

    def _refresh_models(self, *_: Any) -> None:
        combo = self.fields["battery_model"]
        assert isinstance(combo, QComboBox)
        chemistry = self.fields["battery_chemistry"].currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(CUSTOM_ENTRY, None)
        for model in filter_catalog(self.battery_models, chemistry=chemistry):
            combo.addItem(f"{model.brand} — {model.model}", model)
        combo.blockSignals(False)
        combo.setCurrentIndex(0)

    def _fill_ah_from_model(self, *_: Any) -> None:
        model = self.fields["battery_model"].currentData()
        if not isinstance(model, BatteryModel):
            return
        try:
            rated_ah = model.rated_ah
        except ValueError:
            return
        self.fields["battery_ah"].setValue(rated_ah)

    def _dc_voltage(self) -> float:
        combo = self.fields["dc_voltage_v"]
        assert isinstance(combo, QComboBox)
        data = combo.currentData()
        if data is not None:
            return float(data)
        return float(combo.currentText().replace("V", "").strip())

    def collect_model(self) -> BaseModel:
        model = self.fields["battery_model"].currentData()
        window = float(self.fields["downtime_window_h"].value())
        return ChargerInput(
            project_name=self.fields["project_name"].text().strip() or "Untitled charger project",
            dc_voltage_v=self._dc_voltage(),
            load_current_a=float(self.fields["load_current_a"].value()),
            battery_ah=float(self.fields["battery_ah"].value()),
            battery_chemistry=self.fields["battery_chemistry"].currentData(),
            battery_model=f"{model.brand} — {model.model}" if isinstance(model, BatteryModel) else None,
            recharge_hours=float(self.fields["recharge_hours"].value()),
            downtime_window_h=window if window > 0 else None,
            efficiency=float(self.fields["efficiency"].value()),
            ac_phases=int(self.fields["ac_phases"].currentData()),
            ac_voltage_v=float(self.fields["ac_voltage_v"].value()),
            ac_input_pf=float(self.fields["ac_input_pf"].value()),
        )

    def run_engine(self, model: BaseModel) -> dict[str, Any]:
        assert isinstance(model, ChargerInput)
        return size_charger(model)

    def render_diagram(self, results: dict[str, Any]) -> str:
        return charger_block_diagram(results)

    def summarize(self, results: dict[str, Any]) -> list[str]:
        inputs = results["inputs"]
        ac = results["ac"]
        return [
            f"Calculated: {results['calculated_current_a']:.1f} A = ({results['efficiency_factor_k']:g} x {inputs['battery_ah']:g} Ah / {inputs['recharge_hours']:g} h) + {inputs['load_current_a']:g} A",
            f"Selected frame rating: {results['selected_current_a']:g} A at {inputs['dc_voltage_v']:g} VDC",
            f"Recharge: {results['theoretical_recharge_hours']:.2f} h theoretical (no taper) vs {inputs['recharge_hours']:g} h required",
            f"AC input: {inputs['ac_phases']}-phase {inputs['ac_voltage_v']:g} V — {ac['ac_power_w']:.0f} W, {ac['ac_current_a']:.1f} A",
            "",
            f"{len(results['warnings'])} warning(s) — see Warnings tab. PRELIMINARY SCREENING ONLY.",
        ]

    def validate_for_export(self) -> tuple[list[str], list[str]]:
        return validate_charger(self.results)

    def _apply_dump(self, dump: dict[str, Any]) -> None:
        self.fields["project_name"].setText(dump.get("project_name", ""))
        combo = self.fields["dc_voltage_v"]
        assert isinstance(combo, QComboBox)
        index = combo.findData(float(dump.get("dc_voltage_v", 0)))
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setCurrentText(str(dump.get("dc_voltage_v", "")))
        for key in ("load_current_a", "battery_ah", "recharge_hours", "efficiency",
                    "ac_voltage_v", "ac_input_pf"):
            if dump.get(key) is not None:
                self.fields[key].setValue(float(dump[key]))
        if dump.get("battery_chemistry") is not None:
            self._set_choice("battery_chemistry", dump["battery_chemistry"])
            self._refresh_models()
        if dump.get("battery_model"):
            model_combo = self.fields["battery_model"]
            assert isinstance(model_combo, QComboBox)
            index = model_combo.findText(dump["battery_model"])
            model_combo.setCurrentIndex(index if index >= 0 else 0)
        self.fields["downtime_window_h"].setValue(float(dump["downtime_window_h"]) if dump.get("downtime_window_h") is not None else 0)
        if dump.get("ac_phases") is not None:
            self._set_choice("ac_phases", dump["ac_phases"])
