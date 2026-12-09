"""UPS topology, pulse rectifier, efficiency, power path calculations."""
from __future__ import annotations
import math
from .standards import PULSE_CHARACTERISTICS, efficiency_at_load, dc_bus_voltage

def _validate_power_inputs(kva: float, voltage: float, phases: int) -> None:
    if not math.isfinite(kva) or kva <= 0 or not math.isfinite(voltage) or voltage <= 0:
        raise ValueError("kVA and voltage must be finite and positive")
    if phases not in (1, 3):
        raise ValueError("phase count must be 1 or 3")


def input_current(kva: float, voltage: float, phases: int, pf: float = 0.9, *,
                  output_pf: float = 1.0, efficiency: float = 1.0) -> float:
    """Estimate input current from output kVA, output PF, efficiency, input PF.

    Excludes battery recharge power and assumes balanced three-phase operation.
    Supply manufacturer values rather than relying on defaults.
    """
    _validate_power_inputs(kva, voltage, phases)
    if not all(math.isfinite(x) and 0 < x <= 1 for x in (pf, output_pf, efficiency)):
        raise ValueError("power factors and efficiency must be in (0, 1]")
    input_va = kva * 1000 * output_pf / (efficiency * pf)
    return input_va / (voltage * (math.sqrt(3) if phases == 3 else 1))


def output_current(kva: float, voltage: float, phases: int, pf: float = 0.9) -> float:
    """Output RMS current for apparent kVA; PF does not multiply kVA."""
    _validate_power_inputs(kva, voltage, phases)
    if not math.isfinite(pf) or not 0 < pf <= 1:
        raise ValueError("power factor must be in (0, 1]")
    return kva * 1000 / (voltage * (math.sqrt(3) if phases == 3 else 1))

def pulse_characteristics(pulses: int) -> dict:
    if pulses not in PULSE_CHARACTERISTICS:
        raise ValueError("pulse count must be 6, 12, or 18")
    return {**PULSE_CHARACTERISTICS[pulses], "warning": "Illustrative assumption only; not manufacturer data"}

def recommend_pulses(kva: float, industrial: bool) -> tuple[int, str]:
    if industrial and kva >= 300:
        return 18, "18-pulse may reduce harmonics; confirm THDi using manufacturer data"
    elif kva >= 100:
        return 12, "12-pulse recommended for >=100 kVA (THDi ~10%)"
    else:
        return 6, "6-pulse suitable for <100 kVA"

def ups_efficiency_curve(transformer_based: bool, industrial: bool, points: int = 21) -> list[tuple[float, float]]:
    curve = []
    for i in range(points):
        load_frac = i / (points - 1) * 1.2  # 0 to 120%
        eff = efficiency_at_load(load_frac, transformer_based, industrial)
        curve.append((load_frac * 100, eff * 100))
    return curve

def annual_energy_loss(kva: float, load_frac: float, hours_per_year: int = 8760,
                       transformer_based: bool = False, industrial: bool = False) -> dict:
    eff = efficiency_at_load(load_frac, transformer_based, industrial)
    input_kw = (kva * load_frac * 0.9) / eff  # assume output PF 0.9
    output_kw = kva * load_frac * 0.9
    loss_kw = input_kw - output_kw
    annual_kwh = loss_kw * hours_per_year
    return {"efficiency": eff, "loss_kw": loss_kw, "annual_kwh": annual_kwh, "input_kw": input_kw}

def suggest_frame_size(required_kva: float, available_frames: list[float] | None = None) -> float:
    if available_frames is None:
        available_frames = [1, 3, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 150, 200, 250, 300, 400, 500, 600, 800, 1000]
    for f in sorted(available_frames):
        if f >= required_kva:
            return float(f)
    raise ValueError("No available UPS frame meets the required kVA")

def validate_topology(transformer_based: bool, industrial: bool, load_type: str = "mixed") -> list[str]:
    warnings = []
    if not transformer_based and industrial and load_type == "inductive":
        warnings.append("Transformerless UPS with high-inductive industrial load: consider transformer-based for galvanic isolation and overload tolerance.")
    if transformer_based and not industrial:
        warnings.append("Transformer-based UPS in commercial mode: efficiency 88-92%, verify footprint and weight.")
    return warnings

def overload_capability(transformer_based: bool, industrial: bool) -> dict:
    """Topology alone cannot determine overload capability."""
    raise ValueError("Product-specific overload ratings and operating conditions are required")
