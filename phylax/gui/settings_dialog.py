"""Application settings dialog: appearance, motion, startup.

Edits the same ``QSettings`` keys the shell and theme manager consume
(``theme_mode``/``dark_theme``, ``reduced_motion``, ``welcome_ok``), so the
dialog is a thin view over existing behavior — no new preference semantics.
"""
from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QVBoxLayout, QWidget,
)

from .about_dialog import AboutDialog
from .theme.manager import ThemeManager
from .theme.tokens import AUTO, DARK, LIGHT
from .widgets.ps_button import PSButton, PSSegmentedControl
from .widgets.ps_card import PSSectionHeader
from .widgets.ps_switch import PSSwitch


class SettingsDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(460, 380)
        self._manager = ThemeManager.instance()
        self._settings = QSettings("Phylax", "Phylax")
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        layout.addWidget(PSSectionHeader("Appearance", overline="Display"))
        self.theme_control = PSSegmentedControl(
            [(LIGHT, "Light"), (DARK, "Dark"), (AUTO, "Auto")],
            current=self._manager.mode,
        )
        layout.addWidget(self.theme_control)

        layout.addWidget(PSSectionHeader("Motion", overline="Accessibility"))
        self.motion_switch = PSSwitch("Reduce motion (disable switch animations)")
        self.motion_switch.setChecked(self._manager.reduced_motion())
        layout.addWidget(self.motion_switch)

        layout.addWidget(PSSectionHeader("Startup", overline="Workspace"))
        form = QFormLayout()
        self.welcome_switch = PSSwitch("Show the welcome screen on startup")
        welcome_seen = self._settings.value("welcome_ok", False)
        if isinstance(welcome_seen, str):
            welcome_seen = welcome_seen.strip().lower() in ("1", "true", "yes", "on")
        self.welcome_switch.setChecked(not bool(welcome_seen))
        form.addRow(self.welcome_switch)
        form_widget = QWidget()
        form_widget.setLayout(form)
        layout.addWidget(form_widget)

        layout.addWidget(PSSectionHeader("Version and credits", overline="About"))
        self.about_button = PSButton("About Phylax", variant="ghost", icon_name="info")
        self.about_button.clicked.connect(self._open_about)
        layout.addWidget(self.about_button)
        layout.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _open_about(self) -> None:
        from .main_window import APP_VERSION

        AboutDialog(APP_VERSION, self).exec()

    def accept(self) -> None:
        self._manager.set_reduced_motion(self.motion_switch.isChecked())
        self._settings.setValue("welcome_ok", not self.welcome_switch.isChecked())
        self._manager.set_mode(self.theme_control.current_key())
        super().accept()
