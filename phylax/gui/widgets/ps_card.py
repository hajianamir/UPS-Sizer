"""PS* containers: card, section header, KPI card.

Pure presentational widgets: they arrange stock labels/layouts inside a
token-styled frame and never alter data, wording, or focus order beyond the
natural tab sequence of their children.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class PSCard(QFrame):
    """Titled surface with an optional action row and a body layout."""

    def __init__(self, title: str = "", subtitle: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("PSCardFrame")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(8)
        header = QHBoxLayout()
        header.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("Section")
        title_box.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("Muted")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setVisible(bool(subtitle))
        title_box.addWidget(self.subtitle_label)
        header.addLayout(title_box, 1)
        self.actions_layout = QHBoxLayout()
        self.actions_layout.setSpacing(6)
        header.addLayout(self.actions_layout)
        outer.addLayout(header)
        self.body_layout = QVBoxLayout()
        self.body_layout.setSpacing(8)
        outer.addLayout(self.body_layout, 1)

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)

    def set_subtitle(self, subtitle: str) -> None:
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))

    def add_action(self, widget: QWidget) -> None:
        self.actions_layout.addWidget(widget)


class PSSectionHeader(QWidget):
    """Overline + title row used above page sections and dialog blocks."""

    def __init__(self, title: str, overline: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.overline_label = QLabel(overline.upper() if overline else "")
        self.overline_label.setObjectName("Overline")
        self.overline_label.setVisible(bool(overline))
        layout.addWidget(self.overline_label)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("Section")
        layout.addWidget(self.title_label)


class PSKpiCard(QFrame):
    """Big-numeral metric card (Inter display numerals, muted label)."""

    def __init__(self, label: str, value: str = "", sub: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("KpiLabel")
        layout.addWidget(self.label)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("KpiValue")
        self.value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.value_label)
        self.sub_label = QLabel(sub)
        self.sub_label.setObjectName("Muted")
        self.sub_label.setWordWrap(True)
        self.sub_label.setVisible(bool(sub))
        layout.addWidget(self.sub_label)

    def set_value(self, value: str, sub: str = "") -> None:
        self.value_label.setText(value)
        self.sub_label.setText(sub)
        self.sub_label.setVisible(bool(sub))
