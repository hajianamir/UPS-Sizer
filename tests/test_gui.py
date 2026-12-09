from ups_sizer.gui.main_window import MainWindow

def test_calculate_and_invalidate(qtbot):
    w = MainWindow(); qtbot.addWidget(w)
    w.calculate()
    assert w.results is not None
    assert w.results['battery_sizing']['runtime_minutes'] == 30
    w.fields['hours'].setValue(1)
    assert w.results is None
    w.calculate()
    assert w.results is None  # exact runtime 90 minutes not in selected extract
    assert 'Calculation blocked' in w.output.toPlainText()
