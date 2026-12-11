"""Bundled display/monospace fonts (Inter + JetBrains Mono, OFL-licensed).

Both faces ship as variable TTFs in ``phylax/gui/resources/fonts`` and are
registered with Qt at startup via :func:`load_bundled_fonts`. There is no
runtime download: if the files are missing (or registration fails) every
stylesheet falls back to Segoe UI / Consolas stacks, so the UI stays usable.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFontDatabase

from ..icons import resource_dir

INTER_FAMILY = "Inter"
MONO_FAMILY = "JetBrains Mono"

_FONT_FILES = ("Inter-var.ttf", "JetBrainsMono-var.ttf")

_loaded: bool | None = None


def fonts_dir() -> Path:
    return resource_dir("fonts")


def load_bundled_fonts() -> dict[str, bool]:
    """Register the bundled variable fonts; return per-family success flags."""
    global _loaded
    results: dict[str, bool] = {}
    for filename, family in zip(_FONT_FILES, (INTER_FAMILY, MONO_FAMILY)):
        path = fonts_dir() / filename
        font_id = QFontDatabase.addApplicationFont(str(path)) if path.is_file() else -1
        results[family] = font_id != -1
    if all(results.values()):
        _loaded = True
    elif not any(results.values()):
        _loaded = False
    else:  # pragma: no cover - partial installs cannot happen from our bundle
        _loaded = None
    return results


def bundled_fonts_available() -> bool:
    """Best-effort check used by tests: families registered or files present."""
    families = set(QFontDatabase.families())
    if INTER_FAMILY in families and MONO_FAMILY in families:
        return True
    return all((fonts_dir() / name).is_file() for name in _FONT_FILES)
