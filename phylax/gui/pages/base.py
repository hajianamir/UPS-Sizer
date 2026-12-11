"""Shared base page for the generator, charger and solar modules.

Each page mirrors the UPS workspace layout: a scrolled input form on the
left, result tabs (output, diagram, calculations, warnings) on the right,
and Calculate/Export actions above the form. Field-widget helpers match the
``MainWindow`` conventions (``self.fields`` keyed widgets with unit suffixes
and tooltips).
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from PySide6.QtCore import Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)

from ...core.paths import data_dir
from ...diagrams.block_diagram import diagram_to_png
from ...report.module_reports import build_module_excel, build_module_pdf
from ..help_viewer import open_engineering_help
from ..icons import icon as lucide_icon
from ..theme.manager import ThemeManager
from ..widgets.ps_button import PSButton
from ..widgets.ps_inputs import PSCheckBox, PSComboBox, PSIntSpinBox, PSLineEdit, PSSpinBox
from ..widgets.svg_theme import recolor_svg


class ModulePage(QWidget):
    """Base class: form + results UI, calculation and gated export flow."""

    module_key = ""
    module_title = ""
    module_subtitle = ""
    report_stem = "report"

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.fields: dict[str, QWidget] = {}
        self.results: dict[str, Any] | None = None
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.diagram_svg = ""
        self._build_ui()

    # ------------------------------------------------------------- UI frame
    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setMinimumSize(0, 0)
        splitter.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout.addWidget(splitter)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_label = QLabel(self.module_title or "Module")
        title_label.setObjectName("Title")
        subtitle_label = QLabel(self.module_subtitle)
        subtitle_label.setObjectName("Muted")
        subtitle_label.setWordWrap(True)
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        header.addLayout(title_box)
        header.addStretch()
        self.help_button = QPushButton("Module help")
        self.help_button.setObjectName("HelpButton")
        self.help_button.setIcon(lucide_icon("help"))
        header.addWidget(self.help_button)
        left_layout.addLayout(header)
        actions = QHBoxLayout()
        self.calculate_button = PSButton("Calculate", variant="primary", icon_name="calculate")
        self.calculate_button.setObjectName("PrimaryButton")
        self.pdf_button = PSButton("Export PDF", variant="secondary", icon_name="export-pdf")
        self.xlsx_button = PSButton("Export Excel", variant="secondary", icon_name="export-excel")
        for button in (self.calculate_button, self.pdf_button, self.xlsx_button):
            actions.addWidget(button)
        left_layout.addLayout(actions)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(280)
        scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        scroll.setFrameShape(QScrollArea.NoFrame)
        form_host = QWidget()
        self.form_layout = QVBoxLayout(form_host)
        self.build_form()
        self.form_layout.addStretch(1)
        scroll.setWidget(form_host)
        left_layout.addWidget(scroll)
        splitter.addWidget(left)
        right = QTabWidget()
        right.setObjectName("ModuleResultTabs")
        right.setUsesScrollButtons(True)
        right.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        right.setMinimumSize(0, 0)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("Enter parameters and click Calculate.")
        right.addTab(self.output, "Results")
        self.diagram = QSvgWidget()
        self.diagram_status = QLabel("Diagram renders after Calculate.")
        diagram_tab = QWidget()
        diagram_layout = QVBoxLayout(diagram_tab)
        diagram_layout.addWidget(self.diagram)
        diagram_layout.addWidget(self.diagram_status)
        right.addTab(diagram_tab, "Block diagram")
        self.calc_table = QTableWidget(0, 4)
        self.calc_table.setHorizontalHeaderLabels(["Item", "Formula / basis", "Value", "Unit"])
        self.calc_table.horizontalHeader().setStretchLastSection(True)
        right.addTab(self.calc_table, "Calculations")
        self.warning_list = QListWidget()
        right.addTab(self.warning_list, "Warnings")
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)
        splitter.setSizes([420, 640])
        self.calculate_button.clicked.connect(self.calculate)
        self.pdf_button.clicked.connect(lambda: self.export("pdf"))
        self.xlsx_button.clicked.connect(lambda: self.export("xlsx"))
        self.help_button.clicked.connect(lambda: open_engineering_help(self, self.module_key or "suite"))

    def build_form(self) -> None:
        """Populate ``self.form_layout`` with grouped inputs (subclass hook)."""
        raise NotImplementedError

    # ------------------------------------------------------- field helpers
    def _group(self, title: str) -> QFormLayout:
        box = QGroupBox(title)
        form = QFormLayout(box)
        self.form_layout.addWidget(box)
        return form

    def _number(self, form: QFormLayout, key: str, label: str, value: float, lo: float,
                hi: float, suffix: str, decimals: int = 2, tip: str = "") -> QDoubleSpinBox:
        widget = PSSpinBox()
        widget.setDecimals(decimals)
        widget.setRange(lo, hi)
        widget.setValue(value)
        widget.setSuffix(suffix)
        widget.setToolTip(tip or label)
        self.fields[key] = widget
        form.addRow(label, widget)
        return widget

    def _integer(self, form: QFormLayout, key: str, label: str, value: int, lo: int,
                 hi: int, suffix: str, tip: str = "") -> QSpinBox:
        widget = PSIntSpinBox()
        widget.setRange(lo, hi)
        widget.setValue(value)
        widget.setSuffix(suffix)
        widget.setToolTip(tip or label)
        self.fields[key] = widget
        form.addRow(label, widget)
        return widget

    def _line(self, form: QFormLayout, key: str, label: str, value: str, tip: str = "") -> QLineEdit:
        widget = PSLineEdit(value)
        widget.setToolTip(tip or label)
        self.fields[key] = widget
        form.addRow(label, widget)
        return widget

    def _choice(self, form: QFormLayout, key: str, label: str, choices: list,
                default: Any = None, tip: str = "") -> QComboBox:
        widget = PSComboBox()
        for choice in choices:
            if isinstance(choice, tuple):
                widget.addItem(choice[0], choice[1])
            else:
                widget.addItem(str(choice), choice)
        if default is not None:
            index = widget.findData(default)
            widget.setCurrentIndex(index if index >= 0 else widget.findText(str(default)))
        widget.setToolTip(tip or label)
        self.fields[key] = widget
        form.addRow(label, widget)
        return widget

    def _check(self, form: QFormLayout, key: str, label: str, checked: bool, tip: str = "") -> QCheckBox:
        widget = PSCheckBox(label)
        widget.setChecked(checked)
        widget.setToolTip(tip or label)
        self.fields[key] = widget
        form.addRow("", widget)
        return widget

    # ------------------------------------------------- model/engine hooks
    def collect_model(self) -> BaseModel:
        """Build the validated engine input model from widgets (subclass hook)."""
        raise NotImplementedError

    def run_engine(self, model: BaseModel) -> dict[str, Any]:
        """Run the sizing engine (subclass hook)."""
        raise NotImplementedError

    def render_diagram(self, results: dict[str, Any]) -> str:
        """Render the module block-diagram SVG (subclass hook)."""
        raise NotImplementedError

    def summarize(self, results: dict[str, Any]) -> list[str]:
        """Render the results-output text lines (subclass hook)."""
        raise NotImplementedError

    def validate_for_export(self) -> tuple[list[str], list[str]]:
        """Return (errors, warnings); errors block export (subclass hook)."""
        raise NotImplementedError

    def _apply_dump(self, dump: dict[str, Any]) -> None:
        """Restore widgets from a model dump (subclass hook)."""
        raise NotImplementedError

    # ------------------------------------------------------------- actions
    def calculate(self) -> None:
        try:
            model = self.collect_model()
            results = self.run_engine(model)
        except ValidationError as exc:
            self._fail("Invalid inputs", self._validation_text(exc))
            return
        except (ValueError, KeyError) as exc:
            self._fail("Calculation blocked", str(exc))
            return
        self.results = results
        self.diagram_svg = self.render_diagram(results)
        # Exports keep the print-ready light SVG; only the on-screen preview
        # is recolored for dark mode (geometry-preserving transform).
        themed = recolor_svg(self.diagram_svg, ThemeManager.instance().resolved_mode())
        self.diagram.load(themed.encode("utf-8"))
        self.diagram_status.setText("Conceptual screening diagram — NOT FOR WIRING.")
        self.output.setPlainText("\n".join(self.summarize(results)))
        self._fill_calculations(results.get("calculations", []))
        self.warning_list.clear()
        self.warning_list.addItems(results.get("warnings", []))

    def refresh_diagram_theme(self) -> None:
        """Re-tint the displayed diagram for the current theme (no recalc)."""
        if self.diagram_svg:
            themed = recolor_svg(self.diagram_svg, ThemeManager.instance().resolved_mode())
            self.diagram.load(themed.encode("utf-8"))

    def export(self, fmt: str) -> None:
        if self.results is None:
            QMessageBox.warning(self, "Calculate first", "A current successful calculation is required.")
            return
        errors, _ = self.validate_for_export()
        if errors:
            QMessageBox.warning(self, "Export blocked", "\n".join(errors))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, f"Export {fmt.upper()}", str(data_dir() / f"{self.report_stem}.{fmt}"), f"{fmt.upper()} (*.{fmt})")
        if not path:
            return
        try:
            with tempfile.TemporaryDirectory() as tmp:
                diagram_png = None
                if fmt == "pdf" and self.diagram_svg:
                    diagram_png = diagram_to_png(self.diagram_svg, Path(tmp) / "diagram.png")
                project_name = self.results.get("inputs", {}).get("project_name", "Untitled project")
                if fmt == "pdf":
                    build_module_pdf(path, self.module_key, project_name, self.results, diagram_png_path=diagram_png)
                elif fmt == "xlsx":
                    build_module_excel(path, self.module_key, project_name, self.results)
                else:
                    raise ValueError(f"Unknown export format {fmt}")
            self.output.appendPlainText(f"\nExported: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def current_inputs(self) -> dict[str, Any]:
        """Validated model dump for workspace save; raises ValidationError."""
        return self.collect_model().model_dump(mode="json")

    def apply_inputs(self, dump: dict[str, Any]) -> None:
        """Restore widgets from a workspace dump and clear stale results."""
        self._apply_dump(dump)
        self.results = None
        self.output.setPlainText("Workspace loaded. Click Calculate to regenerate results and diagrams.")

    # -------------------------------------------------------------- helpers
    def _fail(self, title: str, message: str) -> None:
        self.results = None
        self.output.setPlainText(f"{title}: {message}")
        QMessageBox.warning(self, title, message)

    @staticmethod
    def _validation_text(exc: ValidationError) -> str:
        lines = []
        for error in exc.errors()[:8]:
            location = ".".join(str(part) for part in error["loc"]) or "inputs"
            lines.append(f"{location}: {error['msg']}")
        return "\n".join(lines)

    def _fill_calculations(self, rows: list[dict[str, Any]]) -> None:
        self.calc_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, key in enumerate(("item", "formula", "value", "unit")):
                value = row.get(key, "")
                if isinstance(value, float):
                    value = f"{value:.4g}"
                self.calc_table.setItem(index, column, QTableWidgetItem(str(value)))

    def _set_choice(self, key: str, data: Any) -> None:
        widget = self.fields[key]
        assert isinstance(widget, QComboBox)
        index = widget.findData(data)
        widget.setCurrentIndex(index if index >= 0 else 0)
