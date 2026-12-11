"""Dark-mode recolor pass for the in-app SLD / block diagrams.

The SLD generator (``phylax/diagrams/sld.py``) and the block-diagram renderer
(``phylax/diagrams/block_diagram.py``) emit light, print-ready SVG. Reports
keep that output verbatim; only the *on-screen* ``QSvgWidget`` preview is
recolored by :func:`recolor_svg` so dark mode stays readable.

The transform substitutes a fixed map of color literals (presentation
attributes, inline ``style`` attributes, and the SLD ``<style>`` block). It
never parses or rewrites geometry: ``tests/test_svg_geometry.py`` proves
every geometric attribute is byte-identical before and after recoloring.
"""
from __future__ import annotations

import re

#: Light literal -> dark literal. Keys are matched case-insensitively as
#: whole color tokens only (never inside longer hex literals, element names,
#: or text content) — see :func:`recolor_svg`.
LIGHT_TO_DARK: dict[str, str] = {
    "#eaf2f8": "#16272e",  # SLD box fill (built-in + graphviz)
    "#fef9e7": "#2c250e",  # SLD dc/warning fill
    "#2c3e50": "#c7d5db",  # SLD line/text (built-in + graphviz)
    "#b7950b": "#d9b62c",  # SLD dc stroke
    "#7f8c8d": "#7d939c",  # SLD dash stroke
    "#c0392b": "#f87171",  # SLD warn text
    "#f39c12": "#d9a02c",  # SLD warning-box stroke
    "#555": "#9fb2ba",     # SLD small text (built-in shorthand)
    "#000000": "#c9d6dc",  # uniwire/graphviz strokes + text
    "black": "#c9d6dc",    # named-ink strokes (graphviz)
    "#555555": "#9fb2ba",  # uniwire secondary text
    "#444444": "#a9bac3",  # uniwire hairlines
    "#e8590c": "#f2b56b",  # uniwire accent
    "#eff6ff": "#12242c",  # block-diagram node fill
    "#1d4ed8": "#5aa9e6",  # block-diagram node stroke
    "#1f2937": "#dbe5ea",  # block-diagram title text
    "#4b5563": "#a9bac3",  # block-diagram sub text
    "#111827": "#dbe5ea",  # block-diagram arrows/title
    "#374151": "#a9bac3",  # block-diagram arrow labels/footers
    "#6b7280": "#8b9ca7",  # block-diagram subtitle
    "white": "#142024",    # SLD canvas background
    "#ffffff": "#142024",  # raster/rect canvas background
}

_GEOMETRY_ATTRS = (
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "width", "height", "points", "d", "transform",
)


def recolor_svg(svg: str, mode: str) -> str:
    """Return ``svg`` recolored for ``mode`` (``light`` is a pass-through).

    Non-string input and strings without an ``<svg`` root are returned
    unchanged so callers can pipe diagram output through unconditionally.
    """
    if mode != "dark" or not isinstance(svg, str) or "<svg" not in svg:
        return svg
    themed = svg
    for light, dark in LIGHT_TO_DARK.items():
        # Whole-token match: "#555" must not rewrite the "#555555" inside a
        # uniwire fill, and "white"/"black" must not match longer words.
        pattern = re.compile(r"(?<![0-9A-Za-z])" + re.escape(light) + r"(?![0-9A-Za-z])",
                             re.IGNORECASE)
        themed = pattern.sub(dark, themed)
    return themed


def geometry_fingerprint(svg: str) -> list[tuple[str, str, str]]:
    """Extract ``(tag, attribute, value)`` for every geometric attribute."""
    fingerprint: list[tuple[str, str, str]] = []
    wanted = set(_GEOMETRY_ATTRS)
    for tag_match in re.finditer(r"<([a-zA-Z][a-zA-Z0-9]*)\b([^<>]*)>", svg):
        tag, attrs = tag_match.group(1), tag_match.group(2)
        for attr_match in re.finditer(r'([a-zA-Z][a-zA-Z0-9_-]*)\s*=\s*("[^"]*"|\'[^\']*\')', attrs):
            name, value = attr_match.group(1), attr_match.group(2)
            if name in wanted:
                fingerprint.append((tag, name, value))
    return fingerprint
