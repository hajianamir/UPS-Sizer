"""Matplotlib theme pass for the UPS performance curves.

``phylax/diagrams/curves.py`` is a frozen numeric/visual contract, so the
curves are themed *after* generation: :func:`apply_plot_theme` repaints only
figure/axes chrome (face colors, ticks, labels, grid, legend frame) for the
requested mode. Plotted data (line/bar coordinates, markers, error bars) is
never touched — ``tests/test_plot_theme.py`` proves the data artists are
pixel-identical before and after theming.
"""
from __future__ import annotations

from matplotlib.figure import Figure

from ..theme.tokens import tokens_for


def plot_chrome(mode: str) -> dict[str, str]:
    """Return the chrome colors (face/text/grid/legend) for ``mode``."""
    tokens = tokens_for(mode)
    return {
        "figure_face": tokens["surface"],
        "axes_face": tokens["surface"],
        "text": tokens["text"],
        "muted": tokens["muted"],
        "grid": tokens["plot_grid"],
        "edge": tokens["plot_edge"],
        "legend_face": tokens["surface_2"],
        "legend_edge": tokens["border"],
    }


def apply_plot_theme(figure: Figure, mode: str) -> Figure:
    """Repaint ``figure`` chrome for ``light``/``dark``; returns the figure."""
    chrome = plot_chrome(mode)
    figure.set_facecolor(chrome["figure_face"])
    for ax in figure.axes:
        ax.set_facecolor(chrome["axes_face"])
        ax.title.set_color(chrome["text"])
        ax.xaxis.label.set_color(chrome["text"])
        ax.yaxis.label.set_color(chrome["text"])
        ax.tick_params(colors=chrome["muted"], labelcolor=chrome["text"])
        for spine in ax.spines.values():
            spine.set_color(chrome["edge"])
        for line in ax.get_xgridlines() + ax.get_ygridlines():
            line.set_color(chrome["grid"])
        legend = ax.get_legend()
        if legend is not None:
            frame = legend.get_frame()
            frame.set_facecolor(chrome["legend_face"])
            frame.set_edgecolor(chrome["legend_edge"])
            for text in legend.get_texts():
                text.set_color(chrome["text"])
    return figure


def snapshot_data(figure: Figure) -> list[tuple[tuple[float, ...], tuple[float, ...]]]:
    """Capture plotted (x, y) data of every axes for parity assertions."""
    snapshot = []
    for ax in figure.axes:
        for line in ax.get_lines():
            snapshot.append((tuple(line.get_xdata(orig=True)), tuple(line.get_ydata(orig=True))))
        for container in ax.containers:
            for patch in getattr(container, "patches", ()):
                bbox = patch.get_bbox()
                snapshot.append((
                    (round(bbox.x0, 9), round(bbox.x1, 9)),
                    (round(bbox.y0, 9), round(bbox.y1, 9)),
                ))
    return snapshot
