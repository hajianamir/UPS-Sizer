"""PS* form inputs: thin themed subclasses of the Qt editors.

Subclassing (rather than wrapping) keeps every ``isinstance`` contract,
``value()``/``text()``/``currentData()`` API, validator, and accessible role
of the stock widgets, so the module pages can adopt them as drop-in
replacements. Visuals come from the generated QSS; behavior tweaks are
limited to focus/selection ergonomics that never alter values.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox, QWidget,
)


class PSLineEdit(QLineEdit):
    """Themed line edit with select-all-on-focus for fast numeric entry."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setClearButtonEnabled(False)


class PSSpinBox(QDoubleSpinBox):
    """Themed double spin box (unit suffixes, keyboard stepping unchanged)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.setKeyboardTracking(True)


class PSIntSpinBox(QSpinBox):
    """Themed integer spin box."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setKeyboardTracking(True)


class PSComboBox(QComboBox):
    """Themed combo box with an explicit focus policy for keyboard users."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)


class PSCheckBox(QCheckBox):
    """Themed check box (the switch-styled sibling is :class:`PSSwitch`)."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setFocusPolicy(Qt.StrongFocus)
