"""Bundled Lucide (ISC) icon loading with theme recoloring.

Icons live as 24x24 stroke SVGs in ``phylax/gui/resources/icons`` and use
``stroke="currentColor"``. :func:`icon` recolors the ``currentColor`` token to
the requested theme color, rasterizes at the requested logical size times the
device-pixel ratio, and caches aggressively so repeated lookups are free.

Nothing here touches the network or ships binary assets: the SVGs are plain
text bundled by the PyInstaller ``phylax/gui/resources`` datas entry.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..core.paths import bundled_path

#: Canonical icon names shipped in resources/icons (no extension).
ICON_NAMES = (
    "ups", "generator", "charger", "solar",
    "save", "load", "export-pdf", "export-excel", "reset", "calculate",
    "settings", "sun", "moon", "auto", "theme",
    "chevron-down", "chevron-right", "check", "warning", "error", "info",
    "close", "menu", "panel-left", "help",
)

_FALLBACK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
    'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round">'
    '<rect x="4" y="4" width="16" height="16" rx="4"/>'
    '<circle cx="12" cy="12" r="2.5"/></svg>'
)


def resource_dir(*parts: str) -> Path:
    """Resolve a ``phylax/gui/resources/...`` directory.

    Prefers the PyInstaller bundle layout (``_MEIPASS/phylax/gui/...``) and
    falls back to the source tree, so icons and fonts resolve identically in
    development, in tests, and inside the frozen executable.
    """
    bundled = Path(bundled_path("phylax", "gui", "resources", *parts))
    if bundled.is_dir():
        return bundled
    return Path(__file__).resolve().parent / "resources" / Path(*parts)


def icons_dir() -> Path:
    return resource_dir("icons")


@lru_cache(maxsize=256)
def _svg_bytes(name: str, color: str) -> bytes:
    """Return the recolored SVG source for ``name`` (cached)."""
    path = icons_dir() / f"{name}.svg"
    if path.is_file():
        source = path.read_text(encoding="utf-8")
    else:  # pragma: no cover - every shipped name resolves; guards typos
        source = _FALLBACK_SVG
    return source.replace("currentColor", color).encode("utf-8")


def svg_source(name: str, color: str = "#000000") -> bytes:
    """Public accessor for the recolored SVG bytes (used by tests)."""
    return _svg_bytes(name, color)


def pixmap(name: str, size: int = 18, color: str = "#000000",
           device_pixel_ratio: float = 1.0) -> QPixmap:
    """Rasterize ``name`` to a ``size``-px pixmap at the given DPR.

    The backing store is ``round(size * dpr)`` physical pixels so icons stay
    crisp on 125/150/200% displays; Qt maps it back to ``size`` logical px.
    """
    physical = max(1, round(size * device_pixel_ratio))
    renderer = QSvgRenderer(QByteArray(_svg_bytes(name, color)))
    image = QImage(physical, physical, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()
    result = QPixmap.fromImage(image)
    result.setDevicePixelRatio(device_pixel_ratio)
    return result


@lru_cache(maxsize=256)
def _cached_icon(name: str, size: int, color: str) -> QIcon:
    icon = QIcon()
    # Ship 1x + 2x backing stores; Qt picks per-screen DPR automatically.
    for dpr in (1.0, 2.0):
        icon.addPixmap(pixmap(name, size, color, dpr))
    return icon


def icon(name: str, size: int = 18, color: str | None = None) -> QIcon:
    """Return a cached theme-aware :class:`QIcon` for ``name``.

    With ``color=None`` the icon keeps a neutral dark stroke and lets the
    widget palette recolor it via QSS (``QToolButton``/``QPushButton`` do not
    recolor pixmaps automatically, so callers that need theme tracking should
    pass the token color explicitly and refresh on theme change).
    """
    return _cached_icon(name, size, color or "#334155")


def themed_icon(name: str, mode: str, size: int = 18) -> QIcon:
    """Return ``name`` recolored with the mode's default icon tone."""
    from .theme.tokens import tokens_for

    tone = tokens_for(mode)["muted"] if mode == "dark" else "#334155"
    return _cached_icon(name, size, tone)


def module_icon(key: str, size: int = 18) -> QIcon:
    """Return the navigation icon for a module key (ups/generator/...)."""
    from .theme.tokens import SHARED

    accent = {
        "ups": SHARED["module_ups"],
        "generator": SHARED["module_generator"],
        "charger": SHARED["module_charger"],
        "solar": SHARED["module_solar"],
    }.get(key, "#334155")
    return _cached_icon(key if key in ICON_NAMES else "menu", size, str(accent))


def clear_caches() -> None:  # pragma: no cover - test helper seam
    _svg_bytes.cache_clear()
    _cached_icon.cache_clear()
