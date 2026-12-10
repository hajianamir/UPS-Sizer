"""About dialog: version, screening notice, runtime + bundle credits.

The description lines match the previous About box verbatim; the dialog adds
the runtime versions and the bundled-asset credits (Lucide ISC, Inter and
JetBrains Mono OFL) that the new visual system introduces.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, qVersion
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from .help_viewer import help_badge_icon


def runtime_versions() -> str:
    """One-line runtime versions string for About surfaces."""
    try:
        import PySide6

        pyside_version = PySide6.__version__
    except (ImportError, AttributeError):  # pragma: no cover - defensive
        pyside_version = "unknown"
    return f"Python {sys.version.split()[0]} • Qt {qVersion()} • PySide6 {pyside_version}"


def build_about_text(app_version: str) -> str:
    """Rich About body shared by the Help-menu box and :class:`AboutDialog`.

    The description lines match the previous About box verbatim; the runtime
    versions and bundled-asset credits are appended after them.
    """
    return (
        f"<b>Phylax {app_version}</b><br>"
        "Offline power screening desk: UPS, generator, charger, solar.<br><br>"
        "Preliminary engineering screening — not for installation or certification.<br>"
        "All catalogs and calculations are available offline.<br><br>"
        f"{runtime_versions()}<br><br>"
        "Interface icons: Lucide (ISC License).<br>"
        "Display type: Inter; numerals and output: JetBrains Mono "
        "(SIL Open Font License 1.1).<br>"
        "See LICENSES.md for the full bundled-license texts."
    )


class AboutDialog(QDialog):
    def __init__(self, app_version: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("About Phylax")
        self.resize(480, 400)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(12)
        badge = QLabel()
        badge.setPixmap(help_badge_icon().pixmap(44, 44))
        header.addWidget(badge)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(f"Phylax {app_version}")
        title.setObjectName("Title")
        title_box.addWidget(title)
        subtitle = QLabel("Offline power screening desk: UPS, generator, charger, solar.")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        layout.addLayout(header)
        notice = QLabel(
            "Preliminary engineering screening — not for installation or certification.<br>"
            "All catalogs and calculations are available offline."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        credits = QLabel(
            f"{runtime_versions()}<br><br>"
            "Interface icons: Lucide (ISC License).<br>"
            "Display type: Inter; numerals and output: JetBrains Mono "
            "(SIL Open Font License 1.1).<br>"
            "See LICENSES.md for the full bundled-license texts."
        )
        credits.setObjectName("Muted")
        credits.setWordWrap(True)
        credits.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(credits)
        layout.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
