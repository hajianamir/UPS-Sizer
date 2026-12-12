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
