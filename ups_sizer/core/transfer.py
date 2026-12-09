"""Capacity checks for dual-bus architectures with explicit transfer evidence."""
from __future__ import annotations
import math


def check_dual_bus(*, load_kva: float, modules_per_bus: int, module_kva: float,
                   normal_a_fraction: float, can_transfer_all_load: bool | None,
                   transfer_verified: bool) -> dict:
    """Capacity arithmetic, not proof of continuity or protection coordination.

    Assumes identical UPS modules and shared, balanced loading on each bus.
    A complete-bus failure is survivable by capacity only if all load can be
    transferred to the other bus. Actual transfer requires tested equipment and
    independent engineering; caller must document evidence externally.
    """
    for name, value in [('load_kva', load_kva), ('module_kva', module_kva)]:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'{name} must be finite and positive')
    if isinstance(modules_per_bus, bool) or not isinstance(modules_per_bus, int) or modules_per_bus < 1:
        raise ValueError('modules_per_bus must be a positive integer')
    if isinstance(normal_a_fraction, bool) or not isinstance(normal_a_fraction, (int, float)) or not math.isfinite(normal_a_fraction) or not 0 <= normal_a_fraction <= 1:
        raise ValueError('normal_a_fraction must be in [0, 1]')
    if can_transfer_all_load is not None and not isinstance(can_transfer_all_load, bool):
        raise ValueError('can_transfer_all_load must be true, false or unknown')
    if not isinstance(transfer_verified, bool):
        raise ValueError('transfer_verified must be a boolean')
    cap = modules_per_bus * module_kva
    a, b = load_kva * normal_a_fraction, load_kva * (1 - normal_a_fraction)
    normal_a_pct, normal_b_pct = 100*a/cap, 100*b/cap
    survivor_pct = 100*load_kva/cap
    if can_transfer_all_load is False:
        survives_bus_loss = False
    elif can_transfer_all_load is None or not transfer_verified:
        survives_bus_loss = None
    else:
        survives_bus_loss = survivor_pct <= 100
    # Module failure with no transfer across buses; unavailable if none left.
    def after_module_failure(bus_load):
        if modules_per_bus == 1:
            return None
        return 100 * bus_load / ((modules_per_bus - 1) * module_kva)
    return {'normal_a_pct': normal_a_pct, 'normal_b_pct': normal_b_pct,
            'normal_capacity_ok': normal_a_pct <= 100 and normal_b_pct <= 100,
            'remaining_bus_pct_if_all_transferred': survivor_pct,
            'a_single_module_failure_pct_no_transfer': after_module_failure(a),
            'b_single_module_failure_pct_no_transfer': after_module_failure(b),
            'bus_loss_survives_screening': survives_bus_loss,
            'warning': 'Capacity screening only; synchronization, transfers, switchgear, protection and independence require engineering verification.'}
