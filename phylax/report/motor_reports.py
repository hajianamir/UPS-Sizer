"""Standalone Motor Sizing PDF and Excel reports; does not alter frozen reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def export_motor_report(
    path: str | Path, fmt: str, results: dict[str, Any], diagram_svg: str = ""
) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        book = Workbook()
        summary = book.active
        summary.title = "Motor sizing"
        summary.append(["Phylax Motor Sizing Screening Report"])
        summary.append(
            [
                "Preliminary engineering screening — verify all selections with the manufacturer."
            ]
        )
        rows = [
            ("Project", results["inputs"]["project_name"]),
            ("Application", results["application"]["label"]),
            ("Driven shaft power (kW)", results["shaft_power_kw"]),
            ("Required rating (kW)", results["required_motor_kw"]),
            ("Site-adjusted requirement (kW)", results["derated_required_kw"]),
            ("Selected rating (kW)", results["selected_rating_kw"]),
            ("Reference frame", str(results["frame"])),
            ("Rated speed (rpm)", results["rated_speed_rpm"]),
            ("Full-load current (A)", results["full_load_current_a"]),
            ("Starting method", results["starting_method"]),
            ("Starting current (A)", results["locked_rotor_current_a"]),
            ("Starting time (s)", results["starting"]["starting_time_s"]),
            ("Acceleration margin (%)", results["acceleration_margin_pct"]),
            (
                "Implied breakdown torque ratio",
                results["implied_breakdown_torque_ratio"],
            ),
            ("Annual energy screen (kWh)", results["annual_energy_kwh"]),
            ("Method recommendation basis", "; ".join(results["method_reasons"])),
        ]
        for row in rows:
            summary.append(list(row))
        summary.append(["Warnings"])
        for warning in results["warnings"]:
            summary.append([warning])
        summary.freeze_panes = "A3"
        summary.column_dimensions["A"].width = 46
        summary.column_dimensions["B"].width = 95
        summary["A1"].font = Font(bold=True, size=16, color="FFFFFF")
        summary["A1"].fill = PatternFill("solid", fgColor="1D4ED8")
        calc = book.create_sheet("Calculations")
        calc.append(["Item", "Formula / basis", "Value", "Unit"])
        for row in results["calculations"]:
            calc.append([row["item"], row["formula"], row["value"], row["unit"]])
        for col, width in zip("ABCD", (36, 78, 20, 16)):
            calc.column_dimensions[col].width = width
        bom = book.create_sheet("BOM")
        bom.append(["Item", "Quantity", "Specification"])
        for row in results["bom"]:
            bom.append([row["item"], row["qty"], row["spec"]])
        for col, width in zip("ABC", (24, 14, 90)):
            bom.column_dimensions[col].width = width
        curves = book.create_sheet("Curves")
        curves.append(
            [
                "Speed pu",
                "Speed rpm",
                "Motor torque pu",
                "Load torque pu",
                "Current A",
                "Slip",
                "Start time s",
                "Start speed pu",
            ]
        )
        c = results["curves"]
        n = max(len(c["speed_pu"]), len(c["speed_time"]))
        st = c["speed_time"]
        for i in range(n):
            curves.append(
                [
                    c["speed_pu"][i] if i < len(c["speed_pu"]) else None,
                    c["speed_rpm"][i] if i < len(c["speed_rpm"]) else None,
                    c["motor_torque_pu"][i] if i < len(c["motor_torque_pu"]) else None,
                    c["load_torque_pu"][i] if i < len(c["load_torque_pu"]) else None,
                    c["current_a"][i] if i < len(c["current_a"]) else None,
                    c["slip"][i] if i < len(c["slip"]) else None,
                    st[i]["time_s"] if i < len(st) else None,
                    st[i]["speed_pu"] if i < len(st) else None,
                ]
            )
        for col in "ABCDEFGH":
            curves.column_dimensions[col].width = 18
        book.save(target)
    elif fmt == "pdf":
        from tempfile import TemporaryDirectory

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            Image,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        from ..diagrams.block_diagram import diagram_to_png

        doc = SimpleDocTemplate(
            str(target),
            pagesize=A4,
            rightMargin=16 * mm,
            leftMargin=16 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
        )
        styles = getSampleStyleSheet()
        story = [
            Paragraph("Motor Sizing Screening Report", styles["Title"]),
            Paragraph(
                "PRELIMINARY ENGINEERING SCREENING — NOT FOR PROCUREMENT OR INSTALLATION",
                styles["Heading3"],
            ),
            Spacer(1, 5 * mm),
        ]
        summary = [
            ["Item", "Screening result"],
            ["Project", results["inputs"]["project_name"]],
            ["Application", results["application"]["label"]],
            ["Driven-shaft power", f"{results['shaft_power_kw']:.2f} kW"],
            ["Required motor output", f"{results['required_motor_kw']:.2f} kW"],
            ["Site-adjusted requirement", f"{results['derated_required_kw']:.2f} kW"],
            ["Selected rating", f"{results['selected_rating_kw']:g} kW"],
            ["Reference frame", str(results["frame"])],
            ["Rated speed", f"{results['rated_speed_rpm']:.1f} rpm"],
            ["FLA estimate", f"{results['full_load_current_a']:.1f} A"],
            ["Starting method", results["starting_method"]],
            ["Starting current", f"{results['locked_rotor_current_a']:.1f} A"],
            ["Start time", str(results["starting"]["starting_time_s"])],
            ["Torque margin", f"{results['acceleration_margin_pct']:.1f}%"],
            ["Annual energy screen", f"{results['annual_energy_kwh']:.0f} kWh/year"],
            ["Method basis", "; ".join(results["method_reasons"])],
        ]
        table = Table(summary, colWidths=[48 * mm, 115 * mm], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A6E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#F2F6F8")],
                    ),
                ]
            )
        )
        story.extend(
            [
                table,
                Spacer(1, 5 * mm),
                Paragraph("Calculation audit trail", styles["Heading2"]),
            ]
        )
        from xml.sax.saxutils import escape

        calc_style = styles["BodyText"]
        calc_style.fontSize = 7
        calc_style.leading = 8
        cdata = [["Item", "Formula / basis", "Value", "Unit"]]
        cdata.extend(
            [
                [
                    Paragraph(escape(str(r["item"])), calc_style),
                    Paragraph(escape(str(r["formula"])), calc_style),
                    Paragraph(
                        f"{r['value']:.5g}"
                        if isinstance(r["value"], (int, float))
                        else escape(str(r["value"])),
                        calc_style,
                    ),
                    Paragraph(escape(str(r["unit"])), calc_style),
                ]
                for r in results["calculations"]
            ]
        )
        ctable = Table(
            cdata, colWidths=[38 * mm, 87 * mm, 24 * mm, 14 * mm], repeatRows=1
        )
        ctable.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A6E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.extend(
            [
                ctable,
                Spacer(1, 5 * mm),
                Paragraph("Bill of materials — conceptual", styles["Heading2"]),
            ]
        )
        bdata = [["Qty", "Item", "Specification"]] + [
            [r["qty"], r["item"], r["spec"]] for r in results["bom"]
        ]
        btable = Table(bdata, colWidths=[15 * mm, 38 * mm, 110 * mm], repeatRows=1)
        btable.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A6E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(btable)
        story.extend(
            [
                Spacer(1, 4 * mm),
                Paragraph("Warnings and limitations", styles["Heading2"]),
            ]
        )
        story.extend(
            Paragraph("• " + w.replace("&", "&amp;"), styles["BodyText"])
            for w in results["warnings"]
        )
        if diagram_svg:
            with TemporaryDirectory() as tmp:
                img = diagram_to_png(diagram_svg, Path(tmp) / "diagram.png", 1000)
                story.extend(
                    [
                        Spacer(1, 4 * mm),
                        Paragraph(
                            "Conceptual diagram — NOT FOR WIRING", styles["Heading2"]
                        ),
                        Image(img, width=165 * mm, height=42 * mm),
                    ]
                )
                doc.build(story)
        else:
            doc.build(story)
    else:
        raise ValueError(f"Unsupported report format: {fmt}")
    return str(target)
