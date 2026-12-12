"""First-run welcome dialog: module overview with PS* cards.

All user-visible wording matches the previous welcome dialog verbatim —
only the presentation (module cards with Lucide glyphs, themed switch,
display typography) is new. The ``show_again`` toggle keeps its attribute
name and ``QCheckBox`` API so the entry point is unaffected.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGridLayout, QLabel, QVBoxLayout, QWidget,
)

from .icons import pixmap as lucide_pixmap
from .theme.tokens import SHARED
from .widgets.ps_card import PSCard
from .widgets.ps_switch import PSSwitch

WINDOW_TITLE = "Welcome to Phylax"
TITLE_TEXT = "Power Screening Desk — Ten electrical sizing screens"
BODY_TEXT = (
    "<b>Preliminary engineering screening — not for installation or certification.</b><br><br>"
    "1. Pick one of ten modules in the left navigation: UPS, Generator, Charger, Solar, Motor, "
    "Cable, Transformer, ATS, Capacitor Bank, or Harmonic &amp; Filter Sizing.<br>"
    "2. Enter parameters, click <b>Calculate</b>, review warnings and the block diagram.<br>"
    "3. Export a per-module <b>PDF/Excel</b> report, or save all ten modules as one "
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
    """First-run welcome describing the ten screening modules."""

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
        # Deferred import: shell.py owns module metadata and imports this dialog.
        from .shell import ALL_MODULES

        grid_host = QWidget()
        cards = QGridLayout(grid_host)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setHorizontalSpacing(8)
        cards.setVerticalSpacing(8)
        for index, (key, module_title, tip) in enumerate(ALL_MODULES):
            card = PSCard(module_title)
            glyph = QLabel()
            glyph.setPixmap(lucide_pixmap(key, 26, _MODULE_ACCENTS.get(key, "#334155")))
            card.body_layout.addWidget(glyph)
            blurb = QLabel(tip)
            blurb.setObjectName("Muted")
            blurb.setWordWrap(True)
            card.body_layout.addWidget(blurb)
            card.body_layout.addStretch(1)
            cards.addWidget(card, index // 5, index % 5)
        return grid_host
