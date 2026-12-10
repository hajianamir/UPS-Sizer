"""Design tokens: the single source of truth for the Phylax visual system.

Every color, radius, spacing step, and font stack used by the QSS themes,
the Qt palette builder, the matplotlib plot themes, and the SVG recoloring
passes is defined here. ``tests/test_theme_tokens.py`` pins the contrast
ratios (WCAG 2.1 AA: 4.5:1 for body text, 3:1 for large text and UI
components) and asserts the committed ``light.qss``/``dark.qss`` stylesheets
are byte-identical to :mod:`phylax.gui.theme.qss` generator output, so the
tokens cannot drift from the shipped stylesheets.
"""
from __future__ import annotations

LIGHT = "light"
DARK = "dark"
AUTO = "auto"
MODES = (LIGHT, DARK)


def _hex_to_rgb(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _relative_luminance(value: str) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = _hex_to_rgb(value)
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def contrast_ratio(foreground: str, background: str) -> float:
    """Return the WCAG 2.1 contrast ratio between two ``#rrggbb`` colors."""
    first = _relative_luminance(foreground)
    second = _relative_luminance(background)
    lighter, darker = (first, second) if first >= second else (second, first)
    return (lighter + 0.05) / (darker + 0.05)


#: Shared (mode-independent) tokens.
SHARED: dict[str, object] = {
    # Geometry -----------------------------------------------------------------
    "radius_sm": 4,
    "radius_md": 6,
    "radius_lg": 8,
    "radius_pill": 999,
    "border_width": 1,
    "focus_width": 2,
    "spacing_xs": 4,
    "spacing_sm": 8,
    "spacing_md": 12,
    "spacing_lg": 16,
    "spacing_xl": 24,
    # Typography ---------------------------------------------------------------
    # The application default stays Segoe UI (pinned by test_modern_ui); Inter
    # is the display face for titles/KPI numerals and JetBrains Mono the face
    # for calculation output and code-like content. Both ship in
    # phylax/gui/resources/fonts and are registered at startup — no downloads.
    "font_ui": '"Segoe UI", "Inter", sans-serif',
    "font_display": '"Inter", "Segoe UI", sans-serif',
    "font_mono": '"JetBrains Mono", Consolas, "Courier New", monospace',
    "font_size_base": 10,
    "font_size_title": 20,
    "font_size_app_title": 22,
    "font_size_kpi": 26,
    "font_size_small": 9,
    # Module accent colors (navigation rail + module markers). Decorative only;
    # never the sole carrier of meaning (each marker pairs with a text label).
    "module_ups": "#0C6E88",
    "module_generator": "#B45309",
    "module_charger": "#7C3AED",
    "module_solar": "#16A34A",
}

#: Light-mode color tokens.
LIGHT_TOKENS: dict[str, str] = {
    "app_bg": "#F1F5F6",
    "surface": "#FFFFFF",
    "surface_2": "#E8EFF1",
    "surface_3": "#DEE7EA",
    "border": "#CBD8DD",
    "border_strong": "#7E96A0",
    "text": "#152229",
    "muted": "#4B606A",
    "faint": "#5D737D",
    "primary": "#0C6E88",
    "primary_hover": "#0A5D73",
    "primary_pressed": "#084C5F",
    "on_primary": "#FFFFFF",
    "primary_soft_bg": "#E0F0F6",
    "primary_soft_border": "#A9D3E0",
    "success": "#157A3A",
    "success_bg": "#E2F3E8",
    "warning": "#8A5A00",
    "warning_bg": "#FAEFDB",
    "danger": "#B42318",
    "danger_hover": "#932014",
    "on_danger": "#FFFFFF",
    "danger_bg": "#FBE9E7",
    "info": "#1A56C4",
    "info_bg": "#E7EFFD",
    "focus": "#0C6E88",
    "selection_bg": "#0C6E88",
    "selection_text": "#FFFFFF",
    "tooltip_bg": "#152229",
    "tooltip_text": "#FFFFFF",
    "scrollbar": "#B7C6CC",
    "scrollbar_hover": "#93A8B1",
    "plot_grid": "#D5DEE2",
    "plot_edge": "#5D737D",
    "shade": "rgba(21, 34, 41, 0.08)",
}

#: Dark-mode color tokens.
DARK_TOKENS: dict[str, str] = {
    "app_bg": "#0D1417",
    "surface": "#142024",
    "surface_2": "#1B2A30",
    "surface_3": "#23363D",
    "border": "#2A3E46",
    "border_strong": "#52707C",
    "text": "#EAF1F4",
    "muted": "#A9BAC3",
    "faint": "#93A5AE",
    "primary": "#45B8DC",
    "primary_hover": "#6BC7E3",
    "primary_pressed": "#2AA3C6",
    "on_primary": "#052530",
    "primary_soft_bg": "#123039",
    "primary_soft_border": "#1F4C59",
    "success": "#4ADE80",
    "success_bg": "#0E2E1D",
    "warning": "#FBBF24",
    "warning_bg": "#33240A",
    "danger": "#F87171",
    "danger_hover": "#FCA5A5",
    "on_danger": "#3B0A0A",
    "danger_bg": "#3A1414",
    "info": "#7DD3FC",
    "info_bg": "#0E2A3D",
    "focus": "#45B8DC",
    "selection_bg": "#45B8DC",
    "selection_text": "#052530",
    "tooltip_bg": "#EAF1F4",
    "tooltip_text": "#0D1417",
    "scrollbar": "#3D545E",
    "scrollbar_hover": "#52707C",
    "plot_grid": "#2A3E46",
    "plot_edge": "#93A5AE",
    "shade": "rgba(0, 0, 0, 0.35)",
}

TOKENS: dict[str, dict[str, str]] = {LIGHT: LIGHT_TOKENS, DARK: DARK_TOKENS}

#: (token, background-token, minimum-ratio) text contrast assertions.
TEXT_CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("text", "surface", 7.0),
    ("text", "app_bg", 7.0),
    ("muted", "surface", 4.5),
    ("muted", "app_bg", 4.5),
    ("faint", "surface", 4.5),
    ("faint", "app_bg", 4.5),
    ("on_primary", "primary", 4.5),
    ("on_primary", "primary_hover", 4.5),
    ("on_primary", "primary_pressed", 4.5),
    ("on_danger", "danger", 4.5),
    ("selection_text", "selection_bg", 4.5),
    ("success", "surface", 4.5),
    ("warning", "surface", 4.5),
    ("danger", "surface", 4.5),
    ("info", "surface", 4.5),
    ("success", "success_bg", 4.5),
    ("warning", "warning_bg", 4.5),
    ("danger", "danger_bg", 4.5),
    ("info", "info_bg", 4.5),
    ("tooltip_text", "tooltip_bg", 4.5),
)

#: (token, background-token, minimum-ratio) non-text (UI component / graphic)
#: contrast assertions per WCAG 1.4.11 (3:1 minimum).
COMPONENT_CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("primary", "surface", 3.0),
    ("border_strong", "surface", 3.0),
    ("focus", "surface", 3.0),
)


def tokens_for(mode: str) -> dict[str, str]:
    """Return the color tokens for ``light`` or ``dark`` (unknown -> light)."""
    return TOKENS.get(mode, LIGHT_TOKENS)
