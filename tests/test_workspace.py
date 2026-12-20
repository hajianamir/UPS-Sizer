"""Tests for .phylax multi-module workspace serialization."""
import json

import pytest
from pydantic import ValidationError

from phylax.core.charger_dc import ChargerInput
from phylax.core.generator import GeneratorInput
from phylax.core.motor import MotorInput
from phylax.core.solar import SolarInput
from phylax.core.workspace import WORKSPACE_VERSION, load_workspace, save_workspace


def _generator_inputs():
    return GeneratorInput(load_kva=100, power_factor=0.8).model_dump(mode="json")


def _charger_inputs():
    return ChargerInput(dc_voltage_v=110, load_current_a=10, battery_ah=200,
                        recharge_hours=8).model_dump(mode="json")


def _solar_inputs():
    return SolarInput(daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
                      panel_model="Mono 400W template", battery_model="GEL 12V 200Ah template",
                      depth_of_discharge=0.5, monthly_psh=[5.0]).model_dump(mode="json")


def test_round_trip_all_present_sections(tmp_path):
    path = tmp_path / "project.phylax"
    save_workspace(path, generator=_generator_inputs(), charger=_charger_inputs(),
                   solar=_solar_inputs(), metadata={"note": "test"})
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["format"] == "Phylax.workspace"
    assert document["version"] == WORKSPACE_VERSION
    assert document["modules"]["ups"] is None
    loaded = load_workspace(path)
    assert loaded["metadata"] == {"note": "test"}
    assert loaded["modules"]["generator"].load_kva == 100
    assert loaded["modules"]["charger"].dc_voltage_v == 110
    assert loaded["modules"]["solar"].daily_energy_wh == 8000


def test_null_and_unknown_sections_are_skipped(tmp_path):
    path = tmp_path / "partial.phylax"
    path.write_text(json.dumps({"format": "Phylax.workspace", "version": 1,
                                "modules": {"ups": None, "generator": _generator_inputs(),
                                            "future_module": {"x": 1}}, "metadata": {}}), encoding="utf-8")
    loaded = load_workspace(path)
    assert sorted(loaded["modules"]) == ["generator"]


def test_invalid_documents_are_rejected(tmp_path):
    upsproj = tmp_path / "project.upsproj"
    upsproj.write_text(json.dumps({"format": "Phylax.project", "version": 2, "inputs": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Not a Phylax workspace"):
        load_workspace(upsproj)
    bad_version = tmp_path / "bad.phylax"
    bad_version.write_text(json.dumps({"format": "Phylax.workspace", "version": 99, "modules": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported workspace version"):
        load_workspace(bad_version)
    bad_inputs = tmp_path / "bad_inputs.phylax"
    bad_inputs.write_text(json.dumps(
        {"format": "Phylax.workspace", "version": 1, "modules": {"charger": {"dc_voltage_v": -5}},
         "metadata": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid charger inputs"):
        load_workspace(bad_inputs)


def test_legacy_powersizer_format_still_loads(tmp_path):
    path = tmp_path / "legacy.powersizer"
    path.write_text(json.dumps({"format": "PowerSizer.workspace", "version": 1,
                                "modules": {"generator": _generator_inputs()}, "metadata": {}}), encoding="utf-8")
    assert load_workspace(path)["modules"]["generator"].load_kva == 100


def test_save_validates_sections(tmp_path):
    with pytest.raises(Exception, match="load"):
        save_workspace(tmp_path / "x.phylax", generator={"load_kw": -1})


def test_motor_workspace_section_round_trips_and_validates(tmp_path):
    path = tmp_path / "motor.phylax"
    motor = MotorInput(project_name="Workspace motor", application="belt-conveyor")
    save_workspace(path, motor=motor)
    restored = load_workspace(path)
    assert restored["modules"]["motor"] == motor
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["modules"]["motor"]["project_name"] == "Workspace motor"
    with pytest.raises(ValidationError):
        save_workspace(tmp_path / "invalid.phylax", motor={"voltage_v": -1})
