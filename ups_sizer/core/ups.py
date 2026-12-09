"""UPS topology, rectifier, efficiency and power-path calculations."""
from __future__ import annotations

import math

from .standards import PULSE_CHARACTERISTICS, efficiency_at_load


def _validate_power_inputs(kva: float, voltage: float, phases: int) -> None:
    if isinstance(kva, bool) or isinstance(voltage, bool) or not math.isfinite(kva) or kva <= 0 or not math.isfinite(voltage) or voltage <= 0:
        raise ValueError("kVA and voltage must be finite and positive")
    if phases not in (1, 3):
        raise ValueError("phase count must be 1 or 3")


def input_current(kva: float, voltage: float, phases: int, pf: float = 0.9, *,
                  output_pf: float = 1.0, efficiency: float = 1.0) -> float:
    """Input RMS current; excludes recharge and assumes balanced three-phase supply."""
    _validate_power_inputs(kva, voltage, phases)
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 < x <= 1
               for x in (pf, output_pf, efficiency)):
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
    return {**PULSE_CHARACTERISTICS[pulses],
            "warning": "Illustrative assumption/typical range only; not manufacturer data or IEEE 519 compliance evidence"}


def harmonic_spectrum(pulses: int) -> dict[int, float]:
    """Illustrative individual harmonic percentages of fundamental current."""
    spectra = {
        6: {5: 28.0, 7: 18.0, 11: 7.0, 13: 5.0, 17: 3.0, 19: 2.0},
        12: {5: 2.0, 7: 1.5, 11: 9.0, 13: 6.0, 23: 3.0, 25: 2.0},
        18: {5: 1.0, 7: 0.8, 11: 2.5, 13: 2.0, 17: 1.0, 19: 0.8, 23: 2.5, 25: 2.0},
    }
    if pulses not in spectra:
        raise ValueError("pulse count must be 6, 12, or 18")
    return spectra[pulses]


def recommend_pulses(kva: float, industrial: bool) -> tuple[int, str]:
    if not math.isfinite(kva) or kva <= 0:
        raise ValueError("kVA must be finite and positive")
    if industrial and kva >= 300:
        return 18, "18-pulse may reduce harmonics above 300 kVA industrial; confirm manufacturer THDi and site PCC study"
    if kva >= 100:
        return 12, "12-pulse recommended for ≥100 kVA as a screening default"
    return 6, "6-pulse suitable as a screening default below 100 kVA"


def ups_efficiency_curve(transformer_based: bool, industrial: bool, points: int = 21) -> list[tuple[float, float]]:
    if points < 2:
        raise ValueError("At least two curve points are required")
    return [(i / (points - 1) * 120, efficiency_at_load(i / (points - 1) * 1.2, transformer_based, industrial) * 100)
            for i in range(points)]


def annual_energy_loss(kva: float, load_frac: float, hours_per_year: int = 8760,
                       transformer_based: bool = False, industrial: bool = False,
                       output_pf: float = 0.9) -> dict:
    if not 0 <= load_frac <= 1.2 or not 0 < output_pf <= 1 or not 0 <= hours_per_year <= 8784:
        raise ValueError("Invalid load fraction, output PF or annual hours")
    eff = efficiency_at_load(load_frac, transformer_based, industrial)
    output_kw = kva * load_frac * output_pf
    input_kw = output_kw / eff
    loss_kw = input_kw - output_kw
    return {"efficiency": eff, "loss_kw": loss_kw, "annual_kwh": loss_kw * hours_per_year,
            "input_kw": input_kw, "output_kw": output_kw}


def suggest_frame_size(required_kva: float, available_frames: list[float] | None = None) -> float:
    if not math.isfinite(required_kva) or required_kva <= 0:
        raise ValueError("Required kVA must be finite and positive")
    if available_frames is None:
        available_frames = [1, 3, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 150, 200, 250, 300, 400, 500, 600, 800, 1000]
    for frame in sorted(available_frames):
        if frame >= required_kva:
            return float(frame)
    raise ValueError("No available UPS frame meets the required kVA")


def iec_classification(topology: str, online_double_conversion: bool = True) -> dict:
    """Typical mapping only; IEC 62040-3 classification is performance-based."""
    if topology not in ("transformerless", "transformer-based", "line-interactive", "offline"):
        raise ValueError("Unknown UPS topology")
    if online_double_conversion:
        return {"typical_class": "VFI", "description": "Voltage and frequency independent; typical online double-conversion",
                "warning": "Only the manufacturer's IEC 62040-3 declaration establishes classification."}
    if topology == "line-interactive":
        return {"typical_class": "VI", "description": "Voltage independent, frequency dependent", "warning": "Confirm load frequency tolerance."}
    return {"typical_class": "VFD", "description": "Voltage and frequency dependent", "warning": "Confirm load tolerance and transfer time."}


def validate_topology(transformer_based: bool, industrial: bool, load_type: str = "mixed") -> list[str]:
    warnings = []
    if not transformer_based and industrial and load_type == "inductive":
        warnings.append("Transformerless UPS with high-inductive industrial load: consider transformer-based for galvanic isolation and overload tolerance.")
    if transformer_based and not industrial:
        warnings.append("Transformer-based UPS in commercial mode: lower efficiency and larger footprint; verify lifecycle cost.")
    if transformer_based and industrial:
        warnings.append("Transformer-based industrial topology selected; product-specific overload (e.g. 150% for 1 min) must be confirmed, not inferred.")
    return warnings


def overload_capability(transformer_based: bool, industrial: bool) -> dict:
    """Topology alone cannot determine overload capability."""
    raise ValueError("Product-specific overload ratings and operating conditions are required")
