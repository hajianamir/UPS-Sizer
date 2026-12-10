"""Plot-theme contract: chrome follows the mode, plotted data is untouched."""
import pytest

from phylax.diagrams import curves
from phylax.gui.theme.tokens import tokens_for
from phylax.gui.widgets.plot_theme import apply_plot_theme, plot_chrome, snapshot_data

BUILDERS = (
    lambda: curves.modeled_discharge_curve_figure(
        [{"minutes": 0, "voltage_v": 460.0}, {"minutes": 30, "voltage_v": 440.0},
         {"minutes": 60, "voltage_v": 380.0}], 60, "VRLA/AGM"),
    lambda: curves.modeled_charge_curve_figure(
        [{"hours": 0, "voltage_v": 380.0}, {"hours": 8, "voltage_v": 460.0}], "VRLA/AGM"),
    lambda: curves.efficiency_curve_figure(True, False),
    lambda: curves.runtime_bar_figure({"100": 60.0, "50": 130.5}),
    lambda: curves.peukert_curve_figure(100.0, 10, 1.15),
    lambda: curves.thdi_bar_figure(selected_pulses=18),
    lambda: curves.redundancy_figure({
        "scheme": "N+1",
        "states": [{"state": "Normal", "load_pct": 50.0},
                   {"state": "One module failed", "load_pct": 100.0}]}),
    lambda: curves.inrush_curve_figure(
        [{"name": "Motor group", "output_kva": 180.0, "duration_s": 5.0, "dc_current_a": 120.0}],
        design_kva=200.0, installed_kva=200.0, surviving_kva=200.0),
    lambda: curves.harmonic_spectrum_figure(18),
)


@pytest.mark.parametrize("index", range(len(BUILDERS)))
def test_plot_data_identical_before_and_after_theming(index):
    figure = BUILDERS[index]()
    before = snapshot_data(figure)
    assert before, "curve builder produced no plottable data"
    apply_plot_theme(figure, "dark")
    assert snapshot_data(figure) == before
    apply_plot_theme(figure, "light")
    assert snapshot_data(figure) == before


def test_plot_chrome_tracks_tokens_per_mode():
    for mode in ("light", "dark"):
        figure = curves.runtime_bar_figure({"100": 60.0})
        apply_plot_theme(figure, mode)
        chrome = plot_chrome(mode)
        assert figure.get_facecolor()[:3] == _rgb(chrome["figure_face"])
        ax = figure.axes[0]
        assert ax.get_facecolor()[:3] == _rgb(chrome["axes_face"])
        assert ax.title.get_color() == chrome["text"]
        assert ax.xaxis.label.get_color() == chrome["text"]
        legend = ax.get_legend()
        if legend is not None:
            assert legend.get_frame().get_facecolor()[:3] == _rgb(chrome["legend_face"])


def test_plot_themes_differ_between_modes():
    assert plot_chrome("light") != plot_chrome("dark")
    assert tokens_for("light")["surface"] != tokens_for("dark")["surface"]


def _rgb(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
