"""Redundancy engine: N, N+1, N+2, 2N, 2(N+1)."""
from __future__ import annotations
import math

def modules_needed(load_kva: float, module_kva: float, scheme: str) -> dict:
    if not all(math.isfinite(x) and x > 0 for x in (load_kva, module_kva)):
        raise ValueError("load and module kVA must be finite and positive")
    base = math.ceil(load_kva / module_kva)
    scheme = scheme.strip().upper().replace(" ", "")
    if scheme == "N":
        n = base
        buses = 1
    elif scheme == "N+1":
        n = base + 1
        buses = 1
    elif scheme == "N+2":
        n = base + 2
        buses = 1
    elif scheme == "2N":
        n = base * 2
        buses = 2
    elif scheme == "2(N+1)":
        n = (base + 1) * 2
        buses = 2
    else:
        raise ValueError(f"Unknown redundancy scheme: {scheme}")
    normal_load_pct = (load_kva / (n * module_kva) * 100) if n else 0
    # Post-failure: for single-bus, lose 1 module (or 2 for N+2 worst case? use 1 for N+1, 2 for N+2)
    if buses == 2:
        # Each bus carries half load normally; post-failure one bus carries full load
        per_bus_modules = n // 2
        post_failure_load_pct = (load_kva / (per_bus_modules * module_kva) * 100) if per_bus_modules else 999
        # Also single module failure within bus
        single_fail_pct = ( (load_kva/2) / ((per_bus_modules-1)*module_kva) * 100) if per_bus_modules > 1 else 999
    else:
        if scheme == "N+2":
            post_failure_load_pct = (load_kva / ((n-2)*module_kva) * 100) if n > 2 else 999
        else:
            post_failure_load_pct = (load_kva / ((n-1)*module_kva) * 100) if n > 1 else 999
        single_fail_pct = post_failure_load_pct
    overload = post_failure_load_pct > 100
    # Overload window check: allow up to 125% for 5 min, 150% for 1 min (industrial transformer-based)
    # No capability or duration can be inferred from topology alone.
    within_overload_window = None
    return {
        "warning": "Capacity estimate assumes equal sharing and full transfer; it does not verify transfer capability or uninterrupted service.",
        "scheme": scheme,
        "base_modules": base,
        "total_modules": n,
        "buses": buses,
        "normal_load_pct": normal_load_pct,
        "post_failure_load_pct": post_failure_load_pct,
        "single_module_fail_pct": single_fail_pct,
        "overload": overload,
        "within_overload_window": within_overload_window,
        "module_kva": module_kva,
        "load_kva": load_kva,
    }

def redundancy_summary(load_kva: float, module_kva: float) -> list[dict]:
    return [modules_needed(load_kva, module_kva, s) for s in ["N", "N+1", "N+2", "2N", "2(N+1)"]]
