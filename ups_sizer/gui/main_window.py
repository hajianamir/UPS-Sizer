"""Prototype front end for traceable, constant-power battery screening."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QFormLayout, QVBoxLayout, QHBoxLayout,
    QDoubleSpinBox, QSpinBox, QComboBox, QLabel, QPushButton, QPlainTextEdit,
    QFileDialog, QMessageBox, QTabWidget, QScrollArea)
from PySide6.QtSvgWidgets import QSvgWidget
from ..core.referenced_catalog import load_referenced_catalog, size_from_extract
from ..core.ups import input_current, output_current
from ..core.redundancy import modules_needed
from ..diagrams.sld import generate_sld_svg
from ..report.pdf_builder import build_pdf_report, build_excel_report, build_bom_csv

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('UPS Sizer — engineering prototype')
        self.resize(1180, 800)
        self.records = load_referenced_catalog()
        self.fields = {}
        self.results = None
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        alert = QLabel('ENGINEERING PROTOTYPE — not validated for design, installation or certification. Manufacturer review required.')
        alert.setWordWrap(True); alert.setStyleSheet('background:#743227;color:white;padding:9px;font-weight:bold')
        layout.addWidget(alert)
        columns = QHBoxLayout(); layout.addLayout(columns)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); columns.addWidget(scroll, 2)
        formhost = QWidget(); scroll.setWidget(formhost); form = QFormLayout(formhost)
        self._number(form, 'kva', 'Output load', 50, 0.1, 100000, ' kVA')
        self._number(form, 'pf', 'Output power factor', .9, .01, 1, '', 3)
        self._choice(form, 'in_phase', 'Input phase', ['1','3'], 1)
        self._number(form, 'in_v', 'Input voltage', 400, 1, 2000, ' V')
        self._choice(form, 'out_phase', 'Output phase', ['1','3'], 1)
        self._number(form, 'out_v', 'Output voltage', 400, 1, 2000, ' V')
        self._number(form, 'in_pf', 'Input power factor (vendor)', .95, .01, 1, '', 3)
        self._number(form, 'ac_eff', 'AC efficiency (vendor)', .95, .01, 1, '', 3)
        self._choice(form, 'redundancy', 'Redundancy', ['N','N+1','N+2','2N','2(N+1)'])
        self._number(form, 'module_kva', 'Module rating', 50, .1, 100000, ' kVA')
        self._choice(form, 'topology', 'Topology', ['Transformerless', 'Transformer-based'])
        self._choice(form, 'pulse', 'Rectifier pulses', ['6','12','18'])
        self._choice(form, 'model', 'Datasheet extract', [f'{r.brand} — {r.model}' for r in self.records])
        self._integer(form, 'hours', 'Backup autonomy hours', 0, 0, 1000, ' h')
        self._integer(form, 'minutes', 'Backup autonomy minutes', 30, 0, 59, ' min')
        self.fields['hours'].setToolTip('Requested backup duration. Hours and minutes are combined; an exact datasheet duration is required.')
        self._integer(form, 'blocks', 'Series blocks', 40, 1, 1000, ' blocks')
        self._number(form, 'end_v', 'End voltage per cell', 1.67, .1, 10, ' V/cell', 3)
        self._number(form, 'max_charge', 'Maximum charge voltage/cell', 2.35, .1, 10, ' V/cell', 3)
        self._number(form, 'dc_min', 'Inverter minimum DC', 400, 1, 10000, ' V')
        self._number(form, 'dc_max', 'Inverter maximum DC', 600, 1, 10000, ' V')
        self._number(form, 'inv_eff', 'Inverter efficiency', .9, .01, 1, '', 3)
        self._number(form, 'age', 'Age factor (verify)', 1.25, 1, 10, '', 3)
        self._number(form, 'temp', 'Temperature factor (verify)', 1, 1, 10, '', 3)
        self._number(form, 'margin', 'Design factor (verify)', 1.1, 1, 10, '', 3)
        self.info = QLabel(); self.info.setWordWrap(True); form.addRow('Datasheet information', self.info)
        self.fields['model'].currentIndexChanged.connect(self._update_source); self._update_source()
        for widget in self.fields.values():
            signal = widget.currentIndexChanged if isinstance(widget, QComboBox) else widget.valueChanged
            signal.connect(self._invalidate)
        tabs = QTabWidget(); columns.addWidget(tabs, 3)
        self.output = QPlainTextEdit(); self.output.setReadOnly(True); tabs.addTab(self.output, 'Results')
        self.sld = QSvgWidget(); tabs.addTab(self.sld, 'Concept diagram')
        buttons = QHBoxLayout(); layout.addLayout(buttons)
        for text, func in [('Calculate', self.calculate), ('Save project', self.save_project), ('Open project', self.open_project),
                           ('Export PDF', lambda: self.export('pdf')), ('Export Excel', lambda: self.export('xlsx')),
                           ('Export BOM', lambda: self.export('csv')), ('Dark / light', self.toggle_theme)]:
            button = QPushButton(text); button.clicked.connect(func); buttons.addWidget(button)
        self._dark = False
        self.statusBar().showMessage('Ready — exact manufacturer table points only.')

    def _number(self, form, key, label, value, lo, hi, suffix, decimals=2):
        w = QDoubleSpinBox(); w.setDecimals(decimals); w.setRange(lo, hi); w.setValue(value); w.setSuffix(suffix)
        self.fields[key] = w; form.addRow(label, w)
    def _integer(self, form, key, label, value, lo, hi, suffix):
        w = QSpinBox(); w.setRange(lo, hi); w.setValue(value); w.setSuffix(suffix)
        self.fields[key] = w; form.addRow(label, w)
    def _choice(self, form, key, label, choices, index=0):
        w = QComboBox(); w.addItems(choices); w.setCurrentIndex(index); self.fields[key] = w; form.addRow(label, w)
    def _update_source(self):
        r = self.records[self.fields['model'].currentIndex()]
        points = ', '.join(f'{p.runtime_minutes:g} min / {p.end_voltage_per_cell:g} V per cell' for p in r.constant_power_rows) or 'No power rows available'
        self.info.setText(f'{r.source_revision}; {r.reference_temperature_c:g} °C; available: {points}\n{r.source_url}')
    def _invalidate(self, *_):
        self.results = None
        if hasattr(self, 'output'): self.statusBar().showMessage('Inputs changed — recalculate before exporting.')
    def inputs(self):
        return {k: (w.currentText() if isinstance(w, QComboBox) else w.value()) for k, w in self.fields.items()}
    def calculate(self):
        self.results = None
        try:
            d = self.inputs(); r = self.records[self.fields['model'].currentIndex()]
            mins = d['hours'] * 60 + d['minutes']
            battery = size_from_extract(r, table_temperature_c=r.reference_temperature_c,
                output_power_w=d['kva']*1000*d['pf'], inverter_efficiency=d['inv_eff'], runtime_minutes=mins,
                blocks_per_string=d['blocks'], end_voltage_per_cell=d['end_v'], max_charge_voltage_per_cell=d['max_charge'],
                inverter_min_dc_voltage=d['dc_min'], inverter_max_dc_voltage=d['dc_max'],
                age_factor=d['age'], temperature_factor=d['temp'], design_factor=d['margin'])
            red = modules_needed(d['kva'], d['module_kva'], d['redundancy'])
            ups = {'input_current_a': round(input_current(d['kva'], d['in_v'], int(d['in_phase']), d['in_pf'], output_pf=d['pf'], efficiency=d['ac_eff']), 2),
                   'output_current_a': round(output_current(d['kva'], d['out_v'], int(d['out_phase'])), 2),
                   'input_current_note': 'Excludes recharge current; balanced load assumed.'}
            bom = [{'item':'UPS modules','qty':red['total_modules'],'spec':f"{d['module_kva']:g} kVA each; selection unverified"},
                   {'item':'Battery blocks','qty':battery['total_blocks'],'spec':f"{r.brand} {r.model}; preliminary"},
                   {'item':'Protection, cabling and accessories','qty':'TBD','spec':'Engineer to specify'}]
            self.results = {'battery_sizing':battery, 'string_config':{'series_blocks':d['blocks'],'parallel_strings':battery['parallel_strings']}, 'ups':ups,'redundancy':red,'bom':bom}
            self.output.setPlainText('PRELIMINARY SCREENING ONLY — NOT ENGINEERING APPROVAL\n\n' + json.dumps(self.results, indent=2, ensure_ascii=False))
            cfg = {'input_phases':int(d['in_phase']), 'output_phases':int(d['out_phase']), 'input_voltage':d['in_v'], 'output_voltage':d['out_v'], 'kva':d['kva'], 'transformer_based': d['topology']=='Transformer-based', 'pulses':int(d['pulse']), 'redundancy':d['redundancy'], 'battery_string_voltage':d['blocks']*r.nominal_voltage_v,'n_series':d['blocks'],'n_parallel':battery['parallel_strings'],'battery_model':r.model}
            self.sld.load(generate_sld_svg(cfg).encode('utf-8'))
            self.statusBar().showMessage('Screen calculated. Manufacturer and engineering verification required.')
        except (ValueError, KeyError, TypeError) as exc:
            self.output.setPlainText(f'Calculation blocked: {exc}\n\nOnly exact published runtime and cutoff combinations can be used. Verify all input assumptions.')
            self.statusBar().showMessage('Calculation blocked.')
    def save_project(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save project', '', 'UPS project (*.upsproj)')
        if path:
            try: Path(path).write_text(json.dumps({'version':1,'inputs':self.inputs()}, indent=2), encoding='utf-8')
            except OSError as exc: QMessageBox.warning(self, 'Save failed', str(exc))
    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open project', '', 'UPS project (*.upsproj)')
        if not path: return
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
            if data.get('version') != 1 or set(data['inputs']) != set(self.fields): raise ValueError('Unknown or incomplete project format')
            for k, value in data['inputs'].items():
                w = self.fields[k]
                if isinstance(w, QComboBox):
                    index = w.findText(str(value))
                    if index < 0: raise ValueError(f'Unknown selection for {k}')
                    w.setCurrentIndex(index)
                else:
                    if not isinstance(value, (float, int)) or not w.minimum() <= value <= w.maximum(): raise ValueError(f'Invalid value for {k}')
                    w.setValue(value)
            self._invalidate(); self.output.setPlainText('Project loaded. Calculate to update results.')
        except (OSError, ValueError, KeyError, TypeError) as exc: QMessageBox.warning(self, 'Open failed', str(exc))
    def export(self, fmt):
        if self.results is None:
            QMessageBox.warning(self, 'Calculate first', 'A current successful calculation is required.'); return
        path, _ = QFileDialog.getSaveFileName(self, 'Export preliminary report', '', f'{fmt.upper()} (*.{fmt})')
        if not path: return
        try:
            project = {'name':'Preliminary project', 'inputs': self.inputs()}
            if fmt == 'pdf':
                with tempfile.TemporaryDirectory() as tmp:
                    image = str(Path(tmp) / 'concept.png')
                    if not self.sld.grab().save(image): raise OSError('Could not render concept diagram')
                    build_pdf_report(path, project, self.results, sld_svg_path=image)
            elif fmt == 'xlsx': build_excel_report(path, project, self.results)
            else: build_bom_csv(path, self.results['bom'])
        except Exception as exc: QMessageBox.warning(self, 'Export failed', str(exc))
    def toggle_theme(self):
        self._dark = not self._dark
        self.setStyleSheet('QWidget { background:#1d2631; color:#e8eef6; } QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit { background:#303e4d; } QPushButton { padding:6px; background:#34495e; }' if self._dark else '')
