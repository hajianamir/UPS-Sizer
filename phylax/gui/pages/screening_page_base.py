"""Reusable presentation hooks for the five additional screening pages."""
from __future__ import annotations
from typing import Any
from pydantic import BaseModel
from PySide6.QtWidgets import QFormLayout, QGroupBox, QHBoxLayout, QWidget
from .base import ModulePage
from ..widgets.ps_button import PSButton
from ..widgets.ps_card import PSCard, PSKpiCard
from ..widgets.ps_feedback import PSStatusChip

class ScreeningPage(ModulePage):
    model_class:type[BaseModel]
    metric_key:str
    metric_label:str
    metric_unit:str=""
    pass_key:str="pass"
    pass_invert:bool=False

    def __init__(self,parent:QWidget|None=None):
        super().__init__(parent)
        card=PSCard("Sizing snapshot","Calculated screening result and status")
        self.metric=PSKpiCard(self.metric_label,"—")
        self.status=PSStatusChip("Not calculated","neutral")
        row=QHBoxLayout(); row.addWidget(self.metric,1); row.addWidget(self.status)
        card.body_layout.addLayout(row)
        self.form_layout.insertWidget(0,card)
        reset=PSButton("Reset inputs",variant="secondary",icon_name="reset")
        reset.clicked.connect(self.reset_inputs)
        reset_row=QHBoxLayout(); reset_row.addWidget(reset); reset_row.addStretch(1)
        host=QWidget(); host.setLayout(reset_row)
        self.form_layout.insertWidget(1,host)

    def set_input_visible(self,key:str,visible:bool)->None:
        widget=self.fields[key]
        widget.setVisible(visible)
        for box in self.findChildren(QGroupBox):
            form=box.layout()
            if isinstance(form,QFormLayout):
                label=form.labelForField(widget)
                if label is not None: label.setVisible(visible)

    def calculate(self)->None:
        super().calculate()
        if self.results is None:
            self.status.setText("Input / calculation issue"); self.status.set_tone("fail"); return
        value=self.results.get(self.metric_key)
        self.metric.set_value("—" if value is None else f"{value:.4g} {self.metric_unit}".strip())
        passed=self.results.get(self.pass_key)
        if self.pass_invert and passed is not None: passed=not passed
        self.status.setText("PASS" if passed is True else "REVIEW" if passed is None else "FAIL")
        self.status.set_tone("pass" if passed is True else "fail" if passed is False else "info")
        refresh=getattr(self,"refresh_plot",None)
        if callable(refresh): refresh()

    def reset_inputs(self)->None:
        self.apply_inputs(self.model_class().model_dump(mode="json"))
        self.metric.set_value("—")
        self.status.setText("Not calculated"); self.status.set_tone("neutral")
        clear=getattr(getattr(self,"plot_canvas",None),"clear",None)
        if callable(clear): clear()

    def validate_for_export(self)->tuple[list[str],list[str]]:
        from ...validation.cable_rules import validate_cable
        from ...validation.transformer_rules import validate_transformer
        from ...validation.ats_rules import validate_ats
        from ...validation.capacitor_rules import validate_capacitor
        from ...validation.harmonic_rules import validate_harmonic
        from ...validation.conduit_rules import validate_conduit
        from ...validation.cable_tray_rules import validate_cable_tray
        from ...validation.ground_grid_rules import validate_ground_grid
        from ...validation.protection_coordination_rules import validate_protection_coordination
        from ...validation.busbar_rules import validate_busbar
        validators={
            "cable":validate_cable,"transformer":validate_transformer,"ats":validate_ats,
            "capacitor":validate_capacitor,"harmonic":validate_harmonic,
            "conduit":validate_conduit,"cable_tray":validate_cable_tray,
            "ground_grid":validate_ground_grid,"protection_coordination":validate_protection_coordination,
            "busbar":validate_busbar,
        }
        return validators[self.module_key](self.results)

    def export(self,fmt:str)->None:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from ...core.paths import data_dir
        from ...report.cable_report import export_cable_report
        from ...report.transformer_report import export_transformer_report
        from ...report.ats_report import export_ats_report
        from ...report.capacitor_report import export_capacitor_report
        from ...report.harmonic_report import export_harmonic_report
        from ...report.conduit_report import export_conduit_report
        from ...report.cable_tray_report import export_cable_tray_report
        from ...report.ground_grid_report import export_ground_grid_report
        from ...report.protection_coordination_report import export_protection_coordination_report
        from ...report.busbar_report import export_busbar_report
        exporters={
            "cable":export_cable_report,"transformer":export_transformer_report,"ats":export_ats_report,
            "capacitor":export_capacitor_report,"harmonic":export_harmonic_report,
            "conduit":export_conduit_report,"cable_tray":export_cable_tray_report,
            "ground_grid":export_ground_grid_report,"protection_coordination":export_protection_coordination_report,
            "busbar":export_busbar_report,
        }
        if self.results is None:
            QMessageBox.warning(self,"Calculate first","A current successful calculation is required."); return
        errors,_=self.validate_for_export()
        if errors:
            QMessageBox.warning(self,"Export blocked","\n".join(errors)); return
        path,_=QFileDialog.getSaveFileName(self,f"Export {fmt.upper()}",str(data_dir()/f"{self.report_stem}.{fmt}"),f"{fmt.upper()} (*.{fmt})")
        if path:
            try:
                exporters[self.module_key](path,fmt,self.results)
                self.output.appendPlainText(f"\nExported: {path}")
            except Exception as exc: QMessageBox.warning(self,"Export failed",str(exc))

    def refresh_plot_theme(self)->None:
        if getattr(self,"plot_canvas",None) is None:return
        from ..theme.manager import ThemeManager
        from ..widgets.plot_theme import apply_plot_theme
        apply_plot_theme(self.plot_canvas.figure,ThemeManager.instance().resolved_mode())
        self.plot_canvas.canvas.draw_idle()
