"""Starting-method reference values, method recommendation and acceleration.

All multipliers are screening defaults. Starter vendor settings and motor
nameplate/IEC 60034-12 or NEMA MG 1 data must supersede these assumptions.
"""

from __future__ import annotations

from typing import Any

METHODS: dict[str, dict[str, Any]] = {
    "DOL": {
        "current_multiplier": 6.5,
        "torque_ratio": 1.0,
        "note": "Highest line inrush; verify network voltage dip and protection coordination.",
    },
    "Star-delta": {
        "current_multiplier": 2.4,
        "torque_ratio": 0.33,
        "note": "About one-third DOL torque; open-transition changeover can cause current/torque transients. Motor must be six-lead and delta-rated at line voltage.",
    },
    "Autotransformer 80%": {
        "current_multiplier": 4.5,
        "torque_ratio": 0.64,
        "note": "80% tap reference; closed/open transition and tap-specific current require vendor data.",
    },
    "Autotransformer 65%": {
        "current_multiplier": 3.0,
        "torque_ratio": 0.42,
        "note": "65% tap reference; reduced torque may not accelerate loaded/high-inertia machinery.",
    },
    "Soft starter": {
        "current_multiplier": 3.0,
        "torque_ratio": 0.75,
        "note": "Adjustable current/torque ramp; confirm torque boost, bypass and starts-per-hour limits.",
    },
    "VFD": {
        "current_multiplier": 1.3,
        "torque_ratio": 1.5,
        "note": "Supply-side current is a screening estimate; drive overload, harmonics, motor cooling and cable limits need vendor verification.",
    },
}


def recommend_method(
    *,
    preference: str,
    torque_model: str,
    inertia_ratio: float,
    speed_control: bool,
    supply_dip_pct: float | None,
    voltage_dip_limit_pct: float,
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if preference != "Auto":
        method = preference
        reasons.append(
            "User-selected starting method; compatibility and network limits still require verification."
        )
    elif speed_control:
        method = "VFD"
        reasons.append(
            "Variable speed is requested; VFD provides process speed control."
        )
    elif supply_dip_pct is not None and supply_dip_pct > voltage_dip_limit_pct:
        method = (
            "VFD"
            if torque_model in ("constant", "constant-power") or inertia_ratio > 4
            else "Soft starter"
        )
        reasons.append(
            f"DOL screening voltage dip {supply_dip_pct:.1f}% exceeds the {voltage_dip_limit_pct:g}% limit."
        )
        reasons.append(
            "Select a reduced-current method; a VFD is favored for high-torque/high-inertia duties."
            if method == "VFD"
            else "A soft starter is a preliminary reduced-current option for this lighter-starting duty."
        )
    elif torque_model == "quadratic":
        method = "Star-delta"
        reasons.append(
            "Quadratic-torque pump/fan duty is a candidate for star-delta where breakaway torque is adequate."
        )
    elif inertia_ratio > 4:
        method = "VFD"
        reasons.append(
            "High reflected inertia favors a controlled VFD acceleration ramp."
        )
    else:
        method = "DOL"
        reasons.append(
            "DOL is the simple default because no speed-control, torque or voltage-dip constraint was entered."
        )
    return method, reasons
