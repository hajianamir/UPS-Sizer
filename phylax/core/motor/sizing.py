"""Motor sizing engine: process duty, derating, reference rating and start."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .applications import APPLICATIONS, application_power
from .curves import curve_data, integrate_start, kloss_torque_pu
from .frames import frame_for_rating, standard_rating
from .starting import METHODS, recommend_method

CATALOG_PATH = (
    Path(__file__).resolve().parents[2] / "catalogs" / "motor" / "motors.json"
)
Application = Literal[
    "centrifugal-pump",
    "positive-displacement-pump",
    "centrifugal-fan",
    "positive-displacement-fan",
    "reciprocating-compressor",
    "rotary-screw-compressor",
    "centrifugal-compressor",
    "belt-conveyor",
    "screw-conveyor",
    "drag-conveyor",
    "agitator-liquid",
    "agitator-solids",
    "crusher-mill",
    "hoist-crane",
    "custom",
]
Method = Literal[
    "Auto",
    "DOL",
    "Star-delta",
    "Autotransformer 80%",
    "Autotransformer 65%",
    "Soft starter",
    "VFD",
]


class MotorInput(BaseModel):
    """Validated motor-screen inputs, SI base units unless named otherwise."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    project_name: str = "Untitled motor project"
    application: Application = "centrifugal-pump"
    voltage_v: float = Field(default=400, gt=0, le=20000)
    phases: Literal[1, 3] = 3
    frequency_hz: float = Field(default=50, gt=0, le=400)
    poles: Literal[2, 4, 6, 8] = 4
    desired_speed_rpm: float | None = Field(default=None, gt=0, le=20000)
    motor_efficiency: float = Field(default=0.91, gt=0.5, le=1)
    power_factor: float = Field(default=0.86, gt=0.1, le=1)
    efficiency_class: Literal["IE2", "IE3", "IE4"] = "IE3"
    transmission_ratio: float = Field(default=1, gt=0, le=1000)
    transmission_efficiency: float = Field(default=0.98, gt=0.1, le=1)
    load_inertia_kg_m2: float = Field(default=0.5, gt=0, le=1e8)
    ambient_c: float = Field(default=30, ge=-50, le=80)
    altitude_m: float = Field(default=500, ge=0, le=6000)
    site_derating_factor: float | None = Field(default=None, gt=0, le=1)
    enclosure: Literal["Open", "TEFC/IP54", "IP55", "IP56", "IP65"] = "TEFC/IP54"
    hazardous_area: bool = False
    duty_type: Literal["continuous", "short-time", "intermittent"] = "continuous"
    on_load_minutes: float = Field(default=60, gt=0, le=1440)
    off_load_minutes: float = Field(default=0, ge=0, le=1440)
    service_factor: float | None = Field(default=None, ge=1, le=2.5)
    starting_method: Method = "Auto"
    voltage_dip_limit_pct: float = Field(default=10, gt=0, le=50)
    supply_short_circuit_kva: float | None = Field(default=None, gt=0, le=1e9)
    speed_control_required: bool = False
    breakdown_torque_ratio: float = Field(default=2.5, ge=1.1, le=4)
    breakdown_slip: float = Field(default=0.12, gt=0.02, lt=0.8)
    permissible_locked_rotor_s: float = Field(default=15, gt=0, le=600)
    preferred_frame_standard: Literal["Both", "IEC", "NEMA"] = "Both"

    # Pump/fan.
    flow_m3_h: float = Field(default=100, gt=0, le=1e7)
    head_m: float = Field(default=40, gt=0, le=1e5)
    fluid_density_kg_m3: float = Field(default=1000, gt=0, le=30000)
    pump_efficiency: float = Field(default=0.75, gt=0.05, le=1)
    coupling_efficiency: float = Field(default=0.98, gt=0.1, le=1)
    air_flow_m3_s: float = Field(default=10, gt=0, le=1e6)
    pressure_rise_pa: float = Field(default=1000, gt=0, le=1e8)
    fan_efficiency: float = Field(default=0.75, gt=0.05, le=1)
    air_density_kg_m3: float = Field(default=1.2, gt=0.05, le=100)
    discharge_pressure_kpa: float = Field(default=600, gt=0, le=1e7)
    suction_pressure_kpa: float = Field(default=100, gt=0, le=1e7)
    volumetric_efficiency: float = Field(default=0.85, gt=0.05, le=1)
    mechanical_efficiency: float = Field(default=0.9, gt=0.05, le=1)
    compressor_flow_m3_h: float = Field(default=100, gt=0, le=1e7)
    gas_gamma: float = Field(default=1.4, gt=1.01, le=2)
    compressor_stages: int = Field(default=2, ge=1, le=10)
    rotor_profile_efficiency: float = Field(default=0.85, gt=0.05, le=1)
    polytropic_exponent: float = Field(default=1.3, gt=1.01, le=2)
    polytropic_efficiency: float = Field(default=0.82, gt=0.05, le=1)
    # Conveyors.
    belt_speed_m_s: float = Field(default=1.5, gt=0, le=100)
    mass_per_m_kg_m: float = Field(default=80, gt=0, le=1e7)
    conveyor_length_m: float = Field(default=120, gt=0, le=1e6)
    incline_angle_deg: float = Field(default=8, ge=-45, le=75)
    friction_coefficient: float = Field(default=0.03, ge=0, le=2)
    capacity_t_h: float = Field(default=20, gt=0, le=1e7)
    screw_drag_efficiency: float = Field(default=0.65, gt=0.05, le=1)
    pulley_diameter_m: float = Field(default=0.5, gt=0, le=20)
    # Agitator/crusher.
    impeller_diameter_m: float = Field(default=1, gt=0, le=50)
    impeller_speed_rpm: float = Field(default=120, gt=0, le=20000)
    fluid_viscosity_pa_s: float = Field(default=0.01, gt=0, le=1e7)
    power_number: float = Field(default=1.3, gt=0, le=1000)
    throughput_t_h: float = Field(default=20, gt=0, le=1e7)
    specific_energy_kwh_t: float | None = Field(default=8, gt=0, le=1e6)
    bond_work_index_kwh_t: float | None = Field(default=None, gt=0, le=1000)
    feed_size_microns: float = Field(default=10000, gt=0, le=1e9)
    product_size_microns: float = Field(default=1000, gt=0, le=1e9)
    # Hoist/custom.
    hoist_load_mass_kg: float = Field(default=1000, gt=0, le=1e9)
    counterweight_mass_kg: float = Field(default=0, ge=0, le=1e9)
    lift_speed_m_s: float = Field(default=0.2, gt=0, le=100)
    hoist_mechanical_efficiency: float = Field(default=0.85, gt=0.05, le=1)
    custom_shaft_power_kw: float = Field(default=10, gt=0, le=1e7)
    custom_torque_model: Literal[
        "constant", "quadratic", "constant-power", "linear"
    ] = "constant"
    custom_running_torque_pct: float = Field(default=80, gt=0, le=300)
    custom_breakaway_torque_pct: float = Field(default=100, gt=0, le=300)

    @model_validator(mode="after")
    def validate_motor_input(self) -> MotorInput:
        if (
            self.discharge_pressure_kpa <= self.suction_pressure_kpa
            and self.application
            in (
                "reciprocating-compressor",
                "rotary-screw-compressor",
                "centrifugal-compressor",
            )
        ):
            raise ValueError("Discharge pressure must exceed suction pressure")
        if (
            self.hoist_load_mass_kg <= self.counterweight_mass_kg
            and self.application == "hoist-crane"
        ):
            raise ValueError("Hoist load must exceed the counterweight")
        if self.duty_type == "intermittent" and self.off_load_minutes <= 0:
            raise ValueError("Intermittent duty requires a positive off-load duration")
        if self.phases == 1 and self.starting_method == "Star-delta":
            raise ValueError("Star-delta starting requires a compatible three-phase motor")
        return self


def load_motor_catalog(path: Path | str = CATALOG_PATH) -> list[dict[str, Any]]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = document.get("records") if isinstance(document, dict) else document
    if not isinstance(rows, list) or len(rows) < 60:
        raise ValueError("Motor reference catalog requires at least 60 rows")
    for row in rows:
        required = (
            "rated_kw",
            "poles",
            "synchronous_speed_rpm",
            "rated_speed_rpm",
            "efficiency_class",
            "power_factor",
            "iec_frame",
            "nema_frame",
            "rotor_inertia_kg_m2",
            "locked_rotor_current_multiplier",
            "breakdown_torque_ratio",
            "permissible_locked_rotor_s",
            "data_quality",
        )
        if any(key not in row for key in required):
            raise ValueError(
                "Motor catalog record is missing a required screening field"
            )
    return rows


def size_motor(
    cfg: MotorInput, catalog: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    catalog = catalog if catalog is not None else load_motor_catalog()
    app = APPLICATIONS[cfg.application]
    power = application_power(cfg)
    service = cfg.service_factor or app["service_factor"]
    # Motor efficiency affects electrical input power and current; it does not
    # reduce or inflate required shaft-output nameplate kW.
    transmission_kw = power["shaft_power_kw"] / cfg.transmission_efficiency
    # Motor nameplate kW is shaft output. Efficiency is used for electrical
    # input/current estimates, not to inflate the required shaft rating.
    required_kw = transmission_kw * service
    # Fallback is explicitly an approximate screening heuristic, not an IEC
    # derating table. A manufacturer combined derating factor takes precedence.
    altitude_factor = max(0.0, 1 - max(0.0, cfg.altitude_m - 1000) / 100 * 0.01)
    temperature_factor = max(0.0, 1 - max(0.0, cfg.ambient_c - 40) * 0.01)
    combined = cfg.site_derating_factor or altitude_factor * temperature_factor
    if combined <= 0:
        raise ValueError("Environmental derating leaves no usable motor output")
    derated_kw = required_kw / combined
    rating = standard_rating(derated_kw)
    if rating <= 0:
        raise ValueError(
            "Required motor rating exceeds 315 kW reference catalog; obtain manufacturer sizing"
        )
    sync = 120 * cfg.frequency_hz / cfg.poles
    selected = min(
        (
            r
            for r in catalog
            if r["rated_kw"] >= rating
            and r["poles"] == cfg.poles
            and r.get("frequency_hz", 50) == cfg.frequency_hz
            and r.get("efficiency_class", cfg.efficiency_class) == cfg.efficiency_class
        ),
        key=lambda r: r["rated_kw"],
        default=None,
    )
    if selected is None:
        raise ValueError(
            "No motor reference catalog row for selected rating/poles/frequency/class"
        )
    rated_speed = cfg.desired_speed_rpm or float(selected["rated_speed_rpm"])
    if rated_speed >= sync:
        raise ValueError("Rated speed must be below synchronous speed")
    frame = frame_for_rating(rating, cfg.poles, cfg.preferred_frame_standard)
    fl_current = (
        rating
        * 1000
        / (
            (math.sqrt(3) if cfg.phases == 3 else 1)
            * cfg.voltage_v
            * cfg.motor_efficiency
            * cfg.power_factor
        )
    )
    catalog_locked_multiplier = float(selected["locked_rotor_current_multiplier"])
    dol_start_kva = (
        fl_current
        * catalog_locked_multiplier
        * cfg.voltage_v
        * (math.sqrt(3) if cfg.phases == 3 else 1)
        / 1000
    )
    dip = (
        None
        if cfg.supply_short_circuit_kva is None
        else 100 * dol_start_kva / (dol_start_kva + cfg.supply_short_circuit_kva)
    )
    load_model = (
        app["torque_model"] if cfg.application != "custom" else cfg.custom_torque_model
    )
    load_pu = power["shaft_power_kw"] / cfg.transmission_efficiency / rating
    running_pct = min(250.0, max(1.0, load_pu * 100))
    breakaway = (
        cfg.custom_breakaway_torque_pct
        if cfg.application == "custom"
        else app["start_pct"] * load_pu
    )
    method, reasons = recommend_method(
        preference=cfg.starting_method,
        torque_model=load_model,
        inertia_ratio=cfg.load_inertia_kg_m2
        / max(selected["rotor_inertia_kg_m2"], 1e-6),
        speed_control=cfg.speed_control_required,
        supply_dip_pct=dip,
        voltage_dip_limit_pct=cfg.voltage_dip_limit_pct,
    )
    rated_slip_for_curve = max(1e-4, 1 - rated_speed / sync)
    locked_torque_pu = kloss_torque_pu(
        0,
        rated_slip=rated_slip_for_curve,
        breakdown_slip=cfg.breakdown_slip,
        breakdown_torque_ratio=cfg.breakdown_torque_ratio,
    )
    if (
        cfg.starting_method == "Auto"
        and locked_torque_pu * METHODS[method]["torque_ratio"] < breakaway / 100
    ):
        if (
            locked_torque_pu * METHODS["Soft starter"]["torque_ratio"]
            >= breakaway / 100
        ):
            rejected = method
            method = "Soft starter"
            reasons.append(
                f"{rejected} starting torque is below the estimated breakaway requirement; soft starter selected by torque screen."
            )
        else:
            rejected = method
            method = "VFD"
            reasons.append(
                f"{rejected}/reduced-voltage starting torque is below the estimated breakaway requirement; VFD selected by torque screen."
            )
    start_spec = METHODS[method]
    current_multiplier = (
        catalog_locked_multiplier
        * start_spec["current_multiplier"]
        / METHODS["DOL"]["current_multiplier"]
    )
    locked_current = fl_current * current_multiplier
    start_torque_nm = (
        (rating * 1000 / (rated_speed * 2 * math.pi / 60))
        * locked_torque_pu
        * start_spec["torque_ratio"]
    )
    reflected = cfg.load_inertia_kg_m2 / cfg.transmission_ratio**2
    motor_j = float(selected["rotor_inertia_kg_m2"])
    total_j = motor_j + reflected
    rated_torque = rating * 1000 / (rated_speed * 2 * math.pi / 60)
    transition_speed = 0.80 if method != "DOL" else None
    start = integrate_start(
        inertia_kg_m2=total_j,
        synchronous_speed_rpm=sync,
        rated_speed_rpm=rated_speed,
        motor_torque_nm=rated_torque,
        load_model=load_model,
        running_load_pct=running_pct,
        breakaway_pct=breakaway,
        torque_multiplier=start_spec["torque_ratio"],
        rated_slip=max(1e-4, 1 - rated_speed / sync),
        breakdown_slip=cfg.breakdown_slip,
        breakdown_torque_ratio=cfg.breakdown_torque_ratio,
        torque_transition_speed_pu=transition_speed,
        torque_after_transition_multiplier=1.0,
    )
    warnings = [
        "Generic synthetic reference data only; not a manufacturer model selection. Verify IEC/NEMA design, frame dimensions, thermal capability, starting torque, protection and hazardous-area approval.",
        (
            "Manufacturer site derating factor supplied; fallback ambient/altitude heuristic is not used."
            if cfg.site_derating_factor is not None
            else "Site derating uses an approximate fallback heuristic, not an IEC-prescribed universal table. Replace it with the selected manufacturer's combined derating curve."
        ),
        frame["reference_note"],
        start_spec["note"],
    ]
    implied_breakdown = 1.0 / (
        2.0
        / (
            (1.0 - rated_speed / sync) / cfg.breakdown_slip
            + cfg.breakdown_slip / (1.0 - rated_speed / sync)
        )
    )
    if (
        abs(implied_breakdown - cfg.breakdown_torque_ratio) / cfg.breakdown_torque_ratio
        > 0.2
    ):
        warnings.append(
            f"Kloss curve implied breakdown torque is approximately {implied_breakdown:.2f}× rated, differing from entered {cfg.breakdown_torque_ratio:.2f}×; verify the motor torque-speed curve."
        )
    if method != "DOL":
        warnings.append(
            "Reduced-voltage/VFD acceleration is simplified as a fixed torque multiplier below 0.80 pu speed followed by the running curve; actual starter transition and motor torque-current curves govern."
        )
    if cfg.hazardous_area:
        warnings.append(
            "Hazardous-area selection is not validated. Confirm area classification, Ex marking, temperature class and certification with the supplier."
        )
    if cfg.duty_type != "continuous":
        warnings.append(
            "Short-time/intermittent thermal duty is not dynamically thermal-modeled; verify starts/hour, hot/cold locked-rotor limits and duty rating with manufacturer data."
        )
    if dip is None:
        warnings.append(
            "Supply short-circuit kVA was not entered; voltage-dip compliance cannot be screened."
        )
    if start["margin_warning"] and start["starts"]:
        warnings.append(
            f"Minimum acceleration torque margin {start['min_acceleration_margin_pct']:.1f}% is below the 10% screening target."
        )
    if not start["starts"]:
        warnings.append(
            f"Motor stalls at approximately {start['stall_speed_rpm']:.0f} rpm: starting torque is below load torque. Calculation is blocked for report export."
        )
    if (
        start["starting_time_s"] is not None
        and start["starting_time_s"] > cfg.permissible_locked_rotor_s
    ):
        warnings.append(
            f"Starting time {start['starting_time_s']:.2f} s exceeds the entered locked-rotor thermal limit {cfg.permissible_locked_rotor_s:g} s."
        )
    if method == "Star-delta" and breakaway > 33:
        warnings.append(
            "Star-delta torque may not overcome this breakaway torque; confirm the loaded transition and motor winding connection."
        )
    calculations = power["calculations"] + [
        {
            "item": "Transmission-adjusted shaft power",
            "formula": "P_shaft / eta_transmission",
            "value": transmission_kw,
            "unit": "kW",
        },
        {
            "item": "Service factor",
            "formula": "application default or user override",
            "value": service,
            "unit": "ratio",
        },
        {
            "item": "Motor required rating before site derating",
            "formula": "P_shaft / eta_transmission * service_factor (motor nameplate kW is shaft output)",
            "value": required_kw,
            "unit": "kW",
        },
        {
            "item": "Altitude factor",
            "formula": "approximate fallback: 1 - max(0, altitude_m-1000)/100 * 0.01",
            "value": altitude_factor,
            "unit": "ratio",
        },
        {
            "item": "Ambient factor",
            "formula": "approximate fallback: 1 - max(0, ambient_C-40) * 0.01",
            "value": temperature_factor,
            "unit": "ratio",
        },
        {
            "item": "Combined derating",
            "formula": "manufacturer factor if entered; otherwise approximate fallback f_alt * f_temp",
            "value": combined,
            "unit": "ratio",
        },
        {
            "item": "Site-adjusted required rating",
            "formula": "P_motor / f_combined",
            "value": derated_kw,
            "unit": "kW",
        },
        {
            "item": "Selected standard rating",
            "formula": "next standard IEC/NEMA output rating >= required",
            "value": rating,
            "unit": "kW",
        },
        {
            "item": "Estimated electrical input power",
            "formula": "P_shaft / (eta_transmission * eta_motor)",
            "value": transmission_kw / cfg.motor_efficiency,
            "unit": "kW",
        },
        {
            "item": "Full-load current",
            "formula": "P_rated/(sqrt(3)*V*eta*PF) for 3-phase; P/(V*eta*PF) for 1-phase",
            "value": fl_current,
            "unit": "A",
        },
        {
            "item": "Locked rotor current",
            "formula": "I_FLA * starting-method multiplier",
            "value": locked_current,
            "unit": "A",
        },
        {
            "item": "Reflected load inertia",
            "formula": "J_load / gear_ratio^2",
            "value": reflected,
            "unit": "kg.m2",
        },
        {
            "item": "Total accelerating inertia",
            "formula": "J_rotor + J_reflected",
            "value": total_j,
            "unit": "kg.m2",
        },
        {
            "item": "Locked-rotor torque estimate",
            "formula": "Kloss torque at zero speed * selected starter torque factor",
            "value": start_torque_nm,
            "unit": "N.m",
        },
        {
            "item": "Minimum acceleration margin",
            "formula": "min(T_motor - T_load) / T_rated across numerical speed steps",
            "value": start["min_acceleration_margin_pct"],
            "unit": "% rated torque",
        },
        {
            "item": "Starting time screen",
            "formula": "swing equation numerical integration to rated speed; null indicates stall",
            "value": start["starting_time_s"],
            "unit": "s",
        },
        {
            "item": "Implied breakdown torque ratio",
            "formula": "1 / Kloss normalized torque at rated slip",
            "value": implied_breakdown,
            "unit": "x rated torque",
        },
    ]
    if dip is not None:
        calculations.append(
            {
                "item": "DOL voltage dip",
                "formula": "100 * motor_start_kVA / (motor_start_kVA + source_short_circuit_kVA)",
                "value": dip,
                "unit": "%",
            }
        )
    curves = curve_data(
        synchronous_speed_rpm=sync,
        rated_speed_rpm=rated_speed,
        rated_torque_nm=rated_torque,
        locked_current_multiplier=current_multiplier,
        method_torque_multiplier=start_spec["torque_ratio"],
        load_model=load_model,
        running_load_pct=running_pct,
        breakaway_pct=breakaway,
        rated_slip=1 - rated_speed / sync,
        breakdown_slip=cfg.breakdown_slip,
        breakdown_torque_ratio=cfg.breakdown_torque_ratio,
        speed_time=start["speed_time"],
        torque_transition_speed_pu=transition_speed,
    )
    curves["current_a"] = [i * fl_current for i in curves["current_pu"]]
    curves["current_locked_a"] = [locked_current]
    curves["current_fla_a"] = [fl_current]
    if cfg.duty_type == "continuous":
        annual_hours = 8760.0
    elif cfg.duty_type == "short-time":
        annual_hours = (
            cfg.on_load_minutes / 60 * 365
        )  # assumed one scheduled on-period per day
    else:
        annual_hours = (
            cfg.on_load_minutes / (cfg.on_load_minutes + cfg.off_load_minutes) * 8760
        )
    input_power_kw = transmission_kw / cfg.motor_efficiency
    return {
        "inputs": cfg.model_dump(mode="json"),
        "application": app,
        "shaft_power_kw": power["shaft_power_kw"],
        "process_efficiency_chain": power["process_efficiency_chain"],
        "required_motor_kw": required_kw,
        "derated_required_kw": derated_kw,
        "selected_motor": selected,
        "selected_rating_kw": rating,
        "frame": frame,
        "synchronous_speed_rpm": sync,
        "rated_speed_rpm": rated_speed,
        "full_load_current_a": fl_current,
        "starting_method": method,
        "method_reasons": reasons,
        "starting_method_data": start_spec,
        "implied_breakdown_torque_ratio": implied_breakdown,
        "locked_rotor_current_a": locked_current,
        "dol_voltage_dip_pct": dip,
        "starting_torque_nm": start_torque_nm,
        "rated_torque_nm": rated_torque,
        "starting": start,
        "total_inertia_kg_m2": total_j,
        "reflected_inertia_kg_m2": reflected,
        "load_model": load_model,
        "running_load_torque_pct": running_pct,
        "breakaway_load_torque_pct": breakaway,
        "acceleration_margin_pct": start["min_acceleration_margin_pct"],
        "input_power_kw": input_power_kw,
        "annual_energy_kwh": input_power_kw * annual_hours,
        "calculations": calculations,
        "curves": curves,
        "warnings": warnings,
        "bom": [
            {
                "item": "Motor",
                "qty": 1,
                "spec": f"{rating:g} kW, {cfg.poles}-pole, {frame['iec'] or frame['nema']} reference; verify vendor",
            },
            {
                "item": "Starter",
                "qty": 1,
                "spec": method + f"; nominal {fl_current:.1f} A FLA (vendor select)",
            },
            {
                "item": "Protection",
                "qty": 1,
                "spec": "Short-circuit, overload and earth-fault protection to be engineered",
            },
            {
                "item": "Cable",
                "qty": 1,
                "spec": "Cable sizing not included; design per installation method, voltage drop and fault level",
            },
            {
                "item": "Coupling",
                "qty": 1,
                "spec": f"Transmission ratio {cfg.transmission_ratio:g}:1, eta {cfg.transmission_efficiency:g}",
            },
        ],
    }
