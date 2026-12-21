"""Shared PDF/Excel renderer for the five additional screening modules."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

DISCLAIMER="Preliminary engineering screen – not for installation, procurement, protection settings, or certification."

def build_screening_excel(path:str|Path, title:str, results:dict[str,Any])->str:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb=Workbook(); summary=wb.active; summary.title="Summary"
    summary.append([f"Phylax {title} Screening Report"]); summary.append([DISCLAIMER])
    for key,value in results.items():
        if key in ("inputs","calculations","warnings","frequency_scan","schedule","sizing_curve","bom","assumptions","references"): continue
        if isinstance(value,(str,int,float,bool)) or value is None: summary.append([key.replace('_',' ').title(),value])
        else: summary.append([key.replace('_',' ').title(),json.dumps(value,ensure_ascii=False,sort_keys=True)])
    for cell in summary[1]: cell.font=Font(bold=True,color="FFFFFF",size=15); cell.fill=PatternFill("solid",fgColor="164E63")
    summary.column_dimensions['A'].width=38; summary.column_dimensions['B'].width=100
    inputs=wb.create_sheet("Inputs"); inputs.append(["Input","Value"])
    for k,v in results.get("inputs",{}).items(): inputs.append([k,json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v])
    calc=wb.create_sheet("Calculations"); calc.append(["Item","Formula / basis","Value","Unit"])
    for row in results.get("calculations",[]): calc.append([row.get("item"),row.get("formula"),row.get("value"),row.get("unit")])
    for name,key in (("Schedule","schedule"),("BOM","bom"),("Frequency scan","frequency_scan"),("Sizing curve","sizing_curve")):
        rows=results.get(key,[])
        if rows:
            sh=wb.create_sheet(name); keys=list(rows[0]); sh.append(keys)
            for row in rows: sh.append([row.get(k) for k in keys])
            for col in sh.columns:
                sh.column_dimensions[col[0].column_letter].width=min(42,max(14,max(len(str(c.value or "")) for c in col)+2))
    if results.get("assumptions"):
        ash=wb.create_sheet("Assumptions"); ash.append(["Assumption"])
        for item in results["assumptions"]: ash.append([item])
        ash.column_dimensions['A'].width=120
    if results.get("references"):
        rsh=wb.create_sheet("References"); rsh.append(["Reference"])
        for item in results["references"]: rsh.append([item])
        rsh.column_dimensions['A'].width=120
    warn=wb.create_sheet("Warnings"); warn.append(["Screening notes"])
    for item in results.get("warnings",[]): warn.append([item])
    warn.column_dimensions['A'].width=120
    Path(path).parent.mkdir(parents=True,exist_ok=True); wb.save(path); return str(path)

def build_screening_pdf(path:str|Path,title:str,results:dict[str,Any])->str:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
    from xml.sax.saxutils import escape
    styles=getSampleStyleSheet(); styles.add(ParagraphStyle(name="ScreeningDisclaimer",parent=styles["Normal"],textColor=colors.darkred,fontSize=8))
    story=[Paragraph(f"Phylax {escape(title)} Screening Report",styles["Title"]),Paragraph(escape(DISCLAIMER),styles["ScreeningDisclaimer"]),Spacer(1,5*mm)]
    story.append(Paragraph("Results",styles["Heading2"]))
    summary=[["Item","Value"]]
    for key,value in results.items():
        if key in ("inputs","calculations","warnings","frequency_scan","schedule","sizing_curve","bom","assumptions","references"): continue
        if isinstance(value,(str,int,float,bool)) or value is None: rendered=str(value)
        else: rendered=json.dumps(value,ensure_ascii=False,sort_keys=True)
        summary.append([key.replace('_',' ').title(),rendered])
    table=Table(summary,colWidths=[55*mm,120*mm],repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.3,colors.grey),("VALIGN",(0,0),(-1,-1),"TOP"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F1F5F9")])]))
    story.append(table)
    schedule=results.get("schedule",[])
    if schedule:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("Schedule",styles["Heading2"]))
        keys=list(schedule[0]); rows=[[str(k).replace('_',' ').title() for k in keys]]+[[str(x.get(k,"")) for k in keys] for x in schedule]
        story.append(Table(rows,repeatRows=1,style=TableStyle([("GRID",(0,0),(-1,-1),.3,colors.grey),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("VALIGN",(0,0),(-1,-1),"TOP"),("FONTSIZE",(0,0),(-1,-1),7)])))
    bom=results.get("bom",[])
    if bom:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("Bill of Materials (preliminary)",styles["Heading2"]))
        keys=list(bom[0]); rows=[[str(k).replace('_',' ').title() for k in keys]]+[[str(x.get(k,"")) for k in keys] for x in bom]
        story.append(Table(rows,repeatRows=1,style=TableStyle([("GRID",(0,0),(-1,-1),.3,colors.grey),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("VALIGN",(0,0),(-1,-1),"TOP"),("FONTSIZE",(0,0),(-1,-1),8)])))
    curve=results.get("sizing_curve",[])
    if curve:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("Sizing curve",styles["Heading2"]))
        keys=list(curve[0]); rows=[[str(k).replace('_',' ').title() for k in keys]]+[[f"{x.get(k):.4g}" if isinstance(x.get(k),float) else str(x.get(k,"")) for k in keys] for x in curve[:25]]
        story.append(Table(rows,repeatRows=1,style=TableStyle([("GRID",(0,0),(-1,-1),.25,colors.grey),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTSIZE",(0,0),(-1,-1),6.5)])))
    story.append(Spacer(1,4*mm)); story.append(Paragraph("Inputs",styles["Heading2"]))
    rows=[["Input","Value"]]+[[str(k),json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else str(v)] for k,v in results.get("inputs",{}).items()]
    story.append(Table(rows,colWidths=[55*mm,120*mm],repeatRows=1,style=TableStyle([("GRID",(0,0),(-1,-1),.3,colors.grey),("VALIGN",(0,0),(-1,-1),"TOP")])))
    story.append(Spacer(1,4*mm)); story.append(Paragraph("Calculation audit trail",styles["Heading2"]))
    calcs=[["Item","Formula / basis","Value","Unit"]]+[[str(x.get("item","")),str(x.get("formula","")),str(x.get("value","")),str(x.get("unit",""))] for x in results.get("calculations",[])]
    story.append(Table(calcs,colWidths=[36*mm,82*mm,32*mm,22*mm],repeatRows=1,style=TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.3,colors.grey),("VALIGN",(0,0),(-1,-1),"TOP")])))
    assumptions=results.get("assumptions",[])
    if assumptions:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("Assumptions",styles["Heading2"]))
        story.extend(Paragraph("• "+escape(str(a)),styles["Normal"]) for a in assumptions)
    warnings=results.get("warnings",[])
    if warnings:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("Warnings and limitations",styles["Heading2"]))
        story.extend(Paragraph("• "+escape(str(w)),styles["Normal"]) for w in warnings)
    references=results.get("references",[])
    if references:
        story.append(Spacer(1,4*mm)); story.append(Paragraph("References",styles["Heading2"]))
        story.extend(Paragraph("• "+escape(str(ref)),styles["Normal"]) for ref in references)
    scan=results.get("frequency_scan",[])
    if scan:
        story.append(PageBreak()); story.append(Paragraph("Frequency scan (screening estimate)",styles["Heading2"]))
        rows=[["Order","Hz","Filter Ω","Source Ω","Grid A","V-dist %"]]+[[x.get("order"),f"{x.get('frequency_hz',0):.2f}",f"{x.get('filter_impedance_ohm',0):.4g}",f"{x.get('source_impedance_ohm',0):.4g}",f"{x.get('grid_current_a',0):.4g}",f"{x.get('voltage_distortion_pct',0):.4g}"] for x in scan]
        story.append(Table(rows,repeatRows=1,style=TableStyle([("GRID",(0,0),(-1,-1),.2,colors.grey),("BACKGROUND",(0,0),(-1,0),colors.HexColor("#164E63")),("TEXTCOLOR",(0,0),(-1,0),colors.white)])))
    Path(path).parent.mkdir(parents=True,exist_ok=True); SimpleDocTemplate(str(path),pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=15*mm,bottomMargin=15*mm).build(story); return str(path)
