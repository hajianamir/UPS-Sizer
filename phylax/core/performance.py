"""UPS performance screening from explicitly provided product test data.

These comparisons are not site acceptance tests or compliance determinations.
"""
from __future__ import annotations
import math
from pydantic import BaseModel, ConfigDict, Field, model_validator


class OperatingPoint(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    load_percent: float = Field(ge=0, le=200)
    efficiency: float = Field(gt=0, le=1)
    input_power_factor: float = Field(gt=0, le=1)
    input_thdi_percent: float = Field(ge=0)


class OverloadPoint(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    load_percent: float = Field(gt=100)
    duration_seconds: float = Field(gt=0)


class UPSPerformance(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    manufacturer: str = Field(min_length=1)
    model: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    conditions: str = Field(min_length=1)
    rating_kva: float = Field(gt=0)
    rating_kw: float | None = Field(default=None, gt=0)
    points: list[OperatingPoint] = Field(min_length=1)
    overload_points: list[OverloadPoint] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_points(self):
        if self.rating_kw is not None and self.rating_kw > self.rating_kva:
            raise ValueError('rated kW cannot exceed rated kVA')
        if any(not text.strip() for text in (self.manufacturer, self.model, self.evidence, self.conditions)):
            raise ValueError('product and evidence fields must not be blank')
        if len({p.load_percent for p in self.points}) != len(self.points):
            raise ValueError('duplicate operating load percentage')
        if len({p.load_percent for p in self.overload_points}) != len(self.overload_points):
            raise ValueError('duplicate overload load percentage')
        return self


def _exact(values, requested):
    # Tolerance only identifies a numerically near point; a published point
    # below the required load must never be used as if it covered the demand.
    matches = [p for p in values
               if math.isclose(p.load_percent, requested, rel_tol=1e-9, abs_tol=1e-9)
               and p.load_percent >= requested]
    if len(matches) != 1:
        raise ValueError('exactly one matching manufacturer load point is required; no interpolation or extrapolation')
    return matches[0]


def assess_performance(product: UPSPerformance, *, load_kva: float, output_power_factor: float,
                       annual_hours: float, conditions_match: bool) -> dict:
    """Estimate energy using an exact manufacturer efficiency point.

    Assumes balanced steady load, unchanged efficiency over all specified hours,
    and no additional battery recharge load. Product conditions must match.
    """
    if not math.isfinite(load_kva) or load_kva <= 0 or not math.isfinite(output_power_factor) or not 0 < output_power_factor <= 1:
        raise ValueError('load kVA and output power factor are invalid')
    if not math.isfinite(annual_hours) or not 0 <= annual_hours <= 8784:
        raise ValueError('annual hours must be in 0..8784')
    if conditions_match is not True:
        raise ValueError('manufacturer operating conditions must be explicitly confirmed')
    load_pct = 100 * load_kva / product.rating_kva
    output_kw = load_kva * output_power_factor
    if load_pct > 100:
        raise ValueError('continuous load exceeds nominal kVA rating; separate overload study required')
    if product.rating_kw is not None and output_kw > product.rating_kw:
        raise ValueError('continuous active load exceeds nominal kW rating; separate overload study required')
    point = _exact(product.points, load_pct)
    input_kw = output_kw / point.efficiency
    return {'load_percent': load_pct, 'output_kw': output_kw,
            'load_kw_percent': 100 * output_kw / product.rating_kw if product.rating_kw is not None else None,
            'output_kw_rating': product.rating_kw, 'input_kw': input_kw,
            'loss_kw': input_kw - output_kw, 'annual_loss_kwh': (input_kw - output_kw) * annual_hours,
            'input_thdi_percent': point.input_thdi_percent, 'input_power_factor': point.input_power_factor,
            'source': product.evidence, 'conditions': product.conditions,
            'warning': 'Steady-state estimate, not a site measurement or harmonic compliance determination.'}


def check_overload(product: UPSPerformance, *, load_percent: float, duration_seconds: float,
                   conditions_match: bool) -> dict:
    if not math.isfinite(load_percent) or load_percent <= 100 or not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError('overload must exceed 100% and duration must be positive')
    if conditions_match is not True:
        return {'status': 'unknown', 'reason': 'manufacturer operating conditions not confirmed'}
    try:
        point = _exact(product.overload_points, load_percent)
    except ValueError:
        return {'status': 'unknown', 'reason': 'no exact manufacturer overload point'}
    return {'status': 'within_published_duration' if duration_seconds <= point.duration_seconds else 'exceeds_published_duration',
            'load_percent': load_percent, 'requested_seconds': duration_seconds,
            'manufacturer_seconds': point.duration_seconds, 'source': product.evidence,
            'warning': 'Screening only; confirm operating mode, temperature, recovery and vendor conditions.'}
