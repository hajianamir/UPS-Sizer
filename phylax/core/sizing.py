"""Integrated, auditable UPS and battery screening engine.

All outputs are preliminary engineering estimates.  Manufacturer discharge
tables are used when the requested duration is bracketed; otherwise the engine
falls back to a clearly labelled energy/Peukert screen rather than inventing a
manufacturer runtime.
"""
from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .battery import (
    BatteryModel, ieee485_required_ah, ieee485_section_sizing,
    peukert_effective_capacity, string_configuration,
)
from .charger import battery_charge_limit_screen, charger_check
from .redundancy import modules_needed
from .standards import (
    DOD_LIMITS, END_VOLTAGE_PER_CELL, PULSE_CHARACTERISTICS,
    dc_bus_voltage, efficiency_at_load, recommended_string_voltage,
    temperature_assessment,
)
from .ups import input_current, output_current, pulse_characteristics, suggest_frame_size, validate_topology
from .ups_sizing import UPSProduct, UPSRequirements, size_ups
from .ventilation import ventilation_screen


class DutySection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    load_kva: float = Field(gt=0)
    duration_min: float = Field(gt=0)


class SizingInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, validate_assignment=True)

    project_name: str = "Untitled UPS project"
    load_kva: float = Field(gt=0, le=100000)
    output_power_factor: float = Field(gt=0, le=1)
    input_phases: Literal[1, 3] = 3
    output_phases: Literal[1, 3] = 3
    input_voltage: float = Field(gt=0, le=2000)
    output_voltage: float = Field(gt=0, le=2000)
    frequency_hz: float = Field(default=50, gt=0, le=400)
    industrial: bool = False
    load_type: Literal["it", "mixed", "inductive"] = "it"
    topology: Literal["transformerless", "transformer-based", "line-interactive", "offline"] = "transformerless"
    iec_class: Literal["VFI", "VI", "VFD"] = "VFI"
    pulses: Literal[6, 12, 18] = 6
    redundancy: Literal["N", "N+1", "N+2", "2N", "2(N+1)"] = "N"
    module_kva: float = Field(gt=0)
    # Optional requirements-based UPS selection.  None preserves the legacy
    # explicit-module workflow used by existing project files and API callers.
    ups_requirements: UPSRequirements | None = None
    autonomy_hours: int = Field(default=0, ge=0, le=1000)
    autonomy_minutes: int = Field(default=30, ge=0, le=59)
    chemistry: str
    battery_model: str
    custom_block_voltage: float | None = Field(default=None, gt=0)
    custom_block_ah: float | None = Field(default=None, gt=0)
    custom_capacity_rating_hours: float | None = Field(default=None, gt=0)
    series_blocks: int = Field(default=0, ge=0, le=1000)
    sizing_method: Literal["auto", "manufacturer-power", "energy-peukert", "energy-linear", "ieee485-duty-cycle"] = "auto"
    inverter_efficiency: float = Field(gt=0, le=1)
    ac_efficiency: float = Field(gt=0, le=1)
    input_power_factor: float = Field(gt=0, le=1)
    dc_min_voltage: float = Field(gt=0)
    dc_max_voltage: float = Field(gt=0)
    end_voltage_per_cell: float = Field(gt=0)
    max_charge_voltage_per_cell: float = Field(gt=0)
    aging_factor: float = Field(default=1.25, ge=1)
    design_margin: float = Field(default=1.10, ge=1)
    ambient_temp_c: float = Field(default=25, ge=-50, le=80)
    temperature_factor_override: float | None = Field(default=None, gt=0)
    peukert_override: float | None = Field(default=None, ge=1, le=2)
    charger_current_a: float = Field(default=20, gt=0)
    recharge_downtime_h: float = Field(default=24, gt=0)
    room_volume_m3: float | None = Field(default=None, gt=0)
    gassing_current_ma_per_ah: float | None = Field(default=None, ge=0)
    annual_operating_hours: float = Field(default=8760, gt=0, le=8784)
    duty_cycle: list[DutySection] = Field(default_factory=list)
    kt_factors: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def cross_validate(self) -> "SizingInput":
        if self.autonomy_hours * 60 + self.autonomy_minutes <= 0:
            raise ValueError("Backup autonomy must be greater than zero; enter hours and/or minutes")
        if self.dc_max_voltage <= self.dc_min_voltage:
            raise ValueError("Inverter maximum DC voltage must exceed minimum DC voltage")
        if self.max_charge_voltage_per_cell <= self.end_voltage_per_cell:
            raise ValueError("Maximum charge voltage must exceed end-of-discharge voltage")
        if self.custom_capacity_rating_hours is not None and self.custom_block_ah is None:
            raise ValueError("Custom capacity rating duration requires a custom block Ah value")
        if self.duty_cycle:
            duty_minutes = math.fsum(section.duration_min for section in self.duty_cycle)
            autonomy_minutes = self.autonomy_hours * 60 + self.autonomy_minutes
            if (duty_minutes < autonomy_minutes
                    or (duty_minutes > autonomy_minutes
                        and not math.isclose(duty_minutes, autonomy_minutes, abs_tol=1e-6))):
                raise ValueError("Duty-cycle durations must add up to the requested autonomy")
        return self

    @property
    def autonomy_total_minutes(self) -> float:
        return float(self.autonomy_hours * 60 + self.autonomy_minutes)

    @property
    def autonomy_hours_decimal(self) -> float:
        return self.autonomy_total_minutes / 60.0

    @property
    def autonomy_label(self) -> str:
        return f"{self.autonomy_hours} h {self.autonomy_minutes:02d} min"


class SizingError(ValueError):
    """Critical configuration error with a user-facing explanation."""


def _interpolate_power(rows: list[dict[str, float]], runtime_min: float, cutoff: float) -> tuple[float | None, str]:
    # Cutoff is a condition of the manufacturer datum, not an interpolated
    # variable. Near-but-higher cutoff data could overstate available power.
    matching = [r for r in rows if r["end_voltage_per_cell"] == cutoff]
    if not matching:
        return None, "No manufacturer power row at the requested end voltage"
    matching = sorted(matching, key=lambda r: r["runtime_minutes"])
    for row in matching:
        if row["runtime_minutes"] == runtime_min:
            return row["watts_per_block"], "Exact manufacturer power datum"
    if runtime_min < matching[0]["runtime_minutes"] or runtime_min > matching[-1]["runtime_minutes"]:
        return None, f"Runtime {runtime_min:g} min is outside published power range {matching[0]['runtime_minutes']:g}–{matching[-1]['runtime_minutes']:g} min"
    for low, high in zip(matching, matching[1:]):
        if low["runtime_minutes"] <= runtime_min <= high["runtime_minutes"]:
            fraction = math.log(runtime_min / low["runtime_minutes"]) / math.log(high["runtime_minutes"] / low["runtime_minutes"])
            watts = math.exp(math.log(low["watts_per_block"]) + fraction * (math.log(high["watts_per_block"]) - math.log(low["watts_per_block"])))
            return watts, "Log-log interpolation between manufacturer power rows"
    return None, "No usable manufacturer power datum"


def _runtime_at_load(installed_ah: float, string_voltage: float, dod: float,
                     full_load_power_w: float, load_fraction: float, exponent: float,
                     rated_hours: float, correction: float) -> float:
    """Solve the Peukert/energy runtime equation by bisection (hours).

    Both sides are DC energy: usable battery Wh versus P_dc x t, where P_dc
    already includes inverter efficiency.  No second efficiency factor is
    applied (F-2: a former x-efficiency term under-predicted runtime ~8%).
    """
    power = full_load_power_w * load_fraction
    if power <= 0:
        return math.inf

    def delivered(hours: float) -> float:
        return installed_ah * peukert_effective_capacity(1.0, rated_hours, hours, exponent) * string_voltage * dod / correction

    low, high = 1e-6, 10000.0
    if delivered(high) > power * high:
        return high
    for _ in range(80):
        mid = (low + high) / 2
        if delivered(mid) > power * mid:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def estimate_discharge_curve(*, runtime_hours: float, string_voltage: float, cells: int,
                             chemistry: str, end_voltage_per_cell: float, points: int = 81) -> list[dict[str, float]]:
    """Conceptual voltage trace for visualization only; not manufacturer data."""
    if runtime_hours <= 0 or string_voltage <= 0 or cells <= 0 or points < 2:
        raise ValueError("Invalid discharge curve parameters")
    start_vpc = 3.32 if chemistry == "Li-ion (LiFePO4)" else (1.42 if chemistry == "Ni-Cd" else 2.08)
    start_v = min(string_voltage, cells * start_vpc)
    end_v = cells * end_voltage_per_cell
    if end_v >= start_v:
        start_v = end_v * 1.05
    curve = []
    for index in range(points):
        fraction = index / (points - 1)
        if chemistry == "Li-ion (LiFePO4)":
            shape = fraction ** 0.65
        else:
            shape = fraction ** 2.2
        voltage = end_v + (start_v - end_v) * (1 - shape)
        curve.append({"minutes": runtime_hours * 60 * fraction, "voltage_v": voltage})
    return curve


def estimate_charge_curve(*, string_voltage: float, cells: int, chemistry: str,
                          float_vpc: float, max_charge_vpc: float, recharge_hours: float) -> list[dict[str, float]]:
    if recharge_hours <= 0:
        raise ValueError("Recharge time must be positive")
    float_v, max_v = cells * float_vpc, cells * max_charge_vpc
    # Conceptual depiction only (F-9): bulk rise from a recovering discharged
    # voltage just under float, one absorption hold, then float.  No second
    # equalize excursion after absorption — VRLA/AGM must not be equalized.
    start = min(string_voltage, float_v * 0.97)
    if chemistry in ("GEL", "Li-ion (LiFePO4)"):
        # No equalize stage; absorption is controlled by the manufacturer/BMS.
        stages = [(0, start), (recharge_hours * 0.08, max_v), (recharge_hours * 0.82, max_v), (recharge_hours, float_v)]
    else:
        stages = [(0, start), (recharge_hours * 0.05, max_v), (recharge_hours * 0.82, max_v), (recharge_hours, float_v)]
    return [{"hours": hour, "voltage_v": voltage} for hour, voltage in stages]


def _inrush_energy_screen(config: SizingInput, *, string_voltage: float,
                          correction: float, dod: float) -> dict[str, Any]:
    """Screen startup energy separately from the autonomy capacity result.

    The larger of autonomy capacity and standalone startup-energy capacity is
    used. A startup that overlaps a specific autonomy sequence should be
    represented in the duty-cycle tab so the time ordering is not double-counted.
    """
    req = config.ups_requirements
    duties = [] if req is None else req.inrush_duties
    events: list[dict[str, Any]] = []
    for duty in duties:
        p_dc_w = duty["kw"] * 1000.0 / config.inverter_efficiency
        energy_wh = p_dc_w * duty["duration_s"] / 3600.0
        required_ah = energy_wh * correction / (string_voltage * dod)
        events.append({
            "source": "inrush",
            "name": duty["name"],
            "aggregate_current_a": duty["aggregate_current_a"],
            "duration_s": duty["duration_s"],
            "power_factor": duty["power_factor"],
            "output_kva": duty["kva"],
            "output_kw": duty["kw"],
            "dc_power_w": p_dc_w,
            "energy_wh": energy_wh,
            "energy_required_ah": required_ah,
        })
    return {
        "events": events,
        "event_count": len(events),
        "max_output_kva": max((event["output_kva"] for event in events), default=0.0),
        "max_output_kw": max((event["output_kw"] for event in events), default=0.0),
        "max_dc_power_w": max((event["dc_power_w"] for event in events), default=0.0),
        "max_energy_wh": max((event["energy_wh"] for event in events), default=0.0),
        "max_energy_required_ah": max((event["energy_required_ah"] for event in events), default=0.0),
        "warning": (
            "Startup energy is screened as a standalone event. Use the duty-cycle profile when startup "
            "overlaps a defined autonomy sequence; high-rate discharge and DC protection still require manufacturer data."
        ),
    }


def _inrush_operating_screen(config: SizingInput, battery: BatteryModel, *,
                             n_series: int, n_parallel: int, string_voltage: float,
                             end_string_v: float, installed_ah: float, block_ah: float,
                             energy_screen: dict[str, Any]) -> dict[str, Any]:
    """Add DC current, rate, voltage-sag and exact-current-evidence screens."""
    result = dict(energy_screen)
    result["events"] = []
    events: list[dict[str, Any]] = []
    minimum_parallel_from_evidence = 0
    for energy_event in energy_screen["events"]:
        event = dict(energy_event)
        dc_current_total_a = event["dc_power_w"] / end_string_v
        dc_current_per_string_a = dc_current_total_a / n_parallel
        # Series blocks do not multiply Ah: one string has the Ah capacity of
        # a single block. Dividing by whole-bank Ah would understate C-rate by
        # the number of parallel strings.
        c_rate = dc_current_per_string_a / block_ah
        resistance_mohm = battery.internal_resistance_mohm
        if resistance_mohm is None:
            voltage_drop_v = None
            terminal_voltage_v = None
            resistance_basis = "Unknown — catalog internal resistance not supplied"
        else:
            string_resistance_ohm = n_series * resistance_mohm / 1000.0
            voltage_drop_v = dc_current_per_string_a * string_resistance_ohm
            terminal_voltage_v = end_string_v - voltage_drop_v
            resistance_basis = "Catalog per-block internal resistance; approximate ohmic screen only"
        duration_min = event["duration_s"] / 60.0
        current_matches = [row for row in battery.discharge_current_rows
                           if row.runtime_minutes == duration_min
                           and row.end_voltage_per_cell == config.end_voltage_per_cell]
        if len(current_matches) == 1:
            published_current_a = current_matches[0].current_a
            current_status = ("within_exact_published_current_point"
                              if published_current_a >= dc_current_per_string_a
                              else "below_exact_published_current_point")
            minimum_parallel_from_evidence = max(
                minimum_parallel_from_evidence,
                math.ceil(dc_current_total_a / published_current_a),
            )
            current_evidence = current_matches[0].model_dump()
        else:
            published_current_a = None
            current_status = "unknown"
            current_evidence = None
        event.update({
            "dc_current_a": dc_current_total_a,
            "dc_current_per_string_a": dc_current_per_string_a,
            "c_rate_per_string_h1": c_rate,
            "voltage_drop_v": voltage_drop_v,
            "estimated_terminal_voltage_v": terminal_voltage_v,
            "internal_resistance_basis": resistance_basis,
            "high_rate_current_status": current_status,
            "published_current_a": published_current_a,
            "current_evidence": current_evidence,
        })
        events.append(event)
    result.update({
        "events": events,
        "max_dc_current_a": max((event["dc_current_a"] for event in events), default=0.0),
        "max_dc_current_per_string_a": max((event["dc_current_per_string_a"] for event in events), default=0.0),
        "max_c_rate_per_string_h1": max((event["c_rate_per_string_h1"] for event in events), default=0.0),
        "max_voltage_drop_v": max((event["voltage_drop_v"] for event in events if event["voltage_drop_v"] is not None), default=None),
        "minimum_parallel_strings_from_current_evidence": minimum_parallel_from_evidence,
        "all_exact_current_evidence_available": bool(events) and all(event["high_rate_current_status"] != "unknown" for event in events),
        "kw_overload_evidence_note": (
            "UPS kVA overload evidence does not establish a separate kW overload curve; "
            "catalog load_kw_percent is required when a transient exceeds surviving continuous kW."
        ),
    })
    return result


def calculate_sizing(config: SizingInput, battery: BatteryModel,
                     ups_products: list[UPSProduct] | None = None) -> dict[str, Any]:
    """Run the complete screening calculation and return JSON-safe results.

    Battery autonomy calculations intentionally use the original protected load:
    adding UPS growth or redundancy cannot silently change completed battery
    demand. Explicit startup/inrush events are a separate battery duty and are
    screened for energy, DC current, C-rate and approximate voltage sag.
    """
    if battery.chemistry != config.chemistry:
        raise SizingError(f"Selected battery is {battery.chemistry}, but configuration chemistry is {config.chemistry}")
    block_voltage = config.custom_block_voltage or battery.nominal_voltage
    block_ah = config.custom_block_ah or battery.rated_ah
    cells_per_block = battery.cells_per_block
    if block_voltage <= 0 or block_ah <= 0:
        raise SizingError("Battery block voltage and capacity must be positive")

    warnings: list[str] = []
    if battery.data_status != "manufacturer-transcribed":
        warnings.append(f"Battery record is {battery.data_status.replace('-', ' ')}; obtain manufacturer-approved data before procurement.")
    if config.custom_block_voltage or config.custom_block_ah:
        warnings.append("Custom block ratings override the catalog record; verify voltage, capacity and chemistry compatibility.")
    if math.isclose(config.end_voltage_per_cell, END_VOLTAGE_PER_CELL[config.chemistry], abs_tol=1e-9):
        warnings.append("End voltage uses the bundled chemistry default; confirm the selected manufacturer's UPS cutoff.")
    if config.iec_class == "VFI" and config.topology != "transformerless":
        warnings.append("VFI is a performance classification, not proof of topology; confirm the manufacturer's IEC 62040-3 declaration.")
    if config.iec_class != "VFI":
        warnings.append(f"IEC {config.iec_class} does not provide VFI voltage/frequency independence; confirm load tolerance.")
    warnings.extend(validate_topology(config.topology == "transformer-based", config.industrial, config.load_type))

    end_vpc = config.end_voltage_per_cell
    max_vpc = config.max_charge_voltage_per_cell
    dc_min, dc_max = config.dc_min_voltage, config.dc_max_voltage
    n_min = max(1, math.ceil(dc_min / (cells_per_block * end_vpc)))
    n_max = math.floor(dc_max / (cells_per_block * max_vpc))
    if n_max < n_min:
        raise SizingError(
            f"No integer series count satisfies the DC window {dc_min:g}–{dc_max:g} V with "
            f"{end_vpc:g} V/cell cutoff and {max_vpc:g} V/cell charge limit. Verify the inverter DC window and battery chemistry."
        )
    suggested_v = recommended_string_voltage(dc_bus_voltage(config.input_voltage, config.input_phases), block_voltage)
    suggested_n = round(suggested_v / block_voltage)
    if not n_min <= suggested_n <= n_max:
        warnings.append(
            f"The heuristic {suggested_v:g} V battery-string suggestion ({suggested_n} blocks) is outside "
            f"the entered inverter DC window's feasible {n_min}–{n_max} block range; the automatic choice "
            "is clamped to a feasible series count. Confirm the UPS manufacturer's actual battery window."
        )
    n_series = config.series_blocks or min(n_max, max(n_min, suggested_n))
    if not n_min <= n_series <= n_max:
        raise SizingError(f"Series blocks must be between {n_min} and {n_max} to satisfy end-discharge and maximum charge voltages")
    string_voltage = n_series * block_voltage
    total_cells = n_series * cells_per_block
    end_string_v = total_cells * end_vpc
    max_string_v = total_cells * max_vpc
    if end_string_v < dc_min or max_string_v > dc_max:
        raise SizingError("Battery end-discharge or maximum charge voltage is outside the inverter DC window")

    output_power_w = config.load_kva * 1000 * config.output_power_factor
    battery_power_w = output_power_w / config.inverter_efficiency
    autonomy_h = config.autonomy_hours_decimal
    temp = temperature_assessment(config.ambient_temp_c, config.chemistry, config.temperature_factor_override)
    warnings.append(temp["warning"])
    if temp["heat_warning"]:
        warnings.append(temp["heat_warning"])
    exponent = config.peukert_override or battery.peukert_exponent
    correction = config.aging_factor * temp["factor"] * config.design_margin
    dod = DOD_LIMITS[config.chemistry]
    method_used = config.sizing_method
    manufacturer_result: dict[str, Any] | None = None

    energy = ieee485_required_ah(
        output_power_w, autonomy_h, string_voltage, config.chemistry,
        temp_c=config.ambient_temp_c, design_margin=config.design_margin,
        inverter_efficiency=config.inverter_efficiency, aging_factor=config.aging_factor,
        temperature_factor=temp["factor"],
    )
    energy_required_ah = energy["required_ah"]
    peukert_fraction = peukert_effective_capacity(1.0, battery.rated_hours, autonomy_h, exponent)
    # Peukert is calibrated near the nameplate rate; far outside that range the
    # extrapolation is unreliable. Clamp the credit to +10% for long, slow
    # discharges and the floor to 5% for very high rates so the screen cannot
    # invent capacity the datasheet never shows. Any clamp is disclosed.
    raw_peukert_fraction = peukert_fraction
    peukert_fraction = max(0.05, min(1.10, peukert_fraction))
    if not math.isclose(peukert_fraction, raw_peukert_fraction):
        warnings.append(
            f"Peukert extrapolation {raw_peukert_fraction:.3f} is outside the 0.05–1.10 screening range and was "
            f"clamped to {peukert_fraction:.3f}; verify high/low-rate capability against manufacturer discharge data."
        )
    rate_adjusted_ah = energy_required_ah / peukert_fraction

    duty_result: dict[str, Any] | None = None
    if config.sizing_method == "ieee485-duty-cycle" or config.duty_cycle:
        sections = []
        for section in config.duty_cycle:
            section_power_w = section.load_kva * 1000 * config.output_power_factor / config.inverter_efficiency
            sections.append({"current_a": section_power_w / string_voltage, "duration_h": section.duration_min / 60,
                             "load_kva": section.load_kva, "duration_min": section.duration_min})
        if config.kt_factors:
            factors = {float(key) / 60.0: float(value) for key, value in config.kt_factors.items()}
            duty_result = ieee485_section_sizing(
                sections, factors, temperature_factor=temp["factor"],
                design_margin=config.design_margin, aging_factor=config.aging_factor,
            )
            required_ah = duty_result["required_ah"]
            method_used = "ieee485-duty-cycle"
            warnings.append("IEEE 485 duty-cycle result depends entirely on user-supplied manufacturer Kt factors; verify every cumulative duration and cutoff.")
            warnings.append("Duty-cycle section currents are derived at nominal string voltage; actual current rises as terminal voltage sags, so confirm the profile against manufacturer data.")
        else:
            section_energy_ah = math.fsum(
                (s["load_kva"] * 1000 * config.output_power_factor / config.inverter_efficiency) * s["duration_h"]
                for s in sections
            ) / (string_voltage * dod)
            required_ah = section_energy_ah * correction
            duty_result = {"required_ah": required_ah, "method": "section energy screen", "sections": sections}
            warnings.append("Duty cycle uses an energy screen because no Kt factors were supplied; this is not the full IEEE 485 manufacturer-factor method.")
    elif config.sizing_method == "manufacturer-power" or (
        config.sizing_method == "auto" and battery.constant_power_rows
    ):
        watts, basis = _interpolate_power(
            [row.model_dump() for row in battery.constant_power_rows], config.autonomy_total_minutes, end_vpc
        )
        if watts is None:
            if config.sizing_method == "manufacturer-power":
                raise SizingError(basis + ". Choose energy/Peukert screening or import the required manufacturer datum.")
            warnings.append(basis + "; falling back to energy/Peukert screening.")
            required_ah = rate_adjusted_ah
            method_used = "energy-peukert"
        else:
            watts_per_string = n_series * watts
            corrected_power = battery_power_w * correction
            strings = max(1, math.ceil(corrected_power / watts_per_string))
            required_ah = strings * block_ah
            manufacturer_result = {
                "watts_per_block": watts, "watts_per_string": watts_per_string,
                "corrected_power_w": corrected_power, "parallel_strings": strings,
                "basis": basis, "runtime_minutes": config.autonomy_total_minutes,
                "table_reference_temperature_c": battery.reference_temperature_c,
                "source_url": battery.source_url, "source_revision": battery.source_revision,
            }
            method_used = "manufacturer-power"
            if basis == "Log-log interpolation between manufacturer power rows":
                warnings.append(
                    "Selected runtime is between published manufacturer power rows; log-log interpolation is an estimate, "
                    "not an exact manufacturer test point. Confirm the interpolated capacity with the battery manufacturer."
                )
            if not math.isclose(battery.reference_temperature_c, 25.0):
                warnings.append(f"Manufacturer power table is referenced to {battery.reference_temperature_c:g} C; verify temperature correction before use.")
    elif config.sizing_method == "energy-linear":
        required_ah = energy_required_ah
        method_used = "energy-linear"
        warnings.append("Linear energy sizing does not account for discharge-rate capability; use only as a cross-check.")
    else:
        required_ah = rate_adjusted_ah
        method_used = "energy-peukert"
        warnings.append("Peukert/energy sizing is an approximation, not a manufacturer runtime guarantee.")

    autonomy_required_ah = required_ah
    inrush_energy = _inrush_energy_screen(
        config, string_voltage=string_voltage, correction=correction, dod=dod,
    )
    inrush_capacity_governs = inrush_energy["max_energy_required_ah"] > required_ah
    if inrush_capacity_governs:
        warnings.append(
            f"Standalone startup-energy screen ({inrush_energy['max_energy_required_ah']:.2f} Ah) governs "
            f"over the autonomy-method capacity ({required_ah:.2f} Ah); represent overlapping startup duty in the duty-cycle profile."
        )
        required_ah = inrush_energy["max_energy_required_ah"]

    config_strings = string_configuration(required_ah, block_ah, block_voltage, string_voltage)
    n_parallel = config_strings["n_parallel"]
    total_blocks = config_strings["total_blocks"]
    installed_ah = config_strings["total_ah_installed"]
    if manufacturer_result:
        # Manufacturer power sizing may require more strings than the Ah cross-check.
        n_parallel = max(n_parallel, manufacturer_result["parallel_strings"])
        total_blocks = n_series * n_parallel
        installed_ah = n_parallel * block_ah
    capacity_margin_pct = (installed_ah / required_ah - 1) * 100
    inrush = _inrush_operating_screen(
        config, battery, n_series=n_series, n_parallel=n_parallel,
        string_voltage=string_voltage, end_string_v=end_string_v,
        installed_ah=installed_ah, block_ah=block_ah, energy_screen=inrush_energy,
    )
    inrush["capacity_governs"] = inrush_capacity_governs
    inrush["autonomy_method_required_ah"] = autonomy_required_ah
    inrush["capacity_increment_ah"] = max(0.0, inrush_energy["max_energy_required_ah"] - autonomy_required_ah)
    evidence_parallel = inrush["minimum_parallel_strings_from_current_evidence"]
    if evidence_parallel > n_parallel:
        warnings.append(
            f"Parallel strings increased from {n_parallel} to {evidence_parallel} to meet exact catalog "
            "high-rate discharge-current evidence for an inrush event."
        )
        n_parallel = evidence_parallel
        total_blocks = n_series * n_parallel
        installed_ah = n_parallel * block_ah
        capacity_margin_pct = (installed_ah / required_ah - 1) * 100
        if manufacturer_result:
            manufacturer_result["parallel_strings"] = n_parallel

    runtimes_min = {
        str(load): _runtime_at_load(
            installed_ah, string_voltage, dod, battery_power_w,
            load / 100.0, exponent, battery.rated_hours, correction,
        ) * 60
        for load in (25, 50, 75, 100)
    }
    if runtimes_min["100"] < config.autonomy_total_minutes:
        # Manufacturer power data and the Peukert cross-check are different
        # models.  Round up conservatively rather than silently failing autonomy.
        original_parallel = n_parallel
        while runtimes_min["100"] < config.autonomy_total_minutes and n_parallel < 10000:
            n_parallel += 1
            total_blocks = n_series * n_parallel
            installed_ah = n_parallel * block_ah
            runtimes_min["100"] = _runtime_at_load(
                installed_ah, string_voltage, dod, battery_power_w,
                1.0, exponent, battery.rated_hours, correction,
            ) * 60
        if n_parallel != original_parallel:
            warnings.append("Parallel strings were increased so the independent Peukert runtime cross-check also meets the requested autonomy.")
            if manufacturer_result:
                manufacturer_result["parallel_strings"] = n_parallel
        capacity_margin_pct = (installed_ah / required_ah - 1) * 100
        runtimes_min = {
            str(load): _runtime_at_load(
                installed_ah, string_voltage, dod, battery_power_w,
                load / 100.0, exponent, battery.rated_hours, correction,
            ) * 60
            for load in (25, 50, 75, 100)
        }
    if runtimes_min["100"] < config.autonomy_total_minutes:
        raise SizingError("Selected installation does not meet the requested autonomy under the screening model")
    inrush = _inrush_operating_screen(
        config, battery, n_series=n_series, n_parallel=n_parallel,
        string_voltage=string_voltage, end_string_v=end_string_v,
        installed_ah=installed_ah, block_ah=block_ah, energy_screen=inrush_energy,
    )
    inrush["capacity_governs"] = inrush_capacity_governs
    inrush["autonomy_method_required_ah"] = autonomy_required_ah
    inrush["capacity_increment_ah"] = max(0.0, inrush_energy["max_energy_required_ah"] - autonomy_required_ah)
    if inrush["event_count"]:
        warnings.append(inrush["warning"])
        if not inrush["all_exact_current_evidence_available"]:
            warnings.append("One or more inrush events lack exact manufacturer high-rate discharge-current data at the event duration and cutoff; battery current capability remains unknown.")
        for event in inrush["events"]:
            if event["power_factor"] < 0.8:
                warnings.append(
                    f"Inrush event '{event['name']}' has startup PF {event['power_factor']:g}: the DC current screen is an "
                    "average (real-power) value and peak/ripple current is substantially higher at low PF; verify BMS limits, "
                    "fuses, cables and connectors against manufacturer peak data."
                )
        for event in inrush["events"]:
            if event["estimated_terminal_voltage_v"] is not None and event["estimated_terminal_voltage_v"] < dc_min:
                warnings.append(
                    f"Inrush event '{event['name']}' has an approximate ohmic terminal voltage "
                    f"{event['estimated_terminal_voltage_v']:.1f} V below the inverter DC minimum {dc_min:g} V; "
                    "increase parallel strings or verify manufacturer high-rate data."
                )
    config_strings = string_configuration(required_ah, block_ah, block_voltage, string_voltage)
    config_strings.update({"n_parallel": n_parallel, "total_blocks": total_blocks,
                           "total_ah_installed": installed_ah,
                           "installed_capacity_margin_pct": capacity_margin_pct})
    discharge_curve = estimate_discharge_curve(
        runtime_hours=runtimes_min["100"] / 60, string_voltage=string_voltage,
        cells=total_cells, chemistry=config.chemistry, end_voltage_per_cell=end_vpc,
    )

    capacity_rating_hours = (
        config.custom_capacity_rating_hours if config.custom_block_ah is not None else battery.rated_hours
    )
    charger = charger_check(
        installed_ah, config.charger_current_a, config.recharge_downtime_h,
        capacity_rating_hours=capacity_rating_hours,
    )
    charger["battery_max_charge_current"] = battery_charge_limit_screen(
        config.charger_current_a, battery.max_charge_current_a, n_parallel,
    )
    if charger["battery_max_charge_current"]["warning"]:
        warnings.append(charger["battery_max_charge_current"]["warning"])
    # Ideal C/I floor only (F-10): no charging efficiency, no taper. The UI
    # records available current after simultaneous DC loads; battery temperature
    # and the product charge profile remain manufacturer-specific.
    charger["theoretical_minimum_recharge_h"] = installed_ah / max(config.charger_current_a, 1e-9)
    charger["actual_recharge_time"] = "Unknown — manufacturer charge profile and taper required"
    if charger["warning"]:
        warnings.append(charger["warning"])
    if not math.isclose(charger["recharge_time_h"], 24.0) and charger["recharge_time_h"] <= config.recharge_downtime_h:
        warnings.append("The 1.2C/I recharge value is only a screening estimate; actual recharge is longer because current tapers.")
    charge_curve = estimate_charge_curve(
        string_voltage=string_voltage, cells=total_cells, chemistry=config.chemistry,
        float_vpc=battery.float_voltage_per_cell, max_charge_vpc=max_vpc,
        recharge_hours=max(charger["recharge_time_h"], 1.0),
    )

    ventilation = ventilation_screen(
        chemistry=config.chemistry, total_cells=total_blocks * cells_per_block,
        block_capacity_ah=block_ah, room_volume_m3=config.room_volume_m3,
        gassing_current_ma_per_ah=config.gassing_current_ma_per_ah,
    )
    if ventilation["warning"]:
        warnings.append(ventilation["warning"])

    ups_selection: dict[str, Any] | None = None
    if config.ups_requirements is not None:
        try:
            ups_selection = size_ups(config.ups_requirements, ups_products)
        except ValueError as exc:
            raise SizingError(f"UPS requirements could not be satisfied: {exc}") from exc
        selected = ups_selection["selected"]
        # Loading is based on required design demand, not installed nameplate.
        ups_load_kva = config.ups_requirements.design_kva
        module_kva = float(selected["module_kva"])
        redundancy_scheme = config.ups_requirements.redundancy
        topology = selected.get("topology", ups_selection["suggested_topology"])
        iec_class = config.ups_requirements.required_iec_class
        pulses = int(ups_selection["suggested_pulses"])
        frame = module_kva
        redundancy = modules_needed(ups_load_kva, module_kva, redundancy_scheme)
        if redundancy_scheme != "N" and redundancy["overload"]:
            raise SizingError("Post-failure design load exceeds continuous module capacity")
        warnings.extend(ups_selection["warnings"])
        calculations_prefix = [
            {"item": "UPS design apparent power", "formula": "S_design = S_load × (1 + growth margin)", "value": config.ups_requirements.design_kva, "unit": "kVA"},
            {"item": "UPS design active power", "formula": "P_design = S_design × output power factor", "value": config.ups_requirements.design_kw, "unit": "kW"},
            {"item": "Selected UPS module", "formula": "requirements-based frame/product screen", "value": module_kva, "unit": "kVA"},
            {"item": "Selected UPS module kW", "formula": "frame/product continuous kW rating", "value": float(selected.get("module_kw", 0)), "unit": "kW"},
            {"item": "Installed UPS capacity", "formula": "total modules × module kVA", "value": redundancy["total_modules"] * module_kva, "unit": "kVA"},
            {"item": "Governing frame capacity", "formula": "kVA or kW, whichever needs more base modules", "value": ups_selection["screen"].get("governing_capacity", ""), "unit": ""},
            {"item": "Frame site-derating factor", "formula": "altitude factor × temperature factor (generic screen)", "value": ups_selection["screen"].get("site_derating", {}).get("combined_factor", 1.0), "unit": "×"},
        ]
    else:
        module_kva = config.module_kva
        ups_load_kva = config.load_kva
        redundancy_scheme = config.redundancy
        topology = config.topology
        iec_class = config.iec_class
        pulses = config.pulses
        redundancy = modules_needed(config.load_kva, config.module_kva, config.redundancy)
        if config.redundancy != "N" and redundancy["overload"]:
            raise SizingError("Post-failure load exceeds continuous module capacity; increase module rating or redundancy")
        try:
            frame = suggest_frame_size(config.load_kva)
        except ValueError:
            frame = None
            warnings.append("Load exceeds the bundled frame list; enter a manufacturer frame rating.")
        calculations_prefix = []
    if redundancy_scheme == "N":
        warnings.append("N has no redundant UPS capacity: a single module failure is an outage; post-failure survival is not provided.")

    out_current = output_current(ups_load_kva, config.output_voltage, config.output_phases)
    in_current = input_current(ups_load_kva, config.input_voltage, config.input_phases,
                               config.input_power_factor, output_pf=config.output_power_factor,
                               efficiency=config.ac_efficiency)
    pulse = pulse_characteristics(pulses)
    load_fraction = ups_load_kva / (redundancy["total_modules"] * module_kva)
    efficiency = efficiency_at_load(load_fraction, topology == "transformer-based", config.industrial)
    # A product-backed selection may expose an exact manufacturer efficiency
    # point; otherwise retain the explicitly labelled screening estimate.
    if ups_selection and ups_selection.get("product_backed"):
        exact_efficiency = ups_selection["selected"].get("metrics", {}).get("efficiency_pct")
        if exact_efficiency is not None:
            efficiency = float(exact_efficiency) / 100.0
    ups_output_kw = ups_load_kva * config.output_power_factor
    input_kw = ups_output_kw / efficiency
    loss_kw = input_kw - ups_output_kw
    annual_loss_kwh = loss_kw * config.annual_operating_hours

    total_weight = total_blocks * (battery.weight_kg or 0)
    bom = [
        {"item": "UPS modules", "qty": redundancy["total_modules"], "spec": f"{module_kva:g} kVA each, {topology}, {iec_class}, {pulses}-pulse", "unit_price": "", "total": ""},
        {"item": "Battery blocks", "qty": total_blocks, "spec": f"{battery.display_name}; {n_series}s × {n_parallel}p; {installed_ah:g} Ah/string", "unit_price": "", "total": ""},
        {"item": "Battery racks/cabinets", "qty": max(1, n_parallel), "spec": f"Total battery mass approximately {total_weight:.1f} kg; engineer to verify floor loading and access", "unit_price": "", "total": ""},
        {"item": "DC string fuse/CB", "qty": n_parallel, "spec": f"Normal DC current screen {battery_power_w / end_string_v:.1f} A; inrush DC current screen {inrush['max_dc_current_a']:.1f} A. Rating, DC poles, interrupting rating and selectivity to be engineered", "unit_price": "", "total": ""},
        {"item": "Interblock links", "qty": max(0, total_blocks - n_parallel), "spec": f"Terminal {battery.terminal}; torque and conductor size per manufacturer", "unit_price": "", "total": ""},
        {"item": "Static bypass", "qty": redundancy["buses"], "spec": "Rating and synchronization to be verified", "unit_price": "", "total": ""},
        {"item": "Maintenance bypass", "qty": redundancy["buses"], "spec": "Wrap-around maintenance bypass; make-before-break arrangement to be verified", "unit_price": "", "total": ""},
        {"item": "Input/output switchgear", "qty": "TBD", "spec": "Protection, isolation, earthing and fault study required", "unit_price": "", "total": ""},
        {"item": "Battery monitoring", "qty": max(1, n_parallel), "spec": "String voltage/current and block monitoring recommended", "unit_price": "", "total": ""},
        {"item": "Ventilation provision", "qty": 1, "spec": f"Screening airflow {ventilation['airflow_m3h']:.2f} m³/h; final design by engineer", "unit_price": "", "total": ""},
    ]

    temperature_factor_basis = temp["basis"]
    if "entered_factor" in temp:
        temperature_factor_basis += (
            f"; entered {temp['entered_factor']:g}, applied required-Ah multiplier {temp['factor']:g}"
        )
    calculations = calculations_prefix + [
        {"item": "Output active power", "formula": "P_out = kVA × 1000 × output PF", "value": output_power_w, "unit": "W"},
        {"item": "Battery DC power", "formula": "P_dc = P_out / inverter efficiency", "value": battery_power_w, "unit": "W"},
        {"item": "Autonomy", "formula": "t = hours × 60 + minutes", "value": config.autonomy_total_minutes, "unit": "min"},
        {"item": "Temperature factor", "formula": temperature_factor_basis, "value": temp["factor"],
         "entered_value": temp.get("entered_factor"), "unit": "required-Ah multiplier"},
        {"item": "Combined correction", "formula": "k_age × k_temp × design margin", "value": correction, "unit": "multiplier"},
        {"item": "Linear energy capacity", "formula": "C = P_dc × t × k_age × k_temp × margin / (V_string × DOD)", "value": energy_required_ah, "unit": "Ah"},
        {"item": "Peukert capacity fraction", "formula": "(t / H)^((k−1)/k)", "value": peukert_fraction, "unit": "ratio"},
        {"item": "Rate-adjusted capacity", "formula": "C_energy / Peukert fraction", "value": rate_adjusted_ah, "unit": "Ah"},
        {"item": "Selected minimum capacity", "formula": f"Sizing method: {method_used}", "value": required_ah, "unit": "Ah"},
        {"item": "Installed capacity per string", "formula": "parallel strings × block Ah", "value": installed_ah, "unit": "Ah"},
        {"item": "End-discharge string voltage", "formula": "series blocks × cells/block × end V/cell", "value": end_string_v, "unit": "V"},
        {"item": "Maximum charge string voltage", "formula": "series blocks × cells/block × max charge V/cell", "value": max_string_v, "unit": "V"},
        {"item": "Input current", "formula": "kVA × 1000 × output PF / (V × √3 × input PF × efficiency)", "value": in_current, "unit": "A"},
        {"item": "Output current", "formula": "kVA × 1000 / (V × √3)", "value": out_current, "unit": "A"},
        {"item": "Annual energy loss", "formula": "(P_out/η − P_out) × annual hours", "value": annual_loss_kwh, "unit": "kWh/year"},
    ]
    for event in inrush["events"]:
        calculations.extend([
            {
                "item": f"Inrush '{event['name']}' battery DC current",
                "formula": "I_DC = P_startup,kW × 1000 / (η_inverter × V_string,end)",
                "value": event["dc_current_a"], "unit": "A",
            },
            {
                "item": f"Inrush '{event['name']}' current rate",
                "formula": "C-rate = I_DC,per-string / installed Ah per string",
                "value": event["c_rate_per_string_h1"], "unit": "h^-1",
            },
            {
                "item": f"Inrush '{event['name']}' startup energy capacity",
                "formula": "C_start = P_DC × t × correction / (V_string × DOD)",
                "value": event["energy_required_ah"], "unit": "Ah",
            },
        ])
        if event["voltage_drop_v"] is not None:
            calculations.append({
                "item": f"Inrush '{event['name']}' ohmic voltage drop",
                "formula": "ΔV = I_DC,per-string × N_series × R_block",
                "value": event["voltage_drop_v"], "unit": "V",
            })

    return {
        "inputs": config.model_dump(mode="json"),
        "autonomy": {"hours": config.autonomy_hours, "minutes": config.autonomy_minutes,
                     "total_minutes": config.autonomy_total_minutes, "label": config.autonomy_label},
        "battery": {
            "selected": battery.to_dict(), "block_voltage_v": block_voltage, "block_ah": block_ah,
            "series_blocks": n_series, "parallel_strings": n_parallel, "total_blocks": total_blocks,
            "string_voltage_v": string_voltage, "installed_ah_per_string": installed_ah,
            "total_cells": total_blocks * cells_per_block, "total_weight_kg": total_weight,
            "end_string_voltage_v": end_string_v, "max_charge_string_voltage_v": max_string_v,
            "dc_window_v": [dc_min, dc_max], "dod": dod, "peukert_exponent": exponent,
            "peukert_fraction": peukert_fraction, "capacity_margin_pct": capacity_margin_pct,
            "sizing_method": method_used, "manufacturer_power": manufacturer_result,
            "duty_cycle": duty_result, "inrush": inrush,
        },
        "battery_sizing": {
            "runtime_minutes": config.autonomy_total_minutes, "required_ah": required_ah,
            "energy_required_ah": energy_required_ah, "rate_adjusted_required_ah": rate_adjusted_ah,
            "installed_ah": installed_ah, "parallel_strings": n_parallel, "series_blocks": n_series,
            "total_blocks": total_blocks, "string_voltage": string_voltage,
            "method": method_used, "temperature_factor": temp["factor"],
            "temperature_factor_input": temp.get("entered_factor", temp["factor"]),
            "temperature_basis": temp["basis"], "aging_factor": config.aging_factor,
            "design_margin": config.design_margin, "dod": dod,
            "inrush_energy_required_ah": inrush["max_energy_required_ah"],
            "inrush_capacity_governs": inrush_capacity_governs,
            "warning": "Preliminary screening only; manufacturer and engineering verification required.",
        },
        "string_config": config_strings,
        "ups": {
            "input_current_a": in_current, "output_current_a": out_current,
            "suggested_frame_kva": frame, "dc_bus_estimate_v": dc_bus_voltage(config.input_voltage, config.input_phases),
            "pulse": pulse, "efficiency_at_normal_load_pct": efficiency * 100,
            "normal_module_load_pct": redundancy["normal_load_pct"],
            "annual_loss_kwh": annual_loss_kwh, "input_current_note": "Excludes battery recharge; balanced supply assumed.",
            "max_inrush_output_current_a": max((duty["aggregate_current_a"] for duty in ([] if config.ups_requirements is None else config.ups_requirements.inrush_duties)), default=0.0),
            "max_inrush_dc_current_a": inrush["max_dc_current_a"],
            "max_inrush_c_rate_per_string_h1": inrush["max_c_rate_per_string_h1"],
            "inrush_input_current_note": "Unknown without manufacturer overload input current, power factor and efficiency; not fabricated.",
            "requirements_based": ups_selection is not None,
            "selection_status": None if ups_selection is None else ups_selection["status"],
        },
        "ups_selection": ups_selection,
        "inrush": inrush,
        "redundancy": redundancy,
        "runtime": {"minutes_by_load_percent": runtimes_min,
                    "meets_requested_autonomy": runtimes_min["100"] >= config.autonomy_total_minutes,
                    "warning": "Model estimates only; verify with manufacturer discharge data and commissioning tests."},
        "charger": charger,
        "ventilation": ventilation,
        "curves": {"discharge": discharge_curve, "charge": charge_curve},
        "calculations": calculations,
        "bom": bom,
        "warnings": warnings,
        "errors": [],
        "disclaimer": "PRELIMINARY ENGINEERING SCREEN — NOT FOR INSTALLATION, PROCUREMENT OR CERTIFICATION.",
    }
