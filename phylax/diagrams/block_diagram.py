"""Block diagrams for the generator, charger and solar screening modules.

Code-first SVG in the same conceptual style as the UPS SLD. Diagrams are
conceptual screening drawings, not wiring or construction documents.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

WIDTH = 960
TITLE_H = 64
ROW_H = 150
FOOTER_H = 48
FONT_FAMILY = "DejaVu Sans, sans-serif"


def _bundled_font_dirs() -> list[str]:
    """Locate matplotlib's bundled DejaVu fonts (shipped in the exe)."""
    try:
        from matplotlib import get_data_path
        directory = Path(get_data_path()) / "fonts" / "ttf"
        return [str(directory)] if directory.is_dir() else []
    except Exception:
        return []


def diagram_to_png(svg: str, output_path: Path | str, width: int = 1600) -> str:
    """Rasterize a module diagram, embedding bundled fonts so text always renders."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        import resvg_py
        output.write_bytes(resvg_py.svg_to_bytes(
            svg_string=svg, width=width, background="#ffffff",
            font_family="DejaVu Sans", font_dirs=_bundled_font_dirs() or None))
        return str(output)
    except ImportError:
        import cairosvg
        cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(output), output_width=width)
        return str(output)


def _box(x: int, y: int, w: int, label: str, sub: str = "") -> str:
    text = f'<text x="{x + w // 2}" y="{y + 52}" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="16" font-weight="bold" fill="#1f2937">{escape(label)}</text>'
    if sub:
        text += f'<text x="{x + w // 2}" y="{y + 76}" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="12" fill="#4b5563">{escape(sub)}</text>'
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="100" rx="10" fill="#eff6ff" stroke="#1d4ed8" stroke-width="2"/>'
        + text
    )


def _flow(x1: int, x2: int, y: int, label: str = "") -> str:
    arrow = (
        f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#111827" stroke-width="2"/>'
        f'<polygon points="{x2}, {y - 6} {x2 - 10}, {y} {x2}, {y + 6}" fill="#111827"/>'
    )
    if label:
        arrow += f'<text x="{(x1 + x2) // 2}" y="{y - 8}" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="11" fill="#374151">{escape(label)}</text>'
    return arrow


def render_block_diagram(title: str, boxes: list[tuple[str, str]], footer: str = "") -> str:
    """Render a horizontal block-flow SVG from (label, sublabel) boxes."""
    n = len(boxes)
    box_w = min(200, (WIDTH - 80 - (n - 1) * 40) // n)
    total = n * box_w + (n - 1) * 40
    x = (WIDTH - total) // 2
    y = TITLE_H + 10
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{TITLE_H + ROW_H + FOOTER_H}" data-phylax-renderer="builtin-svg">',
        f'<text x="{WIDTH // 2}" y="30" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="20" font-weight="bold" fill="#111827">{escape(title)}</text>',
        f'<text x="{WIDTH // 2}" y="52" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="12" fill="#6b7280">Conceptual screening diagram — NOT FOR WIRING</text>',
    ]
    for i, (label, sub) in enumerate(boxes):
        parts.append(_box(x, y, box_w, label, sub))
        if i < n - 1:
            parts.append(_flow(x + box_w, x + box_w + 40, y + 50))
        x += box_w + 40
    if footer:
        parts.append(f'<text x="{WIDTH // 2}" y="{TITLE_H + ROW_H + 10}" text-anchor="middle" font-family="{FONT_FAMILY}" font-size="12" fill="#374151">{escape(footer)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def generator_block_diagram(results: dict) -> str:
    """Engine -> alternator -> breaker -> ATS -> bus flow for the generator module."""
    fuel_label = results["fuel"]["fuel_label"]
    selected = results["selected_rating_kva"]
    app_label = results["application"]["label"]
    rating_class = results.get("rating_class", "")
    engine_kw = results.get("selected_engine_kw", 0)
    tank = results.get("tank", {})
    footer = (f"Site-derated output {selected * results['combined_derate_factor']:.1f} kVA; "
              f"fuel {results['fuel']['rate_per_hour']:.2f} {results['fuel']['unit']}/h screening estimate")
    if tank.get("sized"):
        footer += f"; tank screen {tank['required_tank']:.0f} {tank['unit']}"
    return render_block_diagram(
        f"Generator screening block diagram — {selected:g} kVA / {engine_kw:g} kW, {app_label}, ISO 8528 {rating_class}",
        [("Engine", f"{fuel_label}, {engine_kw:g} kW"),
         ("Alternator", f"{selected:g} kVA"),
         ("Gen breaker", "Rating TBD"),
         ("ATS", app_label),
         ("Load bus", f"{results['diversified_kva']:.1f} kVA running")],
        footer=footer)


def charger_block_diagram(results: dict) -> str:
    """AC supply -> charger -> DC bus/load + battery flow for the charger module."""
    inputs = results["inputs"]
    ac = results["ac"]
    return render_block_diagram(
        f"DC charger screening block diagram — {results['selected_current_a']:g} A at {inputs['dc_voltage_v']:g} VDC",
        [(f"AC supply {inputs['ac_phases']}ph", f"{inputs['ac_voltage_v']:g} V; {ac['ac_current_a']:.1f} A"),
         ("Charger", f"{results['selected_current_a']:g} A; eff {inputs['efficiency']:g}"),
         ("DC bus + load", f"{inputs['load_current_a']:g} A continuous"),
         ("Battery", f"{inputs['battery_ah']:g} Ah; K={results['efficiency_factor_k']:g}")],
        footer=f"Calculated {results['calculated_current_a']:.1f} A snapped to frame {results['selected_current_a']:g} A; theoretical recharge {results['theoretical_recharge_hours']:.2f} h (no taper)")


def solar_block_diagram(results: dict) -> str:
    """Array -> combiner -> controller -> battery -> inverter -> bus SLD for solar."""
    inputs = results["inputs"]
    panel = results["panel"]
    if results.get("system_type") == "on-grid":
        return _solar_on_grid_diagram(results, inputs, panel)
    inverter_label = results["inverter"]["model"] if results["inverter"] else "TBD"
    return render_block_diagram(
        f"Off-grid solar screening SLD — {results['installed_wp']:g} Wp / {inputs['system_voltage_v']:g} V",
        [("PV array", f"{results['panel_count']} x {panel['wp']:g} Wp"),
         ("Combiner", "String fusing TBD"),
         ("MPPT/PWM", "Controller TBD"),
         ("Battery bank", f"{results['battery_series']}S x {results['battery_parallel']}P; {results['installed_battery_kwh']:.1f} kWh"),
         ("Inverter", inverter_label),
         ("AC bus", f"{results['daily_energy_wh']:g} Wh/day")],
        footer=f"Design month {results['psh']['design_month']} {results['psh']['design_psh']:g} PSH; autonomy {inputs['autonomy_days']:g} day(s)")


def _solar_on_grid_diagram(results: dict, inputs: dict, panel: dict) -> str:
    """Array -> inverter -> meter -> grid/load SLD for on-grid solar."""
    inverter = results["inverter"]
    string = results["string_check"]
    econ = results["economics"]
    econ_label = (f"{econ['payback_years']:.1f} yr payback"
                  if econ["payback_years"] is not None else "payback not screened")
    return render_block_diagram(
        f"On-grid solar screening SLD — {results['installed_kwp']:.2f} kWp, DC/AC {results['dc_ac_ratio']:.2f}",
        [("PV array", f"{results['panel_count']} x {panel['wp']:g} Wp"),
         ("Strings", string["detail"]),
         ("Grid inverter", inverter["model"]),
         ("Meter", f"{econ['self_kwh']:.0f} self / {econ['feed_kwh']:.0f} feed-in kWh/yr"),
         ("Grid + load", f"{inputs['annual_consumption_kwh']:g} kWh/yr demand")],
        footer=f"Yield {results['annual_yield_kwh']:.0f} kWh/yr; {econ_label}")
