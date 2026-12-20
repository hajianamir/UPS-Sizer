"""Coverage for requirement validation and evidence-based UPS exclusions."""
import math

import pytest
from pydantic import ValidationError

from phylax.core.ups_sizing import (
    UPSOperatingPoint, UPSOverloadPoint, UPSProduct,
    ieee519_current_limits, load_ups_catalog, size_ups,
)
from tests.test_ups_sizing import product, requirements


@pytest.mark.parametrize("updates", [
    {"dc_min_voltage": 180},
    {"dc_min_voltage": 480, "dc_max_voltage": 180},
    {"available_frames": [0]},
    {"available_frames": [math.inf]},
    {"preferred_module_kva": 12, "available_frames": [10, 15]},
    {"pcc_voltage_v": 400, "pcc_short_circuit_current_a": 1000},
    {"peak_kva": 9, "peak_duration_s": 30},
])
def test_additional_invalid_requirements_are_rejected(updates):
    with pytest.raises(ValidationError):
        requirements(**updates)


@pytest.mark.parametrize("updates", [
    {"manufacturer": ""},
    {"rating_kva": 10, "rating_kw": 15},
    {"overload_points": [UPSOverloadPoint(load_percent=120, duration_seconds=60)] * 2},
    {"battery_dc_min_v": 180},
    {"battery_dc_min_v": 480, "battery_dc_max_v": 180},
    {"acquisition_cost": 100},
])
def test_additional_invalid_products_are_rejected(updates):
    with pytest.raises(ValidationError):
        product(**updates)


def test_catalog_loads_lists_objects_and_rejects_invalid_roots(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text('[{"manufacturer": "Example"}]', encoding="utf-8")
    with pytest.raises(ValidationError):
        load_ups_catalog(path)
    path.write_text('{"products": []}', encoding="utf-8")
    assert load_ups_catalog(path) == []
    path.write_text('{"products": "not a list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="products"):
        load_ups_catalog(path)
    path.write_text("null", encoding="utf-8")
    with pytest.raises(ValueError, match="catalog"):
        load_ups_catalog(path)


def test_module_count_validation_reaches_public_frame_screen():
    with pytest.raises(ValueError, match="No frame/module combination"):
        size_ups(requirements(load_kva=100, available_frames=[10], architecture_preference="monolithic"))


def test_preferred_frame_and_monolithic_constraints_are_screened():
    result = size_ups(requirements(load_kva=12, preferred_module_kva=15,
                                   available_frames=[10, 15, 20]))
    assert result["selected"]["module_kva"] == 15
    with pytest.raises(ValueError, match="No frame/module combination"):
        size_ups(requirements(load_kva=12, available_frames=[10], architecture_preference="monolithic"))


def test_explicit_topology_pulses_and_pcc_warnings():
    result = size_ups(requirements(topology_preference="line-interactive", pulses_preference="12",
                                   pcc_voltage_v=110000, pcc_short_circuit_current_a=10000,
                                   pcc_max_demand_current_a=100))
    assert result["suggested_pulses"] == 12
    assert result["harmonic_limits"] is None
    assert result["suggested_topology"] == "line-interactive"
    assert any("not normally consistent with VFI" in warning for warning in result["warnings"])
    assert any("not implemented" in warning for warning in result["warnings"])
    result = size_ups(requirements(requires_isolation=True))
    assert result["suggested_topology"] == "transformer-based"


def test_product_rejects_incompatible_electrical_and_environmental_requirements():
    result = size_ups(requirements(required_dynamic_class="2"), [product(iec_dynamic_class="3")])
    reasons = result["ranked_products"][0]["rejection_reasons"]
    assert any("dynamic performance" in reason for reason in reasons)
    result = size_ups(requirements(topology_preference="transformer-based",
                                   requires_isolation=True, pulses_preference="18"), [product()])
    reasons = result["ranked_products"][0]["rejection_reasons"]
    assert any("topology" in reason for reason in reasons)
    assert any("isolation" in reason for reason in reasons)
    assert any("pulse count" in reason for reason in reasons)


def test_product_rejects_phase_voltage_frequency_and_environment_mismatches():
    result = size_ups(requirements(max_ambient_c=50, altitude_m=2000), [product()])
    reasons = result["ranked_products"][0]["rejection_reasons"]
    assert any("ambient" in reason for reason in reasons)
    assert any("altitude" in reason for reason in reasons)
    result = size_ups(requirements(input_phases=1, output_phases=1, input_voltage=230,
                                   output_voltage=230, frequency_hz=60), [product()])
    reasons = result["ranked_products"][0]["rejection_reasons"]
    assert sum("does not match required" in reason for reason in reasons) == 5


def test_product_architecture_and_preferred_frame_constraints():
    # Modular products may add enough base modules to carry the design kW;
    # the resulting post-failure loading remains within continuous rating.
    result = size_ups(requirements(load_kva=10, growth_margin_pct=100), [product(rating_kva=10, rating_kw=4)])
    assert result["status"] == "product-backed"
    assert result["selected"]["base_modules"] == 5
    assert result["selected"]["post_failure_kw_pct"] == pytest.approx(90)
    result = size_ups(requirements(load_kva=11, architecture_preference="monolithic"), [
        product(rating_kva=10, rating_kw=10,
                operating_points=[UPSOperatingPoint(load_percent=100, efficiency=.96,
                                                     input_power_factor=.99, input_thdi_percent=4)])])
    assert any("Monolithic" in reason for reason in result["ranked_products"][0]["rejection_reasons"])
    result = size_ups(requirements(preferred_module_kva=20, available_frames=[15, 20]), [product()])
    assert any("preferred module" in reason for reason in result["ranked_products"][0]["rejection_reasons"])


def test_product_dc_window_and_performance_screens():
    undocumented = size_ups(requirements(dc_min_voltage=180, dc_max_voltage=480), [product()])
    assert any("DC voltage window is not documented" in reason
               for reason in undocumented["ranked_products"][0]["rejection_reasons"])
    incompatible = product(battery_dc_min_v=240, battery_dc_max_v=450)
    result = size_ups(requirements(dc_min_voltage=180, dc_max_voltage=480), [incompatible])
    assert any("does not cover" in reason for reason in result["ranked_products"][0]["rejection_reasons"])
    low = product(operating_points=[UPSOperatingPoint(load_percent=100 / 3, efficiency=.90,
                                                       input_power_factor=.99, input_thdi_percent=12)])
    result = size_ups(requirements(min_efficiency_pct=95, max_input_thdi_pct=8), [low])
    reasons = result["ranked_products"][0]["rejection_reasons"]
    assert any("efficiency is below" in reason for reason in reasons)
    assert any("THDi exceeds" in reason for reason in reasons)


def test_cost_efficiency_footprint_ranking_and_currency_fallback():
    candidates = [
        product(model="A", acquisition_cost=120, currency="EUR", footprint_m2=2),
        product(model="B", acquisition_cost=100, currency="EUR", footprint_m2=3,
                operating_points=[UPSOperatingPoint(load_percent=100 / 3, efficiency=.97,
                                                     input_power_factor=.99, input_thdi_percent=4)]),
        product(model="C", footprint_m2=1),
    ]
    for priority, expected in (("cost", "B"), ("efficiency", "B"), ("footprint", "C"), ("balanced", "B")):
        result = size_ups(requirements(selection_priority=priority), candidates)
        assert result["selected"]["model"] == expected
    mixed = [candidates[0], product(model="USD", acquisition_cost=50, currency="USD")]
    result = size_ups(requirements(selection_priority="cost"), mixed)
    assert any("multiple currencies" in warning for warning in result["warnings"])
    assert "balanced" in result["selection_basis"]
    assert [row["rank"] for row in result["ranked_products"]] == [1, 2]


def test_no_product_catalog_needed_when_evidence_not_required():
    result = size_ups(requirements(require_product_evidence=False))
    assert not any("No UPS product catalog" in warning for warning in result["warnings"])


@pytest.mark.parametrize("ratio,expected", [(10, 4), (20, 7), (50, 10), (100, 12), (1000, 12)])
def test_ieee_519_ratio_boundaries(ratio, expected):
    limits = ieee519_current_limits(pcc_voltage_v=400, short_circuit_current_a=ratio * 100, max_demand_current_a=100)
    assert limits["individual_limits_pct"]["2<=h<11"] == expected


@pytest.mark.parametrize("value", [0, -1, math.inf, math.nan, True])
def test_ieee_519_rejects_invalid_values(value):
    with pytest.raises(ValueError, match="finite and positive"):
        ieee519_current_limits(pcc_voltage_v=value, short_circuit_current_a=10000, max_demand_current_a=100)


def test_ieee_519_above_highest_ratio_boundary_uses_last_published_row():
    limits = ieee519_current_limits(pcc_voltage_v=400, short_circuit_current_a=200000, max_demand_current_a=100)
    assert limits["individual_limits_pct"]["2<=h<11"] == 15
    assert limits["tdd_limit_pct"] == 20


def test_ieee_519_exactly_1000_ratio_uses_stricter_lower_band():
    limits = ieee519_current_limits(pcc_voltage_v=400, short_circuit_current_a=100000, max_demand_current_a=100)
    assert limits["isc_il_ratio"] == 1000
    assert limits["individual_limits_pct"]["2<=h<11"] == 12
    assert limits["tdd_limit_pct"] == 15
