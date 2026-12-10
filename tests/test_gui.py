from ups_sizer.gui import main_window as main_window_module
from ups_sizer.gui.main_window import MainWindow


def test_calculate_and_invalidate(qtbot):
    window = MainWindow(); qtbot.addWidget(window)
    window.calculate()
    assert window.results is not None
    assert window.results["battery_sizing"]["runtime_minutes"] == 30
    assert window.sld_svg
    assert set(window.curve_figures) == {"discharge", "charge", "efficiency", "runtime", "peukert", "thdi", "redundancy", "inrush"}
    window.fields["hours"].setValue(1)
    assert window.results is None
    window.calculate()
    assert window.results is not None
    assert window.results["autonomy"]["total_minutes"] == 90
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] >= 90
    assert "1 h 30 min" in window.output.toPlainText()


def test_ups_size_is_derived_from_requirements_not_user_module_input(qtbot):
    window = MainWindow(); qtbot.addWidget(window)
    assert "module_kva" not in window.fields
    window.fields["growth"].setValue(25)
    window.fields["redundancy"].setCurrentText("N+1")
    window.calculate()
    assert window.results is not None
    selection = window.results["ups_selection"]
    assert selection["status"] == "frame-screen-only"
    assert selection["demand"]["design_load_kva"] == 12.5
    assert selection["selected"]["module_kva"] == 15
    assert selection["selected"]["total_modules"] == 2
    assert window.results["inputs"]["module_kva"] == 15
    assert window.results["inputs"]["ups_requirements"]["growth_margin_pct"] == 25
    assert "UPS requirements-based selection" in window.output.toPlainText()


def test_theme_and_catalog_filter(qtbot):
    window = MainWindow(); qtbot.addWidget(window)
    window.catalog_brand.setCurrentText("CSB")
    assert window.catalog_table.rowCount() >= 5
    assert all(window.catalog_table.item(row, 0).text() == "CSB" for row in range(window.catalog_table.rowCount()))
    initial = window._dark
    window.toggle_theme()
    assert window._dark is (not initial)


def test_open_help_opens_compiled_chm_on_windows(qtbot, monkeypatch, tmp_path):
    window = MainWindow(); qtbot.addWidget(window)
    chm = tmp_path / "UPS_Sizer_Help.chm"
    chm.write_bytes(b"ITSF" + b"test help container")
    html = tmp_path / "index.html"
    html.write_text("<html><body>fallback</body></html>", encoding="utf-8")
    monkeypatch.setattr(main_window_module, "bundled_path", lambda *parts: chm if parts[-1].endswith(".chm") else html)
    monkeypatch.setattr(main_window_module.sys, "platform", "win32")
    started = []
    monkeypatch.setattr(main_window_module.os, "startfile", lambda path: started.append(path), raising=False)
    window.open_help()
    assert started == [str(chm)]
