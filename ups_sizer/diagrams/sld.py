"""Code-first single-line diagrams: uniwire primary, Graphviz then built-in SVG.

Drawings are conceptual screening diagrams, not wiring or construction documents.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape


def _config_summary(config: dict) -> str:
    return (
        f"{config.get('kva', 0):g} kVA; input {config.get('input_phases', 3)}ph {config.get('input_voltage', 400):g} V; "
        f"output {config.get('output_phases', 3)}ph {config.get('output_voltage', 400):g} V; "
        f"{config.get('redundancy', 'N')}; {config.get('pulses', 6)}-pulse; "
        f"battery {config.get('battery_model', 'Battery')} {config.get('battery_string_voltage', 0):g} V "
        f"({config.get('n_series', 0)}s x {config.get('n_parallel', 1)}p); "
        f"inrush DC screen {config.get('max_inrush_dc_current_a', 0):.1f} A"
    )


def _tag_renderer(svg: str, renderer: str) -> str:
    marker = f'data-ups-sizer-renderer="{renderer}"'
    if "<svg " in svg:
        return svg.replace("<svg ", f"<svg {marker} ", 1)
    return svg


def _uniwire_svg(config: dict) -> str:
    from uniwire.build import Board, Battery, Fuse, Grid, Installation, Load, MainBreaker, Transformer, UPS

    dual = config.get("dual_bus", False) or config.get("redundancy") in ("2N", "2(N+1)")
    system = "3P+N" if config.get("input_phases", 3) == 3 else "1P+N"
    title = f"UPS Sizer conceptual SLD — {_config_summary(config)} — NOT FOR WIRING"
    # Construct the complete document in one pass using explicit element references.
    with Installation(title, earthing="TN-S", system=system, un=f"{config.get('input_voltage', 400):g} V") as inst:
        for train in ("A", "B") if dual else ("A",):
            grid = Grid(f"Utility {train}")
            input_v = float(config.get("input_voltage", 400))
            input_phases = int(config.get("input_phases", 3))
            breaker_a = max(1, round(float(config.get("kva", 100)) * 1000 / (input_v * (3 ** 0.5 if input_phases == 3 else 1))))
            breaker = MainBreaker(f"-Q0{train}", f"{breaker_a} A")
            ups = UPS(
                f"-UPS{train}", sn=f"{config.get('module_kva', config.get('kva', 100)):g} kVA",
                autonomy_min=config.get("autonomy_minutes", 30), bypass=True,
                notes=[f"Train {train}; {config.get('redundancy', 'N')}; static bypass and maintenance bypass required; ratings TBD"],
            )
            battery = Battery(
                f"-BAT{train}", un_V=f"{config.get('battery_string_voltage', 480):g} V",
                capacity_kWh=f"{config.get('battery_capacity_kwh', 20):g} kWh",
                technology=config.get("chemistry", "VRLA"),
                notes=[f"{config.get('n_series', 0)} series x {config.get('n_parallel', 1)} parallel; DC fuse/CB per string"],
            )
            fuse = Fuse(f"-F{train}", f"{max(1, round(float(config.get('battery_fuse_a', 125))))} A")
            board = Board(f"-DB{train}", label=f"Output bus {train}", system="3P+N" if config.get("output_phases", 3) == 3 else "1P+N")
            load = Load(f"Critical load {train}", p=f"{config.get('kva', 100):g} kW", symbol_text="LOAD")
            grid >> breaker >> ups
            ups >> battery >> fuse
            if config.get("transformer_based", False):
                transformer = Transformer(f"-T{train}", sn=f"{config.get('kva', 100):g} kVA",
                                          u1_V=f"{config.get('output_voltage', 400):g} V",
                                          u2_V=f"{config.get('output_voltage', 400):g} V", kind="isolation")
                ups >> transformer >> board >> load
            else:
                ups >> board >> load
    inst.check()
    with tempfile.TemporaryDirectory() as tmp:
        rendered = inst.render(Path(tmp) / "sld")
        svg_path = rendered[0] if isinstance(rendered, list) else rendered
        svg = Path(svg_path).read_text(encoding="utf-8")
    # Add a concise legend as an accessible description; uniwire remains the renderer.
    desc = escape(_config_summary(config) + ". Conceptual only. Static bypass, maintenance bypass, DC protection and ratings require engineering.")
    if "<desc>" in svg:
        start, end = svg.index("<desc>"), svg.index("</desc>") + len("</desc>")
        svg = svg[:start] + f"<desc>{desc}</desc>" + svg[end:]
    else:
        root_start = svg.index("<svg")
        root_end = svg.index(">", root_start) + 1
        svg = svg[:root_end] + f"<desc>{desc}</desc>" + svg[root_end:]
    return _tag_renderer(svg, "uniwire")


def _builtin_svg(config: dict) -> str:
    dual = config.get("dual_bus", False) or config.get("redundancy") in ("2N", "2(N+1)")
    width, height = (1500, 980) if dual else (1400, 760)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" data-ups-sizer-renderer="builtin-svg">']
    parts.append('<style>.box{fill:#eaf2f8;stroke:#2c3e50;stroke-width:2}.dc{fill:#fef9e7;stroke:#b7950b;stroke-width:2}.txt{font-family:Arial,sans-serif;font-size:13px;fill:#2c3e50}.small{font-family:Arial,sans-serif;font-size:11px;fill:#555}.line{stroke:#2c3e50;stroke-width:2;fill:none}.dash{stroke:#7f8c8d;stroke-width:1.5;stroke-dasharray:6 4;fill:none}.warn{fill:#c0392b;font-weight:bold}</style>')
    parts.append(f'<rect width="{width}" height="{height}" fill="white"/>')
    parts.append(f'<text x="24" y="30" class="txt" font-size="19" font-weight="bold">CONCEPTUAL UPS SINGLE-LINE DIAGRAM — NOT FOR WIRING</text>')
    parts.append(f'<text x="24" y="52" class="small">{escape(_config_summary(config))}</text>')
    parts.append(f'<text x="24" y="72" class="small">Topology: {"Transformer-based" if config.get("transformer_based") else "Transformerless"} | IEC class: {escape(str(config.get("iec_class", "VFI")))} | Industrial: {config.get("industrial", False)}</text>')

    def box(x, y, w, h, title, subtitle="", dc=False):
        cls = "dc" if dc else "box"
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" class="{cls}"/>')
        parts.append(f'<text x="{x+w/2}" y="{y+22}" text-anchor="middle" class="txt" font-weight="bold">{escape(title)}</text>')
        if subtitle:
            parts.append(f'<text x="{x+w/2}" y="{y+41}" text-anchor="middle" class="small">{escape(subtitle)}</text>')

    def line(x1, y1, x2, y2, dash=False):
        parts.append(f'<path d="M {x1} {y1} L {x2} {y2}" class="{"dash" if dash else "line"}"/>')

    def train(train_name, y):
        x_positions = [30, 190, 350, 530, 710, 890, 1070, 1250]
        box(x_positions[0], y, 120, 66, f"Utility {train_name}", f"{config.get('input_phases',3)}φ {config.get('input_voltage',400):g} V")
        box(x_positions[1], y, 120, 66, "Input CB", "Rating TBD")
        box(x_positions[2], y, 140, 66, f"{config.get('pulses',6)}-pulse", "Rectifier / charger")
        box(x_positions[3], y, 140, 66, "DC bus", f"{config.get('battery_string_voltage',0):g} V nominal", dc=True)
        box(x_positions[4], y, 140, 66, "Inverter", f"{config.get('module_kva', config.get('kva',100)):g} kVA module(s)")
        next_x = x_positions[5]
        if config.get("transformer_based"):
            box(next_x, y, 140, 66, "Isolation XFMR", "Galvanic isolation")
            line(next_x + 140, y + 33, next_x + 180, y + 33)
            next_x += 180
        box(next_x, y, 140, 66, f"Output bus {train_name}", f"{config.get('output_phases',3)}φ {config.get('output_voltage',400):g} V")
        load_x = min(width - 170, next_x + 180)
        box(load_x, y, 140, 66, "Critical load", f"{config.get('kva',0):g} kVA")
        for left, right in zip(x_positions, x_positions[1:]):
            if left == x_positions[4] and config.get("transformer_based"):
                continue
            line(left + (140 if left in (x_positions[2], x_positions[3], x_positions[4]) else 120), y + 33, right, y + 33)
        if config.get("transformer_based"):
            line(x_positions[4] + 140, y + 33, x_positions[5], y + 33)
            line(x_positions[5] + 140, y + 33, x_positions[5] + 180, y + 33)
            line(x_positions[5] + 180 + 140, y + 33, load_x, y + 33)
        else:
            line(x_positions[5] + 140, y + 33, load_x, y + 33)
        # Battery string with explicit polarity and DC protection.
        battery_y = y + 125
        box(x_positions[3] - 40, battery_y, 220, 90, "Battery string(s)", f"{config.get('battery_model','Battery')}", dc=True)
        parts.append(f'<text x="{x_positions[3]+70}" y="{battery_y+62}" text-anchor="middle" class="small">{config.get("n_series",0)} series × {config.get("n_parallel",1)} parallel | + / − | Fuse/CB per string</text>')
        line(x_positions[3] + 20, battery_y, x_positions[3] + 20, y + 66)
        line(x_positions[3] + 120, battery_y, x_positions[3] + 120, y + 66)
        # Static and maintenance bypass.
        bypass_y = y + 250
        box(x_positions[1], bypass_y, 150, 58, "Static bypass", "STS / synchronization")
        box(x_positions[4], bypass_y, 150, 58, "Maintenance bypass", "MBS / wrap-around")
        line(x_positions[1] + 75, y + 66, x_positions[1] + 75, bypass_y, dash=True)
        line(x_positions[1] + 150, bypass_y + 29, x_positions[4], bypass_y + 29, dash=True)
        line(x_positions[4] + 75, bypass_y, x_positions[4] + 75, y + 66, dash=True)
        line(x_positions[4] + 150, bypass_y + 29, next_x + 70, bypass_y + 29, dash=True)
        line(next_x + 70, bypass_y + 29, next_x + 70, y + 66, dash=True)

    if dual:
        train("A", 110); train("B", 500)
        parts.append('<rect x="30" y="880" width="1440" height="70" rx="6" fill="#fef9e7" stroke="#f39c12" stroke-width="2"/>')
        parts.append(f'<text x="50" y="905" class="txt" font-weight="bold">Redundancy: {escape(str(config.get("redundancy","2N")))} — dual independent buses A/B; each train rated for full load.</text>')
        parts.append('<text x="50" y="928" class="small">Bus tie / static transfer and synchronization must be engineered. Capacity alone does not prove seamless transfer.</text>')
    else:
        train("A", 130)
        parts.append('<rect x="30" y="680" width="1340" height="55" rx="6" fill="#fef9e7" stroke="#f39c12" stroke-width="2"/>')
        parts.append(f'<text x="50" y="704" class="txt" font-weight="bold">Redundancy: {escape(str(config.get("redundancy","N")))} | {config.get("total_modules",1)} module(s) | Normal load {config.get("normal_load_pct",0):.1f}% | Post-failure {config.get("post_failure_load_pct",0):.1f}%</text>')
        parts.append('<text x="50" y="724" class="small">All device ratings, protection, earthing, cable sizes and bypass interlocks require a qualified engineer.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


def generate_sld_graphviz_dot(config: dict) -> str:
    dual = config.get("dual_bus", False) or config.get("redundancy") in ("2N", "2(N+1)")
    lines = ["digraph SLD {", "  rankdir=LR;", '  graph [label="CONCEPT ONLY — NOT FOR WIRING", labelloc=t, fontsize=18];',
             '  node [shape=box, style="rounded,filled", fillcolor="#eaf2f8", fontname="Arial"];',
             '  edge [color="#2c3e50"];']
    for train in ("A", "B") if dual else ("A",):
        lines.extend([
            f'  Utility{train} [label="Utility {train}\\n{config.get("input_phases",3)}ph {config.get("input_voltage",400)}V"];',
            f'  CB{train} [label="Input CB"];',
            f'  Rect{train} [label="{config.get("pulses",6)}-pulse\\nRectifier/Charger"];',
            f'  DC{train} [label="DC Bus\\n{config.get("battery_string_voltage",480)}V"];',
            f'  Bat{train} [label="Battery {train}\\n{config.get("battery_model","")}\\n{config.get("n_series",0)}s x {config.get("n_parallel",1)}p\\nFuse/CB"];',
            f'  Inv{train} [label="Inverter"];',
            f'  Out{train} [label="Output Bus {train}\\n{config.get("output_phases",3)}ph {config.get("output_voltage",400)}V"];',
            f'  Load{train} [label="Critical Load\\n{config.get("kva",100)} kVA"];',
            f'  STS{train} [label="Static Bypass", shape=diamond];',
            f'  MBS{train} [label="Maintenance Bypass", shape=diamond];',
            f'  Utility{train} -> CB{train} -> Rect{train} -> DC{train} -> Inv{train} -> Out{train} -> Load{train};',
            f'  Bat{train} -> DC{train};',
            f'  Utility{train} -> STS{train} -> Out{train};',
            f'  Utility{train} -> MBS{train} -> Out{train};',
        ])
        if config.get("transformer_based"):
            lines.insert(-8, f'  XFMR{train} [label="Isolation Transformer"];')
            lines.append(f'  Inv{train} -> XFMR{train} -> Out{train};')
    lines.append("}")
    return "\n".join(lines)


def _graphviz_svg(config: dict) -> str:
    dot = shutil.which("dot")
    if not dot:
        raise RuntimeError("Graphviz dot executable not available")
    result = subprocess.run([dot, "-Tsvg"], input=generate_sld_graphviz_dot(config), text=True,
                            capture_output=True, timeout=30, check=True)
    return _tag_renderer(result.stdout, "graphviz")


def generate_sld_svg(config: dict, output_path: Path | str | None = None, backend: str = "auto") -> str:
    """Generate a deterministic conceptual SLD.

    backend: auto (uniwire → Graphviz → built-in), uniwire, graphviz or builtin.
    """
    attempts = []
    renderers = ("uniwire", "graphviz", "builtin") if backend == "auto" else (backend,)
    for renderer in renderers:
        try:
            if renderer == "uniwire":
                svg = _uniwire_svg(config)
            elif renderer == "graphviz":
                svg = _graphviz_svg(config)
            elif renderer == "builtin":
                svg = _builtin_svg(config)
            else:
                raise ValueError(f"Unknown SLD backend {renderer}")
            if output_path:
                Path(output_path).write_text(svg, encoding="utf-8")
            return svg
        except Exception as exc:  # fallback must be robust in bundled/offline use
            attempts.append(f"{renderer}: {exc}")
    raise ValueError("SLD generation failed: " + "; ".join(attempts))


def _normalize_svg_root_size(svg: str) -> str:
    """Convert physical root dimensions to numeric CSS pixels for resvg.

    uniwire emits `width="297mm" height="210mm"` with a 297x210 viewBox.
    resvg-py 0.5 rejects that otherwise-valid combination, while the equivalent
    numeric 1122x793 pixel root renders correctly.  The viewBox is left intact.
    """
    match = re.search(r"<svg\b[^>]*>", svg, flags=re.IGNORECASE)
    if not match:
        return svg
    root = match.group(0)
    factors = {"mm": 96.0 / 25.4, "cm": 96.0 / 2.54, "in": 96.0, "pt": 96.0 / 72.0, "pc": 16.0, "px": 1.0}

    def replace_dimension(dimension_match: re.Match) -> str:
        name, quote, value, unit = dimension_match.group(1, 2, 3, 4)
        factor = factors.get((unit or "px").lower())
        if factor is None:
            return dimension_match.group(0)
        return f'{name}={quote}{float(value) * factor:g}{quote}'

    normalized = re.sub(r'\b(width|height)=(["\'])([0-9]+(?:\.[0-9]+)?)(mm|cm|in|pt|pc|px)?\2',
                        replace_dimension, root, flags=re.IGNORECASE)
    return svg[:match.start()] + normalized + svg[match.end():]


def svg_to_png(svg: str, output_path: Path | str, width: int = 1600) -> str:
    """Rasterize SVG for PDF/report embedding.

    resvg-py bundles a native renderer in its wheel, so the portable Windows
    executable does not depend on a system Cairo installation.  CairoSVG remains
    a compatibility fallback for source environments that already provide it.
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    renderable_svg = _normalize_svg_root_size(svg)
    try:
        import resvg_py
        output.write_bytes(resvg_py.svg_to_bytes(svg_string=renderable_svg, width=width, background="#ffffff"))
        return str(output)
    except ImportError:
        import cairosvg
        cairosvg.svg2png(bytestring=renderable_svg.encode("utf-8"), write_to=str(output), output_width=width)
        return str(output)
