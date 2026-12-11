"""GUI tests for the generator, charger and solar pages (scenarios B-G)."""
from phylax.gui.pages import ChargerPage, GeneratorPage, SolarPage


def _set_choice(page, key, data):
    combo = page.fields[key]
    combo.setCurrentIndex(combo.findData(data))


def test_generator_page_acceptance_b_motor_starting(qtbot):
    page = GeneratorPage(); qtbot.addWidget(page)
    _set_choice(page, "load_mode", "kw")
    page.fields["load_value"].setValue(120)
    _set_choice(page, "motor_mode", "flc")
    page.fields["motor_flc_a"].setValue(60)
    _set_choice(page, "application_class", "NEC700")
    page.calculate()
    assert page.results["selected_rating_kva"] == 400
    assert page.results["voltage_dip"]["within_limit"] is True
    assert "400 kVA" in page.output.toPlainText()
    assert page.diagram_svg.startswith("<svg")
    assert page.calc_table.rowCount() > 5
    errors, _ = page.validate_for_export()
    assert errors == []


def test_generator_page_acceptance_c_light_load_warns(qtbot):
    page = GeneratorPage(); qtbot.addWidget(page)
    _set_choice(page, "load_mode", "kw")
    page.fields["load_value"].setValue(15)
    _set_choice(page, "motor_mode", "flc")
    page.fields["motor_flc_a"].setValue(60)
    page.fields["future_margin_pct"].setValue(10)
    page.calculate()
    assert page.results["loading_pct"] < 30.0
    assert any("wet stacking" in warning for warning in page.results["warnings"])
    _, warnings = page.validate_for_export()
    assert any("wet-stacking" in warning for warning in warnings)


def test_generator_page_dip_failure_blocks_export(qtbot):
    page = GeneratorPage(); qtbot.addWidget(page)
    _set_choice(page, "motor_mode", "kva")
    page.fields["motor_starting_kva"].setValue(300)
    page.fields["dip_limit_pct"].setValue(5)
    page.calculate()
    errors, _ = page.validate_for_export()
    assert any("dip" in error for error in errors)


def test_generator_page_multi_motor_rating_class_and_tank(qtbot):
    page = GeneratorPage(); qtbot.addWidget(page)
    _set_choice(page, "load_mode", "kw")
    page.fields["load_value"].setValue(120)
    _set_choice(page, "rating_class", "PRP")
    page.fields["fuel_autonomy_h"].setValue(48)
    page.add_motor_row({"name": "M1", "flc_a": 100, "voltage_v": 400, "phases": 3, "starting_method": "dol"})
    page.add_motor_row({"name": "M2", "flc_a": 60, "voltage_v": 400, "phases": 3, "starting_method": "star-delta"})
    page.calculate()
    assert page.results["rating_class"] == "PRP"
    assert [s["name"] for s in page.results["starting_steps"]] == ["M1", "M2"]
    assert page.results["tank"]["sized"] is True
    assert page.results["tank"]["required_tank"] > 0
    assert "Tank screen" in page.output.toPlainText()
    errors, _ = page.validate_for_export()
    assert errors == []


def test_charger_page_acceptance_d_snaps_to_40a(qtbot):
    page = ChargerPage(); qtbot.addWidget(page)
    page.fields["load_current_a"].setValue(10)
    page.fields["battery_ah"].setValue(200)
    page.fields["recharge_hours"].setValue(8)
    page.calculate()
    assert page.results["calculated_current_a"] == 38.75
    assert page.results["selected_current_a"] == 40.0
    assert "40 A" in page.output.toPlainText()
    assert page.diagram_svg.startswith("<svg")


def test_charger_page_catalog_model_fills_ah(qtbot):
    page = ChargerPage(); qtbot.addWidget(page)
    combo = page.fields["battery_model"]
    assert combo.count() > 1  # custom entry + UPS catalog models
    combo.setCurrentIndex(1)
    assert page.fields["battery_ah"].value() > 0


def test_charger_page_acceptance_e_window_violation_blocks_export(qtbot):
    page = ChargerPage(); qtbot.addWidget(page)
    page.fields["load_current_a"].setValue(25)
    page.fields["battery_ah"].setValue(600)
    page.fields["recharge_hours"].setValue(10)
    page.fields["downtime_window_h"].setValue(4)
    page.calculate()
    assert page.results["selected_current_a"] == 100.0
    errors, _ = page.validate_for_export()
    assert any("downtime window" in error for error in errors)


def test_solar_page_acceptance_f_8kwh_day(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "panel_model", "Mono 400W template")
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(4.5)
    page.calculate()
    assert page.results["panel_count"] == 6
    assert page.results["installed_wp"] == 2400.0
    assert (page.results["battery_series"], page.results["battery_parallel"]) == (4, 4)
    assert "6 x" in page.output.toPlainText()
    errors, _ = page.validate_for_export()
    assert errors == []


def test_solar_page_acceptance_g_design_month_rescales(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "panel_model", "Mono 400W template")
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(4.5)
    page.fields["psh_3"].setValue(3.2)
    page.calculate()
    assert page.results["psh"]["design_month"] == "Apr"
    assert page.results["panel_count"] == 9


def test_solar_page_schedule_mode_totals_energy(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "energy_mode", "schedule")
    page._add_schedule_row("Lights", 200, 5)
    page._add_schedule_row("Pump", 1500, 2)
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(5.0)
    page.calculate()
    assert page.results["daily_energy_wh"] == 4000.0


def test_solar_page_peak_overload_blocks_export(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "inverter_model", "Off-grid 3 kVA template")
    page.fields["peak_load_kw"].setValue(4)
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(5.0)
    page.calculate()
    errors, _ = page.validate_for_export()
    assert any("inverter" in error for error in errors)


def test_solar_page_on_grid_sizing_and_payback(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "system_type", "on-grid")
    _set_choice(page, "panel_model", "Mono 400W template")
    berlin = [1.0, 1.6, 2.7, 3.8, 4.6, 4.9, 4.8, 4.3, 3.3, 2.1, 1.2, 0.8]
    for index, value in enumerate(berlin):
        page.fields[f"psh_{index}"].setValue(value)
    page.fields["annual_consumption_kwh"].setValue(4000)
    page.fields["import_price"].setValue(0.30)
    page.fields["feed_in_tariff"].setValue(0.08)
    page.fields["cost_per_kwp"].setValue(1200)
    page.calculate()
    assert page.results["system_type"] == "on-grid"
    assert page.results["panel_count"] == 12
    assert page.results["string_check"]["passes"] is True
    assert page.results["economics"]["payback_years"] is not None
    assert "simple payback" in page.output.toPlainText()
    errors, _ = page.validate_for_export()
    assert errors == []


def test_solar_page_on_grid_string_failure_blocks_export(qtbot):
    page = SolarPage(); qtbot.addWidget(page)
    _set_choice(page, "system_type", "on-grid")
    _set_choice(page, "panel_model", "Mono 400W template")
    _set_choice(page, "grid_inverter_model", "Grid 3 kW template")
    for index in range(12):
        page.fields[f"psh_{index}"].setValue(4.5)
    page.fields["annual_consumption_kwh"].setValue(4000)
    page.fields["offset_target_pct"].setValue(10)
    page.calculate()
    assert page.results["string_check"]["passes"] is False
    errors, _ = page.validate_for_export()
    assert any("string" in error for error in errors)


def test_generator_page_keeps_three_decimal_fuel_default(qtbot):
    # Regression: QDoubleSpinBox rounds setValue() to its current decimals, so
    # the base helper must setDecimals() before setValue() or 0.025 becomes 0.03.
    page = GeneratorPage(); qtbot.addWidget(page)
    assert page.fields["fuel_no_load"].value() == 0.025
