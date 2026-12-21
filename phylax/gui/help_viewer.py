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
from html.parser import HTMLParser
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLineEdit, QListWidget, QMessageBox, QPushButton,
    QSplitter, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ..core.paths import bundled_path

CHM_FILENAME = "Phylax_Help.chm"
HTML_INDEX = "index.html"
_ORPHAN_HELP_DIALOGS: set[QWidget] = set()

#: Module key -> help topic file backing the Help menu and Help buttons.
HELP_TOPICS = {
    "suite": "suite-overview.html",
    "ups": "ups-parameters.html",
    "generator": "generator-parameters.html",
    "charger": "charger-parameters.html",
    "solar": "solar-parameters.html",
    "motor": "extension/motor-parameters.html",
    "cable": "extension/cable-parameters.html",
    "transformer": "extension/transformer-parameters.html",
    "ats": "extension/ats-parameters.html",
    "capacitor": "extension/capacitor-parameters.html",
    "harmonic": "extension/harmonic-parameters.html",
    "conduit": "extension/conduit-parameters.html",
    "cable_tray": "extension/cable-tray-parameters.html",
    "ground_grid": "extension/ground-grid-parameters.html",
    "protection_coordination": "extension/protection-coordination-parameters.html",
    "busbar": "extension/busbar-parameters.html",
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


class _SitemapParser(HTMLParser):
    """Read CHM Contents/Index sitemap entries without external parsers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[tuple[str, str]] = []
        self._current: dict[str, str] = {}
        self._in_object = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "object":
            self._current = {}
            self._in_object = True
        elif tag.lower() == "param" and self._in_object:
            values = {key.lower(): value or "" for key, value in attrs}
            name = values.get("name", "").lower()
            if name in ("name", "local"):
                self._current[name] = values.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "object" and self._in_object:
            title, local = self._current.get("name", "").strip(), self._current.get("local", "").strip()
            if title and local:
                self.entries.append((title, local))
            self._current = {}
            self._in_object = False


def _sitemap_entries(filename: str) -> list[tuple[str, str]]:
    path = find_help_file(filename)
    if not path.is_file():
        return []
    parser = _SitemapParser()
    try:
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []
    return parser.entries


class EngineeringHelpDialog(QDialog):
    """In-app help browser with visible Contents and searchable Index."""

    def __init__(self, parent: QWidget | None = None, topic: str = "index.html"):
        super().__init__(parent)
        self.setWindowTitle("Phylax Engineering Help")
        self.setMinimumSize(640, 420)
        self.resize(980, 680)
        self.help_root = find_help_file(HTML_INDEX).parent
        self._topics = _sitemap_entries("Phylax_Help.hhc")
        self._index = _sitemap_entries("Phylax_Help.hhk")

        root = QVBoxLayout(self)
        nav_row = QHBoxLayout()
        self.back_button = QPushButton("‹ Back")
        self.forward_button = QPushButton("Forward ›")
        self.home_button = QPushButton("Home")
        nav_row.addWidget(self.back_button)
        nav_row.addWidget(self.forward_button)
        nav_row.addWidget(self.home_button)
        nav_row.addStretch(1)
        root.addLayout(nav_row)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter, 1)
        self.navigation = QTabWidget()
        self.navigation.setObjectName("HelpNavigationTabs")
        self.contents = QTreeWidget()
        self.contents.setHeaderHidden(True)
        self.contents.setObjectName("HelpContents")
        for title, local in self._topics:
            item = QTreeWidgetItem([title])
            item.setData(0, Qt.UserRole, local)
            self.contents.addTopLevelItem(item)
        self.index_search = QLineEdit()
        self.index_search.setPlaceholderText("Find a help topic…")
        self.index_list = QListWidget()
        index_panel = QWidget()
        index_layout = QVBoxLayout(index_panel)
        index_layout.setContentsMargins(6, 6, 6, 6)
        index_layout.addWidget(self.index_search)
        index_layout.addWidget(self.index_list, 1)
        self.navigation.addTab(self.contents, "Contents")
        self.navigation.addTab(index_panel, "Index")
        splitter.addWidget(self.navigation)

        self.browser = QTextBrowser()
        self.browser.setObjectName("HelpBrowser")
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        splitter.addWidget(self.browser)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 700])

        self.back_button.clicked.connect(self.browser.backward)
        self.forward_button.clicked.connect(self.browser.forward)
        self.home_button.clicked.connect(lambda: self.open_topic("index.html"))
        self.contents.itemActivated.connect(self._open_tree_item)
        self.index_search.textChanged.connect(self._filter_index)
        self.index_list.itemActivated.connect(self._open_index_item)
        self.browser.anchorClicked.connect(self.browser.setSource)
        self.browser.sourceChanged.connect(self._on_source_changed)
        self._filter_index("")
        target = topic if (self.help_root / topic.split("#", 1)[0]).is_file() else "index.html"
        self.open_topic(target)

        from .theme.manager import ThemeManager
        self.theme_manager = ThemeManager.instance()
        self.theme_manager.apply(self)
        self.theme_manager.theme_changed.connect(self._on_theme_changed)
        self._apply_content_theme(self.theme_manager.resolved_mode())

    def _on_theme_changed(self, mode: str) -> None:
        self.theme_manager.apply(self)
        self._apply_content_theme(mode)

    def _apply_content_theme(self, mode: str) -> None:
        from .theme.tokens import tokens_for
        colors = tokens_for(mode)
        self.browser.document().setDefaultStyleSheet(f"""
            body, main, section, nav, code {{ background-color: {colors['surface']}; color: {colors['text']}; }}
            body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; }}
            h1, h2, h4 {{ color: {colors['text']}; }}
            h3, a, a:link, a:visited, nav a {{ color: {colors['primary']}; }}
            nav {{ border-color: {colors['border']}; }}
            nav a, section {{ border-color: {colors['border']}; }}
            th {{ background-color: {colors['surface_2']}; color: {colors['text']}; }}
            td {{ color: {colors['text']}; border-color: {colors['border']}; }}
            .formula, .callout.info {{ background-color: {colors['surface_2']}; color: {colors['text']}; }}
            .callout.warning {{ background-color: {colors['warning_bg']}; color: {colors['text']}; }}
            footer, .meta {{ color: {colors['muted']}; }}
        """)
        self._link_color = QColor(colors["primary"])
        self._recolor_links()

    def _on_source_changed(self, *_args) -> None:
        self._update_navigation_buttons()
        self._recolor_links()

    def _recolor_links(self) -> None:
        """QTextBrowser defaults anchors to pure blue; tint them to theme tokens."""
        if not hasattr(self, "_link_color"):
            return
        document = self.browser.document()
        anchors: list[tuple[int, int]] = []
        block = document.begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if fragment.isValid() and fragment.charFormat().isAnchor():
                    anchors.append((fragment.position(), fragment.length()))
                iterator += 1
            block = block.next()
        for position, length in anchors:
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + length, QTextCursor.KeepAnchor)
            fmt = cursor.charFormat()
            fmt.setForeground(self._link_color)
            cursor.setCharFormat(fmt)

    def open_topic(self, topic: str) -> None:
        """Load a local topic, retaining fragment links and browser history."""
        filename, separator, fragment = topic.partition("#")
        target = QUrl.fromLocalFile(str(self.help_root / filename))
        if separator:
            target.setFragment(fragment)
        self.browser.setSource(target)
        self._update_navigation_buttons()

    def _open_tree_item(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        self.open_topic(str(item.data(0, Qt.UserRole)))

    def _open_index_item(self, item) -> None:
        self.open_topic(str(item.data(Qt.UserRole)))

    def _filter_index(self, text: str) -> None:
        needle = text.casefold().strip()
        self.index_list.clear()
        for title, local in self._index:
            if needle in title.casefold():
                from PySide6.QtWidgets import QListWidgetItem
                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, local)
                self.index_list.addItem(item)

    def _update_navigation_buttons(self, *_args) -> None:
        self.back_button.setEnabled(self.browser.isBackwardAvailable())
        self.forward_button.setEnabled(self.browser.isForwardAvailable())


def open_engineering_help(parent: QWidget | None, topic_key: str = "suite") -> bool:
    """Show navigable in-app help with Contents and Index always visible."""
    topic = HELP_TOPICS.get(topic_key, HELP_TOPICS["suite"])
    try:
        dialog = EngineeringHelpDialog(parent, topic)
        # Keep the non-modal window alive while allowing the user to keep
        # working in the sizing workspace.
        if parent is not None:
            previous = getattr(parent, "_engineering_help_dialog", None)
            if previous is not None:
                previous.close()
            parent._engineering_help_dialog = dialog
        else:
            _ORPHAN_HELP_DIALOGS.add(dialog)
            dialog.destroyed.connect(lambda *_args, help_dialog=dialog: _ORPHAN_HELP_DIALOGS.discard(help_dialog))
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return True
    except Exception:
        # Preserve the platform CHM/browser fallback if a widget backend cannot
        # create the in-app viewer (for example in a restricted desktop).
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
