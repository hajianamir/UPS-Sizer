"""Off-grid solar PV sizing screen (energy balance + design-month method).

Design equations::

    PV_Wp   = E_daily / (PSH_design x eta_system)
    N_panels = ceil(PV_Wp / panel_Wp)
    C_Ah    = E_daily x autonomy_days / (V_sys x DOD x eta_inverter x eta_wire)
    N_series = V_sys / V_unit ; N_parallel = ceil(C_Ah / unit_Ah)

The loss budget (soiling, mismatch, wiring, MPPT/controller, battery
round-trip, inverter) is itemized so every efficiency factor is auditable.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .irradiance import design_month_psh

CATALOG_DIR = Path(__file__).resolve().parent.parent.parent / "catalogs" / "screening"


def load_solar_catalogs(directory: Path | str = CATALOG_DIR) -> dict[str, Any]:
    """Load panel, inverter, battery and irradiance screening catalogs."""
    directory = Path(directory)
    return {
        name: json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("pv_panels", "pv_inverters", "pv_batteries", "irradiance")
    }


class SolarInput(BaseModel):
    """Validated inputs for the off-grid solar sizing screen."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    project_name: str = "Untitled solar project"
    daily_energy_wh: float | None = Field(default=None, gt=0, le=100_000_000)
    schedule_loads: list[dict[str, Any]] | None = None
    autonomy_days: float = Field(default=1, gt=0, le=30)
    system_voltage_v: float = Field(gt=0, le=1500)
    panel_model: str = Field(min_length=1)
    inverter_model: str | None = None
    battery_model: str = Field(min_length=1)
    peak_load_kw: float | None = Field(default=None, gt=0, le=100000)
    loss_soiling: float = Field(default=0.95, gt=0, le=1)
    loss_mismatch: float = Field(default=0.98, gt=0, le=1)
    loss_wiring: float = Field(default=0.98, gt=0, le=1)
    loss_controller: float = Field(default=0.98, gt=0, le=1)
    loss_battery_roundtrip: float = Field(default=0.9, gt=0, le=1)
    inverter_efficiency: float = Field(default=0.94, gt=0, le=1)
    wire_efficiency: float = Field(default=0.98, gt=0, le=1)
    depth_of_discharge: float = Field(gt=0, le=1)
    monthly_psh: list[float] = Field(min_length=1, max_length=12)
    design_month_index: int | None = Field(default=None, ge=0, le=11)
    site_name: str = "Custom site"

    @model_validator(mode="after")
    def validate_inputs(self) -> "SolarInput":
        if self.daily_energy_wh is None and not self.schedule_loads:
            raise ValueError("Enter daily energy in Wh/day or a load schedule")
        if self.daily_energy_wh is not None and self.daily_energy_wh <= 0:
            raise ValueError("Daily energy must be positive")
        if self.schedule_loads:
            for row in self.schedule_loads:
                power = row.get("power_w"); hours = row.get("hours")
                if power is None or hours is None or power < 0 or hours < 0:
                    raise ValueError("Schedule rows need non-negative power_w and hours")
        if self.inverter_model is not None and not self.inverter_model.strip():
            raise ValueError("Inverter model must not be blank")
        if self.design_month_index is not None and len(self.monthly_psh) != 12:
            raise ValueError("Design-month selection needs 12 monthly PSH values")
        return self


def _find(rows: list[dict[str, Any]], model: str, kind: str) -> dict[str, Any]:
    for row in rows:
        if row["model"] == model:
            return row
    raise ValueError(f"Unknown {kind} model: {model}")


def size_solar(cfg: SolarInput, catalogs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the off-grid solar sizing screen and return JSON-safe results."""
    catalogs = catalogs if catalogs is not None else load_solar_catalogs()
    warnings: list[str] = []
    calculations: list[dict[str, Any]] = []

    panel = _find(catalogs["pv_panels"]["panels"], cfg.panel_model, "PV panel")
    battery = _find(catalogs["pv_batteries"]["batteries"], cfg.battery_model, "battery")
    inverter = _find(catalogs["pv_inverters"]["inverters"], cfg.inverter_model, "inverter") if cfg.inverter_model else None

    if cfg.daily_energy_wh is not None:
        daily_wh = float(cfg.daily_energy_wh)
        energy_basis = "User-entered daily energy"
    else:
        daily_wh = sum(float(r["power_w"]) * float(r["hours"]) for r in (cfg.schedule_loads or []))
        if daily_wh <= 0:
            raise ValueError("Load schedule totals zero energy")
        energy_basis = "Sum of schedule rows (power x hours)"
    calculations.append({"item": "Daily energy demand", "formula": energy_basis,
                         "value": daily_wh, "unit": "Wh/day"})

    psh = design_month_psh(monthly_psh=cfg.monthly_psh, month_index=cfg.design_month_index)
    design_psh = float(psh["design_psh"])
    calculations.append({"item": f"Design-month PSH ({psh['design_month']})",
                         "formula": "Worst/monthly plane-of-array irradiation",
                         "value": design_psh, "unit": "kWh/m2/day"})
    warnings.append(f"{psh['note']} Verify with site solar data (PVGIS, NASA POWER, or measurements).")

    losses = [("Soiling", cfg.loss_soiling), ("Mismatch", cfg.loss_mismatch),
              ("Array wiring", cfg.loss_wiring), ("Charge controller/MPPT", cfg.loss_controller),
              ("Battery round-trip", cfg.loss_battery_roundtrip)]
    eta_system = 1.0
    for name, factor in losses:
        eta_system *= factor
        calculations.append({"item": f"Loss budget: {name}", "formula": "Screening efficiency factor",
                             "value": factor, "unit": "ratio"})
    calculations.append({"item": "System efficiency (array to usable AC energy basis)",
                         "formula": "Product of loss factors", "value": eta_system, "unit": "ratio"})

    pv_wp = daily_wh / (design_psh * eta_system)
    calculations.append({"item": "Required array STC power", "formula": "PV_Wp = E_daily / (PSH_design x eta_system)",
                         "value": pv_wp, "unit": "Wp"})
    panel_wp = float(panel["wp"])
    n_panels = math.ceil(pv_wp / panel_wp - 1e-12)
    installed_wp = n_panels * panel_wp
    calculations.append({"item": "Panel count", "formula": "N_panels = ceil(PV_Wp / panel_Wp)",
                         "value": n_panels, "unit": "panels"})
    daily_produced_wh = installed_wp * design_psh * eta_system
    surplus_wh = daily_produced_wh - daily_wh
    calculations.append({"item": "Design-month daily production", "formula": "Installed Wp x PSH x eta_system",
                         "value": daily_produced_wh, "unit": "Wh/day"})

    usable_wh = daily_wh * cfg.autonomy_days
    battery_ah = usable_wh / (cfg.system_voltage_v * cfg.depth_of_discharge * cfg.inverter_efficiency * cfg.wire_efficiency)
    calculations.append({"item": "Required battery capacity",
                         "formula": "C_Ah = E_daily x autonomy / (V_sys x DOD x eta_inv x eta_wire)",
                         "value": battery_ah, "unit": "Ah"})
    unit_v = float(battery["voltage_v"]); unit_ah = float(battery["capacity_ah"])
    if abs(cfg.system_voltage_v / unit_v - round(cfg.system_voltage_v / unit_v)) > 1e-6:
        raise ValueError(f"System voltage {cfg.system_voltage_v:g} V is not a multiple of unit voltage {unit_v:g} V")
    n_series = int(round(cfg.system_voltage_v / unit_v))
    n_parallel = math.ceil(battery_ah / unit_ah - 1e-12)
    calculations.append({"item": "Battery series count", "formula": "V_sys / V_unit",
                         "value": n_series, "unit": "units"})
    calculations.append({"item": "Battery parallel strings", "formula": "ceil(C_Ah / unit_Ah)",
                         "value": n_parallel, "unit": "strings"})
    installed_kwh = n_series * n_parallel * unit_v * unit_ah / 1000.0
    usable_kwh = installed_kwh * cfg.depth_of_discharge
    if cfg.depth_of_discharge > float(battery.get("max_dod", 1.0)) + 1e-9:
        warnings.append(f"DOD {cfg.depth_of_discharge:g} exceeds the {battery['model']} screening limit {battery.get('max_dod')}; verify cycle life with the datasheet.")
    if cfg.autonomy_days < 1:
        warnings.append("Autonomy below 1 day leaves no full cloudy-day reserve; confirm the operating premise with the owner.")

    inverter_check: dict[str, Any] | None = None
    if inverter is not None:
        cont_kw = float(inverter["continuous_kva"])
        inverter_check = {"model": inverter["model"], "continuous_kva": cont_kw,
                          "dc_input_v": inverter["dc_input_v"], "efficiency": inverter["efficiency"]}
        if cfg.peak_load_kw is not None:
            inverter_check["peak_load_kw"] = cfg.peak_load_kw
            inverter_check["passes"] = cfg.peak_load_kw <= cont_kw + 1e-9
            calculations.append({"item": "Peak load vs inverter continuous rating",
                                 "formula": "Peak kW <= inverter continuous kVA",
                                 "value": cfg.peak_load_kw, "unit": "kW"})
            if not inverter_check["passes"]:
                warnings.append(f"Peak load {cfg.peak_load_kw:g} kW exceeds inverter continuous rating {cont_kw:g} kVA.")
        if abs(float(inverter["dc_input_v"]) - cfg.system_voltage_v) > 1e-6:
            warnings.append(f"Inverter DC input {inverter['dc_input_v']} V differs from system voltage {cfg.system_voltage_v:g} V; verify compatibility.")
    elif cfg.peak_load_kw is not None:
        warnings.append("No inverter selected: peak-load screening was skipped.")

    if surplus_wh < -1e-6:
        warnings.append("Rounded array output falls short of daily demand; increase panel count.")
    warnings.append("Screening catalogs are generic templates, not manufacturer datasheets; verify panel, inverter, and battery datasheets before procurement.")

    monthly_production = [round(installed_wp * p * eta_system, 1) for p in cfg.monthly_psh]

    return {
        "inputs": cfg.model_dump(mode="json"),
        "daily_energy_wh": daily_wh, "psh": psh,
        "system_efficiency": eta_system,
        "required_array_wp": pv_wp, "panel": panel,
        "panel_count": n_panels, "installed_wp": installed_wp,
        "daily_produced_wh": daily_produced_wh, "daily_surplus_wh": surplus_wh,
        "monthly_production_wh": monthly_production,
        "battery": battery, "required_battery_ah": battery_ah,
        "battery_series": n_series, "battery_parallel": n_parallel,
        "battery_units": n_series * n_parallel,
        "installed_battery_kwh": installed_kwh, "usable_battery_kwh": usable_kwh,
        "inverter": inverter, "inverter_check": inverter_check,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "PV panels", "qty": n_panels, "spec": f"{panel['model']}, {panel_wp:g} Wp each; {installed_wp:g} Wp installed", "unit_price": "", "total": ""},
            {"item": "Mounting structure", "qty": 1, "spec": "Structural and wind design to be engineered", "unit_price": "", "total": ""},
            {"item": "Charge controller", "qty": 1, "spec": "MPPT rating and PV string configuration to be engineered", "unit_price": "", "total": ""},
            {"item": "Batteries", "qty": n_series * n_parallel, "spec": f"{battery['model']}, {n_series}S x {n_parallel}P; {installed_kwh:.2f} kWh installed", "unit_price": "", "total": ""},
            {"item": "Off-grid inverter", "qty": 1, "spec": inverter["model"] if inverter else "To be selected", "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }
