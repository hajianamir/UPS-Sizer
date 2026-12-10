"""First-run welcome dialog: module overview with PS* cards.

All user-visible wording matches the previous welcome dialog verbatim —
only the presentation (module cards with Lucide glyphs, themed switch,
display typography) is new. The ``show_again`` toggle keeps its attribute
name and ``QCheckBox`` API so the entry point is unaffected.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from .icons import pixmap as lucide_pixmap
from .theme.tokens import SHARED
from .widgets.ps_card import PSCard
from .widgets.ps_switch import PSSwitch

WINDOW_TITLE = "Welcome to Phylax"
TITLE_TEXT = "Power Screening Desk — UPS • Generator • Charger • Solar"
BODY_TEXT = (
    "<b>Preliminary engineering screening — not for installation or certification.</b><br><br>"
    "1. Pick a module in the left navigation: <b>UPS Sizing</b>, <b>Diesel Generator</b>, "
    "<b>Battery Charger DC</b> or <b>Solar PV Off-Grid</b>.<br>"
    "2. Enter parameters, click <b>Calculate</b>, review warnings and the block diagram.<br>"
    "3. Export a per-module <b>PDF/Excel</b> report, or save all four modules as one "
    "<b>.phylax</b> workspace.<br><br>"
    "Manufacturer data, protection, and local code compliance must be verified by a "
    "qualified engineer. All catalogs and calculations are available offline."
)
SHOW_AGAIN_TEXT = "Show this welcome screen on startup"

_MODULE_ACCENTS = {
    "ups": str(SHARED["module_ups"]),
    "generator": str(SHARED["module_generator"]),
    "charger": str(SHARED["module_charger"]),
    "solar": str(SHARED["module_solar"]),
}


class WelcomeDialog(QDialog):
    """First-run welcome describing the four screening modules."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(780, 620)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        title = QLabel(TITLE_TEXT)
        title.setObjectName("Title")
        title.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(self._module_cards())
        text = QLabel(BODY_TEXT)
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(text)
        self.show_again = PSSwitch(SHOW_AGAIN_TEXT)
        self.show_again.setChecked(True)
        layout.addWidget(self.show_again)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _module_cards(self) -> QWidget:
        # Deferred import: shell.py owns MODULES and imports this dialog.
        from .shell import MODULES

        row = QWidget()
        cards = QHBoxLayout(row)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(8)
        for key, module_title, tip in MODULES:
            card = PSCard(module_title)
            glyph = QLabel()
            glyph.setPixmap(lucide_pixmap(key, 26, _MODULE_ACCENTS.get(key, "#334155")))
            card.body_layout.addWidget(glyph)
            blurb = QLabel(tip)
            blurb.setObjectName("Muted")
            blurb.setWordWrap(True)
            card.body_layout.addWidget(blurb)
            card.body_layout.addStretch(1)
            cards.addWidget(card, 1)
        return row
