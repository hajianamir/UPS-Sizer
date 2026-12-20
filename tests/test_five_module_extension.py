"""Regression checks for the five additional electrical screening modules."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from phylax.core.ats import ATSInput, size_ats
from phylax.core.cable import CableInput, load_cable_catalog, size_cable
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


def test_frozen_phylax_files_match_pre_extension_manifest_or_approved_audit_remediation():
    manifest = json.loads((ROOT / "research/frozen_baseline_sha256.json").read_text())
    approved = manifest.get("approved_audit_remediations", {})
    for relative, expected in manifest["sha256"].items():
        # Windows checkouts may translate tracked LF text files to CRLF.
        # Compare canonical LF bytes so this source-integrity guard measures
        # content rather than the local Git line-ending policy.
        content = (ROOT / relative).read_bytes()
        if b"\0" not in content:
            content = content.replace(b"\r\n", b"\n")
        actual = hashlib.sha256(content).hexdigest()
        if actual != expected:
            entry = approved.get(relative)
            assert (
                entry and entry.get("sha256") == actual and entry.get("reason")
            ), f"Frozen file changed without an exact approved audit remediation: {relative}"
    for relative, entry in approved.items():
        assert relative in manifest["sha256"], f"Approved path lacks a recorded original hash: {relative}"
        assert entry.get("reason") and len(entry.get("sha256", "")) == 64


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
    with pytest.raises(ValidationError, match="not a valid load basis for DC"):
        CableInput(circuit_type="dc_unipolar", load_basis="kva", load_kva=5)
    with pytest.raises(ValidationError, match="not both"):
        CableInput(motor_start_multiplier=6, motor_start_current_a=500)


def test_cable_single_phase_dc_and_buried_aluminium_cases():
    single = CableInput(circuit_type="ac_single", voltage_v=230, load_basis="kw", load_kw=23,
                        power_factor=.92, length_m=35)
    assert effective_load_current(single) == pytest.approx(23_000 / (230 * .92))
    dc = CableInput(circuit_type="dc_unipolar", voltage_v=250, load_basis="kw", load_kw=5,
                    conductor="aluminium", insulation="PVC", installation_method="D2",
                    ambient_c=0, grouped_circuits=12, soil_resistivity_k_m_w=.5,
                    motor_start_current_a=60)
    assert effective_load_current(dc) == pytest.approx(20)
    result = size_cable(dc)
    assert result["factors"]["soil"] == pytest.approx(1.35)
    assert result["factors"]["grouping"] == pytest.approx(.464)
    assert result["starting_current_a"] == 60
    assert any("Buried-cable" in warning for warning in result["warnings"])
    balanced = CableInput(circuit_type="dc_bipolar", voltage_v=500, load_basis="kw", load_kw=10,
                          length_m=100)
    assert effective_load_current(balanced) == pytest.approx(20)
    bipolar = size_cable(balanced)
    assert bipolar["steady_drop_v"] == pytest.approx(
        2 * bipolar["load_current_a"] * balanced.length_m / 1000
        * next(row for row in load_cable_catalog()["sizes"]
               if row["mm2"] == bipolar["selected_size_mm2"])["r_cu_ohm_km_at_90c"])
    # A two-wire DC circuit has the same round-trip conductor factor whether
    # described as unipolar return or bipolar (+/-); length is one-way route.
    unipolar = size_cable(balanced.model_copy(update={"circuit_type": "dc_unipolar"}))
    assert bipolar["steady_drop_v"] == pytest.approx(unipolar["steady_drop_v"])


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
    assert result["transformer_impedance_ohm_equivalent"] == pytest.approx(
        .0575 * 400**2 / (result["selected_kva"] * 1000))
    assert "zero (infinite bus)" in result["source_impedance_basis"]
    assert any("Source short-circuit MVA was not provided" in warning for warning in result["warnings"])
    special = size_transformer(cfg.model_copy(update={"harmonics":{25:3}}))
    assert special["special_transformer_required"] is True


def test_transformer_phase_basis_controls_secondary_current_and_fault_screen():
    one_phase = size_transformer(TransformerInput(
        method="operating", operating_kva=100, operating_kw=None, phases=1,
        growth_pct=0, ambient_c=40, altitude_m=0, primary_voltage_v=2300,
        secondary_voltage_v=230, impedance_pct=5, source_short_circuit_mva=10,
    ))
    three_phase = size_transformer(TransformerInput(
        method="operating", operating_kva=100, operating_kw=None, phases=3,
        growth_pct=0, ambient_c=40, altitude_m=0, primary_voltage_v=11000,
        secondary_voltage_v=400, impedance_pct=5, source_short_circuit_mva=10,
    ))
    assert one_phase["selected_kva"] == 100
    assert one_phase["secondary_rated_current_a"] == pytest.approx(100_000 / 230)
    assert one_phase["transformer_impedance_ohm_equivalent"] == pytest.approx(.05 * 230**2 / 100_000)
    assert one_phase["schedule"][0]["phases"] == 1
    assert any("single-phase fault screen" in warning for warning in one_phase["warnings"])
    assert three_phase["secondary_rated_current_a"] == pytest.approx(100_000 / (math.sqrt(3) * 400))


def test_transformer_operating_kva_and_catalog_ceiling_warnings():
    operating = size_transformer(TransformerInput(method="operating", operating_kva=500,
                                                   operating_kw=None, ambient_c=100,
                                                   altitude_m=6000, source_short_circuit_mva=10))
    assert operating["demand_kva"] == 500
    assert operating["temperature_factor"] == .5
    assert operating["altitude_factor"] == .85
    assert operating["secondary_fault_ka"] > 0
    assert "User-entered 3-phase-basis source short-circuit MVA" in operating["source_impedance_basis"]
    assert operating["source_impedance_pu_on_transformer_base"] == pytest.approx(
        operating["selected_kva"] / (10 * 1000))
    over_catalog = size_transformer(TransformerInput(method="operating", operating_kva=1e8,
                                                       operating_kw=None))
    assert over_catalog["selected_kva"] == max(__import__("phylax.core.transformer.sizing", fromlist=["load_transformer_catalog"]).load_transformer_catalog()["ratings_kva"])
    assert over_catalog["selected_rating_meets_requirement"] is False
    assert over_catalog["capacity_screen_status"] == "exceeds_catalog_range"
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
    assert result["poles_pass"] is True
    assert result["selection_pass"] is True
    over_limit = size_ats(ATSInput(available_fault_ka=500))
    assert over_limit["wcr_pass"] is False


def test_ats_fails_closed_when_catalog_frame_does_not_support_requested_poles():
    cfg = ATSInput(load_current_a=100, poles=4)
    catalog = {"frames": [{"frame_a": 100, "poles": [2, 3],
                            "wcr_breaker_ka": 10, "wcr_fuse_ka": 10}]}
    result = size_ats(cfg, catalog)
    assert result["poles_pass"] is False
    assert result["selection_pass"] is False
    assert any("4-pole" in warning for warning in result["warnings"])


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
    low_voltage = size_capacitor(cfg.model_copy(update={
        "capacitor_rated_voltage_v":480, "dominant_harmonics":[], "detuning_pct":0}))
    assert low_voltage["selected_rated_kvar"] == 75
    assert low_voltage["actual_kvar"] >= low_voltage["required_kvar"]
    assert low_voltage["pass"] is True
    detuned = size_capacitor(cfg.model_copy(update={
        "capacitor_rated_voltage_v":480, "detuning_pct":7.0}))
    assert detuned["actual_kvar"] == pytest.approx(
        detuned["selected_rated_kvar"] * (400 / 480) ** 2 / (1 - .07))
    assert detuned["capacitor_element_kvar"] == pytest.approx(
        detuned["actual_kvar"] / (1 - .07))


def test_capacitor_bank_snap_does_not_accept_a_small_kvar_shortfall():
    from phylax.core.capacitor.sizing import load_capacitor_catalog
    import math

    cfg = CapacitorInput(active_power_kw=100, initial_pf=.8, target_pf=.95,
                         voltage_v=400, capacitor_rated_voltage_v=400,
                         frequency_hz=50, capacitor_rated_frequency_hz=50,
                         detuning_pct=0, dominant_harmonics=[])
    required = cfg.active_power_kw * (math.tan(math.acos(cfg.initial_pf))
                                      - math.tan(math.acos(cfg.target_pf)))
    catalog = load_capacitor_catalog()
    catalog["ratings_kvar"] = [required - 5e-10, required + 1]
    result = size_capacitor(cfg, catalog)
    assert result["selected_rated_kvar"] == required + 1
    assert result["actual_kvar"] >= required
    assert result["pass"] is True


def test_harmonic_filter_frequency_scan_and_compliance_results():
    cfg = HarmonicInput(spectrum_type="custom", harmonic_spectrum_pct={5:30, 7:15},
                        tuning_harmonic=5, capacitor_kvar=100)
    result = design_filter(cfg)
    assert result["tuning_present"] is True
    assert result["frequency_scan"] and result["post_filter_tdd_pct"] >= 0
    assert result["capacitance_f"] > 0 and result["inductance_h"] > 0
    actual_resonance_hz = 1 / (2 * __import__("math").pi
                               * (result["inductance_h"] * result["capacitance_f"]) ** .5)
    assert actual_resonance_hz == pytest.approx(result["tuning_frequency_hz"], rel=1e-12)
    absent = design_filter(cfg.model_copy(update={"tuning_harmonic":11}))
    assert absent["tuning_present"] is False


def test_harmonic_limit_comparison_rejects_a_sub_picopercent_excess():
    cfg = HarmonicInput(
        spectrum_type="custom", harmonic_spectrum_pct={3: 10},
        fundamental_current_a=100, maximum_demand_current_a=100,
        capacitor_kvar=50, thdv_limit_pct=20, tdd_limit_pct=100,
    )
    baseline = design_filter(cfg)
    order = 3
    current_limit = baseline["individual_current_limits_pct_il"][order]
    scan_row = next(row for row in baseline["frequency_scan"] if row["order"] == order)
    share = scan_row["grid_current_a"] / 10
    cfg.harmonic_spectrum_pct = {order: (current_limit + 5e-13) / share}
    result = design_filter(cfg)
    assert result["individual_current_harmonics_pct_il"][order] > current_limit
    assert result["individual_current_order_pass"][order] is False
    assert result["current_pass"] is False

    voltage_baseline = design_filter(HarmonicInput(
        spectrum_type="custom", harmonic_spectrum_pct={order: 10},
        fundamental_current_a=100, maximum_demand_current_a=100,
        capacitor_kvar=50, thdv_limit_pct=20, tdd_limit_pct=100,
    ))
    voltage_limit = voltage_baseline["ieee519_limits"]["individual_voltage_limit_pct"]
    voltage_row = next(row for row in voltage_baseline["frequency_scan"] if row["order"] == order)
    voltage_scale = voltage_row["voltage_distortion_pct"] / 10
    voltage_cfg = HarmonicInput(
        spectrum_type="custom", harmonic_spectrum_pct={order: (voltage_limit + 5e-13) / voltage_scale},
        fundamental_current_a=100, maximum_demand_current_a=100,
        capacitor_kvar=50, thdv_limit_pct=20, tdd_limit_pct=100,
    )
    voltage_result = design_filter(voltage_cfg)
    assert voltage_result["individual_voltage_harmonics_pct"][order] > voltage_limit
    assert voltage_result["individual_voltage_order_pass"][order] is False


def test_harmonic_individual_current_limits_are_part_of_pass_result():
    # A single 4th harmonic at 4.5% of IL remains below the 5% TDD limit,
    # but IEEE 519-2022 limits even orders through h=6 to 50% of the
    # corresponding individual table value (2% in this Isc/IL band).
    result = design_filter(HarmonicInput(
        spectrum_type="custom", harmonic_spectrum_pct={4: 4.5},
        fundamental_current_a=10_000, maximum_demand_current_a=10_000,
        short_circuit_mva=1, capacitor_kvar=.1, tuning_harmonic=5))
    assert result["post_filter_tdd_pct"] < result["tdd_limit_pct"]
    assert result["tdd_pass"] is True
    assert result["individual_current_harmonics_pct_il"][4] > 2
    assert result["individual_current_limits_pct_il"][4] == pytest.approx(2)
    assert result["individual_current_pass"] is False
    assert result["current_pass"] is False
    assert result["pass"] is False


def test_harmonic_high_pass_and_ieee519_threshold_branches():
    for voltage, ratio, thdv in ((1000, 5, 8), (69000, 50, 5),
                                 (161000, 200, 2.5), (200000, 1200, 1.5)):
        assert ieee519_limits(voltage, ratio)["thdv_limit_pct"] == thdv
    low_voltage = ieee519_limits(400, 10)
    medium_voltage = ieee519_limits(100_000, 10)
    transmission_voltage = ieee519_limits(200_000, 10)
    assert low_voltage["current_bands_pct"] == (4.0, 2.0, 1.5, .6, .3)
    assert low_voltage["tdd_limit_pct"] == 5.0
    assert medium_voltage["current_bands_pct"] == (2.0, 1.0, .75, .3, .15)
    assert medium_voltage["tdd_limit_pct"] == 2.5
    assert transmission_voltage["current_bands_pct"] == (1.0, .5, .38, .15, .1)
    assert transmission_voltage["tdd_limit_pct"] == 1.5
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
