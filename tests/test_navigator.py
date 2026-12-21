"""Navigator contract: rail/tree/stack stay in sync via mouse + keyboard."""
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest

from phylax.gui.settings_dialog import SettingsDialog
from phylax.gui.shell import MODULES, ShellWindow
from phylax.gui.theme.manager import DARK_THEME_KEY, THEME_MODE_KEY, ThemeManager


@pytest.fixture()
def _theme_settings_restored():
    settings = QSettings("Phylax", "Phylax")
    mode, dark = settings.value(THEME_MODE_KEY), settings.value(DARK_THEME_KEY)
    yield
    if mode is None:
        settings.remove(THEME_MODE_KEY)
    else:
        settings.setValue(THEME_MODE_KEY, mode)
    if dark is None:
        settings.remove(DARK_THEME_KEY)
    else:
        settings.setValue(DARK_THEME_KEY, dark)
    ThemeManager.instance().apply_baseline()


def test_tree_selection_drives_stack_and_title(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    for index, (key, title, _) in enumerate(MODULES):
        shell.tree.setCurrentItem(shell.tree.topLevelItem(index))
        assert shell.current_module() == key
        assert shell.stack.currentIndex() == index
        assert shell.windowTitle().endswith(title)


def test_select_module_syncs_tree_current_item(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    for key, _, _ in MODULES:
        shell._select_module(key)
        assert shell.current_module() == key
        current = shell.tree.currentItem()
        assert current is not None
        assert current.data(0, Qt.UserRole) == key


def test_keyboard_navigation_moves_between_modules(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    shell.show()
    shell.tree.setFocus()
    shell.tree.setCurrentItem(shell.tree.topLevelItem(0))
    assert shell.current_module() == "ups"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "cable"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "transformer"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "conduit"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "cable_tray"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "busbar"
    QTest.keyClick(shell.tree, Qt.Key_Down)
    assert shell.current_module() == "generator"
    QTest.keyClick(shell.tree, Qt.Key_Up)
    assert shell.current_module() == "busbar"


def test_navigation_toggle_flips_labels(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    shell.show()
    shell.toggle_navigation()
    assert not shell.tree.isVisible()
    assert shell.nav_action.text() == "Show navigation"
    assert shell.nav_menu_action.text() == "Show navigation"
    shell.toggle_navigation()
    assert shell.tree.isVisible()
    assert shell.nav_action.text() == "Hide navigation"


def test_theme_round_trip_returns_to_start(qtbot, _theme_settings_restored):
    manager = ThemeManager.instance()
    manager.set_mode("light")
    shell = ShellWindow()
    qtbot.addWidget(shell)
    assert shell.ups_window._dark is False
    assert shell.ups_window.styleSheet() == ""  # embedded UPS inherits shell QSS
    shell.toggle_theme()
    qtbot.wait(10)  # queued styles are applied after ThemeManager emits
    assert shell.ups_window._dark is True
    assert "dark theme" in shell.ups_window.centralWidget().styleSheet()
    shell.toggle_theme()
    qtbot.wait(10)
    assert shell.ups_window._dark is False
    assert "light theme" in shell.ups_window.centralWidget().styleSheet()


def test_settings_dialog_changes_and_persists_theme(qtbot, _theme_settings_restored):
    manager = ThemeManager.instance()
    manager.set_mode("light")
    shell = ShellWindow()
    qtbot.addWidget(shell)
    dialog = SettingsDialog(shell)
    qtbot.addWidget(dialog)
    assert dialog.theme_control.current_key() == "light"
    dialog.theme_control.set_current_key("dark")
    assert dialog.theme_control.current_key() == "dark"
    dialog.accept()
    assert manager.resolved_mode() == "dark"
    assert shell.ups_window._dark is True
    dialog2 = SettingsDialog(shell)
    qtbot.addWidget(dialog2)
    assert dialog2.theme_control.current_key() == "dark"
