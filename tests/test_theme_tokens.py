"""Visual-system contract: token validity, WCAG AA contrast, QSS drift."""
import re
from pathlib import Path

from phylax.gui import icons
from phylax.gui.theme import fonts as font_module
from phylax.gui.theme.qss import build_stylesheet
from phylax.gui.theme.tokens import (
    COMPONENT_CONTRAST_PAIRS, SHARED, TEXT_CONTRAST_PAIRS, TOKENS,
    contrast_ratio, tokens_for,
)

RESOURCES = Path(__file__).resolve().parent.parent / "phylax" / "gui" / "resources"
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def test_all_color_tokens_are_valid_hex():
    for mode, tokens in TOKENS.items():
        for key, value in tokens.items():
            if key == "shade":
                assert value.startswith("rgba("), (mode, key)
                continue
            assert HEX.match(value), (mode, key, value)


def test_text_contrast_meets_wcag_aa():
    for mode in ("light", "dark"):
        tokens = tokens_for(mode)
        for foreground, background, minimum in TEXT_CONTRAST_PAIRS:
            ratio = contrast_ratio(tokens[foreground], tokens[background])
            assert ratio >= minimum, (mode, foreground, background, round(ratio, 2))


def test_component_contrast_meets_wcag_non_text_minimum():
    for mode in ("light", "dark"):
        tokens = tokens_for(mode)
        for foreground, background, minimum in COMPONENT_CONTRAST_PAIRS:
            ratio = contrast_ratio(tokens[foreground], tokens[background])
            assert ratio >= minimum, (mode, foreground, background, round(ratio, 2))


def test_committed_qss_matches_generator_output():
    # The shipped stylesheets are generated artifacts: any hand edit without
    # regenerating from tokens fails here, keeping tokens authoritative.
    for name in ("light", "dark"):
        committed = (RESOURCES / f"{name}.qss").read_text(encoding="utf-8")
        assert committed == build_stylesheet(name), name


def test_qss_references_only_defined_hex_tokens():
    for name in ("light", "dark"):
        qss = (RESOURCES / f"{name}.qss").read_text(encoding="utf-8")
        allowed = {value.lower() for value in tokens_for(name).values() if value.startswith("#")}
        allowed |= {str(value).lower() for value in SHARED.values()
                    if isinstance(value, str) and value.startswith("#")}
        allowed |= {"#334155"}  # neutral icon-loader default, not a token
        for literal in set(re.findall(r"#[0-9a-fA-F]{3,8}\b", qss)):
            assert literal.lower() in allowed, (name, literal)


def test_all_lucide_icons_ship_and_use_currentcolor():
    assert set(icons.ICON_NAMES) <= {path.stem for path in (RESOURCES / "icons").glob("*.svg")}
    for name in icons.ICON_NAMES:
        source = (RESOURCES / "icons" / f"{name}.svg").read_text(encoding="utf-8")
        assert "<svg" in source and "currentColor" in source, name


def test_bundled_fonts_ship_as_valid_sfnt():
    for filename in ("Inter-var.ttf", "JetBrainsMono-var.ttf"):
        data = (font_module.fonts_dir() / filename).read_bytes()
        assert len(data) > 100_000, filename
        assert data[:4] == b"\x00\x01\x00\x00", filename
