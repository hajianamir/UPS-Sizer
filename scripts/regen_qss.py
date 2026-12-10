"""Regenerate phylax/gui/resources/{light,dark}.qss from design tokens.

The committed stylesheets are generated artifacts: edit
``phylax/gui/theme/tokens.py`` or ``phylax/gui/theme/qss.py``, run this
script, and commit the result. ``tests/test_theme_tokens.py`` fails when the
committed files drift from generator output.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phylax.gui.theme.qss import render_resource_files


def main() -> int:
    resources = ROOT / "phylax" / "gui" / "resources"
    for name, content in render_resource_files().items():
        (resources / name).write_text(content, encoding="utf-8")
        print(f"wrote {resources / name} ({len(content)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
