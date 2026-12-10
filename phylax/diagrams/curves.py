"""Matplotlib figures for measured data and clearly labelled model estimates."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from matplotlib import pyplot as plt


def _measured_voltage_figure(points, *, source: str, title: str, x_label: str,
                             autonomy_minutes: float | None = None):
    if not isinstance(source, str) or not source.strip():
        raise ValueError("A source for the supplied voltage points is required")
    data = np.asarray(points, dtype=float)
    if data.ndim != 2 or data.shape[1] != 2 or len(data) < 2:
        raise ValueError("At least two (time, voltage) points are required")
    if not np.isfinite(data).all() or (data[:, 0] < 0).any() or (data[:, 1] <= 0).any() or (np.diff(data[:, 0]) <= 0).any():
        raise ValueError("Times must be finite, nonnegative and strictly increasing; voltages must be positive")
    if autonomy_minutes is not None and (not np.isfinite(autonomy_minutes) or autonomy_minutes <= 0):
        raise ValueError("Autonomy must be finite and positive")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(data[:, 0], data[:, 1], marker="o", label="Supplied points (lines are visual guides)")
    if autonomy_minutes is not None:
        ax.axvline(autonomy_minutes, linestyle=":", color="green", label=f"Required autonomy {autonomy_minutes:g} min")
    ax.set_xlabel(x_label); ax.set_ylabel("Voltage (V)"); ax.set_title(title)
    ax.text(0, -0.27, f"Source: {source}", transform=ax.transAxes, fontsize=8, wrap=True)
    ax.grid(True, alpha=0.3); ax.legend(fontsize=8); fig.tight_layout()
    return fig


def discharge_curve_figure(load_w: float, string_voltage: float, autonomy_h: float,
                           chemistry: str = "VRLA/AGM", peukert: float = 1.15,
                           installed_ah: float = 100.0, end_voltage_per_cell: float = 1.67,
                           *, voltage_points=None, source: str = ""):
    """Plot supplied data only; this API never fabricates a runtime prediction."""
    if voltage_points is None:
        raise ValueError("Manufacturer or measured discharge voltage points are required")
    return _measured_voltage_figure(voltage_points, source=source,
                                    title="Supplied discharge data — confirm test conditions",
                                    x_label="Time (minutes)", autonomy_minutes=autonomy_h * 60)


def charge_curve_figure(string_voltage: float, float_v_per_cell: float = 2.27,
                        equalize_v_per_cell: float = 2.35, *, voltage_points=None, source: str = ""):
    if voltage_points is None:
        raise ValueError("Manufacturer or measured charge voltage points are required")
    return _measured_voltage_figure(voltage_points, source=source,
                                    title="Supplied charge data — confirm test conditions", x_label="Time (hours)")


def modeled_discharge_curve_figure(curve: list[dict], autonomy_minutes: float, chemistry: str) -> plt.Figure:
    data = np.asarray([[p["minutes"], p["voltage_v"]] for p in curve], dtype=float)
    if data.ndim != 2 or len(data) < 2 or not np.isfinite(data).all():
        raise ValueError("A valid modeled discharge curve is required")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(data[:, 0], data[:, 1], color="#2980b9", linewidth=2, label="Conceptual voltage estimate")
    ax.axvline(autonomy_minutes, color="#27ae60", linestyle=":", label=f"User autonomy {autonomy_minutes:g} min")
    ax.axhline(data[-1, 1], color="#c0392b", linestyle="--", alpha=0.6, label="Modeled end voltage")
    ax.set_xlabel("Time (minutes)"); ax.set_ylabel("String voltage (V)")
    ax.set_title(f"Discharge Curve — {chemistry} — MODEL ESTIMATE, NOT MANUFACTURER DATA")
    ax.grid(True, alpha=0.3); ax.legend(fontsize=8); fig.tight_layout()
    return fig


def modeled_charge_curve_figure(curve: list[dict], chemistry: str) -> plt.Figure:
    data = np.asarray([[p["hours"], p["voltage_v"]] for p in curve], dtype=float)
    if data.ndim != 2 or len(data) < 2 or not np.isfinite(data).all():
        raise ValueError("A valid modeled charge curve is required")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(data[:, 0], data[:, 1], color="#8e44ad", linewidth=2, marker="o")
    ax.set_xlabel("Time (hours)"); ax.set_ylabel("String voltage (V)")
    ax.set_title(f"Charge Profile — {chemistry} — CONCEPTUAL, VERIFY MANUFACTURER/BMS")
    ax.grid(True, alpha=0.3); fig.tight_layout()
    return fig


def efficiency_curve_figure(transformer_based: bool, industrial: bool):
    from ..core.ups import ups_efficiency_curve
    curve = ups_efficiency_curve(transformer_based, industrial)
    loads, effs = zip(*curve)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(loads, effs, linewidth=2)
    ax.axvspan(30, 50, alpha=0.2, label="Typical sweet spot 30–50%")
    ax.set_xlabel("Load (%)"); ax.set_ylabel("Efficiency (%)")
    ax.set_title(f"UPS Efficiency — {'Transformer-based' if transformer_based else 'Transformerless'} / {'Industrial' if industrial else 'Commercial'} — ILLUSTRATIVE")
    ax.grid(True, alpha=0.3); ax.legend(); fig.tight_layout()
    return fig


def peukert_curve_figure(rated_ah: float, rated_hours: float, exponent: float):
    from ..core.battery import peukert_effective_capacity
    times = np.logspace(-1, 2, 100)
    effective = [peukert_effective_capacity(rated_ah, rated_hours, float(t), exponent) for t in times]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(times, effective, linewidth=2)
    ax.set_xscale("log"); ax.set_xlabel("Discharge time (hours, log scale)"); ax.set_ylabel("Effective capacity (Ah)")
    ax.set_title(f"Peukert Effective Capacity — k={exponent}, rated {rated_ah:g} Ah @ {rated_hours:g}h — APPROXIMATION")
    ax.grid(True, alpha=0.3, which="both"); fig.tight_layout()
    return fig


def thdi_bar_figure(selected_pulses: int | None = None):
    from ..core.ups import pulse_characteristics
    pulses = [6, 12, 18]
    values = [pulse_characteristics(p)["thdi_pct"] for p in pulses]
    low = [pulse_characteristics(p)["thdi_min_pct"] for p in pulses]
    high = [pulse_characteristics(p)["thdi_max_pct"] for p in pulses]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    colors = ["#c0392b", "#e67e22", "#27ae60"]
    if selected_pulses in pulses:
        colors[pulses.index(selected_pulses)] = "#2980b9"
    bars = ax.bar([f"{p}-pulse" for p in pulses], values, color=colors, yerr=[np.array(values)-np.array(low), np.array(high)-np.array(values)], capsize=5)
    ax.bar_label(bars, fmt="%.1f%%"); ax.set_ylabel("Typical input THDi (%)")
    ax.set_title("Rectifier THDi — ILLUSTRATIVE RANGES, NOT A PRODUCT GUARANTEE")
    ax.grid(True, axis="y", alpha=0.3); fig.tight_layout()
    return fig


def harmonic_spectrum_figure(pulses: int):
    from ..core.ups import harmonic_spectrum
    spectrum = harmonic_spectrum(pulses)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([str(h) for h in spectrum], list(spectrum.values()), color="#2980b9")
    ax.set_xlabel("Harmonic order"); ax.set_ylabel("Current (% of fundamental)")
    ax.set_title(f"{pulses}-pulse Illustrative Harmonic Spectrum — VERIFY WITH MANUFACTURER/SITE STUDY")
    ax.grid(True, axis="y", alpha=0.3); fig.tight_layout()
    return fig


def runtime_bar_figure(runtimes_min: dict):
    labels = [f"{key}% load" for key in runtimes_min]
    vals = list(runtimes_min.values())
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, vals, color="#2980b9")
    ax.bar_label(bars, fmt="%.1f min"); ax.set_ylabel("Estimated runtime (minutes)")
    ax.set_title("Runtime vs Load — MODEL ESTIMATE, NOT A RUNTIME GUARANTEE")
    ax.grid(True, axis="y", alpha=0.3); fig.tight_layout()
    return fig


def redundancy_figure(result: dict):
    states = result["states"]
    labels = [s["state"] for s in states]
    values = [min(s["load_pct"], 200) if s.get("load_pct") is not None else 0 for s in states]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    colors = ["#27ae60" if v <= 100 else "#c0392b" for v in values]
    bars = ax.barh(labels, values, color=colors)
    ax.axvline(100, color="#c0392b", linestyle="--", label="Continuous rating")
    ax.bar_label(bars, fmt="%.1f%%"); ax.set_xlabel("Load on remaining capacity (%)")
    ax.set_title(f"Redundancy {result['scheme']} — CAPACITY SCREEN ONLY")
    ax.legend(); ax.grid(True, axis="x", alpha=0.3); fig.tight_layout()
    return fig


def inrush_curve_figure(events: list[dict], *, design_kva: float,
                        installed_kva: float, surviving_kva: float) -> plt.Figure:
    """Plot user-entered startup duties and their battery-current screens."""
    fig, (ax_power, ax_current) = plt.subplots(2, 1, figsize=(8, 6.2), sharex=True)
    if not events:
        ax_power.text(0.5, 0.5, "No inrush events entered", ha="center", va="center",
                      transform=ax_power.transAxes, color="#52677f")
        ax_current.text(0.5, 0.5, "Add aggregate startup current, duration and PF on the Inrush / startup tab",
                        ha="center", va="center", transform=ax_current.transAxes, color="#52677f", fontsize=9)
    else:
        start = 0.0
        for index, event in enumerate(events, start=1):
            end = start + max(float(event["duration_s"]), 0.1)
            label = f"{index}. {event['name']}"
            ax_power.hlines(event["output_kva"], start, end, color="#c0392b", linewidth=3, label=label)
            ax_power.vlines([start, end], 0, event["output_kva"], color="#c0392b", linewidth=1, alpha=0.5)
            ax_current.hlines(event.get("dc_current_a", 0.0), start, end, color="#2980b9", linewidth=3)
            ax_current.vlines([start, end], 0, event.get("dc_current_a", 0.0), color="#2980b9", linewidth=1, alpha=0.5)
            ax_power.text((start + end) / 2, event["output_kva"], f" {event['output_kva']:.1f} kVA",
                          va="bottom", ha="left", fontsize=8)
            start = end + max(1.0, end * 0.08)
    ax_power.axhline(design_kva, color="#27ae60", linestyle="--", label=f"Design {design_kva:g} kVA")
    ax_power.axhline(installed_kva, color="#7f8c8d", linestyle=":", label=f"Installed {installed_kva:g} kVA")
    ax_power.axhline(surviving_kva, color="#d35400", linestyle="-.", label=f"Surviving {surviving_kva:g} kVA")
    ax_power.set_ylabel("UPS output apparent power (kVA)")
    ax_power.set_title("Startup / inrush duty — USER INPUT, NOT PRODUCT OVERLOAD EVIDENCE")
    ax_power.grid(True, alpha=0.3)
    if events:
        ax_power.legend(fontsize=7, loc="upper right")
    ax_current.set_xlabel("Illustrative event time (s); events shown sequentially for comparison")
    ax_current.set_ylabel("Battery DC current (A)")
    ax_current.set_title("Battery DC current screen at end-discharge voltage — VERIFY HIGH-RATE DATA")
    ax_current.grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


def save_figure(fig, path: Path | str):
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
