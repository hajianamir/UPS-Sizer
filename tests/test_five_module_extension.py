"""Regression checks for the five additional electrical screening modules."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from phylax.core.ats import ATSInput, size_ats
from phylax.core.cable import CableInput, size_cable
from phylax.core.cable.sizing import effective_load_current
from phylax.core.capacitor import CapacitorInput, size_capacitor
from phylax.core.harmonic import HarmonicInput, design_filter, ieee519_limits
from phylax.core.transformer import TransformerInput, size_transformer
from phylax.core.workspace import load_workspace, save_workspace
from phylax.report.ats_report import export_ats_report
from phylax.report.cable_report import export_cable_report
from phylax.report.capacitor_report import export_capacitor_report
from phylax.report.harmonic_report import export_harmonic_report
from phylax.report.transformer_report import export_transformer_report
from phylax.validation.ats_rules import validate_ats
from phylax.validation.cable_rules import validate_cable
from phylax.validation.capacitor_rules import validate_capacitor
from phylax.validation.harmonic_rules import validate_harmonic
from phylax.validation.transformer_rules import validate_transformer

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_phylax_files_match_pre_extension_sha256_manifest():
    manifest = json.loads((ROOT / "research/frozen_baseline_sha256.json").read_text())
    for relative, expected in manifest["sha256"].items():
        # Windows checkouts may translate tracked LF text files to CRLF.
        # Compare canonical LF bytes so this source-integrity guard measures
        # content rather than the local Git line-ending policy.
        content = (ROOT / relative).read_bytes()
        if b"\0" not in content:
            content = content.replace(b"\r\n", b"\n")
        actual = hashlib.sha256(content).hexdigest()
        assert actual == expected, f"Frozen file changed: {relative}"


def test_new_catalogs_and_portable_installer_sources_are_included():
    catalog_names = {"cables.json", "transformers.json", "ats.json", "capacitors.json", "harmonic_spectra.json"}
    catalog_dir = ROOT / "phylax/catalogs"
    assert catalog_names <= {path.name for path in catalog_dir.glob("*.json")}
    for name in catalog_names:
        data = json.loads((catalog_dir / name).read_text())
        assert data.get("catalog_metadata"), name
    spec = (ROOT / "packaging/phylax.spec").read_text()
    assert '"catalogs"), "phylax/catalogs"' in spec  # package all current and added module catalogs
    package_data = (ROOT / "pyproject.toml").read_text()
    assert '"help/extension/*.html"' in package_data
    iss = (ROOT / "installer/phylax.iss").read_text()
    assert 'Source: "{#SourceDir}\\*"' in iss
    iss_code = "\n".join(line for line in iss.splitlines() if not line.lstrip().startswith(";"))
    assert "pyinstaller" not in iss_code.lower()
    workflow = (ROOT / ".github/workflows/windows-build.yml").read_text()
    assert "verify_installer.ps1" in workflow and "-PortableExe" in workflow
    smoke = (ROOT / "phylax/__main__.py").read_text()
    for key in ("cable", "transformer", "ats", "capacitor", "harmonic"):
        assert f'"{key}"' in smoke
    assert "save_workspace(workspace_path, **sections" in smoke


def test_new_module_reference_topics_are_available_in_the_offline_bundle():
    help_dir = ROOT / "phylax/help"
    topics = {"cable": "extension/cable-parameters.html", "transformer": "extension/transformer-parameters.html",
              "ats": "extension/ats-parameters.html", "capacitor": "extension/capacitor-parameters.html",
              "harmonic": "extension/harmonic-parameters.html"}
    viewer = (ROOT / "phylax/gui/help_viewer.py").read_text()
    spec = (ROOT / "packaging/phylax.spec").read_text()
    for module, topic in topics.items():
        assert (help_dir / topic).is_file()
        assert f'"{module}": "{topic}"' in viewer
    assert '"help"), "phylax/help"' in spec


def test_cable_load_basis_conversion_and_voltage_drop_selection():
    cfg = CableInput(circuit_type="ac_three", voltage_v=400, load_basis="kw", load_kw=62.3538,
                     power_factor=.9, length_m=20)
    assert effective_load_current(cfg) == pytest.approx(100.0, rel=1e-5)
    result = size_cable(cfg)
    assert result["load_current_a"] == pytest.approx(100.0, rel=1e-5)
    assert result["sizing_curve"] and result["schedule"][0]["size_mm2"] == result["selected_size_mm2"]
    assert result["steady_drop_v"] >= 0 and result["selected_size_mm2"] > 0
    with pytest.raises(ValidationError, match="Enter load power"):
        CableInput(load_basis="kw")
    with pytest.raises(ValidationError, match="Enter load apparent power"):
        CableInput(load_basis="kva")
    with pytest.raises(ValidationError, match="not both"):
        CableInput(motor_start_multiplier=6, motor_start_current_a=500)


def test_cable_single_phase_dc_and_buried_aluminium_cases():
    single = CableInput(circuit_type="ac_single", voltage_v=230, load_basis="kw", load_kw=23,
                        power_factor=.92, length_m=35)
    assert effective_load_current(single) == pytest.approx(23_000 / (230 * .92))
    dc = CableInput(circuit_type="dc_unipolar", voltage_v=250, load_basis="kva", load_kva=5,
                    conductor="aluminium", insulation="PVC", installation_method="D2",
                    ambient_c=0, grouped_circuits=12, soil_resistivity_k_m_w=.5,
                    motor_start_current_a=60)
    assert effective_load_current(dc) == pytest.approx(20)
    result = size_cable(dc)
    assert result["factors"]["soil"] == pytest.approx(1.35)
    assert result["factors"]["grouping"] == pytest.approx(.464)
    assert result["starting_current_a"] == 60
    assert any("Buried-cable" in warning for warning in result["warnings"])
    balanced = CableInput(circuit_type="dc_bipolar", voltage_v=500, load_basis="kw", load_kw=10)
    assert effective_load_current(balanced) == pytest.approx(20)
    assert size_cable(balanced)["steady_drop_v"] > 0


def test_cable_selection_failure_and_starting_failure_are_explicit():
    no_fit = size_cable(CableInput(load_current_a=100_000))
    assert no_fit["no_standard_size_available"] is True
    assert no_fit["ampacity_only_size_mm2"] is None
    assert validate_cable(no_fit)[1]
    start_fail = size_cable(CableInput(voltage_v=230, load_current_a=100,
                                      length_m=100_000, motor_start_multiplier=15))
    assert start_fail["starting_pass"] is False
    assert any("Starting voltage-drop" in warning for warning in start_fail["warnings"])


def test_transformer_demand_growth_derating_and_k_factor():
    cfg = TransformerInput(method="connected", loads=[{"name":"A", "kw":100, "power_factor":.8,
                                                       "demand_factor":1}], growth_pct=20,
                         ambient_c=40, altitude_m=1000, harmonics={5:1})
    result = size_transformer(cfg)
    assert result["demand_kva"] == pytest.approx(125)
    assert result["required_kva"] == pytest.approx(150)
    assert result["k_factor"] == pytest.approx(13)
    assert result["selected_kva"] >= result["required_kva"]
    special = size_transformer(cfg.model_copy(update={"harmonics":{25:3}}))
    assert special["special_transformer_required"] is True


def test_transformer_operating_kva_and_catalog_ceiling_warnings():
    operating = size_transformer(TransformerInput(method="operating", operating_kva=500,
                                                   operating_kw=None, ambient_c=100,
                                                   altitude_m=6000, source_short_circuit_mva=10))
    assert operating["demand_kva"] == 500
    assert operating["temperature_factor"] == .5
    assert operating["altitude_factor"] == .85
    assert operating["secondary_fault_ka"] > 0
    over_catalog = size_transformer(TransformerInput(method="operating", operating_kva=1e8,
                                                       operating_kw=None))
    assert over_catalog["selected_kva"] == max(__import__("phylax.core.transformer.sizing", fromlist=["load_transformer_catalog"]).load_transformer_catalog()["ratings_kva"])
    assert any("No standard rating" in warning for warning in over_catalog["warnings"])
    with pytest.raises(ValidationError, match="at least one load"):
        TransformerInput(method="connected", loads=[])
    with pytest.raises(ValidationError, match="exactly one"):
        TransformerInput(method="operating")


def test_ats_frame_uses_fault_withstand_when_catalog_has_candidate():
    result = size_ats(ATSInput(load_type="noncontinuous", load_current_a=400,
                               available_fault_ka=30, upstream_device="fuse"))
    assert result["required_current_a"] == pytest.approx(500)
    assert result["frame_a"] >= result["required_current_a"]
    assert result["wcr_ka"] >= result["fault_ka"]
    assert result["selection_pass"] is True
    over_limit = size_ats(ATSInput(available_fault_ka=500))
    assert over_limit["wcr_pass"] is False


def test_capacitor_correction_and_harmonic_resonance_screen():
    cfg = CapacitorInput(active_power_kw=100, initial_pf=.8, target_pf=.95,
                         short_circuit_mva=10, dominant_harmonics=[5])
    result = size_capacitor(cfg)
    expected = 100 * (__import__("math").tan(__import__("math").acos(.8)) -
                      __import__("math").tan(__import__("math").acos(.95)))
    assert result["required_kvar"] == pytest.approx(expected)
    assert result["selected_rated_kvar"] >= result["required_kvar"]
    assert any("Suggested detuned reactor" in warning for warning in result["warnings"])
    assert result["detuning_pct"] > 0
    assert size_capacitor(cfg.model_copy(update={"detuning_pct":7.0}))["detuning_pct"] == 7.0


def test_harmonic_filter_frequency_scan_and_compliance_results():
    cfg = HarmonicInput(spectrum_type="custom", harmonic_spectrum_pct={5:30, 7:15},
                        tuning_harmonic=5, capacitor_kvar=100)
    result = design_filter(cfg)
    assert result["tuning_present"] is True
    assert result["frequency_scan"] and result["post_filter_tdd_pct"] >= 0
    assert result["capacitance_f"] > 0 and result["inductance_h"] > 0
    absent = design_filter(cfg.model_copy(update={"tuning_harmonic":11}))
    assert absent["tuning_present"] is False


def test_harmonic_high_pass_and_ieee519_threshold_branches():
    for voltage, ratio, thdv in ((1000, 5, 8), (69000, 50, 5),
                                 (161000, 200, 2.5), (200000, 1200, 1.5)):
        assert ieee519_limits(voltage, ratio)["thdv_limit_pct"] == thdv
    custom = HarmonicInput(filter_type="high_pass", tuning_harmonic=7,
                           spectrum_type="vfd", thdv_limit_pct=1.2, tdd_limit_pct=3.4)
    result = design_filter(custom)
    assert result["filter_type"] == "high_pass"
    assert result["thdv_limit_pct"] == 1.2 and result["tdd_limit_pct"] == 3.4
    assert result["inductance_h"] > 0 and len(result["frequency_scan"]) == 50
    with pytest.raises(ValidationError, match="must contain"):
        HarmonicInput(spectrum_type="custom")
    with pytest.raises(ValidationError, match="nonnegative"):
        HarmonicInput(spectrum_type="custom", harmonic_spectrum_pct={5:-1})


def test_module_specific_export_validation_surfaces_risk_flags():
    cable = size_cable(CableInput(load_current_a=100000))
    transformer = size_transformer(TransformerInput(harmonics={25:10}))
    ats = size_ats(ATSInput(available_fault_ka=500))
    capacitor = size_capacitor(CapacitorInput(short_circuit_mva=20, dominant_harmonics=[5]))
    harmonic = design_filter(HarmonicInput(tuning_harmonic=2))
    assert validate_cable(cable)[1]
    assert validate_transformer(transformer)[1]
    assert validate_ats(ats)[1]
    assert validate_capacitor(capacitor)[1]
    assert validate_harmonic(harmonic)[1]
    for validator in (validate_cable, validate_transformer, validate_ats, validate_capacitor, validate_harmonic):
        assert validator(None)[0]


@pytest.mark.parametrize("exporter,module,cfg,engine", [
    (export_cable_report, "cable", CableInput(), size_cable),
    (export_transformer_report, "transformer", TransformerInput(), size_transformer),
    (export_ats_report, "ats", ATSInput(), size_ats),
    (export_capacitor_report, "capacitor", CapacitorInput(), size_capacitor),
    (export_harmonic_report, "harmonic", HarmonicInput(), design_filter),
])
def test_each_new_module_exports_pdf_and_xlsx(tmp_path, exporter, module, cfg, engine):
    result = engine(cfg)
    pdf = tmp_path / f"{module}.pdf"
    xlsx = tmp_path / f"{module}.xlsx"
    assert Path(exporter(pdf, "pdf", result)).stat().st_size > 500
    assert Path(exporter(xlsx, "xlsx", result)).stat().st_size > 500


def test_workspace_round_trip_retains_all_ten_module_sections(tmp_path):
    from phylax.core.charger_dc import ChargerInput
    from phylax.core.generator import GeneratorInput
    from phylax.core.motor import MotorInput
    from phylax.core.solar import SolarInput
    from phylax.core.sizing import SizingInput

    ups = SizingInput(project_name="Ten-module test", load_kva=10, output_power_factor=.9,
                      input_phases=1, output_phases=1, input_voltage=230, output_voltage=230,
                      module_kva=10, chemistry="VRLA/AGM", battery_model="CSB HR1234W",
                      inverter_efficiency=.92, ac_efficiency=.95, input_power_factor=.95,
                      dc_min_voltage=180, dc_max_voltage=480, end_voltage_per_cell=1.67,
                      max_charge_voltage_per_cell=2.35)
    generator = GeneratorInput(load_kva=100, power_factor=.8)
    charger = ChargerInput(dc_voltage_v=110, load_current_a=10, battery_ah=200, recharge_hours=8)
    solar = SolarInput(daily_energy_wh=8000, autonomy_days=1, system_voltage_v=48,
                       panel_model="Mono 400W template", battery_model="GEL 12V 200Ah template",
                       depth_of_discharge=.5, monthly_psh=[5.0])
    motor = MotorInput(project_name="Motor retained")
    new = {
        "cable": CableInput(project_name="Cable retained"),
        "transformer": TransformerInput(project_name="Transformer retained"),
        "ats": ATSInput(project_name="ATS retained"),
        "capacitor": CapacitorInput(project_name="Capacitor retained"),
        "harmonic": HarmonicInput(project_name="Harmonic retained"),
    }
    path = tmp_path / "ten-modules.phylax"
    save_workspace(path, ups=ups.model_dump(mode="json"), generator=generator.model_dump(mode="json"),
                   charger=charger.model_dump(mode="json"), solar=solar.model_dump(mode="json"),
                   motor=motor.model_dump(mode="json"),
                   **{key: model.model_dump(mode="json") for key, model in new.items()})
    restored = load_workspace(path)["modules"]
    assert set(restored) == {"ups", "generator", "charger", "solar", "motor", *new}
    for key, model in new.items():
        assert restored[key].project_name == model.project_name
    assert restored["motor"].project_name == "Motor retained"
