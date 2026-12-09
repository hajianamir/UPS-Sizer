from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QMessageBox
from openpyxl import load_workbook
from ups_sizer.gui.main_window import MainWindow


def test_export_pdf_excel_and_bom_from_gui(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)
    w = MainWindow(); qtbot.addWidget(w)
    w.calculate(); assert w.results is not None
    for kind in ('pdf', 'xlsx', 'csv'):
        path = tmp_path / f'report.{kind}'
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args, **kwargs: (str(path), ''))
        w.export(kind)
        assert path.exists() and path.stat().st_size > 50
    assert (tmp_path/'report.pdf').read_bytes().startswith(b'%PDF')
    assert 'PRELIMINARY' in load_workbook(tmp_path/'report.xlsx').active['A1'].value
    assert 'Battery blocks' in (tmp_path/'report.csv').read_text()


def test_project_roundtrip(qtbot, tmp_path, monkeypatch):
    path = tmp_path/'sample.upsproj'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **k: (str(path), ''))
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *a, **k: (str(path), ''))
    w = MainWindow(); qtbot.addWidget(w); w.fields['kva'].setValue(75); w.save_project()
    w.fields['kva'].setValue(20); w.open_project()
    assert w.fields['kva'].value() == 75
    assert w.results is None
