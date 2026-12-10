"""DC battery charger sizing per IEEE 946 / IEEE 485 methods.

Charger current equation::

    I_charger = (K x C / H) + L_c

K = 1.1 for lead-acid (VRLA/GEL); chemistry-specific screening values are
used for Li-ion and Ni-Cd and are reported as assumptions. The calculated
current is snapped up to the nearest NEMA standard rating (1-200 A, then
100 A intervals).
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ac_input import ac_input_power

NEMA_STANDARD_A = [1, 3, 6, 12, 15, 20, 25, 35, 50, 75, 100, 150, 200]
EFFICIENCY_K = {
    "VRLA/AGM": 1.1, "GEL": 1.1,
    "Li-ion (LiFePO4)": 1.05, "Ni-Cd": 1.2,
}


def snap_to_nema(current_a: float) -> float:
    """Snap a calculated current up to the nearest NEMA standard rating."""
    if current_a <= 0:
        raise ValueError("Current must be positive")
    for rating in NEMA_STANDARD_A:
        if rating + 1e-9 >= current_a:
            return float(rating)
    import math
    return float(math.ceil(current_a / 100.0 - 1e-12) * 100)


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
    calculations.append({"item": "Recharge current component", "formula": "K x C / H",
                         "value": recharge_component, "unit": "A"})
    calculations.append({"item": "Calculated charger current", "formula": "(K x C / H) + L_c",
                         "value": calculated_a, "unit": "A"})
    if cfg.battery_chemistry in ("Li-ion (LiFePO4)", "Ni-Cd"):
        warnings.append(f"K = {k:g} for {cfg.battery_chemistry} is a screening assumption; verify the recharge efficiency with the battery manufacturer.")
    selected_a = snap_to_nema(calculated_a)
    calculations.append({"item": "Selected NEMA standard rating", "formula": "Snap up to NEMA standard current",
                         "value": selected_a, "unit": "A"})
    # Snap-up guarantees selected_a >= calculated_a = recharge + load, so the
    # selected charger always has recharge headroom above the continuous load.
    headroom_a = selected_a - cfg.load_current_a
    actual_hours = k * cfg.battery_ah / headroom_a
    calculations.append({"item": "Actual recharge time at selected rating", "formula": "K x C / (I_selected - L_c)",
                         "value": actual_hours, "unit": "h"})
    if actual_hours > cfg.recharge_hours + 1e-9:
        warnings.append(f"Actual recharge time {actual_hours:.2f} h exceeds the required {cfg.recharge_hours:g} h recharge input; the battery amp-hours or recharge window need review.")
    if cfg.downtime_window_h is not None:
        if actual_hours is None or actual_hours > cfg.downtime_window_h + 1e-9:
            warnings.append(f"Selected {selected_a:g} A charger cannot restore the battery within the {cfg.downtime_window_h:g} h downtime window.")
        else:
            calculations.append({"item": "Downtime window check", "formula": "Actual recharge time <= downtime window",
                                 "value": actual_hours, "unit": "h"})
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
        "actual_recharge_hours": actual_hours,
        "ac": ac,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "Battery charger", "qty": 1, "spec": f"{selected_a:g} A DC at {cfg.dc_voltage_v:g} VDC; {cfg.ac_phases}-phase AC input; efficiency {cfg.efficiency:g}", "unit_price": "", "total": ""},
            {"item": "DC output protection", "qty": 1, "spec": "Rating, poles, interrupting rating and selectivity to be engineered", "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }
