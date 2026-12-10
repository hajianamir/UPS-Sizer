"""QPalette builder mirroring the design tokens.

The QSS stylesheets carry the detailed control styling; the palette keeps
every *unstyled* surface (native dialogs, tooltips, disabled states, rubber
bands) inside the same light/dark color story.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

from .tokens import tokens_for


def build_palette(mode: str) -> QPalette:
    """Build a token-driven :class:`QPalette` for ``light`` or ``dark``."""
    tokens = tokens_for(mode)
    color = QColor
    palette = QPalette()
    palette.setColor(QPalette.Window, color(tokens["app_bg"]))
    palette.setColor(QPalette.WindowText, color(tokens["text"]))
    palette.setColor(QPalette.Base, color(tokens["surface"]))
    palette.setColor(QPalette.AlternateBase, color(tokens["surface_2"]))
    palette.setColor(QPalette.Text, color(tokens["text"]))
    palette.setColor(QPalette.PlaceholderText, color(tokens["faint"]))
    palette.setColor(QPalette.Button, color(tokens["surface_2"]))
    palette.setColor(QPalette.ButtonText, color(tokens["text"]))
    palette.setColor(QPalette.BrightText, color(tokens["danger"]))
    palette.setColor(QPalette.Light, color(tokens["surface_3"]))
    palette.setColor(QPalette.Midlight, color(tokens["surface_2"]))
    palette.setColor(QPalette.Dark, color(tokens["border_strong"]))
    palette.setColor(QPalette.Mid, color(tokens["border"]))
    palette.setColor(QPalette.Shadow, color(tokens["text"]))
    palette.setColor(QPalette.Highlight, color(tokens["selection_bg"]))
    palette.setColor(QPalette.HighlightedText, color(tokens["selection_text"]))
    palette.setColor(QPalette.Link, color(tokens["primary"]))
    palette.setColor(QPalette.LinkVisited, color(tokens["primary_pressed"]))
    palette.setColor(QPalette.ToolTipBase, color(tokens["tooltip_bg"]))
    palette.setColor(QPalette.ToolTipText, color(tokens["tooltip_text"]))
    disabled_text = color(tokens["faint"])
    disabled_base = color(tokens["surface_2"])
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText,
                 QPalette.PlaceholderText, QPalette.HighlightedText):
        palette.setColor(QPalette.Disabled, role, disabled_text)
    for role in (QPalette.Base, QPalette.Button, QPalette.Window):
        palette.setColor(QPalette.Disabled, role, disabled_base)
    return palette
