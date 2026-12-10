"""Regression proof that the accepted UPS module was not modified.

The four-module extension embeds the UPS GUI in a navigation shell and adds
new generator/charger/solar modules. The UPS calculation engine, GUI, help,
catalogs, and existing tests must remain byte-identical to the accepted
branch state recorded in ``ups_frozen_baseline.json`` (``__main__.py`` is the
only UPS-side file allowed to change: it now launches the shell).
"""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_frozen_ups_files_are_byte_identical():
    baseline = json.loads((ROOT / "tests" / "ups_frozen_baseline.json").read_text(encoding="utf-8"))
    assert baseline["generated_from_commit"] == "b5dd062437f12122b11614ba380d7034d420c873"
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
    from ups_sizer.gui.main_window import MainWindow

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
    assert ups["demand"]["design_load_kva"] == pytest.approx(200.0)
    assert ups["demand"]["design_load_kw"] == pytest.approx(180.0)
    assert window.results["inputs"]["topology"] == "transformer-based"
    assert window.results["inputs"]["pulses"] == 18
    assert len(window.results["warnings"]) == 12
