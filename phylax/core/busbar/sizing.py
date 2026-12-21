"""Busbar sizing screening engine (IEC 61439-1 / DIN 43671 / IEC 60865-1).

Checks continuous current-carrying capacity with derating (ambient, temperature
rise, parallel bars, orientation, enclosure), short-circuit adiabatic thermal
withstand (A >= I*sqrt(t)/k), and IEC 60865-1 electrodynamic peak force &
simplified beam bending stress.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalogs" / "busbars.json"
DISCLAIMER = "Preliminary engineering screen – not for installation, procurement, protection settings, or certification."

BusbarMaterial = Literal["copper", "aluminium"]
Orientation = Literal["edge", "flat"]
EnclosureType = Literal["open_air", "ventilated", "sealed"]
FaultType = Literal["three_phase", "two_phase"]
KMode = Literal["conservative", "tabulated", "calculated"]
SpanModel = Literal["single_span", "multi_span"]


class BusbarInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Busbar sizing"
    busbar_id: str = "BB-001"
    material: BusbarMaterial = "copper"
    rated_current_a: float = Field(default=1000.0, gt=0, le=20000)
    ambient_temp_c: float = Field(default=35.0, ge=-20, le=70)
    max_operating_temp_c: float = Field(default=65.0, ge=40, le=140)
    bars_per_phase: Literal[1, 2, 3, 4] = 1
    orientation: Orientation = "edge"
    enclosure: EnclosureType = "ventilated"
    short_circuit_ka: float = Field(default=35.0, gt=0, le=200)
    fault_duration_s: float = Field(default=1.0, gt=0.01, le=10.0)
    xr_ratio: float = Field(default=10.0, ge=0.1, le=100)
    fault_type: FaultType = "three_phase"
    phase_spacing_mm: float = Field(default=100.0, gt=10, le=1000)
    support_span_mm: float = Field(default=400.0, gt=50, le=3000)
    span_model: SpanModel = "single_span"
    k_mode: KMode = "conservative"
    max_sc_temp_c: float | None = Field(default=None, gt=80, le=400)


@lru_cache(maxsize=1)
def load_busbar_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _adiabatic_k(mat: dict, theta_i: float, theta_f: float) -> float:
    qc = float(mat["qc_j_m3_k"])
    alpha = float(mat["alpha_20"])
    rho = float(mat["rho_20_ohm_m"])
    # Output in A*sqrt(s)/mm^2 -> multiply m^2 constant by 1e-6
    k_m2 = math.sqrt((qc / (alpha * rho)) * math.log((1.0 + alpha * theta_f) / (1.0 + alpha * theta_i)))
    return k_m2 * 1e-6


def size_busbar(cfg: BusbarInput, catalog: dict | None = None) -> dict:
    """Select smallest standard rectangular busbar meeting ampacity, thermal SC, and mechanical stress."""
    data = catalog or load_busbar_catalog()
    mat = data["materials"][cfg.material]
    bars = data["bars"]
    kn = float(data["parallel_bar_factors"][str(cfg.bars_per_phase)])

    # Continuous derating factors
    temp_rise = max(1.0, cfg.max_operating_temp_c - cfg.ambient_temp_c)
    k_temp = min(1.35, math.sqrt(temp_rise / 30.0))
    k_orient = 1.0 if cfg.orientation == "edge" else 0.85
    k_encl = {"open_air": 1.0, "ventilated": 0.85, "sealed": 0.75}[cfg.enclosure]
    total_derating = kn * k_temp * k_orient * k_encl
    amp_scale = float(mat["ampacity_scale"])

    # Short-circuit thermal withstand (adiabatic)
    theta_f = cfg.max_sc_temp_c if cfg.max_sc_temp_c is not None else float(mat["default_max_sc_temp_c"])
    theta_i = cfg.max_operating_temp_c
    if theta_f <= theta_i:
        raise ValueError("max_sc_temp_c must exceed max_operating_temp_c")
    k_tab = float(mat["k_tab"])
    k_calc = _adiabatic_k(mat, theta_i, theta_f)
    if cfg.k_mode == "tabulated":
        k_used = k_tab
    elif cfg.k_mode == "calculated":
        k_used = k_calc
    else:
        k_used = min(k_tab, k_calc)

    i_sc_a = cfg.short_circuit_ka * 1000.0
    a_min_sc_mm2 = i_sc_a * math.sqrt(cfg.fault_duration_s) / k_used

    # Electrodynamic peak force (IEC 60909-0 kappa + IEC 60865-1)
    kappa = 1.02 + 0.98 * math.exp(-3.0 / cfg.xr_ratio)
    i_peak_a = kappa * math.sqrt(2.0) * i_sc_a
    i_peak_ka = i_peak_a / 1000.0
    a_spacing_m = cfg.phase_spacing_mm / 1000.0
    span_m = cfg.support_span_mm / 1000.0

    f_2p_n_m = 0.2 * (i_peak_ka ** 2) / a_spacing_m
    phase_factor = (math.sqrt(3.0) / 2.0) if cfg.fault_type == "three_phase" else 1.0
    f_line_n_m = f_2p_n_m * phase_factor
    f_span_n = f_line_n_m * span_m
    beta = 1.0 if cfg.span_model == "single_span" else 0.73
    yield_mpa = float(mat["yield_mpa"])

    evaluated = []
    chosen = None
    for row in bars:
        w_mm = float(row["width_mm"])
        t_mm = float(row["thickness_mm"])
        area_bar = float(row["area_mm2"])
        total_area = area_bar * cfg.bars_per_phase
        i_base = float(row["cu_rating_a"]) * amp_scale
        i_derated = cfg.bars_per_phase * i_base * total_derating
        meets_amp = i_derated >= cfg.rated_current_a
        meets_sc = total_area >= a_min_sc_mm2

        # Weak-axis section modulus (bending perpendicular to wide face w across thickness t)
        w_eff_mm3 = cfg.bars_per_phase * (w_mm * t_mm ** 2) / 6.0
        # sigma = beta * F_span (N) * span (mm) / (8 * W_eff (mm^3)) -> N/mm^2 = MPa
        sigma_mpa = beta * f_span_n * cfg.support_span_mm / (8.0 * w_eff_mm3)
        meets_mech = sigma_mpa <= yield_mpa
        max_span_m = math.sqrt((8.0 * (w_eff_mm3 * 1e-9) * (yield_mpa * 1e6)) / (beta * f_line_n_m))
        max_span_mm = max_span_m * 1000.0

        # Final post-fault temperature (exact exponential inversion)
        alpha = float(mat["alpha_20"])
        rho = float(mat["rho_20_ohm_m"])
        qc = float(mat["qc_j_m3_k"])
        area_m2 = total_area * 1e-6
        exponent = (alpha * rho / qc) * ((i_sc_a ** 2 * cfg.fault_duration_s) / (area_m2 ** 2))
        theta_post_sc = ((1.0 + alpha * theta_i) * math.exp(min(exponent, 50.0)) - 1.0) / alpha

        entry = {
            "label": f"{cfg.bars_per_phase}× {row['label']}",
            "bar_label": row["label"],
            "width_mm": w_mm,
            "thickness_mm": t_mm,
            "total_area_mm2": total_area,
            "derated_rating_a": i_derated,
            "ampacity_util_pct": 100.0 * cfg.rated_current_a / i_derated,
            "stress_mpa": sigma_mpa,
            "max_span_mm": max_span_mm,
            "theta_post_sc_c": theta_post_sc,
            "meets_amp": meets_amp,
            "meets_sc": meets_sc,
            "meets_mech": meets_mech,
            "fits_all": meets_amp and meets_sc and meets_mech,
        }
        evaluated.append(entry)
        if chosen is None and entry["fits_all"]:
            chosen = entry

    selected = chosen or evaluated[-1]
    all_pass = chosen is not None
    weight_kg_m_3p = 3.0 * (selected["total_area_mm2"] * 1e-6) * float(mat["density_kg_m3"])

    warnings = [DISCLAIMER]
    warnings.append("DIN 43671 base ratings are screening values; IEC 61439-1/-2 type-tested switchboard assembly ratings always govern.")
    if not all_pass:
        warnings.append(
            f"No single catalog selection ({cfg.bars_per_phase} bar/phase, span {cfg.support_span_mm:g} mm) passes all checks. "
            "Increase bars per phase, reduce support span, or increase phase spacing."
        )
    if not selected["meets_amp"]:
        warnings.append(f"Derated continuous rating ({selected['derated_rating_a']:.0f} A) is below rated current ({cfg.rated_current_a:g} A).")
    if not selected["meets_sc"]:
        warnings.append(f"Physical area ({selected['total_area_mm2']:.0f} mm²) is below adiabatic minimum ({a_min_sc_mm2:.1f} mm²).")
    if not selected["meets_mech"]:
        warnings.append(
            f"Bending stress ({selected['stress_mpa']:.1f} MPa) exceeds {mat['label']} yield screening limit ({yield_mpa:g} MPa). "
            f"Max allowable span for this bar ≈ {selected['max_span_mm']:.0f} mm."
        )
    if cfg.fault_duration_s > 5.0:
        warnings.append("Fault duration > 5 s exceeds adiabatic validity limit; heat dissipation must be modeled.")
    if cfg.max_operating_temp_c - cfg.ambient_temp_c > 70.0:
        warnings.append("Temperature rise > 70 K exceeds IEC 61439-1 Table 6 limit for bolted joints/connections (70 K); lowest terminal limit governs.")
    if cfg.bars_per_phase > 1:
        warnings.append("Multiple parallel bars assume mechanical spacer clamping for uniform fault-force sharing.")

    calculations = [
        {"item": "Derating factor (kn × kT × ko × ke)", "formula": f"{kn:.2f} × {k_temp:.3f} × {k_orient:.2f} × {k_encl:.2f}", "value": round(total_derating, 3), "unit": "-"},
        {"item": "Selected derated rating", "formula": "n × I_base × derating", "value": round(selected["derated_rating_a"], 1), "unit": "A"},
        {"item": "Adiabatic constant k (used)", "formula": f"{cfg.k_mode} (tab={k_tab:.0f}, calc={k_calc:.1f})", "value": round(k_used, 1), "unit": "A√s/mm²"},
        {"item": "Min SC thermal area", "formula": "I_sc × √t / k", "value": round(a_min_sc_mm2, 1), "unit": "mm²"},
        {"item": "Selected physical area", "formula": "n × w × t", "value": selected["total_area_mm2"], "unit": "mm²"},
        {"item": "Post-fault temperature (est.)", "formula": "Adiabatic exponential", "value": round(selected["theta_post_sc_c"], 1), "unit": "°C"},
        {"item": "Peak factor κ (IEC 60909-0)", "formula": "1.02 + 0.98·e^(-3/(X/R))", "value": round(kappa, 3), "unit": "-"},
        {"item": "Peak short-circuit current ip", "formula": "κ × √2 × I_sc", "value": round(i_peak_ka, 2), "unit": "kA"},
        {"item": "Electromagnetic force / length", "formula": f"0.2 × ip² / a × {phase_factor:.3f}", "value": round(f_line_n_m, 1), "unit": "N/m"},
        {"item": "Total force per support span", "formula": "F' × span", "value": round(f_span_n, 1), "unit": "N"},
        {"item": "Bending stress σm", "formula": "β × F_m × l / (8 × W_eff)", "value": round(selected["stress_mpa"], 1), "unit": "MPa"},
        {"item": "Max allowable support span", "formula": "√(8·W·Rp0.2 / (β·F'))", "value": round(selected["max_span_mm"], 0), "unit": "mm"},
    ]
    bom = [
        {
            "item": f"Main 3-phase busbar — {mat['label']} {selected['label']}",
            "specification": f"Derated {selected['derated_rating_a']:.0f} A; phase spacing {cfg.phase_spacing_mm:g} mm",
            "quantity": 3.0,
            "unit": "m per m run",
        },
        {
            "item": "Busbar mass (3 phases combined)",
            "specification": "Estimated material weight per metre of run",
            "quantity": round(weight_kg_m_3p, 2),
            "unit": "kg/m",
        },
    ]
    assumptions = [
        "Base continuous ratings per DIN 43671 (35 °C ambient, 65 °C bar, bare copper, vertical edge, still air).",
        "Aluminium rating scaled at 0.78× copper screening ratio; verify DIN 43670 manufacturer data.",
        f"Adiabatic assumption valid for fault duration ≤ 5 s (entered: {cfg.fault_duration_s:g} s).",
        f"Mechanical bending checked conservatively against yield Rp0.2 = {yield_mpa:g} MPa (no plasticity factor q).",
    ]
    references = [
        "IEC 61439-1 Cl. 10.9 & 10.10 (secondary summary: https://powerfabric.org/blog/iec-61439-busbar-sizing-for-lv-switchboards-how-to-calculate-thermal-limits-short-circuit-withstand-and-spacing)",
        "IEC 60865-1 electromagnetic force & mechanical withstand (https://payapress.com/busbar-short-circuit-withstand-and-mechanical-strength/)",
        "DIN 43671 copper busbar ratings (https://ilfproducts.co.uk/copper-busbar-current-rating-chart/)",
        "Busbar adiabatic k & beam stress notes (https://www.getzenquery.com/tools/bus-bar-sizing-calculator/)",
        "Research dossier: research/busbar_sizing.md",
    ]
    schedule = [{
        "busbar_id": cfg.busbar_id,
        "material": cfg.material,
        "selection": selected["label"],
        "derated_a": round(selected["derated_rating_a"], 1),
        "area_mm2": selected["total_area_mm2"],
        "min_sc_area_mm2": round(a_min_sc_mm2, 1),
        "stress_mpa": round(selected["stress_mpa"], 1),
        "yield_mpa": yield_mpa,
        "max_span_mm": round(selected["max_span_mm"], 0),
        "pass": all_pass,
    }]
    return {
        "module": "busbar",
        "disclaimer": DISCLAIMER,
        "inputs": cfg.model_dump(mode="json"),
        "selected_label": selected["label"],
        "selected_bar_width_mm": selected["width_mm"],
        "selected_bar_thickness_mm": selected["thickness_mm"],
        "selected_area_mm2": selected["total_area_mm2"],
        "derated_rating_a": selected["derated_rating_a"],
        "ampacity_util_pct": selected["ampacity_util_pct"],
        "derating_factor": total_derating,
        "k_tab": k_tab,
        "k_calc": k_calc,
        "k_used": k_used,
        "min_sc_area_mm2": a_min_sc_mm2,
        "theta_post_sc_c": selected["theta_post_sc_c"],
        "kappa": kappa,
        "peak_current_ka": i_peak_ka,
        "force_per_m_n": f_line_n_m,
        "force_per_span_n": f_span_n,
        "stress_mpa": selected["stress_mpa"],
        "yield_mpa": yield_mpa,
        "max_span_mm": selected["max_span_mm"],
        "weight_kg_m_3p": weight_kg_m_3p,
        "meets_amp": selected["meets_amp"],
        "meets_sc": selected["meets_sc"],
        "meets_mech": selected["meets_mech"],
        "pass": all_pass,
        "sizing_curve": evaluated,
        "schedule": schedule,
        "bom": bom,
        "calculations": calculations,
        "assumptions": assumptions,
        "references": references,
        "warnings": warnings,
    }


calculate_busbar = size_busbar
