"""DC battery charger sizing per IEEE 946 / IEEE 1115 / IEEE 485 methods.

Charger current equation::

    I_charger = (K x C / H) + L_c

K = 1.1 for lead-acid and 1.4 for nickel-cadmium per IEEE 946 practice;
valve-regulated lead-acid uses the charger-manufacturer industry value 1.15
(Hindle sizing guide); Li-ion uses the screening assumption 1.05, reported
as an assumption. C is the duty-cycle ampere-hours removed and H targets
recharge to about 95% of capacity. The calculated current is snapped up to
the nearest industry-typical frame rating (1-1000 A ladder, then 100 A
intervals); NEMA PE 5 governs utility-charger construction, not this series,
so every selection must be verified against manufacturer offerings.
"""
from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ac_input import ac_input_power

STANDARD_FRAME_A = [1, 3, 6, 12, 16, 20, 25, 30, 40, 50, 75, 100, 125, 150,
                    200, 250, 300, 400, 500, 600, 800, 1000]
EFFICIENCY_K = {
    "VRLA/AGM": 1.15, "GEL": 1.15,
    "Li-ion (LiFePO4)": 1.05, "Ni-Cd": 1.4,
}
K_BASIS = {
    "VRLA/AGM": "VRLA industry value 1.15 (Hindle sizing guide; IEEE 946 lead-acid basis 1.1)",
    "GEL": "VRLA industry value 1.15 (Hindle sizing guide; IEEE 946 lead-acid basis 1.1)",
    "Li-ion (LiFePO4)": "Screening assumption 1.05 — verify recharge efficiency with the battery manufacturer",
    "Ni-Cd": "IEEE 946 / IEEE 1115 practice 1.4",
}


def snap_to_standard(current_a: float) -> float:
    """Snap a calculated current up to the nearest industry-typical frame rating."""
    if (isinstance(current_a, bool) or not isinstance(current_a, (int, float))
            or not math.isfinite(current_a) or current_a <= 0):
        raise ValueError("Current must be finite and positive")
    for rating in STANDARD_FRAME_A:
        if rating >= current_a:
            return float(rating)
    return float(math.ceil(current_a / 100.0) * 100)


class ChargerInput(BaseModel):
    """Validated inputs for the DC charger sizing screen."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    project_name: str = "Untitled charger project"
    dc_voltage_v: float = Field(gt=0, le=1000)
    load_current_a: float = Field(default=0, ge=0, le=100000)
    battery_ah: float = Field(gt=0, le=1000000)
    battery_chemistry: Literal["VRLA/AGM", "GEL", "Li-ion (LiFePO4)", "Ni-Cd"] = "VRLA/AGM"
    battery_model: str | None = None
    recharge_hours: float = Field(gt=0, le=1000)
    downtime_window_h: float | None = Field(default=None, gt=0, le=1000)
    efficiency: float = Field(default=0.88, gt=0, lt=1)
    ac_phases: Literal[1, 3] = 3
    ac_voltage_v: float = Field(default=400, gt=0, le=20000)
    ac_input_pf: float = Field(default=0.85, gt=0, le=1)

    @model_validator(mode="after")
    def validate_inputs(self) -> "ChargerInput":
        if self.battery_model is not None and not self.battery_model.strip():
            raise ValueError("Battery model must not be blank")
        return self


def size_charger(cfg: ChargerInput) -> dict[str, Any]:
    """Run the DC charger sizing screen and return JSON-safe results."""
    warnings: list[str] = []
    calculations: list[dict[str, Any]] = []
    k = EFFICIENCY_K[cfg.battery_chemistry]
    recharge_component = k * cfg.battery_ah / cfg.recharge_hours
    calculated_a = recharge_component + cfg.load_current_a
    calculations.append({"item": "Recharge efficiency factor", "formula": K_BASIS[cfg.battery_chemistry],
                         "value": k, "unit": "ratio"})
    calculations.append({"item": "Recharge current component", "formula": "K x C / H",
                         "value": recharge_component, "unit": "A"})
    calculations.append({"item": "Calculated charger current", "formula": "(K x C / H) + L_c",
                         "value": calculated_a, "unit": "A"})
    if cfg.battery_chemistry == "Li-ion (LiFePO4)":
        warnings.append(f"K = {k:g} for {cfg.battery_chemistry} is a screening assumption; verify the recharge efficiency with the battery manufacturer.")
    warnings.append("C should be the duty-cycle ampere-hours removed; the entered battery Ah is conservative when the duty removes less. H targets recharge to about 95% of capacity per IEEE 946 practice.")
    if cfg.recharge_hours < 8:
        warnings.append(f"Recharge window {cfg.recharge_hours:g} h is below the usual 8 h minimum; short windows demand excessive current — verify with the battery manufacturer.")
    elif cfg.recharge_hours > 24:
        warnings.append(f"Recharge window {cfg.recharge_hours:g} h exceeds the usual 8–24 h screening band; record the operating basis.")
    selected_a = snap_to_standard(calculated_a)
    calculations.append({"item": "Selected frame rating", "formula": "Snap up to industry-typical frame current; verify manufacturer offerings",
                         "value": selected_a, "unit": "A"})
    snap_margin_pct = (selected_a - calculated_a) / calculated_a * 100
    calculations.append({"item": "Frame snap-up margin", "formula": "(I_selected - I_calculated) / I_calculated",
                         "value": snap_margin_pct, "unit": "%"})
    if snap_margin_pct > 25:
        warnings.append(f"Frame snap-up adds {snap_margin_pct:.0f}% above the calculated {calculated_a:g} A; if excessive, revisit the recharge target H or verify intermediate manufacturer ratings.")
    if selected_a > cfg.battery_ah / 4:
        warnings.append(
            f"Selected charger frame capacity ({selected_a:g} A; not actual charging current) exceeds one quarter "
            f"of the entered {cfg.battery_ah:g} Ah battery under a 4:1 industry screening guideline. "
            "This is not a battery charge-acceptance limit; verify the manufacturer's maximum charge current, "
            "charger regulation/filtering and actual duty current."
        )
    # Snap-up guarantees selected_a >= calculated_a = recharge + load, so the
    # selected charger always has recharge headroom above the continuous load.
    headroom_a = selected_a - cfg.load_current_a
    theoretical_hours = k * cfg.battery_ah / headroom_a
    calculations.append({"item": "Theoretical recharge time at selected rating", "formula": "K x C / (I_selected - L_c), constant current, no taper",
                         "value": theoretical_hours, "unit": "h"})
    warnings.append("Theoretical recharge time is optimistic: actual recharge runs longer because charging current tapers as battery voltage rises.")
    if cfg.downtime_window_h is not None:
        if cfg.downtime_window_h < cfg.recharge_hours:
            warnings.append(f"Downtime window {cfg.downtime_window_h:g} h is shorter than the recharge target H = {cfg.recharge_hours:g} h; the window check below is against the window, not H.")
        if theoretical_hours > cfg.downtime_window_h:
            warnings.append(f"Selected {selected_a:g} A charger cannot restore the battery within the {cfg.downtime_window_h:g} h downtime window (constant-current basis, before taper).")
        else:
            calculations.append({"item": "Downtime window check", "formula": "Theoretical recharge time <= downtime window",
                                 "value": theoretical_hours, "unit": "h"})
    ac = ac_input_power(dc_voltage_v=cfg.dc_voltage_v, charger_current_a=selected_a,
                        efficiency=cfg.efficiency, ac_phases=cfg.ac_phases,
                        ac_voltage_v=cfg.ac_voltage_v, ac_input_pf=cfg.ac_input_pf)
    calculations.append({"item": "DC output power", "formula": "V_dc x I_selected",
                         "value": ac["dc_power_w"], "unit": "W"})
    calculations.append({"item": "AC input power", "formula": ac["formula"],
                         "value": ac["ac_power_w"], "unit": "W"})
    calculations.append({"item": "AC input current", "formula": "P_ac / (phase factor x V_ac x PF_ac)",
                         "value": ac["ac_current_a"], "unit": "A"})
    warnings.append(ac["note"])
    return {
        "inputs": cfg.model_dump(mode="json"),
        "efficiency_factor_k": k,
        "recharge_component_a": recharge_component,
        "calculated_current_a": calculated_a,
        "selected_current_a": selected_a,
        "theoretical_recharge_hours": theoretical_hours,
        "ac": ac,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "Battery charger", "qty": 1, "spec": f"{selected_a:g} A DC at {cfg.dc_voltage_v:g} VDC; {cfg.ac_phases}-phase AC input; efficiency {cfg.efficiency:g}", "unit_price": "", "total": ""},
            {"item": "DC output protection", "qty": 1, "spec": "Rating, poles, interrupting rating and selectivity to be engineered", "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }
