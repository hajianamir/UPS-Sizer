"""Runtime theme management: mode resolution, persistence, application.

:class:`ThemeManager` owns the ``light``/``dark``/``auto`` preference
(``QSettings`` key ``theme_mode``; the legacy boolean ``dark_theme`` is kept
in sync so older windows and the CI launch test keep working), applies the
generated QSS + token palette to the application, registers the bundled
fonts once, and broadcasts :attr:`theme_changed` so icon-bearing widgets can
re-tint their Lucide glyphs.

``auto`` follows the OS color scheme via ``QApplication.styleHints()`` and
re-resolves live when the OS switches.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QApplication, QWidget

from .fonts import load_bundled_fonts
from .palette import build_palette
from .qss import build_stylesheet
from .tokens import AUTO, DARK, LIGHT

THEME_MODE_KEY = "theme_mode"
DARK_THEME_KEY = "dark_theme"
REDUCED_MOTION_KEY = "reduced_motion"


class ThemeManager(QObject):
    theme_changed = Signal(str)

    _instance: "ThemeManager | None" = None

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = QSettings("Phylax", "Phylax")
        self._mode: str = self._read_mode()
        self._fonts_loaded = False
        self._last_emitted: str | None = None

    # ------------------------------------------------------------- singleton
    @classmethod
    def instance(cls) -> "ThemeManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:  # pragma: no cover - test helper seam
        cls._instance = None

    # ------------------------------------------------------------ resolution
    def _read_mode(self) -> str:
        raw = str(self.settings.value(THEME_MODE_KEY, "") or "").strip().lower()
        legacy = self.settings.value(DARK_THEME_KEY, False)
        if isinstance(legacy, str):
            dark = legacy.strip().lower() in ("1", "true", "yes", "on")
        else:
            dark = bool(legacy)
        if raw == AUTO:
            return AUTO
        if raw in (LIGHT, DARK) and (raw == DARK) == dark:
            # The dialog-persisted mode agrees with the legacy flag: honor it.
            return raw
        # Otherwise the legacy flag wins: it is the key external writers
        # (tests, older versions) set explicitly, and it may be newer than a
        # stale mode value.
        return DARK if dark else LIGHT

    @property
    def mode(self) -> str:
        """The stored preference: ``light``, ``dark`` or ``auto``."""
        return self._mode

    def resolved_mode(self) -> str:
        """The effective mode (``auto`` resolved against the OS scheme)."""
        if self._mode != AUTO:
            return self._mode
        app = QApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            from PySide6.QtCore import Qt

            if scheme == Qt.ColorScheme.Dark:
                return DARK
            if scheme == Qt.ColorScheme.Light:
                return LIGHT
        return LIGHT

    @property
    def is_dark(self) -> bool:
        return self.resolved_mode() == DARK

    def set_mode(self, mode: str) -> str:
        """Persist ``mode`` (falls back to light) and broadcast the change.

        Stylesheets are owned by the windows (each applies its own in
        ``_apply_theme``): persisting here and emitting lets every shell and
        standalone window refresh itself. Setting an application-level
        stylesheet is deliberately avoided — Qt wraps ``app.style()`` in a
        proxy that breaks the ``fusion`` baseline contract.
        """
        self._mode = mode if mode in (LIGHT, DARK, AUTO) else LIGHT
        self.settings.setValue(THEME_MODE_KEY, self._mode)
        if self._mode != AUTO:
            self.settings.setValue(DARK_THEME_KEY, self._mode == DARK)
        self._emit()
        return self._mode

    def _emit(self) -> str:
        """Emit ``theme_changed`` when the resolved mode actually changed."""
        resolved = self.resolved_mode()
        if resolved != self._last_emitted:
            self._last_emitted = resolved
            self.theme_changed.emit(resolved)
        return resolved

    def toggle(self) -> str:
        """Flip between light and dark (auto resolves first). Returns mode."""
        return self.set_mode(DARK if self.resolved_mode() == LIGHT else LIGHT)

    # ----------------------------------------------------------- application
    def apply_baseline(self) -> str:
        """Apply fonts + palette only (no QSS); returns the resolved mode.

        Used by ``configure_application``: an application-level stylesheet
        would wrap ``app.style()`` in Qt's internal sheet proxy, while the
        windows carry their own (identical) stylesheets.
        """
        if not self._fonts_loaded:
            load_bundled_fonts()
            self._fonts_loaded = True
        self._mode = self._read_mode()
        resolved = self.resolved_mode()
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_palette(resolved))
        return resolved

    def apply(self, widget: QWidget | None = None) -> str:
        """Apply fonts + palette + QSS; returns the resolved mode.

        The stored preference is re-read on every call so external
        ``QSettings`` edits (and the legacy ``dark_theme`` key) are honored
        without recreating the manager. Re-applying an unchanged stylesheet
        is skipped: ``setStyleSheet`` re-polishes every widget (~0.5 s on the
        full shell), and navigation re-applies the theme on each switch.
        """
        if not self._fonts_loaded:
            load_bundled_fonts()
            self._fonts_loaded = True
        self._mode = self._read_mode()
        resolved = self.resolved_mode()
        self.settings.setValue(DARK_THEME_KEY, resolved == DARK)
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_palette(resolved))
        stylesheet = build_stylesheet(resolved)
        target = widget if widget is not None else app
        if target is not None and target.styleSheet() != stylesheet:
            target.setStyleSheet(stylesheet)
        return self._emit()

    def watch_system_theme(self) -> None:
        """Re-apply automatically when the OS scheme changes (auto mode)."""
        app = QApplication.instance()
        if app is None:  # pragma: no cover - applied before QApplication exists
            return
        hints = app.styleHints()
        try:
            hints.colorSchemeChanged.connect(self._on_system_scheme_changed)
        except (AttributeError, RuntimeError):  # pragma: no cover - old Qt
            pass

    def _on_system_scheme_changed(self, *_args: object) -> None:
        if self._mode == AUTO:
            # Broadcast only: each window applies its own stylesheet through
            # its theme_changed handler (no application-level sheet, so the
            # Fusion baseline contract holds).
            self._emit()

    # ---------------------------------------------------------------- motion
    def reduced_motion(self) -> bool:
        """True when animations should be skipped (setting or env override)."""
        if os.environ.get("PHYLAX_REDUCED_MOTION", "").strip().lower() in ("1", "true", "yes", "on"):
            return True
        value = self.settings.value(REDUCED_MOTION_KEY, False)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    def set_reduced_motion(self, enabled: bool) -> None:
        self.settings.setValue(REDUCED_MOTION_KEY, bool(enabled))
