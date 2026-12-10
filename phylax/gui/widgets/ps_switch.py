"""PSSwitch: an accessible toggle switch built on QCheckBox.

The track/knob/focus-ring are painted from design tokens (so the switch
follows light/dark themes automatically), while toggle semantics — mouse,
touch, Space/Enter keys, the ``toggled`` signal, and the
``QAccessible::CheckBox`` role — are inherited unchanged from QCheckBox.

The knob glides via a short :class:`QPropertyAnimation` unless reduced motion
is requested (``ThemeManager.reduced_motion()``), in which case the knob
snaps instantly. ``animation_active()`` exposes the animator state for tests.
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Property, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QCheckBox, QWidget

from ..theme.tokens import tokens_for

_TRACK_WIDTH = 44
_TRACK_HEIGHT = 24
_KNOB_DIAMETER = 18
_FOCUS_PAD = 3
_TEXT_GAP = 10


class PSSwitch(QCheckBox):
    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self._knob_t = 1.0 if self.isChecked() else 0.0
        self._animation = QPropertyAnimation(self, b"knobT", self)
        self._animation.setDuration(120)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._on_toggled)
        try:
            from ..theme.manager import ThemeManager

            ThemeManager.instance().theme_changed.connect(lambda _mode: self.update())
        except RuntimeError:  # pragma: no cover - no QApplication yet
            pass

    # ------------------------------------------------------------- animating
    def _get_knob_t(self) -> float:
        return self._knob_t

    def _set_knob_t(self, value: float) -> None:
        self._knob_t = value
        self.update()

    knobT = Property(float, _get_knob_t, _set_knob_t)

    def animation_active(self) -> bool:
        return self._animation.state() == QPropertyAnimation.Running

    def _on_toggled(self, checked: bool) -> None:
        self._animation.stop()
        if self._reduced_motion():
            self._set_knob_t(1.0 if checked else 0.0)
            return
        self._animation.setStartValue(self._knob_t)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    @staticmethod
    def _reduced_motion() -> bool:
        try:
            from ..theme.manager import ThemeManager

            return ThemeManager.instance().reduced_motion()
        except RuntimeError:  # pragma: no cover - no QApplication yet
            return True

    def _tokens(self) -> dict[str, str]:
        try:
            from ..theme.manager import ThemeManager

            return tokens_for(ThemeManager.instance().resolved_mode())
        except RuntimeError:  # pragma: no cover - no QApplication yet
            return tokens_for("light")

    # --------------------------------------------------------------- painting
    def sizeHint(self) -> QSize:
        text_width = self.fontMetrics().horizontalAdvance(self.text()) if self.text() else 0
        gap = _TEXT_GAP if self.text() else 0
        width = _FOCUS_PAD * 2 + _TRACK_WIDTH + gap + text_width
        height = max(_TRACK_HEIGHT + _FOCUS_PAD * 2, self.fontMetrics().height() + 8)
        return QSize(width, height)

    def paintEvent(self, _event: QPaintEvent) -> None:
        tokens = self._tokens()
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        track_x = _FOCUS_PAD
        track_y = (self.height() - _TRACK_HEIGHT) // 2
        enabled = self.isEnabled()
        checked_t = self._knob_t
        # --- track: interpolate off -> on so mid-animation frames blend ------
        off = QColor(tokens["surface_3"])
        on = QColor(tokens["primary"])
        track = QColor(
            round(off.red() + (on.red() - off.red()) * checked_t),
            round(off.green() + (on.green() - off.green()) * checked_t),
            round(off.blue() + (on.blue() - off.blue()) * checked_t),
        )
        if not enabled:
            track = QColor(tokens["surface_2"])
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(track_x, track_y, _TRACK_WIDTH, _TRACK_HEIGHT,
                                _TRACK_HEIGHT // 2, _TRACK_HEIGHT // 2)
        if not enabled:
            painter.setPen(QColor(tokens["border"]))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(track_x, track_y, _TRACK_WIDTH, _TRACK_HEIGHT,
                                    _TRACK_HEIGHT // 2, _TRACK_HEIGHT // 2)
            painter.setPen(Qt.NoPen)
        # --- knob -------------------------------------------------------------
        travel = _TRACK_WIDTH - _KNOB_DIAMETER - 6
        knob_x = track_x + 3 + travel * checked_t
        knob_y = track_y + (_TRACK_HEIGHT - _KNOB_DIAMETER) // 2
        knob = QColor(tokens["surface"])
        if not enabled:
            knob = QColor(tokens["faint"])
        painter.setBrush(knob)
        painter.drawEllipse(int(knob_x), knob_y, _KNOB_DIAMETER, _KNOB_DIAMETER)
        # --- focus ring (keyboard visibility, always painted on focus) --------
        if self.hasFocus():
            painter.setPen(QColor(tokens["focus"]))
            painter.setBrush(Qt.NoBrush)
            pen = painter.pen()
            pen.setWidth(2)
            painter.setPen(pen)
            painter.drawRoundedRect(1, track_y - _FOCUS_PAD,
                                    _TRACK_WIDTH + _FOCUS_PAD * 2 - 2,
                                    _TRACK_HEIGHT + _FOCUS_PAD * 2,
                                    (_TRACK_HEIGHT + 4) // 2, (_TRACK_HEIGHT + 4) // 2)
        # --- label ------------------------------------------------------------
        if self.text():
            color = QColor(tokens["text"] if enabled else tokens["faint"])
            painter.setPen(color)
            text_x = track_x + _TRACK_WIDTH + _TEXT_GAP
            painter.drawText(text_x, 0, self.width() - text_x, self.height(),
                             Qt.AlignLeft | Qt.AlignVCenter, self.text())
        painter.end()
