"""Regression proof for the pinned UPS state and explicitly reviewed fixes.

The frozen baseline in ``ups_frozen_baseline.json`` records the historical
UPS engine/GUI/help/catalog/test hashes. Deliberate calculation-audit fixes
must keep those original hashes and add an exact current hash plus rationale
under ``approved_audit_remediations``; unapproved drift still fails this test.
"""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_frozen_ups_files_are_byte_identical():
    baseline = json.loads((ROOT / "tests" / "ups_frozen_baseline.json").read_text(encoding="utf-8"))
    assert baseline["generated_from_commit"] == "92a49acbfa659317d321dfed2f1ef5f77c13efad"
    mismatched = []
    approved = baseline.get("approved_audit_remediations", {})
    for relative, original_hash in baseline["files"].items():
        content = (ROOT / relative).read_bytes()
        if not relative.endswith((".ico", ".chm")):
            # Line-ending insensitive: Windows checkouts may use CRLF.
            content = content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        actual = hashlib.sha256(content).hexdigest()
        entry = approved.get(relative)
        expected = entry["current_sha256"] if entry else original_hash
        if actual != expected:
            mismatched.append(relative)
    for relative, entry in approved.items():
        assert relative in baseline["files"]
        assert entry.get("previous_sha256") == baseline["files"][relative]
        assert len(entry.get("current_sha256", "")) == 64 and entry.get("reason")
    assert not mismatched, f"Frozen UPS files were modified without an exact approved audit hash: {mismatched}"


def test_acceptance_scenario_a_golden_results(qtbot):
    """3-phase 400 V, 200 kVA, 1 h autonomy, EnerSys DataSafe, transformer-based, 18-pulse."""
    from phylax.gui.main_window import MainWindow

    window = MainWindow(); qtbot.addWidget(window)
    window.fields["kva"].setValue(200)
    window.fields["hours"].setValue(1)
    window.fields["minutes"].setValue(0)
    window.fields["model"].setCurrentText("EnerSys \u2014 EnerSys DataSafe 12HX400")
    window.fields["topology_preference"].setCurrentIndex(window.fields["topology_preference"].findData("transformer-based"))
    window.fields["pulses_preference"].setCurrentIndex(window.fields["pulses_preference"].findData("18"))
    window.calculate()
    assert window.results is not None
    battery = window.results["battery"]
    ups = window.results["ups_selection"]
    assert battery["selected"]["model"] == "EnerSys DataSafe 12HX400"
    assert (battery["series_blocks"], battery["parallel_strings"], battery["total_blocks"]) == (38, 11, 418)
    # Floats use approx: correctly-rounded IEEE ops are identical everywhere,
    # but fractional-power libm routines can differ by 1 ulp across platforms.
    assert battery["installed_ah_per_string"] == pytest.approx(1001.0)
    assert battery["sizing_method"] == "energy-peukert"
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] == pytest.approx(62.82087492498056)
    assert ups["status"] == "frame-screen-only"
    assert ups["selected"]["module_kva"] == pytest.approx(200.0)
    assert ups["selected"]["total_modules"] == 1
    assert ups["selected"]["installed_kva"] == pytest.approx(200.0)
    assert ups["selected"]["normal_load_pct"] == pytest.approx(100.0)
    assert ups["selected"]["post_failure_load_pct"] == pytest.approx(100.0)
    assert ups["selected"]["module_kw"] == pytest.approx(180.0)
    assert ups["selected"]["post_failure_load_kw_pct"] == pytest.approx(100.0)
    assert ups["selected"]["governing_capacity"] == "kW"
    assert ups["selected"]["site_derating"]["combined_factor"] == pytest.approx(1.0)
    assert ups["demand"]["design_load_kva"] == pytest.approx(200.0)
    assert ups["demand"]["design_load_kw"] == pytest.approx(180.0)
    assert window.results["inputs"]["topology"] == "transformer-based"
    assert window.results["inputs"]["pulses"] == 18
    assert len(window.results["warnings"]) == 12
    assert len(window.results["calculations"]) == 22
