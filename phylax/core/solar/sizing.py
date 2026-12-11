"""Solar PV sizing screen: off-grid (energy balance + design-month) and on-grid.

Off-grid design equations::

    PV_Wp   = E_daily / (PSH_design x eta_system)
    N_panels = ceil(PV_Wp / panel_Wp)
    C_Ah    = E_daily x autonomy_days / (V_sys x DOD x eta_inv x eta_wire)
    N_series = V_sys / V_unit ; N_parallel = ceil(C_Ah / unit_Ah)

On-grid design equations::

    E_year  = P_kWp x H_year x PR
    P_kWp   = E_target / (H_year x PR)
    DC/AC   = P_kWp / P_inv_ac
    Voc_cold = Voc x (1 + beta x (T_min - 25)); Vmp_hot = Vmp x (1 + gamma x (T_cell - 25))
    simple payback = CAPEX / (E_self x import_price + E_feed x feed_tariff)

The off-grid loss budget (soiling, mismatch, wiring, MPPT/controller,
battery round-trip, inverter) is itemized so every efficiency factor is
auditable. On-grid uses a single editable performance ratio plus MPPT
string-window, NEC 690 continuous-current and DC/AC screens.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .irradiance import annual_psh_kwh_per_m2, design_month_psh

CATALOG_DIR = Path(__file__).resolve().parent.parent.parent / "catalogs" / "screening"


def load_solar_catalogs(directory: Path | str = CATALOG_DIR) -> dict[str, Any]:
    """Load panel, inverter, battery and irradiance screening catalogs."""
    directory = Path(directory)
    return {
        name: json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("pv_panels", "pv_inverters", "pv_grid_inverters", "pv_batteries", "irradiance")
    }


class SolarInput(BaseModel):
    """Validated inputs for the solar sizing screen (off-grid or on-grid)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    project_name: str = "Untitled solar project"
    system_type: Literal["off-grid", "on-grid"] = "off-grid"
    daily_energy_wh: float | None = Field(default=None, gt=0, le=100_000_000)
    schedule_loads: list[dict[str, Any]] | None = None
    autonomy_days: float = Field(default=1, gt=0, le=30)
    system_voltage_v: float | None = Field(default=None, gt=0, le=1500)
    panel_model: str = Field(min_length=1)
    inverter_model: str | None = None
    grid_inverter_model: str | None = None
    battery_model: str | None = None
    peak_load_kw: float | None = Field(default=None, gt=0, le=100000)
    loss_soiling: float = Field(default=0.95, gt=0, le=1)
    loss_mismatch: float = Field(default=0.98, gt=0, le=1)
    loss_wiring: float = Field(default=0.98, gt=0, le=1)
    loss_controller: float = Field(default=0.98, gt=0, le=1)
    loss_battery_roundtrip: float = Field(default=0.9, gt=0, le=1)
    inverter_efficiency: float = Field(default=0.94, gt=0, le=1)
    wire_efficiency: float = Field(default=0.98, gt=0, le=1)
    depth_of_discharge: float | None = Field(default=None, gt=0, le=1)
    monthly_psh: list[float] = Field(min_length=1, max_length=12)
    design_month_index: int | None = Field(default=None, ge=0, le=11)
    site_name: str = "Custom site"
    # On-grid sizing and economics.
    annual_consumption_kwh: float | None = Field(default=None, gt=0, le=100_000_000)
    offset_target_pct: float = Field(default=100, gt=0, le=500)
    available_area_m2: float | None = Field(default=None, gt=0, le=10_000_000)
    performance_ratio: float = Field(default=0.80, gt=0, le=1)
    max_dc_ac_ratio: float = Field(default=1.30, gt=0, le=5)
    min_ambient_c: float = Field(default=-10, ge=-60, le=60)
    max_cell_temp_c: float = Field(default=70, ge=-20, le=120)
    self_consumption_ratio: float = Field(default=0.35, ge=0, le=1)
    import_price: float | None = Field(default=None, ge=0, le=1000)
    feed_in_tariff: float | None = Field(default=None, ge=0, le=1000)
    cost_per_kwp: float | None = Field(default=None, ge=0, le=10_000_000)
    fixed_cost: float = Field(default=0, ge=0, le=100_000_000)
    currency: str = "USD"

    @model_validator(mode="after")
    def validate_inputs(self) -> "SolarInput":
        if self.system_type == "off-grid":
            if self.daily_energy_wh is None and not self.schedule_loads:
                raise ValueError("Enter daily energy in Wh/day or a load schedule")
            if self.system_voltage_v is None:
                raise ValueError("System voltage is required off-grid")
            if not self.battery_model or not self.battery_model.strip():
                raise ValueError("Battery model is required off-grid")
            if self.depth_of_discharge is None:
                raise ValueError("Depth of discharge is required off-grid")
        else:
            if self.annual_consumption_kwh is None:
                raise ValueError("Annual consumption is required on-grid")
            if len(self.monthly_psh) != 12:
                raise ValueError("On-grid annual yield needs 12 monthly PSH values")
        if self.daily_energy_wh is not None and self.daily_energy_wh <= 0:
            raise ValueError("Daily energy must be positive")
        if self.schedule_loads:
            for row in self.schedule_loads:
                power = row.get("power_w"); hours = row.get("hours")
                if power is None or hours is None or power < 0 or hours < 0:
                    raise ValueError("Schedule rows need non-negative power_w and hours")
        if self.inverter_model is not None and not self.inverter_model.strip():
            raise ValueError("Inverter model must not be blank")
        if self.grid_inverter_model is not None and not self.grid_inverter_model.strip():
            raise ValueError("Grid inverter model must not be blank")
        if self.design_month_index is not None and len(self.monthly_psh) != 12:
            raise ValueError("Design-month selection needs 12 monthly PSH values")
        return self


def _find(rows: list[dict[str, Any]], model: str, kind: str) -> dict[str, Any]:
    for row in rows:
        if row["model"] == model:
            return row
    raise ValueError(f"Unknown {kind} model: {model}")


def _size_off_grid(cfg: SolarInput, catalogs: dict[str, Any]) -> dict[str, Any]:
    """Run the off-grid solar sizing screen and return JSON-safe results."""
    assert cfg.system_voltage_v is not None and cfg.battery_model and cfg.depth_of_discharge is not None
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

    # Daily demand is AC energy at the load, so the array must also cover the
    # inverter and AC wiring losses (F-1).  Battery round-trip stays on the
    # array side only: the array must produce the extra charge energy, while
    # the battery capacity below is stored (post-loss) energy.
    losses = [("Soiling", cfg.loss_soiling), ("Mismatch", cfg.loss_mismatch),
              ("Array wiring", cfg.loss_wiring), ("Charge controller/MPPT", cfg.loss_controller),
              ("Battery round-trip", cfg.loss_battery_roundtrip),
              ("Inverter", cfg.inverter_efficiency), ("AC wiring", cfg.wire_efficiency)]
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
        "system_type": "off-grid",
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


def _size_on_grid(cfg: SolarInput, catalogs: dict[str, Any]) -> dict[str, Any]:
    """Run the on-grid solar sizing screen: yield, stringing, code and economics."""
    assert cfg.annual_consumption_kwh is not None
    warnings: list[str] = []
    calculations: list[dict[str, Any]] = []

    panel = _find(catalogs["pv_panels"]["panels"], cfg.panel_model, "PV panel")
    panel_wp = float(panel["wp"])
    panel_vmp = float(panel["vmp_v"]); panel_voc = float(panel["voc_v"])
    panel_isc = float(panel["isc_a"])
    beta = float(panel.get("voc_temp_coeff_pct_per_c", -0.27)) / 100.0
    gamma = float(panel.get("power_temp_coeff_pct_per_c", -0.35)) / 100.0

    annual_psh = annual_psh_kwh_per_m2(cfg.monthly_psh)
    calculations.append({"item": "Annual plane-of-array irradiation",
                         "formula": "Sum of monthly PSH x days",
                         "value": annual_psh, "unit": "kWh/m2/yr"})
    warnings.append("Irradiation values are screening data; verify with site solar data (PVGIS, NASA POWER, or measurements).")
    calculations.append({"item": "Performance ratio",
                         "formula": "User screening PR (soiling, mismatch, wiring, inverter, temperature, availability)",
                         "value": cfg.performance_ratio, "unit": "ratio"})
    if not 0.70 <= cfg.performance_ratio <= 0.90:
        warnings.append(f"Performance ratio {cfg.performance_ratio:g} is outside the usual 0.70–0.90 screening band; record the basis.")

    target_kwh = cfg.annual_consumption_kwh * cfg.offset_target_pct / 100.0
    calculations.append({"item": "Target annual yield",
                         "formula": "Annual consumption x offset target",
                         "value": target_kwh, "unit": "kWh/yr"})
    required_kwp = target_kwh / (annual_psh * cfg.performance_ratio)
    calculations.append({"item": "Required array power",
                         "formula": "P_kWp = E_target / (H_year x PR)",
                         "value": required_kwp, "unit": "kWp"})
    required_panels = math.ceil(required_kwp * 1000 / panel_wp - 1e-12)
    area_cap_note = ""
    if cfg.available_area_m2 is not None:
        panel_area = float(panel["width_mm"]) * float(panel["height_mm"]) / 1e6
        max_panels = int(cfg.available_area_m2 // panel_area)
        calculations.append({"item": "Area-limited panel count",
                             "formula": "floor(available area / panel area)",
                             "value": max_panels, "unit": "panels"})
        if max_panels < 1:
            raise ValueError("Available area fits no panel of the selected model")
        if required_panels > max_panels:
            area_cap_note = (f"Available area caps the array at {max_panels} panels "
                             f"({max_panels * panel_wp / 1000:.2f} kWp) instead of the {required_panels} panels needed "
                             f"for the {cfg.offset_target_pct:g}% offset target.")
            warnings.append(area_cap_note)
            required_panels = max_panels
    n_panels = required_panels
    installed_kwp = n_panels * panel_wp / 1000.0
    annual_yield_kwh = installed_kwp * annual_psh * cfg.performance_ratio
    calculations.append({"item": "Panel count", "formula": "N_panels = ceil(P_kWp x 1000 / panel_Wp)",
                         "value": n_panels, "unit": "panels"})
    calculations.append({"item": "Installed array power", "formula": "N_panels x panel_Wp / 1000",
                         "value": installed_kwp, "unit": "kWp"})
    calculations.append({"item": "Expected annual yield", "formula": "E_year = P_kWp x H_year x PR",
                         "value": annual_yield_kwh, "unit": "kWh/yr"})

    grid_models = sorted(catalogs["pv_grid_inverters"]["inverters"], key=lambda r: float(r["ac_kw"]))
    if cfg.grid_inverter_model:
        inverter = _find(catalogs["pv_grid_inverters"]["inverters"], cfg.grid_inverter_model, "grid inverter")
        inverter_basis = "User-selected grid inverter"
    else:
        inverter = next((r for r in grid_models if float(r["ac_kw"]) + 1e-9 >= installed_kwp / cfg.max_dc_ac_ratio), None)
        if inverter is None:
            inverter = grid_models[-1]
            warnings.append(f"Array {installed_kwp:.2f} kWp exceeds the largest screening inverter at the {cfg.max_dc_ac_ratio:g} DC/AC limit; parallel inverters to be engineered.")
        inverter_basis = f"Smallest screening inverter within the {cfg.max_dc_ac_ratio:g} DC/AC limit"
    ac_kw = float(inverter["ac_kw"])
    dc_ac = installed_kwp / ac_kw
    calculations.append({"item": "Grid inverter", "formula": inverter_basis,
                         "value": ac_kw, "unit": "kW AC"})
    calculations.append({"item": "DC/AC ratio", "formula": "P_array_kWp / P_inverter_AC",
                         "value": dc_ac, "unit": "ratio"})
    if dc_ac > cfg.max_dc_ac_ratio + 1e-9:
        warnings.append(f"DC/AC ratio {dc_ac:.2f} exceeds the {cfg.max_dc_ac_ratio:g} screening limit; clipping losses and the inverter datasheet must be reviewed.")
    if cfg.peak_load_kw is not None:
        warnings.append("Peak AC load is recorded only: a grid-tied inverter without storage provides no backup and is not sized from peak load.")

    # MPPT string window with temperature-corrected Voc (cold) and Vmp (hot).
    # The power coefficient stands in for the Vmp coefficient (disclosed
    # approximation); verify stringing against the panel datasheet.
    voc_cold = panel_voc * (1 + beta * (cfg.min_ambient_c - 25))
    vmp_hot = panel_vmp * (1 + gamma * (cfg.max_cell_temp_c - 25))
    calculations.append({"item": "Cold open-circuit voltage per panel",
                         "formula": "Voc x (1 + beta x (T_min - 25))",
                         "value": voc_cold, "unit": "V"})
    calculations.append({"item": "Hot MPP voltage per panel (power-coeff proxy)",
                         "formula": "Vmp x (1 + gamma x (T_cell_max - 25))",
                         "value": vmp_hot, "unit": "V"})
    max_dc_v = float(inverter["max_dc_v"]); mppt_min = float(inverter["mppt_min_v"])
    mppt_max = float(inverter["mppt_max_v"])
    max_n = min(math.floor(max_dc_v / voc_cold + 1e-9), math.floor(mppt_max / panel_vmp + 1e-9))
    min_n = math.ceil(mppt_min / vmp_hot - 1e-9)
    calculations.append({"item": "String length window",
                         "formula": "cold Voc <= max DC and hot Vmp within MPPT window",
                         "value": max_n - min_n + 1 if max_n >= min_n else 0, "unit": "options"})
    string_check: dict[str, Any] = {"voc_cold_v": voc_cold, "vmp_hot_v": vmp_hot,
                                    "min_panels": min_n, "max_panels": max_n,
                                    "passes": True, "detail": ""}
    if max_n < 1 or min_n < 1 or min_n > max_n:
        string_check["passes"] = False
        string_check["detail"] = (f"No string length fits {min_n}..{max_n} panels for {inverter['model']}; "
                                  "change panel, inverter, or temperature assumptions.")
        warnings.append(string_check["detail"])
        n_strings, n_per_string = 0, 0
    elif n_panels < min_n:
        string_check["passes"] = False
        string_check["detail"] = f"Array of {n_panels} panels is shorter than the {min_n}-panel MPPT minimum."
        warnings.append(string_check["detail"])
        n_strings, n_per_string = 1, n_panels
    else:
        n_strings = math.ceil(n_panels / max_n)
        n_per_string = math.ceil(n_panels / n_strings)
        max_strings = int(inverter["mppt_trackers"]) * int(inverter["max_strings_per_tracker"])
        string_check.update({"strings": n_strings, "panels_per_string": n_per_string,
                             "string_voc_cold_v": n_per_string * voc_cold,
                             "string_vmp_hot_v": n_per_string * vmp_hot,
                             "detail": f"{n_strings} string(s) x {n_per_string} panels"})
        if n_per_string < min_n:
            string_check["passes"] = False
            string_check["detail"] += f"; {n_per_string} panels is below the {min_n}-panel MPPT minimum"
            warnings.append(string_check["detail"])
        if n_strings > max_strings:
            string_check["passes"] = False
            string_check["detail"] += f"; {n_strings} strings exceed the {max_strings}-string inverter input limit"
            warnings.append(string_check["detail"])
        tracker_limit_a = float(inverter["max_input_a_per_tracker"])
        string_current_a = panel_isc * 1.25
        if string_current_a > tracker_limit_a + 1e-9:
            string_check["passes"] = False
            string_check["detail"] += (f"; string continuous current {string_current_a:.1f} A exceeds "
                                       f"the {tracker_limit_a:g} A tracker limit")
            warnings.append(string_check["detail"])

    # NEC 690.8 / IEC 62548 continuous-current screens (125% factors).
    pv_source_max_a = panel_isc * 1.25
    pv_conductor_basis_a = pv_source_max_a * 1.25
    phases = int(inverter["output_phases"]); ac_v = float(inverter["output_voltage_v"])
    ac_factor = math.sqrt(3.0) if phases == 3 else 1.0
    inverter_output_a = ac_kw * 1000 / (ac_factor * ac_v)
    inverter_circuit_a = inverter_output_a * 1.25
    calculations.append({"item": "PV source-circuit maximum current (NEC 690.8 screen)",
                         "formula": "Isc x 125%",
                         "value": pv_source_max_a, "unit": "A"})
    calculations.append({"item": "PV conductor/OCPD sizing basis (NEC 690.8 screen)",
                         "formula": "Isc x 125% x 125%",
                         "value": pv_conductor_basis_a, "unit": "A"})
    calculations.append({"item": "Inverter output-circuit sizing basis (125% continuous)",
                         "formula": "P_AC / (phase factor x V) x 125%",
                         "value": inverter_circuit_a, "unit": "A"})
    warnings.append("Circuit-current figures are NEC 690.8 / IEC 62548 screening values (125% continuous factors); conductor, OCPD, disconnect and grounding design must be engineered for the installation.")
    code_checks = {"pv_source_max_a": pv_source_max_a, "pv_conductor_basis_a": pv_conductor_basis_a,
                   "inverter_output_a": inverter_output_a, "inverter_circuit_a": inverter_circuit_a}

    # Self-consumption / feed-in split and simple-payback economics.
    self_kwh = min(annual_yield_kwh * cfg.self_consumption_ratio, cfg.annual_consumption_kwh)
    feed_kwh = annual_yield_kwh - self_kwh
    import_kwh = cfg.annual_consumption_kwh - self_kwh
    self_sufficiency = self_kwh / cfg.annual_consumption_kwh * 100.0
    calculations.append({"item": "Self-consumed energy", "formula": "min(E_year x self-consumption ratio, consumption)",
                         "value": self_kwh, "unit": "kWh/yr"})
    calculations.append({"item": "Feed-in energy", "formula": "E_year - E_self",
                         "value": feed_kwh, "unit": "kWh/yr"})
    economics: dict[str, Any] = {"currency": cfg.currency, "self_kwh": self_kwh,
                                 "feed_kwh": feed_kwh, "import_kwh": import_kwh,
                                 "self_sufficiency_pct": self_sufficiency,
                                 "capex": None, "annual_savings": None, "payback_years": None}
    priced = cfg.import_price is not None and cfg.feed_in_tariff is not None and cfg.cost_per_kwp is not None
    if priced:
        assert cfg.import_price is not None and cfg.feed_in_tariff is not None and cfg.cost_per_kwp is not None
        capex = installed_kwp * cfg.cost_per_kwp + cfg.fixed_cost
        savings = self_kwh * cfg.import_price + feed_kwh * cfg.feed_in_tariff
        payback = capex / savings if savings > 0 else None
        economics.update({"capex": capex, "annual_savings": savings, "payback_years": payback})
        calculations.append({"item": f"Screened CAPEX ({cfg.currency})",
                             "formula": "kWp x cost/kWp + fixed cost",
                             "value": capex, "unit": cfg.currency})
        calculations.append({"item": f"First-year savings ({cfg.currency})",
                             "formula": "E_self x import price + E_feed x feed tariff",
                             "value": savings, "unit": f"{cfg.currency}/yr"})
        if payback is None:
            warnings.append("Annual savings are zero or negative at the entered tariffs; simple payback is undefined.")
        else:
            calculations.append({"item": "Simple payback", "formula": "CAPEX / first-year savings",
                                 "value": payback, "unit": "years"})
            warnings.append(f"Simple payback {payback:.1f} years ignores degradation, discounting, O&M escalation, tariff change and financing; it is a screening value only.")
    else:
        warnings.append("Enter import price, feed-in tariff and cost/kWp for simple-payback screening; energy split is reported without economics.")
    warnings.append("Screening catalogs are generic templates, not manufacturer datasheets; verify panel, inverter and grid-code compliance before procurement.")
    warnings.append("Utility interconnection, metering, anti-islanding, AC/DC disconnects and protection must be engineered for the installation; this screen sizes energy and stringing only.")

    days = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    monthly_yield = [round(installed_kwp * p * d * cfg.performance_ratio, 1)
                     for p, d in zip(cfg.monthly_psh, days)]

    return {
        "inputs": cfg.model_dump(mode="json"),
        "system_type": "on-grid",
        "psh": {"design_month": "Annual", "design_psh": annual_psh / 365,
                "annual_psh": annual_psh, "custom_psh": False,
                "note": "On-grid yield uses annual irradiation, not the design month."},
        "annual_psh": annual_psh, "target_kwh": target_kwh,
        "required_array_wp": required_kwp * 1000, "panel": panel,
        "panel_count": n_panels, "installed_wp": installed_kwp * 1000,
        "installed_kwp": installed_kwp,
        "annual_yield_kwh": annual_yield_kwh, "monthly_yield_kwh": monthly_yield,
        "inverter": inverter, "inverter_check": None, "dc_ac_ratio": dc_ac,
        "string_check": string_check, "code_checks": code_checks,
        "economics": economics,
        "calculations": calculations, "warnings": warnings,
        "bom": [
            {"item": "PV panels", "qty": n_panels, "spec": f"{panel['model']}, {panel_wp:g} Wp each; {installed_kwp:.2f} kWp installed", "unit_price": "", "total": ""},
            {"item": "Mounting structure", "qty": 1, "spec": "Structural and wind design to be engineered", "unit_price": "", "total": ""},
            {"item": "Grid-tied inverter", "qty": 1, "spec": f"{inverter['model']}, {ac_kw:g} kW AC, DC/AC {dc_ac:.2f}", "unit_price": "", "total": ""},
            {"item": "Interconnection & metering", "qty": 1, "spec": "Utility approval, metering, disconnects and protection to be engineered", "unit_price": "", "total": ""},
        ],
        "warning": "Preliminary screening only; manufacturer and engineering verification required.",
    }


def size_solar(cfg: SolarInput, catalogs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the solar sizing screen (off-grid or on-grid) and return JSON-safe results."""
    catalogs = catalogs if catalogs is not None else load_solar_catalogs()
    if cfg.system_type == "on-grid":
        return _size_on_grid(cfg, catalogs)
    return _size_off_grid(cfg, catalogs)
