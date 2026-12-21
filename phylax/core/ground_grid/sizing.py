"""Ground grid screening engine aligned with IEEE Std 80-2013 simplified formulas.

Covers: surface layer derating (Cs), tolerable touch/step voltages (50/70 kg),
decrement factor (Df), maximum grid current (IG), thermal conductor sizing
(Eq. 37 / Table 1), Sverak grid resistance (Rg), GPR, and rectangular mesh/step
voltage checks (Km, Ks, Ki, LM, LS). Uniform-soil screening only.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "ground_grid.json"
DISCLAIMER = "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."

MaterialKey = Literal[
    "copper_annealed",
    "copper_hard_drawn",
    "ccs_40",
    "ccs_30",
    "aluminium_ec",
    "stainless_304",
]
ConnectionType = Literal["exothermic", "crimped", "bolted"]


class GroundGridInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Ground grid sizing"
    grid_id: str = "GG-001"
    soil_resistivity_ohm_m: float = Field(default=100.0, gt=0, le=50000)
    surface_resistivity_ohm_m: float = Field(default=2500.0, gt=0, le=50000)
    surface_thickness_m: float = Field(default=0.15, ge=0, le=2.0)
    body_weight_kg: Literal[50, 70] = 50
    fault_current_ka: float = Field(default=20.0, gt=0, le=200)
    split_factor_sf: float = Field(default=0.6, gt=0, le=1.0)
    projection_factor_cp: float = Field(default=1.0, ge=1.0, le=2.0)
    xr_ratio: float = Field(default=15.0, ge=0.1, le=200)
    frequency_hz: Literal[50, 60] = 50
    fault_duration_s: float = Field(default=0.5, gt=0.01, le=5.0)
    ambient_temp_c: float = Field(default=40.0, ge=-20, le=80)
    material: MaterialKey = "copper_annealed"
    connection_type: ConnectionType = "exothermic"
    grid_length_x_m: float = Field(default=30.0, gt=1.0, le=500)
    grid_width_y_m: float = Field(default=25.0, gt=1.0, le=500)
    mesh_spacing_m: float = Field(default=5.0, gt=0.5, le=50)
    burial_depth_m: float = Field(default=0.6, ge=0.2, le=3.0)
    num_rods: int = Field(default=8, ge=0, le=500)
    rod_length_m: float = Field(default=3.0, gt=0.5, le=30)


@lru_cache(maxsize=1)
def load_ground_grid_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def size_ground_grid(cfg: GroundGridInput, catalog: dict | None = None) -> dict:
    """Run IEEE Std 80-2013 uniform-soil screening for a rectangular ground grid."""
    data = catalog or load_ground_grid_catalog()
    mat = data["materials"][cfg.material]
    conn_limit_c = float(data["connection_limits_c"][cfg.connection_type])
    tm_c = min(float(mat["tm_fusing_c"]), conn_limit_c)

    # 1. Surface layer derating Cs (IEEE 80 Cl. 7.4)
    rho = cfg.soil_resistivity_ohm_m
    if cfg.surface_thickness_m > 0:
        rho_s = cfg.surface_resistivity_ohm_m
        cs = 1.0 - (0.09 * (1.0 - rho / rho_s)) / (2.0 * cfg.surface_thickness_m + 0.09)
    else:
        rho_s = rho
        cs = 1.0

    # 2. Tolerable touch & step voltages (IEEE 80 Cl. 8.3)
    kb = 0.116 if cfg.body_weight_kg == 50 else 0.157
    sqrt_ts = math.sqrt(cfg.fault_duration_s)
    e_touch_limit = (1000.0 + 1.5 * cs * rho_s) * kb / sqrt_ts
    e_step_limit = (1000.0 + 6.0 * cs * rho_s) * kb / sqrt_ts

    # 3. Decrement factor & maximum grid current (IEEE 80 Cl. 15)
    omega = 2.0 * math.pi * cfg.frequency_hz
    t_a = cfg.xr_ratio / omega
    df = math.sqrt(1.0 + (t_a / cfg.fault_duration_s) * (1.0 - math.exp(-2.0 * cfg.fault_duration_s / t_a)))
    i_fault_a = cfg.fault_current_ka * 1000.0
    i_g_sym_a = cfg.split_factor_sf * cfg.projection_factor_cp * i_fault_a
    i_g_max_a = df * i_g_sym_a

    # 4. Thermal conductor sizing (IEEE 80 Eq. 37)
    alpha_r = float(mat["alpha_r"])
    rho_r = float(mat["rho_r_uohm_cm"])
    k0 = float(mat["k0"])
    tcap = float(mat["tcap_j_cm3_c"])
    denom_sq = (tcap * 1e-4 / (cfg.fault_duration_s * alpha_r * rho_r)) * math.log((k0 + tm_c) / (k0 + cfg.ambient_temp_c))
    a_min_mm2 = cfg.fault_current_ka / math.sqrt(denom_sq)
    a_min_kcmil = a_min_mm2 / 0.5067

    cond_rows = data["standard_conductors_mm2"]
    chosen_cond = next((r for r in cond_rows if float(r["area_mm2"]) >= a_min_mm2), None)
    cond_pass = chosen_cond is not None
    selected_cond = chosen_cond or cond_rows[-1]
    cond_area_mm2 = float(selected_cond["area_mm2"])
    d_cond_m = float(selected_cond["diameter_mm"]) / 1000.0

    # 5. Grid geometry & Sverak resistance (IEEE 80 Cl. 14.2)
    lx, ly = cfg.grid_length_x_m, cfg.grid_width_y_m
    area = lx * ly
    perimeter = 2.0 * (lx + ly)
    nx = max(2, round(lx / cfg.mesh_spacing_m) + 1)
    ny = max(2, round(ly / cfg.mesh_spacing_m) + 1)
    d_eff = 0.5 * ((lx / (nx - 1)) + (ly / (ny - 1)))
    lc = nx * ly + ny * lx
    lr_total = cfg.num_rods * cfg.rod_length_m
    lt = lc + lr_total
    h = cfg.burial_depth_m

    rg = rho * (1.0 / lt + (1.0 / math.sqrt(20.0 * area)) * (1.0 + 1.0 / (1.0 + h * math.sqrt(20.0 / area))))
    gpr = i_g_max_a * rg

    # 6. Mesh & step voltage (IEEE 80 Cl. 16.5 — rectangular grid)
    n_a = 2.0 * lc / perimeter
    n_b = math.sqrt(perimeter / (4.0 * math.sqrt(area)))
    n_eff = n_a * n_b  # nc = 1, nd = 1 for rectangular grid
    k_h = math.sqrt(1.0 + h)
    k_ii = 1.0 if cfg.num_rods > 0 else (1.0 / ((2.0 * n_eff) ** (2.0 / n_eff)))
    k_i = 0.644 + 0.148 * n_eff

    k_m = (1.0 / (2.0 * math.pi)) * (
        math.log(
            (d_eff ** 2) / (16.0 * h * d_cond_m)
            + ((d_eff + 2.0 * h) ** 2) / (8.0 * d_eff * d_cond_m)
            - h / (4.0 * d_cond_m)
        )
        + (k_ii / k_h) * math.log(8.0 / (math.pi * (2.0 * n_eff - 1.0)))
    )
    k_s = (1.0 / math.pi) * (
        1.0 / (2.0 * h)
        + 1.0 / (d_eff + h)
        + (1.0 / d_eff) * (1.0 - 0.5 ** (n_eff - 2.0))
    )

    if cfg.num_rods > 0:
        l_m = lc + (1.55 + 1.22 * (cfg.rod_length_m / math.sqrt(lx ** 2 + ly ** 2))) * lr_total
    else:
        l_m = lc
    l_s = 0.75 * lc + 0.85 * lr_total

    e_mesh = max(0.0, rho * k_m * k_i * i_g_max_a / l_m)
    e_step = max(0.0, rho * k_s * k_i * i_g_max_a / l_s)

    gpr_safe = gpr <= e_touch_limit
    touch_pass = gpr_safe or (e_mesh <= e_touch_limit)
    step_pass = e_step <= e_step_limit
    overall_pass = bool(cond_pass and touch_pass and step_pass)

    warnings = [DISCLAIMER]
    warnings.append("Assumes uniform soil resistivity and rectangular equal-spaced mesh; field Wenner tests and FEM study are required for final design.")
    if not cond_pass:
        warnings.append(
            f"Required conductor area ({a_min_mm2:.1f} mm²) exceeds largest catalog size ({cond_area_mm2:.0f} mm²)."
        )
    if not touch_pass:
        warnings.append(
            f"Calculated mesh voltage ({e_mesh:.1f} V) exceeds tolerable touch voltage ({e_touch_limit:.1f} V). "
            "Reduce mesh spacing, add ground rods, add/deepen crushed rock surface layer, or shorten clearing time."
        )
    if not step_pass:
        warnings.append(
            f"Calculated step voltage ({e_step:.1f} V) exceeds tolerable step voltage ({e_step_limit:.1f} V). "
            "Add perimeter rods/grading ring or increase crushed rock layer."
        )
    if gpr_safe:
        warnings.append(f"GPR ({gpr:.1f} V) ≤ E_touch ({e_touch_limit:.1f} V); touch voltage criterion satisfied automatically.")
    if cfg.burial_depth_m < 0.5:
        warnings.append("Burial depth < 0.5 m; IEC 61936-1 typically recommends ≥ 0.5 m.")
    if cfg.connection_type == "bolted":
        warnings.append("Bolted joints cap Tm at 250 °C, significantly increasing required conductor area compared with exothermic welds.")
    if rg > 5.0:
        warnings.append(f"Grid resistance ({rg:.2f} Ω) exceeds typical 1–5 Ω distribution substation guidance (note: IEEE 80 judges safety by touch/step, not Rg alone).")

    calculations = [
        {"item": "Surface derating factor Cs", "formula": "1 - 0.09(1 - ρ/ρs)/(2hs + 0.09)", "value": round(cs, 4), "unit": "-"},
        {"item": f"Tolerable touch voltage ({cfg.body_weight_kg} kg)", "formula": f"(1000 + 1.5·Cs·ρs)·{kb}/√ts", "value": round(e_touch_limit, 1), "unit": "V"},
        {"item": f"Tolerable step voltage ({cfg.body_weight_kg} kg)", "formula": f"(1000 + 6.0·Cs·ρs)·{kb}/√ts", "value": round(e_step_limit, 1), "unit": "V"},
        {"item": "DC offset time constant Ta", "formula": "(X/R) / (2πf)", "value": round(t_a, 4), "unit": "s"},
        {"item": "Decrement factor Df", "formula": "√[1 + (Ta/tf)(1 - e^(-2tf/Ta))]", "value": round(df, 4), "unit": "-"},
        {"item": "Maximum grid current IG", "formula": "Df × Sf × Cp × If", "value": round(i_g_max_a, 1), "unit": "A"},
        {"item": "Conductor thermal limit Tm", "formula": f"min(fusing, {cfg.connection_type})", "value": tm_c, "unit": "°C"},
        {"item": "Min conductor area (Eq. 37)", "formula": "IEEE 80 adiabatic formula", "value": round(a_min_mm2, 1), "unit": "mm²"},
        {"item": "Total horizontal conductor LC", "formula": "nx·Ly + ny·Lx", "value": round(lc, 1), "unit": "m"},
        {"item": "Total ground rod length LR", "formula": "num_rods × rod_length", "value": round(lr_total, 1), "unit": "m"},
        {"item": "Sverak grid resistance Rg", "formula": "ρ[1/LT + (1/√20A)(1 + 1/(1+h√(20/A)))]", "value": round(rg, 3), "unit": "Ω"},
        {"item": "Ground Potential Rise (GPR)", "formula": "IG × Rg", "value": round(gpr, 1), "unit": "V"},
        {"item": "Effective conductors n", "formula": "na × nb (rectangular)", "value": round(n_eff, 3), "unit": "-"},
        {"item": "Factors Km / Ks / Ki", "formula": "IEEE 80 Cl. 16.5", "value": f"{k_m:.3f} / {k_s:.3f} / {k_i:.3f}", "unit": "-"},
        {"item": "Calculated mesh voltage Em", "formula": "ρ × Km × Ki × IG / LM", "value": round(e_mesh, 1), "unit": "V"},
        {"item": "Calculated step voltage Es", "formula": "ρ × Ks × Ki × IG / LS", "value": round(e_step, 1), "unit": "V"},
    ]
    bom = [
        {
            "item": f"Grid conductor — {mat['label']}",
            "specification": f"{cond_area_mm2:.0f} mm² (Ø {selected_cond['diameter_mm']} mm), {cfg.connection_type} joints",
            "quantity": round(lc, 1),
            "unit": "m",
        }
    ]
    if cfg.num_rods > 0:
        bom.append({
            "item": "Vertical ground rods (perimeter/corners)",
            "specification": f"Length {cfg.rod_length_m:g} m each",
            "quantity": cfg.num_rods,
            "unit": "ea",
        })
    if cfg.surface_thickness_m > 0:
        bom.append({
            "item": "Crushed rock / high-resistivity surface layer",
            "specification": f"Thickness {cfg.surface_thickness_m*1000:.0f} mm, ρs ≥ {cfg.surface_resistivity_ohm_m:g} Ω·m",
            "quantity": round(area * cfg.surface_thickness_m, 1),
            "unit": "m³",
        })
    assumptions = [
        "Uniform soil model (single resistivity ρ); no two-layer Wenner inversion.",
        f"Body weight basis = {cfg.body_weight_kg} kg (shock duration ts = fault duration tf = {cfg.fault_duration_s:g} s).",
        f"Grid shape assumed rectangular ({nx}×{ny} conductors, effective spacing D = {d_eff:.2f} m).",
        "No transferred potentials (fences, pipes, telecom cables, cable sheaths) are modeled.",
    ]
    references = [
        "IEEE Std 80-2013 — Guide for Safety in AC Substation Grounding (https://ieccalc.com/standards/ieee-80/)",
        "EngineeringStuffs IEEE 80 reference (https://engineeringstuffs.com/substation-grounding-calculator/)",
        "Relco Electricals IEEE 80 guide (https://relcoelectricals.com/ieee-80-earthing-grid-design/)",
        "SparkShift IEEE 80 touch voltage check (https://sparkshift.app/calculators/ground-grid)",
        "IEEE 80 Table 1 constants & CIGRE SA 2021 temperature limits",
        "Research dossier: research/ground_grid_sizing.md",
    ]
    schedule = [{
        "grid_id": cfg.grid_id,
        "area_m2": area,
        "conductor_mm2": cond_area_mm2,
        "rods": f"{cfg.num_rods} × {cfg.rod_length_m:g} m",
        "rg_ohm": round(rg, 3),
        "em_v": round(e_mesh, 1),
        "etouch_v": round(e_touch_limit, 1),
        "es_v": round(e_step, 1),
        "estep_v": round(e_step_limit, 1),
        "pass": overall_pass,
    }]
    return {
        "module": "ground_grid",
        "disclaimer": DISCLAIMER,
        "inputs": cfg.model_dump(mode="json"),
        "cs_factor": cs,
        "e_touch_limit_v": e_touch_limit,
        "e_step_limit_v": e_step_limit,
        "decrement_factor_df": df,
        "time_constant_ta_s": t_a,
        "max_grid_current_a": i_g_max_a,
        "tm_limit_c": tm_c,
        "min_conductor_mm2": a_min_mm2,
        "min_conductor_kcmil": a_min_kcmil,
        "selected_conductor_mm2": cond_area_mm2,
        "selected_conductor_diameter_mm": float(selected_cond["diameter_mm"]),
        "nx": nx,
        "ny": ny,
        "effective_spacing_m": d_eff,
        "grid_area_m2": area,
        "lc_m": lc,
        "lr_m": lr_total,
        "lt_m": lt,
        "grid_resistance_ohm": rg,
        "gpr_v": gpr,
        "gpr_safe": gpr_safe,
        "km": k_m,
        "ks": k_s,
        "ki": k_i,
        "e_mesh_v": e_mesh,
        "e_step_v": e_step,
        "cond_pass": cond_pass,
        "touch_pass": touch_pass,
        "step_pass": step_pass,
        "pass": overall_pass,
        "schedule": schedule,
        "bom": bom,
        "calculations": calculations,
        "assumptions": assumptions,
        "references": references,
        "warnings": warnings,
    }


calculate_ground_grid = size_ground_grid
