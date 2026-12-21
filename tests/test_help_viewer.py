"""Help resolution/opening, shell/page entry points, launch verification."""
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import phylax.gui.help_viewer as viewer
import phylax.gui.pages.base as page_base
import phylax.gui.shell as shell_module
from phylax.gui.help_viewer import (
    CHM_FILENAME,
    HELP_TOPICS,
    find_help_file,
    open_engineering_help,
    open_help_file,
)
from phylax.gui.main_window import MainWindow
from phylax.gui.pages import ChargerPage, GeneratorPage, SolarPage
from phylax.gui.shell import ShellWindow


def _fake_sys(monkeypatch, **attrs):
    values = {"platform": "win32", "frozen": False, "executable": sys.executable}
    values.update(attrs)
    namespace = types.SimpleNamespace(**values)
    monkeypatch.setattr(viewer, "sys", namespace)
    return namespace


def _write(path: Path, data: bytes = b"ITSFfake") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_find_help_file_prefers_bundled_chm_and_all_topics_exist():
    resolved = find_help_file()
    assert resolved.is_file()
    assert resolved.name == CHM_FILENAME
    for topic in HELP_TOPICS.values():
        assert find_help_file(topic).is_file(), topic


def test_find_help_file_checks_portable_dir_when_frozen(tmp_path, monkeypatch):
    _fake_sys(monkeypatch, frozen=True, executable=str(tmp_path / "app" / "Phylax.exe"), platform="win32")
    monkeypatch.setattr(viewer, "bundled_path", lambda *parts: tmp_path / "missing" / parts[-1])
    portable = _write(tmp_path / "app" / CHM_FILENAME)
    assert find_help_file() == portable


def test_find_help_file_falls_back_to_source_tree(tmp_path, monkeypatch):
    _fake_sys(monkeypatch, frozen=False)
    monkeypatch.setattr(viewer, "bundled_path", lambda *parts: tmp_path / "missing" / parts[-1])
    resolved = find_help_file()
    assert resolved.is_file()
    assert resolved.name == CHM_FILENAME


def test_open_help_file_uses_chm_association_on_windows(monkeypatch, tmp_path):
    _fake_sys(monkeypatch, platform="win32")
    chm = _write(tmp_path / CHM_FILENAME)
    html = _write(tmp_path / "index.html", b"<html></html>")
    started = []
    monkeypatch.setattr(viewer, "os", types.SimpleNamespace(startfile=lambda path: started.append(path)))
    assert open_help_file(None, chm, html) is True
    assert started == [str(chm)]


def test_open_help_file_falls_back_to_hh_when_startfile_fails(qtbot, monkeypatch, tmp_path):
    window = MainWindow()
    qtbot.addWidget(window)
    _fake_sys(monkeypatch, platform="win32")
    chm = _write(tmp_path / CHM_FILENAME)
    html = _write(tmp_path / "index.html", b"<html></html>")

    def boom(path):
        raise OSError("no .chm association")

    monkeypatch.setattr(viewer, "os", types.SimpleNamespace(startfile=boom))
    calls = []
    monkeypatch.setattr(viewer, "_start_html_help", lambda container, topic: calls.append((str(container), topic)) or True)
    assert open_help_file(window, chm, html) is True
    assert calls == [(str(chm), None)]
    assert "HTML Help" in window.statusBar().currentMessage()


def test_open_help_file_topic_deep_link_prefers_hh(monkeypatch, tmp_path):
    _fake_sys(monkeypatch, platform="win32")
    chm = _write(tmp_path / CHM_FILENAME)
    html = _write(tmp_path / "index.html", b"<html></html>")
    started = []
    monkeypatch.setattr(viewer, "os", types.SimpleNamespace(startfile=lambda path: started.append(path)))
    calls = []
    monkeypatch.setattr(viewer, "_start_html_help", lambda container, topic: calls.append(topic) or True)
    assert open_help_file(None, chm, html, topic="generator-parameters.html") is True
    assert calls == ["generator-parameters.html"]
    assert started == []


def test_open_help_file_html_fallback_when_chm_missing(qtbot, monkeypatch, tmp_path):
    window = MainWindow()
    qtbot.addWidget(window)
    _fake_sys(monkeypatch, platform="linux")
    html = _write(tmp_path / "index.html", b"<html></html>")
    opened = []
    monkeypatch.setattr(
        viewer, "QDesktopServices", types.SimpleNamespace(openUrl=lambda url: opened.append(url.toLocalFile()) or True)
    )
    assert open_help_file(window, tmp_path / "missing.chm", html) is True
    # QUrl.toLocalFile() returns forward slashes; Path normalizes per platform.
    assert [Path(entry) for entry in opened] == [html]
    assert "HTML help" in window.statusBar().currentMessage()


def test_open_help_file_reports_when_nothing_exists(monkeypatch, tmp_path):
    _fake_sys(monkeypatch, platform="linux")
    boxes = []
    monkeypatch.setattr(viewer, "QMessageBox", types.SimpleNamespace(information=lambda *args: boxes.append(args) or 0))
    monkeypatch.setattr(viewer, "QDesktopServices", types.SimpleNamespace(openUrl=lambda url: False))
    assert open_help_file(None, tmp_path / "a.chm", tmp_path / "b.html") is False
    assert len(boxes) == 1
    assert "not found" in boxes[0][2]


def test_start_html_help_builds_topic_target(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        viewer, "QProcess", types.SimpleNamespace(startDetached=lambda program, args: calls.append((program, args)) or True)
    )
    chm = tmp_path / "f.chm"
    assert viewer._start_html_help(chm, "solar-parameters.html") is True
    assert calls == [("hh.exe", [f"{chm}::/solar-parameters.html"])]
    assert viewer._start_html_help(chm, None) is True
    assert calls[1] == ("hh.exe", [f"{chm}::"])

    def fail(program, args):
        raise RuntimeError("no hh.exe")

    monkeypatch.setattr(viewer, "QProcess", types.SimpleNamespace(startDetached=fail))
    assert viewer._start_html_help(chm, None) is False


def test_open_engineering_help_opens_in_app_browser_with_module_topic(monkeypatch, qtbot):
    from PySide6.QtWidgets import QWidget
    calls = []
    parent = QWidget()
    qtbot.addWidget(parent)

    class FakeDialog:
        def __init__(self, parent, topic):
            calls.append((parent, topic))
        def setAttribute(self, *_args):
            pass
        def close(self):
            pass
        def show(self):
            pass
        def raise_(self):
            pass
        def activateWindow(self):
            pass

    monkeypatch.setattr(viewer, "EngineeringHelpDialog", FakeDialog)
    assert open_engineering_help(parent, "generator") is True
    assert calls == [(parent, "generator-parameters.html")]
    assert open_engineering_help(parent, "unknown-key") is True
    assert calls[1] == (parent, "suite-overview.html")


def test_help_browser_links_follow_live_theme_colors(qtbot):
    from PySide6.QtGui import QColor
    from phylax.gui.theme.manager import ThemeManager
    from phylax.gui.theme.tokens import DARK_TOKENS, LIGHT_TOKENS

    manager = ThemeManager.instance()
    original = manager.mode
    dialog = viewer.EngineeringHelpDialog(None, "index.html")
    qtbot.addWidget(dialog)
    try:
        for mode, tokens in (("light", LIGHT_TOKENS), ("dark", DARK_TOKENS)):
            manager.set_mode(mode)
            qtbot.wait(10)
            cursor = dialog.browser.document().find("Quick help")
            assert cursor.charFormat().isAnchor()
            assert cursor.charFormat().foreground().color() == QColor(tokens["primary"])
            assert tokens["surface"] in dialog.browser.document().defaultStyleSheet()
    finally:
        manager.set_mode(original if original in ("light", "dark", "auto") else "light")


def test_help_browser_exposes_contents_index_search_and_topic_navigation(qtbot):
    dialog = viewer.EngineeringHelpDialog(None, "solar-parameters.html")
    qtbot.addWidget(dialog)
    assert [dialog.navigation.tabText(i) for i in range(dialog.navigation.count())] == ["Contents", "Index"]
    assert dialog.contents.topLevelItemCount() >= 50
    assert dialog.index_list.count() >= 30
    assert dialog.browser.source().fileName() == "solar-parameters.html"
    dialog.index_search.setText("payback")
    assert [dialog.index_list.item(i).text() for i in range(dialog.index_list.count())] == ["simple payback"]
    dialog._open_index_item(dialog.index_list.item(0))
    assert dialog.browser.source().fileName() == "solar-parameters.html"
    assert dialog.browser.source().fragment() == "economics"


def test_shell_help_menu_lists_topics_and_about(qtbot, monkeypatch):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    help_menu = next(action.menu() for action in shell.menuBar().actions() if action.text() == "&Help")
    texts = [action.text() for action in help_menu.actions() if not action.isSeparator()]
    assert texts == [
        "Engineering help",
        "UPS parameters",
        "Generator parameters",
        "Charger parameters",
        "Solar parameters",
        "Motor parameters",
        "Cable parameters",
        "Transformer parameters",
        "ATS parameters",
        "Capacitor bank parameters",
        "Harmonic and filter parameters",
        "Conduit sizing parameters",
        "Cable tray sizing parameters",
        "Ground grid sizing parameters",
        "Protection coordination parameters",
        "Busbar sizing parameters",
        "About Phylax",
    ]
    calls = []
    monkeypatch.setattr(shell_module, "open_engineering_help", lambda parent, topic="suite": calls.append(topic) or True)
    by_text = {action.text(): action for action in help_menu.actions()}
    by_text["Engineering help"].trigger()
    by_text["Solar parameters"].trigger()
    by_text["Motor parameters"].trigger()
    assert calls == ["suite", "solar", "motor"]
    abouts = []
    monkeypatch.setattr(shell_module, "QMessageBox", types.SimpleNamespace(about=lambda *args: abouts.append(args)))
    by_text["About Phylax"].trigger()
    assert len(abouts) == 1
    assert "2.0.0" in abouts[0][2]


def test_module_pages_have_help_buttons(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(page_base, "open_engineering_help", lambda parent, topic="suite": calls.append(topic) or True)
    for page_class, key in ((GeneratorPage, "generator"), (ChargerPage, "charger"), (SolarPage, "solar")):
        page = page_class()
        qtbot.addWidget(page)
        assert page.help_button.objectName() == "HelpButton"
        page.help_button.click()
    assert calls == ["generator", "charger", "solar"]


def test_gui_launch_test_navigates_all_modules_and_resolves_help(tmp_path):
    output = tmp_path / "gui_launch_result.json"
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["PYTHONFAULTHANDLER"] = "1"
    completed = subprocess.run(
        [sys.executable, "-m", "phylax", "--gui-launch-test", "--output-dir", str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert completed.returncode == 0, completed.stdout + "\\n" + completed.stderr
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["status"] == "PASS"
    assert data["modules_navigated"] == [
        "ups", "generator", "charger", "solar", "motor",
        "cable", "transformer", "ats", "capacitor", "harmonic",
        "conduit", "cable_tray", "ground_grid", "protection_coordination", "busbar",
    ]
    assert data["theme_toggle_restored"] is True
    assert data["ups_embedded"] is True
    assert data["help_resolved_exists"] is True
    assert data["help_resolved"].endswith(CHM_FILENAME)
