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
        assert model.data_status in {"manufacturer-transcribed", "engineering-template", "user-imported"}
        if model.data_status == "manufacturer-transcribed":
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


def test_power_and_current_rows_agree_where_both_exist():
    """F-3 guard: where a model carries both row types at one duration, the
    power row must sit inside the current row's I×V envelope."""
    for model in load_catalog():
        currents = {r.runtime_minutes: r for r in model.discharge_current_rows}
        for power in model.constant_power_rows:
            current = currents.get(power.runtime_minutes)
            if current is None:
                continue
            cutoff = min(power.end_voltage_per_cell, current.end_voltage_per_cell)
            lower = current.current_a * model.cells_per_block * cutoff * 0.8
            upper = current.current_a * model.nominal_voltage * 1.25
            assert lower <= power.watts_per_block <= upper, (
                f"{model.model} {power.runtime_minutes} min: {power.watts_per_block} W outside "
                f"[{lower:.0f}, {upper:.0f}] W envelope of {current.current_a} A")
