"""Visual-regression contract: coarse layout/theme signatures per module.

Each case renders the real shell (fresh subprocess per scale factor, since
Qt only reads ``QT_SCALE_FACTOR`` at startup), reduces the screenshot to a
48x30 grayscale signature, and compares it against the committed baseline in
``tests/baselines`` with a mean-absolute-difference tolerance.

The comparison is deliberately coarse: it is sensitive to theme flips,
missing panels, and broken layouts, but blind to font rasterization
differences between Linux CI and Windows (measured below: a full UI-font
swap moves the signature far less than the tolerance, while a light/dark
flip moves it several times further).

Regenerate baselines with ``PHYLAX_UPDATE_SNAPSHOTS=1 pytest tests/test_snapshots.py``
and review the PNG diff before committing.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from phylax.gui.theme.manager import DARK_THEME_KEY, THEME_MODE_KEY, ThemeManager

ROOT = Path(__file__).resolve().parent.parent
BASELINES = Path(__file__).resolve().parent / "baselines"
SIGNATURE_SIZE = (48, 30)
#: Tolerance on mean abs pixel difference (0..1). Calibrated in
#: test_snapshot_metric_calibration: font swaps score < 0.03, theme flips > 0.20.
TOLERANCE = 0.10

CASES = (
    ("ups", "light", "1.0"),
    ("ups", "dark", "1.0"),
    ("generator", "light", "1.0"),
    ("generator", "dark", "1.0"),
    ("ups", "light", "1.5"),
    ("generator", "dark", "1.5"),
)


def _signature(png: Path) -> list[float]:
    from PIL import Image

    with Image.open(png) as image:
        small = image.convert("L").resize(SIGNATURE_SIZE)
        return [value / 255.0 for value in small.tobytes()]


def _distance(first: list[float], second: list[float]) -> float:
    return sum(abs(a - b) for a, b in zip(first, second)) / len(first)


def _capture(module: str, theme: str, scale: str, outpath: Path) -> None:
    env = dict(os.environ)
    env["QT_SCALE_FACTOR"] = scale
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["MPLBACKEND"] = "QtAgg"
    if "LD_LIBRARY_PATH" in env:  # keep the sandbox Qt stub shims, if any
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH"]
    completed = subprocess.run(
        [sys.executable, str(ROOT / "tests" / "_snapshot_capture.py"), module, theme, str(outpath)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=240)
    assert completed.returncode == 0, completed.stderr[-2000:]


def _check_or_update(case: str, rendered: Path) -> None:
    baseline = BASELINES / f"{case}.png"
    if os.environ.get("PHYLAX_UPDATE_SNAPSHOTS") == "1":
        BASELINES.mkdir(parents=True, exist_ok=True)
        rendered.replace(baseline)
        pytest.skip(f"baseline {case} regenerated")
    assert baseline.is_file(), f"missing baseline {baseline} (run with PHYLAX_UPDATE_SNAPSHOTS=1)"
    distance = _distance(_signature(rendered), _signature(baseline))
    assert distance <= TOLERANCE, f"{case}: signature drift {distance:.4f} > {TOLERANCE}"


@pytest.mark.parametrize("module,theme,scale", CASES)
def test_shell_snapshot_matches_baseline(tmp_path, module, theme, scale):
    case = f"shell-{module}-{theme}-scale{scale.replace('.', 'p')}"
    rendered = tmp_path / f"{case}.png"
    _capture(module, theme, scale, rendered)
    _check_or_update(case, rendered)


def test_snapshot_metric_calibration(qtbot, tmp_path):
    """Prove the metric is blind to font swaps but catches theme flips."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from phylax.gui.shell import ShellWindow

    settings = QSettings("Phylax", "Phylax")
    saved_mode, saved_dark = settings.value(THEME_MODE_KEY), settings.value(DARK_THEME_KEY)
    try:
        manager = ThemeManager.instance()
        manager.set_mode("light")
        shell = ShellWindow()
        qtbot.addWidget(shell)
        shell.show()
        qtbot.waitExposed(shell)
        default_font = QApplication.instance().font()

        def grab_to(name: str) -> Path:
            path = tmp_path / name
            assert shell.grab().save(str(path))
            return path

        base = grab_to("base.png")
        QApplication.instance().setFont(QFont("DejaVu Sans", 10))
        shell._apply_theme()
        swapped = grab_to("swapped.png")
        QApplication.instance().setFont(default_font)
        manager.set_mode("dark")
        shell._apply_theme()
        dark = grab_to("dark.png")
    finally:
        QApplication.instance().setFont(QFont("Segoe UI", 10))
        if saved_mode is None:
            settings.remove(THEME_MODE_KEY)
        else:
            settings.setValue(THEME_MODE_KEY, saved_mode)
        if saved_dark is None:
            settings.remove(DARK_THEME_KEY)
        else:
            settings.setValue(DARK_THEME_KEY, saved_dark)
        ThemeManager.instance().apply_baseline()

    font_swap = _distance(_signature(base), _signature(swapped))
    theme_flip = _distance(_signature(base), _signature(dark))
    assert font_swap < TOLERANCE / 2, f"font swap too visible: {font_swap:.4f}"
    assert theme_flip > TOLERANCE * 2, f"theme flip not detected: {theme_flip:.4f}"
