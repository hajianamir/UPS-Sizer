"""Redundancy engine: N, N+1, N+2, 2N and 2(N+1)."""
from __future__ import annotations

import math


def modules_needed(load_kva: float, module_kva: float, scheme: str) -> dict:
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
               for x in (load_kva, module_kva)):
        raise ValueError("load and module kVA must be finite and positive")
    base = math.ceil(load_kva / module_kva)
    normalized = scheme.strip().upper().replace(" ", "")
    if normalized == "N":
        total, buses, lost = base, 1, 0
    elif normalized == "N+1":
        total, buses, lost = base + 1, 1, 1
    elif normalized == "N+2":
        total, buses, lost = base + 2, 1, 2
    elif normalized == "2N":
        total, buses, lost = base * 2, 2, base
    elif normalized == "2(N+1)":
        total, buses, lost = (base + 1) * 2, 2, base + 1
    else:
        raise ValueError(f"Unknown redundancy scheme: {scheme}")
    normal_pct = load_kva / (total * module_kva) * 100
    if buses == 1:
        post_pct = load_kva / ((total - lost) * module_kva) * 100 if total > lost else None
        single_pct = load_kva / ((total - 1) * module_kva) * 100 if total > 1 else None
        states = [
            {"state": "Normal", "available_modules": total, "load_pct": normal_pct},
            {"state": "One module failed", "available_modules": total - 1, "load_pct": single_pct},
        ]
        if normalized == "N+2":
            states.append({"state": "Two modules failed", "available_modules": total - 2, "load_pct": post_pct})
    else:
        per_bus = total // 2
        post_pct = load_kva / (per_bus * module_kva) * 100
        single_pct = (load_kva / 2) / ((per_bus - 1) * module_kva) * 100 if per_bus > 1 else None
        states = [
            {"state": "Normal (balanced A/B)", "available_modules": total, "load_pct": normal_pct},
            {"state": "One module failed, no bus transfer", "available_modules": total - 1, "load_pct": single_pct},
            {"state": "One complete bus lost, all load transferred", "available_modules": per_bus, "load_pct": post_pct},
        ]
    # N sizing consumes all required modules by definition; a single failed
    # module must be assessed against the remaining N-1 units (including when
    # N > 1), not against the unchanged normal nameplate capacity.
    if normalized == "N":
        post_pct = single_pct
        overload = single_pct is None or single_pct > 100
    else:
        overload = post_pct is None or post_pct > 100
    return {
        "warning": "Capacity estimate assumes equal sharing and full transfer; it does not verify transfer capability or uninterrupted service.",
        "scheme": normalized, "base_modules": base, "total_modules": total, "buses": buses,
        "modules_per_bus": total // buses, "normal_load_pct": normal_pct,
        "per_module_normal_load_pct": normal_pct,
        "post_failure_load_pct": post_pct, "single_module_fail_pct": single_pct,
        "post_failure_survives": not overload, "overload": overload,
        "within_overload_window": None, "states": states,
        "module_kva": module_kva, "load_kva": load_kva,
    }


def redundancy_summary(load_kva: float, module_kva: float) -> list[dict]:
    return [modules_needed(load_kva, module_kva, scheme) for scheme in ("N", "N+1", "N+2", "2N", "2(N+1)")]
