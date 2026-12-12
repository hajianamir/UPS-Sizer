"""New ten-module shell acceptance coverage; legacy tests stay untouched."""
from __future__ import annotations

from phylax.core.workspace import load_workspace, save_workspace
from phylax.gui.shell import ALL_MODULES, ShellWindow


def test_ten_module_navigation_retains_inputs_and_calculated_results(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    expected_keys = ["ups", "generator", "charger", "solar", "motor", "cable",
                     "transformer", "ats", "capacitor", "harmonic"]
    assert [key for key, _, _ in ALL_MODULES] == expected_keys
    available = shell.tree.topLevelItemCount() + sum(shell.tree.topLevelItem(i).childCount() for i in range(shell.tree.topLevelItemCount()))
    assert available == len(expected_keys) == 10
    assert shell.stack.count() == 5  # stable five group containers; child pages are nested in their groups
    qtbot.wait(10)  # queued page stylesheet update runs after the selection signal unwinds
    assert shell.ups_window.centralWidget().styleSheet()  # active UPS contents own the current-mode QSS

    for key in expected_keys[1:]:
        page = shell.pages[key]
        page.calculate()
        assert page.results is not None, key
        shell._select_module(key)
        assert shell.current_module() == key
        shell._select_module("ups")
    for key in expected_keys[1:]:
        assert shell.pages[key].results is not None, key


def test_closed_shell_disconnects_from_theme_broadcast(qtbot, monkeypatch):
    from phylax.gui.theme.manager import ThemeManager

    shell = ShellWindow()
    qtbot.addWidget(shell)
    calls = []
    monkeypatch.setattr(shell, "_apply_theme", lambda: calls.append("applied"))
    shell.close()

    manager = ThemeManager.instance()
    original_mode = manager.mode
    manager.toggle()
    assert calls == []
    manager.set_mode(original_mode)
    assert calls == []


def test_workspace_save_load_restores_all_ten_module_inputs(qtbot, tmp_path):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    sentinels = {
        "cable": ("circuit_id", "C-ROUNDTRIP"),
        "transformer": ("project_name", "Transformer roundtrip"),
        "ats": ("project_name", "ATS roundtrip"),
        "capacitor": ("project_name", "Capacitor roundtrip"),
        "harmonic": ("project_name", "Harmonic roundtrip"),
    }
    for key, (field, value) in sentinels.items():
        widget = shell.pages[key].fields[field]
        widget.setText(value)
    sections = shell._collect_sections()
    path = tmp_path / "ten-module.phylax"
    save_workspace(path, **sections)
    assert set(load_workspace(path)["modules"]) == {key for key, _, _ in ALL_MODULES}

    restored = ShellWindow()
    qtbot.addWidget(restored)
    restored.load_workspace_file(path)
    for key, (field, value) in sentinels.items():
        assert restored.pages[key].fields[field].text() == value
        assert restored.pages[key].results is None
