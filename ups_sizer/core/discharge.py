"""Traceable single-period constant-power battery sizing.

Manufacturer discharge data is required. This module does not predict a voltage
curve, variable-power duty cycle, lithium BMS behaviour, or installed runtime.
"""
from __future__ import annotations
import math


def _positive(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return float(value)


def size_constant_power(*, output_power_w: float, inverter_efficiency: float,
                        runtime_minutes: float, blocks_per_string: int,
                        cells_per_block: int, end_voltage_per_cell: float,
                        max_charge_voltage_per_cell: float,
                        inverter_min_dc_voltage: float, inverter_max_dc_voltage: float,
                        manufacturer_table: list[dict], age_factor: float,
                        temperature_factor: float, design_factor: float) -> dict:
    """Select parallel strings against a manufacturer constant-power datum.

    Table rows must contain runtime_minutes, end_voltage_per_cell and
    watts_per_block for the SAME block, temperature and initial state of
    charge. Only exact, unambiguous rows are accepted; no interpolation or
    extrapolation. Obtain correction factors and voltage limits from the
    manufacturer. Power corrections are a screening assumption, not certified
    runtime; seek vendor approval of the finished design.
    """
    output_power_w = _positive(output_power_w, 'output_power_w')
    efficiency = _positive(inverter_efficiency, 'inverter_efficiency')
    if efficiency > 1:
        raise ValueError('inverter_efficiency cannot exceed 1')
    runtime = _positive(runtime_minutes, 'runtime_minutes')
    end_v = _positive(end_voltage_per_cell, 'end_voltage_per_cell')
    charge_v = _positive(max_charge_voltage_per_cell, 'max_charge_voltage_per_cell')
    dc_min = _positive(inverter_min_dc_voltage, 'inverter_min_dc_voltage')
    dc_max = _positive(inverter_max_dc_voltage, 'inverter_max_dc_voltage')
    if dc_min > dc_max:
        raise ValueError('inverter minimum voltage exceeds maximum')
    if charge_v < end_v:
        raise ValueError('maximum charge voltage is below end voltage')
    if any(isinstance(n, bool) or not isinstance(n, int) or n <= 0 for n in (blocks_per_string, cells_per_block)):
        raise ValueError('series block and cell counts must be positive integers')
    factors = [_positive(x, n) for x, n in ((age_factor, 'age_factor'), (temperature_factor, 'temperature_factor'), (design_factor, 'design_factor'))]
    if any(x < 1 for x in factors):
        raise ValueError('correction factors must be >= 1; use manufacturer justification for any credit')
    cells = blocks_per_string * cells_per_block
    end_string_v, max_string_v = cells * end_v, cells * charge_v
    if end_string_v < dc_min:
        raise ValueError('end-of-discharge string voltage is below inverter DC minimum')
    if max_string_v > dc_max:
        raise ValueError('maximum charging string voltage exceeds inverter DC maximum')
    matches = []
    for row in manufacturer_table:
        t = _positive(row['runtime_minutes'], 'table runtime_minutes')
        v = _positive(row['end_voltage_per_cell'], 'table end_voltage_per_cell')
        w = _positive(row['watts_per_block'], 'table watts_per_block')
        if math.isclose(t, runtime, rel_tol=1e-9, abs_tol=1e-9) and math.isclose(v, end_v, rel_tol=1e-9, abs_tol=1e-9):
            matches.append(w)
    if len(matches) != 1:
        raise ValueError('exactly one manufacturer datum is required for runtime and end voltage')
    battery_power = output_power_w / efficiency
    corrected_power = battery_power * math.prod(factors)
    per_string = blocks_per_string * matches[0]
    strings = math.ceil(corrected_power / per_string)
    return {'battery_power_w': battery_power, 'corrected_power_w': corrected_power,
            'manufacturer_watts_per_block': matches[0], 'watts_per_string': per_string,
            'parallel_strings': strings, 'total_blocks': strings * blocks_per_string,
            'end_string_voltage_v': end_string_v, 'max_charge_string_voltage_v': max_string_v,
            'runtime_minutes': runtime, 'age_factor': factors[0], 'temperature_factor': factors[1],
            'design_factor': factors[2], 'source_warning': 'Screening only; obtain manufacturer verification.'}
