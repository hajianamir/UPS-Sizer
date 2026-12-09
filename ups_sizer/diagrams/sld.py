"""Single-line diagram generator — deterministic SVG (uniwire-style) + Graphviz fallback."""
from __future__ import annotations
from pathlib import Path

def generate_sld_svg(config: dict, output_path: Path | str | None = None) -> str:
    """
    Generate SLD SVG string from config dict.
    config keys: input_phases, output_phases, input_voltage, output_voltage, kva,
                 transformer_based, industrial, pulses, redundancy, battery_string_voltage,
                 n_series, n_parallel, battery_model, dual_bus (bool)
    """
    input_ph = config.get("input_phases", 3)
    output_ph = config.get("output_phases", 3)
    in_v = config.get("input_voltage", 400)
    out_v = config.get("output_voltage", 400)
    kva = config.get("kva", 100)
    tf = config.get("transformer_based", False)
    pulses = config.get("pulses", 6)
    redundancy = config.get("redundancy", "N")
    batt_v = config.get("battery_string_voltage", 384)
    n_s = config.get("n_series", 32)
    n_p = config.get("n_parallel", 1)
    batt_model = config.get("battery_model", "Battery")
    dual = config.get("dual_bus", False) or redundancy in ("2N", "2(N+1)")

    # SVG canvas
    W, H = 1200, 700
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    svg.append('<style> .box{fill:#eaf2f8;stroke:#2c3e50;stroke-width:2} .txt{font-family:sans-serif;font-size:13px;fill:#2c3e50} .small{font-family:sans-serif;font-size:11px;fill:#555} .line{stroke:#2c3e50;stroke-width:2} .dash{stroke:#7f8c8d;stroke-width:1.5;stroke-dasharray:6 4} </style>')
    svg.append(f'<rect width="{W}" height="{H}" fill="white"/>')
    svg.append(f'<text x="20" y="30" class="txt" font-weight="bold" font-size="18">CONCEPT ONLY — NOT FOR WIRING — {kva} kVA, {input_ph}φ {in_v}V → {output_ph}φ {out_v}V, {redundancy}</text>')
    svg.append(f'<text x="20" y="50" class="small">{"Industrial" if config.get("industrial") else "Commercial"} | {"Transformer-based" if tf else "Transformerless"} | {pulses}-pulse rectifier | Battery: {batt_model} {batt_v}V ({n_s}s × {n_p}p)</text>')

    def box(x, y, w, h, title, subtitle=""):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" class="box"/>')
        svg.append(f'<text x="{x+w/2}" y="{y+22}" text-anchor="middle" class="txt" font-weight="bold">{title}</text>')
        if subtitle:
            svg.append(f'<text x="{x+w/2}" y="{y+40}" text-anchor="middle" class="small">{subtitle}</text>')

    def line(x1, y1, x2, y2, dash=False):
        cls = "dash" if dash else "line"
        svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{cls}"/>')

    # Layout: Utility -> Input breaker -> Rectifier/Charger -> DC bus -> Inverter -> Output bus -> Load
    # Battery below DC bus
    y_main = 180
    # Utility
    box(40, y_main, 140, 70, "Utility", f"{input_ph}φ {in_v}V")
    # Input breaker
    box(230, y_main, 120, 70, "Input CB", "MCCB")
    line(180, y_main+35, 230, y_main+35)
    # Rectifier/Charger
    box(400, y_main, 160, 70, f"{pulses}-pulse", "Rectifier/Charger")
    line(350, y_main+35, 400, y_main+35)
    # DC bus
    box(610, y_main, 120, 70, "DC Bus", f"{batt_v}V nom")
    line(560, y_main+35, 610, y_main+35)
    # Inverter
    box(780, y_main, 140, 70, "Inverter", "IGBT PWM")
    line(730, y_main+35, 780, y_main+35)
    # Output bus
    box(970, y_main, 140, 70, "Output Bus", f"{output_ph}φ {out_v}V")
    line(920, y_main+35, 970, y_main+35)
    # Load
    box(970, y_main+140, 140, 70, "Critical Load", f"{kva} kVA")
    line(1040, y_main+70, 1040, y_main+140)
    # Static bypass
    box(400, 340, 160, 60, "Static Bypass", "STS")
    line(480, 340, 480, 250)  # up to main line (approx)
    svg.append(f'<line x1="480" y1="250" x2="480" y2="340" class="dash"/>')
    svg.append(f'<line x1="480" y1="340" x2="1040" y2="340" class="dash"/>')
    svg.append(f'<line x1="1040" y1="340" x2="1040" y2="320" class="dash"/>')
    # Maintenance bypass
    box(610, 340, 140, 60, "Maint. Bypass", "MBS")
    svg.append(f'<line x1="680" y1="340" x2="680" y2="250" class="dash"/>')
    # Battery string
    box(610, 430, 200, 90, "Battery String", f"{batt_model}")
    svg.append(f'<text x="710" y="475" text-anchor="middle" class="small">{n_s} series × {n_p} parallel</text>')
    svg.append(f'<text x="710" y="492" text-anchor="middle" class="small">+ {batt_v}V / − 0V  •  Fuse/CB</text>')
    line(670, 430, 670, 250)
    line(750, 430, 750, 250)
    # Transformer if needed
    if tf:
        box(780, 430, 140, 70, "Isolation XFMR", "Galvanic")
        line(850, 430, 850, 250)
    # Redundancy label
    svg.append(f'<rect x="40" y="560" width="1120" height="100" rx="6" fill="#fef9e7" stroke="#f39c12" stroke-width="2"/>')
    svg.append(f'<text x="60" y="585" class="txt" font-weight="bold">Redundancy: {redundancy} {"(Dual-bus)" if dual else ""}</text>')
    svg.append(f'<text x="60" y="610" class="small">Input: {input_ph}φ {in_v}V | Output: {output_ph}φ {out_v}V | {kva} kVA | {"Industrial" if config.get("industrial") else "Commercial"} | {"Transformer-based" if tf else "Transformerless"} | {pulses}-pulse (THDi {config.get("thdi",30)}%)</text>')
    svg.append(f'<text x="60" y="635" class="small">Battery: {batt_model} — {n_s} in series ({batt_v}V string), {n_p} parallel string(s). DC window check required. See report for calculations.</text>')
    if dual:
        svg.append(f'<text x="60" y="655" class="small" fill="#c0392b">⚠ Dual-bus (2N): Two independent output buses A/B with separate UPS trains. Each bus rated for full load.</text>')
    svg.append('</svg>')
    svg_str = "\n".join(svg)
    if output_path:
        Path(output_path).write_text(svg_str, encoding="utf-8")
    return svg_str

def generate_sld_graphviz_dot(config: dict) -> str:
    """Fallback DOT representation."""
    return f"""digraph SLD {{
  rankdir=LR;
  node [shape=box, style=filled, fillcolor="#eaf2f8"];
  Utility [label="Utility\\n{config.get('input_phases',3)}ph {config.get('input_voltage',400)}V"];
  Rectifier [label="{config.get('pulses',6)}-pulse Rectifier/Charger"];
  DCBus [label="DC Bus\\n{config.get('battery_string_voltage',384)}V"];
  Battery [label="Battery\\n{config.get('battery_model','')} {config.get('n_series',32)}s x {config.get('n_parallel',1)}p"];
  Inverter [label="Inverter"];
  Bypass [label="Static Bypass", shape=diamond];
  OutputBus [label="Output Bus\\n{config.get('output_phases',3)}ph {config.get('output_voltage',400)}V"];
  Load [label="Load {config.get('kva',100)} kVA"];
  Utility -> Rectifier -> DCBus -> Inverter -> OutputBus -> Load;
  Battery -> DCBus;
  Utility -> Bypass -> OutputBus;
}}
"""
