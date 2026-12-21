"""Cable tray and cable ladder sizing screening engine.

Implements usable-width cross-sectional fill screening (40% multi-layer/power
default, 50% confirmed single-layer/control), single-layer width checks,
and IEC 61537 / NEMA VE 1 load-span SWL and deflection screening.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "cable_trays.json"
DISCLAIMER = "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."
G_ACCEL = 9.80665

TrayType = Literal["perforated_tray", "solid_bottom_tray", "cable_ladder"]
ArrangementType = Literal["multi_layer", "single_layer", "control_signal"]
TrayStandard = Literal["iec_61537", "nema_ve1"]


class TrayCableEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = "Cable"
    outer_diameter_mm: float = Field(gt=0, le=300)
    weight_kg_m: float = Field(gt=0, le=200)
    quantity: int = Field(ge=1, le=500)


class CableTrayInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Cable tray sizing"
    run_id: str = "TR-001"
    tray_type: TrayType = "cable_ladder"
    arrangement: ArrangementType = "multi_layer"
    standard: TrayStandard = "iec_61537"
    support_span_m: float = Field(default=2.0, gt=0.2, le=8.0)
    route_length_m: float = Field(default=30.0, gt=0, le=10000)
    rail_flange_deduction_mm: float = Field(default=25.0, ge=0, le=100)
    spare_pct: float = Field(default=0.0, ge=0, le=100)
    accessory_weight_kg_m: float = Field(default=0.0, ge=0, le=100)
    single_layer_spacing_factor: float = Field(default=1.0, ge=1.0, le=3.0)
    cables: list[TrayCableEntry] = Field(
        default_factory=lambda: [
            TrayCableEntry(name="LV Power 3C×185 mm²", outer_diameter_mm=38.0, weight_kg_m=2.5, quantity=12),
        ],
        min_length=1,
    )


@lru_cache(maxsize=1)
def load_cable_tray_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _fill_limit_pct(tray_type: TrayType, arrangement: ArrangementType) -> float:
    if tray_type == "solid_bottom_tray":
        return 40.0
    if arrangement == "multi_layer":
        return 40.0
    return 50.0


def size_cable_tray(cfg: CableTrayInput, catalog: dict | None = None) -> dict:
    """Select smallest standard tray/ladder and lightest load class meeting fill and SWL."""
    data = catalog or load_cable_tray_catalog()
    widths = data["widths_mm"]
    depths = data["depths_mm"]
    classes = data["load_classes"][cfg.standard]

    total_cables = sum(c.quantity for c in cfg.cables)
    area_raw = sum(c.quantity * (math.pi * c.outer_diameter_mm ** 2 / 4.0) for c in cfg.cables)
    spare_mult = 1.0 + cfg.spare_pct / 100.0
    area_design = area_raw * spare_mult
    sum_od_raw = sum(c.quantity * c.outer_diameter_mm for c in cfg.cables)
    single_layer_req_width = sum_od_raw * spare_mult * cfg.single_layer_spacing_factor
    cable_weight_raw = sum(c.quantity * c.weight_kg_m for c in cfg.cables)
    cable_weight_design = cable_weight_raw * spare_mult + cfg.accessory_weight_kg_m

    fill_limit_pct = _fill_limit_pct(cfg.tray_type, cfg.arrangement)
    required_usable_area = area_design / (fill_limit_pct / 100.0)

    # Choose minimum qualifying structural load class at the requested support span
    evaluated_classes = []
    chosen_class = None
    for cls in classes:
        swl_span = float(cls["swl_kg_m"]) * (float(cls["ref_span_m"]) / cfg.support_span_m) ** 2
        total_load_kg_m = cable_weight_design + float(cls["self_weight_kg_m"])
        util_pct = 100.0 * total_load_kg_m / swl_span if swl_span > 0 else float("inf")
        ok = total_load_kg_m <= swl_span
        entry = {
            "class_id": cls["class_id"],
            "swl_ref_kg_m": float(cls["swl_kg_m"]),
            "ref_span_m": float(cls["ref_span_m"]),
            "swl_at_span_kg_m": swl_span,
            "self_weight_kg_m": float(cls["self_weight_kg_m"]),
            "total_load_kg_m": total_load_kg_m,
            "utilization_pct": util_pct,
            "safety_factor": float(cls["safety_factor"]),
            "min_depth_mm": float(cls["min_depth_mm"]),
            "ok": ok,
        }
        evaluated_classes.append(entry)
        if chosen_class is None and ok:
            chosen_class = entry

    selected_class = chosen_class or evaluated_classes[-1]
    swl_pass = chosen_class is not None

    # Select smallest (width, depth) satisfying fill, single-layer width (if applicable), and min rail depth
    candidates = []
    chosen_geom = None
    for depth in depths:
        if depth < selected_class["min_depth_mm"]:
            continue
        for width in widths:
            usable_width = max(0.0, float(width) - cfg.rail_flange_deduction_mm)
            usable_area = usable_width * float(depth)
            if usable_area <= 0:
                continue
            fill_pct = 100.0 * area_design / usable_area
            meets_fill = fill_pct <= fill_limit_pct
            meets_width = True if cfg.arrangement != "single_layer" else (usable_width >= single_layer_req_width)
            candidates.append({
                "width_mm": float(width),
                "depth_mm": float(depth),
                "usable_width_mm": usable_width,
                "usable_area_mm2": usable_area,
                "fill_pct": fill_pct,
                "meets_fill": meets_fill,
                "meets_width": meets_width,
            })

    # Sort by cross-sectional area, then width for compact selection
    candidates.sort(key=lambda r: (r["usable_area_mm2"], r["width_mm"]))
    for cand in candidates:
        if cand["meets_fill"] and cand["meets_width"]:
            chosen_geom = cand
            break
    if not candidates:
        last_w = float(widths[-1])
        last_d = float(depths[-1])
        uw = max(1.0, last_w - cfg.rail_flange_deduction_mm)
        chosen_geom = {
            "width_mm": last_w, "depth_mm": last_d, "usable_width_mm": uw,
            "usable_area_mm2": uw * last_d, "fill_pct": 100.0 * area_design / (uw * last_d),
            "meets_fill": False, "meets_width": False,
        }
        geom_pass = False
    else:
        geom_pass = chosen_geom is not None
        if chosen_geom is None:
            chosen_geom = max(candidates, key=lambda r: r["usable_area_mm2"])

    long_defl_iec_mm = (cfg.support_span_m * 1000.0) / 100.0
    long_defl_strict_mm = (cfg.support_span_m * 1000.0) / 200.0
    trans_defl_mm = chosen_geom["width_mm"] / 20.0
    design_load_n_m = selected_class["total_load_kg_m"] * G_ACCEL
    overall_pass = bool(geom_pass and swl_pass)

    warnings = [DISCLAIMER]
    warnings.append("Load-span capacities are illustrative screening estimates; manufacturer test tables always govern.")
    if not swl_pass:
        warnings.append(
            f"Design load ({selected_class['total_load_kg_m']:.1f} kg/m) exceeds highest catalog class SWL "
            f"({selected_class['swl_at_span_kg_m']:.1f} kg/m) at {cfg.support_span_m:g} m span. "
            "Reduce support spacing (do not merely widen the tray)."
        )
    if not geom_pass:
        warnings.append(
            "No standard tray width/depth in the embedded catalog satisfies the required fill ratio or single-layer width. "
            "Split cables across multiple parallel trays."
        )
    if chosen_geom["fill_pct"] > 40.0:
        warnings.append(
            f"Fill ratio ({chosen_geom['fill_pct']:.1f}%) exceeds 40%; thermal ampacity derating is recommended (check Cable Sizing module)."
        )
    if cfg.tray_type == "solid_bottom_tray":
        warnings.append("Solid-bottom tray restricts natural convection cooling; verify ampacity derating for power cables.")
    if cfg.support_span_m > 3.0:
        warnings.append(f"Support span ({cfg.support_span_m:g} m) is long; confirm splice placement and deflection with vendor.")

    support_count = math.ceil(cfg.route_length_m / cfg.support_span_m) + 1
    bom = [
        {
            "item": f"{cfg.tray_type.replace('_', ' ').title()} {chosen_geom['width_mm']:.0f}×{chosen_geom['depth_mm']:.0f} mm ({selected_class['class_id']})",
            "specification": f"Usable width {chosen_geom['usable_width_mm']:.0f} mm; SWL @ {cfg.support_span_m:g} m = {selected_class['swl_at_span_kg_m']:.1f} kg/m",
            "quantity": round(cfg.route_length_m, 1),
            "unit": "m",
        },
        {
            "item": "Support brackets / trapeze hangers",
            "specification": f"Spacing {cfg.support_span_m:g} m (preliminary count, excludes bends/tees)",
            "quantity": support_count,
            "unit": "ea",
        },
    ]
    calculations = [
        {"item": "Total cable count", "formula": "Σ quantity", "value": total_cables, "unit": "cables"},
        {"item": "Cable area (with spare)", "formula": "Σ(n×π×OD²/4) × (1 + spare)", "value": round(area_design, 1), "unit": "mm²"},
        {"item": "Allowable fill ratio", "formula": f"{cfg.tray_type} / {cfg.arrangement}", "value": fill_limit_pct, "unit": "%"},
        {"item": "Required usable area", "formula": "A_design / (Fr)", "value": round(required_usable_area, 1), "unit": "mm²"},
        {"item": "Selected usable width", "formula": "W_nom - δ_rail", "value": chosen_geom["usable_width_mm"], "unit": "mm"},
        {"item": "Selected usable area", "formula": "W_usable × H_depth", "value": chosen_geom["usable_area_mm2"], "unit": "mm²"},
        {"item": "Actual fill ratio", "formula": "100 × A_design / A_usable", "value": round(chosen_geom["fill_pct"], 2), "unit": "%"},
        {"item": "Design distributed load", "formula": "w_cables×(1+spare) + w_acc + w_tray", "value": round(selected_class["total_load_kg_m"], 2), "unit": "kg/m"},
        {"item": "Design distributed load (SI)", "formula": "W_design × 9.80665", "value": round(design_load_n_m, 1), "unit": "N/m"},
        {"item": "Estimated SWL at span", "formula": "SWL_ref × (L_ref / L)²", "value": round(selected_class["swl_at_span_kg_m"], 2), "unit": "kg/m"},
        {"item": "Structural utilization", "formula": "100 × W_design / SWL_span", "value": round(selected_class["utilization_pct"], 1), "unit": "%"},
        {"item": "Longitudinal deflection limit (IEC)", "formula": "L / 100 (project spec L/200)", "value": round(long_defl_iec_mm, 1), "unit": "mm"},
        {"item": "Transverse deflection limit (IEC)", "formula": "W_nom / 20", "value": round(trans_defl_mm, 1), "unit": "mm"},
    ]
    if cfg.arrangement == "single_layer":
        calculations.append({
            "item": "Single-layer required width", "formula": "Σ(n×OD) × (1+spare) × spacing",
            "value": round(single_layer_req_width, 1), "unit": "mm",
        })
    assumptions = [
        f"Side-rail flange deduction = {cfg.rail_flange_deduction_mm:g} mm total (applied to nominal width).",
        f"Standard collapse safety factor = {selected_class['safety_factor']} ({cfg.standard.upper()}).",
        "Span adjustment uses bending-governed inverse-square scaling SWL_ref × (L_ref/L)²; verify vendor span charts.",
        "Excludes seismic bracing, wind/snow load, concentrated maintenance point loads, and fittings.",
    ]
    references = [
        "IEC 61537:2023 — Cable tray and ladder systems (secondary summary: https://atekdistribution.com/cable-tray-sizes/)",
        "NEMA VE 1 vs IEC 61537 comparison (https://www.junlu-metal.com/article-details/cable-tray-load-capacity-guide/)",
        "Cable tray fill calculation guide (https://xmqj.com/cable-tray-size-calculation/)",
        "TNLab IEC 61537 summary (https://tnlab.org/en/iec-61537-cable-management-cable-tray-and-cable-ladder-systems/)",
        "Research dossier: research/cable_tray_sizing.md",
    ]
    schedule = [{
        "run_id": cfg.run_id,
        "tray_type": cfg.tray_type,
        "size_mm": f"{chosen_geom['width_mm']:.0f}×{chosen_geom['depth_mm']:.0f}",
        "load_class": selected_class["class_id"],
        "span_m": cfg.support_span_m,
        "fill_pct": round(chosen_geom["fill_pct"], 2),
        "swl_util_pct": round(selected_class["utilization_pct"], 1),
        "pass": overall_pass,
    }]
    return {
        "module": "cable_tray",
        "disclaimer": DISCLAIMER,
        "inputs": cfg.model_dump(mode="json"),
        "selected_width_mm": chosen_geom["width_mm"],
        "selected_depth_mm": chosen_geom["depth_mm"],
        "usable_width_mm": chosen_geom["usable_width_mm"],
        "usable_area_mm2": chosen_geom["usable_area_mm2"],
        "selected_class": selected_class["class_id"],
        "swl_at_span_kg_m": selected_class["swl_at_span_kg_m"],
        "safety_factor": selected_class["safety_factor"],
        "design_load_kg_m": selected_class["total_load_kg_m"],
        "design_load_n_m": design_load_n_m,
        "swl_utilization_pct": selected_class["utilization_pct"],
        "total_cables": total_cables,
        "area_design_mm2": area_design,
        "required_usable_area_mm2": required_usable_area,
        "single_layer_required_width_mm": single_layer_req_width,
        "fill_limit_pct": fill_limit_pct,
        "fill_pct": chosen_geom["fill_pct"],
        "long_deflection_limit_iec_mm": long_defl_iec_mm,
        "long_deflection_limit_strict_mm": long_defl_strict_mm,
        "transverse_deflection_limit_mm": trans_defl_mm,
        "geom_pass": geom_pass,
        "swl_pass": swl_pass,
        "pass": overall_pass,
        "sizing_curve": candidates[:15],
        "schedule": schedule,
        "bom": bom,
        "calculations": calculations,
        "assumptions": assumptions,
        "references": references,
        "warnings": warnings,
    }


calculate_cable_tray = size_cable_tray
