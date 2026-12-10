"""Numeric-parity contract: the GUI modernization changed zero results.

Four end-to-end scenarios (one per module) assert the exact accepted
figures. The presentation layer (QSS, PS* widgets, icons, theme passes) sits
strictly outside the engine path, so these constants must hold bit-for-bit
(exact for integers/enums, ``pytest.approx`` for IEEE floats).
"""
import pytest

from phylax.gui.main_window import MainWindow
from phylax.gui.pages import ChargerPage, GeneratorPage, SolarPage


def test_ups_acceptance_scenario_a_is_unchanged(qtbot):
    """3-phase 400 V, 200 kVA, 1 h autonomy, DataSafe 12HX400, trafo, 18-pulse."""
    window = MainWindow()
    qtbot.addWidget(window)
    window.fields["kva"].setValue(200)
    window.fields["hours"].setValue(1)
    window.fields["minutes"].setValue(0)
    window.fields["model"].setCurrentText("EnerSys \u2014 EnerSys DataSafe 12HX400")
    window.fields["topology_preference"].setCurrentIndex(
        window.fields["topology_preference"].findData("transformer-based"))
    window.fields["pulses_preference"].setCurrentIndex(
        window.fields["pulses_preference"].findData("18"))
    window.calculate()
    assert window.results is not None
    battery = window.results["battery"]
    assert battery["selected"]["model"] == "EnerSys DataSafe 12HX400"
    assert (battery["series_blocks"], battery["parallel_strings"], battery["total_blocks"]) == (38, 12, 456)
    assert battery["installed_ah_per_string"] == pytest.approx(1092.0)
    assert battery["sizing_method"] == "energy-peukert"
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] == pytest.approx(63.079072560928736)
    assert window.results["ups_selection"]["selected"]["installed_kva"] == pytest.approx(200.0)
    assert window.results["ups_selection"]["selected"]["total_modules"] == 1
    assert len(window.results["warnings"]) == 12
    assert window.sld_svg, "SLD must still render"
    assert len(window.curve_figures) == 8, "all eight curve figures must still render"


def test_generator_smoke_scenario_selects_500kva(qtbot):
    page = GeneratorPage()
    qtbot.addWidget(page)
    page.fields["load_mode"].setCurrentIndex(page.fields["load_mode"].findData("kw"))
    page.fields["load_value"].setValue(120)
    page.fields["motor_mode"].setCurrentIndex(page.fields["motor_mode"].findData("flc"))
    page.fields["motor_flc_a"].setValue(60)
    page.calculate()
    assert page.results is not None
    assert page.results["selected_rating_kva"] == 500
    assert page.diagram_svg.startswith("<svg") or "<svg" in page.diagram_svg


def test_charger_smoke_scenario_selects_50a(qtbot):
    page = ChargerPage()
    qtbot.addWidget(page)
    page.fields["load_current_a"].setValue(10)
    page.fields["battery_ah"].setValue(200)
    page.fields["recharge_hours"].setValue(8)
    page.calculate()
    assert page.results is not None
    assert page.results["selected_current_a"] == 50.0


def test_solar_smoke_scenario_selects_6_panels(qtbot):
    page = SolarPage()
    qtbot.addWidget(page)
    page.fields["panel_model"].setCurrentIndex(page.fields["panel_model"].findData("Mono 400W template"))
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(4.5)
    page.calculate()
    assert page.results is not None
    assert page.results["panel_count"] == 6
