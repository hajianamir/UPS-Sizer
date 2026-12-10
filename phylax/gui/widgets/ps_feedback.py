"""PS* feedback widgets: banner, status chip, empty state.

Severity is always dual-coded (icon + text + tone), never color alone, per
WCAG 1.4.1. Banners announce through the label text; chips expose their text
to assistive technology as plain labels.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..icons import pixmap as lucide_pixmap
from ..theme.tokens import tokens_for
from .ps_button import PSIconButton

SEVERITIES = ("info", "success", "warning", "error")
_SEVERITY_ICONS = {"info": "info", "success": "check", "warning": "warning", "error": "error"}
TONES = ("pass", "fail", "info", "neutral")


class PSBanner(QFrame):
    """Inline severity banner with Lucide glyph and optional dismiss."""

    def __init__(self, text: str, severity: str = "info",
                 closable: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._severity = severity if severity in SEVERITIES else "info"
        self.setProperty("psSeverity", self._severity)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(10)
        self.icon_label = QLabel()
        self.icon_label.setPixmap(lucide_pixmap(_SEVERITY_ICONS[self._severity], 18, self._tone_color()))
        layout.addWidget(self.icon_label)
        self.text_label = QLabel(text)
        self.text_label.setWordWrap(True)
        self.text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.text_label, 1)
        if closable:
            close = PSIconButton("close", accessible_name="Dismiss message", size="sm")
            close.clicked.connect(self.hide)
            layout.addWidget(close)

    def _tone_color(self) -> str:
        try:
            from ..theme.manager import ThemeManager

            mode = ThemeManager.instance().resolved_mode()
        except RuntimeError:  # pragma: no cover - no QApplication yet
            mode = "light"
        tokens = tokens_for(mode)
        return {"info": tokens["info"], "success": tokens["success"],
                "warning": tokens["warning"], "error": tokens["danger"]}[self._severity]

    @property
    def severity(self) -> str:
        return self._severity

    @property
    def text(self) -> str:
        return self.text_label.text()


class PSStatusChip(QLabel):
    """Compact pass/fail/info/neutral pill for result summaries."""

    def __init__(self, text: str = "", tone: str = "neutral",
                 parent: QWidget | None = None):
        super().__init__(text, parent)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone if tone in TONES else "neutral")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


class PSEmptyState(QWidget):
    """Centered icon + title + body for not-yet-calculated panes."""

    def __init__(self, icon_name: str, title: str, body: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(8)
        glyph = QLabel()
        glyph.setAlignment(Qt.AlignCenter)
        glyph.setPixmap(lucide_pixmap(icon_name, 40, "#7E96A0"))
        layout.addWidget(glyph)
        title_label = QLabel(title)
        title_label.setObjectName("Section")
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        if body:
            body_label = QLabel(body)
            body_label.setObjectName("Muted")
            body_label.setWordWrap(True)
            body_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(body_label)
        self._icon_name = icon_name
