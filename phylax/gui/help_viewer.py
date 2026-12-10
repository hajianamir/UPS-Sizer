"""Robust engineering-help resolution and launching.

The compiled HTML Help container (``Phylax_Help.chm``) is bundled inside the
PyInstaller executable (``phylax/help`` datas) and also ships next to it in
the portable folder. Opening help must never fail silently: every attempt is
wrapped, falls back through container -> HTML source, and reports the outcome
on the caller status bar (or a message box when nothing can be opened).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMessageBox, QWidget

from ..core.paths import bundled_path

CHM_FILENAME = "Phylax_Help.chm"
HTML_INDEX = "index.html"

#: Module key -> help topic file backing the Help menu and Help buttons.
HELP_TOPICS = {
    "suite": "suite-overview.html",
    "ups": "ups-parameters.html",
    "generator": "generator-parameters.html",
    "charger": "charger-parameters.html",
    "solar": "solar-parameters.html",
}


def help_badge_icon() -> QIcon:
    """Paint the teal ``?`` badge used by every help button.

    Painted at runtime (like the shell module dots) so help icons render
    identically on every platform and style without binary assets.
    """
    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    painter.setBrush(QColor("#0e7490"))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(0, 0, 20, 20)
    font = QFont("Segoe UI", 13, QFont.Bold)
    font.setStyleHint(QFont.SansSerif)
    painter.setFont(font)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "?")
    painter.end()
    return QIcon(pixmap)


def find_help_file(filename: str = CHM_FILENAME) -> Path:
    """Resolve a help file across bundle, portable folder and source tree."""
    candidates = [bundled_path("phylax", "help", filename)]
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / filename)
    candidates.append(Path(__file__).resolve().parent.parent / "help" / filename)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def open_engineering_help(parent: QWidget | None, topic_key: str = "suite") -> bool:
    """Open the engineering help at a module topic; never raises."""
    topic = HELP_TOPICS.get(topic_key, HELP_TOPICS["suite"])
    return open_help_file(parent, find_help_file(CHM_FILENAME), find_help_file(HTML_INDEX), topic=topic)


def open_help_file(
    parent: QWidget | None,
    chm: str | Path,
    html: str | Path,
    topic: str | None = None,
) -> bool:
    """Open the CHM container (or the HTML fallback). Never raises.

    Returns True when a viewer was launched. On Windows the ``.chm``
    association is tried first (preserving the historical behavior), then
    ``hh.exe`` directly — which additionally supports ``chm::/topic.html``
    deep links — then the HTML sources in the default browser.
    """
    chm = Path(chm)
    html = Path(html)
    if not chm.is_file() and getattr(sys, "frozen", False):
        alongside = Path(sys.executable).resolve().parent / chm.name
        if alongside.is_file():
            chm = alongside
    errors: list[str] = []
    if chm.is_file():
        if sys.platform == "win32":
            if topic and _start_html_help(chm, topic):
                _notify(parent, f"Opened help topic {topic}.")
                return True
            try:
                os.startfile(str(chm))  # type: ignore[attr-defined]
                return True
            except Exception as exc:
                errors.append(f"the Windows help launcher failed ({exc})")
                if _start_html_help(chm, topic):
                    _notify(parent, "Opened the help container with the HTML Help viewer.")
                    return True
                errors.append("the hh.exe fallback failed")
        elif QDesktopServices.openUrl(QUrl.fromLocalFile(str(chm))):
            return True
        else:
            errors.append("the desktop opener refused the .chm container")
    page = html
    if topic:
        candidate = html.parent / topic
        if candidate.is_file():
            page = candidate
    if page.is_file():
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(page))):
            _notify(parent, f"Opened HTML help ({page.name}); compile {CHM_FILENAME} for native Windows help.")
            return True
        errors.append(f"the desktop opener refused {page.name}")
    if errors:
        detail = " Help could not be opened: " + "; ".join(errors) + "."
    else:
        detail = ""
    QMessageBox.information(parent, "Engineering help", f"Help files were not found in this installation.{detail}")
    return False


def _start_html_help(chm: Path, topic: str | None) -> bool:
    """Launch hh.exe directly; supports ``container.chm::/topic.html`` links."""
    target = f"{chm}::{('/' + topic.lstrip('/')) if topic else ''}"
    try:
        started = QProcess.startDetached("hh.exe", [target])
        return bool(started[0]) if isinstance(started, tuple) else bool(started)
    except Exception:
        return False


def _notify(parent: QWidget | None, message: str) -> None:
    try:
        status_bar = getattr(parent, "statusBar", None)
        if callable(status_bar):
            status_bar().showMessage(message)
    except Exception:
        pass
