"""Four-module navigation shell: UPS + generator + charger + solar.

The accepted UPS workspace (``MainWindow``) is embedded unchanged as the
first page; the three new screening modules are sibling pages. The shell
owns module navigation, the window title, the theme toggle, and the
app-level ``.phylax`` workspace save/load. Page widgets persist for the
application lifetime, so per-module inputs and results survive navigation.

Presentation in this module is token-driven (``phylax.gui.theme``): the
navigation rail is a :class:`PSNavRail` with Lucide module glyphs, the
toolbar/menu icons come from the bundled Lucide set, and theme changes flow
through :class:`ThemeManager` (the ``dark_theme`` settings key stays in sync
for the embedded window and the CI launch test).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError
from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QTreeWidgetItem,
    QWidget,
)

from ..core.battery import BatteryModel
from ..core.paths import data_dir
from ..core.workspace import load_workspace, save_workspace
from .about_dialog import build_about_text
from .help_viewer import open_engineering_help
from .icons import icon as lucide_icon
from .main_window import APP_VERSION, MainWindow
from .pages import ChargerPage, GeneratorPage, SolarPage
from .pages.motor_page import MotorPage
from .settings_dialog import SettingsDialog
from .theme.manager import ThemeManager
from .welcome import WelcomeDialog
from .widgets.ps_nav_rail import PSNavRail

MODULES = [
    ("ups", "UPS Sizing", "Accepted UPS & battery workspace (unchanged)."),
    ("generator", "Diesel Generator", "Generator screening: duty rating, starting steps, derating, voltage dip, fuel and tank."),
    ("charger", "Battery Charger DC", "DC charger screening: IEEE 946 sizing, AC input."),
    ("solar", "Solar PV", "Solar screening: off-grid array + battery, or on-grid yield + economics."),
    ("motor", "Motor Sizing", "Application load, motor rating, starting, torque-speed and environmental screening."),
]


def settings_bool(settings: QSettings, key: str, default: bool = False) -> bool:
    """Read a boolean setting robustly across QSettings backends.

    The Windows registry backend returns booleans as the strings
    ``"true"``/``"false"``, for which plain ``bool(value)`` is always True.
    """
    value = settings.value(key, default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


class PlatformWelcomeDialog(WelcomeDialog):
    """First-run welcome describing the four screening modules.

    Stable shell-level name for the shared :class:`WelcomeDialog`; the entry
    point keeps importing this symbol.
    """


class ShellWindow(QMainWindow):
    """Left-rail + stacked-pages application shell."""

    def __init__(self):
        super().__init__()
        self.settings = QSettings("Phylax", "Phylax")
        self.theme_manager = ThemeManager.instance()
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
            "motor": MotorPage(),
        }
        self._build_ui()
        self._apply_theme()
        self._select_module("ups")
        self.theme_manager.theme_changed.connect(self._on_theme_changed)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._build_menus()
        toolbar = QToolBar("Workspace")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toolbar.setIconSize(QSize(18, 18))
        toolbar.addAction(lucide_icon("save"), "Save workspace", self.save_workspace)
        toolbar.addAction(lucide_icon("load"), "Open workspace", self.open_workspace)
        self.nav_action = toolbar.addAction(
            lucide_icon("panel-left"), "Hide navigation", self.toggle_navigation)
        self.theme_action = toolbar.addAction(
            lucide_icon("theme"), "Theme", self.toggle_theme)
        toolbar.addAction(lucide_icon("help"), "Help", lambda: open_engineering_help(self))
        self.addToolBar(toolbar)
        splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(splitter)
        self.tree = PSNavRail()
        self.tree.setMinimumWidth(160)
        self.tree.setMaximumWidth(240)
        for key, title, tip in MODULES:
            self.tree.add_module_item(key, title, tip)
        self.tree.currentItemChanged.connect(self._on_tree_changed)
        splitter.addWidget(self.tree)
        self.stack = QStackedWidget()
        self.stack.setMinimumSize(0, 0)
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        for key, _, _ in MODULES:
            self.stack.addWidget(self.pages[key])
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, True)
        splitter.setCollapsible(1, False)
        splitter.setSizes([210, 1290])
        self.splitter = splitter
        self.statusBar().showMessage("Ready — pick a module and click Calculate.")

    def _on_theme_changed(self, _mode: str) -> None:
        """Refresh every themed surface (shell, embedded UPS, diagrams).

        The manager emits only on real mode changes and each apply skips
        unchanged stylesheets, so this handler cannot recurse.
        """
        self._apply_theme()
        self.ups_window._apply_theme()
        if hasattr(self, "tree"):
            self.tree.refresh_icons()
        for page in getattr(self, "pages", {}).values():
            refresh = getattr(page, "refresh_diagram_theme", None)
            if callable(refresh):
                refresh()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(lucide_icon("save"), "Save workspace", self.save_workspace, "Ctrl+S")
        file_menu.addAction(lucide_icon("load"), "Open workspace", self.open_workspace, "Ctrl+O")
        file_menu.addSeparator()
        file_menu.addAction(lucide_icon("settings"), "Settings", self.show_settings, "Ctrl+,")
        view_menu = self.menuBar().addMenu("&View")
        self.nav_menu_action = view_menu.addAction("Hide navigation", self.toggle_navigation)
        view_menu.addAction("Theme", self.toggle_theme)
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(lucide_icon("help"), "Engineering help", lambda: open_engineering_help(self), "F1")
        for key, label in (
            ("ups", "UPS parameters"),
            ("generator", "Generator parameters"),
            ("charger", "Charger parameters"),
            ("solar", "Solar parameters"),
            ("motor", "Motor parameters"),
        ):
            help_menu.addAction(label, lambda _checked=False, topic=key: open_engineering_help(self, topic))
        help_menu.addSeparator()
        help_menu.addAction(lucide_icon("info"), "About Phylax", self.show_about)

    def show_about(self) -> None:
        # Frozen contract (test_help_viewer): the Help-menu About action calls
        # QMessageBox.about with the version in the body. The body keeps every
        # previous line verbatim and appends runtime/bundle credits.
        QMessageBox.about(self, "About Phylax", build_about_text(APP_VERSION))

    def show_settings(self) -> None:
        dialog = SettingsDialog(self)
        if dialog.exec():
            # The dialog persists + broadcasts (the theme_changed handler
            # refreshes every surface); mirror the flag explicitly as well so
            # both panes always agree.
            self.ups_window._dark = self.theme_manager.is_dark
            self._apply_theme()
            self.ups_window._apply_theme()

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
        self.theme_manager.toggle()
        # The theme_changed handler re-applies every surface; mirror the flag
        # explicitly as well so the embedded window agrees even if a future
        # caller disconnects the broadcast.
        self.ups_window._dark = self.theme_manager.is_dark
        self._apply_theme()
        self.ups_window._apply_theme()

    def _apply_theme(self) -> None:
        self.settings.sync()
        # Window-level stylesheet (content identical to the generated QSS
        # resource): children inherit it, and the pinned styleSheet() hook
        # keeps working. Cheap when unchanged (manager skips re-polish).
        self.theme_manager.apply(self)
        self.ups_window._dark = self.theme_manager.is_dark

    # ------------------------------------------------------------- workspace
    def _collect_sections(self) -> dict[str, Any]:
        """Collect validated inputs for all five modules; raises on failure."""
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
        try:
            sections["motor"] = self.pages["motor"].current_inputs()
        except (ValidationError, ValueError) as exc:
            raise ValueError(f"Motor Sizing inputs are incomplete:\n{exc}") from exc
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
                charger=sections["charger"], solar=sections["solar"], motor=sections["motor"],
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
        motor_inputs = modules.get("motor")
        if motor_inputs is not None:
            self.pages["motor"].apply_inputs(motor_inputs.model_dump(mode="json"))  # type: ignore[attr-defined]
        else:
            # Read workspaces created by the first Motor Sizing iteration.
            legacy_motor_inputs = workspace["metadata"].get("motor_inputs")
            if isinstance(legacy_motor_inputs, dict):
                self.pages["motor"].apply_inputs(legacy_motor_inputs)  # type: ignore[attr-defined]


__all__ = ["MODULES", "PlatformWelcomeDialog", "ShellWindow", "settings_bool"]
