"""Motor GUI integration and workspace persistence regression tests."""

from phylax.core.workspace import save_workspace
from phylax.gui.pages.motor_page import MotorPage
from phylax.gui.shell import MODULES, ShellWindow


def test_motor_page_collect_calculate_and_render_curves_diagram(qtbot):
    page = MotorPage()
    qtbot.addWidget(page)
    assert page.collect_model().application == "centrifugal-pump"
    page.calculate()
    assert page.results is not None
    assert "Selected standard output" in page.output.toPlainText()
    assert page.diagram_svg and "NOT FOR WIRING" in page.diagram_svg
    assert page.curve_canvas.figure.axes
    assert len(page.results["curves"]["speed_pu"]) == 101


def test_shell_registers_motor_and_motor_workspace_state_roundtrips_in_metadata(
    qtbot, tmp_path
):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    assert "motor" in shell.pages
    assert "motor" in [key for key, _, _ in MODULES]
    page = shell.pages["motor"]
    page.fields["project_name"].setText("Conveyor drive")
    page.fields["application"].setCurrentIndex(
        page.fields["application"].findData("belt-conveyor")
    )
    page.fields["custom_shaft_power_kw"].setValue(75)
    sections = shell._collect_sections()
    path = tmp_path / "motor-project.phylax"
    save_workspace(
        path,
        ups=sections["ups"],
        generator=sections["generator"],
        charger=sections["charger"],
        solar=sections["solar"],
        metadata={"motor_inputs": sections["motor"].model_dump(mode="json")},
    )
    restored = ShellWindow()
    qtbot.addWidget(restored)
    restored.load_workspace_file(path)
    model = restored.pages["motor"].collect_model()
    assert model.project_name == "Conveyor drive"
    assert model.application == "belt-conveyor"
    assert model.custom_shaft_power_kw == 75


def test_motor_workspace_input_is_validated_before_serialization(qtbot):
    shell = ShellWindow()
    qtbot.addWidget(shell)
    shell.pages["motor"].fields["frequency_hz"].setValue(60)
    sections = shell._collect_sections()
    assert sections["motor"].frequency_hz == 60
