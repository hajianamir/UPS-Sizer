"""Regression proof that the UPS module matches its pinned, reviewed state.

The frozen baseline in ``ups_frozen_baseline.json`` pins the UPS calculation
engine, GUI, help, catalogs and tests byte-for-byte. The calculation audit
of 2026-12-10 intentionally changed the pinned state (kVA+kW frame screen,
site derating, overload envelope, battery-screen disclosures, report rows);
the re-pinned hashes below record that reviewed state, and
``research/engineering_notes.md`` carries the before/after justification for
every numeric change. Any further modification must re-pin with the same
documented justification.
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
    for relative, expected in baseline["files"].items():
        content = (ROOT / relative).read_bytes()
        if not relative.endswith((".ico", ".chm")):
            # Line-ending insensitive: Windows checkouts may use CRLF.
            content = content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        actual = hashlib.sha256(content).hexdigest()
        if actual != expected:
            mismatched.append(relative)
    assert not mismatched, f"Frozen UPS files were modified: {mismatched}"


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
    assert (battery["series_blocks"], battery["parallel_strings"], battery["total_blocks"]) == (38, 12, 456)
    # Floats use approx: correctly-rounded IEEE ops are identical everywhere,
    # but fractional-power libm routines can differ by 1 ulp across platforms.
    assert battery["installed_ah_per_string"] == pytest.approx(1092.0)
    assert battery["sizing_method"] == "energy-peukert"
    assert window.results["runtime"]["minutes_by_load_percent"]["100"] == pytest.approx(63.079072560928736)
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
    assert len(window.results["warnings"]) == 13
    assert len(window.results["calculations"]) == 22
