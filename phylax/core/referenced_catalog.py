"""Partially transcribed, traceable manufacturer datasheet extracts.

This is not a replacement for manufacturer-approved, current sizing software.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .discharge import size_constant_power

class PowerRow(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    runtime_minutes: float = Field(gt=0)
    end_voltage_per_cell: float = Field(gt=0)
    watts_per_block: float = Field(gt=0)

class DatasheetExtract(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    brand: str = Field(min_length=1)
    model: str = Field(min_length=1)
    chemistry: str = Field(min_length=1)
    nominal_voltage_v: float = Field(gt=0)
    cells_per_block: int = Field(gt=0, strict=True)
    reference_temperature_c: float
    source_url: str = Field(pattern=r'^https://')
    source_revision: str = Field(min_length=1)
    constant_power_rows: list[PowerRow]
    notes: str

    @model_validator(mode='after')
    def unique_rows(self):
        keys = [(row.runtime_minutes, row.end_voltage_per_cell) for row in self.constant_power_rows]
        if len(keys) != len(set(keys)):
            raise ValueError('duplicate runtime and cutoff')
        return self


def load_referenced_catalog(path: Path | str | None = None) -> list[DatasheetExtract]:
    source = Path(path) if path else Path(__file__).resolve().parent.parent / 'catalogs' / 'referenced' / 'datasheet_extracts.json'
    data = json.loads(source.read_text(encoding='utf-8'))
    return [DatasheetExtract.model_validate(row) for row in data['records']]


def size_from_extract(record: DatasheetExtract, *, table_temperature_c: float, **kwargs) -> dict:
    """Run screening with an explicitly matched datasheet temperature.

    temperature_factor is user-supplied to account for installed conditions;
    this function cannot verify its applicability to the chosen product.
    """
    if not isinstance(table_temperature_c, (float, int)) or not math.isfinite(table_temperature_c) or not math.isclose(table_temperature_c, record.reference_temperature_c, abs_tol=1e-9):
        raise ValueError('Table temperature does not match datasheet reference temperature')
    if not record.constant_power_rows:
        raise ValueError('No constant-power data is available for this extract')
    result = size_constant_power(cells_per_block=record.cells_per_block,
                                 manufacturer_table=[r.model_dump() for r in record.constant_power_rows], **kwargs)
    result.update({'battery_model': record.model, 'battery_brand': record.brand,
                   'table_temperature_c': record.reference_temperature_c,
                   'source_url': record.source_url, 'source_revision': record.source_revision,
                   'datasheet_notes': record.notes})
    return result
