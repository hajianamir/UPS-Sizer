"""Tests for module block diagrams and PDF/Excel report builders."""
import pytest

from ups_sizer.core.charger_dc import ChargerInput, size_charger
from ups_sizer.core.generator import GeneratorInput, size_generator
from ups_sizer.core.solar import SolarInput, size_solar
from ups_sizer.diagrams.block_diagram import (
    charger_block_diagram, diagram_to_png, generator_block_diagram, solar_block_diagram,
)
from ups_sizer.report.module_reports import build_module_excel, build_module_pdf


@pytest.fixture()
def generator_results():
    return size_generator(GeneratorInput(
        load_kw=120, power_factor=0.8, motor_mode="flc", motor_flc_a=60,
        application_class="NEC700"))


@pytest.fixture()
def charger_results():
    return size_charger(ChargerInput(
        dc_voltage_v=110, load_current_a=10, battery_ah=200, recharge_hours=8))


@pytest.fixture()
def solar_results():
    return size_solar(SolarInput(
        daily_energy_wh=8000, autonomy_days=2, system_voltage_v=48,
        panel_model="Mono 400W template", inverter_model="Off-grid 5 kVA template",
        battery_model="GEL 12V 200Ah template", peak_load_kw=3,
        depth_of_discharge=0.5, monthly_psh=[4.5] * 12, site_name="Screening site"))


def test_diagram_svgs_carry_labels_and_renderer_marker(generator_results, charger_results, solar_results):
    for svg in (generator_block_diagram(generator_results),
                charger_block_diagram(charger_results),
                solar_block_diagram(solar_results)):
        assert 'data-power-sizer-renderer="builtin-svg"' in svg
        assert "NOT FOR WIRING" in svg
        assert svg.count("<text") >= 6
    assert "500 kVA" in generator_block_diagram(generator_results)
    assert "50 A" in charger_block_diagram(charger_results)
    assert "2400" in solar_block_diagram(solar_results)


def test_diagram_png_renders_with_bundled_fonts(tmp_path, generator_results):
    png = diagram_to_png(generator_block_diagram(generator_results), tmp_path / "diagram.png")
    assert (tmp_path / "diagram.png").stat().st_size > 4000
    assert png.endswith(".png")


@pytest.mark.parametrize("module", ["generator", "charger", "solar"])
def test_module_pdf_and_excel_build(tmp_path, module, generator_results, charger_results, solar_results):
    results = {"generator": generator_results, "charger": charger_results, "solar": solar_results}[module]
    diagram_png = diagram_to_png(
        {"generator": generator_block_diagram, "charger": charger_block_diagram,
         "solar": solar_block_diagram}[module](results), tmp_path / "diagram.png")
    pdf = build_module_pdf(tmp_path / "report.pdf", module, "Test project", results,
                           diagram_png_path=diagram_png)
    assert (tmp_path / "report.pdf").stat().st_size > 5000
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")
    assert pdf.endswith(".pdf")
    xlsx = build_module_excel(tmp_path / "report.xlsx", module, "Test project", results)
    assert (tmp_path / "report.xlsx").stat().st_size > 4000
    assert xlsx.endswith(".xlsx")
    from openpyxl import load_workbook
    sheets = load_workbook(tmp_path / "report.xlsx").sheetnames
    for expected in ("Summary", "Inputs", "Calculations", "BOM", "Warnings"):
        assert expected in sheets
    if module == "solar":
        assert "Monthly" in sheets


def test_unknown_module_is_rejected(tmp_path, generator_results):
    with pytest.raises(ValueError, match="Unknown module"):
        build_module_pdf(tmp_path / "x.pdf", "ups", "P", generator_results)
    with pytest.raises(ValueError, match="Unknown module"):
        build_module_excel(tmp_path / "x.xlsx", "ups", "P", generator_results)
