"""PS* action controls: push button, icon button, segmented control.

All three subclass stock Qt widgets, so ``isinstance`` checks, keyboard
handling (Space/Enter activation, arrow-key focus traversal), and accessible
roles/``QAccessible`` events are inherited unchanged — only the visuals come
from the token-driven QSS hooks (``psVariant``/``psSize``/checked state).
"""
from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from ..icons import icon as lucide_icon


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class PSButton(QPushButton):
    """Themed push button.

    Variants: ``primary`` (the single Calculate-style action), ``secondary``
    (default container action), ``ghost`` (toolbar/header inline action),
    ``danger`` (destructive confirmations). Sizes: ``sm``/``md``/``lg``.
    """

    VARIANTS = ("primary", "secondary", "ghost", "danger")
    SIZES = ("sm", "md", "lg")

    def __init__(self, text: str = "", variant: str = "secondary",
                 size: str = "md", icon_name: str | None = None,
                 parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.set_variant(variant)
        self.set_size(size)
        if icon_name:
            self.setIcon(lucide_icon(icon_name))

    def set_variant(self, variant: str) -> None:
        self.setProperty("psVariant", variant if variant in self.VARIANTS else "secondary")
        _repolish(self)

    def set_size(self, size: str) -> None:
        self.setProperty("psSize", size if size in self.SIZES else "md")
        _repolish(self)


class PSIconButton(PSButton):
    """Square icon-only button (close, collapse, overflow actions).

    Always carries an accessible name (``setAccessibleName`` / tooltip)
    because there is no visible text for screen readers to announce.
    """

    def __init__(self, icon_name: str, accessible_name: str = "",
                 size: str = "md", parent: QWidget | None = None):
        super().__init__("", variant="ghost", size=size, icon_name=icon_name, parent=parent)
        label = accessible_name or icon_name.replace("-", " ")
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setText("")


class PSSegmentedControl(QWidget):
    """Single-choice segmented row (theme mode, exclusive options).

    Real checkable buttons in an exclusive group: arrow keys move focus,
    Space/Enter selects, and the checked button exposes
    ``QAccessible::CheckBox`` state to assistive technology.
    """

    currentChanged = Signal(str)

    def __init__(self, options: Iterable[tuple[str, str]],
                 current: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for key, label in options:
            button = QPushButton(label, self)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.StrongFocus)
            self.group.addButton(button)
            layout.addWidget(button)
            self._buttons[key] = button
            button.clicked.connect(lambda _c=False, k=key: self.currentChanged.emit(k))
        if current in self._buttons:
            self._buttons[current].setChecked(True)
        elif self._buttons:
            next(iter(self._buttons.values())).setChecked(True)

    def current_key(self) -> str:
        for key, button in self._buttons.items():
            if button.isChecked():
                return key
        return ""

    def set_current_key(self, key: str) -> None:
        if key in self._buttons and not self._buttons[key].isChecked():
            self._buttons[key].setChecked(True)
            self.currentChanged.emit(key)

    def keys(self) -> list[str]:
        return list(self._buttons)
