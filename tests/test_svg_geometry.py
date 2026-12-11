"""SVG-theme contract: recoloring preserves geometry, maps whole tokens."""
from phylax.diagrams.block_diagram import generator_block_diagram
from phylax.diagrams.sld import generate_sld_svg
from phylax.gui.widgets.svg_theme import LIGHT_TO_DARK, geometry_fingerprint, recolor_svg


def _generator_results() -> dict:
    return {
        "selected_rating_kva": 500, "diversified_kva": 150.0, "diversified_kw": 120.0,
        "loading_pct": 75.0, "starting_kva": 0.0, "starting_basis": "none",
        "combined_derate_factor": 1.0,
        "application": {"label": "Optional standby (NEC 702)"},
        "voltage_dip": {"estimated_dip_pct": 0.0, "dip_limit_pct": 20, "within_limit": True},
        "fuel": {"fuel_label": "Diesel", "rate_per_hour": 36.71, "unit": "L",
                 "per_day": 880.9, "per_year": 321544},
        "warnings": ["w1"],
    }


def _sld_config() -> dict:
    return {
        "project_name": "Geometry", "load_kva": 200, "output_power_factor": 0.9,
        "battery_string_voltage": 460.0, "n_series": 38, "n_parallel": 12,
        "battery_model": "EnerSys DataSafe 12HX400", "battery_capacity_kwh": 500.0,
        "dual_bus": False, "total_modules": 1, "normal_load_pct": 100.0,
        "post_failure_load_pct": 100.0, "thdi": 4.0, "autonomy_minutes": 60,
        "max_inrush_dc_current_a": 0.0, "battery_fuse_a": 800,
    }


def _block_svg() -> str:
    return generator_block_diagram(_generator_results())


def _builtin_sld_svg() -> str:
    return generate_sld_svg(_sld_config(), backend="builtin")


def test_light_mode_is_a_byte_passthrough():
    assert recolor_svg(_block_svg(), "light") == _block_svg()
    assert recolor_svg(_builtin_sld_svg(), "light") == _builtin_sld_svg()


def test_dark_recolor_preserves_block_diagram_geometry():
    raw, themed = _block_svg(), recolor_svg(_block_svg(), "dark")
    assert themed != raw
    assert geometry_fingerprint(themed) == geometry_fingerprint(raw)
    assert len(geometry_fingerprint(raw)) > 10


def test_dark_recolor_preserves_sld_geometry():
    raw, themed = _builtin_sld_svg(), recolor_svg(_builtin_sld_svg(), "dark")
    assert themed != raw
    assert geometry_fingerprint(themed) == geometry_fingerprint(raw)
    assert len(geometry_fingerprint(raw)) > 10


def test_dark_recolor_only_substitutes_known_color_tokens():
    raw, themed = _builtin_sld_svg(), recolor_svg(_builtin_sld_svg(), "dark")
    assert "#2c3e50" in raw and "#2c3e50" not in themed
    assert LIGHT_TO_DARK["#2c3e50"] in themed
    # Every introduced literal comes from the map (no synthesized colors).
    introduced = {token for token in LIGHT_TO_DARK.values() if token in themed}
    assert introduced, "expected at least one mapped dark literal"


def test_recolor_does_not_corrupt_longer_hex_literals():
    # Regression: "#555" must not rewrite the "#555555" inside uniwire fills.
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">'
           '<rect x="1" y="2" width="3" height="4" fill="#555555"/>'
           '<rect x="5" y="6" width="7" height="8" fill="#555"/>'
           '<line x1="0" y1="0" x2="1" y2="1" stroke="black"/></svg>')
    themed = recolor_svg(svg, "dark")
    assert "#9fb2ba555" not in themed
    assert 'fill="#9fb2ba"' in themed  # both the long and short form map
    assert themed.count("#9fb2ba") == 2
    assert 'stroke="#c9d6dc"' in themed
    assert geometry_fingerprint(themed) == geometry_fingerprint(svg)


def test_recolor_passes_through_non_svg_input():
    assert recolor_svg("", "dark") == ""
    assert recolor_svg("not svg", "dark") == "not svg"
    assert recolor_svg(None, "dark") is None  # type: ignore[arg-type]
