"""PDF / Excel / BOM report builder (ReportLab + openpyxl)."""
from __future__ import annotations
import csv
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet

def build_pdf_report(output_path: Path | str, project: dict, results: dict, sld_svg_path: Path | str | None = None,
                     curve_pngs: list[Path | str] | None = None) -> str:
    output_path = Path(output_path)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, topMargin=15*mm, bottomMargin=15*mm)
    story = []
    story.append(Paragraph("PRELIMINARY — NOT FOR ENGINEERING USE", styles["Title"]))
    story.append(Paragraph("UPS &amp; Battery Sizing Report", styles["Heading1"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Project: {project.get('name','Untitled')} | Date: {project.get('date','')}", styles["Normal"]))
    story.append(Spacer(1, 10))

    # Inputs table
    story.append(Paragraph("1. Input Parameters", styles["Heading2"]))
    inputs = project.get("inputs", {})
    data = [["Parameter", "Value"]]
    for k, v in inputs.items():
        data.append([str(k), str(v)])
    t = Table(data, colWidths=[70*mm, 100*mm])
    t.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#2c3e50")),
                           ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                           ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
                           ("FONTSIZE", (0,0), (-1,-1), 8)]))
    story.append(t)
    story.append(Spacer(1, 10))

    # Calculations
    story.append(Paragraph("2. Preliminary Sizing Calculations (unverified)", styles["Heading2"]))
    calc = results.get("battery_sizing", {})
    cdata = [["Item", "Value"]]
    for k, v in calc.items():
        cdata.append([str(k), f"{v:.2f}" if isinstance(v, float) else str(v)])
    # Add string config
    sc = results.get("string_config", {})
    for k, v in sc.items():
        cdata.append([f"String: {k}", str(v)])
    # UPS
    ups = results.get("ups", {})
    for k, v in ups.items():
        cdata.append([f"UPS: {k}", str(v)])
    # Redundancy
    red = results.get("redundancy", {})
    for k, v in red.items():
        cdata.append([f"Redundancy: {k}", str(v)])
    t2 = Table(cdata, colWidths=[70*mm, 100*mm])
    t2.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#2c3e50")),
                            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                            ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
                            ("FONTSIZE", (0,0), (-1,-1), 8)]))
    story.append(t2)
    story.append(Spacer(1, 10))

    # BOM
    story.append(Paragraph("3. Bill of Materials", styles["Heading2"]))
    bom = results.get("bom", [])
    bdata = [["Item", "Qty", "Spec"]]
    for row in bom:
        bdata.append([str(row.get("item","")), str(row.get("qty","")), str(row.get("spec",""))])
    t3 = Table(bdata, colWidths=[60*mm, 20*mm, 90*mm])
    t3.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#27ae60")),
                            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
                            ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
                            ("FONTSIZE", (0,0), (-1,-1), 8)]))
    story.append(t3)
    story.append(Spacer(1, 10))

    if sld_svg_path:
        diagram = Path(sld_svg_path)
        if diagram.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise ValueError("Diagram must be supplied as a PNG or JPEG")
        story.append(Paragraph("Concept diagram — not a wiring design", styles["Heading2"]))
        story.append(Image(str(diagram), width=170*mm, height=100*mm, kind='proportional'))
        story.append(Spacer(1, 10))

    # Curves
    if curve_pngs:
        story.append(Paragraph("4. Curves", styles["Heading2"]))
        for p in curve_pngs:
            try:
                story.append(Image(str(p), width=170*mm, height=95*mm))
                story.append(Spacer(1, 6))
            except Exception:
                pass
    story.append(Paragraph("UNVERIFIED PROTOTYPE — NOT FOR ENGINEERING USE. Verify all data and calculations independently.", styles["Normal"]))
    doc.build(story)
    return str(output_path)

def build_excel_report(output_path: Path | str, project: dict, results: dict) -> str:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Sizing"
    ws["A1"] = "PRELIMINARY — NOT FOR ENGINEERING USE"
    ws["A2"] = f"Project: {project.get('name','')}"
    row = 4
    ws.cell(row=row, column=1, value="Parameter"); ws.cell(row=row, column=2, value="Value")
    row += 1
    for k, v in project.get("inputs", {}).items():
        ws.cell(row=row, column=1, value=str(k)); ws.cell(row=row, column=2, value=str(v)); row += 1
    row += 1
    ws.cell(row=row, column=1, value="Calculation"); ws.cell(row=row, column=2, value="Value"); row += 1
    for section in ["battery_sizing", "string_config", "ups", "redundancy"]:
        for k, v in results.get(section, {}).items():
            ws.cell(row=row, column=1, value=f"{section}.{k}"); ws.cell(row=row, column=2, value=str(v)); row += 1
    # BOM sheet
    ws2 = wb.create_sheet("BOM")
    ws2.cell(row=1, column=1, value="Item"); ws2.cell(row=1, column=2, value="Qty"); ws2.cell(row=1, column=3, value="Spec")
    r = 2
    for b in results.get("bom", []):
        ws2.cell(row=r, column=1, value=b.get("item","")); ws2.cell(row=r, column=2, value=b.get("qty","")); ws2.cell(row=r, column=3, value=b.get("spec","")); r += 1
    wb.save(str(output_path))
    return str(output_path)

def build_bom_csv(output_path: Path | str, bom: list[dict]) -> str:
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["item", "qty", "spec", "unit_price", "total"])
        w.writeheader()
        for row in bom:
            w.writerow({k: row.get(k, "") for k in ["item", "qty", "spec", "unit_price", "total"]})
    return str(output_path)
