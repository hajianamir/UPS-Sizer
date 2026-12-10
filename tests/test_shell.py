"""GUI tests for the four-module navigation shell (scenario H)."""
from ups_sizer.core.workspace import load_workspace, save_workspace
from ups_sizer.gui.shell import MODULES, ShellWindow, settings_bool


def test_tree_has_exactly_four_modules_and_title_follows(qtbot):
    shell = ShellWindow(); qtbot.addWidget(shell)
    assert shell.tree.topLevelItemCount() == 4
    assert [shell.tree.topLevelItem(i).text(0) for i in range(4)] == [title for _, title, _ in MODULES]
    assert shell.stack.count() == 4
    for index, (key, title, _) in enumerate(MODULES):
        shell.tree.setCurrentItem(shell.tree.topLevelItem(index))
        assert shell.current_module() == key
        assert shell.windowTitle().endswith(title)


def test_navigation_retains_per_module_state(qtbot):
    shell = ShellWindow(); qtbot.addWidget(shell)
    generator = shell.pages["generator"]
    generator.fields["load_value"].setValue(123)
    generator.calculate()
    assert generator.results is not None
    solar = shell.pages["solar"]
    solar.calculate()
    assert solar.results is not None
    shell._select_module("solar")
    shell._select_module("generator")
    assert generator.fields["load_value"].value() == 123
    assert generator.results is not None
    assert solar.results is not None


def test_navigation_collapse_toggles_tree(qtbot):
    shell = ShellWindow(); qtbot.addWidget(shell)
    shell.show()
    assert shell.tree.isVisible()
    shell.toggle_navigation()
    assert not shell.tree.isVisible()
    shell.toggle_navigation()
    assert shell.tree.isVisible()


def test_theme_toggle_flips_shared_setting(qtbot):
    from PySide6.QtCore import QSettings
    QSettings("UPS Sizer", "UPS Sizer").setValue("dark_theme", False)
    shell = ShellWindow(); qtbot.addWidget(shell)
    assert settings_bool(shell.settings, "dark_theme", False) is False
    assert shell.ups_window._dark is False
    shell.toggle_theme()
    assert settings_bool(shell.settings, "dark_theme", False) is True
    assert shell.ups_window._dark is True
    shell.toggle_theme()
    assert settings_bool(shell.settings, "dark_theme", False) is False
    assert shell.ups_window._dark is False


def test_settings_bool_handles_registry_strings(qtbot):
    shell = ShellWindow(); qtbot.addWidget(shell)
    assert settings_bool(shell.settings, "missing_key_xyz", False) is False
    assert settings_bool(shell.settings, "missing_key_xyz", True) is True
    for text, expected in (("true", True), ("False", False), ("1", True), ("0", False)):
        shell.settings.setValue("bool_probe_xyz", text)
        assert settings_bool(shell.settings, "bool_probe_xyz", False) is expected
    shell.settings.remove("bool_probe_xyz")
    # Windows registry backend stores booleans as strings: the string
    # "false" must select the light theme, not the dark one.
    from pathlib import Path
    shell.settings.setValue("dark_theme", "false")
    shell2 = ShellWindow(); qtbot.addWidget(shell2)
    light_qss = (Path(__file__).resolve().parent.parent / "ups_sizer" / "gui" / "resources" / "light.qss").read_text(encoding="utf-8")
    assert shell2.styleSheet() == light_qss


def test_ups_page_is_embedded_unchanged(qtbot):
    from ups_sizer.gui.main_window import MainWindow
    shell = ShellWindow(); qtbot.addWidget(shell)
    assert isinstance(shell.pages["ups"], MainWindow)
    assert shell.pages["ups"] is shell.ups_window
    shell.ups_window.fields["kva"].setValue(200)
    shell.ups_window.fields["hours"].setValue(1)
    shell.ups_window.fields["minutes"].setValue(0)
    shell.ups_window.calculate()
    assert shell.ups_window.results is not None
    assert shell.ups_window.results["ups_selection"]["demand"]["design_load_kva"] > 0


def test_workspace_round_trip_through_shell(qtbot, tmp_path):
    shell = ShellWindow(); qtbot.addWidget(shell)
    shell.pages["generator"].fields["load_value"].setValue(150)
    shell.pages["charger"].fields["battery_ah"].setValue(300)
    shell.pages["solar"].fields["autonomy_days"].setValue(3)
    sections = shell._collect_sections()
    path = tmp_path / "roundtrip.powersizer"
    save_workspace(path, ups=sections["ups"], generator=sections["generator"],
                   charger=sections["charger"], solar=sections["solar"])
    assert load_workspace(path)["modules"].keys() == {"ups", "generator", "charger", "solar"}
    shell2 = ShellWindow(); qtbot.addWidget(shell2)
    shell2.load_workspace_file(path)
    assert shell2.pages["generator"].fields["load_value"].value() == 150
    assert shell2.pages["charger"].fields["battery_ah"].value() == 300
    assert shell2.pages["solar"].fields["autonomy_days"].value() == 3
    assert shell2.ups_window.fields["kva"].value() == shell.ups_window.fields["kva"].value()
