import math

import pytest
from pydantic import ValidationError

from phylax.core.battery import load_catalog
from phylax.core.sizing import SizingInput, calculate_sizing
from phylax.core.ups_sizing import UPSOperatingPoint, UPSOverloadPoint, UPSProduct, UPSRequirements, size_ups


def event(name="Motors", current=300, duration=1, pf=.25):
    return dict(name=name, aggregate_current_a=current, duration_s=duration, power_factor=pf)


def requirements(**updates):
    values = dict(
        project_name="Inrush test", load_kva=100, output_power_factor=.9,
        autonomy_minutes=30, input_voltage=400, output_voltage=400,
        confirm_product_conditions=True, inrush_events=[event()],
    )
    values.update(updates)
    return UPSRequirements(**values)


def battery_model():
    return next(model for model in load_catalog() if model.model == "CSB HR1234W")


def config(events, **updates):
    battery = battery_model()
    values = dict(
        project_name="Inrush battery test", load_kva=10, output_power_factor=.9,
        input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
        autonomy_hours=0, autonomy_minutes=30, chemistry=battery.chemistry,
        battery_model=battery.model, inverter_efficiency=.92, ac_efficiency=.95,
        input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480,
        end_voltage_per_cell=1.67, max_charge_voltage_per_cell=2.35,
        charger_current_a=20, module_kva=15,
        ups_requirements=requirements(input_phases=1, output_phases=1, input_voltage=230,
                                      output_voltage=230, load_kva=10, inrush_events=events),
    )
    values.update(updates)
    return SizingInput(**values)


def test_three_phase_and_single_phase_current_to_power_conversion():
    three = requirements()
    assert three.inrush_duties[0]["kva"] == pytest.approx(math.sqrt(3) * 400 * 300 / 1000)
    assert three.inrush_duties[0]["kw"] == pytest.approx(three.inrush_duties[0]["kva"] * .25)
    one = requirements(input_phases=1, output_phases=1, output_voltage=230)
    assert one.inrush_duties[0]["kva"] == pytest.approx(69)
    assert one.governing_transient["source"] == "inrush"
    assert requirements(inrush_events=[]).governing_transient["source"] == "continuous"


def test_inrush_validation_and_unique_names():
    with pytest.raises(ValidationError):
        requirements(inrush_events=[event(current=0)])
    with pytest.raises(ValidationError):
        requirements(inrush_events=[event(pf=1.1)])
    with pytest.raises(ValidationError):
        requirements(inrush_events=[event(name=" " )])
    with pytest.raises(ValidationError):
        requirements(inrush_events=[event(name="Motor"), event(name=" motor ")])


def product(**updates):
    values = dict(
        manufacturer="Evidence Manufacturer", model="Inrush UPS", evidence="Datasheet rev A, table 2",
        conditions="25 C, normal mode", topology="transformerless", iec_class="VFI",
        iec_dynamic_class="1", pulses=12, rating_kva=200, rating_kw=180,
        input_phases=3, output_phases=3, input_voltage=400, output_voltage=400,
        frequency_hz=50, max_ambient_c=40, max_altitude_m=1000,
        operating_points=[UPSOperatingPoint(load_percent=50, efficiency=.96, input_power_factor=.99, input_thdi_percent=4)],
        overload_points=[UPSOverloadPoint(load_percent=103.923049, duration_seconds=1, load_kw_percent=100)],
    )
    values.update(updates)
    return UPSProduct(**values)


def test_inrush_requires_exact_overload_evidence_and_checks_kw_too():
    # 207.846 kVA at 200 kVA is 103.923%; kW is only 51.962/180 = 28.9%.
    result = size_ups(requirements(available_frames=[200]), [product()])
    assert result["status"] == "product-backed"
    duty = result["selected"]["transient_duties"][0]
    assert duty["source"] == "inrush"
    assert duty["status"] == "within_exact_published_point"
    missing = size_ups(requirements(available_frames=[200], inrush_events=[event(duration=2)]), [product()])
    assert missing["status"] == "no-eligible-product"
    assert missing["ranked_products"][0]["transient_duties"][0]["status"] == "unknown"
    # Startup PF can make kW govern before kVA; a kVA-only overload record is
    # then insufficient evidence for product eligibility.
    kw_limited = size_ups(requirements(available_frames=[200], inrush_events=[event(pf=1)]), [
        product(overload_points=[UPSOverloadPoint(load_percent=103.923049, duration_seconds=1)]),
    ])
    assert kw_limited["status"] == "no-eligible-product"
    assert any("No published overload kW point" in reason for reason in kw_limited["ranked_products"][0]["rejection_reasons"])


def test_battery_startup_energy_can_govern_and_produces_dc_current_screen():
    short = calculate_sizing(config([event(current=2, duration=.1, pf=.5)]), battery_model())
    # 3,601 s is just outside the datasheet's exact 60-minute current point.
    long = calculate_sizing(config([event(current=300, duration=3601, pf=.9)]), battery_model())
    assert short["inrush"]["capacity_governs"] is False
    assert long["inrush"]["capacity_governs"] is True
    assert long["battery_sizing"]["required_ah"] == pytest.approx(long["inrush"]["max_energy_required_ah"])
    assert long["inrush"]["max_dc_current_a"] > 0
    assert long["inrush"]["max_c_rate_per_string_h1"] > 0
    inrush_event = long["inrush"]["events"][0]
    assert inrush_event["c_rate_per_string_h1"] == pytest.approx(
        inrush_event["dc_current_per_string_a"] / long["battery"]["block_ah"])
    assert inrush_event["voltage_drop_v"] >= 0
    assert long["inrush"]["all_exact_current_evidence_available"] is False
    assert any("lack exact manufacturer high-rate" in warning for warning in long["warnings"])
    assert any(row["unit"] == "h^-1" for row in long["calculations"])


def test_battery_without_inrush_has_zero_inrush_results_and_unchanged_autonomy():
    plain = calculate_sizing(config([]), battery_model())
    assert plain["inrush"]["events"] == []
    assert plain["inrush"]["max_dc_current_a"] == 0
    assert plain["inrush"]["max_energy_required_ah"] == 0
    charger = plain["charger"]
    assert charger["capacity_rating_hours"] == battery_model().rated_hours
    assert charger["capacity_rating_current_reference_a"] == pytest.approx(
        plain["battery_sizing"]["installed_ah"] / battery_model().rated_hours)
    assert charger["battery_max_charge_current"]["status"] in {"within_limit", "exceeds_limit"}


def test_charger_overcurrent_against_battery_unit_limit_is_flagged():
    result = calculate_sizing(config([], charger_current_a=1000), battery_model())
    screen = result["charger"]["battery_max_charge_current"]
    assert screen["status"] == "exceeds_limit"
    assert screen["bank_limit_a"] == pytest.approx(
        battery_model().max_charge_current_a * result["battery_sizing"]["parallel_strings"])
    assert any("exceeds the catalog-derived bank limit" in warning for warning in result["warnings"])


def test_validation_rejects_bad_inrush_and_warns_on_overload():
    from phylax.validation.rules import validate_configuration

    base = dict(kva=10, input_voltage=230, output_voltage=230, output_phases=1,
                autonomy_hours=0, autonomy_minutes=30, chemistry="VRLA/AGM",
                battery_string_voltage=240, dc_window=[180, 480], charger_current_a=20,
                battery_c10_ah=100, inrush_events=[event(current=100)])
    errors, warnings = validate_configuration(base)
    assert not errors
    assert any("above design continuous load" in warning for warning in warnings)
    base["inrush_events"] = [event(current=-1)]
    errors, _ = validate_configuration(base)
    assert any("aggregate current must be > 0" in error for error in errors)


def test_gui_inrush_round_trip_calculation_and_reports(qtbot, monkeypatch, tmp_path):
    from phylax.gui.main_window import MainWindow

    window = MainWindow(); qtbot.addWidget(window)
    window._add_inrush_row("Compressor", 30, 2, .3)
    assert window.results is None
    window.calculate()
    assert window.results is not None
    assert window.results["inrush"]["event_count"] == 1
    assert window.results["inrush"]["events"][0]["name"] == "Compressor"
    assert "inrush" in window.curve_figures
    assert "Inrush / startup screen" in window.output.toPlainText()
    assert "Inrush / startup" in window.sld_svg or "inrush DC screen" in window.sld_svg
    assert "Governing transient" in window.report_preview.toPlainText()
    snapshot = window.inputs()
    restored = MainWindow(); qtbot.addWidget(restored)
    restored._apply_inputs(snapshot)
    assert restored._inrush_events()[0]["aggregate_current_a"] == 30
    assert restored.inputs()["ups_requirements"]["inrush_events"][0]["duration_s"] == 2
    path = tmp_path / "roundtrip.upsproj"
    monkeypatch.setattr("phylax.gui.main_window.QFileDialog.getSaveFileName", lambda *args: (str(path), "UPS project (*.upsproj)"))
    window.save_project()
    from phylax.core.project import load_project
    project = load_project(path)
    assert project["inputs"].ups_requirements.inrush_events[0].name == "Compressor"


def test_exact_battery_current_evidence_can_add_parallel_strings():
    from phylax.core.battery import CurrentRow

    battery = battery_model().model_copy(deep=True)
    battery.internal_resistance_mohm = None
    battery.discharge_current_rows = [CurrentRow(runtime_minutes=1, end_voltage_per_cell=1.67, current_a=2)]
    results = calculate_sizing(config([event(current=300, duration=60, pf=.9)]), battery)
    event_result = results["inrush"]["events"][0]
    assert event_result["voltage_drop_v"] is None
    assert event_result["high_rate_current_status"] == "within_exact_published_current_point"
    assert results["battery"]["parallel_strings"] >= results["inrush"]["minimum_parallel_strings_from_current_evidence"]
    assert results["inrush"]["all_exact_current_evidence_available"] is True


def test_exact_battery_current_screen_rejects_a_tiny_current_excess():
    from phylax.core.battery import CurrentRow
    from phylax.core.sizing import _inrush_operating_screen

    battery = battery_model().model_copy(deep=True)
    battery.internal_resistance_mohm = None
    battery.discharge_current_rows = [CurrentRow(
        runtime_minutes=1, end_voltage_per_cell=1.67, current_a=100 - 5e-10,
    )]
    energy = {"events": [{"dc_power_w": 10_000, "duration_s": 60}],
              "max_energy_required_ah": 0}
    screened = _inrush_operating_screen(
        config([event(duration=60)]), battery, n_series=1, n_parallel=1,
        string_voltage=100, end_string_v=100, installed_ah=100, block_ah=100,
        energy_screen=energy,
    )
    assert screened["events"][0]["dc_current_per_string_a"] == 100
    assert screened["events"][0]["high_rate_current_status"] == "below_exact_published_current_point"

    near_but_not_exact = _inrush_operating_screen(
        config([event(duration=60 + 5e-8)]), battery, n_series=1, n_parallel=1,
        string_voltage=100, end_string_v=100, installed_ah=100, block_ah=100,
        energy_screen={"events": [{"dc_power_w": 10_000, "duration_s": 60 + 5e-8}],
                       "max_energy_required_ah": 0},
    )
    assert near_but_not_exact["events"][0]["high_rate_current_status"] == "unknown"


def test_excel_and_curve_include_inrush(tmp_path):
    from openpyxl import load_workbook
    from phylax.diagrams.curves import inrush_curve_figure
    from phylax.report.pdf_builder import build_excel_report

    results = calculate_sizing(config([event()]), battery_model())
    path = tmp_path / "inrush.xlsx"
    build_excel_report(path, {"name": "Inrush", "inputs": results["inputs"]}, results)
    workbook = load_workbook(path)
    assert "Inrush Startup" in workbook.sheetnames
    assert "UPS Transient Duty" in workbook.sheetnames
    # Frame-screen results have no product evidence, but the entered duty must
    # still be reported with loading against surviving continuous capacity.
    duty_sheet = workbook["UPS Transient Duty"]
    assert duty_sheet["B2"].value == "Motors"
    assert duty_sheet["C2"].value == pytest.approx(69.0)
    assert duty_sheet["F2"].value == pytest.approx(69.0 / 10 * 100)
    assert duty_sheet["H2"].value == "frame screen — exact overload evidence not assessed"
    startup_sheet = workbook["Inrush Startup"]
    assert startup_sheet["A2"].value == "Motors"
    assert startup_sheet["E2"].value == pytest.approx(69.0)
    figure = inrush_curve_figure(results["inrush"]["events"], design_kva=10, installed_kva=15, surviving_kva=15)
    assert figure.axes[0].get_ylabel()


def test_low_pf_inrush_warns_about_peak_current():
    # F-8: the DC current screen is an average; low-PF peaks exceed it.
    low = calculate_sizing(config([event(pf=0.25)]), battery_model())
    assert any("peak/ripple current" in warning for warning in low["warnings"])
    high = calculate_sizing(config([event(pf=0.9)]), battery_model())
    assert not any("peak/ripple current" in warning for warning in high["warnings"])
