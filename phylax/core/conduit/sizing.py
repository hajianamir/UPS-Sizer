"""Conduit and flexible conduit fill screening engine.

Implements IEC 60364-5-52 / IEC 61386 flat 40% space factor, NEC Chapter 9
Table 1 (53% / 31% / 40% + 60% nipple), AS/NZS 3000 (50% / 33% / 40%),
three-conductor jamming ratio (2.8 <= D/d <= 3.2), and bend-angle checks.
Catalog dimensions are illustrative screening values — not certified tables.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "conduits.json"
DISCLAIMER = "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."

ConduitType = Literal[
    "rigid_pvc_iec",
    "rigid_pvc_heavy_duty",
    "flexible_iec_61386_23",
    "emt_nec",
    "imc_nec",
    "fmc_lfmc_nec",
]
StandardMode = Literal["iec_60364_40", "nec_ch9", "as_nzs_3000"]


class ConduitCableEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str = "Cable"
    outer_diameter_mm: float = Field(gt=0, le=500)
    quantity: int = Field(ge=1, le=200)


class ConduitInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Conduit sizing"
    run_id: str = "CND-001"
    conduit_type: ConduitType = "rigid_pvc_iec"
    standard_mode: StandardMode = "iec_60364_40"
    cables: list[ConduitCableEntry] = Field(
        default_factory=lambda: [
            ConduitCableEntry(name="3C+E Power cable", outer_diameter_mm=12.0, quantity=1),
            ConduitCableEntry(name="Control cable", outer_diameter_mm=8.5, quantity=2),
        ],
        min_length=1,
    )
    run_length_m: float = Field(default=10.0, gt=0, le=1000)
    total_bend_degrees: float = Field(default=180.0, ge=0, le=1080)
    is_nipple: bool = False
    flexible_has_internal_egc: bool = True
    spare_pct: float = Field(default=0.0, ge=0, le=100)

    @model_validator(mode="after")
    def validate_nipple_length(self):
        if self.is_nipple and self.run_length_m > 0.6:
            raise ValueError("Conduit nipple length must not exceed 0.6 m (24 in.)")
        return self


@lru_cache(maxsize=1)
def load_conduit_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _allowable_fill_pct(mode: StandardMode, total_count: int, is_nipple: bool) -> float:
    if mode == "nec_ch9":
        if is_nipple:
            return 60.0
        if total_count == 1:
            return 53.0
        if total_count == 2:
            return 31.0
        return 40.0
    if mode == "as_nzs_3000":
        if total_count == 1:
            return 50.0
        if total_count == 2:
            return 33.0
        return 40.0
    return 40.0


def _check_jamming(id_mm: float, cables: list[ConduitCableEntry], total_count: int) -> tuple[float | None, bool]:
    if total_count != 3:
        return None, False
    diameters = [c.outer_diameter_mm for c in cables]
    d_min, d_max = min(diameters), max(diameters)
    if d_max > d_min * 1.01:
        return None, False
    d_avg = sum(c.outer_diameter_mm * c.quantity for c in cables) / 3.0
    ratio = id_mm / d_avg
    return ratio, (2.8 <= ratio <= 3.2)


def size_conduit(cfg: ConduitInput, catalog: dict | None = None) -> dict:
    """Select the smallest standard conduit satisfying fill limit and report jamming/bend checks."""
    data = catalog or load_conduit_catalog()
    conduit_spec = data["conduit_types"][cfg.conduit_type]
    sizes = conduit_spec["sizes"]

    total_count = sum(c.quantity for c in cfg.cables)
    cable_area_raw = sum(c.quantity * (math.pi * c.outer_diameter_mm ** 2 / 4.0) for c in cfg.cables)
    cable_area_total = cable_area_raw * (1.0 + cfg.spare_pct / 100.0)
    fill_limit_pct = _allowable_fill_pct(cfg.standard_mode, total_count, cfg.is_nipple)
    fill_fraction = fill_limit_pct / 100.0
    required_area_mm2 = cable_area_total / fill_fraction
    min_id_mm = 2.0 * math.sqrt(required_area_mm2 / math.pi)

    evaluated = []
    chosen = None
    for row in sizes:
        id_mm = float(row["id_mm"])
        area_mm2 = math.pi * id_mm ** 2 / 4.0
        fill_pct = 100.0 * cable_area_total / area_mm2
        jam_ratio, jam_risk = _check_jamming(id_mm, cfg.cables, total_count)
        fits = fill_pct <= fill_limit_pct
        entry = {
            "nominal": row["nominal"],
            "id_mm": id_mm,
            "od_mm": float(row["od_mm"]),
            "internal_area_mm2": area_mm2,
            "fill_pct": fill_pct,
            "jam_ratio": jam_ratio,
            "jam_risk": jam_risk,
            "min_bend_radius_mm": float(row["min_bend_radius_mm"]),
            "fits": fits,
        }
        evaluated.append(entry)
        if chosen is None and fits:
            chosen = entry

    selected = chosen or evaluated[-1]
    fits_fill = chosen is not None
    jam_risk = selected["jam_risk"]
    bend_ok = cfg.total_bend_degrees <= 360.0
    flex_egc_ok = (not conduit_spec["flexible"]) or cfg.run_length_m <= 1.83 or cfg.flexible_has_internal_egc
    overall_pass = bool(fits_fill and not jam_risk and bend_ok and flex_egc_ok)

    warnings = [DISCLAIMER]
    warnings.append("Embedded conduit internal diameters are illustrative screening values; confirm manufacturer datasheet ID.")
    if not fits_fill:
        warnings.append(
            f"No standard {cfg.conduit_type} size meets the {fill_limit_pct:g}% fill limit "
            f"(required ID ≥ {min_id_mm:.2f} mm). Split circuits across parallel conduits."
        )
    if jam_risk:
        warnings.append(
            f"3-conductor jamming risk detected (ID/OD = {selected['jam_ratio']:.2f}, danger zone 2.8–3.2). "
            "Select the next conduit size up or verify pulling tension."
        )
    if cfg.standard_mode == "iec_60364_40" and total_count == 2 and selected["fill_pct"] > 31.0:
        warnings.append(
            f"2-cable fill is {selected['fill_pct']:.1f}%, above NEC Ch. 9's 31% limit for 2 conductors."
        )
    if not bend_ok:
        warnings.append(
            f"Total bends ({cfg.total_bend_degrees:g}°) exceed 360° between pull points; add intermediate pull box(es)."
        )
    if cfg.run_length_m > 30.0 or cfg.total_bend_degrees >= 270.0:
        if selected["fill_pct"] > 35.0:
            warnings.append(
                f"Long/multi-bend run ({cfg.run_length_m:g} m, {cfg.total_bend_degrees:g}° bends) exceeds practical 30–35% target fill."
            )
    if conduit_spec["flexible"] and cfg.run_length_m > 1.83 and not cfg.flexible_has_internal_egc:
        warnings.append(
            "Flexible conduit > 1.83 m (6 ft) cannot serve as sole equipment grounding path; install an internal EGC/PE conductor."
        )
    if total_count > 1:
        warnings.append(
            "Multiple cables sharing a conduit require separate thermal/grouping ampacity derating (use Cable Sizing module)."
        )

    # Next non-jamming recommendation if jamming occurred
    recommended_non_jam = None
    if jam_risk:
        for entry in evaluated:
            if entry["fits"] and not entry["jam_risk"] and entry["id_mm"] > selected["id_mm"]:
                recommended_non_jam = entry["nominal"]
                break

    calculations = [
        {"item": "Total cable count", "formula": "Σ quantity", "value": total_count, "unit": "cables"},
        {"item": "Raw cable area", "formula": "Σ n × π × OD² / 4", "value": round(cable_area_raw, 2), "unit": "mm²"},
        {"item": "Design cable area (with spare)", "formula": "A_raw × (1 + spare%/100)", "value": round(cable_area_total, 2), "unit": "mm²"},
        {"item": "Allowable fill limit", "formula": cfg.standard_mode, "value": fill_limit_pct, "unit": "%"},
        {"item": "Minimum required conduit area", "formula": "A_total / (fill_limit/100)", "value": round(required_area_mm2, 2), "unit": "mm²"},
        {"item": "Minimum required internal diameter", "formula": "2 × √(A_req / π)", "value": round(min_id_mm, 2), "unit": "mm"},
        {"item": "Selected conduit internal area", "formula": "π × ID² / 4", "value": round(selected["internal_area_mm2"], 2), "unit": "mm²"},
        {"item": "Calculated space factor", "formula": "100 × A_total / A_conduit", "value": round(selected["fill_pct"], 2), "unit": "%"},
        {"item": "Minimum bend radius", "formula": "Catalog / NEC Ch. 9 Table 2", "value": selected["min_bend_radius_mm"], "unit": "mm"},
    ]
    if selected["jam_ratio"] is not None:
        calculations.append({"item": "3-conductor jamming ratio", "formula": "ID / OD (danger 2.8–3.2)", "value": round(selected["jam_ratio"], 3), "unit": "-"})

    bom = [
        {
            "item": f"{conduit_spec['label']} — {selected['nominal']}",
            "specification": f"ID {selected['id_mm']:.2f} mm, min bend radius {selected['min_bend_radius_mm']:.0f} mm",
            "quantity": round(cfg.run_length_m, 2),
            "unit": "m",
        }
    ]
    assumptions = [
        "All cables are treated as circular using overall external diameter (OD), including sheath/armour.",
        "Straight-run fill criteria do not compute pulling tension or sidewall bearing pressure.",
        "Thermal ampacity grouping derating is evaluated separately in the Cable Sizing module.",
        f"Conduit standard table: {conduit_spec['standard']} (representative screening dimensions).",
    ]
    references = [
        "IEC 60364-5-52 Clause 522.8 — Conduit space factor (secondary summary: https://ecalpro.com/calculators/conduit-fill/iec-60364)",
        "IEC 61386-21 / -23 — Conduit dimensions (secondary summary: https://www.calculatorsconversion.com/en/conduit-accessory-selection-calculator-iec/)",
        "NFPA 70 (NEC) Chapter 9 Tables 1, 2, 4 — Fill & bend limits (https://www.lorisweb.com/CMGT235/DIS26/Chapter%209%20NEC%202017.pdf)",
        "AS/NZS 3000 Appendix C comparison (https://scaleset.com.au/calculator/conduit-sizing)",
        "Research dossier: research/conduit_sizing.md",
    ]
    schedule = [
        {
            "run_id": cfg.run_id,
            "conduit_type": cfg.conduit_type,
            "selected_size": selected["nominal"],
            "id_mm": selected["id_mm"],
            "cable_count": total_count,
            "fill_pct": round(selected["fill_pct"], 2),
            "limit_pct": fill_limit_pct,
            "length_m": cfg.run_length_m,
            "pass": overall_pass,
        }
    ]
    return {
        "module": "conduit",
        "disclaimer": DISCLAIMER,
        "inputs": cfg.model_dump(mode="json"),
        "selected_nominal": selected["nominal"],
        "selected_id_mm": selected["id_mm"],
        "selected_area_mm2": selected["internal_area_mm2"],
        "min_bend_radius_mm": selected["min_bend_radius_mm"],
        "total_cable_count": total_count,
        "cable_area_raw_mm2": cable_area_raw,
        "cable_area_total_mm2": cable_area_total,
        "required_area_mm2": required_area_mm2,
        "min_id_mm": min_id_mm,
        "fill_limit_pct": fill_limit_pct,
        "fill_pct": selected["fill_pct"],
        "jam_ratio": selected["jam_ratio"],
        "jam_risk": jam_risk,
        "recommended_non_jam_size": recommended_non_jam,
        "bend_ok": bend_ok,
        "flex_egc_ok": flex_egc_ok,
        "fits_fill": fits_fill,
        "no_standard_size_available": not fits_fill,
        "pass": overall_pass,
        "sizing_curve": evaluated,
        "schedule": schedule,
        "bom": bom,
        "calculations": calculations,
        "assumptions": assumptions,
        "references": references,
        "warnings": warnings,
    }


calculate_conduit = size_conduit
