"""Multi-page PDF, Excel and BOM exports."""
from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, KeepTogether, LongTable, PageBreak, Paragraph, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

DISCLAIMER = "PRELIMINARY ENGINEERING SCREEN — NOT FOR INSTALLATION, PROCUREMENT OR CERTIFICATION."


def _register_fonts() -> None:
    try:
        from matplotlib import get_data_path
        regular = Path(get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
        bold = Path(get_data_path()) / "fonts" / "ttf" / "DejaVuSansBold.ttf"
        if regular.exists() and bold.exists() and "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("DejaVuSans", str(regular)))
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(bold)))
    except Exception:
        pass


def _font() -> str:
    return "DejaVuSans" if "DejaVuSans" in pdfmetrics.getRegisteredFontNames() else "Helvetica"


def _para(value: Any, style: ParagraphStyle) -> Paragraph:
    text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(text, style)


def transient_report_rows(ups_selection: dict | None) -> list[dict[str, Any]]:
    """Return per-duty overload rows for PDF/Excel, including frame screens.

    Product-backed selections carry assessed per-duty evidence in ``selected``.
    The mathematical frame screen has no product evidence, so duties are
    reported from the demand model with loading against surviving continuous
    capacity and an explicit not-assessed status instead of an empty table.
    """
    if not ups_selection:
        return []
    selected = ups_selection.get("selected", {}) or {}
    assessed = selected.get("transient_duties") or []
    if assessed:
        return list(assessed)
    surviving_kva = selected.get("surviving_kva") or 0
    surviving_kw = selected.get("surviving_kw") or 0
    rows: list[dict[str, Any]] = []
    demand_duties = ups_selection.get("demand", {}).get("transient_duties", []) or []
    for duty in demand_duties:
        kva = duty.get("kva") or 0
        kw = duty.get("kw") or 0
        rows.append({
            "source": duty.get("source"), "name": duty.get("name"),
            "required_kva": kva, "required_kw": kw,
            "duration_s": duty.get("duration_s"),
            "kva_load_pct": (kva / surviving_kva * 100.0) if surviving_kva else None,
            "kw_load_pct": (kw / surviving_kw * 100.0) if surviving_kw else None,
            "status": "frame screen — exact overload evidence not assessed",
        })
    return rows


def _backfill_kw_metrics(selected: dict[str, Any], demand: dict[str, Any]) -> None:
    """Derive kW metrics product-backed selections do not store explicitly.

    frame screens already carry installed_kw/normal_load_kw_pct; eligible
    products carry module_kw/total_modules, from which installed and normal
    kW metrics follow from design demand. Nothing is invented: every value is
    a ratio of stored demand to stored nameplate ratings.
    """
    module_kw = selected.get("module_kw") or 0
    total = selected.get("total_modules") or 0
    design_kw = (demand or {}).get("design_load_kw") or 0
    if module_kw and total:
        selected.setdefault("installed_kw", total * module_kw)
        if selected["installed_kw"]:
            selected.setdefault("normal_load_kw_pct", design_kw / selected["installed_kw"] * 100.0)
    if selected.get("post_failure_load_kw_pct") is None and selected.get("post_failure_kw_pct") is not None:
        selected["post_failure_load_kw_pct"] = selected["post_failure_kw_pct"]


def _table(rows: list[list[Any]], widths: list[float], styles: ParagraphStyle, header: bool = True) -> LongTable:
    converted = [[_para(cell, styles) for cell in row] for row in rows]
    table = LongTable(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bdc3c7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0c6e88")),
                     ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    table.setStyle(TableStyle(commands))
    return table


def _image(path: Path, width_mm: float = 170, max_height_mm: float = 110) -> Image | None:
    if not path.exists():
        return None
    try:
        from PIL import Image as PILImage
        with PILImage.open(path) as image:
            pw, ph = image.size
        width = width_mm * mm
        height = width * ph / pw
        if height > max_height_mm * mm:
            height = max_height_mm * mm
            width = height * pw / ph
        return Image(str(path), width=width, height=height)
    except Exception:
        return None


def build_pdf_report(output_path: Path | str, project: dict, results: dict,
                     sld_svg_path: Path | str | None = None,
                     curve_pngs: list[Path | str] | None = None) -> str:
    _register_fonts()
    output_path = Path(output_path)
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("UPSNormal", parent=styles["Normal"], fontName=_font(), fontSize=8.5, leading=12)
    small = ParagraphStyle("UPSSmall", parent=normal, fontSize=7, leading=9)
    title = ParagraphStyle("UPSTitle", parent=styles["Title"], fontName=_font() + "-Bold" if _font() == "DejaVuSans" else "Helvetica-Bold", fontSize=21, leading=25, textColor=colors.HexColor("#0b5a70"))
    heading = ParagraphStyle("UPSHeading", parent=styles["Heading2"], fontName=_font(), fontSize=13, leading=17, textColor=colors.HexColor("#0c6e88"), spaceBefore=10, spaceAfter=6)
    warning_style = ParagraphStyle("UPSWarning", parent=normal, textColor=colors.HexColor("#a93226"), backColor=colors.HexColor("#fdedec"), borderPadding=7, spaceAfter=8)
    centered = ParagraphStyle("UPSCentered", parent=normal, alignment=TA_CENTER)

    doc = SimpleDocTemplate(str(output_path), pagesize=A4, topMargin=15 * mm, bottomMargin=16 * mm,
                            leftMargin=15 * mm, rightMargin=15 * mm, title="UPS & Battery Sizing Report")
    story: list[Any] = [Paragraph("UPS &amp; Battery Sizing Report", title), Spacer(1, 5)]
    story.append(Paragraph(DISCLAIMER, warning_style))
    story.append(Paragraph(f"<b>Project:</b> {project.get('name', 'Untitled')} &nbsp;&nbsp; <b>Date:</b> {project.get('date', '')}", normal))
    autonomy = results.get("autonomy", {})
    story.append(Paragraph(f"<b>User-entered backup autonomy: {autonomy.get('label', 'Not stated')}</b> ({autonomy.get('total_minutes', 0):g} minutes)", normal))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Design Inputs", heading))
    input_rows = [["Parameter", "Value", "Unit / note"]]
    unit_map = {
        "load_kva": "kVA", "output_power_factor": "ratio", "input_voltage": "V", "output_voltage": "V",
        "autonomy_hours": "h", "autonomy_minutes": "min", "module_kva": "kVA", "ambient_temp_c": "°C",
        "charger_current_a": "A", "recharge_downtime_h": "h", "aging_factor": "multiplier",
        "design_margin": "multiplier", "inverter_efficiency": "ratio", "ac_efficiency": "ratio",
        "input_power_factor": "ratio", "dc_min_voltage": "V", "dc_max_voltage": "V",
        "end_voltage_per_cell": "V/cell", "max_charge_voltage_per_cell": "V/cell",
    }
    for key, value in project.get("inputs", {}).items():
        if key in ("duty_cycle", "kt_factors", "ups_requirements"):
            continue
        input_rows.append([key.replace("_", " ").title(), value, unit_map.get(key, "")])
    story.append(_table(input_rows, [62 * mm, 62 * mm, 56 * mm], small))

    story.append(Paragraph("2. Requirements-Based UPS Selection", heading))
    ups_selection = results.get("ups_selection")
    if ups_selection:
        selected_ups = dict(ups_selection.get("selected", {}))
        demand = ups_selection.get("demand", {})
        _backfill_kw_metrics(selected_ups, demand)
        ups_rows = [
            ["Item", "Result"],
            ["Selection status", ups_selection.get("status", "")],
            ["Product-backed", "Yes" if ups_selection.get("product_backed") else "No — mathematical frame screen only"],
            ["Design apparent power", f"{demand.get('design_load_kva', 0):.3f} kVA"],
            ["Design active power", f"{demand.get('design_load_kw', 0):.3f} kW"],
            ["Governing transient", f"{demand.get('governing_transient_kva', 0):.3f} kVA / {demand.get('governing_transient_kw', 0):.3f} kW for {demand.get('governing_transient_duration_s', 0):g} s ({demand.get('governing_transient_name', '')})"],
            ["Selected module", f"{selected_ups.get('module_kva', 0):g} kVA"],
            ["Total modules", selected_ups.get("total_modules", "")],
            ["Installed capacity", f"{selected_ups.get('installed_kva', 0):g} kVA"],
            ["Nameplate normal loading", f"{selected_ups.get('normal_load_pct', 0):.2f}%"],
            ["Nameplate post-failure loading", f"{selected_ups.get('post_failure_load_pct', 0):.2f}%"],
            ["Generic site-derated frame normal loading", f"{ups_selection.get('screen', {}).get('normal_load_site_pct', 0):.2f}% kVA / {ups_selection.get('screen', {}).get('normal_load_site_kw_pct', 0):.2f}% kW"],
            ["Generic site-derated frame post-failure loading", f"{ups_selection.get('screen', {}).get('post_failure_site_worst_pct', 0):.2f}%"],
            ["Topology screen", selected_ups.get("topology", ups_selection.get("suggested_topology", ""))],
            ["IEC class screen", selected_ups.get("iec_class", ups_selection.get("requirements", {}).get("required_iec_class", ""))],
            ["Selection basis", ups_selection.get("selection_basis", selected_ups.get("basis", ""))],
        ]
        if ups_selection.get("product_backed"):
            ups_rows.extend([
                ["Manufacturer", selected_ups.get("manufacturer", "")],
                ["Model", selected_ups.get("model", "")],
                ["Evidence", selected_ups.get("evidence", "")],
                ["Manufacturer conditions", selected_ups.get("conditions", "")],
            ])
        story.append(_table(ups_rows, [62 * mm, 118 * mm], small))
        story.append(Spacer(1, 6))
        story.append(Paragraph("Manufacturer evidence still required: " + "; ".join(ups_selection.get("required_manufacturer_data", [])), small))
        transient_rows = [["Duty", "kVA", "kW", "Duration (s)", "kVA load", "kW load", "Exact overload evidence"]]
        for duty in transient_report_rows(ups_selection):
            kva_pct = duty.get("kva_load_pct")
            kw_pct = duty.get("kw_load_pct")
            transient_rows.append([
                duty.get("name", ""), f"{duty.get('required_kva', 0):.3f}", f"{duty.get('required_kw', 0):.3f}",
                f"{duty.get('duration_s', 0):g}",
                "—" if kva_pct is None else f"{kva_pct:.2f}%",
                "—" if kw_pct is None else f"{kw_pct:.2f}%", duty.get("status", ""),
            ])
        story.append(Spacer(1, 6))
        story.append(_table(transient_rows, [38 * mm, 19 * mm, 19 * mm, 21 * mm, 21 * mm, 21 * mm, 41 * mm], small))
    else:
        story.append(Paragraph("Legacy explicit-module calculation; no requirements-based UPS selection was stored.", normal))

    story.append(Paragraph("3. Selected Battery and Sizing Calculations", heading))
    battery = results.get("battery", {})
    selected = battery.get("selected", {})
    battery_rows = [
        ["Item", "Value"], ["Brand", selected.get("brand", "")], ["Model", selected.get("model", "")],
        ["Chemistry", selected.get("chemistry", "")], ["Data status", selected.get("data_status", "")],
        ["Source", selected.get("source_url", "Not stated")], ["Revision", selected.get("source_revision", "")],
        ["Series blocks", battery.get("series_blocks", "")], ["Parallel strings", battery.get("parallel_strings", "")],
        ["Total blocks", battery.get("total_blocks", "")], ["String voltage", f"{battery.get('string_voltage_v', 0):g} V"],
        ["Installed capacity", f"{battery.get('installed_ah_per_string', 0):g} Ah/string"],
        ["End-discharge voltage", f"{battery.get('end_string_voltage_v', 0):g} V"],
        ["Maximum charge voltage", f"{battery.get('max_charge_string_voltage_v', 0):g} V"],
        ["Inverter DC window", " – ".join(f"{v:g} V" for v in battery.get("dc_window_v", []))],
        ["Sizing method", battery.get("sizing_method", "")],
    ]
    story.append(_table(battery_rows, [62 * mm, 118 * mm], small))
    story.append(Spacer(1, 8))
    calc_rows = [["Calculation", "Formula / basis", "Value", "Unit"]]
    for row in results.get("calculations", []):
        value = row.get("value", "")
        if isinstance(value, float):
            value = f"{value:,.3f}"
        calc_rows.append([row.get("item", ""), row.get("formula", ""), value, row.get("unit", "")])
    story.append(_table(calc_rows, [42 * mm, 78 * mm, 32 * mm, 28 * mm], small))
    inrush = results.get("inrush", {})
    story.append(Spacer(1, 8))
    story.append(Paragraph("Startup / inrush battery screen", heading))
    inrush_rows = [["Event", "Output kVA", "DC current (A)", "Per string (A)", "C-rate (h^-1)", "Energy (Ah)", "Terminal (V)", "High-rate evidence"]]
    for event in inrush.get("events", []):
        terminal = event.get("estimated_terminal_voltage_v")
        inrush_rows.append([
            event.get("name", ""), f"{event.get('output_kva', 0):.3f}", f"{event.get('dc_current_a', 0):.1f}",
            f"{event.get('dc_current_per_string_a', 0):.1f}", f"{event.get('c_rate_per_string_h1', 0):.3f}",
            f"{event.get('energy_required_ah', 0):.3f}", "Unknown" if terminal is None else f"{terminal:.1f}",
            event.get("high_rate_current_status", "unknown"),
        ])
    story.append(_table(inrush_rows, [34 * mm, 19 * mm, 23 * mm, 23 * mm, 23 * mm, 20 * mm, 22 * mm, 26 * mm], small))
    if inrush.get("warning"):
        story.append(Paragraph(inrush["warning"], warning_style))
    if inrush.get("kw_overload_evidence_note"):
        story.append(Paragraph(inrush["kw_overload_evidence_note"], warning_style))
    story.append(Paragraph(results.get("ups", {}).get("inrush_input_current_note", "UPS inrush input current is unknown without manufacturer overload input data."), warning_style))

    story.append(PageBreak())
    story.append(Paragraph("4. Runtime, Charger and Ventilation", heading))
    runtime_rows = [["Load", "Estimated runtime (min)", "Meets requested autonomy?"]]
    for load, minutes in results.get("runtime", {}).get("minutes_by_load_percent", {}).items():
        runtime_rows.append([f"{load}%", f"{minutes:.1f}", "Yes" if minutes >= autonomy.get("total_minutes", 0) else "No"])
    story.append(_table(runtime_rows, [35 * mm, 55 * mm, 90 * mm], normal))
    story.append(Spacer(1, 8))
    charger = results.get("charger", {})
    vent = results.get("ventilation", {})
    capacity_rate_current = charger.get("capacity_rating_current_reference_a", charger.get("min_charger_current_a"))
    capacity_rate_text = (f"{capacity_rate_current:.1f} A at C{charger.get('capacity_rating_hours'):g}"
                          if capacity_rate_current is not None else "Unknown — custom Ah rating duration not supplied")
    service_rows = [
        ["Item", "Result"],
        ["Capacity-rate current reference", capacity_rate_text],
        ["Battery maximum charge-current screen", charger.get("battery_max_charge_current", {}).get("status", "unknown")],
        ["Available charger current", f"{charger.get('charger_current_a', 0):.1f} A"],
        ["Idealized 1.2C/I recharge estimate", f"{charger.get('recharge_time_h', 0):.1f} h"],
        ["Actual recharge time", charger.get("actual_recharge_time", "Unknown")],
        ["Ventilation screening airflow", f"{vent.get('airflow_m3h', 0):.2f} m³/h"],
        ["Natural opening each", f"{vent.get('natural_opening_each_cm2', 0):.1f} cm²"],
        ["Ventilation basis", vent.get("basis", "")],
    ]
    story.append(_table(service_rows, [62 * mm, 118 * mm], small))

    story.append(Paragraph("5. Redundancy", heading))
    red = results.get("redundancy", {})
    red_rows = [["State", "Available modules", "Load on remaining capacity"]]
    for state in red.get("states", []):
        load_pct = state.get("load_pct")
        red_rows.append([state.get("state", ""), state.get("available_modules", ""), "N/A" if load_pct is None else f"{load_pct:.1f}%"])
    story.append(_table(red_rows, [85 * mm, 40 * mm, 55 * mm], normal))
    story.append(Paragraph(red.get("warning", ""), small))

    story.append(PageBreak())
    story.append(Paragraph("6. Conceptual Single-Line Diagram", heading))
    story.append(Paragraph("Not a wiring or construction document. All ratings and protection require engineering.", warning_style))
    with tempfile.TemporaryDirectory() as tmp:
        sld_image = None
        if sld_svg_path:
            source = Path(sld_svg_path)
            if source.suffix.lower() == ".svg":
                from ..diagrams.sld import svg_to_png
                source = Path(svg_to_png(source.read_text(encoding="utf-8"), Path(tmp) / "sld.png"))
            sld_image = _image(source, width_mm=175, max_height_mm=125)
        if sld_image:
            story.append(sld_image)
        else:
            story.append(Paragraph("SLD image was not supplied.", normal))

    story.append(PageBreak())
    story.append(Paragraph("7. Curves", heading))
    for index, curve_path in enumerate(curve_pngs or [], start=1):
        image = _image(Path(curve_path), width_mm=170, max_height_mm=100)
        if image:
            story.append(Paragraph(f"7.{index} Curve", heading))
            story.append(image)
            story.append(Spacer(1, 6))

    story.append(PageBreak())
    story.append(Paragraph("8. Bill of Materials", heading))
    bom_rows = [["Item", "Qty", "Specification", "Unit price", "Total"]]
    for row in results.get("bom", []):
        bom_rows.append([row.get("item", ""), row.get("qty", ""), row.get("spec", ""), row.get("unit_price", ""), row.get("total", "")])
    story.append(_table(bom_rows, [38 * mm, 15 * mm, 82 * mm, 22 * mm, 23 * mm], small))

    story.append(Paragraph("9. Warnings and Engineering Review", heading))
    for warning in results.get("warnings", []):
        story.append(Paragraph(f"• {warning}", normal))
        story.append(Spacer(1, 2))
    story.append(Spacer(1, 8))
    story.append(Paragraph(DISCLAIMER, warning_style))
    story.append(Paragraph("Verify current manufacturer data, IEEE 485 manufacturer Kt factors where applicable, IEC 62040-3 classification, DC protection, fault levels, ventilation, earthing, cables, overload capability and local installation rules. Lithium-ion and Ni-Cd require chemistry-specific manufacturer data and are not covered by IEEE 485 lead-acid sizing.", small))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont(_font(), 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(15 * mm, 9 * mm, "Phylax — preliminary engineering screen")
        canvas.drawRightString(195 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return str(output_path)


def build_excel_report(output_path: Path | str, project: dict, results: dict) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary["A1"] = DISCLAIMER
    summary["A1"].font = Font(bold=True, color="A93226")
    summary["A3"] = "Project"; summary["B3"] = project.get("name", "")
    summary["A4"] = "Date"; summary["B4"] = project.get("date", "")
    summary["A5"] = "Autonomy"; summary["B5"] = results.get("autonomy", {}).get("label", "")
    summary["A6"] = "Battery"; summary["B6"] = results.get("battery", {}).get("selected", {}).get("display_name", "")
    summary["A7"] = "Configuration"; summary["B7"] = f"{results.get('battery', {}).get('series_blocks', 0)}s × {results.get('battery', {}).get('parallel_strings', 0)}p"
    summary["A8"] = "Sizing method"; summary["B8"] = results.get("battery", {}).get("sizing_method", "")
    ups_selection = results.get("ups_selection")
    if ups_selection:
        selected_ups = ups_selection.get("selected", {})
        summary["A9"] = "UPS status"; summary["B9"] = ups_selection.get("status", "")
        summary["A10"] = "UPS selection"; summary["B10"] = f"{selected_ups.get('total_modules', '')} × {selected_ups.get('module_kva', '')} kVA ({selected_ups.get('installed_kva', '')} kVA installed)"
        summary["A11"] = "UPS design load"; summary["B11"] = f"{ups_selection.get('demand', {}).get('design_load_kva', 0):.3f} kVA / {ups_selection.get('demand', {}).get('design_load_kw', 0):.3f} kW"
    summary.column_dimensions["A"].width = 24; summary.column_dimensions["B"].width = 85
    if not ups_selection:
        selected_ups = {}

    def sheet(name: str, headers: list[str], rows: list[list[Any]], widths: list[int] | None = None) -> None:
        ws = wb.create_sheet(name)
        ws.append(headers)
        for row in rows:
            ws.append([json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v for v in row])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0C6E88")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for index, width in enumerate(widths or [30] * len(headers), start=1):
            ws.column_dimensions[get_column_letter(index)].width = width

    def excel_value(value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return value
    sheet("Inputs", ["Parameter", "Value", "Unit"], [[k, excel_value(v), ""] for k, v in project.get("inputs", {}).items()], [34, 60, 16])
    sheet("Calculations", ["Item", "Formula / basis", "Value", "Unit"],
          [[r.get("item"), r.get("formula"), r.get("value"), r.get("unit")] for r in results.get("calculations", [])], [34, 75, 20, 16])
    if ups_selection:
        selected_ups = ups_selection.get("selected", {})
        sheet("UPS Selection", ["Property", "Value"], [
            ["status", ups_selection.get("status")], ["product_backed", ups_selection.get("product_backed")],
            ["design_load_kva", ups_selection.get("demand", {}).get("design_load_kva")],
            ["design_load_kw", ups_selection.get("demand", {}).get("design_load_kw")],
            ["governing_transient_kva", ups_selection.get("demand", {}).get("governing_transient_kva")],
            ["governing_transient_kw", ups_selection.get("demand", {}).get("governing_transient_kw")],
            ["governing_transient_duration_s", ups_selection.get("demand", {}).get("governing_transient_duration_s")],
            ["governing_transient_source", ups_selection.get("demand", {}).get("governing_transient_source")],
            ["governing_transient_name", ups_selection.get("demand", {}).get("governing_transient_name")],
            ["module_kva", selected_ups.get("module_kva")], ["module_kw", selected_ups.get("module_kw")],
            ["total_modules", selected_ups.get("total_modules")],
            ["installed_kva", selected_ups.get("installed_kva")], ["installed_kw", selected_ups.get("installed_kw")],
            ["normal_load_pct_nameplate", selected_ups.get("normal_load_pct")], ["normal_load_kw_pct_nameplate", selected_ups.get("normal_load_kw_pct")],
            ["post_failure_load_pct_nameplate", selected_ups.get("post_failure_load_pct")],
            ["normal_load_site_pct_kva", ups_selection.get("screen", {}).get("normal_load_site_pct")],
            ["normal_load_site_pct_kw", ups_selection.get("screen", {}).get("normal_load_site_kw_pct")],
            ["post_failure_load_site_pct", ups_selection.get("screen", {}).get("post_failure_site_worst_pct")],
            ["post_failure_load_kw_pct", selected_ups.get("post_failure_load_kw_pct", selected_ups.get("post_failure_kw_pct"))],
            ["governing_capacity", ups_selection.get("screen", {}).get("governing_capacity")],
            ["site_derating_factor", ups_selection.get("screen", {}).get("site_derating", {}).get("combined_factor")],
            ["selection_basis", ups_selection.get("selection_basis", selected_ups.get("basis"))],
            ["manufacturer", selected_ups.get("manufacturer")], ["model", selected_ups.get("model")],
            ["evidence", selected_ups.get("evidence")], ["conditions", selected_ups.get("conditions")],
        ], [34, 100])
        sheet("UPS Candidates", ["Rank", "Manufacturer", "Model", "Modules", "Installed kVA", "Efficiency %", "THDi %", "Eligible", "Reasons"],
              [[c.get("rank"), c.get("manufacturer"), c.get("model"), c.get("total_modules"), c.get("installed_kva"),
                c.get("metrics", {}).get("efficiency_pct"), c.get("metrics", {}).get("input_thdi_percent"),
                c.get("eligible"), "; ".join(c.get("rejection_reasons", []))] for c in ups_selection.get("ranked_products", [])],
              [10, 24, 28, 12, 16, 16, 14, 12, 90])
    inrush = results.get("inrush", {})
    sheet("UPS Transient Duty", ["Source", "Name", "Required kVA", "Required kW", "Duration s", "kVA load %", "kW load %", "Evidence status"],
          [[d.get("source"), d.get("name"), d.get("required_kva"), d.get("required_kw"), d.get("duration_s"),
            d.get("kva_load_pct"), d.get("kw_load_pct"), d.get("status")] for d in transient_report_rows(ups_selection)],
          [16, 28, 16, 16, 16, 16, 16, 42])
    sheet("Inrush Startup", ["Event", "Aggregate output A", "Duration s", "Startup PF", "Output kVA", "Output kW", "DC current A", "DC current/string A", "C-rate h^-1", "Energy Ah", "Ohmic drop V", "Terminal V", "High-rate evidence"],
          [[e.get("name"), e.get("aggregate_current_a"), e.get("duration_s"), e.get("power_factor"), e.get("output_kva"),
            e.get("output_kw"), e.get("dc_current_a"), e.get("dc_current_per_string_a"), e.get("c_rate_per_string_h1"),
            e.get("energy_required_ah"), e.get("voltage_drop_v"), e.get("estimated_terminal_voltage_v"),
            e.get("high_rate_current_status")] for e in inrush.get("events", [])],
          [28, 20, 16, 16, 16, 16, 18, 20, 16, 18, 18, 18, 42])
    battery = results.get("battery", {})
    sheet("Battery", ["Property", "Value"], [[k, v] for k, v in battery.items() if k != "selected"], [34, 90])
    sheet("Selected catalog row", ["Property", "Value"], [[k, v] for k, v in battery.get("selected", {}).items()], [34, 90])
    sheet("Runtime", ["Load %", "Estimated minutes"], [[k, v] for k, v in results.get("runtime", {}).get("minutes_by_load_percent", {}).items()], [20, 24])
    sheet("Redundancy", ["State", "Available modules", "Load %"], [[s.get("state"), s.get("available_modules"), s.get("load_pct")] for s in results.get("redundancy", {}).get("states", [])], [50, 22, 18])
    sheet("BOM", ["Item", "Qty", "Specification", "Unit price", "Total"], [[r.get("item"), r.get("qty"), r.get("spec"), r.get("unit_price"), r.get("total")] for r in results.get("bom", [])], [32, 12, 90, 16, 16])
    sheet("Warnings", ["Warning"], [[w] for w in results.get("warnings", [])], [140])
    wb.save(str(output_path))
    return str(output_path)


def build_bom_csv(output_path: Path | str, bom: list[dict]) -> str:
    with open(output_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=["item", "qty", "spec", "unit_price", "total"])
        writer.writeheader()
        for row in bom:
            writer.writerow({key: row.get(key, "") for key in writer.fieldnames})
    return str(output_path)
