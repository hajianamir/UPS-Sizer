"""Phylax visual system: tokens, palette, QSS, fonts, runtime manager."""
from .fonts import INTER_FAMILY, MONO_FAMILY, bundled_fonts_available, load_bundled_fonts
from .manager import DARK_THEME_KEY, REDUCED_MOTION_KEY, THEME_MODE_KEY, ThemeManager
from .palette import build_palette
from .qss import build_stylesheet, render_resource_files
from .tokens import (
    AUTO, COMPONENT_CONTRAST_PAIRS, DARK, LIGHT, LIGHT_TOKENS, DARK_TOKENS,
    MODES, SHARED, TEXT_CONTRAST_PAIRS, TOKENS, contrast_ratio, tokens_for,
)

__all__ = [
    "AUTO", "COMPONENT_CONTRAST_PAIRS", "DARK", "DARK_THEME_KEY", "DARK_TOKENS",
    "INTER_FAMILY", "LIGHT", "LIGHT_TOKENS", "MODES", "MONO_FAMILY",
    "REDUCED_MOTION_KEY", "SHARED", "TEXT_CONTRAST_PAIRS", "THEME_MODE_KEY",
    "TOKENS", "ThemeManager", "build_palette", "build_stylesheet",
    "bundled_fonts_available", "contrast_ratio", "load_bundled_fonts",
    "render_resource_files", "tokens_for",
]
