"""Phylax PySide6 desktop workspace."""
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
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from ..core.battery import BatteryModel, filter_catalog, import_custom_catalog, load_catalog
from ..core.paths import data_dir
from ..core.project import load_project, save_project
from ..core.redundancy import modules_needed
from ..core.sizing import SizingError, SizingInput, calculate_sizing
from ..core.standards import END_VOLTAGE_PER_CELL, EQUALIZE_VOLTAGE_PER_CELL
from ..core.ups_sizing import GENERIC_FRAME_OUTPUT_PF, STANDARD_FRAME_KVA, UPSProduct, UPSRequirements, load_ups_catalog, size_ups
from ..diagrams.curves import (
    efficiency_curve_figure, harmonic_spectrum_figure, inrush_curve_figure,
    modeled_charge_curve_figure, modeled_discharge_curve_figure, peukert_curve_figure,
    redundancy_figure, runtime_bar_figure, thdi_bar_figure,
)
from ..diagrams.sld import generate_sld_svg, svg_to_png
from ..report.pdf_builder import build_bom_csv, build_excel_report, build_pdf_report
from ..validation.rules import validate_configuration
from .help_viewer import open_engineering_help
from .icons import icon as lucide_icon
from .theme.manager import ThemeManager
from .widgets.plot_canvas import PlotCanvas
from .widgets.plot_theme import apply_plot_theme
from .widgets.ps_button import PSButton
from .widgets.ps_inputs import PSCheckBox, PSComboBox, PSIntSpinBox, PSLineEdit, PSSpinBox
from .widgets.svg_theme import recolor_svg

APP_VERSION = "2.0.0"
CHEMISTRIES = ["VRLA/AGM", "GEL", "Li-ion (LiFePO4)", "Ni-Cd", "Flooded Lead-Acid"]


class WelcomeDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to Phylax")
        self.resize(620, 430)
        layout = QVBoxLayout(self)
        title = QLabel("UPS & Battery Sizing Desk")
        title.setObjectName("Title"); layout.addWidget(title)
        text = QLabel(
            "<b>Preliminary engineering screening — not for installation or certification.</b><br><br>"
            "1. Enter the protected load, backup autonomy and engineering requirements.<br>"
            "2. The application derives the UPS frame/module count; import source-identified UPS products for evidence-backed ranking.<br>"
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
        self.setWindowTitle(f"Phylax {APP_VERSION} — Engineering Screening")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "resources" / "app.ico")))
        self.resize(1380, 900)
        self.settings = QSettings("Phylax", "Phylax")
        self.models = load_catalog()
        self.custom_models: list[BatteryModel] = []
        self.ups_products: list[UPSProduct] = []
        self._legacy_preferred_module_kva: float | None = None
        ups_catalog = data_dir() / "ups_products.json"
        if ups_catalog.exists():
            try:
                self.ups_products = load_ups_catalog(ups_catalog)
            except Exception:
                self.ups_products = []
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
        # The shell embeds this window as a page. Let tab pages and scroll
        # areas absorb constrained viewports instead of propagating their
        # preferred dimensions into the shell's minimum window size.
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._refresh_catalog()
        self._chemistry_changed()
        self._update_model()
        self._apply_theme()
        ThemeManager.instance().theme_changed.connect(self._on_manager_theme_changed)
        self._update_validation()
        self.statusBar().showMessage("Ready — enter parameters and click Calculate.")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.calculate_button = QPushButton("Calculate")
        self.sld_status = QLabel("No diagram calculated yet.")
        root = QWidget(); self.setCentralWidget(root)
        outer = QVBoxLayout(root); outer.setContentsMargins(18, 14, 18, 12); outer.setSpacing(10)
        header = QHBoxLayout()
        heading = QLabel("UPS & Battery Sizing Desk"); heading.setObjectName("AppTitle")
        subtitle = QLabel("Requirements-led UPS selection • startup/inrush duty • evidence-backed battery screening")
        subtitle.setObjectName("AppSubtitle"); subtitle.setWordWrap(True)
        title_box = QVBoxLayout(); title_box.addWidget(heading); title_box.addWidget(subtitle)
        header.addLayout(title_box); header.addStretch()
        help_button = QPushButton("Engineering help"); help_button.setObjectName("ToolButton")
        help_button.setIcon(lucide_icon("help"))
        help_button.clicked.connect(self.open_help)
        self.theme_button = QPushButton("Theme"); self.theme_button.setObjectName("ToolButton")
        self.theme_button.setIcon(lucide_icon("moon" if not self._dark else "sun"))
        self.theme_button.clicked.connect(self.toggle_theme)
        header.addWidget(help_button); header.addWidget(self.theme_button)
        outer.addLayout(header)
        self.alert = QLabel("PRELIMINARY ENGINEERING SCREEN — verify manufacturer data, protection and local code before use.")
        self.alert.setObjectName("Warning"); self.alert.setWordWrap(True); outer.addWidget(self.alert)
        self.workspace_tabs = QTabWidget(); self.workspace_tabs.setObjectName("WorkspaceTabs")
        self.workspace_tabs.setUsesScrollButtons(True)
        self.workspace_tabs.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.workspace_tabs.setMinimumSize(0, 0)
        outer.addWidget(self.workspace_tabs, 1)
        self.workspace_tabs.addTab(self._build_design_tab(), "UPS sizing")
        self.workspace_tabs.addTab(self._build_catalog_tab(), "Battery catalog")
        self.workspace_tabs.addTab(self._build_ups_catalog_tab(), "UPS products")
        self.workspace_tabs.addTab(self._build_duty_tab(), "IEEE 485 duty cycle")
        self.workspace_tabs.currentChanged.connect(lambda *_: self._refresh_inrush_derived())
        self.workspace_tabs.addTab(self._build_inrush_tab(), "Inrush / startup")
        self.workspace_tabs.addTab(self._build_report_tab(), "Report & project")
        for index in range(self.workspace_tabs.count()):
            page = self.workspace_tabs.widget(index)
            page.setMinimumSize(0, 0)
            page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        buttons_host = QWidget()
        buttons_host.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        buttons = QHBoxLayout(buttons_host); buttons.setContentsMargins(0, 0, 0, 0); buttons.setSpacing(8)
        button_icons = {
            "Calculate": "calculate",
            "Save project": "save",
            "Open project": "load",
            "Export PDF": "export-pdf",
            "Export Excel": "export-excel",
            "Dark / light": "theme",
        }
        for label, callback in [
            ("Calculate", self.calculate), ("Save project", self.save_project), ("Open project", self.open_project),
            ("Export PDF", lambda: self.export("pdf")), ("Export Excel", lambda: self.export("xlsx")),
            ("Export BOM CSV", lambda: self.export("csv")), ("Dark / light", self.toggle_theme),
            ("Create shortcut", self.create_shortcut), ("Data folder", self.change_data_folder),
        ]:
            button = QPushButton(label); button.clicked.connect(callback)
            if label in button_icons:
                button.setIcon(lucide_icon(button_icons[label]))
            buttons.addWidget(button)
        button_strip = QScrollArea()
        button_strip.setObjectName("ActionButtonStrip")
        button_strip.setFrameShape(QScrollArea.NoFrame)
        button_strip.setWidgetResizable(False)
        button_strip.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        button_strip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        button_strip.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        button_strip.setMinimumHeight(44)
        button_strip.setWidget(buttons_host)
        outer.addWidget(button_strip)


    def _build_design_tab(self) -> QWidget:
        tab = QWidget(); layout = QHBoxLayout(tab); layout.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Horizontal); layout.addWidget(splitter)
        splitter.setMinimumSize(0, 0)
        splitter.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setMinimumWidth(300)
        scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        scroll.setFrameShape(QScrollArea.NoFrame)
        form_host = QWidget(); scroll.setWidget(form_host)
        outer_form = QVBoxLayout(form_host); outer_form.setContentsMargins(4, 4, 10, 4)
        input_tabs = QTabWidget(); input_tabs.setObjectName("InputTabs")
        input_tabs.setUsesScrollButtons(True)
        outer_form.addWidget(input_tabs)

        def form_page(title: str) -> QFormLayout:
            page = QWidget(); form = QFormLayout(page); form.setContentsMargins(14, 14, 14, 14); form.setSpacing(9)
            input_tabs.addTab(page, title); return form

        load_form = form_page("Load & backup")
        load_form.addRow(self._section("Project & protected load"))
        self._line(load_form, "project_name", "Project name", "Untitled UPS project", "Project identifier saved in .upsproj and reports.")
        self._number(load_form, "kva", "Protected load", 10, 0.1, 100000, " kVA", 2, "Total protected apparent load. The UPS size is derived; do not enter a desired UPS rating.")
        self._number(load_form, "pf", "Load power factor", 0.9, 0.01, 1, "", 3, "kW = kVA × power factor. Used for UPS kW capacity and battery energy.")
        self._number(load_form, "frequency_hz", "Output frequency", 50, 1, 400, " Hz", 1, "Nominal output frequency; confirm UPS and load compatibility.")
        load_form.addRow(self._section("Supply & output"))
        self._choice(load_form, "in_phase", "Input phase", [("1-phase (L-N)", 1), ("3-phase (3P+N)", 3)], 3, "Input supply phase arrangement.")
        self._choice(load_form, "in_v_preset", "Input voltage preset", [("120 V", 120), ("230 V", 230), ("400 V", 400), ("480 V", 480), ("Custom", 0)], 400, "Preset writes the numeric input voltage field.")
        self._number(load_form, "in_v", "Input voltage", 400, 1, 2000, " V", 1, "Nominal input line-to-line voltage for 3-phase; line-to-neutral for 1-phase.")
        self._choice(load_form, "out_phase", "Output phase", [("1-phase", 1), ("3-phase", 3)], 3, "Output phase arrangement; may differ from input if the UPS supports it.")
        self._number(load_form, "out_v", "Output voltage", 400, 1, 2000, " V", 1, "Nominal output line-to-line voltage for 3-phase; line-to-neutral for 1-phase.")
        load_form.addRow(self._section("Required backup time"))
        autonomy_row = QWidget(); autonomy_layout = QHBoxLayout(autonomy_row); autonomy_layout.setContentsMargins(0, 0, 0, 0)
        self.fields["hours"] = PSIntSpinBox(); self.fields["hours"].setRange(0, 1000); self.fields["hours"].setValue(0); self.fields["hours"].setSuffix(" h")
        self.fields["minutes"] = PSIntSpinBox(); self.fields["minutes"].setRange(0, 59); self.fields["minutes"].setValue(30); self.fields["minutes"].setSuffix(" min")
        autonomy_layout.addWidget(self.fields["hours"]); autonomy_layout.addWidget(self.fields["minutes"])
        load_form.addRow("Backup autonomy", autonomy_row)
        self.fields["hours"].setToolTip("Required backup hours. Combined with minutes for battery sizing, runtime and reports.")
        self.fields["minutes"].setToolTip("Additional minutes (0–59). Example: 2 h 30 min = 150 minutes.")
        self.autonomy_preview = QLabel("Autonomy: 0 h 30 min (30 minutes)"); self.autonomy_preview.setWordWrap(True); self.autonomy_preview.setObjectName("Muted"); load_form.addRow("", self.autonomy_preview)

        ups_form = form_page("UPS requirements")
        ups_form.addRow(self._section("Capacity & duty"))
        self._number(ups_form, "growth", "Growth margin", 0, 0, 500, " %", 1, "S_design = protected kVA × (1 + growth margin). Applies to UPS capacity, not battery autonomy demand.")
        self._number(ups_form, "peak_kva", "Peak load (0 = none)", 0, 0, 100000, " kVA", 2, "Short-duration apparent load in kVA. Use the Inrush / startup tab for aggregate startup current and startup PF.")
        self._number(ups_form, "peak_duration", "Peak duration", 60, 0.1, 86400, " s", 1, "Required duration of the peak load. Product selection requires an exact published overload point.")
        self._choice(ups_form, "redundancy", "Redundancy", ["N", "N+1", "N+2", "2N", "2(N+1)"], "N", "N+1/N+2 retain capacity after module failures; 2N/2(N+1) duplicate power paths.")
        self._choice(ups_form, "architecture", "Architecture", [("Auto", "auto"), ("Modular frame", "modular"), ("Monolithic", "monolithic")], "auto", "Auto prefers a single base module when a bundled mathematical frame can carry the design load.")
        self._choice(ups_form, "selection_priority", "Product ranking", [("Balanced", "balanced"), ("Efficiency", "efficiency"), ("Footprint", "footprint"), ("Acquisition cost", "cost")], "balanced", "Used only for eligible products with exact manufacturer evidence. Mathematical frame screens use the documented frame rule.")
        self._check(ups_form, "confirm_conditions", "Imported product conditions match the site", False, "Confirm only after checking manufacturer test conditions, operating mode, voltage, PF, temperature and configuration against the design.")
        ups_form.addRow(self._section("Power quality & topology"))
        self._choice(ups_form, "iec_class", "Required IEC 62040-3 class", ["VFI", "VI", "VFD"], "VFI", "VFI = voltage/frequency independent; VI = voltage independent; VFD = voltage/frequency dependent. Manufacturer declaration governs.")
        self._choice(ups_form, "dynamic_class", "Dynamic class", [("Not specified", None), ("Class 1 (most stringent)", "1"), ("Class 2", "2"), ("Class 3", "3")], None, "IEC 62040-3 dynamic performance class. This is not inferred from topology.")
        self._choice(ups_form, "topology_preference", "Topology preference", [("Auto — derive from requirements", "auto"), ("Transformerless", "transformerless"), ("Transformer-based", "transformer-based"), ("Line-interactive", "line-interactive"), ("Offline", "offline")], "auto", "A preference is not an IEC classification. Product claims require manufacturer evidence.")
        self._check(ups_form, "requires_isolation", "Galvanic isolation required", False, "Transformer-based topology is screened when isolation is required; verify the actual product construction.")
        self._check(ups_form, "industrial", "Industrial environment", False, "Dirty supply, inductive/non-linear loads and isolation may favor transformer-based topology.")
        self._choice(ups_form, "load_type", "Load character", [("IT / clean", "it"), ("Mixed", "mixed"), ("High-inductive industrial", "inductive")], "it", "Used for topology screening; does not prove load compatibility.")
        self._choice(ups_form, "pulses_preference", "Rectifier pulse preference", [("Auto / evidence required", "auto"), ("6-pulse", "6"), ("12-pulse", "12"), ("18-pulse", "18")], "auto", "Pulse count alone does not establish THDi or IEEE 519 compliance.")
        ups_form.addRow(self._section("Efficiency, harmonics & environment"))
        self._number(ups_form, "min_eff", "Minimum efficiency", 0, 0, 99.9, " %", 1, "Compared only with an exact manufacturer operating point at calculated normal loading.")
        self._number(ups_form, "max_thdi", "Maximum input THDi", 100, 0.1, 100, " %", 1, "UPS terminal screen limit. IEEE 519 applies TDD and individual harmonic limits at the PCC, not this terminal THDi value.")
        self._number(ups_form, "frame_pf", "Frame output PF", 0.9, 0.5, 1, "", 2, "Generic frame kW rating = frame kVA × this PF. Use the manufacturer nameplate PF when known; older three-phase units are often 0.8, modern IT units often unity.")
        self._check(ups_form, "pf_leading", "Leading PF load", False, "Declare when the load is capacitive/leading; leading-PF capability and any capacitive derating must come from the manufacturer.")
        self._number(ups_form, "max_ambient", "Maximum UPS ambient", 40, -50, 80, " °C", 1, "Frame screen applies a generic 1.5%/°C derate above 40 °C; products must be rated for the site ambient or supported by manufacturer derating data.")
        self._number(ups_form, "altitude", "Site altitude", 0, 0, 10000, " m", 0, "Frame screen applies a generic 1%/100 m derate above 1000 m; products must be rated for the site altitude or supported by manufacturer derating data.")
        self._number(ups_form, "pcc_voltage", "PCC voltage (0 = N/A)", 0, 0, 200000, " V", 0, "IEEE 519-2022 Table 2 screen is implemented from 120 V through 69 kV.")
        self._number(ups_form, "pcc_sc", "PCC short-circuit current (0 = N/A)", 0, 0, 10000000, " A", 0, "Isc at the point of common coupling.")
        self._number(ups_form, "pcc_demand", "PCC maximum demand current (0 = N/A)", 0, 0, 10000000, " A", 1, "IL used for Isc/IL and TDD. Supply all three PCC fields together.")

        battery_form = form_page("Battery")
        battery_form.addRow(self._section("Battery selection & sizing"))
        self._choice(battery_form, "chemistry", "Chemistry", CHEMISTRIES, "VRLA/AGM", "DOD limits: VRLA/GEL 80%, LiFePO4 90%, flooded 75%, Ni-Cd 80% screening default.")
        self._choice(battery_form, "model", "Catalog model", [], None, "Embedded source-linked records. Use the Battery catalog tab to filter or import custom models.")
        self.battery_info = QLabel(); self.battery_info.setWordWrap(True); self.battery_info.setObjectName("Muted"); battery_form.addRow("Datasheet", self.battery_info)
        self._choice(battery_form, "sizing_method", "Sizing method", [
            ("Auto — best available", "auto"), ("Manufacturer constant power", "manufacturer-power"),
            ("Energy + Peukert", "energy-peukert"), ("Linear energy cross-check", "energy-linear"),
            ("IEEE 485 duty cycle", "ieee485-duty-cycle"),
        ], "auto", "Auto uses manufacturer power data when the runtime is bracketed; otherwise it falls back to energy/Peukert with a warning.")
        self._integer(battery_form, "series_blocks", "Series blocks (0 = auto)", 0, 0, 1000, " blocks")
        self._number(battery_form, "custom_block_voltage", "Custom block voltage (0 = catalog)", 0, 0, 2000, " V", 2, "Override only when importing or designing a custom pack; verify chemistry and BMS compatibility.")
        self._number(battery_form, "custom_block_ah", "Custom block Ah (0 = catalog)", 0, 0, 100000, " Ah", 2, "Override only with verified manufacturer data.")
        self._number(battery_form, "custom_capacity_rating_hours", "Custom Ah rating duration (0 = unknown)", 0, 0, 1000, " h", 1, "Required to show a capacity-rate current reference for custom Ah; enter the manufacturer test duration, not desired autonomy.")
        self._number(battery_form, "inv_eff", "Inverter efficiency", 0.92, 0.01, 1, "", 3, "Battery DC power = output active power / inverter efficiency.")
        self._number(battery_form, "end_v", "End voltage per cell", 1.67, 0.1, 10, " V/cell", 3, "Manufacturer UPS cutoff; must keep string voltage above inverter DC minimum.")
        self._number(battery_form, "max_charge", "Maximum charge voltage/cell", 2.35, 0.1, 10, " V/cell", 3, "Must keep string voltage below inverter DC maximum. No equalize charge for GEL/Li-ion unless manufacturer permits.")
        self._check(battery_form, "dc_auto", "Auto DC window for phase/voltage", True, "Sets a preliminary DC window when input phase changes; always replace with manufacturer limits.")
        self._number(battery_form, "dc_min", "Inverter minimum DC", 300, 1, 2000, " V", 1, "Minimum permitted DC bus voltage from UPS manufacturer.")
        self._number(battery_form, "dc_max", "Inverter maximum DC", 600, 1, 3000, " V", 1, "Maximum permitted DC bus voltage from UPS manufacturer.")
        self._number(battery_form, "aging", "Aging factor", 1.25, 1, 3, "", 3, "IEEE 485 lead-acid end-of-life allowance is commonly 1.25; use chemistry/manufacturer data.")
        self._number(battery_form, "margin", "Battery design margin", 1.10, 1, 3, "", 3, "Additional battery capacity uncertainty multiplier; 1.10 = 10%. Separate from UPS growth margin.")
        self._number(battery_form, "temp", "Minimum battery ambient", 25, -50, 80, " °C", 1, "Lowest expected battery temperature; capacity falls in cold conditions.")
        self._check(battery_form, "temp_override", "Override temperature factor", False, "Use only a manufacturer-approved chemistry-specific factor.")
        self._number(battery_form, "temp_factor", "Temperature factor", 1.0, 0.1, 10, "", 3, "Required-Ah multiplier: values ≥1 multiply required capacity; a manufacturer remaining-capacity fraction below 1 (for example 0.8) is converted to its reciprocal (1.25). Verify the factor definition in the datasheet.")
        self._check(battery_form, "peukert_override", "Override Peukert exponent", False, "Peukert is a constant-current approximation, not a UPS runtime guarantee.")
        self._number(battery_form, "peukert", "Peukert exponent", 1.15, 1, 2, "", 3, "Lead-acid commonly 1.1–1.3; LiFePO4 near 1.0–1.05. Verify selected product.")

        service_form = form_page("Site & energy")
        service_form.addRow(self._section("Charger, room & annual energy"))
        self._number(service_form, "charger", "Charger current", 20, 0.1, 100000, " A", 1, "Total available DC charger current after simultaneous DC loads.")
        self._number(service_form, "downtime", "Available recharge time", 24, 0.1, 1000, " h", 1, "Required time to restore backup after an outage.")
        self._number(service_form, "room_volume", "Battery room volume (0 = N/A)", 0, 0, 100000, " m³", 1, "Optional; used to report air changes per hour, not to certify ventilation.")
        self._check(service_form, "gas_override", "Override gassing current", False, "Manufacturer gas-producing current in mA per Ah; otherwise chemistry screening defaults are used.")
        self._number(service_form, "gas_current", "Gassing current", 8, 0, 1000, " mA/Ah", 2, "IEC 62485-2 screening input for boost/equalize charging.")
        self._number(service_form, "annual_hours", "Annual operating hours", 8760, 1, 8784, " h/year", 0, "Used for illustrative annual energy-loss estimate.")
        self._number(service_form, "ac_eff", "AC efficiency estimate", 0.95, 0.01, 1, "", 3, "Fallback normal-mode efficiency for current/loss calculations. Exact product data overrides it when available.")
        self._number(service_form, "in_pf", "Input power factor estimate", 0.95, 0.01, 1, "", 3, "Fallback input PF for current estimate; exact product data is shown in UPS candidates when available.")
        service_form.addRow(self._section("Selection status"))
        self.ups_preview = QLabel("Enter load and requirements to derive a UPS frame screen."); self.ups_preview.setWordWrap(True); self.ups_preview.setObjectName("Card"); service_form.addRow("", self.ups_preview)
        splitter.addWidget(scroll)

        right = QTabWidget(); right.setObjectName("ResultTabs")
        right.setUsesScrollButtons(True)
        right.setMinimumSize(0, 0)
        right.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0); splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, False); splitter.setCollapsible(1, False)
        splitter.setSizes([470, 760])
        overview_tab = QWidget(); overview_layout = QVBoxLayout(overview_tab); overview_layout.setContentsMargins(16, 16, 16, 16); overview_layout.setSpacing(10)
        self.ups_summary = QLabel("No UPS selection yet."); self.ups_summary.setWordWrap(True); self.ups_summary.setObjectName("Card")
        self.summary = QLabel("No battery calculation yet."); self.summary.setWordWrap(True); self.summary.setObjectName("Card")
        self.validation_label = QLabel(); self.validation_label.setWordWrap(True); self.validation_label.setObjectName("OK")
        overview_layout.addWidget(self.ups_summary); overview_layout.addWidget(self.summary); overview_layout.addWidget(self.validation_label)
        self.calculate_button = PSButton("Calculate UPS & battery", variant="primary", icon_name="calculate"); self.calculate_button.setObjectName("PrimaryButton")
        overview_layout.addWidget(self.calculate_button)
        overview_layout.addStretch(); right.addTab(overview_tab, "Overview")

        candidates_tab = QWidget(); candidates_layout = QVBoxLayout(candidates_tab); candidates_layout.setContentsMargins(12, 12, 12, 12)
        candidates_note = QLabel("Product-backed ranking appears only after importing source-identified UPS records. Rejected candidates include explicit reasons; no manufacturer values are fabricated.")
        candidates_note.setWordWrap(True); candidates_note.setObjectName("Muted"); candidates_layout.addWidget(candidates_note)
        self.ups_candidates = QTableWidget(0, 7); self.ups_candidates.setHorizontalHeaderLabels(["Rank", "Manufacturer / model", "Modules", "Load %", "Efficiency %", "THDi %", "Eligibility / reason"])
        self.ups_candidates.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.ups_candidates.setSelectionBehavior(QTableWidget.SelectRows)
        candidates_layout.addWidget(self.ups_candidates); right.addTab(candidates_tab, "UPS candidates")

        results_tab = QWidget(); results_layout = QVBoxLayout(results_tab); results_layout.setContentsMargins(12, 12, 12, 12)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); results_layout.addWidget(self.output); right.addTab(results_tab, "Calculation detail")

        sld_tab = QWidget(); sld_layout = QVBoxLayout(sld_tab); sld_layout.setContentsMargins(12, 12, 12, 12)
        sld_controls = QHBoxLayout(); sld_layout.addLayout(sld_controls)
        self.sld_backend = PSComboBox(); self.sld_backend.addItems(["Auto (uniwire → Graphviz → built-in)", "uniwire", "Graphviz", "Built-in SVG"])
        sld_controls.addWidget(self.sld_backend)
        for label, callback in [("Regenerate SLD", self.regenerate_sld), ("Save SVG", lambda: self.export_sld("svg")), ("Save PNG", lambda: self.export_sld("png"))]:
            button = QPushButton(label); button.clicked.connect(callback); sld_controls.addWidget(button)
        self.sld = QSvgWidget(); sld_layout.addWidget(self.sld); sld_layout.addWidget(self.sld_status); right.addTab(sld_tab, "Single-line diagram")

        curves_tab = QWidget(); curves_layout = QVBoxLayout(curves_tab); curves_layout.setContentsMargins(12, 12, 12, 12)
        curve_controls = QHBoxLayout(); curves_layout.addLayout(curve_controls)
        export_curves = QPushButton("Export all curves PNG"); export_curves.clicked.connect(self.export_curves); curve_controls.addWidget(export_curves)
        self.curve_tabs = QTabWidget(); curves_layout.addWidget(self.curve_tabs)
        self.plots: dict[str, PlotCanvas] = {}
        for key, label in [("discharge", "Discharge"), ("charge", "Charge"), ("efficiency", "Efficiency"),
                           ("runtime", "Runtime vs load"), ("peukert", "Peukert"), ("thdi", "THDi / harmonics"),
                           ("redundancy", "Redundancy"), ("inrush", "Inrush / startup")]:
            canvas = PlotCanvas(); self.plots[key] = canvas; self.curve_tabs.addTab(canvas, label)
        right.addTab(curves_tab, "Curves")

        self.calculate_button.clicked.connect(self.calculate)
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
        self._update_autonomy_preview(); self._update_ups_preview()
        return tab

    def _build_catalog_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab)
        title = QLabel("Embedded battery catalog"); title.setObjectName("Title"); layout.addWidget(title)
        note = QLabel("50 source-linked records across CSB, GS Yuasa, EnerSys, Panasonic and clearly marked engineering templates. Missing datasheet fields remain blank; verify current manufacturer revisions.")
        note.setWordWrap(True); layout.addWidget(note)
        filters = QHBoxLayout(); layout.addLayout(filters)
        self.catalog_brand = PSComboBox(); self.catalog_brand.addItems(["All"]); filters.addWidget(self.catalog_brand)
        self.catalog_chemistry = PSComboBox(); self.catalog_chemistry.addItems(["All"] + CHEMISTRIES); filters.addWidget(self.catalog_chemistry)
        self.catalog_voltage = PSComboBox(); self.catalog_voltage.addItems(["All", "2 V", "6 V", "12 V", "51.2 V"]); filters.addWidget(self.catalog_voltage)
        self.catalog_min_ah = PSSpinBox(); self.catalog_min_ah.setRange(0, 100000); self.catalog_min_ah.setSuffix(" Ah"); filters.addWidget(self.catalog_min_ah)
        self.catalog_max_ah = PSSpinBox(); self.catalog_max_ah.setRange(0, 100000); self.catalog_max_ah.setValue(100000); self.catalog_max_ah.setSuffix(" Ah"); filters.addWidget(self.catalog_max_ah)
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

    def _build_ups_catalog_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(18, 18, 18, 18)
        title = QLabel("Evidence-backed UPS products"); title.setObjectName("Title"); layout.addWidget(title)
        note = QLabel(
            "No UPS product performance is bundled or invented. Import a JSON catalog containing source-identified manufacturer records. "
            "Only exact operating and overload points are used; missing evidence makes a product ineligible rather than assumed."
        )
        note.setWordWrap(True); note.setObjectName("Muted"); layout.addWidget(note)
        controls = QHBoxLayout()
        import_button = QPushButton("Import UPS product JSON"); import_button.clicked.connect(self.import_ups_catalog); controls.addWidget(import_button)
        clear_button = QPushButton("Clear imported products"); clear_button.clicked.connect(self.clear_ups_catalog); controls.addWidget(clear_button)
        controls.addStretch(); layout.addLayout(controls)
        self.ups_catalog_status = QLabel("No UPS products imported — calculations return a mathematical frame screen.")
        self.ups_catalog_status.setWordWrap(True); self.ups_catalog_status.setObjectName("Card"); layout.addWidget(self.ups_catalog_status)
        self.ups_catalog_table = QTableWidget(0, 8)
        self.ups_catalog_table.setHorizontalHeaderLabels(["Manufacturer", "Model", "kVA / kW", "IEC class", "Topology", "Pulses", "Ambient / altitude", "Evidence"])
        self.ups_catalog_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.ups_catalog_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.ups_catalog_table.doubleClicked.connect(self._show_ups_product_details)
        layout.addWidget(self.ups_catalog_table)
        self.ups_catalog_details = QPlainTextEdit(); self.ups_catalog_details.setReadOnly(True); self.ups_catalog_details.setMaximumHeight(190); layout.addWidget(self.ups_catalog_details)
        self._refresh_ups_catalog()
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

    def _build_inrush_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab)
        title = QLabel("Load inrush and startup duty"); title.setObjectName("Title"); layout.addWidget(title)
        note = QLabel(
            "Enter each worst-case simultaneous startup event. Aggregate current is the total UPS-output line current "
            "during the event, including starting and already-running load; for three-phase systems use line current. "
            "The application derives kVA/kW, checks UPS overload evidence, battery DC current/C-rate, startup energy and "
            "an approximate internal-resistance voltage sag. Unknown manufacturer capability remains unknown."
        )
        note.setWordWrap(True); layout.addWidget(note)
        controls = QHBoxLayout(); layout.addLayout(controls)
        for label, callback in [("Add startup event", lambda: self._add_inrush_row()),
                                ("Remove selected", self._remove_inrush_row),
                                ("Add motor example", lambda: self._add_inrush_row("Motor group", 180, 0.2, 0.25))]:
            button = QPushButton(label); button.clicked.connect(callback); controls.addWidget(button)
        self.inrush_table = QTableWidget(0, 6)
        self.inrush_table.setHorizontalHeaderLabels([
            "Event", "Aggregate current (A/phase)", "Duration (s)", "Startup PF", "Derived kVA", "Derived kW",
        ])
        self.inrush_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.inrush_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.inrush_table.itemChanged.connect(self._inrush_item_changed)
        layout.addWidget(self.inrush_table)
        self.inrush_preview = QLabel("No inrush events entered. Continuous and entered peak duty are still screened.")
        self.inrush_preview.setWordWrap(True); self.inrush_preview.setObjectName("Card"); layout.addWidget(self.inrush_preview)
        layout.addWidget(QLabel(
            "Short inrush usually changes UPS overload and battery high-rate/voltage-sag checks, not autonomy Ah. "
            "Long startup energy can govern capacity; use the IEEE 485 duty-cycle tab for time-sequenced autonomy profiles."
        ))
        return tab

    def _add_inrush_row(self, name: str = "", current_a: float = 0.0,
                        duration_s: float = 1.0, power_factor: float = 0.2) -> None:
        row = self.inrush_table.rowCount(); self.inrush_table.insertRow(row)
        blocked = self.inrush_table.blockSignals(True)
        values = [name or f"Startup {row + 1}", f"{current_a:g}", f"{duration_s:g}", f"{power_factor:g}", "", ""]
        for column, value in enumerate(values):
            self.inrush_table.setItem(row, column, QTableWidgetItem(value))
        self.inrush_table.blockSignals(blocked)
        self._refresh_inrush_derived()
        self._on_field_changed()
        if not self._loading:
            self._update_validation()
            self._update_ups_preview()
            self._update_report_preview()

    def _remove_inrush_row(self) -> None:
        rows = {index.row() for index in self.inrush_table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.inrush_table.removeRow(row)
        self._refresh_inrush_derived()
        self._on_field_changed()

    def _inrush_item_changed(self, *_: Any) -> None:
        if self._loading:
            return
        self._refresh_inrush_derived()
        self._on_field_changed()

    def _inrush_events(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for row in range(self.inrush_table.rowCount()):
            name = self.inrush_table.item(row, 0).text().strip() if self.inrush_table.item(row, 0) else ""
            current_text = self.inrush_table.item(row, 1).text().strip() if self.inrush_table.item(row, 1) else ""
            duration_text = self.inrush_table.item(row, 2).text().strip() if self.inrush_table.item(row, 2) else ""
            pf_text = self.inrush_table.item(row, 3).text().strip() if self.inrush_table.item(row, 3) else ""
            if not any((name, current_text, duration_text, pf_text)):
                continue
            try:
                events.append({
                    "name": name or f"Startup {row + 1}",
                    "aggregate_current_a": float(current_text),
                    "duration_s": float(duration_text),
                    "power_factor": float(pf_text),
                })
            except ValueError as exc:
                raise ValueError(f"Invalid inrush value in row {row + 1}") from exc
        return events

    def _refresh_inrush_derived(self) -> None:
        if not hasattr(self, "inrush_table"):
            return
        blocked = self.inrush_table.blockSignals(True)
        try:
            phase_factor = 3 ** 0.5 if self.fields["out_phase"].currentData() == 3 else 1.0
            voltage = self.fields["out_v"].value()
            maximum = 0.0
            for row in range(self.inrush_table.rowCount()):
                try:
                    current_item = self.inrush_table.item(row, 1)
                    pf_item = self.inrush_table.item(row, 3)
                    if current_item is None or pf_item is None:
                        raise ValueError("Incomplete inrush row")
                    current_a = float(current_item.text())
                    pf = float(pf_item.text())
                    kva = phase_factor * voltage * current_a / 1000.0
                    kw = kva * pf
                    maximum = max(maximum, kva)
                    self.inrush_table.setItem(row, 4, QTableWidgetItem(f"{kva:.3f}"))
                    self.inrush_table.setItem(row, 5, QTableWidgetItem(f"{kw:.3f}"))
                except (TypeError, ValueError):
                    self.inrush_table.setItem(row, 4, QTableWidgetItem("—"))
                    self.inrush_table.setItem(row, 5, QTableWidgetItem("—"))
            count = self.inrush_table.rowCount()
            self.inrush_preview.setText(
                f"{count} startup event(s) • maximum derived apparent load {maximum:.3f} kVA. "
                "Calculate for UPS overload and battery high-rate screens."
            )
        finally:
            self.inrush_table.blockSignals(blocked)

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
        widget = PSSpinBox(); widget.setDecimals(decimals); widget.setRange(lo, hi); widget.setValue(value); widget.setSuffix(suffix); widget.setToolTip(tip or label)
        self.fields[key] = widget; form.addRow(label, widget); return widget

    def _integer(self, form: QFormLayout, key: str, label: str, value: int, lo: int, hi: int, suffix: str, tip: str = "") -> QSpinBox:
        widget = PSIntSpinBox(); widget.setRange(lo, hi); widget.setValue(value); widget.setSuffix(suffix); widget.setToolTip(tip or label)
        self.fields[key] = widget; form.addRow(label, widget); return widget

    def _line(self, form: QFormLayout, key: str, label: str, value: str, tip: str = "") -> QLineEdit:
        widget = PSLineEdit(value); widget.setToolTip(tip or label); self.fields[key] = widget; form.addRow(label, widget); return widget

    def _choice(self, form: QFormLayout, key: str, label: str, choices: list, default: Any = None, tip: str = "") -> QComboBox:
        widget = PSComboBox(); widget.setToolTip(tip or label)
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
        widget = PSCheckBox(label); widget.setChecked(checked); widget.setToolTip(tip or label)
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
        self._refresh_inrush_derived()
        self._update_ups_preview()
        self._update_report_preview()

    def _update_autonomy_preview(self, *_: Any) -> None:
        if "hours" not in self.fields:
            return
        total = self.fields["hours"].value() * 60 + self.fields["minutes"].value()
        self.autonomy_preview.setText(f"Autonomy: {self.fields['hours'].value()} h {self.fields['minutes'].value():02d} min ({total} minutes)")

    def _update_ups_preview(self, *_: Any) -> None:
        if not hasattr(self, "ups_preview"):
            return
        try:
            selection = size_ups(self.ups_requirements(), self.ups_products)
            selected = selection["selected"]
            status = "Product-backed candidate" if selection["product_backed"] else "Mathematical frame screen"
            preview_screen = selection["screen"]
            preview_derate = preview_screen.get("site_derating", {}).get("combined_factor", 1.0)
            preview_kw = selected.get("normal_load_kw_pct")
            if preview_kw is None and selected.get("module_kw") and selected.get("total_modules"):
                preview_kw = selection["demand"]["design_load_kw"] / (selected["total_modules"] * selected["module_kw"]) * 100.0
            preview_kw_text = "—" if preview_kw is None else f"{preview_kw:.1f}"
            self.ups_preview.setText(
                f"<b>{status}</b><br>{selected['total_modules']} × {selected['module_kva']:g} kVA "
                f"({selected['installed_kva']:g} kVA installed) • {self.fields['redundancy'].currentText()}{preview_screen_note}<br>"
                f"Design load {selection['demand']['design_load_kva']:.2f} kVA / {selection['demand']['design_load_kw']:.2f} kW • "
                f"nameplate loading {selected['normal_load_pct']:.1f}% kVA / "
                f"{preview_screen.get('normal_load_kw_pct', 0.0):.1f}% kW • generic site-derated frame loading "
                f"{preview_screen.get('normal_load_site_pct', 0.0):.1f}% kVA / "
                f"{preview_screen.get('normal_load_site_kw_pct', 0.0):.1f}% kW<br>"
                f"Governing transient {selection['demand']['governing_transient_kva']:.2f} kVA for "
                f"{selection['demand']['governing_transient_duration_s']:g} s ({selection['demand']['governing_transient_name']})"
            )
        except Exception as exc:
            self.ups_preview.setText(f"<b>UPS requirements need attention</b><br>{exc}")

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

    def import_ups_catalog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import UPS product catalog", "", "UPS product catalog (*.json)")
        if not path:
            return
        try:
            imported = load_ups_catalog(path)
            if not imported:
                raise ValueError("No UPS products found")
            self.ups_products = imported
            target = data_dir() / "ups_products.json"
            target.write_text(json.dumps({"products": [row.model_dump(mode="json") for row in imported]}, indent=2, ensure_ascii=False), encoding="utf-8")
            self._refresh_ups_catalog(); self._on_field_changed()
            QMessageBox.information(self, "UPS catalog imported", f"Imported {len(imported)} source-identified product record(s).")
        except Exception as exc:
            QMessageBox.warning(self, "UPS catalog import failed", str(exc))

    def clear_ups_catalog(self) -> None:
        self.ups_products = []; self._refresh_ups_catalog(); self._on_field_changed()
        target = data_dir() / "ups_products.json"
        if target.exists():
            target.unlink()

    def _refresh_ups_catalog(self) -> None:
        if not hasattr(self, "ups_catalog_table"):
            return
        self.ups_catalog_table.setRowCount(0)
        for product in self.ups_products:
            row = self.ups_catalog_table.rowCount(); self.ups_catalog_table.insertRow(row)
            values = [product.manufacturer, product.model, f"{product.rating_kva:g} / {product.rating_kw:g}",
                      f"{product.iec_class}-{product.iec_dynamic_class}", product.topology, str(product.pulses),
                      f"{product.max_ambient_c:g} C / {product.max_altitude_m:g} m", product.evidence]
            for column, value in enumerate(values):
                self.ups_catalog_table.setItem(row, column, QTableWidgetItem(value))
        count = len(self.ups_products)
        self.ups_catalog_status.setText(f"{count} source-identified UPS product record(s) imported." if count else "No UPS products imported — calculations return a mathematical frame screen.")
        self.ups_catalog_details.setPlainText(
            "Select a row to inspect its exact manufacturer operating and overload points." if count else
            "Expected JSON: an object with a 'products' list. Each product requires manufacturer, model, evidence, conditions, IEC class, topology, ratings, site limits, and exact operating_points. See docs/ups-product-catalog.md."
        )

    def _show_ups_product_details(self, index: Any) -> None:
        row = index.row() if hasattr(index, "row") else int(index)
        if 0 <= row < len(self.ups_products):
            self.ups_catalog_details.setPlainText(json.dumps(self.ups_products[row].model_dump(mode="json"), indent=2, ensure_ascii=False))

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
    def ups_requirements(self) -> UPSRequirements:
        peak_kva = self.fields["peak_kva"].value()
        pcc_voltage = self.fields["pcc_voltage"].value()
        pcc_sc = self.fields["pcc_sc"].value()
        pcc_demand = self.fields["pcc_demand"].value()
        values = dict(
            project_name=self.fields["project_name"].text().strip() or "Untitled UPS project",
            load_kva=self.fields["kva"].value(), output_power_factor=self.fields["pf"].value(),
            autonomy_hours=self.fields["hours"].value(), autonomy_minutes=self.fields["minutes"].value(),
            growth_margin_pct=self.fields["growth"].value(),
            peak_kva=peak_kva or None, peak_duration_s=self.fields["peak_duration"].value() if peak_kva else None,
            inrush_events=self._inrush_events(),
            redundancy=self.fields["redundancy"].currentText(),
            required_iec_class=self.fields["iec_class"].currentText(),
            required_dynamic_class=self.fields["dynamic_class"].currentData(),
            topology_preference=self.fields["topology_preference"].currentData(),
            requires_isolation=self.fields["requires_isolation"].isChecked(),
            input_phases=int(self.fields["in_phase"].currentData()), output_phases=int(self.fields["out_phase"].currentData()),
            input_voltage=self.fields["in_v"].value(), output_voltage=self.fields["out_v"].value(),
            frequency_hz=self.fields["frequency_hz"].value(), industrial=self.fields["industrial"].isChecked(),
            load_type=self.fields["load_type"].currentData(), pulses_preference=self.fields["pulses_preference"].currentData(),
            min_efficiency_pct=self.fields["min_eff"].value(), max_input_thdi_pct=self.fields["max_thdi"].value(),
            frame_output_pf=self.fields["frame_pf"].value(), load_pf_leading=self.fields["pf_leading"].isChecked(),
            max_ambient_c=self.fields["max_ambient"].value(), altitude_m=self.fields["altitude"].value(),
            pcc_voltage_v=pcc_voltage or None, pcc_short_circuit_current_a=pcc_sc or None,
            pcc_max_demand_current_a=pcc_demand or None,
            selection_priority=self.fields["selection_priority"].currentData(),
            confirm_product_conditions=self.fields["confirm_conditions"].isChecked(),
            architecture_preference=self.fields["architecture"].currentData(),
            dc_min_voltage=self.fields["dc_min"].value(), dc_max_voltage=self.fields["dc_max"].value(),
        )
        if self._legacy_preferred_module_kva is not None:
            values["preferred_module_kva"] = self._legacy_preferred_module_kva
            values["available_frames"] = sorted(set(STANDARD_FRAME_KVA) | {self._legacy_preferred_module_kva})
        return UPSRequirements(**values)

    def inputs(self) -> dict[str, Any]:
        model = self._selected_model()
        if model is None:
            raise ValueError("Select a battery model")
        requirements = self.ups_requirements()
        selection = size_ups(requirements, self.ups_products)
        selected = selection["selected"]
        try:
            kt = json.loads(self.kt_factors.toPlainText() or "{}")
            if not isinstance(kt, dict):
                raise ValueError("Kt factors must be a JSON object")
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid Kt-factor JSON: {exc}") from exc
        return {
            "project_name": requirements.project_name,
            "load_kva": requirements.load_kva, "output_power_factor": requirements.output_power_factor,
            "input_phases": requirements.input_phases, "output_phases": requirements.output_phases,
            "input_voltage": requirements.input_voltage, "output_voltage": requirements.output_voltage,
            "frequency_hz": requirements.frequency_hz, "industrial": requirements.industrial,
            "load_type": requirements.load_type,
            "topology": selected.get("topology", selection["suggested_topology"]),
            "iec_class": selected.get("iec_class", requirements.required_iec_class),
            "pulses": int(selected.get("pulses", selection["suggested_pulses"])),
            "redundancy": requirements.redundancy, "module_kva": float(selected["module_kva"]),
            "ups_requirements": requirements.model_dump(mode="json"),
            "autonomy_hours": requirements.autonomy_hours, "autonomy_minutes": requirements.autonomy_minutes,
            "chemistry": self.fields["chemistry"].currentText(), "battery_model": model.model,
            "custom_block_voltage": self.fields["custom_block_voltage"].value() or None,
            "custom_block_ah": self.fields["custom_block_ah"].value() or None,
            "custom_capacity_rating_hours": self.fields["custom_capacity_rating_hours"].value() or None,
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
        restored = dict(inputs)
        nested = inputs.get("ups_requirements")
        if nested:
            self._legacy_preferred_module_kva = None
            restored.update(nested)
        elif inputs.get("module_kva"):
            # Version-2 projects stored an explicit module.  Keep it as a
            # legacy preference while migrating the UI to derived sizing.
            self._legacy_preferred_module_kva = float(inputs["module_kva"])
            restored.setdefault("topology_preference", inputs.get("topology", "auto"))
            restored.setdefault("pulses_preference", str(inputs.get("pulses", "auto")))
        field_map = {
            "project_name": "project_name", "load_kva": "kva", "output_power_factor": "pf",
            "input_phases": "in_phase", "output_phases": "out_phase", "input_voltage": "in_v",
            "output_voltage": "out_v", "frequency_hz": "frequency_hz", "industrial": "industrial",
            "load_type": "load_type", "required_iec_class": "iec_class",
            "required_dynamic_class": "dynamic_class", "topology_preference": "topology_preference",
            "requires_isolation": "requires_isolation", "pulses_preference": "pulses_preference",
            "growth_margin_pct": "growth", "peak_kva": "peak_kva", "peak_duration_s": "peak_duration",
            "redundancy": "redundancy", "architecture_preference": "architecture",
            "selection_priority": "selection_priority", "confirm_product_conditions": "confirm_conditions",
            "min_efficiency_pct": "min_eff",
            "max_input_thdi_pct": "max_thdi", "max_ambient_c": "max_ambient", "altitude_m": "altitude",
            "frame_output_pf": "frame_pf", "load_pf_leading": "pf_leading",
            "pcc_voltage_v": "pcc_voltage", "pcc_short_circuit_current_a": "pcc_sc",
            "pcc_max_demand_current_a": "pcc_demand", "autonomy_hours": "hours",
            "autonomy_minutes": "minutes", "chemistry": "chemistry", "custom_block_voltage": "custom_block_voltage",
            "custom_block_ah": "custom_block_ah", "custom_capacity_rating_hours": "custom_capacity_rating_hours",
            "series_blocks": "series_blocks", "sizing_method": "sizing_method",
            "inverter_efficiency": "inv_eff", "ac_efficiency": "ac_eff", "input_power_factor": "in_pf",
            "dc_min_voltage": "dc_min", "dc_max_voltage": "dc_max", "end_voltage_per_cell": "end_v",
            "max_charge_voltage_per_cell": "max_charge", "aging_factor": "aging", "design_margin": "margin",
            "ambient_temp_c": "temp", "charger_current_a": "charger", "recharge_downtime_h": "downtime",
            "room_volume_m3": "room_volume", "annual_operating_hours": "annual_hours",
        }
        self._loading = True
        try:
            for input_key, field_key in field_map.items():
                if input_key not in restored:
                    continue
                value = restored[input_key]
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
            self.inrush_table.setRowCount(0)
            inrush_events = (nested or {}).get("inrush_events", inputs.get("inrush_events", []))
            for event in inrush_events:
                self._add_inrush_row(
                    str(event.get("name", "Startup")), float(event.get("aggregate_current_a", 0)),
                    float(event.get("duration_s", 1)), float(event.get("power_factor", 0.2)),
                )
            self._refresh_inrush_derived()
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
        self._update_model(); self._update_autonomy_preview(); self._update_ups_preview(); self._update_validation()

    # -------------------------------------------------------------- validate
    def _validation_config(self) -> dict:
        try:
            raw = self.inputs()
        except Exception:
            return {}
        model = self._selected_model()
        req = raw.get("ups_requirements", {})
        design_kva = raw["load_kva"] * (1 + float(req.get("growth_margin_pct", 0)) / 100.0)
        design_kw = design_kva * (float(req.get("output_power_factor", raw.get("output_power_factor", 1.0)) or 1.0))
        frame_pf = float(req.get("frame_output_pf", GENERIC_FRAME_OUTPUT_PF) or GENERIC_FRAME_OUTPUT_PF)
        raw.update({
            "battery_string_voltage": raw["series_blocks"] * (raw["custom_block_voltage"] or model.nominal_voltage) if raw["series_blocks"] else 0,
            "dc_window": [raw["dc_min_voltage"], raw["dc_max_voltage"]],
            "transformer_based": raw["topology"] == "transformer-based",
            "battery_capacity_ah": raw["custom_block_ah"] or model.rated_ah,
            "post_failure_load_pct": modules_needed(design_kva, raw["module_kva"], raw["redundancy"])["post_failure_load_pct"],
            "post_failure_load_kw_pct": modules_needed(design_kw, raw["module_kva"] * frame_pf, raw["redundancy"])["post_failure_load_pct"],
            "ups_design_kva": design_kva,
            "output_phases": raw["output_phases"],
            "inrush_events": req.get("inrush_events", []),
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

    def _populate_ups_candidates(self, selection: dict) -> None:
        self.ups_candidates.setRowCount(0)
        for candidate in selection.get("ranked_products", []):
            row = self.ups_candidates.rowCount(); self.ups_candidates.insertRow(row)
            metrics = candidate.get("metrics", {})
            efficiency = metrics.get("efficiency_pct")
            thdi = metrics.get("input_thdi_percent")
            reason = "Eligible" if candidate.get("eligible") else "; ".join(candidate.get("rejection_reasons", []))
            values = [str(candidate.get("rank", "—")),
                      f"{candidate.get('manufacturer', '')} {candidate.get('model', '')}",
                      str(candidate.get("total_modules", "")), f"{candidate.get('normal_load_pct', 0):.1f}",
                      "Unknown" if efficiency is None else f"{efficiency:.1f}",
                      "Unknown" if thdi is None else f"{thdi:.1f}", reason]
            for column, value in enumerate(values):
                self.ups_candidates.setItem(row, column, QTableWidgetItem(value))

    # -------------------------------------------------------------- calculate
    def calculate(self) -> None:
        self.results = None
        try:
            config = self._input_model()
            model = self._selected_model()
            results = calculate_sizing(config, model, self.ups_products)
            self.results = results
            battery = results["battery"]
            autonomy = results["autonomy"]
            ups = results["ups_selection"]
            selected = ups["selected"]
            status_label = "Product-backed screening candidate" if ups["product_backed"] else "Mathematical UPS frame screen — manufacturer evidence still required"
            screen = ups["screen"]
            derate = screen.get("site_derating", {}).get("combined_factor", 1.0)
            screen_note = "" if ups["product_backed"] else (
                f" • governed by {screen.get('governing_capacity', 'kVA')} • site derate {derate * 100:.1f}%")
            post_kw = selected.get("post_failure_load_kw_pct", selected.get("post_failure_kw_pct"))
            normal_kw = selected.get("normal_load_kw_pct")
            if normal_kw is None and selected.get("module_kw") and selected.get("total_modules"):
                normal_kw = ups["demand"]["design_load_kw"] / (selected["total_modules"] * selected["module_kw"]) * 100.0
            normal_kw_text = "—" if normal_kw is None else f"{normal_kw:.1f}"
            post_kw_text = "—" if post_kw is None else f"{post_kw:.1f}"
            self.ups_summary.setText(
                f"<b>{status_label}</b><br>{selected['total_modules']} × {selected['module_kva']:g} kVA "
                f"({selected['installed_kva']:g} kVA installed) • {ups['requirements']['redundancy']} • "
                f"governed by {screen.get('governing_capacity', 'kVA')} • site derate {derate * 100:.1f}%<br>"
                f"Design demand {ups['demand']['design_load_kva']:.2f} kVA / {ups['demand']['design_load_kw']:.2f} kW • "
                f"nameplate loading {selected['normal_load_pct']:.1f}% kVA / {selected.get('normal_load_kw_pct', 0.0):.1f}% kW • "
                f"generic site-derated frame normal/post-failure loading "
                f"{screen.get('normal_load_site_pct', 0.0):.1f}% / {screen.get('post_failure_site_worst_pct', 0.0):.1f}%<br>"
                f"Governing transient {ups['demand']['governing_transient_kva']:.2f} kVA for "
                f"{ups['demand']['governing_transient_duration_s']:g} s • max battery inrush {results['inrush']['max_dc_current_a']:.1f} A"
            )
            self._populate_ups_candidates(ups)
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
                "UPS requirements-based selection:",
                f"  Status: {ups['status']} ({'manufacturer evidence' if ups['product_backed'] else 'mathematical frame screen only'})",
                f"  Design load: {ups['demand']['design_load_kva']:.3f} kVA / {ups['demand']['design_load_kw']:.3f} kW",
                f"  Selected: {selected['total_modules']} × {selected['module_kva']:g} kVA = {selected['installed_kva']:g} kVA installed",
                f"  Nameplate loading: {selected['normal_load_pct']:.2f}%; post-failure: {selected['post_failure_load_pct']:.2f}%",
                f"  Generic site-derated frame loading: normal {screen.get('normal_load_site_pct', 0.0):.2f}%; post-failure {screen.get('post_failure_site_worst_pct', 0.0):.2f}%",
                f"  Selection basis: {ups.get('selection_basis', selected.get('basis', 'See candidate table'))}",
                f"  Governing transient: {ups['demand']['governing_transient_kva']:.3f} kVA / {ups['demand']['governing_transient_kw']:.3f} kW for {ups['demand']['governing_transient_duration_s']:g} s ({ups['demand']['governing_transient_name']})", "",
                "Inrush / startup screen:",
                f"  Events: {results['inrush']['event_count']}",
                f"  Maximum battery DC current: {results['inrush']['max_dc_current_a']:.1f} A total / {results['inrush']['max_dc_current_per_string_a']:.1f} A per string",
                f"  Maximum current rate: {results['inrush']['max_c_rate_per_string_h1']:.3f} h^-1 per string",
                f"  Startup-energy capacity: {results['inrush']['max_energy_required_ah']:.3f} Ah (governs: {results['inrush']['capacity_governs']})",
                f"  {results['ups']['inrush_input_current_note']}", "",
                f"Battery: {model.display_name}", f"Configuration: {battery['series_blocks']} series × {battery['parallel_strings']} parallel = {battery['total_blocks']} blocks",
                f"String: {battery['string_voltage_v']:g} V nominal; {battery['installed_ah_per_string']:g} Ah installed",
                f"End-discharge: {battery['end_string_voltage_v']:g} V; max charge: {battery['max_charge_string_voltage_v']:g} V; DC window {battery['dc_window_v'][0]:g}–{battery['dc_window_v'][1]:g} V",
                f"Sizing method: {battery['sizing_method']}; minimum {results['battery_sizing']['required_ah']:.2f} Ah; margin {battery['capacity_margin_pct']:.1f}%", "",
                "Runtime estimates:",
            ]
            for load, minutes in results["runtime"]["minutes_by_load_percent"].items():
                lines.append(f"  {load}% load: {minutes:.1f} min")
            charger = results["charger"]
            rate_reference = charger.get("capacity_rating_current_reference_a")
            rate_reference_text = (f"{rate_reference:.1f} A at C{charger['capacity_rating_hours']:g}"
                                   if rate_reference is not None else "unknown — custom Ah rating duration not supplied")
            lines.extend(["", "Charger:", f"  Capacity-rate reference {rate_reference_text}; idealized 1.2C/I {charger['recharge_time_h']:.1f} h",
                          f"  Battery charge-current limit: {results['charger']['battery_max_charge_current']['status']}",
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
            self.ups_summary.setText("Calculation blocked — review the detail message.")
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
            "max_inrush_dc_current_a": self.results["inrush"]["max_dc_current_a"],
            "battery_fuse_a": max(1, round(max(
                inputs["load_kva"] * 1000 * inputs["output_power_factor"] / inputs["inverter_efficiency"] / battery["string_voltage_v"],
                self.results["inrush"]["max_dc_current_a"],
            ) * 1.25)),
            "autonomy_minutes": self.results["autonomy"]["total_minutes"], "total_modules": red["total_modules"],
            "normal_load_pct": red["normal_load_pct"], "post_failure_load_pct": red["post_failure_load_pct"],
            "thdi": self.results["ups"]["pulse"]["thdi_pct"],
        }

    def _render_sld(self) -> None:
        backend = ["auto", "uniwire", "graphviz", "builtin"][self.sld_backend.currentIndex()]
        self.sld_svg = generate_sld_svg(self._sld_config(), backend=backend)
        # Exports keep the print-ready light SVG; only the on-screen preview
        # is recolored for dark mode (geometry-preserving transform).
        themed = recolor_svg(self.sld_svg, ThemeManager.instance().resolved_mode())
        self.sld.load(themed.encode("utf-8"))
        self.sld_renderer = "uniwire" if 'data-phylax-renderer="uniwire"' in self.sld_svg else ("graphviz" if 'data-phylax-renderer="graphviz"' in self.sld_svg else "builtin-svg")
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
            "inrush": inrush_curve_figure(
                r["inrush"]["events"], design_kva=r["ups_selection"]["demand"]["design_load_kva"],
                installed_kva=r["ups_selection"]["selected"]["installed_kva"],
                surviving_kva=r["ups_selection"]["selected"].get(
                    "surviving_kva", r["ups_selection"]["selected"]["surviving_modules"] * r["ups_selection"]["selected"]["module_kva"]),
            ),
        }
        self.curve_figures = figures
        mode = ThemeManager.instance().resolved_mode()
        for key, figure in figures.items():
            # Chrome-only theming: the frozen curve generators keep emitting
            # identical data; only figure/axes chrome follows the UI theme.
            self.plots[key].set_figure(apply_plot_theme(figure, mode))

    def _update_report_preview(self) -> None:
        if not hasattr(self, "report_preview"):
            return
        if not self.results:
            self.report_preview.setPlainText("Calculate a configuration to populate the report preview.")
            return
        r = self.results
        ups = r.get("ups_selection")
        text = [
            "UPS & BATTERY SIZING REPORT — PRELIMINARY", f"Project: {r['inputs']['project_name']}",
            f"Autonomy: {r['autonomy']['label']} ({r['autonomy']['total_minutes']:g} min)",
        ]
        if ups:
            selected = ups["selected"]
            text.extend([
                f"UPS status: {ups['status']}",
                f"UPS selection: {selected['total_modules']} × {selected['module_kva']:g} kVA ({selected['installed_kva']:g} kVA installed)",
                f"UPS design demand: {ups['demand']['design_load_kva']:.3f} kVA / {ups['demand']['design_load_kw']:.3f} kW",
                f"Governing transient: {ups['demand']['governing_transient_kva']:.3f} kVA for {ups['demand']['governing_transient_duration_s']:g} s",
                f"Inrush events: {r['inrush']['event_count']}; max battery DC current {r['inrush']['max_dc_current_a']:.1f} A; max C-rate {r['inrush']['max_c_rate_per_string_h1']:.3f} h^-1",
            ])
        text.extend([
            f"Battery: {r['battery']['selected']['brand']} {r['battery']['selected']['model']}",
            f"Configuration: {r['battery']['series_blocks']}s × {r['battery']['parallel_strings']}p",
            f"Method: {r['battery']['sizing_method']}", "", "WARNINGS",
        ])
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

    # -------------------------------------------------------------- help & settings
    def open_help(self) -> None:
        open_engineering_help(self, "ups")

    def toggle_theme(self) -> None:
        ThemeManager.instance().toggle()
        self._dark = ThemeManager.instance().is_dark
        self._apply_theme()

    def _on_manager_theme_changed(self, _mode: str) -> None:
        # The manager emits only on real mode changes, so this cannot recurse
        # through _apply_theme.
        self._apply_theme()

    def _apply_theme(self) -> None:
        manager = ThemeManager.instance()
        manager.apply(self)
        self._dark = manager.is_dark
        if hasattr(self, "theme_button"):
            self.theme_button.setIcon(lucide_icon("sun" if self._dark else "moon"))
        # Re-tint the in-app plot chrome + SLD preview when the resolved mode
        # actually changed. The raw figures/SVG (and therefore every export)
        # are unaffected.
        if getattr(self, "_last_visual_mode", None) == manager.resolved_mode():
            return
        self._last_visual_mode = manager.resolved_mode()
        if getattr(self, "curve_figures", None):
            for key, figure in self.curve_figures.items():
                apply_plot_theme(figure, manager.resolved_mode())
                if key in getattr(self, "plots", {}):
                    self.plots[key].set_figure(figure)
        if getattr(self, "sld_svg", "") and hasattr(self, "sld"):
            self.sld.load(recolor_svg(self.sld_svg, manager.resolved_mode()).encode("utf-8"))

    def change_data_folder(self) -> None:
        current = self.settings.value("data_dir", str(data_dir()))
        folder = QFileDialog.getExistingDirectory(self, "Choose portable user-data folder", current)
        if folder:
            self.settings.setValue("data_dir", folder); os.environ["PHYLAX_DATA_DIR"] = folder
            QMessageBox.information(self, "Data folder", f"Future projects and custom catalogs will be stored in:\n{folder}")

    def create_shortcut(self) -> None:
        if sys.platform != "win32":
            QMessageBox.information(self, "Windows shortcut", "Shortcut creation is available in the Windows packaged application."); return
        default = Path.home() / "Desktop" / "Phylax.lnk"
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
            + "$s.IconLocation=" + quote(str(icon) + ",0") + ";$s.Description='Phylax — engineering screening';$s.Save()"
        )
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, capture_output=True, text=True, timeout=30)
            QMessageBox.information(self, "Shortcut created", f"Shortcut saved to {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Shortcut failed", str(exc))
