"""Manufacturer-data recharge screening, not a battery charging simulation."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict, Field, model_validator


class RechargeInputs(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    bank_capacity_ah: float = Field(gt=0)
    discharged_fraction: float = Field(gt=0, le=1)
    charger_max_a: float = Field(gt=0)
    simultaneous_dc_load_a: float = Field(ge=0)
    battery_max_charge_a: float = Field(gt=0)
    available_recharge_h: float = Field(gt=0)
    manufacturer_recharge_time_h: float | None = Field(default=None, gt=0)
    manufacturer_conditions_match: bool | None = None
    evidence: str = Field(min_length=1)

    @model_validator(mode='after')
    def validate_evidence(self):
        if not self.evidence.strip():
            raise ValueError('evidence must identify the rating sources')
        return self


def screen_recharge(data: RechargeInputs) -> dict:
    """Compare operating limits, a theoretical lower bound, and vendor data.

    Lower bound assumes constant maximum current and no charging losses or
    taper. Battery and charger limits must both refer to the complete bank.
    Manufacturer recharge time is only considered if its duty, temperature,
    SOC, charger settings and battery configuration have been matched.
    """
    available_a = min(data.charger_max_a - data.simultaneous_dc_load_a, data.battery_max_charge_a)
    lower_bound = data.bank_capacity_ah * data.discharged_fraction / available_a if available_a > 0 else None
    if available_a <= 0 or (lower_bound is not None and lower_bound > data.available_recharge_h):
        status = 'cannot_meet_under_assumptions'
    elif data.manufacturer_recharge_time_h is None or data.manufacturer_conditions_match is not True:
        status = 'unknown'
    elif data.manufacturer_recharge_time_h < lower_bound:
        status = 'inconsistent_evidence'
    elif data.manufacturer_recharge_time_h > data.available_recharge_h:
        status = 'manufacturer_time_exceeds_available'
    else:
        status = 'manufacturer_time_within_available'
    return {'status': status, 'available_battery_current_a': max(0.0, available_a),
            'theoretical_minimum_h': lower_bound,
            'manufacturer_recharge_time_h': data.manufacturer_recharge_time_h,
            'evidence': data.evidence,
            'warning': 'Lower bound is not a recharge prediction; obtain manufacturer-confirmed charging and installed-system verification.'}
