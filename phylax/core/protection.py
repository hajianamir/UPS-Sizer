"""DC protection screening using supplied equipment and system data.

This is not a short-circuit study, time-current-curve study, or compliance
certification. Results are conditional comparisons, not a protection design.
"""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DCProtectionInputs(BaseModel):
    """Ratings must be applicable to the actual DC voltage and installation."""
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    max_system_dc_v: float = Field(gt=0)
    device_dc_voltage_rating_v: float = Field(gt=0)
    device_continuous_rating_a: float = Field(gt=0)
    max_continuous_current_a: float = Field(gt=0)
    adjusted_conductor_ampacity_a: float = Field(gt=0)
    max_available_fault_a: float = Field(gt=0)
    min_available_fault_a: float = Field(gt=0)
    device_dc_interrupting_rating_a: float = Field(gt=0)
    equipment_sccr_a: float = Field(gt=0)
    device_rated_for_dc_polarity_and_poles: bool | None = None
    minimum_fault_clearing_confirmed: bool | None = None
    selectivity_study_confirmed: bool | None = None
    documentation: str = Field(min_length=1)

    @model_validator(mode='after')
    def valid_fault_range(self):
        if self.min_available_fault_a > self.max_available_fault_a:
            raise ValueError('minimum fault current cannot exceed maximum')
        if not self.documentation.strip():
            raise ValueError('documentation must identify engineering data sources')
        return self


class Check(BaseModel):
    name: str
    result: Literal['pass', 'fail', 'unknown']
    detail: str


def screen_dc_protection(data: DCProtectionInputs) -> dict:
    """Evaluate necessary checks only; pass does not establish protection.

    Continuous rating versus ampacity is a conservative screen, not a code
    sizing rule. Separate upstream and downstream faults, all sources, fuse
    minimum breaking ratings, manufacturer curve tolerances, conductor thermal
    withstand, poles, polarity and jurisdictional requirements must be studied.
    """
    checks: list[Check] = []
    def comparison(name: str, ok: bool, detail: str):
        checks.append(Check(name=name, result='pass' if ok else 'fail', detail=detail))
    def evidence(name: str, value: bool | None, detail: str):
        checks.append(Check(name=name, result='unknown' if value is None else 'pass' if value else 'fail', detail=detail))
    comparison('dc_voltage', data.device_dc_voltage_rating_v >= data.max_system_dc_v,
               f'device {data.device_dc_voltage_rating_v:g} Vdc; system maximum {data.max_system_dc_v:g} Vdc')
    comparison('continuous_current', data.device_continuous_rating_a >= data.max_continuous_current_a,
               f'device {data.device_continuous_rating_a:g} A; maximum continuous current {data.max_continuous_current_a:g} A')
    comparison('conductor_ampacity_screen', data.adjusted_conductor_ampacity_a >= data.device_continuous_rating_a,
               f'adjusted ampacity {data.adjusted_conductor_ampacity_a:g} A; device {data.device_continuous_rating_a:g} A')
    comparison('interrupting_rating', data.device_dc_interrupting_rating_a >= data.max_available_fault_a,
               f'DC interrupting rating {data.device_dc_interrupting_rating_a:g} A; maximum fault {data.max_available_fault_a:g} A')
    comparison('equipment_sccr', data.equipment_sccr_a >= data.max_available_fault_a,
               f'equipment SCCR {data.equipment_sccr_a:g} A; maximum fault {data.max_available_fault_a:g} A')
    evidence('dc_poles_and_polarity', data.device_rated_for_dc_polarity_and_poles,
             'Confirm device, pole configuration, DC voltage, polarity and circuit application with manufacturer.')
    evidence('minimum_fault_clearing', data.minimum_fault_clearing_confirmed,
             f'Check device clearing at minimum fault {data.min_available_fault_a:g} A, including required disconnection time.')
    evidence('selectivity', data.selectivity_study_confirmed,
             'Review manufacturer time-current curves, tolerances, fault range and tested device combinations.')
    values = [c.result for c in checks]
    status = 'fail' if 'fail' in values else 'incomplete' if 'unknown' in values else 'screened'
    return {'status': status, 'checks': [c.model_dump() for c in checks], 'documentation': data.documentation,
            'warning': 'Screening only, not design approval or a compliance determination; qualified engineer must validate all assumptions and missing studies.'}
