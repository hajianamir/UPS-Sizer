from ups_sizer.gui.main_window import MainWindow


def test_calculate_and_invalidate(qtbot):
    window = MainWindow(); qtbot.addWidget(window)
    window.calculate()
    assert window.results is not None
    assert window.results["battery_sizing"]["runtime_minutes"] == 30
    assert window.sld_svg
    assert set(window.curve_figures) == {"discharge", "charge", "efficiency", "runtime", "peukert", "thdi", "redundancy"}
    window.fields["hours"].setValue(1)
    assert window.results is None
    window.calculate()
    assert window.results is not None
    assert window.results["autonomy"]["total_minutes"] == 90
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] >= 90
    assert "1 h 30 min" in window.output.toPlainText()


def test_theme_and_catalog_filter(qtbot):
    window = MainWindow(); qtbot.addWidget(window)
    window.catalog_brand.setCurrentText("CSB")
    assert window.catalog_table.rowCount() >= 5
    assert all(window.catalog_table.item(row, 0).text() == "CSB" for row in range(window.catalog_table.rowCount()))
    initial = window._dark
    window.toggle_theme()
    assert window._dark is (not initial)
