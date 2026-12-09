"""UPS Sizer PySide6 desktop workspace."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("QtAgg", force=True)

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from ..core.battery import BatteryModel, filter_catalog, import_custom_catalog, load_catalog
from ..core.paths import data_dir
from ..core.project import load_project, save_project
from ..core.redundancy import modules_needed
from ..core.sizing import SizingError, SizingInput, calculate_sizing
from ..core.standards import END_VOLTAGE_PER_CELL, EQUALIZE_VOLTAGE_PER_CELL
from ..diagrams.curves import (
    efficiency_curve_figure, harmonic_spectrum_figure, modeled_charge_curve_figure,
    modeled_discharge_curve_figure, peukert_curve_figure, redundancy_figure,
    runtime_bar_figure, thdi_bar_figure,
)
from ..diagrams.sld import generate_sld_svg, svg_to_png
from ..report.pdf_builder import build_bom_csv, build_excel_report, build_pdf_report
from ..validation.rules import validate_configuration
from .widgets.plot_canvas import PlotCanvas

APP_VERSION = "1.0.0"
CHEMISTRIES = ["VRLA/AGM", "GEL", "Li-ion (LiFePO4)", "Ni-Cd", "Flooded Lead-Acid"]


class WelcomeDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to UPS Sizer")
        self.resize(620, 430)
        layout = QVBoxLayout(self)
        title = QLabel("UPS & Battery Sizing Desk")
        title.setObjectName("Title"); layout.addWidget(title)
        text = QLabel(
            "<b>Preliminary engineering screening — not for installation or certification.</b><br><br>"
            "1. Enter the required output kVA, voltages, topology and redundancy.<br>"
            "2. Enter backup autonomy in <b>hours and minutes</b>; this drives sizing, runtime and curves.<br>"
            "3. Select a battery record or import your own CSV/JSON catalog.<br>"
            "4. Click <b>Calculate</b>, review warnings, then export PDF/Excel/BOM.<br><br>"
            "Manufacturer data, DC windows, temperature factors, protection and local code compliance must be verified by a qualified engineer. "
            "All catalogs and calculations are available offline."
        )
        text.setWordWrap(True); layout.addWidget(text)
        self.show_again = QCheckBox("Show this welcome screen on startup"); self.show_again.setChecked(True)
        layout.addWidget(self.show_again)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept); layout.addWidget(buttons)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"UPS Sizer {APP_VERSION} — Engineering Screening")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "resources" / "app.ico")))
        self.resize(1380, 900)
        self.settings = QSettings("UPS Sizer", "UPS Sizer")
        self.models = load_catalog()
        self.custom_models: list[BatteryModel] = []
        custom_catalog = data_dir() / "custom_catalog.json"
        if custom_catalog.exists():
            try:
                self.custom_models = import_custom_catalog(custom_catalog)
            except Exception:
                self.custom_models = []
        self.results: dict[str, Any] | None = None
        self.sld_svg = ""
        self.sld_renderer = "Not rendered"
        self.curve_figures: dict[str, Any] = {}
        self.fields: dict[str, QWidget] = {}
        self._loading = False
        self._dark = bool(self.settings.value("dark_theme", False))
        self._build_ui()
        self._refresh_catalog()
        self._chemistry_changed()
        self._update_model()
        self._apply_theme()
        self._update_validation()
        self.statusBar().showMessage("Ready — enter parameters and click Calculate.")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.calculate_button = QPushButton("Calculate")
        self.sld_status = QLabel("No diagram calculated yet.")
        root = QWidget(); self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        self.alert = QLabel("PRELIMINARY ENGINEERING SCREEN — verify manufacturer data, protection and local code before use.")
        self.alert.setObjectName("Warning"); self.alert.setWordWrap(True); outer.addWidget(self.alert)
        self.workspace_tabs = QTabWidget(); outer.addWidget(self.workspace_tabs)
        self.workspace_tabs.addTab(self._build_design_tab(), "Design & results")
        self.workspace_tabs.addTab(self._build_catalog_tab(), "Battery catalog")
        self.workspace_tabs.addTab(self._build_duty_tab(), "IEEE 485 duty cycle")
        self.workspace_tabs.addTab(self._build_report_tab(), "Report & project")
        buttons = QHBoxLayout(); outer.addLayout(buttons)
        for label, callback in [
            ("Calculate", self.calculate), ("Save project", self.save_project), ("Open project", self.open_project),
            ("Export PDF", lambda: self.export("pdf")), ("Export Excel", lambda: self.export("xlsx")),
            ("Export BOM CSV", lambda: self.export("csv")), ("Dark / light", self.toggle_theme),
            ("Create shortcut", self.create_shortcut), ("Data folder", self.change_data_folder),
        ]:
            button = QPushButton(label); button.clicked.connect(callback); buttons.addWidget(button)


    def _build_design_tab(self) -> QWidget:
        tab = QWidget(); layout = QHBoxLayout(tab)
        splitter = QSplitter(Qt.Horizontal); layout.addWidget(splitter)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setMinimumWidth(430); scroll.setMaximumWidth(520)
        form_host = QWidget(); scroll.setWidget(form_host); form = QFormLayout(form_host)
        splitter.addWidget(scroll)
        right = QTabWidget(); splitter.addWidget(right); splitter.setStretchFactor(1, 1)

        form.addRow(self._section("Project & load"))
        self._line(form, "project_name", "Project name", "Untitled UPS project", "Project identifier saved in .upsproj and reports.")
        self._number(form, "kva", "Required output load", 10, 0.1, 100000, " kVA", 2, "Total protected load in apparent power. Do not enter kW here.")
        self._number(form, "pf", "Output power factor", 0.9, 0.01, 1, "", 3, "Used to convert kVA to active kW for battery energy and input current.")
        self._number(form, "frequency_hz", "Output frequency", 50, 1, 400, " Hz", 1, "Nominal output frequency; confirm UPS and load compatibility.")

        form.addRow(self._section("Power path"))
        self._choice(form, "in_phase", "Input phase", [("1-phase (L-N)", 1), ("3-phase (3P+N)", 3)], 3, "Input supply phase arrangement.")
        self._choice(form, "in_v_preset", "Input voltage preset", [("120 V", 120), ("230 V", 230), ("400 V", 400), ("480 V", 480), ("Custom", 0)], 400, "Preset writes the numeric input voltage field.")
        self._number(form, "in_v", "Input voltage", 400, 1, 2000, " V", 1, "Nominal input line-to-line voltage for 3-phase; line-to-neutral for 1-phase.")
        self._choice(form, "out_phase", "Output phase", [("1-phase", 1), ("3-phase", 3)], 3, "Output phase arrangement; may differ from input if the UPS supports it.")
        self._number(form, "out_v", "Output voltage", 400, 1, 2000, " V", 1, "Nominal output line-to-line voltage for 3-phase; line-to-neutral for 1-phase.")
        self._check(form, "industrial", "Industrial environment", False, "Dirty supply, inductive/non-linear loads and galvanic isolation may favor transformer-based topology.")
        self._choice(form, "load_type", "Load type", [("IT / clean", "it"), ("Mixed", "mixed"), ("High-inductive industrial", "inductive")], "it", "Used for topology warnings; does not prove compatibility.")
        self._choice(form, "topology", "UPS topology", [("Transformerless", "transformerless"), ("Transformer-based", "transformer-based")], "transformerless", "Transformerless is typically lighter/more efficient; transformer-based provides isolation and robustness.")
        self._choice(form, "iec_class", "IEC 62040 class", ["VFI", "VI", "VFD"], "VFI", "VFI = voltage/frequency independent; VI = voltage independent; VFD = voltage/frequency dependent. Manufacturer declaration governs.")
        self._choice(form, "pulses", "Rectifier pulses", [("6-pulse", 6), ("12-pulse", 12), ("18-pulse", 18)], 6, "THDi values are illustrative typical ranges, not product guarantees.")
        self._choice(form, "redundancy", "Redundancy", ["N", "N+1", "N+2", "2N", "2(N+1)"], "N", "Capacity screen assumes equal load sharing and successful transfer where applicable.")
        self._number(form, "module_kva", "UPS module rating", 10, 0.1, 100000, " kVA", 1, "Continuous kVA rating of one UPS module.")
        self._number(form, "ac_eff", "AC efficiency (estimate)", 0.95, 0.01, 1, "", 3, "Illustrative normal-mode efficiency for input current and loss calculations.")
        self._number(form, "in_pf", "Input power factor (estimate)", 0.95, 0.01, 1, "", 3, "Input PF for current estimate; use manufacturer data for final design.")

        form.addRow(self._section("Backup autonomy — first-class input"))
        autonomy_row = QWidget(); autonomy_layout = QHBoxLayout(autonomy_row); autonomy_layout.setContentsMargins(0, 0, 0, 0)
        self.fields["hours"] = QSpinBox(); self.fields["hours"].setRange(0, 1000); self.fields["hours"].setValue(0); self.fields["hours"].setSuffix(" h")
        self.fields["minutes"] = QSpinBox(); self.fields["minutes"].setRange(0, 59); self.fields["minutes"].setValue(30); self.fields["minutes"].setSuffix(" min")
        autonomy_layout.addWidget(self.fields["hours"]); autonomy_layout.addWidget(self.fields["minutes"])
        form.addRow("Required backup time", autonomy_row)
        self.fields["hours"].setToolTip("User-entered backup autonomy hours. Combined with minutes and used by every sizing, runtime, curve and report calculation.")
        self.fields["minutes"].setToolTip("Optional additional minutes (0–59). Example: 2 h 30 min = 150 minutes.")
        self.autonomy_preview = QLabel("Autonomy: 0 h 30 min (30 minutes)"); self.autonomy_preview.setWordWrap(True); form.addRow("", self.autonomy_preview)

        form.addRow(self._section("Battery selection & sizing"))
        self._choice(form, "chemistry", "Chemistry", CHEMISTRIES, "VRLA/AGM", "DOD limits: VRLA/GEL 80%, LiFePO4 90%, flooded 75%, Ni-Cd 80% screening default.")
        self._choice(form, "model", "Catalog model", [], None, "Embedded source-linked records. Use the Battery catalog tab to filter or import custom models.")
        self.battery_info = QLabel(); self.battery_info.setWordWrap(True); form.addRow("Datasheet", self.battery_info)
        self._choice(form, "sizing_method", "Sizing method", [
            ("Auto — best available", "auto"), ("Manufacturer constant power", "manufacturer-power"),
            ("Energy + Peukert", "energy-peukert"), ("Linear energy cross-check", "energy-linear"),
            ("IEEE 485 duty cycle", "ieee485-duty-cycle"),
        ], "auto", "Auto uses manufacturer power data when the runtime is bracketed; otherwise it falls back to energy/Peukert with a warning.")
        self._integer(form, "series_blocks", "Series blocks (0 = auto)", 0, 0, 1000, " blocks")
        self._number(form, "custom_block_voltage", "Custom block voltage (0 = catalog)", 0, 0, 2000, " V", 2, "Override only when importing or designing a custom pack; verify chemistry and BMS compatibility.")
        self._number(form, "custom_block_ah", "Custom block Ah (0 = catalog)", 0, 0, 100000, " Ah", 2, "Override only with verified manufacturer data.")
        self._number(form, "inv_eff", "Inverter efficiency", 0.92, 0.01, 1, "", 3, "Battery DC power = output active power / inverter efficiency.")
        self._number(form, "end_v", "End voltage per cell", 1.67, 0.1, 10, " V/cell", 3, "Manufacturer UPS cutoff; must keep string voltage above inverter DC minimum.")
        self._number(form, "max_charge", "Maximum charge voltage/cell", 2.35, 0.1, 10, " V/cell", 3, "Must keep string voltage below inverter DC maximum. No equalize charge for GEL/Li-ion unless manufacturer permits.")
        self._check(form, "dc_auto", "Auto DC window for phase/voltage", True, "Sets a preliminary DC window when input phase changes; always replace with manufacturer limits.")
        self._number(form, "dc_min", "Inverter minimum DC", 300, 1, 2000, " V", 1, "Minimum permitted DC bus voltage from UPS manufacturer.")
        self._number(form, "dc_max", "Inverter maximum DC", 600, 1, 3000, " V", 1, "Maximum permitted DC bus voltage from UPS manufacturer.")
        self._number(form, "aging", "Aging factor", 1.25, 1, 3, "", 3, "IEEE 485 lead-acid end-of-life allowance is commonly 1.25; use chemistry/manufacturer data.")
        self._number(form, "margin", "Design margin", 1.10, 1, 3, "", 3, "Additional load-growth/uncertainty multiplier; 1.10 = 10%.")
        self._number(form, "temp", "Minimum ambient temperature", 25, -50, 80, " °C", 1, "Lowest expected battery temperature; capacity falls in cold conditions.")
        self._check(form, "temp_override", "Override temperature factor", False, "Use only a manufacturer-approved chemistry-specific factor.")
        self._number(form, "temp_factor", "Temperature factor", 1.0, 0.1, 10, "", 3, "Capacity multiplier; values above 1 increase required Ah.")
        self._check(form, "peukert_override", "Override Peukert exponent", False, "Peukert is a constant-current approximation, not a UPS runtime guarantee.")
        self._number(form, "peukert", "Peukert exponent", 1.15, 1, 2, "", 3, "Lead-acid commonly 1.1–1.3; LiFePO4 near 1.0–1.05. Verify selected product.")

        form.addRow(self._section("Charger, room & annual energy"))
        self._number(form, "charger", "Charger current", 20, 0.1, 100000, " A", 1, "Total available DC charger current after simultaneous DC loads.")
        self._number(form, "downtime", "Available recharge time", 24, 0.1, 1000, " h", 1, "Required time to restore backup after an outage.")
        self._number(form, "room_volume", "Battery room volume (0 = N/A)", 0, 0, 100000, " m³", 1, "Optional; used to report air changes per hour, not to certify ventilation.")
        self._check(form, "gas_override", "Override gassing current", False, "Manufacturer gas-producing current in mA per Ah; otherwise chemistry screening defaults are used.")
        self._number(form, "gas_current", "Gassing current", 8, 0, 1000, " mA/Ah", 2, "IEC 62485-2 screening input for boost/equalize charging.")
        self._number(form, "annual_hours", "Annual operating hours", 8760, 1, 8784, " h/year", 0, "Used for illustrative annual energy-loss estimate.")

        # Results / diagrams
        results_tab = QWidget(); results_layout = QVBoxLayout(results_tab)
        self.summary = QLabel("No calculation yet."); self.summary.setWordWrap(True); self.summary.setObjectName("Section")
        results_layout.addWidget(self.summary)
        self.validation_label = QLabel(); self.validation_label.setWordWrap(True); results_layout.addWidget(self.validation_label)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); results_layout.addWidget(self.output)
        right.addTab(results_tab, "Results")

        sld_tab = QWidget(); sld_layout = QVBoxLayout(sld_tab)
        sld_controls = QHBoxLayout(); sld_layout.addLayout(sld_controls)
        self.sld_backend = QComboBox(); self.sld_backend.addItems(["Auto (uniwire → Graphviz → built-in)", "uniwire", "Graphviz", "Built-in SVG"])
        sld_controls.addWidget(self.sld_backend)
        for label, callback in [("Regenerate SLD", self.regenerate_sld), ("Save SVG", lambda: self.export_sld("svg")), ("Save PNG", lambda: self.export_sld("png"))]:
            button = QPushButton(label); button.clicked.connect(callback); sld_controls.addWidget(button)
        self.sld = QSvgWidget(); sld_layout.addWidget(self.sld)
        sld_layout.addWidget(self.sld_status)
        right.addTab(sld_tab, "Single-line diagram")

        curves_tab = QWidget(); curves_layout = QVBoxLayout(curves_tab)
        curve_controls = QHBoxLayout(); curves_layout.addLayout(curve_controls)
        export_curves = QPushButton("Export all curves PNG"); export_curves.clicked.connect(self.export_curves); curve_controls.addWidget(export_curves)
        self.curve_tabs = QTabWidget(); curves_layout.addWidget(self.curve_tabs)
        self.plots: dict[str, PlotCanvas] = {}
        for key, label in [("discharge", "Discharge"), ("charge", "Charge"), ("efficiency", "Efficiency"),
                           ("runtime", "Runtime vs load"), ("peukert", "Peukert"), ("thdi", "THDi / harmonics"),
                           ("redundancy", "Redundancy")]:
            canvas = PlotCanvas(); self.plots[key] = canvas; self.curve_tabs.addTab(canvas, label)
        right.addTab(curves_tab, "Curves")

        # Signals after all widgets exist
        self.calculate_button.clicked.connect(self.calculate)
        results_layout.addWidget(self.calculate_button)
        for key, widget in self.fields.items():
            if isinstance(widget, QLineEdit):
                continue
            signal = widget.currentIndexChanged if isinstance(widget, QComboBox) else (widget.toggled if isinstance(widget, QCheckBox) else widget.valueChanged)
            signal.connect(self._on_field_changed)
        self.fields["project_name"].textChanged.connect(self._on_field_changed)
        self.fields["model"].currentIndexChanged.connect(self._update_model)
        self.fields["chemistry"].currentIndexChanged.connect(self._chemistry_changed)
        self.fields["in_v_preset"].currentIndexChanged.connect(self._voltage_preset_changed)
        self.fields["in_phase"].currentIndexChanged.connect(self._auto_dc_window)
        self.fields["hours"].valueChanged.connect(self._update_autonomy_preview)
        self.fields["minutes"].valueChanged.connect(self._update_autonomy_preview)
        self._update_autonomy_preview()
        return tab

    def _build_catalog_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab)
        title = QLabel("Embedded battery catalog"); title.setObjectName("Title"); layout.addWidget(title)
        note = QLabel("50 source-linked records across CSB, GS Yuasa, EnerSys, Panasonic and clearly marked engineering templates. Missing datasheet fields remain blank; verify current manufacturer revisions.")
        note.setWordWrap(True); layout.addWidget(note)
        filters = QHBoxLayout(); layout.addLayout(filters)
        self.catalog_brand = QComboBox(); self.catalog_brand.addItems(["All"]); filters.addWidget(self.catalog_brand)
        self.catalog_chemistry = QComboBox(); self.catalog_chemistry.addItems(["All"] + CHEMISTRIES); filters.addWidget(self.catalog_chemistry)
        self.catalog_voltage = QComboBox(); self.catalog_voltage.addItems(["All", "2 V", "6 V", "12 V", "51.2 V"]); filters.addWidget(self.catalog_voltage)
        self.catalog_min_ah = QDoubleSpinBox(); self.catalog_min_ah.setRange(0, 100000); self.catalog_min_ah.setSuffix(" Ah"); filters.addWidget(self.catalog_min_ah)
        self.catalog_max_ah = QDoubleSpinBox(); self.catalog_max_ah.setRange(0, 100000); self.catalog_max_ah.setValue(100000); self.catalog_max_ah.setSuffix(" Ah"); filters.addWidget(self.catalog_max_ah)
        refresh = QPushButton("Apply filters"); refresh.clicked.connect(self._refresh_catalog); filters.addWidget(refresh)
        import_button = QPushButton("Import CSV / JSON"); import_button.clicked.connect(self.import_catalog); filters.addWidget(import_button)
        self.catalog_table = QTableWidget(0, 10); self.catalog_table.setHorizontalHeaderLabels(["Brand", "Model", "Chemistry", "V", "C10 Ah", "C20 Ah", "Peukert", "Life yr", "Data status", "Terminal"])
        self.catalog_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.catalog_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.catalog_table.doubleClicked.connect(self._select_catalog_row); layout.addWidget(self.catalog_table)
        self.catalog_details = QPlainTextEdit(); self.catalog_details.setReadOnly(True); self.catalog_details.setMaximumHeight(170); layout.addWidget(self.catalog_details)
        for widget in (self.catalog_brand, self.catalog_chemistry, self.catalog_voltage, self.catalog_min_ah, self.catalog_max_ah):
            signal = widget.currentIndexChanged if isinstance(widget, QComboBox) else widget.valueChanged
            signal.connect(self._refresh_catalog)
        return tab

    def _build_duty_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab)
        title = QLabel("IEEE 485 section-by-section duty cycle"); title.setObjectName("Title"); layout.addWidget(title)
        note = QLabel(
            "Enter time-sequenced load sections whose durations add up to the requested autonomy. "
            "For the full IEEE 485 method, supply manufacturer Kt factors (hours) keyed by cumulative duration in minutes. "
            "Without factors, the application performs a section energy screen and labels it as such. IEEE 485 is for lead-acid; use IEEE 1115/manufacturer methods for Ni-Cd."
        )
        note.setWordWrap(True); layout.addWidget(note)
        controls = QHBoxLayout(); layout.addLayout(controls)
        for label, callback in [("Add section", lambda: self._add_duty_row()), ("Remove selected", self._remove_duty_row), ("Match autonomy", self._duty_match_autonomy)]:
            button = QPushButton(label); button.clicked.connect(callback); controls.addWidget(button)
        self.duty_table = QTableWidget(0, 3); self.duty_table.setHorizontalHeaderLabels(["Section", "Load (kVA)", "Duration (min)"])
        self.duty_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); layout.addWidget(self.duty_table)
        layout.addWidget(QLabel("Manufacturer Kt factors (JSON object: cumulative minutes → hours)"))
        self.kt_factors = QPlainTextEdit("{ }"); self.kt_factors.setMaximumHeight(110); layout.addWidget(self.kt_factors)
        self.kt_factors.setToolTip('Example for cumulative 30 and 60 minutes: {"30": 1.2, "60": 2.2}. Values must come from the selected manufacturer table and cutoff.')
        layout.addWidget(QLabel("Select sizing method “IEEE 485 duty cycle” on the Design tab to use this profile."))
        return tab

    def _build_report_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab)
        title = QLabel("Report & project"); title.setObjectName("Title"); layout.addWidget(title)
        self.report_preview = QPlainTextEdit(); self.report_preview.setReadOnly(True); layout.addWidget(self.report_preview)
        row = QHBoxLayout(); layout.addLayout(row)
        for label, callback in [("Export PDF", lambda: self.export("pdf")), ("Export Excel", lambda: self.export("xlsx")), ("Export BOM CSV", lambda: self.export("csv")), ("Save .upsproj", self.save_project), ("Open .upsproj", self.open_project)]:
            button = QPushButton(label); button.clicked.connect(callback); row.addWidget(button)
        layout.addWidget(QLabel(f"User data folder: {data_dir()}"))
        return tab

    # -------------------------------------------------------------- helpers
    def _section(self, text: str) -> QLabel:
        label = QLabel(text); label.setObjectName("Section"); return label

    def _number(self, form: QFormLayout, key: str, label: str, value: float, lo: float, hi: float, suffix: str, decimals: int = 2, tip: str = "") -> QDoubleSpinBox:
        widget = QDoubleSpinBox(); widget.setDecimals(decimals); widget.setRange(lo, hi); widget.setValue(value); widget.setSuffix(suffix); widget.setToolTip(tip or label)
        self.fields[key] = widget; form.addRow(label, widget); return widget

    def _integer(self, form: QFormLayout, key: str, label: str, value: int, lo: int, hi: int, suffix: str, tip: str = "") -> QSpinBox:
        widget = QSpinBox(); widget.setRange(lo, hi); widget.setValue(value); widget.setSuffix(suffix); widget.setToolTip(tip or label)
        self.fields[key] = widget; form.addRow(label, widget); return widget

    def _line(self, form: QFormLayout, key: str, label: str, value: str, tip: str = "") -> QLineEdit:
        widget = QLineEdit(value); widget.setToolTip(tip or label); self.fields[key] = widget; form.addRow(label, widget); return widget

    def _choice(self, form: QFormLayout, key: str, label: str, choices: list, default: Any = None, tip: str = "") -> QComboBox:
        widget = QComboBox(); widget.setToolTip(tip or label)
        for choice in choices:
            if isinstance(choice, tuple):
                widget.addItem(choice[0], choice[1])
            else:
                widget.addItem(str(choice), choice)
        if default is not None:
            index = widget.findData(default)
            if index >= 0:
                widget.setCurrentIndex(index)
        self.fields[key] = widget; form.addRow(label, widget); return widget

    def _check(self, form: QFormLayout, key: str, label: str, checked: bool, tip: str = "") -> QCheckBox:
        widget = QCheckBox(label); widget.setChecked(checked); widget.setToolTip(tip or label)
        self.fields[key] = widget; form.addRow("", widget); return widget

    def _all_models(self) -> list[BatteryModel]:
        return self.models + self.custom_models

    def _selected_model(self) -> BatteryModel | None:
        return self.fields["model"].currentData()

    def _on_field_changed(self, *_: Any) -> None:
        if self._loading:
            return
        self.results = None
        self.summary.setText("Inputs changed — recalculate before exporting.")
        self.statusBar().showMessage("Inputs changed — recalculate before exporting.")
        self._update_validation()
        self._update_report_preview()

    def _update_autonomy_preview(self, *_: Any) -> None:
        if "hours" not in self.fields:
            return
        total = self.fields["hours"].value() * 60 + self.fields["minutes"].value()
        self.autonomy_preview.setText(f"Autonomy: {self.fields['hours'].value()} h {self.fields['minutes'].value():02d} min ({total} minutes)")

    def _voltage_preset_changed(self, *_: Any) -> None:
        value = self.fields["in_v_preset"].currentData()
        if value:
            self.fields["in_v"].setValue(float(value))

    def _auto_dc_window(self, *_: Any) -> None:
        if self._loading or not self.fields["dc_auto"].isChecked():
            return
        if self.fields["in_phase"].currentData() == 3:
            self.fields["dc_min"].setValue(300); self.fields["dc_max"].setValue(600)
        else:
            self.fields["dc_min"].setValue(180); self.fields["dc_max"].setValue(480)

    def _chemistry_changed(self, *_: Any) -> None:
        if self._loading:
            return
        chemistry = self.fields["chemistry"].currentText()
        matching = [m for m in self._all_models() if m.chemistry == chemistry]
        self.fields["model"].blockSignals(True); self.fields["model"].clear()
        for model in matching:
            self.fields["model"].addItem(model.display_name, model)
        self.fields["model"].blockSignals(False)
        if matching:
            self.fields["model"].setCurrentIndex(0)
        self._update_model()

    def _update_model(self, *_: Any) -> None:
        model = self._selected_model()
        if model is None:
            self.battery_info.setText("No matching battery model.")
            return
        if not self._loading:
            index = self.fields["chemistry"].findText(model.chemistry)
            if index >= 0:
                self.fields["chemistry"].setCurrentIndex(index)
            self.fields["end_v"].setValue(END_VOLTAGE_PER_CELL[model.chemistry])
            self.fields["max_charge"].setValue(EQUALIZE_VOLTAGE_PER_CELL[model.chemistry])
            if not self.fields["peukert_override"].isChecked():
                self.fields["peukert"].setValue(model.peukert_exponent)
        power = ", ".join(f"{row.runtime_minutes:g} min/{row.end_voltage_per_cell:g} Vpc" for row in model.constant_power_rows) or "No transcribed power rows"
        self.battery_info.setText(
            f"{model.brand} {model.model} | {model.rated_ah:g} Ah @ {model.rated_hours:g} h | {model.nominal_voltage:g} V | "
            f"{model.terminal} | {model.data_status}\nReference: {model.reference_temperature_c:g} °C | Power rows: {power}\n"
            f"Source: {model.source_url or 'Engineering template — no manufacturer source'}\n{model.notes}"
        )

    def _refresh_catalog(self, *_: Any) -> None:
        if not hasattr(self, "catalog_table"):
            return
        brands = sorted({m.brand for m in self._all_models()})
        self.catalog_brand.blockSignals(True); current = self.catalog_brand.currentText(); self.catalog_brand.clear(); self.catalog_brand.addItems(["All"] + brands)
        index = self.catalog_brand.findText(current); self.catalog_brand.setCurrentIndex(max(0, index)); self.catalog_brand.blockSignals(False)
        voltage_text = self.catalog_voltage.currentText(); voltage = None if voltage_text == "All" else float(voltage_text.split()[0])
        rows = filter_catalog(self._all_models(), self.catalog_brand.currentText(), self.catalog_chemistry.currentText(),
                              self.catalog_min_ah.value(), self.catalog_max_ah.value(), voltage)
        self.catalog_table.setRowCount(0)
        for model in rows:
            row = self.catalog_table.rowCount(); self.catalog_table.insertRow(row)
            values = [model.brand, model.model, model.chemistry, f"{model.nominal_voltage:g}",
                      "" if model.capacity_c10_ah is None else f"{model.capacity_c10_ah:g}",
                      "" if model.capacity_c20_ah is None else f"{model.capacity_c20_ah:g}",
                      f"{model.peukert_exponent:g}", "" if model.design_life_years is None else str(model.design_life_years),
                      model.data_status, model.terminal]
            for column, value in enumerate(values):
                self.catalog_table.setItem(row, column, QTableWidgetItem(value))
        self.catalog_details.setPlainText(f"{len(rows)} matching record(s). Double-click a row to select it on the Design tab.")

    def _select_catalog_row(self, index: Any) -> None:
        row = index.row() if hasattr(index, "row") else int(index)
        brand = self.catalog_table.item(row, 0).text(); model_name = self.catalog_table.item(row, 1).text()
        model = next((m for m in self._all_models() if m.brand == brand and m.model == model_name), None)
        if model:
            self.fields["model"].setCurrentIndex(self.fields["model"].findData(model))
            self.workspace_tabs.setCurrentIndex(0)
            self.catalog_details.setPlainText(json.dumps(model.to_dict(), indent=2, ensure_ascii=False))

    def import_catalog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import battery catalog", "", "Battery catalog (*.csv *.json)")
        if not path:
            return
        try:
            imported = import_custom_catalog(path)
            if not imported:
                raise ValueError("No models found")
            self.custom_models.extend(imported)
            custom_path = data_dir() / "custom_catalog.json"
            custom_path.write_text(json.dumps([m.to_dict() for m in self.custom_models], indent=2, ensure_ascii=False), encoding="utf-8")
            self._chemistry_changed(); self._refresh_catalog()
            selected_chemistry = imported[0].chemistry
            self.fields["chemistry"].setCurrentText(selected_chemistry)
            self.fields["model"].setCurrentIndex(self.fields["model"].findData(imported[0]))
            QMessageBox.information(self, "Catalog imported", f"Imported {len(imported)} model(s) and saved to {custom_path}")
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))

    # -------------------------------------------------------------- duty
    def _add_duty_row(self, load_kva: float = 10, duration_min: float = 30) -> None:
        row = self.duty_table.rowCount(); self.duty_table.insertRow(row)
        self.duty_table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
        self.duty_table.setItem(row, 1, QTableWidgetItem(f"{load_kva:g}"))
        self.duty_table.setItem(row, 2, QTableWidgetItem(f"{duration_min:g}"))

    def _remove_duty_row(self) -> None:
        rows = {index.row() for index in self.duty_table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.duty_table.removeRow(row)
        for row in range(self.duty_table.rowCount()):
            self.duty_table.setItem(row, 0, QTableWidgetItem(str(row + 1)))

    def _duty_match_autonomy(self) -> None:
        self.duty_table.setRowCount(0)
        self._add_duty_row(self.fields["kva"].value(), self.fields["hours"].value() * 60 + self.fields["minutes"].value())

    def _duty_sections(self) -> list[dict]:
        sections = []
        for row in range(self.duty_table.rowCount()):
            try:
                sections.append({"load_kva": float(self.duty_table.item(row, 1).text()),
                                 "duration_min": float(self.duty_table.item(row, 2).text())})
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid duty-cycle value in row {row + 1}") from exc
        return sections

    # -------------------------------------------------------------- inputs
    def inputs(self) -> dict[str, Any]:
        model = self._selected_model()
        if model is None:
            raise ValueError("Select a battery model")
        try:
            kt = json.loads(self.kt_factors.toPlainText() or "{}")
            if not isinstance(kt, dict):
                raise ValueError("Kt factors must be a JSON object")
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid Kt-factor JSON: {exc}") from exc
        return {
            "project_name": self.fields["project_name"].text().strip() or "Untitled UPS project",
            "load_kva": self.fields["kva"].value(), "output_power_factor": self.fields["pf"].value(),
            "input_phases": int(self.fields["in_phase"].currentData()), "output_phases": int(self.fields["out_phase"].currentData()),
            "input_voltage": self.fields["in_v"].value(), "output_voltage": self.fields["out_v"].value(),
            "frequency_hz": self.fields["frequency_hz"].value(), "industrial": self.fields["industrial"].isChecked(),
            "load_type": self.fields["load_type"].currentData(), "topology": self.fields["topology"].currentData(),
            "iec_class": self.fields["iec_class"].currentText(), "pulses": int(self.fields["pulses"].currentData()),
            "redundancy": self.fields["redundancy"].currentText(), "module_kva": self.fields["module_kva"].value(),
            "autonomy_hours": self.fields["hours"].value(), "autonomy_minutes": self.fields["minutes"].value(),
            "chemistry": self.fields["chemistry"].currentText(), "battery_model": model.model,
            "custom_block_voltage": self.fields["custom_block_voltage"].value() or None,
            "custom_block_ah": self.fields["custom_block_ah"].value() or None,
            "series_blocks": self.fields["series_blocks"].value(), "sizing_method": self.fields["sizing_method"].currentData(),
            "inverter_efficiency": self.fields["inv_eff"].value(), "ac_efficiency": self.fields["ac_eff"].value(),
            "input_power_factor": self.fields["in_pf"].value(), "dc_min_voltage": self.fields["dc_min"].value(),
            "dc_max_voltage": self.fields["dc_max"].value(), "end_voltage_per_cell": self.fields["end_v"].value(),
            "max_charge_voltage_per_cell": self.fields["max_charge"].value(), "aging_factor": self.fields["aging"].value(),
            "design_margin": self.fields["margin"].value(), "ambient_temp_c": self.fields["temp"].value(),
            "temperature_factor_override": self.fields["temp_factor"].value() if self.fields["temp_override"].isChecked() else None,
            "peukert_override": self.fields["peukert"].value() if self.fields["peukert_override"].isChecked() else None,
            "charger_current_a": self.fields["charger"].value(), "recharge_downtime_h": self.fields["downtime"].value(),
            "room_volume_m3": self.fields["room_volume"].value() or None,
            "gassing_current_ma_per_ah": self.fields["gas_current"].value() if self.fields["gas_override"].isChecked() else None,
            "annual_operating_hours": self.fields["annual_hours"].value(), "duty_cycle": self._duty_sections(), "kt_factors": kt,
        }

    def _input_model(self) -> SizingInput:
        return SizingInput.model_validate(self.inputs())

    def _apply_inputs(self, inputs: dict) -> None:
        """Restore a validated SizingInput snapshot into the workspace widgets."""
        field_map = {
            "project_name": "project_name", "load_kva": "kva", "output_power_factor": "pf",
            "input_phases": "in_phase", "output_phases": "out_phase", "input_voltage": "in_v",
            "output_voltage": "out_v", "frequency_hz": "frequency_hz", "industrial": "industrial",
            "load_type": "load_type", "topology": "topology", "iec_class": "iec_class", "pulses": "pulses",
            "redundancy": "redundancy", "module_kva": "module_kva", "autonomy_hours": "hours",
            "autonomy_minutes": "minutes", "chemistry": "chemistry", "custom_block_voltage": "custom_block_voltage",
            "custom_block_ah": "custom_block_ah", "series_blocks": "series_blocks", "sizing_method": "sizing_method",
            "inverter_efficiency": "inv_eff", "ac_efficiency": "ac_eff", "input_power_factor": "in_pf",
            "dc_min_voltage": "dc_min", "dc_max_voltage": "dc_max", "end_voltage_per_cell": "end_v",
            "max_charge_voltage_per_cell": "max_charge", "aging_factor": "aging", "design_margin": "margin",
            "ambient_temp_c": "temp", "charger_current_a": "charger", "recharge_downtime_h": "downtime",
            "room_volume_m3": "room_volume", "annual_operating_hours": "annual_hours",
        }
        self._loading = True
        try:
            for input_key, field_key in field_map.items():
                if input_key not in inputs:
                    continue
                value = inputs[input_key]
                widget = self.fields[field_key]
                if isinstance(widget, QComboBox):
                    index = widget.findData(value)
                    if index < 0:
                        index = widget.findText(str(value))
                    if index >= 0:
                        widget.setCurrentIndex(index)
                elif isinstance(widget, QCheckBox):
                    widget.setChecked(bool(value))
                elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                    widget.setValue(float(0 if value is None else value))
                elif isinstance(widget, QLineEdit):
                    widget.setText(str(value))
            self.duty_table.setRowCount(0)
            for section in inputs.get("duty_cycle", []):
                self._add_duty_row(float(section["load_kva"]), float(section["duration_min"]))
            self.kt_factors.setPlainText(json.dumps(inputs.get("kt_factors", {}), indent=2))
        finally:
            self._loading = False
        # Rebuild the model list for the loaded chemistry, then restore the exact record.
        self._chemistry_changed()
        model_name = inputs.get("battery_model")
        if model_name:
            for index in range(self.fields["model"].count()):
                candidate = self.fields["model"].itemData(index)
                if candidate and candidate.model == model_name:
                    self.fields["model"].setCurrentIndex(index)
                    break
        # _update_model applies chemistry defaults; restore explicit project values afterwards.
        for key, field in (("end_voltage_per_cell", "end_v"), ("max_charge_voltage_per_cell", "max_charge"),
                           ("ambient_temp_c", "temp"), ("aging_factor", "aging"), ("design_margin", "margin"),
                           ("inverter_efficiency", "inv_eff"), ("ac_efficiency", "ac_eff"),
                           ("input_power_factor", "in_pf"), ("charger_current_a", "charger"),
                           ("recharge_downtime_h", "downtime"), ("annual_operating_hours", "annual_hours")):
            if inputs.get(key) is not None:
                self.fields[field].setValue(float(inputs[key]))
        self.fields["temp_override"].setChecked(inputs.get("temperature_factor_override") is not None)
        self.fields["peukert_override"].setChecked(inputs.get("peukert_override") is not None)
        self.fields["gas_override"].setChecked(inputs.get("gassing_current_ma_per_ah") is not None)
        if inputs.get("temperature_factor_override") is not None:
            self.fields["temp_factor"].setValue(float(inputs["temperature_factor_override"]))
        if inputs.get("peukert_override") is not None:
            self.fields["peukert"].setValue(float(inputs["peukert_override"]))
        if inputs.get("gassing_current_ma_per_ah") is not None:
            self.fields["gas_current"].setValue(float(inputs["gassing_current_ma_per_ah"]))
        preset_index = self.fields["in_v_preset"].findData(float(inputs.get("input_voltage", 0)))
        if preset_index >= 0:
            self.fields["in_v_preset"].setCurrentIndex(preset_index)
        self._update_model(); self._update_autonomy_preview(); self._update_validation()

    # -------------------------------------------------------------- validate
    def _validation_config(self) -> dict:
        try:
            raw = self.inputs()
        except Exception:
            return {}
        model = self._selected_model()
        raw.update({
            "battery_string_voltage": raw["series_blocks"] * (raw["custom_block_voltage"] or model.nominal_voltage) if raw["series_blocks"] else 0,
            "dc_window": [raw["dc_min_voltage"], raw["dc_max_voltage"]],
            "transformer_based": raw["topology"] == "transformer-based",
            "battery_capacity_ah": raw["custom_block_ah"] or model.rated_ah,
            "post_failure_load_pct": modules_needed(raw["load_kva"], raw["module_kva"], raw["redundancy"])["post_failure_load_pct"],
        })
        return raw

    def _update_validation(self) -> None:
        if not hasattr(self, "validation_label"):
            return
        errors, warnings = validate_configuration(self._validation_config())
        if errors:
            self.validation_label.setObjectName("Warning"); self.validation_label.setText("BLOCKING: " + " | ".join(errors))
        elif warnings:
            self.validation_label.setObjectName("Warning"); self.validation_label.setText("Review: " + " | ".join(warnings[:3]))
        else:
            self.validation_label.setObjectName("OK"); self.validation_label.setText("Basic validation passed. Calculate for full checks.")
        self.validation_label.style().unpolish(self.validation_label); self.validation_label.style().polish(self.validation_label)

    # -------------------------------------------------------------- calculate
    def calculate(self) -> None:
        self.results = None
        try:
            config = self._input_model()
            model = self._selected_model()
            results = calculate_sizing(config, model)
            self.results = results
            battery = results["battery"]
            autonomy = results["autonomy"]
            self.summary.setText(
                f"<b>{autonomy['label']}</b> backup | {battery['series_blocks']}s × {battery['parallel_strings']}p "
                f"({battery['total_blocks']} blocks) | {battery['installed_ah_per_string']:g} Ah/string | "
                f"{battery['sizing_method']}<br>Estimated 100% load runtime: {results['runtime']['minutes_by_load_percent']['100']:.1f} min"
            )
            lines = [
                "PRELIMINARY ENGINEERING SCREEN — NOT FOR INSTALLATION OR CERTIFICATION", "",
                f"Project: {config.project_name}", f"User autonomy: {autonomy['label']} ({autonomy['total_minutes']:g} minutes)",
                f"Load: {config.load_kva:g} kVA at PF {config.output_power_factor:g}",
                f"Power path: {config.input_phases}ph {config.input_voltage:g} V → {config.output_phases}ph {config.output_voltage:g} V",
                f"Topology: {config.topology}; IEC {config.iec_class}; {config.pulses}-pulse; {config.redundancy}", "",
                f"Battery: {model.display_name}", f"Configuration: {battery['series_blocks']} series × {battery['parallel_strings']} parallel = {battery['total_blocks']} blocks",
                f"String: {battery['string_voltage_v']:g} V nominal; {battery['installed_ah_per_string']:g} Ah installed",
                f"End-discharge: {battery['end_string_voltage_v']:g} V; max charge: {battery['max_charge_string_voltage_v']:g} V; DC window {battery['dc_window_v'][0]:g}–{battery['dc_window_v'][1]:g} V",
                f"Sizing method: {battery['sizing_method']}; minimum {results['battery_sizing']['required_ah']:.2f} Ah; margin {battery['capacity_margin_pct']:.1f}%", "",
                "Runtime estimates:",
            ]
            for load, minutes in results["runtime"]["minutes_by_load_percent"].items():
                lines.append(f"  {load}% load: {minutes:.1f} min")
            lines.extend(["", "Charger:", f"  Minimum {results['charger']['min_charger_current_a']:.1f} A; 1.2C/I estimate {results['charger']['recharge_time_h']:.1f} h",
                          f"  {results['charger']['estimate_warning']}", "", "Ventilation:",
                          f"  {results['ventilation']['airflow_m3h']:.2f} m³/h screening airflow; {results['ventilation']['basis']}", "", "Warnings:"])
            lines.extend(f"  • {warning}" for warning in results["warnings"])
            lines.extend(["", "Auditable calculations:"])
            for row in results["calculations"]:
                value = f"{row['value']:.3f}" if isinstance(row["value"], float) else str(row["value"])
                lines.append(f"  {row['item']}: {row['formula']} = {value} {row['unit']}")
            self.output.setPlainText("\n".join(lines))
            self._render_sld()
            self._render_curves()
            self._update_report_preview()
            self.statusBar().showMessage(f"Calculated — {battery['sizing_method']}; review {len(results['warnings'])} warning(s).")
        except Exception as exc:
            self.results = None
            self.output.setPlainText(f"Calculation blocked: {exc}\n\nCorrect the highlighted inputs and verify manufacturer DC limits, chemistry and autonomy.")
            self.summary.setText("Calculation blocked.")
            self.statusBar().showMessage("Calculation blocked.")
            self._update_report_preview()

    def _sld_config(self) -> dict:
        if not self.results:
            raise ValueError("Calculate first")
        inputs = self.results["inputs"]; battery = self.results["battery"]; red = self.results["redundancy"]
        return {
            **inputs, "dual_bus": red["buses"] == 2, "battery_string_voltage": battery["string_voltage_v"],
            "n_series": battery["series_blocks"], "n_parallel": battery["parallel_strings"],
            "battery_model": battery["selected"]["model"], "battery_capacity_kwh": battery["installed_ah_per_string"] * battery["string_voltage_v"] / 1000,
            "battery_fuse_a": max(1, round(inputs["load_kva"] * 1000 * inputs["output_power_factor"] / inputs["inverter_efficiency"] / battery["string_voltage_v"] * 1.25)),
            "autonomy_minutes": self.results["autonomy"]["total_minutes"], "total_modules": red["total_modules"],
            "normal_load_pct": red["normal_load_pct"], "post_failure_load_pct": red["post_failure_load_pct"],
            "thdi": self.results["ups"]["pulse"]["thdi_pct"],
        }

    def _render_sld(self) -> None:
        backend = ["auto", "uniwire", "graphviz", "builtin"][self.sld_backend.currentIndex()]
        self.sld_svg = generate_sld_svg(self._sld_config(), backend=backend)
        self.sld.load(self.sld_svg.encode("utf-8"))
        self.sld_renderer = "uniwire" if 'data-ups-sizer-renderer="uniwire"' in self.sld_svg else ("graphviz" if 'data-ups-sizer-renderer="graphviz"' in self.sld_svg else "builtin-svg")
        self.sld_status.setText(f"Renderer: {self.sld_renderer} | Conceptual only — not for wiring.")

    def regenerate_sld(self) -> None:
        if not self.results:
            QMessageBox.warning(self, "Calculate first", "A current calculation is required."); return
        try:
            self._render_sld()
        except Exception as exc:
            QMessageBox.warning(self, "SLD failed", str(exc))

    def _render_curves(self) -> None:
        r = self.results; b = r["battery"]; selected = b["selected"]
        figures = {
            "discharge": modeled_discharge_curve_figure(r["curves"]["discharge"], r["autonomy"]["total_minutes"], r["inputs"]["chemistry"]),
            "charge": modeled_charge_curve_figure(r["curves"]["charge"], r["inputs"]["chemistry"]),
            "efficiency": efficiency_curve_figure(r["inputs"]["topology"] == "transformer-based", r["inputs"]["industrial"]),
            "runtime": runtime_bar_figure(r["runtime"]["minutes_by_load_percent"]),
            "peukert": peukert_curve_figure(selected.get("capacity_c10_ah") or selected.get("capacity_c20_ah") or selected.get("capacity_c8_ah") or b["block_ah"], 10 if selected.get("capacity_c10_ah") else (20 if selected.get("capacity_c20_ah") else 8), b["peukert_exponent"]),
            "thdi": thdi_bar_figure(selected_pulses=r["inputs"]["pulses"]),
            "redundancy": redundancy_figure(r["redundancy"]),
        }
        self.curve_figures = figures
        for key, figure in figures.items():
            self.plots[key].set_figure(figure)

    def _update_report_preview(self) -> None:
        if not hasattr(self, "report_preview"):
            return
        if not self.results:
            self.report_preview.setPlainText("Calculate a configuration to populate the report preview.")
            return
        r = self.results
        text = [
            "UPS & BATTERY SIZING REPORT — PRELIMINARY", f"Project: {r['inputs']['project_name']}",
            f"Autonomy: {r['autonomy']['label']} ({r['autonomy']['total_minutes']:g} min)",
            f"Battery: {r['battery']['selected']['brand']} {r['battery']['selected']['model']}",
            f"Configuration: {r['battery']['series_blocks']}s × {r['battery']['parallel_strings']}p",
            f"Method: {r['battery']['sizing_method']}", "", "WARNINGS",
        ]
        text.extend(f"• {warning}" for warning in r["warnings"])
        text.extend(["", "BOM"])
        text.extend(f"• {row['qty']} × {row['item']} — {row['spec']}" for row in r["bom"])
        self.report_preview.setPlainText("\n".join(text))

    # -------------------------------------------------------------- project
    def save_project(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save UPS project", str(data_dir() / "project.upsproj"), "UPS project (*.upsproj)")
        if not path:
            return
        try:
            config = self._input_model()
            save_project(path, inputs=config, custom_models=self.custom_models, results=self.results,
                         sld_svg=self.sld_svg or None, metadata={"app_version": APP_VERSION, "saved_at": datetime.now(timezone.utc).isoformat()})
            self.statusBar().showMessage(f"Project saved: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open UPS project", str(data_dir()), "UPS project (*.upsproj)")
        if not path:
            return
        try:
            project = load_project(path)
            known = {m.model for m in self.custom_models}
            self.custom_models.extend(m for m in project["custom_models"] if m.model not in known)
            self._chemistry_changed()
            self._apply_inputs(project["inputs"].model_dump(mode="json"))
            self.results = None
            if project["diagrams"].get("sld_svg"):
                self.sld_svg = project["diagrams"]["sld_svg"]; self.sld.load(self.sld_svg.encode("utf-8"))
            self.output.setPlainText("Project loaded. Click Calculate to regenerate results and diagrams.")
            self.statusBar().showMessage(f"Project loaded: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    # -------------------------------------------------------------- exports
    def _project_dict(self) -> dict:
        return {"name": self.results["inputs"]["project_name"], "date": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
                "inputs": self.results["inputs"]}

    def export(self, fmt: str) -> None:
        if self.results is None:
            QMessageBox.warning(self, "Calculate first", "A current successful calculation is required."); return
        path, _ = QFileDialog.getSaveFileName(self, f"Export {fmt.upper()}", str(data_dir() / f"UPS_report.{fmt}"), f"{fmt.upper()} (*.{fmt})")
        if not path:
            return
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                if fmt == "pdf":
                    sld_png = Path(svg_to_png(self.sld_svg, tmp_path / "sld.png"))
                    curve_paths = []
                    for name, figure in self.curve_figures.items():
                        curve_path = tmp_path / f"{name}.png"; figure.savefig(curve_path, dpi=150, bbox_inches="tight"); curve_paths.append(curve_path)
                    build_pdf_report(path, self._project_dict(), self.results, sld_svg_path=sld_png, curve_pngs=curve_paths)
                elif fmt == "xlsx":
                    build_excel_report(path, self._project_dict(), self.results)
                elif fmt == "csv":
                    build_bom_csv(path, self.results["bom"])
                else:
                    raise ValueError(f"Unknown export format {fmt}")
            self.statusBar().showMessage(f"Exported: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def export_sld(self, fmt: str) -> None:
        if not self.sld_svg:
            QMessageBox.warning(self, "No diagram", "Calculate and render an SLD first."); return
        path, _ = QFileDialog.getSaveFileName(self, "Save SLD", str(data_dir() / f"SLD.{fmt}"), f"{fmt.upper()} (*.{fmt})")
        if not path:
            return
        try:
            if fmt == "svg":
                Path(path).write_text(self.sld_svg, encoding="utf-8")
            else:
                svg_to_png(self.sld_svg, path)
            self.statusBar().showMessage(f"SLD exported: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "SLD export failed", str(exc))

    def export_curves(self) -> None:
        if not self.curve_figures:
            QMessageBox.warning(self, "No curves", "Calculate first."); return
        directory = QFileDialog.getExistingDirectory(self, "Export curves to", str(data_dir()))
        if not directory:
            return
        try:
            for name, figure in self.curve_figures.items():
                figure.savefig(Path(directory) / f"{name}.png", dpi=150, bbox_inches="tight")
            self.statusBar().showMessage(f"Curves exported to {directory}")
        except Exception as exc:
            QMessageBox.warning(self, "Curve export failed", str(exc))

    # -------------------------------------------------------------- settings
    def toggle_theme(self) -> None:
        self._dark = not self._dark; self.settings.setValue("dark_theme", self._dark); self._apply_theme()

    def _apply_theme(self) -> None:
        qss = Path(__file__).parent / "resources" / ("dark.qss" if self._dark else "light.qss")
        self.setStyleSheet(qss.read_text(encoding="utf-8") if qss.exists() else "")

    def change_data_folder(self) -> None:
        current = self.settings.value("data_dir", str(data_dir()))
        folder = QFileDialog.getExistingDirectory(self, "Choose portable user-data folder", current)
        if folder:
            self.settings.setValue("data_dir", folder); os.environ["UPS_SIZER_DATA_DIR"] = folder
            QMessageBox.information(self, "Data folder", f"Future projects and custom catalogs will be stored in:\n{folder}")

    def create_shortcut(self) -> None:
        if sys.platform != "win32":
            QMessageBox.information(self, "Windows shortcut", "Shortcut creation is available in the Windows packaged application."); return
        default = Path.home() / "Desktop" / "UPSSizer.lnk"
        path, _ = QFileDialog.getSaveFileName(self, "Create Windows shortcut", str(default), "Windows shortcut (*.lnk)")
        if not path:
            return
        executable = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]).resolve()
        icon = executable if executable.suffix.lower() == ".exe" else Path(__file__).parent / "resources" / "app.ico"
        def quote(value: str) -> str:
            return "'" + str(value).replace("'", "''") + "'"
        script = (
            "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(" + quote(path) + ");"
            + "$s.TargetPath=" + quote(str(executable)) + ";"
            + "$s.WorkingDirectory=" + quote(str(executable.parent)) + ";"
            + "$s.IconLocation=" + quote(str(icon) + ",0") + ";$s.Description='UPS Sizer — engineering screening';$s.Save()"
        )
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True, text=True, timeout=30)
            QMessageBox.information(self, "Shortcut created", f"Shortcut saved to {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Shortcut failed", str(exc))
