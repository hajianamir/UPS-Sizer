"""Discharge / charge / efficiency / Peukert plots (matplotlib)."""
from __future__ import annotations
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

def _measured_voltage_figure(points, *, source: str, title: str, x_label: str,
                             autonomy_minutes: float | None = None):
    """Plot actual supplied data without inventing a voltage or runtime curve."""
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
    ax.plot(data[:, 0], data[:, 1], marker="o", label="Supplied points (lines between points are visual guides)")
    if autonomy_minutes is not None:
        ax.axvline(autonomy_minutes, linestyle=":", color="green", label=f"Required autonomy {autonomy_minutes:g} min")
    ax.set_xlabel(x_label)
    ax.set_ylabel("Voltage (V)")
    ax.set_title(title)
    ax.text(0, -0.27, f"Source: {source}", transform=ax.transAxes, fontsize=8, wrap=True)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    return fig


def discharge_curve_figure(load_w: float, string_voltage: float, autonomy_h: float,
                           chemistry: str = "VRLA/AGM", peukert: float = 1.15,
                           installed_ah: float = 100.0, end_voltage_per_cell: float = 1.67,
                           *, voltage_points=None, source: str = ""):
    """Plot supplied (minutes, string V) data. No synthetic runtime prediction."""
    if voltage_points is None:
        raise ValueError("Manufacturer or measured discharge voltage points are required")
    return _measured_voltage_figure(voltage_points, source=source,
                                    title="Supplied discharge data — confirm test conditions",
                                    x_label="Time (minutes)", autonomy_minutes=autonomy_h * 60)


def charge_curve_figure(string_voltage: float, float_v_per_cell: float = 2.27,
                        equalize_v_per_cell: float = 2.35, *, voltage_points=None, source: str = ""):
    """Plot supplied (hours, string V) data. No assumed charge profile."""
    if voltage_points is None:
        raise ValueError("Manufacturer or measured charge voltage points are required")
    return _measured_voltage_figure(voltage_points, source=source,
                                    title="Supplied charge data — confirm test conditions",
                                    x_label="Time (hours)")

def efficiency_curve_figure(transformer_based: bool, industrial: bool):
    from ..core.ups import ups_efficiency_curve
    curve = ups_efficiency_curve(transformer_based, industrial)
    loads = [c[0] for c in curve]
    effs = [c[1] for c in curve]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(loads, effs, linewidth=2)
    ax.axvspan(30, 50, alpha=0.2, label="Sweet spot 30-50%")
    ax.set_xlabel("Load (%)")
    ax.set_ylabel("Efficiency (%)")
    ax.set_title(f"UPS Efficiency — {'Transformer-based' if transformer_based else 'Transformerless'} / {'Industrial' if industrial else 'Commercial'}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    return fig

def peukert_curve_figure(rated_ah: float, rated_hours: float, exponent: float):
    from ..core.battery import peukert_effective_capacity
    times = np.logspace(-1, 2, 100)  # 0.1h to 100h
    eff = [peukert_effective_capacity(rated_ah, rated_hours, float(t), exponent) for t in times]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(times, eff, linewidth=2)
    ax.set_xscale("log")
    ax.set_xlabel("Discharge time (hours, log scale)")
    ax.set_ylabel("Effective capacity (Ah)")
    ax.set_title(f"Peukert Effective Capacity — k={exponent}, rated {rated_ah} Ah @ {rated_hours}h")
    ax.grid(True, alpha=0.3, which="both")
    fig.tight_layout()
    return fig

def thdi_bar_figure():
    fig, ax = plt.subplots(figsize=(6, 4))
    pulses = ["6-pulse", "12-pulse", "18-pulse"]
    thdi = [30, 10, 5]
    ax.bar(pulses, thdi, color=["#c0392b", "#e67e22", "#27ae60"])
    # Values are illustrative; IEEE 519 current limits depend on conditions.
    ax.set_ylabel("THDi (%)")
    ax.set_title("Illustrative THDi assumptions — verify manufacturer data")
    fig.tight_layout()
    return fig

def runtime_bar_figure(runtimes_min: dict):
    fig, ax = plt.subplots(figsize=(8, 4))
    labels = list(runtimes_min.keys())
    vals = list(runtimes_min.values())
    ax.bar(labels, vals, color="#2980b9")
    ax.set_ylabel("Runtime (minutes)")
    ax.set_title("Supplied runtime values — not independently verified")
    for i, v in enumerate(vals):
        ax.text(i, v + max(vals)*0.02, f"{v:.0f} min", ha="center")
    fig.tight_layout()
    return fig

def save_figure(fig, path: Path | str):
    fig.savefig(str(path), dpi=150, bbox_inches="tight")
    plt.close(fig)
