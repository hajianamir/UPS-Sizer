"""Application load models and shaft-power estimates for induction motors.

All coefficients are transparent screening defaults, not guaranteed machine
characteristics. User inputs and manufacturer curves take precedence.
"""

from __future__ import annotations

import math
from typing import Any

APPLICATIONS: dict[str, dict[str, Any]] = {
    "centrifugal-pump": {
        "label": "Centrifugal pump",
        "torque_model": "quadratic",
        "service_factor": 1.15,
        "start_pct": 30.0,
    },
    "positive-displacement-pump": {
        "label": "Positive-displacement pump",
        "torque_model": "constant",
        "service_factor": 1.25,
        "start_pct": 100.0,
    },
    "centrifugal-fan": {
        "label": "Centrifugal fan / blower",
        "torque_model": "quadratic",
        "service_factor": 1.15,
        "start_pct": 25.0,
    },
    "positive-displacement-fan": {
        "label": "Positive-displacement fan / blower",
        "torque_model": "constant",
        "service_factor": 1.25,
        "start_pct": 100.0,
    },
    "reciprocating-compressor": {
        "label": "Reciprocating compressor",
        "torque_model": "constant",
        "service_factor": 1.25,
        "start_pct": 120.0,
    },
    "rotary-screw-compressor": {
        "label": "Rotary-screw compressor",
        "torque_model": "constant",
        "service_factor": 1.15,
        "start_pct": 100.0,
    },
    "centrifugal-compressor": {
        "label": "Centrifugal compressor",
        "torque_model": "quadratic",
        "service_factor": 1.15,
        "start_pct": 30.0,
    },
    "belt-conveyor": {
        "label": "Belt conveyor",
        "torque_model": "constant",
        "service_factor": 1.25,
        "start_pct": 150.0,
    },
    "screw-conveyor": {
        "label": "Screw conveyor",
        "torque_model": "constant",
        "service_factor": 1.30,
        "start_pct": 150.0,
    },
    "drag-conveyor": {
        "label": "Drag / apron conveyor",
        "torque_model": "constant",
        "service_factor": 1.30,
        "start_pct": 150.0,
    },
    "agitator-liquid": {
        "label": "Agitator / mixer (liquid)",
        "torque_model": "quadratic",
        "service_factor": 1.15,
        "start_pct": 40.0,
    },
    "agitator-solids": {
        "label": "Agitator / mixer (slurry or solids)",
        "torque_model": "constant",
        "service_factor": 1.30,
        "start_pct": 150.0,
    },
    "crusher-mill": {
        "label": "Crusher / mill",
        "torque_model": "constant",
        "service_factor": 1.50,
        "start_pct": 175.0,
    },
    "hoist-crane": {
        "label": "Hoist / crane",
        "torque_model": "constant-power",
        "service_factor": 1.25,
        "start_pct": 125.0,
    },
    "custom": {
        "label": "Custom application",
        "torque_model": "custom",
        "service_factor": 1.15,
        "start_pct": 100.0,
    },
}

GRAVITY_M_S2 = 9.80665


def application_power(cfg: Any) -> dict[str, Any]:
    """Return driven-shaft kW plus auditable intermediate terms."""
    app = cfg.application
    calc: list[dict[str, Any]] = []

    def row(item: str, formula: str, value: float, unit: str) -> float:
        calc.append(
            {"item": item, "formula": formula, "value": float(value), "unit": unit}
        )
        return float(value)

    eta = 1.0
    if app == "centrifugal-pump":
        q = cfg.flow_m3_h / 3600.0
        hydraulic = row(
            "Hydraulic power",
            "rho * g * (Q_m3h / 3600) * H / 1000",
            cfg.fluid_density_kg_m3 * GRAVITY_M_S2 * q * cfg.head_m / 1000,
            "kW",
        )
        eta = cfg.pump_efficiency * cfg.coupling_efficiency
        shaft = row(
            "Driven-shaft power",
            "P_hyd / (eta_pump * eta_coupling)",
            hydraulic / eta,
            "kW",
        )
    elif app == "positive-displacement-pump":
        q = cfg.flow_m3_h / 3600.0
        pressure_rise = cfg.discharge_pressure_kpa - cfg.suction_pressure_kpa
        hydraulic = row(
            "Hydraulic power",
            "(discharge_pressure_kPa - suction_pressure_kPa) * (Q_m3h / 3600)",
            pressure_rise * q,
            "kW",
        )
        eta = cfg.volumetric_efficiency * cfg.mechanical_efficiency
        shaft = row(
            "Driven-shaft power",
            "P_hyd / (eta_volumetric * eta_mechanical)",
            hydraulic / eta,
            "kW",
        )
    elif app == "centrifugal-fan":
        air = row(
            "Air power",
            "Q_m3s * deltaP_Pa / 1000",
            cfg.air_flow_m3_s * cfg.pressure_rise_pa / 1000,
            "kW",
        )
        eta = cfg.fan_efficiency * cfg.coupling_efficiency
        shaft = row(
            "Driven-shaft power", "P_air / (eta_fan * eta_coupling)", air / eta, "kW"
        )
    elif app == "positive-displacement-fan":
        air = row(
            "Air power",
            "Q_m3s * deltaP_Pa / 1000",
            cfg.air_flow_m3_s * cfg.pressure_rise_pa / 1000,
            "kW",
        )
        eta = cfg.volumetric_efficiency * cfg.mechanical_efficiency
        shaft = row(
            "Driven-shaft power",
            "P_air / (eta_volumetric * eta_mechanical)",
            air / eta,
            "kW",
        )
    elif app in (
        "reciprocating-compressor",
        "rotary-screw-compressor",
        "centrifugal-compressor",
    ):
        q_m3_s = cfg.compressor_flow_m3_h / 3600.0
        pressure_ratio = cfg.discharge_pressure_kpa / cfg.suction_pressure_kpa
        if app == "centrifugal-compressor":
            exponent = cfg.polytropic_exponent
            stage_count = 1
            work_kj_m3 = (
                cfg.suction_pressure_kpa
                * exponent
                / (exponent - 1.0)
                * (pressure_ratio ** ((exponent - 1.0) / exponent) - 1.0)
            )
            formula = "p1*n/(n-1) * ((p2/p1)^((n-1)/n)-1)"
            eta = cfg.polytropic_efficiency * cfg.mechanical_efficiency
        else:
            exponent = cfg.gas_gamma
            stage_count = cfg.compressor_stages
            stage_ratio = pressure_ratio ** (1.0 / stage_count)
            work_kj_m3 = (
                cfg.suction_pressure_kpa
                * exponent
                / (exponent - 1.0)
                * (stage_ratio ** ((exponent - 1.0) / exponent) - 1.0)
                * stage_count
            )
            formula = "equal-stage, fully intercooled isentropic work: p1*k/(k-1)*sum(r_stage^((k-1)/k)-1)"
            eta = cfg.volumetric_efficiency * cfg.mechanical_efficiency
            if app == "rotary-screw-compressor":
                eta *= cfg.rotor_profile_efficiency
        ideal_kw = row(
            "Ideal compressor power", f"Q_m3s * {formula}", q_m3_s * work_kj_m3, "kW"
        )
        shaft = row(
            "Driven-shaft power",
            "P_ideal / (compressor efficiency chain)",
            ideal_kw / eta,
            "kW",
        )
        row(
            "Overall pressure ratio", "p_discharge / p_suction", pressure_ratio, "ratio"
        )
        row(
            "Compression stages",
            "entered stage count (equal ratio / fully intercooled screen)",
            float(stage_count),
            "stages",
        )
    elif app == "belt-conveyor":
        theta = math.radians(cfg.incline_angle_deg)
        moving_mass = cfg.mass_per_m_kg_m * cfg.conveyor_length_m
        force = (
            moving_mass
            * GRAVITY_M_S2
            * (math.sin(theta) + cfg.friction_coefficient * math.cos(theta))
        )
        row("Moving material mass", "mass_per_m * conveyor_length", moving_mass, "kg")
        row("Conveying resistance", "m*g*(sin(theta)+mu*cos(theta))", force, "N")
        shaft = row(
            "Driven-shaft power",
            "F * belt_speed / 1000",
            force * cfg.belt_speed_m_s / 1000,
            "kW",
        )
    elif app in ("screw-conveyor", "drag-conveyor"):
        theta = math.radians(cfg.incline_angle_deg)
        mass_flow = cfg.capacity_t_h * 1000 / 3600
        force_rate = (
            mass_flow
            * GRAVITY_M_S2
            * cfg.conveyor_length_m
            * (math.sin(theta) + cfg.friction_coefficient * math.cos(theta))
        )
        ideal = row(
            "Material conveying power",
            "m_dot*g*L*(sin(theta)+mu*cos(theta))/1000",
            force_rate / 1000,
            "kW",
        )
        eta = cfg.screw_drag_efficiency
        shaft = row(
            "Driven-shaft power", "P_material / eta_screw_or_drag", ideal / eta, "kW"
        )
    elif app in ("agitator-liquid", "agitator-solids"):
        rev_s = cfg.impeller_speed_rpm / 60.0
        liquid_power = row(
            "Impeller power",
            "Np * rho * (rpm/60)^3 * D^5 / 1000",
            cfg.power_number
            * cfg.fluid_density_kg_m3
            * rev_s**3
            * cfg.impeller_diameter_m**5
            / 1000,
            "kW",
        )
        # Return impeller shaft demand here. size_motor applies the
        # transmission efficiency once for every application; applying it in
        # both layers would double-count gearbox/coupling losses.
        shaft = row(
            "Impeller shaft power",
            "P_impeller (transmission loss applied by motor sizing engine)",
            liquid_power,
            "kW",
        )
    elif app == "crusher-mill":
        if cfg.specific_energy_kwh_t is not None:
            specific = cfg.specific_energy_kwh_t
            formula = "user-entered specific energy (kWh/t) * throughput (t/h)"
        elif cfg.bond_work_index_kwh_t is not None:
            if (
                cfg.feed_size_microns <= 0
                or cfg.product_size_microns <= 0
                or cfg.product_size_microns >= cfg.feed_size_microns
            ):
                raise ValueError(
                    "Bond sizing requires product size > 0 and below feed size"
                )
            specific = (
                10.0
                * cfg.bond_work_index_kwh_t
                * (
                    1 / math.sqrt(cfg.product_size_microns)
                    - 1 / math.sqrt(cfg.feed_size_microns)
                )
            )
            formula = "Bond: 10*Wi*(1/sqrt(P80)-1/sqrt(F80)) kWh/t; sizes in microns"
        else:
            raise ValueError(
                "Enter specific energy or Bond work index for crusher/mill sizing"
            )
        shaft = row("Driven-shaft power", formula, specific * cfg.throughput_t_h, "kW")
    elif app == "hoist-crane":
        effective_mass = cfg.hoist_load_mass_kg - cfg.counterweight_mass_kg
        if effective_mass <= 0:
            raise ValueError(
                "Hoist load mass must exceed counterweight mass for motoring lift sizing"
            )
        ideal = row(
            "Lifting power",
            "(load_mass-counterweight)*g*lift_speed/1000",
            effective_mass * GRAVITY_M_S2 * cfg.lift_speed_m_s / 1000,
            "kW",
        )
        eta = cfg.hoist_mechanical_efficiency
        shaft = row("Driven-shaft power", "P_lift / eta_hoist", ideal / eta, "kW")
    else:
        shaft = row(
            "Driven-shaft power",
            "user-entered custom shaft power",
            cfg.custom_shaft_power_kw,
            "kW",
        )
    if not math.isfinite(shaft) or shaft <= 0:
        raise ValueError("Calculated driven-shaft power must be finite and positive")
    return {
        "shaft_power_kw": shaft,
        "process_efficiency_chain": eta,
        "calculations": calc,
    }


def load_torque_pu(
    speed_pu: float,
    model: str,
    running_pct: float = 100.0,
    breakaway_pct: float = 100.0,
) -> float:
    """Normalized driven-load torque (of selected motor rated torque)."""
    speed = min(1.0, max(0.0, float(speed_pu)))
    run = running_pct / 100.0
    start = breakaway_pct / 100.0
    if model == "quadratic":
        return start + (run - start) * speed * speed
    if model == "constant-power":
        return min(max(start, 2.5 * run), run / max(speed, 0.1))
    if model in ("custom", "linear"):
        return start + (run - start) * speed
    return max(start, run)
