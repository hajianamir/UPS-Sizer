"""Four-module navigation shell: UPS + generator + charger + solar.

The accepted UPS workspace (``MainWindow``) is embedded unchanged as the
first page; the three new screening modules are sibling pages. The shell
owns module navigation, the window title, the theme toggle, and the
app-level ``.phylax`` workspace save/load. Page widgets persist for the
application lifetime, so per-module inputs and results survive navigation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError
from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QSplitter, QStackedWidget, QStyle, QToolBar, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core.battery import BatteryModel
from ..core.paths import data_dir
from ..core.workspace import load_workspace, save_workspace
from .help_viewer import help_badge_icon, open_engineering_help
from .main_window import APP_VERSION, MainWindow
from .pages import ChargerPage, GeneratorPage, SolarPage

MODULES = [
    ("ups", "UPS Sizing", "Accepted UPS & battery workspace (unchanged)."),
    ("generator", "Diesel Generator", "Generator screening: starting kVA, derating, fuel."),
    ("charger", "Battery Charger DC", "DC charger screening: NEMA snap, AC input."),
    ("solar", "Solar PV Off-Grid", "Off-grid solar screening: array, battery, energy balance."),
]

MODULE_DOT_COLORS = {
    "ups": "#0e7490",
    "generator": "#d97706",
    "charger": "#7c3aed",
    "solar": "#16a34a",
}


def _module_dot(color: str) -> QIcon:
    """Paint a small rounded module marker (no binary icon assets needed)."""
    pixmap = QPixmap(14, 14)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(1, 1, 12, 12)
    painter.end()
    return QIcon(pixmap)


def settings_bool(settings: QSettings, key: str, default: bool = False) -> bool:
    """Read a boolean setting robustly across QSettings backends.

    The Windows registry backend returns booleans as the strings
    ``"true"``/``"false"``, for which plain ``bool(value)`` is always True.
    """
    value = settings.value(key, default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


class PlatformWelcomeDialog(QDialog):
    """First-run welcome describing the four screening modules."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to Phylax")
        self.resize(640, 460)
        layout = QVBoxLayout(self)
        title = QLabel("Power Screening Desk — UPS • Generator • Charger • Solar")
        title.setObjectName("Title")
        layout.addWidget(title)
        text = QLabel(
            "<b>Preliminary engineering screening — not for installation or certification.</b><br><br>"
            "1. Pick a module in the left navigation: <b>UPS Sizing</b>, <b>Diesel Generator</b>, "
            "<b>Battery Charger DC</b> or <b>Solar PV Off-Grid</b>.<br>"
            "2. Enter parameters, click <b>Calculate</b>, review warnings and the block diagram.<br>"
            "3. Export a per-module <b>PDF/Excel</b> report, or save all four modules as one "
            "<b>.phylax</b> workspace.<br><br>"
            "Manufacturer data, protection, and local code compliance must be verified by a "
            "qualified engineer. All catalogs and calculations are available offline."
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        self.show_again = QCheckBox("Show this welcome screen on startup")
        self.show_again.setChecked(True)
        layout.addWidget(self.show_again)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class ShellWindow(QMainWindow):
    """Left-tree + stacked-pages application shell."""

    def __init__(self):
        super().__init__()
        self.settings = QSettings("Phylax", "Phylax")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "resources" / "app.ico")))
        self.resize(1500, 950)
        self.ups_window = MainWindow()
        # QSettings backends persist booleans as "true"/"false" strings, which
        # plain bool() reads as True. Normalize the embedded window's theme
        # flag from the shared setting so both panes always agree.
        self.ups_window._dark = settings_bool(self.settings, "dark_theme", False)
        self.ups_window._apply_theme()
        self.ups_window.setWindowFlags(Qt.Widget)
        # The shell owns the status line; the embedded page keeps recording
        # messages on its (hidden) bar so every showMessage call stays valid.
        self.ups_window.statusBar().hide()
        self.pages: dict[str, QWidget] = {
            "ups": self.ups_window,
            "generator": GeneratorPage(),
            "charger": ChargerPage(),
            "solar": SolarPage(),
        }
        self._build_ui()
        self._apply_theme()
        self._select_module("ups")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._build_menus()
        toolbar = QToolBar("Workspace")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toolbar.setIconSize(QSize(18, 18))
        style = self.style()
        toolbar.addAction(style.standardIcon(QStyle.SP_DialogSaveButton), "Save workspace", self.save_workspace)
        toolbar.addAction(style.standardIcon(QStyle.SP_DialogOpenButton), "Open workspace", self.open_workspace)
        self.nav_action = toolbar.addAction(
            style.standardIcon(QStyle.SP_FileDialogListView), "Hide navigation", self.toggle_navigation)
        toolbar.addAction(style.standardIcon(QStyle.SP_DesktopIcon), "Theme", self.toggle_theme)
        toolbar.addAction(help_badge_icon(), "Help", lambda: open_engineering_help(self))
        self.addToolBar(toolbar)
        splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(splitter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(200)
        self.tree.setMaximumWidth(300)
        self.tree.setRootIsDecorated(False)
        for key, title, tip in MODULES:
            item = QTreeWidgetItem([title])
            item.setData(0, Qt.UserRole, key)
            item.setToolTip(0, tip)
            item.setIcon(0, _module_dot(MODULE_DOT_COLORS[key]))
            self.tree.addTopLevelItem(item)
        self.tree.currentItemChanged.connect(self._on_tree_changed)
        splitter.addWidget(self.tree)
        self.stack = QStackedWidget()
        for key, _, _ in MODULES:
            self.stack.addWidget(self.pages[key])
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, True)
        splitter.setCollapsible(1, False)
        self.splitter = splitter
        self.statusBar().showMessage("Ready — pick a module and click Calculate.")

    def _build_menus(self) -> None:
        style = self.style()
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(style.standardIcon(QStyle.SP_DialogSaveButton), "Save workspace", self.save_workspace, "Ctrl+S")
        file_menu.addAction(style.standardIcon(QStyle.SP_DialogOpenButton), "Open workspace", self.open_workspace, "Ctrl+O")
        view_menu = self.menuBar().addMenu("&View")
        self.nav_menu_action = view_menu.addAction("Hide navigation", self.toggle_navigation)
        view_menu.addAction("Theme", self.toggle_theme)
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(help_badge_icon(), "Engineering help", lambda: open_engineering_help(self), "F1")
        for key, label in (
            ("ups", "UPS parameters"),
            ("generator", "Generator parameters"),
            ("charger", "Charger parameters"),
            ("solar", "Solar parameters"),
        ):
            help_menu.addAction(label, lambda _checked=False, topic=key: open_engineering_help(self, topic))
        help_menu.addSeparator()
        help_menu.addAction(
            style.standardIcon(QStyle.SP_MessageBoxInformation), "About Phylax", self.show_about)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "About Phylax",
            f"<b>Phylax {APP_VERSION}</b><br>"
            "Offline power screening desk: UPS, generator, charger, solar.<br><br>"
            "Preliminary engineering screening — not for installation or certification.<br>"
            "All catalogs and calculations are available offline.",
        )

    # ------------------------------------------------------------ navigation
    def _on_tree_changed(self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        self._select_module(current.data(0, Qt.UserRole))

    def _select_module(self, key: str) -> None:
        index = [module[0] for module in MODULES].index(key)
        self.stack.setCurrentIndex(index)
        self.tree.setCurrentItem(self.tree.topLevelItem(index))
        title = next(module[1] for module in MODULES if module[0] == key)
        self.setWindowTitle(f"Phylax {APP_VERSION} — {title}")
        # The embedded UPS page has its own theme buttons; re-apply the shell
        # theme on navigation so both panes follow the shared setting.
        self._apply_theme()

    def current_module(self) -> str:
        return MODULES[self.stack.currentIndex()][0]

    def toggle_navigation(self) -> None:
        visible = not self.tree.isVisible()
        self.tree.setVisible(visible)
        label = "Hide navigation" if visible else "Show navigation"
        self.nav_action.setText(label)
        self.nav_menu_action.setText(label)

    # ----------------------------------------------------------------- theme
    def toggle_theme(self) -> None:
        self.ups_window.toggle_theme()
        self._apply_theme()

    def _apply_theme(self) -> None:
        self.settings.sync()
        dark = settings_bool(self.settings, "dark_theme", False)
        qss = Path(__file__).parent / "resources" / ("dark.qss" if dark else "light.qss")
        self.setStyleSheet(qss.read_text(encoding="utf-8") if qss.exists() else "")

    # ------------------------------------------------------------- workspace
    def _collect_sections(self) -> dict[str, Any]:
        """Collect validated inputs for all four modules; raises on failure."""
        try:
            ups_inputs = self.ups_window._input_model()
        except (ValidationError, ValueError) as exc:
            raise ValueError(f"UPS inputs are incomplete: {exc}") from exc
        sections: dict[str, Any] = {"ups": ups_inputs}
        for key in ("generator", "charger", "solar"):
            page = self.pages[key]
            assert hasattr(page, "current_inputs")
            try:
                sections[key] = page.current_inputs()  # type: ignore[attr-defined]
            except (ValidationError, ValueError) as exc:
                title = next(module[1] for module in MODULES if module[0] == key)
                raise ValueError(f"{title} inputs are incomplete:\n{exc}") from exc
        return sections

    def save_workspace(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save workspace", str(data_dir() / "project.phylax"), "Phylax workspace (*.phylax)")
        if not path:
            return
        try:
            sections = self._collect_sections()
            save_workspace(
                path, ups=sections["ups"], generator=sections["generator"],
                charger=sections["charger"], solar=sections["solar"],
                metadata={"app_version": APP_VERSION,
                          "ups_custom_models": [model.to_dict() for model in self.ups_window.custom_models]})
            self.statusBar().showMessage(f"Workspace saved: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def open_workspace(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open workspace", str(data_dir()), "Phylax workspace (*.phylax)")
        if not path:
            return
        try:
            self.load_workspace_file(path)
            self.statusBar().showMessage(f"Workspace loaded: {path}")
        except Exception as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    def load_workspace_file(self, path: Path | str) -> None:
        """Load a workspace file without dialogs (used by GUI and tests)."""
        workspace = load_workspace(path)
        modules = workspace["modules"]
        if "ups" in modules:
            custom = [BatteryModel.from_dict(row) for row in workspace["metadata"].get("ups_custom_models", [])]
            known = {model.model for model in self.ups_window.custom_models}
            self.ups_window.custom_models.extend(model for model in custom if model.model not in known)
            self.ups_window._chemistry_changed()
            self.ups_window._apply_inputs(modules["ups"].model_dump(mode="json"))
            self.ups_window.results = None
            self.ups_window.output.setPlainText("Workspace loaded. Click Calculate to regenerate results and diagrams.")
        for key in ("generator", "charger", "solar"):
            if key in modules:
                page = self.pages[key]
                assert hasattr(page, "apply_inputs")
                page.apply_inputs(modules[key].model_dump(mode="json"))  # type: ignore[attr-defined]
