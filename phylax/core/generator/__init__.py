"""Diesel generator screening engine (new module; UPS engine untouched)."""
from .fuel import diesel_part_load_rate_l_per_h
from .sizing import GeneratorInput, MotorDefinition, load_generator_catalog, size_generator

__all__ = ["GeneratorInput", "MotorDefinition", "diesel_part_load_rate_l_per_h",
           "load_generator_catalog", "size_generator"]
