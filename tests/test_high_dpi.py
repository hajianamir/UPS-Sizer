"""High-DPI contract: fractional scales render from full-resolution art.

Qt maps each pixmap back to logical pixels via its device-pixel ratio, so
125/150/200% displays stay crisp as long as every backing store is
``round(size * dpr)`` physical pixels. These tests pin the raster sizes at
the four acceptance scales plus the pass-through rounding policy hook in the
entry point.
"""
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from phylax.gui import icons

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("dpr", (1.0, 1.25, 1.5, 2.0))
@pytest.mark.parametrize("name", ("calculate", "ups", "generator", "charger", "solar", "warning"))
def test_icon_backing_store_matches_scale(qtbot, name, dpr):
    pixmap = icons.pixmap(name, 18, "#0C6E88", dpr)
    assert pixmap.size().width() == round(18 * dpr)
    assert pixmap.size().height() == round(18 * dpr)
    assert pixmap.devicePixelRatio() == dpr
    assert not pixmap.isNull()


def test_cached_icon_ships_standard_and_retina_variants(qtbot):
    icon = icons.icon("calculate")
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    assert (18, 18) in sizes
    assert (36, 36) in sizes


def test_module_icons_render_for_every_module(qtbot):
    from phylax.gui.shell import MODULES

    for key, _, _ in MODULES:
        assert not icons.module_icon(key, 20).isNull(), key


def test_entry_point_requests_passthrough_fractional_scaling():
    # Static pin: rounding must be configured before the QApplication exists.
    source = (ROOT / "phylax" / "__main__.py").read_text(encoding="utf-8")
    assert "HighDpiScaleFactorRoundingPolicy.PassThrough" in source
    assert "AA_EnableHighDpiScaling" in source


def test_application_accepts_fractional_scale_queries(qtbot):
    app = QApplication.instance()
    assert app is not None
    # Offscreen reports 1.0; the assertion is that the query path works and
    # our art is scale-parameterized (pinned above), not that CI is HiDPI.
    assert app.devicePixelRatio() >= 1.0
