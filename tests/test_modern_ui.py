"""Modern interface contract: Fusion baseline, icons, headers, themes."""
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QToolBar

from phylax.gui.main_window import MainWindow
from phylax.gui.pages import ChargerPage, GeneratorPage, SolarPage
from phylax.gui.shell import MODULES, ShellWindow

RESOURCES = Path(__file__).resolve().parent.parent / "phylax" / "gui" / "resources"


def test_configure_application_sets_modern_baseline():
    # Changing QApplication's base style after pytest has created and styled
    # many widgets can invalidate Qt's per-widget stylesheet proxies. Verify
    # the real initialization path in a clean process instead.
    code = (
        "from PySide6.QtWidgets import QApplication; "
        "from phylax.__main__ import configure_application; "
        "app=QApplication([]); configure_application(app); "
        "print(app.style().objectName() + '|' + app.font().family())"
    )
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + "\\n" + result.stderr
    assert result.stdout.strip().endswith("fusion|Segoe UI")


def test_shell_toolbar_has_icons_and_single_status_bar(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    toolbars = shell.findChildren(QToolBar)
    assert len(toolbars) == 1
    toolbar = toolbars[0]
    assert toolbar.toolButtonStyle() == Qt.ToolButtonTextBesideIcon
    assert toolbar.actions()
    for action in toolbar.actions():
        assert not action.icon().isNull(), action.text()
    assert shell.ups_window.statusBar().isHidden()

    standalone = MainWindow()
    qtbot.addWidget(standalone)
    assert not standalone.statusBar().isHidden()


def test_navigation_items_have_module_markers(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    assert shell.tree.topLevelItemCount() == 5
    for index in range(len(MODULES)):
        assert not shell.tree.topLevelItem(index).icon(0).isNull()


def test_main_window_actions_carry_icons(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert not window.calculate_button.icon().isNull()
    by_text: dict[str, list] = {}
    for button in window.findChildren(QPushButton):
        by_text.setdefault(button.text(), []).append(button)
    for label in ("Calculate", "Save project", "Open project", "Engineering help", "Theme"):
        assert label in by_text, label
        assert any(not button.icon().isNull() for button in by_text[label]), label


def test_module_pages_have_headers_and_primary_calculate(qtbot):
    cases = (
        (GeneratorPage, "Diesel Generator", "starting steps"),
        (ChargerPage, "Battery Charger DC", "IEEE 946"),
        (SolarPage, "Solar PV", "yield"),
    )
    for page_class, title, subtitle_probe in cases:
        page = page_class()
        qtbot.addWidget(page)
        titles = [label for label in page.findChildren(QLabel) if label.objectName() == "Title"]
        assert len(titles) == 1
        assert titles[0].text() == title
        assert any(subtitle_probe in label.text() for label in page.findChildren(QLabel))
        assert page.help_button.objectName() == "HelpButton"
        assert not page.help_button.icon().isNull()
        assert page.calculate_button.objectName() == "PrimaryButton"
        assert not page.calculate_button.icon().isNull()


def test_themes_cover_modern_controls():
    for name in ("light.qss", "dark.qss"):
        qss = (RESOURCES / name).read_text(encoding="utf-8")
        for selector in (
            "QMenuBar", "QMenu::item", "QToolBar", "QToolButton",
            "QTreeWidget::item", "QCheckBox::indicator", "QRadioButton::indicator",
            "QListWidget::item", "#HelpButton", "#PrimaryButton", "#ToolButton",
            "QSplitter::handle", "QGroupBox::title", "QHeaderView::section",
        ):
            assert selector in qss, (name, selector)
