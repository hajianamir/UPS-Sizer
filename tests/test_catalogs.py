import json

import pytest

from phylax.core.battery import BatteryModel, filter_catalog, import_custom_catalog, load_catalog


def test_embedded_catalog_has_four_required_brands_and_templates():
    models = load_catalog()
    assert len(models) >= 40
    assert {"CSB", "GS Yuasa", "EnerSys", "Panasonic"}.issubset({model.brand for model in models})
    assert {"VRLA/AGM", "GEL", "Li-ion (LiFePO4)", "Ni-Cd", "Flooded Lead-Acid"}.issubset({model.chemistry for model in models})


def test_every_catalog_record_is_traceable_or_marked_template():
    for model in load_catalog():
        assert model.source_revision
        assert model.data_status in {
            "manufacturer-transcribed", "manufacturer-transcribed-with-rating-caveat",
            "engineering-template", "user-imported",
        }
        if model.data_status.startswith("manufacturer-transcribed"):
            assert model.source_url.startswith("https://")


def test_catalog_filters():
    models = load_catalog()
    assert filter_catalog(models, brand="CSB")
    assert all(model.brand == "CSB" for model in filter_catalog(models, brand="CSB"))
    assert all(model.chemistry == "VRLA/AGM" for model in filter_catalog(models, chemistry="VRLA/AGM"))
    assert all(model.nominal_voltage == 12 for model in filter_catalog(models, voltage=12))
    assert filter_catalog(models, min_ah=100, max_ah=200)
    with pytest.raises(ValueError):
        filter_catalog(models, min_ah=200, max_ah=100)


def test_custom_json_and_csv_import(tmp_path):
    record = {
        "model": "Custom 12V 50Ah", "brand": "User", "chemistry": "GEL", "nominal_voltage": 12,
        "capacity_c10_ah": 50, "capacity_c20_ah": 54, "peukert_exponent": 1.2,
        "source_revision": "User datasheet", "data_status": "user-imported",
    }
    json_path = tmp_path / "custom.json"
    json_path.write_text(json.dumps([record]), encoding="utf-8")
    assert import_custom_catalog(json_path)[0].rated_ah == 50
    csv_path = tmp_path / "custom.csv"
    csv_path.write_text("model,brand,chemistry,nominal_voltage,capacity_c10_ah,capacity_c20_ah\nCustom CSV,User,GEL,12,50,54\n", encoding="utf-8")
    assert import_custom_catalog(csv_path)[0].model == "Custom CSV"


def test_invalid_catalog_record_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps([{"model": "Bad", "brand": "User", "chemistry": "unknown", "nominal_voltage": 12, "capacity_c20_ah": 10}]), encoding="utf-8")
    with pytest.raises(ValueError):
        import_custom_catalog(path)


def test_duplicate_power_rows_rejected():
    row = {"runtime_minutes": 30, "end_voltage_per_cell": 1.67, "watts_per_block": 100}
    with pytest.raises(ValueError):
        BatteryModel(model="X", brand="Y", chemistry="VRLA/AGM", nominal_voltage=12,
                     capacity_c20_ah=10, constant_power_rows=[row, row])


def test_discharge_capability_cannot_increase_at_longer_runtime_same_cutoff():
    base = dict(model="X", brand="Y", chemistry="VRLA/AGM", nominal_voltage=12,
                capacity_c20_ah=10)
    with pytest.raises(ValueError, match="constant-power discharge capability must not increase"):
        BatteryModel(**base, constant_power_rows=[
            {"runtime_minutes": 10, "end_voltage_per_cell": 1.67, "watts_per_block": 200},
            {"runtime_minutes": 20, "end_voltage_per_cell": 1.67, "watts_per_block": 201},
        ])
    with pytest.raises(ValueError, match="constant-current discharge capability must not increase"):
        BatteryModel(**base, discharge_current_rows=[
            {"runtime_minutes": 10, "end_voltage_per_cell": 1.67, "current_a": 20},
            {"runtime_minutes": 20, "end_voltage_per_cell": 1.67, "current_a": 21},
        ])


def test_discharge_rows_are_within_energy_envelope_of_rated_capacity():
    """F-3 guard: every power/current row must imply 8–125% of the model's
    largest C-rating in delivered Ah (catches unit/column transcription slips
    like the removed LC-P12200BP power rows, which duplicated the A column at
    ~1/10 of the physical value, and the HR1221W per-cell row at 1/6)."""
    checked = 0
    for model in load_catalog():
        ratings = [v for v in (model.capacity_c8_ah, model.capacity_c10_ah, model.capacity_c20_ah) if v]
        assert ratings, f"{model.model} has no capacity rating"
        reference = max(ratings)
        rows = ([(r.watts_per_block / model.nominal_voltage, r.runtime_minutes, "power")]
                for r in model.constant_power_rows)
        rows = list(rows) + [[(r.current_a, r.runtime_minutes, "current")]
                             for r in model.discharge_current_rows]
        for ((amps, minutes, kind),) in rows:
            fraction = amps * minutes / 60 / reference
            assert 0.08 <= fraction <= 1.25, (
                f"{model.model} {kind} row {minutes:g} min implies {fraction:.3f} of rated Ah")
            checked += 1
    assert checked > 0, "envelope test must cover at least one discharge row"


def test_csb_hr1234w_discharge_tables_match_primary_datasheet_ra260131():
    model = next(item for item in load_catalog() if item.model == "CSB HR1234W")
    assert model.source_revision == "RA260131"
    assert model.source_url == "https://csb-battery.com/wp-content/uploads/2026/03/CSB-Datasheet-HR1234W-01312026.pdf"
    minutes = [2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90]
    expected = {
        1.67: {
            "power": [688, 502, 438, 391, 324, 277, 206, 164, 119, 86.5, 68.9, 50.0],
            "current": [67.3, 47.5, 40.7, 35.8, 29.0, 24.5, 17.8, 14.1, 10.2, 7.34, 5.82, 4.20],
        },
        1.75: {
            "power": [633, 466, 413, 372, 312, 268, 202, 161, 117, 85.7, 68.4, 49.8],
            "current": [58.3, 42.8, 37.5, 33.6, 27.6, 23.5, 17.4, 13.9, 10.0, 7.27, 5.77, 4.17],
        },
        1.80: {
            "power": [584, 434, 388, 351, 298, 257, 196, 157, 116, 84.3, 67.4, 49.2],
            "current": [52.6, 39.1, 34.7, 31.2, 26.0, 22.4, 16.8, 13.5, 9.83, 7.12, 5.67, 4.11],
        },
    }
    actual_power = {(row.end_voltage_per_cell, row.runtime_minutes): row.watts_per_block
                    for row in model.constant_power_rows}
    actual_current = {(row.end_voltage_per_cell, row.runtime_minutes): row.current_a
                      for row in model.discharge_current_rows}
    assert len(actual_power) == len(actual_current) == 36
    for cutoff, rows in expected.items():
        for runtime, watts, current in zip(minutes, rows["power"], rows["current"]):
            assert actual_power[(cutoff, runtime)] == watts
            assert actual_current[(cutoff, runtime)] == current


def test_csb_hr1221w_discharge_tables_match_manufacturer_datasheet_ra240531():
    model = next(item for item in load_catalog() if item.model == "CSB HR1221W")
    assert model.source_revision == "RA240531"
    assert model.source_url == "https://csb-battery.com/wp-content/uploads/2024/07/CSB-Datasheet-HR1221W-%E2%80%93-053124.pdf"
    minutes = [2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90]
    expected = {
        1.67: {
            "power": [515, 357, 315, 284, 238, 203, 150, 120, 86.6, 61.4, 48.1, 32.5],
            "current": [43.1, 29.7, 26.2, 23.6, 19.9, 17.1, 12.5, 10.1, 7.18, 5.10, 4.00, 2.71],
        },
        1.75: {
            "power": [451, 329, 293, 266, 226, 194, 145, 116, 85.8, 61.0, 47.9, 30.7],
            "current": [37.4, 27.4, 24.4, 22.2, 19.0, 16.3, 12.1, 9.70, 7.07, 5.05, 3.98, 2.56],
        },
        1.80: {
            "power": [397, 302, 272, 250, 216, 188, 141, 113, 85.4, 60.8, 47.8, 29.5],
            "current": [33.1, 25.2, 22.8, 21.0, 18.2, 15.7, 11.8, 9.51, 7.00, 5.02, 3.96, 2.46],
        },
    }
    actual_power = {(row.end_voltage_per_cell, row.runtime_minutes): row.watts_per_block
                    for row in model.constant_power_rows}
    actual_current = {(row.end_voltage_per_cell, row.runtime_minutes): row.current_a
                      for row in model.discharge_current_rows}
    assert len(actual_power) == len(actual_current) == 36
    for cutoff, rows in expected.items():
        for runtime, watts, current in zip(minutes, rows["power"], rows["current"]):
            assert actual_power[(cutoff, runtime)] == watts
            assert actual_current[(cutoff, runtime)] == current


def test_csb_hr1251w_discharge_tables_match_manufacturer_datasheet_ra240531():
    model = next(item for item in load_catalog() if item.model == "CSB HR1251W")
    assert model.source_revision == "RA240531"
    assert model.source_url == "https://csb-battery.com/wp-content/uploads/2024/07/CSB-Datasheet-HR1251W-%E2%80%93-053124.pdf"
    minutes = [2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90]
    expected = {
        1.67: {
            "power": [990, 742, 651, 585, 500, 430, 320, 251, 184, 128, 99.6, 79.4],
            "current": [82.4, 61.6, 54.4, 49.2, 41.8, 35.8, 26.7, 20.9, 15.3, 10.7, 8.29, 6.61],
        },
        1.75: {
            "power": [927, 695, 612, 552, 479, 408, 310, 244, 181, 127, 98.9, 78.3],
            "current": [77.2, 57.9, 51.3, 46.4, 39.9, 34.3, 25.7, 20.3, 15.1, 10.6, 8.24, 6.52],
        },
        1.80: {
            "power": [875, 657, 585, 532, 460, 393, 300, 239, 179, 126, 98.4, 77.3],
            "current": [72.9, 54.8, 48.9, 44.6, 38.3, 32.9, 24.8, 19.9, 14.9, 10.5, 8.20, 6.44],
        },
    }
    actual_power = {(row.end_voltage_per_cell, row.runtime_minutes): row.watts_per_block
                    for row in model.constant_power_rows}
    actual_current = {(row.end_voltage_per_cell, row.runtime_minutes): row.current_a
                      for row in model.discharge_current_rows}
    assert len(actual_power) == len(actual_current) == 36
    for cutoff, rows in expected.items():
        for runtime, watts, current in zip(minutes, rows["power"], rows["current"]):
            assert actual_power[(cutoff, runtime)] == watts
            assert actual_current[(cutoff, runtime)] == current


def test_csb_gp_extended_tables_have_expected_provenance_and_15_minute_points():
    expected = {
        "CSB GP1272": ({1.67: 141, 1.75: 138, 1.80: 133},
                        {1.67: 12.7, 1.75: 12.3, 1.80: 11.7},
                        [2, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90]),
        "CSB GP12120": ({1.67: 265, 1.75: 256, 1.80: 243},
                         {1.67: 23.6, 1.75: 22.6, 1.80: 21.5},
                         [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
        "CSB GP12170": ({1.67: 423, 1.75: 395, 1.80: 377},
                         {1.67: 36.5, 1.75: 34.1, 1.80: 32.7},
                         [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
        "CSB GP12260": ({1.67: 610, 1.75: 586, 1.80: 570},
                         {1.67: 51.1, 1.75: 49.0, 1.80: 47.5},
                         [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
        "CSB GP12340": ({1.67: 804, 1.75: 757, 1.80: 702},
                         {1.67: 72.8, 1.75: 67.9, 1.80: 62.4},
                         [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
        "CSB GP12400": ({1.67: 939, 1.75: 886, 1.80: 826},
                         {1.67: 85.7, 1.75: 80.7, 1.80: 75.1},
                         [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
        "CSB GP121000": ({1.67: 2094, 1.75: 1931, 1.80: 1815},
                          {1.67: 187, 1.75: 175, 1.80: 157},
                          [5, 10, 15, 30, 60, 90, 120, 180, 300, 480, 600, 1200]),
    }
    catalog = {item.model: item for item in load_catalog()}
    for name, (power_15m, current_15m, runtimes) in expected.items():
        model = catalog[name]
        assert model.source_revision == "RA240531 GP Extended Discharge Tables"
        assert model.source_url == "https://csb-battery.com/wp-content/uploads/2024/10/GP.pdf"
        assert len(model.constant_power_rows) == len(model.discharge_current_rows) == 36
        assert sorted({row.runtime_minutes for row in model.constant_power_rows}) == runtimes
        assert sorted({row.runtime_minutes for row in model.discharge_current_rows}) == runtimes
        actual_power = {(row.end_voltage_per_cell, row.runtime_minutes): row.watts_per_block
                        for row in model.constant_power_rows}
        actual_current = {(row.end_voltage_per_cell, row.runtime_minutes): row.current_a
                          for row in model.discharge_current_rows}
        for cutoff in (1.67, 1.75, 1.80):
            assert actual_power[(cutoff, 15)] == power_15m[cutoff]
            assert actual_current[(cutoff, 15)] == current_15m[cutoff]
        assert "20-hour table endpoint differs" in model.notes
    assert "12V25W" in catalog["CSB GP1272"].notes


def test_enersys_datasafe_hx400_verified_167_vpc_performance_table():
    catalog = {item.model: item for item in load_catalog()}
    model = catalog["EnerSys DataSafe 12HX400"]
    assert model.source_revision == "EMEA-EN-PD-DS-HX-HX-0223"
    assert model.source_url == "https://www.tescom-ups.com/ftp_files/ftp_document/akuler/enersys/datasafe_performance_data_emea-en-pd-ds-hx-hx-0223.pdf"
    assert len(model.constant_power_rows) == 7
    assert not model.discharge_current_rows
    assert {(r.runtime_minutes, r.end_voltage_per_cell): r.watts_per_block
            for r in model.constant_power_rows} == {
        (5, 1.67): 4332.6, (10, 1.67): 2990.4, (15, 1.67): 2287.2,
        (20, 1.67): 1876.8, (30, 1.67): 1389.6, (45, 1.67): 1020.0,
        (60, 1.67): 816.6,
    }
    assert "cutoff tables" in model.notes
    assert catalog["EnerSys DataSafe 12HX300"].constant_power_rows[0].watts_per_block == 1704
    assert catalog["EnerSys DataSafe 12HX300"].source_revision == "EMEA-EN-RS-DS-HX-0223"

def test_power_and_current_rows_agree_where_both_exist():
    """F-3 guard: where a model carries both row types at one duration, the
    power row must sit inside the current row's I×V envelope."""
    for model in load_catalog():
        # Match like-for-like evidence. Once a manufacturer publishes multiple
        # cutoffs at one duration, pairing by runtime alone can compare a power
        # point with an unrelated current cutoff and invent a false failure.
        currents = {(r.runtime_minutes, r.end_voltage_per_cell): r
                    for r in model.discharge_current_rows}
        for power in model.constant_power_rows:
            current = currents.get((power.runtime_minutes, power.end_voltage_per_cell))
            if current is None:
                continue
            cutoff = power.end_voltage_per_cell
            lower = current.current_a * model.cells_per_block * cutoff * 0.8
            upper = current.current_a * model.nominal_voltage * 1.25
            assert lower <= power.watts_per_block <= upper, (
                f"{model.model} {power.runtime_minutes} min: {power.watts_per_block} W outside "
                f"[{lower:.0f}, {upper:.0f}] W envelope of {current.current_a} A")
