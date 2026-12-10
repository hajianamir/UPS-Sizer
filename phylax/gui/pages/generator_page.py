"""Diesel generator screening page for the navigation shell."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from PySide6.QtWidgets import QComboBox

from ...core.generator import GeneratorInput, load_generator_catalog, size_generator
from ...diagrams.block_diagram import generator_block_diagram
from ...validation.module_rules import validate_generator
from .base import ModulePage


class GeneratorPage(ModulePage):
    module_key = "generator"
    module_title = "Diesel Generator"
    module_subtitle = "Generator screening: starting kVA, derating, voltage dip and fuel."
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
        motor = self._group("Largest motor starting")
        self._choice(motor, "motor_mode", "Motor input mode",
                     [("No motor starting", "none"), ("Motor FLC + locked-rotor multiple", "flc"), ("Starting kVA directly", "kva")], "none")
        self._number(motor, "motor_flc_a", "Motor full-load current", 60, 0.1, 100000, " A", 1)
        self._number(motor, "motor_voltage_v", "Motor voltage", 400, 1, 20000, " V", 0)
        self._choice(motor, "motor_phases", "Motor phases", [("Three-phase", 3), ("Single-phase", 1)], 3)
        self._number(motor, "motor_starting_kva", "Starting kVA", 250, 0.1, 100000, " kVA", 1)
        self._number(motor, "starting_multiple", "Locked-rotor multiple", 6.0, 1.0, 20.0, "× FLC", 1,
                      tip="Typical 6× FLC across-the-line; verify with the motor datasheet.")
        app = self._group("Application class")
        self._choice(app, "application_class", "Application class",
                     [(f"{key} — {row['label']}", key) for key, row in self.catalog["application_classes"].items()], "NEC702")
        self._number(app, "dip_limit_pct", "Voltage-dip limit (0 = class default)", 0, 0, 100, " %", 1)
        self._number(app, "subtransient_reactance_pu", 'Subtransient reactance X"d', 0.15, 0.01, 1.0, " pu", 3,
                      tip="Screening default 0.15 pu; verify with the alternator datasheet.")
        self._number(app, "step_load_limit_pct", "Single-step limit", 50, 1, 100, " %", 0)
        self._number(app, "future_margin_pct", "Future margin", 15, 0, 100, " %", 0,
                      tip="Usual screening band 10–20%.")
        site = self._group("Site conditions")
        self._number(site, "altitude_m", "Altitude", 0, 0, 6000, " m", 0)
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
        self._number(fuel, "sfc_override_g_per_kwh", "SFC override, diesel (0 = catalog)", 0, 0, 1000, " g/kWh", 0)
        self.fields["motor_mode"].currentIndexChanged.connect(self._refresh_motor_enabled)
        self._refresh_motor_enabled()

    def _refresh_motor_enabled(self, *_: Any) -> None:
        mode = self.fields["motor_mode"].currentData()
        for key in ("motor_flc_a", "motor_voltage_v", "motor_phases", "starting_multiple"):
            self.fields[key].setEnabled(mode == "flc")
        self.fields["motor_starting_kva"].setEnabled(mode == "kva")

    def collect_model(self) -> BaseModel:
        mode = self.fields["motor_mode"].currentData()
        load_mode = self.fields["load_mode"].currentData()
        load_value = float(self.fields["load_value"].value())
        humidity = float(self.fields["humidity_pct"].value())
        dip_limit = float(self.fields["dip_limit_pct"].value())
        sfc = float(self.fields["sfc_override_g_per_kwh"].value())
        return GeneratorInput(
            project_name=self.fields["project_name"].text().strip() or "Untitled generator project",
            load_kw=load_value if load_mode == "kw" else None,
            load_kva=load_value if load_mode == "kva" else None,
            power_factor=float(self.fields["power_factor"].value()),
            load_type=self.fields["load_type"].currentData(),
            diversity_factor=float(self.fields["diversity_factor"].value()),
            motor_mode=mode,
            motor_flc_a=float(self.fields["motor_flc_a"].value()) if mode == "flc" else None,
            motor_voltage_v=float(self.fields["motor_voltage_v"].value()),
            motor_phases=int(self.fields["motor_phases"].currentData()),
            motor_starting_kva=float(self.fields["motor_starting_kva"].value()) if mode == "kva" else None,
            starting_multiple=float(self.fields["starting_multiple"].value()),
            application_class=self.fields["application_class"].currentData(),
            altitude_m=float(self.fields["altitude_m"].value()),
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
        )

    def run_engine(self, model: BaseModel) -> dict[str, Any]:
        assert isinstance(model, GeneratorInput)
        return size_generator(model, self.catalog)

    def render_diagram(self, results: dict[str, Any]) -> str:
        return generator_block_diagram(results)

    def summarize(self, results: dict[str, Any]) -> list[str]:
        dip = results["voltage_dip"]
        fuel = results["fuel"]
        return [
            f"Selected standard rating: {results['selected_rating_kva']:g} kVA ({results['application']['label']})",
            f"Running load: {results['diversified_kva']:.1f} kVA / {results['diversified_kw']:.1f} kW — {results['loading_pct']:.1f}% loaded",
            f"Starting kVA: {results['starting_kva']:.1f} kVA ({results['starting_basis']})",
            f"Site-derated output: {results['selected_rating_kva'] * results['combined_derate_factor']:.1f} kVA",
            f"Voltage dip screen: {dip['estimated_dip_pct']:.1f}% vs {dip['dip_limit_pct']:g}% limit — {'PASS' if dip['within_limit'] else 'FAIL'}",
            f"Fuel: {fuel['fuel_label']} {fuel['rate_per_hour']:.2f} {fuel['unit']}/h, {fuel['per_day']:.1f} {fuel['unit']}/day, {fuel['per_year']:.0f} {fuel['unit']}/year",
            "",
            f"{len(results['warnings'])} warning(s) — see Warnings tab. PRELIMINARY SCREENING ONLY.",
        ]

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
        for key in ("power_factor", "diversity_factor", "motor_flc_a", "motor_voltage_v",
                    "motor_starting_kva", "starting_multiple", "step_load_limit_pct",
                    "future_margin_pct", "altitude_m", "ambient_c",
                    "altitude_derate_pct_per_1000ft", "temp_derate_pct_per_c_above_40",
                    "subtransient_reactance_pu", "operating_hours_per_day",
                    "operating_days_per_year"):
            if dump.get(key) is not None:
                self.fields[key].setValue(float(dump[key]))
        for key in ("load_type", "motor_mode", "motor_phases", "application_class", "fuel_type"):
            if dump.get(key) is not None:
                self._set_choice(key, dump[key])
        self.fields["humidity_pct"].setValue(float(dump["humidity_pct"]) if dump.get("humidity_pct") is not None else -1)
        self.fields["dip_limit_pct"].setValue(float(dump["dip_limit_pct"]) if dump.get("dip_limit_pct") is not None else 0)
        self.fields["sfc_override_g_per_kwh"].setValue(float(dump["sfc_override_g_per_kwh"]) if dump.get("sfc_override_g_per_kwh") is not None else 0)
        self._refresh_motor_enabled()
