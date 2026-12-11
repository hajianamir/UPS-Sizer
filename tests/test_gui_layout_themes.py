"""Responsive layout and live menu/combo-popup theme regression tests."""
from __future__ import annotations

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QComboBox, QMenu, QScrollArea, QSplitter, QTabWidget

from phylax.gui.main_window import MainWindow
from phylax.gui.shell import ShellWindow
from phylax.gui.theme.manager import ThemeManager
from phylax.gui.theme.tokens import DARK_TOKENS, LIGHT_TOKENS


def test_shell_and_workspace_resize_down_without_forced_minimum(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    shell.show()
    shell.resize(1000, 700)
    qtbot.wait(20)
    assert shell.size().width() == 1000
    assert shell.size().height() == 700
    assert sum(shell.splitter.sizes()) == shell.splitter.width() - shell.splitter.handleWidth()
    ups_splitter = shell.ups_window.findChild(type(shell.splitter))
    assert ups_splitter is not None
    wide_results_width = ups_splitter.sizes()[1]

    shell.resize(800, 600)
    qtbot.wait(20)
    assert shell.size().width() == 800
    assert shell.size().height() == 600
    assert sum(shell.splitter.sizes()) == shell.splitter.width() - shell.splitter.handleWidth()
    assert ups_splitter.sizes()[1] < wide_results_width

    shell._select_module("generator")
    page = shell.pages["generator"]
    splitters = page.findChildren(type(shell.splitter))
    assert splitters
    module_splitter = splitters[0]
    assert sum(module_splitter.sizes()) == module_splitter.width() - module_splitter.handleWidth()
    assert all(size > 0 for size in module_splitter.sizes())


def test_standalone_ups_workspace_resizes_and_uses_scrollable_tab_strips(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    window.resize(900, 650)
    qtbot.wait(20)
    assert window.size().width() == 900
    assert window.size().height() == 650
    assert window.workspace_tabs.usesScrollButtons()
    assert window.findChild(QScrollArea, "ActionButtonStrip") is not None
    design_splitter = window.workspace_tabs.widget(0).findChild(QSplitter)
    assert design_splitter is not None
    wide_results_width = design_splitter.sizes()[1]
    for tab_widget in window.findChildren(QTabWidget):
        assert tab_widget.usesScrollButtons()

    window.resize(700, 520)
    qtbot.wait(20)
    assert window.size().width() == 700
    assert window.size().height() == 520
    assert design_splitter.sizes()[1] < wide_results_width


def test_menu_and_combo_popup_colors_follow_both_themes(qtbot):
    manager = ThemeManager.instance()
    original = manager.mode
    shell = ShellWindow()
    qtbot.addWidget(shell)
    combo = shell.ups_window.fields["chemistry"]
    assert isinstance(combo, QComboBox)
    menu_action = shell.menuBar().actions()[0]
    menu = menu_action.menu()
    assert isinstance(menu, QMenu)

    try:
        for mode, tokens in (("light", LIGHT_TOKENS), ("dark", DARK_TOKENS)):
            manager.set_mode(mode)
            qtbot.wait(10)
            popup = combo.view()
            assert popup.palette().color(QPalette.Base).name().lower() == tokens["surface"].lower()
            assert popup.palette().color(QPalette.Text).name().lower() == tokens["text"].lower()
            assert menu.palette().color(QPalette.Window).name().lower() == tokens["surface"].lower()
            assert menu.palette().color(QPalette.Text).name().lower() == tokens["text"].lower()
            stylesheet = shell.styleSheet()
            assert "QMenu::item:selected" in stylesheet
            assert "QComboBox QAbstractItemView::item:selected" in stylesheet
    finally:
        manager.set_mode(original if original in ("light", "dark", "auto") else "light")
