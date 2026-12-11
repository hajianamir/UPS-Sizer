"""Before/after parity contract for the calculation audits (2026-12-10, 2026-12-11).

The audits intentionally changed engine numerics (see
``research/engineering_notes.md`` sections 11.5 and 11.6 for the per-scenario
justification). These four end-to-end scenarios pin the corrected figures.
"""
import pytest

from phylax.gui.main_window import MainWindow
from phylax.gui.pages import ChargerPage, GeneratorPage, SolarPage


def test_ups_acceptance_scenario_a_is_unchanged(qtbot):
    """3-phase 400 V, 200 kVA, 1 h autonomy, DataSafe 12HX400, trafo, 18-pulse.

    Before: 200 kVA frame, 12 warnings. After: identical frame, battery and
    runtime; one added governing-capacity disclosure (13 warnings) plus the
    frame kW rating and kW loadings.
    """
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
    assert (battery["series_blocks"], battery["parallel_strings"], battery["total_blocks"]) == (38, 11, 418)
    assert battery["installed_ah_per_string"] == pytest.approx(1001.0)
    assert battery["sizing_method"] == "energy-peukert"
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] == pytest.approx(62.82087492498056)
    selected = window.results["ups_selection"]["selected"]
    assert selected["installed_kva"] == pytest.approx(200.0)
    assert selected["total_modules"] == 1
    assert selected["module_kw"] == pytest.approx(180.0)
    assert selected["post_failure_load_kw_pct"] == pytest.approx(100.0)
    assert selected["governing_capacity"] == "kW"
    assert len(window.results["warnings"]) == 12
    assert window.sld_svg, "SLD must still render"
    assert len(window.curve_figures) == 8, "all eight curve figures must still render"


def test_generator_smoke_scenario_selects_250kva(qtbot):
    """Before: additive (150 + 249.4) x 1.15 = 459.3 kVA -> 500 kVA frame.

    After: max-of-checks continuous nameplate 172.5 kVA, dip-driven upsizing
    from 200 to 250 kVA for the 357.9 kVA worst starting step.
    """
    page = GeneratorPage()
    qtbot.addWidget(page)
    page.fields["load_mode"].setCurrentIndex(page.fields["load_mode"].findData("kw"))
    page.fields["load_value"].setValue(120)
    page.fields["motor_mode"].setCurrentIndex(page.fields["motor_mode"].findData("flc"))
    page.fields["motor_flc_a"].setValue(60)
    page.calculate()
    assert page.results is not None
    assert page.results["selected_rating_kva"] == 250
    assert page.results["continuous_nameplate_kva"] == pytest.approx(172.5)
    assert page.results["dip_driven_upsizing"] is True
    assert page.results["voltage_dip"]["estimated_dip_pct"] == pytest.approx(17.68, rel=1e-2)
    assert page.results["fuel"]["rate_per_hour"] == pytest.approx(200 * 0.025 + 120 * 0.26)
    assert page.diagram_svg.startswith("<svg") or "<svg" in page.diagram_svg


def test_charger_smoke_scenario_selects_40a(qtbot):
    """Before: K=1.1 VRLA -> 37.5 A -> NEMA 50 A.

    After: K=1.15 VRLA industry value -> 38.75 A -> 40 A frame rating.
    """
    page = ChargerPage()
    qtbot.addWidget(page)
    page.fields["load_current_a"].setValue(10)
    page.fields["battery_ah"].setValue(200)
    page.fields["recharge_hours"].setValue(8)
    page.calculate()
    assert page.results is not None
    assert page.results["calculated_current_a"] == pytest.approx(38.75)
    assert page.results["selected_current_a"] == 40.0


def test_solar_smoke_scenario_selects_6_panels(qtbot):
    """2026-12-11 (F-1): the array now covers inverter + AC wiring losses, so
    required Wp rises 8.55%; the 6-panel smoke selection still holds because
    2398 Wp rounds to the same 6 × 400 Wp (surplus +691 → +6 Wh/day)."""
    page = SolarPage()
    qtbot.addWidget(page)
    page.fields["panel_model"].setCurrentIndex(page.fields["panel_model"].findData("Mono 400W template"))
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(4.5)
    page.calculate()
    assert page.results is not None
    assert page.results["panel_count"] == 6
    assert page.results["installed_wp"] == pytest.approx(2400.0)
    assert page.results["daily_surplus_wh"] == pytest.approx(6.12, rel=1e-2)
    assert (page.results["battery_series"], page.results["battery_parallel"]) == (4, 4)
