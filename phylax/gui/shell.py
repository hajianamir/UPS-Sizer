"""Ten-module navigation shell for the Phylax engineering suite.

The accepted UPS workspace (``MainWindow``) is embedded unchanged as the
first page; screening modules are sibling pages. The shell owns navigation,
the window title, the theme toggle, and the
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
from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMenu,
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
from .pages.cable_page import CablePage
from .pages.transformer_page import TransformerPage
from .pages.ats_page import ATSPage
from .pages.capacitor_page import CapacitorPage
from .pages.harmonic_page import HarmonicPage
from .pages.conduit_page import ConduitPage
from .pages.cable_tray_page import CableTrayPage
from .pages.ground_grid_page import GroundGridPage
from .pages.protection_coordination_page import ProtectionCoordinationPage
from .pages.busbar_page import BusbarPage
from .settings_dialog import SettingsDialog
from .theme.manager import ThemeManager
from .welcome import WelcomeDialog
from .widgets.ps_nav_rail import PSNavRail
from .widgets.plot_theme import apply_plot_theme
from .widgets.svg_theme import recolor_svg

# Preserve the original five top-level groups so existing workflows retain
# their stable shell structure. The additional pages appear as expanded child
# entries and remain separate, persistent pages in the group stacks below.
MODULES = [
    ("ups", "UPS Sizing", "Accepted UPS & battery workspace (unchanged)."),
    ("generator", "Diesel Generator", "Generator screening: duty rating, starting steps, derating, voltage dip, fuel and tank."),
    ("charger", "Battery Charger DC", "DC charger screening: IEEE 946 sizing, AC input."),
    ("solar", "Solar PV", "Solar screening: off-grid array + battery, or on-grid yield + economics."),
    ("motor", "Motor Sizing", "Application load, motor rating, starting, torque-speed and environmental screening."),
]
ADDITIONAL_MODULES = [
    ("cable", "Cable Sizing (AC / DC)", "Ampacity, derating, steady and motor-starting voltage-drop screen."),
    ("transformer", "Transformer Sizing", "Demand, growth, site derating, harmonic K-factor and fault-level screen."),
    ("ats", "ATS Sizing", "Continuous-current frame and upstream-device-dependent WCR screening."),
    ("capacitor", "Capacitor Bank Sizing", "Power-factor correction, resonance, detuning and capacitor operating limits."),
    ("harmonic", "Harmonic & Filter Sizing", "Passive filter component and frequency-scan screening against IEEE 519 targets."),
    ("conduit", "Conduit / Flexible Conduit", "IEC 60364 / 61386 & NEC Ch. 9 fill, 3-conductor jamming and bend screening."),
    ("cable_tray", "Cable Tray / Ladder", "Usable cross-section fill, single-layer width, SWL load-span and deflection screen."),
    ("ground_grid", "Ground Grid Sizing", "IEEE Std 80-2013 touch/step voltage, Sverak Rg, GPR and conductor sizing screen."),
    ("protection_coordination", "Protection Coordination", "IEEE 242 Table 15-3 CTI matrix, IEC 60255 / IEEE C37.112 curve sweep and crossing check."),
    ("busbar", "Busbar Sizing", "DIN 43671 rating, adiabatic SC thermal withstand and IEC 60865-1 force/stress screen."),
]
ALL_MODULES = MODULES + ADDITIONAL_MODULES
MODULE_GROUPS = {
    "cable": "ups",
    "transformer": "ups",
    "conduit": "ups",
    "cable_tray": "ups",
    "busbar": "ups",
    "ats": "generator",
    "ground_grid": "generator",
    "capacitor": "charger",
    "protection_coordination": "charger",
    "harmonic": "solar",
}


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
    """First-run welcome describing the screening modules.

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
        # The shell owns the shared stylesheet for its embedded page. Remove
        # the standalone window's stylesheet and disconnect its standalone
        # theme slot so Qt only repolishes this widget tree through one owner.
        self.ups_window.setStyleSheet("")
        try:
            self.theme_manager.theme_changed.disconnect(self.ups_window._on_manager_theme_changed)
        except (RuntimeError, TypeError):
            pass
        # QSettings backends persist booleans as "true"/"false" strings, which
        # plain bool() reads as True. Normalize the embedded window's theme
        # flag from the shared setting so both panes always agree.
        self.ups_window._dark = settings_bool(self.settings, "dark_theme", False)
        if hasattr(self.ups_window, "theme_button"):
            self.ups_window.theme_button.hide()  # the shell has the single theme control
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
            "cable": CablePage(),
            "transformer": TransformerPage(),
            "ats": ATSPage(),
            "capacitor": CapacitorPage(),
            "harmonic": HarmonicPage(),
            "conduit": ConduitPage(),
            "cable_tray": CableTrayPage(),
            "ground_grid": GroundGridPage(),
            "protection_coordination": ProtectionCoordinationPage(),
            "busbar": BusbarPage(),
        }
        self._build_ui()
        self._apply_theme()
        self._select_module("ups")
        self.theme_manager.theme_changed.connect(self._on_theme_changed)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._build_menus()
        toolbar = QToolBar("Workspace")
        self.toolbar = toolbar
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
        self.tree.setRootIsDecorated(True)
        self._nav_items = {}
        group_items = {}
        for key, title, tip in MODULES:
            item = self.tree.add_module_item(key, title, tip)
            self._nav_items[key] = item
            group_items[key] = item
        for key, title, tip in ADDITIONAL_MODULES:
            item = QTreeWidgetItem([title])
            item.setData(0, Qt.UserRole, key)
            item.setToolTip(0, tip)
            group_items[MODULE_GROUPS[key]].addChild(item)
            self._nav_items[key] = item
        for item in group_items.values(): item.setExpanded(True)
        self.tree.currentItemChanged.connect(self._on_tree_changed)
        splitter.addWidget(self.tree)
        self.stack = QStackedWidget()
        self.stack.setMinimumSize(0, 0)
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.module_stacks = {}
        self._group_indices = {}
        for group_index, (key, _, _) in enumerate(MODULES):
            group_stack = QStackedWidget()
            group_stack.setMinimumSize(0, 0)
            group_stack.addWidget(self.pages[key])
            self._group_indices[key] = (group_index, 0)
            child_index = 1
            for child_key, _, _ in ADDITIONAL_MODULES:
                if MODULE_GROUPS[child_key] == key:
                    group_stack.addWidget(self.pages[child_key])
                    self._group_indices[child_key] = (group_index, child_index)
                    child_index += 1
            self.module_stacks[key] = group_stack
            self.stack.addWidget(group_stack)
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
        # Do not repolish the shell synchronously from ThemeManager's signal;
        # Qt can crash while the style engine is walking this nested widget tree.
        # Coalesce rapid changes and apply the latest mode once signal delivery
        # and the whole current event stack have completed.
        if not getattr(self, "_theme_update_pending", False):
            self._theme_update_pending = True
            QTimer.singleShot(0, self._apply_queued_theme)
        self._refresh_embedded_ups_theme()
        if hasattr(self, "tree"):
            self.tree.refresh_icons()
        for page in getattr(self, "pages", {}).values():
            for method in ("refresh_diagram_theme", "refresh_plot_theme"):
                refresh = getattr(page, method, None)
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
            ("cable", "Cable parameters"),
            ("transformer", "Transformer parameters"),
            ("ats", "ATS parameters"),
            ("capacitor", "Capacitor bank parameters"),
            ("harmonic", "Harmonic and filter parameters"),
            ("conduit", "Conduit sizing parameters"),
            ("cable_tray", "Cable tray sizing parameters"),
            ("ground_grid", "Ground grid sizing parameters"),
            ("protection_coordination", "Protection coordination parameters"),
            ("busbar", "Busbar sizing parameters"),
        ):
            help_menu.addAction(label, lambda _checked=False, topic=key: open_engineering_help(self, topic))
        help_menu.addSeparator()
        help_menu.addAction(lucide_icon("info"), "About Phylax", self.show_about)

    def closeEvent(self, event) -> None:
        """Disconnect the singleton theme broadcaster before a window closes.

        Pytest and the real application can create/close several shell windows
        during one process lifetime. Disconnect explicitly so a later theme
        change never invokes a slot on a closed Qt wrapper.
        """
        try:
            self.theme_manager.theme_changed.disconnect(self._on_theme_changed)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)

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
            self._refresh_embedded_ups_theme()

    # ------------------------------------------------------------ navigation
    def _on_tree_changed(self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        self._select_module(current.data(0, Qt.UserRole))

    def _select_module(self, key: str) -> None:
        group_index, page_index = self._group_indices[key]
        group_key = MODULES[group_index][0]
        self.stack.setCurrentIndex(group_index)
        self.module_stacks[group_key].setCurrentIndex(page_index)
        self.tree.setCurrentItem(self._nav_items[key])
        self._current_module_key = key
        title = next(module[1] for module in ALL_MODULES if module[0] == key)
        self.setWindowTitle(f"Phylax {APP_VERSION} — {title}")

    def current_module(self) -> str:
        return self._current_module_key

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
        self._refresh_embedded_ups_theme()

    def _apply_queued_theme(self) -> None:
        self._theme_update_pending = False
        self._apply_theme()

    def _apply_theme(self) -> None:
        self.settings.sync()
        if not getattr(self, "_theme_initialized", False):
            # Establish the inherited shell stylesheet once. Theme changes and
            # navigation then update only the visible page and compact chrome;
            # repolishing the full ten-page tree has crashed Qt offscreen.
            self.theme_manager.apply(self)
            self._theme_initialized = True
        else:
            key = getattr(self, "_current_module_key", "ups")
            page = self.pages.get(key, self.ups_window)
            # MainWindow is a QMainWindow embedded as a page; target its
            # central contents so Qt does not rebuild a nested window style.
            page_target = page.centralWidget() if page is self.ups_window else page
            # Plot canvases are native QtAgg widgets. Restrict repolishing of
            # plot-heavy module pages to their form pane; their diagrams and
            # plots receive explicit palette/theme refreshes below.
            if page is not self.ups_window and hasattr(page, "plot_canvas"):
                splitter = page.findChild(QSplitter)
                if splitter is not None:
                    page_target = splitter.widget(0)
            targets: list[QWidget] = [page_target or page, self.tree, self.menuBar(), self.toolbar, self.statusBar()]
            targets.extend(self.menuBar().findChildren(QMenu))
            for target in targets:
                self.theme_manager.apply(target)
        self.ups_window._dark = self.theme_manager.is_dark

    def _refresh_embedded_ups_theme(self) -> None:
        """Retint the frozen UPS module without reapplying its window QSS."""
        manager = self.theme_manager
        window = self.ups_window
        window._dark = manager.is_dark
        if hasattr(window, "theme_button"):
            window.theme_button.setIcon(lucide_icon("sun" if window._dark else "moon"))
        mode = manager.resolved_mode()
        if getattr(window, "_last_visual_mode", None) == mode:
            return
        window._last_visual_mode = mode
        for key, figure in getattr(window, "curve_figures", {}).items():
            apply_plot_theme(figure, mode)
            if key in getattr(window, "plots", {}):
                window.plots[key].set_figure(figure)
        if getattr(window, "sld_svg", "") and hasattr(window, "sld"):
            window.sld.load(recolor_svg(window.sld_svg, mode).encode("utf-8"))

    # ------------------------------------------------------------- workspace
    def _collect_sections(self) -> dict[str, Any]:
        """Collect validated inputs for all ten modules; raises on failure."""
        try:
            sections: dict[str, Any] = {"ups": self.ups_window._input_model()}
        except (ValidationError, ValueError) as exc:
            raise ValueError(f"UPS inputs are incomplete: {exc}") from exc
        for key, title, _tip in ALL_MODULES:
            if key == "ups":
                continue
            page = self.pages[key]
            try:
                sections[key] = page.current_inputs()  # type: ignore[attr-defined]
            except (ValidationError, ValueError) as exc:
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
                charger=sections["charger"], solar=sections["solar"], motor=sections["motor"],
                cable=sections["cable"], transformer=sections["transformer"], ats=sections["ats"],
                capacitor=sections["capacitor"], harmonic=sections["harmonic"],
                conduit=sections["conduit"], cable_tray=sections["cable_tray"],
                ground_grid=sections["ground_grid"],
                protection_coordination=sections["protection_coordination"],
                busbar=sections["busbar"],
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
        for key, _title, _tip in ALL_MODULES:
            if key == "ups" or key == "motor":
                continue
            if key in modules:
                self.pages[key].apply_inputs(modules[key].model_dump(mode="json"))  # type: ignore[attr-defined]
        motor_inputs = modules.get("motor")
        if motor_inputs is not None:
            self.pages["motor"].apply_inputs(motor_inputs.model_dump(mode="json"))  # type: ignore[attr-defined]
        else:
            # Read workspaces created before Motor Sizing became a section.
            legacy_motor_inputs = workspace["metadata"].get("motor_inputs")
            if isinstance(legacy_motor_inputs, dict):
                self.pages["motor"].apply_inputs(legacy_motor_inputs)  # type: ignore[attr-defined]


__all__ = ["MODULES", "ADDITIONAL_MODULES", "ALL_MODULES", "PlatformWelcomeDialog", "ShellWindow", "settings_bool"]
