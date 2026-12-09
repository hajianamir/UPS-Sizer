import xml.etree.ElementTree as ET

import pytest

from ups_sizer.diagrams.sld import generate_sld_graphviz_dot, generate_sld_svg, svg_to_png


def config(**updates):
    values = {
        "kva": 10, "input_phases": 1, "input_voltage": 230, "output_phases": 1, "output_voltage": 230,
        "redundancy": "N", "pulses": 6, "battery_model": "CSB HR1234W", "battery_string_voltage": 276,
        "n_series": 23, "n_parallel": 6, "autonomy_minutes": 30, "module_kva": 10, "chemistry": "VRLA/AGM",
    }
    values.update(updates)
    return values


@pytest.mark.parametrize("updates", [
    {}, {"input_phases": 3, "output_phases": 3, "input_voltage": 400, "output_voltage": 400},
    {"input_phases": 3, "output_phases": 3, "input_voltage": 400, "output_voltage": 400,
     "redundancy": "2N", "transformer_based": True},
])
def test_sld_renders_valid_svg_for_topologies(updates):
    svg = generate_sld_svg(config(**updates))
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert "NOT FOR WIRING" in svg
    assert "Battery" in svg or "BAT" in svg


def test_uniwire_is_primary_when_available():
    pytest.importorskip("uniwire")
    svg = generate_sld_svg(config(), backend="uniwire")
    assert 'data-ups-sizer-renderer="uniwire"' in svg
    ET.fromstring(svg)


def test_builtin_fallback_contains_required_nodes():
    svg = generate_sld_svg(config(redundancy="N+1"), backend="builtin")
    for text in ("Utility", "Rectifier", "DC bus", "Battery string", "Inverter", "Static bypass", "Maintenance bypass", "Critical load"):
        assert text in svg


def test_dual_bus_fallback_has_two_trains():
    svg = generate_sld_svg(config(redundancy="2N"), backend="builtin")
    assert "Utility A" in svg and "Utility B" in svg
    assert "dual independent buses" in svg


def test_graphviz_dot_describes_power_path():
    dot = generate_sld_graphviz_dot(config())
    assert "digraph SLD" in dot
    assert "Rectifier" in dot and "Battery" in dot and "Static Bypass" in dot


def test_svg_to_png(tmp_path):
    path = tmp_path / "sld.png"
    svg_to_png(generate_sld_svg(config(), backend="builtin"), path, width=800)
    assert path.read_bytes().startswith(b"\x89PNG")
    assert path.stat().st_size > 1000
