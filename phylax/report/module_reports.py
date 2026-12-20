"""PDF/Excel reports for the generator, charger and solar screening modules.

All three modules share this builder: callers supply a title, summary rows
and the engine results dict (``inputs``/``calculations``/``warnings``/``bom``).
Style matches the UPS ``pdf_builder`` output (same disclaimer, DejaVu fonts,
table header colors).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from .pdf_builder import DISCLAIMER, _font, _image, _para, _register_fonts, _table

MODULE_TITLES = {
    "generator": "Diesel Generator Screening Report",
    "charger": "DC Battery Charger Screening Report",
    "solar": "Solar PV Screening Report",
}


def generator_summary_rows(results: dict) -> list[tuple[str, str]]:
    app = results["application"]; fuel = results["fuel"]; dip = results["voltage_dip"]
    rows = [
        ("Application", f"{app['label']}, ISO 8528 {results.get('rating_class', '')}"),
        ("Selected standard rating", f"{results['selected_rating_kva']:g} kVA / {results.get('selected_engine_kw', 0):g} kW engine"),
        ("Running load", f"{results['diversified_kva']:.1f} kVA / {results['diversified_kw']:.1f} kW (alternator {results['alternator_loading_pct']:.1f}% kVA / engine {results['engine_loading_pct']:.1f}% kW, governed by {results.get('governing_capacity', '')})"),
        ("Peak total bus load during start", f"{results.get('worst_step_kva', results['starting_kva']):.1f} kVA ({results['starting_basis']})"),
        ("Incremental transient step used for dip", f"{results.get('worst_step_increment_kva', results.get('worst_step_kva', 0)):.1f} kVA"),
        ("Incremental step-load screen", f"{results.get('step_load_pct', 0):.1f}% — {results.get('transient_screen_status', 'review required')}"),
        ("Site-derated output", f"{results['selected_rating_kva'] * results['combined_derate_factor']:.1f} kVA"),
        ("Voltage dip screen", f"{dip['estimated_dip_pct']:.1f}% vs {dip['dip_limit_pct']:g}% limit — {'PASS' if dip['within_limit'] else 'FAIL'}"),
        ("Fuel", f"{fuel['fuel_label']}: {fuel['rate_per_hour']:.2f} {fuel['unit']}/h, {fuel['per_year']:.0f} {fuel['unit']}/year"),
    ]
    tank = results.get("tank", {})
    if tank.get("sized"):
        rows.append(("Tank screen", f"{tank['required_tank']:.0f} {tank['unit']} for {tank['autonomy_h']:g} h at rated load"))
    return rows


def charger_summary_rows(results: dict) -> list[tuple[str, str]]:
    inputs = results["inputs"]; ac = results["ac"]
    actual = results["theoretical_recharge_hours"]
    return [
        ("DC system", f"{inputs['dc_voltage_v']:g} VDC, {inputs['battery_chemistry']} {inputs['battery_ah']:g} Ah"),
        ("Calculated current", f"{results['calculated_current_a']:.1f} A (K={results['efficiency_factor_k']:g})"),
        ("Selected frame rating", f"{results['selected_current_a']:g} A"),
        ("Recharge time", f"{actual:.2f} h actual vs {inputs['recharge_hours']:g} h required"),
        ("AC input", f"{inputs['ac_phases']}-phase {inputs['ac_voltage_v']:g} V: {ac['ac_power_w']:.0f} W, {ac['ac_current_a']:.1f} A"),
    ]


def solar_summary_rows(results: dict) -> list[tuple[str, str]]:
    inputs = results["inputs"]
    if results.get("system_type") == "on-grid":
        return _solar_on_grid_summary_rows(results, inputs)
    inverter = results["inverter"]["model"] if results["inverter"] else "Not selected"
    return [
        ("Daily energy", f"{results['daily_energy_wh']:g} Wh/day; autonomy {inputs['autonomy_days']:g} day(s)"),
        ("Design month", f"{results['psh']['design_month']} at {results['psh']['design_psh']:g} PSH ({inputs['site_name']})"),
        ("PV array", f"{results['panel_count']} x {results['panel']['model']} = {results['installed_wp']:g} Wp"),
        ("Battery bank", f"{results['battery_series']}S x {results['battery_parallel']}P {results['battery']['model']} = {results['installed_battery_kwh']:.2f} kWh ({results['usable_battery_kwh']:.2f} kWh usable)"),
        ("Inverter", inverter),
        ("Energy balance", f"{results['daily_produced_wh']:.0f} Wh/day produced vs {results['daily_energy_wh']:g} Wh/day demand (surplus {results['daily_surplus_wh']:.0f} Wh/day)"),
    ]


def _solar_on_grid_summary_rows(results: dict, inputs: dict) -> list[tuple[str, str]]:
    inverter = results["inverter"]
    string = results["string_check"]
    econ = results["economics"]
    rows = [
        ("System type", "On-grid"),
        ("Annual demand", f"{inputs['annual_consumption_kwh']:g} kWh/yr; {inputs['offset_target_pct']:g}% offset target ({inputs['site_name']})"),
        ("PV array", f"{results['panel_count']} x {results['panel']['model']} = {results['installed_kwp']:.2f} kWp"),
        ("Annual yield", f"{results['annual_yield_kwh']:.0f} kWh/yr ({results['annual_psh']:.0f} kWh/m²/yr, PR {inputs['performance_ratio']:g})"),
        ("Grid inverter", f"{inverter['model']}, DC/AC {results['dc_ac_ratio']:.2f}"),
        ("Stringing", f"{string['detail']} — {'PASS' if string['passes'] else 'FAIL'}"),
        ("Energy split", f"{econ['self_kwh']:.0f} kWh/yr self-consumed, {econ['feed_kwh']:.0f} kWh/yr feed-in, {econ['import_kwh']:.0f} kWh/yr import"),
    ]
    if econ["payback_years"] is not None:
        rows.append(("Economics", f"{econ['capex']:.0f} {econ['currency']} CAPEX, {econ['payback_years']:.1f} yr simple payback"))
    return rows


SUMMARY_BUILDERS = {
    "generator": generator_summary_rows,
    "charger": charger_summary_rows,
    "solar": solar_summary_rows,
}


def _solar_monthly_table(results: dict) -> list[list[Any]] | None:
    inputs = results.get("inputs", {})
    psh = inputs.get("monthly_psh") or []
    production = results.get("monthly_production_wh") or []
    if len(psh) != 12 or len(production) != 12:
        return None
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return [["Month"] + months, ["PSH"] + [f"{p:g}" for p in psh],
            ["Production Wh/day"] + [f"{p:g}" for p in production]]


def build_module_pdf(output_path: Path | str, module: str, project_name: str,
                     results: dict, diagram_png_path: Path | str | None = None) -> str:
    """Build the PDF screening report for one module."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    if module not in MODULE_TITLES:
        raise ValueError(f"Unknown module: {module}")
    _register_fonts()
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("mnormal", parent=styles["Normal"], fontName=_font(), fontSize=9, leading=12)
    title_style = ParagraphStyle("mtitle", parent=styles["Title"], fontName=_font(), fontSize=18, leading=22, textColor="#0b5a70")
    heading = ParagraphStyle("mheading", parent=styles["Heading2"], fontName=_font(), fontSize=12, leading=15, textColor="#0c6e88")
    disclaimer_style = ParagraphStyle("mdisc", parent=normal, textColor="#a93226")
    doc = SimpleDocTemplate(str(output_path), pagesize=A4,
                            leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                            title=MODULE_TITLES[module])
    story: list[Any] = [
        Paragraph(MODULE_TITLES[module], title_style),
        Spacer(1, 4 * mm),
        Paragraph(f"Project: {project_name} — {date.today().isoformat()}", normal),
        Spacer(1, 2 * mm),
        Paragraph(DISCLAIMER, disclaimer_style),
        Spacer(1, 4 * mm),
        Paragraph("Summary", heading),
        _table([["Item", "Result"]] + [[k, v] for k, v in SUMMARY_BUILDERS[module](results)],
               [55 * mm, 125 * mm], normal),
        Spacer(1, 4 * mm),
    ]
    if diagram_png_path is not None:
        image = _image(Path(diagram_png_path))
        if image is not None:
            story += [Paragraph("Block diagram", heading), image, Spacer(1, 4 * mm)]
    story += [
        Paragraph("Calculations", heading),
        _table([["Item", "Formula / basis", "Value", "Unit"]] +
               [[c.get("item"), c.get("formula"), c.get("value"), c.get("unit")] for c in results.get("calculations", [])],
               [50 * mm, 75 * mm, 35 * mm, 20 * mm], normal),
        Spacer(1, 4 * mm),
        Paragraph("Bill of materials (screening)", heading),
        _table([["Item", "Qty", "Specification"]] +
               [[r.get("item"), r.get("qty"), r.get("spec")] for r in results.get("bom", [])],
               [45 * mm, 15 * mm, 120 * mm], normal),
        Spacer(1, 4 * mm),
        Paragraph("Warnings and verification notes", heading),
        _table([["#", "Warning"]] + [[i + 1, w] for i, w in enumerate(results.get("warnings", []))],
               [12 * mm, 168 * mm], normal),
    ]
    monthly = _solar_monthly_table(results) if module == "solar" else None
    if monthly is not None:
        story += [PageBreak(), Paragraph("Monthly irradiation and production (screening)", heading),
                  _table(monthly, [30 * mm] + [12.5 * mm] * 12, normal)]
    inputs = results.get("inputs", {})
    story += [Spacer(1, 4 * mm), Paragraph("Inputs", heading),
              _table([["Parameter", "Value"]] + [[k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v] for k, v in inputs.items()],
                     [60 * mm, 120 * mm], normal)]
    doc.build(story)
    return str(output_path)


def build_module_excel(output_path: Path | str, module: str, project_name: str, results: dict) -> str:
    """Build the Excel screening workbook for one module."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    if module not in MODULE_TITLES:
        raise ValueError(f"Unknown module: {module}")
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary["A1"] = DISCLAIMER
    summary["A1"].font = Font(bold=True, color="A93226")
    summary["A3"] = "Report"; summary["B3"] = MODULE_TITLES[module]
    summary["A4"] = "Project"; summary["B4"] = project_name
    summary["A5"] = "Date"; summary["B5"] = date.today().isoformat()
    for index, (key, value) in enumerate(SUMMARY_BUILDERS[module](results), start=6):
        summary.cell(row=index, column=1, value=key)
        summary.cell(row=index, column=2, value=value)
    summary.column_dimensions["A"].width = 24
    summary.column_dimensions["B"].width = 95

    def sheet(name: str, headers: list[str], rows: list[list[Any]], widths: list[int]) -> None:
        ws = wb.create_sheet(name)
        ws.append(headers)
        for row in rows:
            ws.append([json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v for v in row])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0C6E88")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for index, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(index)].width = width

    inputs = results.get("inputs", {})
    sheet("Inputs", ["Parameter", "Value"], [[k, v] for k, v in inputs.items()], [34, 90])
    sheet("Calculations", ["Item", "Formula / basis", "Value", "Unit"],
          [[c.get("item"), c.get("formula"), c.get("value"), c.get("unit")] for c in results.get("calculations", [])],
          [34, 75, 20, 16])
    sheet("BOM", ["Item", "Qty", "Specification", "Unit price", "Total"],
          [[r.get("item"), r.get("qty"), r.get("spec"), r.get("unit_price"), r.get("total")] for r in results.get("bom", [])],
          [32, 12, 90, 16, 16])
    if module == "solar":
        monthly = _solar_monthly_table(results)
        if monthly is not None:
            sheet("Monthly", monthly[0], monthly[1:], [22] + [14] * 12)
    sheet("Warnings", ["Warning"], [[w] for w in results.get("warnings", [])], [140])
    wb.save(str(output_path))
    return str(output_path)
