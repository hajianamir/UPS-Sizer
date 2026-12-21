"""GUI integration tests for the five new electrical screening modules (QT_QPA_PLATFORM=offscreen)."""
from __future__ import annotations

from phylax.core.workspace import load_workspace, save_workspace
from phylax.gui.help_viewer import HELP_TOPICS
from phylax.gui.shell import ALL_MODULES, ShellWindow


NEW_KEYS = ["conduit", "cable_tray", "ground_grid", "protection_coordination", "busbar"]


def test_fifteen_module_shell_registers_and_retains_new_modules(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    assert len(ALL_MODULES) == 15
    assert shell.stack.count() == 5
    total_nav = shell.tree.topLevelItemCount() + sum(
        shell.tree.topLevelItem(i).childCount() for i in range(shell.tree.topLevelItemCount())
    )
    assert total_nav == 15

    for key in NEW_KEYS:
        assert key in HELP_TOPICS
        page = shell.pages[key]
        page.calculate()
        assert page.results is not None, key
        assert page.warning_list.count() >= 1
        assert page.calc_table.rowCount() >= 4
        shell._select_module(key)
        assert shell.current_module() == key
        shell._select_module("ups")

    for key in NEW_KEYS:
        assert shell.pages[key].results is not None, key


def test_workspace_round_trip_for_five_new_modules(qtbot, tmp_path):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    sentinels = {
        "conduit": ("run_id", "CND-GUI"),
        "cable_tray": ("run_id", "TR-GUI"),
        "ground_grid": ("grid_id", "GG-GUI"),
        "protection_coordination": ("pair_id", "PC-GUI"),
        "busbar": ("busbar_id", "BB-GUI"),
    }
    for key, (field, value) in sentinels.items():
        shell.pages[key].fields[field].setText(value)

    sections = shell._collect_sections()
    path = tmp_path / "fifteen-module.phylax"
    save_workspace(path, **sections)
    assert set(load_workspace(path)["modules"]) == {k for k, _, _ in ALL_MODULES}

    restored = ShellWindow()
    qtbot.addWidget(restored)
    restored.load_workspace_file(path)
    for key, (field, value) in sentinels.items():
        assert restored.pages[key].fields[field].text() == value
        assert restored.pages[key].results is None
