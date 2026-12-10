from pathlib import Path

from openpyxl import load_workbook

from ups_sizer.core.battery import load_catalog
from ups_sizer.core.project import load_project, save_project
from ups_sizer.core.sizing import SizingInput, calculate_sizing
from ups_sizer.diagrams.curves import modeled_discharge_curve_figure
from ups_sizer.diagrams.sld import generate_sld_svg, svg_to_png
from ups_sizer.report.pdf_builder import build_bom_csv, build_excel_report, build_pdf_report


def sample_results():
    model = next(m for m in load_catalog() if m.model == "CSB HR1234W")
    cfg = SizingInput(
        project_name="Report test", load_kva=10, output_power_factor=.9, input_phases=1, output_phases=1,
        input_voltage=230, output_voltage=230, module_kva=10, autonomy_hours=0, autonomy_minutes=30,
        chemistry=model.chemistry, battery_model=model.model, inverter_efficiency=.92, ac_efficiency=.95,
        input_power_factor=.95, dc_min_voltage=180, dc_max_voltage=480, end_voltage_per_cell=1.67,
        max_charge_voltage_per_cell=2.35, charger_current_a=20,
    )
    return cfg, calculate_sizing(cfg, model)


def test_pdf_excel_and_bom_exports(tmp_path):
    cfg, results = sample_results()
    project = {"name": cfg.project_name, "date": "2026-12-09", "inputs": results["inputs"]}
    sld_svg = generate_sld_svg({
        "kva": 10, "input_phases": 1, "input_voltage": 230, "output_phases": 1, "output_voltage": 230,
        "redundancy": "N", "pulses": 6, "battery_model": "CSB HR1234W", "battery_string_voltage": 276,
        "n_series": 23, "n_parallel": 6, "autonomy_minutes": 30, "module_kva": 10,
    }, backend="builtin")
    sld_png = Path(svg_to_png(sld_svg, tmp_path / "sld.png"))
    figure = modeled_discharge_curve_figure(results["curves"]["discharge"], 30, "VRLA/AGM")
    curve_png = tmp_path / "discharge.png"; figure.savefig(curve_png)
    pdf = tmp_path / "report.pdf"; xlsx = tmp_path / "report.xlsx"; csv = tmp_path / "bom.csv"
    build_pdf_report(pdf, project, results, sld_svg_path=sld_png, curve_pngs=[curve_png])
    # Older project results without startup fields remain exportable.
    results = dict(results)
    results.pop("inrush", None)
    build_excel_report(xlsx, project, results)
    build_bom_csv(csv, results["bom"])
    assert pdf.read_bytes().startswith(b"%PDF") and pdf.stat().st_size > 5000
    workbook = load_workbook(xlsx)
    assert {"Summary", "Inputs", "Calculations", "Battery", "Runtime", "Redundancy", "BOM", "Warnings", "Inrush Startup", "UPS Transient Duty"}.issubset(workbook.sheetnames)
    assert workbook["Summary"]["B5"].value == "0 h 30 min"
    assert "Battery blocks" in csv.read_text(encoding="utf-8-sig")


def test_project_roundtrip_is_deterministic(tmp_path):
    cfg, results = sample_results()
    first = tmp_path / "first.upsproj"; second = tmp_path / "second.upsproj"
    save_project(first, inputs=cfg, results=results, metadata={"test": True})
    save_project(second, inputs=cfg, results=results, metadata={"test": True})
    assert first.read_bytes() == second.read_bytes()
    loaded = load_project(first)
    assert loaded["inputs"].model_dump(mode="json") == cfg.model_dump(mode="json")
    assert loaded["results"]["autonomy"]["total_minutes"] == 30


def test_invalid_project_rejected(tmp_path):
    path = tmp_path / "bad.upsproj"
    path.write_text('{"version": 99, "inputs": {}}', encoding="utf-8")
    try:
        load_project(path)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid project version was accepted")
