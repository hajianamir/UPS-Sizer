"""Conceptual non-wiring diagrams for additional engineering screens."""
from __future__ import annotations
from xml.sax.saxutils import escape
from .block_diagram import render_block_diagram

def cable_diagram(r:dict)->str:
    return render_block_diagram(f"Cable schedule — {r['selected_size_mm2']:g} mm² {r['inputs']['conductor']}",[("Source",f"{r['inputs']['voltage_v']:g} V"),("Feeder",f"{r['inputs']['length_m']:g} m"),("Cable",f"{r['selected_size_mm2']:g} mm²; Iz {r['ampacity_a']:.1f} A"),("Load",f"ΔV {r['steady_drop_pct']:.2f}%")],footer="Screening ampacity and voltage drop — confirm cable tables and route conditions.")
def transformer_diagram(r:dict)->str:
    return render_block_diagram(f"Transformer schedule — {r['selected_kva']:g} kVA",[("Primary",f"{r['inputs']['primary_voltage_v']:g} V"),("Transformer",f"{r['vector_group']} / {r['cooling']}"),("Secondary",f"{r['inputs']['secondary_voltage_v']:g} V"),("Load bus",f"K={r['k_factor']:.2f}; {r['utilization_pct']:.1f}%")],footer="Fault level and thermal selection are preliminary; manufacturer data governs.")
def ats_diagram(r:dict)->str:
    return render_block_diagram("ATS conceptual single-line (not for wiring)",[("Normal source",f"{r['inputs']['voltage_v']:g} V"),("Emergency source","Generator / alternate"),("Transfer switch",f"{r['frame_a']:g} A; {r['wcr_ka']:g} kA WCR"),("Critical load",r['inputs']['application'])],footer="Control wiring, interlocks, protection and coordination are not specified.")
def capacitor_diagram(r:dict)->str:
    # Schematic SVG power triangle before/after with tokenized neutral colors.
    p=r['inputs']['active_power_kw']; q1=p*__import__('math').tan(__import__('math').acos(r['inputs']['initial_pf'])); q2=p*__import__('math').tan(__import__('math').acos(r['corrected_pf']))
    scale=150/max(p,q1,q2,1); y1=260-q1*scale; y2=260-q2*scale; x=120+p*scale
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="340" data-phylax-renderer="builtin-svg"><text x="380" y="32" text-anchor="middle" font-family="sans-serif" font-size="20" fill="#111827">Power triangle before / after correction</text><line x1="120" y1="260" x2="{x:.1f}" y2="260" stroke="#2563eb" stroke-width="4"/><line x1="{x:.1f}" y1="260" x2="{x:.1f}" y2="{y1:.1f}" stroke="#dc2626" stroke-width="3"/><line x1="120" y1="260" x2="{x:.1f}" y2="{y1:.1f}" stroke="#475569" stroke-width="3"/><line x1="{x:.1f}" y1="260" x2="{x:.1f}" y2="{y2:.1f}" stroke="#16a34a" stroke-width="3"/><text x="{x/2+120:.1f}" y="286" text-anchor="middle" font-family="sans-serif" fill="#1d4ed8">P = {p:g} kW</text><text x="{x+8:.1f}" y="{y1+20:.1f}" font-family="sans-serif" fill="#b91c1c">Before Q = {q1:.1f} kVAr</text><text x="{x+8:.1f}" y="{y2-6:.1f}" font-family="sans-serif" fill="#15803d">After Q = {q2:.1f} kVAr</text><text x="380" y="325" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Conceptual power triangle — screening only</text></svg>'
def harmonic_diagram(r:dict)->str:
    return render_block_diagram("Passive harmonic filter branch (conceptual)",[("PCC bus",f"{r['inputs']['voltage_v']:g} V"),("Series branch",f"R={r['resistance_ohm']:.4g} Ω"),("Tuned LC",f"{r['tuning_harmonic']}th; L={r['inductance_h']:.4g} H"),("Ground","Conceptual branch")],footer="Frequency scan is a reduced-order estimate; detailed network study required.")


def conduit_diagram(r:dict)->str:
    fill = float(r["fill_pct"])
    limit = float(r["fill_limit_pct"])
    color = "#16a34a" if r["pass"] else "#dc2626"
    bar_w = min(340, max(10, 340 * fill / max(limit, 100.0)))
    lim_x = 210 + min(340, 340 * limit / 100.0)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="300" data-phylax-renderer="builtin-svg">'
        f'<text x="380" y="34" text-anchor="middle" font-family="sans-serif" font-size="19" fill="#111827">'
        f'Conduit fill screen — {escape(str(r["selected_nominal"]))} (ID {r["selected_id_mm"]:.1f} mm)</text>'
        f'<circle cx="110" cy="155" r="68" fill="#e2e8f0" stroke="#334155" stroke-width="5"/>'
        f'<circle cx="110" cy="155" r="{max(12.0, min(62.0, 62.0*(fill/100.0)**0.5)):.1f}" fill="{color}" fill-opacity="0.7"/>'
        f'<text x="110" y="248" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#334155">{r["total_cable_count"]} cables</text>'
        f'<text x="210" y="110" font-family="sans-serif" font-size="14" fill="#111827">Space factor: {fill:.1f}% (limit {limit:g}%)</text>'
        f'<rect x="210" y="128" width="340" height="34" rx="4" fill="#e2e8f0" stroke="#64748b"/>'
        f'<rect x="210" y="128" width="{bar_w:.1f}" height="34" rx="4" fill="{color}"/>'
        f'<line x1="{lim_x:.1f}" y1="118" x2="{lim_x:.1f}" y2="172" stroke="#0f172a" stroke-width="2" stroke-dasharray="4,3"/>'
        f'<text x="{lim_x:.1f}" y="188" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#0f172a">Limit {limit:g}%</text>'
        f'<text x="210" y="218" font-family="sans-serif" font-size="13" fill="#334155">Min bend radius: {r["min_bend_radius_mm"]:.0f} mm | Jamming: {"RISK" if r["jam_risk"] else "OK"}</text>'
        f'<text x="380" y="280" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Conceptual conduit cross-section — preliminary screening only</text>'
        f'</svg>'
    )


def cable_tray_diagram(r:dict)->str:
    w_mm = r["selected_width_mm"]
    d_mm = r["selected_depth_mm"]
    fill = float(r["fill_pct"])
    limit = float(r["fill_limit_pct"])
    color = "#16a34a" if r["pass"] else "#dc2626"
    tray_w = 340
    tray_h = 110
    fill_h = min(tray_h, max(6, tray_h * fill / 100.0))
    lim_y = 200 - tray_h * (limit / 100.0)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="300" data-phylax-renderer="builtin-svg">'
        f'<text x="380" y="34" text-anchor="middle" font-family="sans-serif" font-size="19" fill="#111827">'
        f'Tray cross-section — {w_mm:.0f}×{d_mm:.0f} mm ({escape(str(r["selected_class"]))})</text>'
        f'<rect x="70" y="90" width="{tray_w}" height="{tray_h}" fill="#f1f5f9" stroke="#334155" stroke-width="5"/>'
        f'<rect x="73" y="{200-fill_h:.1f}" width="{tray_w-6}" height="{fill_h-2:.1f}" fill="{color}" fill-opacity="0.65"/>'
        f'<line x1="65" y1="{lim_y:.1f}" x2="{75+tray_w}" y2="{lim_y:.1f}" stroke="#0f172a" stroke-width="2" stroke-dasharray="5,4"/>'
        f'<text x="240" y="226" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#334155">Usable width: {r["usable_width_mm"]:.0f} mm | Depth: {d_mm:.0f} mm</text>'
        f'<text x="445" y="112" font-family="sans-serif" font-size="14" fill="#111827">Fill: {fill:.1f}% / {limit:g}% limit</text>'
        f'<text x="445" y="142" font-family="sans-serif" font-size="14" fill="#111827">Load: {r["design_load_kg_m"]:.1f} kg/m</text>'
        f'<text x="445" y="172" font-family="sans-serif" font-size="14" fill="#111827">SWL @ span: {r["swl_at_span_kg_m"]:.1f} kg/m ({r["swl_utilization_pct"]:.0f}%)</text>'
        f'<text x="445" y="202" font-family="sans-serif" font-size="13" fill="#334155">IEC L/100 limit: {r["long_deflection_limit_iec_mm"]:.1f} mm</text>'
        f'<text x="380" y="280" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Conceptual tray loading — confirm vendor load-span tables</text>'
        f'</svg>'
    )


def ground_grid_diagram(r:dict)->str:
    nx = int(r["nx"]); ny = int(r["ny"])
    gx, gy, gw, gh = 80, 65, 320, 180
    lines = []
    for i in range(nx):
        x = gx + gw * i / max(1, nx - 1)
        lines.append(f'<line x1="{x:.1f}" y1="{gy}" x2="{x:.1f}" y2="{gy+gh}" stroke="#b45309" stroke-width="2"/>')
    for j in range(ny):
        y = gy + gh * j / max(1, ny - 1)
        lines.append(f'<line x1="{gx}" y1="{y:.1f}" x2="{gx+gw}" y2="{y:.1f}" stroke="#b45309" stroke-width="2"/>')
    # Draw corner rods if present
    rods = []
    if r["inputs"]["num_rods"] > 0:
        for cx, cy in ((gx, gy), (gx+gw, gy), (gx, gy+gh), (gx+gw, gy+gh)):
            rods.append(f'<circle cx="{cx}" cy="{cy}" r="6" fill="#0f766e" stroke="#ffffff" stroke-width="1.5"/>')
    status_col = "#16a34a" if r["pass"] else "#dc2626"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="300" data-phylax-renderer="builtin-svg">'
        f'<text x="380" y="34" text-anchor="middle" font-family="sans-serif" font-size="19" fill="#111827">'
        f'Ground grid plan — {r["inputs"]["grid_length_x_m"]:g} m × {r["inputs"]["grid_width_y_m"]:g} m ({r["selected_conductor_mm2"]:.0f} mm²)</text>'
        f'<rect x="{gx-8}" y="{gy-8}" width="{gw+16}" height="{gh+16}" fill="#f8fafc" stroke="#94a3b8" stroke-dasharray="4,3"/>'
        f'{"".join(lines)}{"".join(rods)}'
        f'<text x="440" y="95" font-family="sans-serif" font-size="14" fill="#111827">Rg = {r["grid_resistance_ohm"]:.3f} Ω | GPR = {r["gpr_v"]:.0f} V</text>'
        f'<text x="440" y="128" font-family="sans-serif" font-size="14" fill="#111827">Em = {r["e_mesh_v"]:.1f} V vs {r["e_touch_limit_v"]:.1f} V</text>'
        f'<text x="440" y="161" font-family="sans-serif" font-size="14" fill="#111827">Es = {r["e_step_v"]:.1f} V vs {r["e_step_limit_v"]:.1f} V</text>'
        f'<text x="440" y="194" font-family="sans-serif" font-size="14" fill="{status_col}">Status: {"PASS" if r["pass"] else "REVIEW / FAIL"}</text>'
        f'<text x="440" y="227" font-family="sans-serif" font-size="13" fill="#334155">Rods: {r["inputs"]["num_rods"]} × {r["inputs"]["rod_length_m"]:g} m</text>'
        f'<text x="380" y="280" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Conceptual uniform-soil mesh — NOT FOR CONSTRUCTION</text>'
        f'</svg>'
    )


def protection_coordination_diagram(r:dict)->str:
    cti = "N/A" if r["min_cti_s"] is None else f"{r['min_cti_s']:.3f} s"
    return render_block_diagram(
        f"Coordination pair — {r['inputs']['pair_id']} (min CTI {cti})",
        [
            ("Source / Bus", f"{r['inputs']['system_voltage_v']:g} V"),
            ("Upstream", f"{r['inputs']['upstream']['name']}\n{r['inputs']['upstream']['curve']}"),
            ("Downstream", f"{r['inputs']['downstream']['name']}\n{r['inputs']['downstream']['curve']}"),
            ("Fault window", f"{r['inputs']['fault_min_a']:g}–{r['inputs']['fault_max_a']:g} A"),
        ],
        footer="Preliminary phase overcurrent screen — verify manufacturer TCC bands & CT saturation.",
    )


def busbar_diagram(r:dict)->str:
    n = int(r["inputs"]["bars_per_phase"])
    spacing_mm = r["inputs"]["phase_spacing_mm"]
    status_col = "#16a34a" if r["pass"] else "#dc2626"
    bars_svg = []
    for p_idx, p_name in enumerate(("L1", "L2", "L3")):
        cx = 110 + p_idx * 105
        for b in range(n):
            bx = cx - (n * 14 - 4) / 2 + b * 14
            bars_svg.append(f'<rect x="{bx:.1f}" y="86" width="10" height="96" rx="2" fill="#c2410c" stroke="#7c2d12" stroke-width="1.5"/>')
        bars_svg.append(f'<text x="{cx}" y="206" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#334155">{p_name}</text>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="300" data-phylax-renderer="builtin-svg">'
        f'<text x="380" y="34" text-anchor="middle" font-family="sans-serif" font-size="19" fill="#111827">'
        f'3-phase busbar — {escape(str(r["selected_label"]))} {escape(str(r["inputs"]["material"]).title())}</text>'
        f'{"".join(bars_svg)}'
        f'<line x1="110" y1="226" x2="215" y2="226" stroke="#334155" stroke-width="1.5"/>'
        f'<text x="162" y="242" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#334155">a = {spacing_mm:g} mm</text>'
        f'<text x="415" y="102" font-family="sans-serif" font-size="14" fill="#111827">Rating: {r["derated_rating_a"]:.0f} A ({r["ampacity_util_pct"]:.0f}%)</text>'
        f'<text x="415" y="132" font-family="sans-serif" font-size="14" fill="#111827">SC area: {r["selected_area_mm2"]:.0f} vs {r["min_sc_area_mm2"]:.0f} mm²</text>'
        f'<text x="415" y="162" font-family="sans-serif" font-size="14" fill="#111827">Peak force: {r["force_per_m_n"]:.0f} N/m (ip={r["peak_current_ka"]:.1f} kA)</text>'
        f'<text x="415" y="192" font-family="sans-serif" font-size="14" fill="{status_col}">Stress: {r["stress_mpa"]:.1f} / {r["yield_mpa"]:g} MPa (max span {r["max_span_mm"]:.0f} mm)</text>'
        f'<text x="380" y="280" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#475569">Conceptual busbar section — IEC 61439 type tests govern</text>'
        f'</svg>'
    )
