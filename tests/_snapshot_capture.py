"""Subprocess screenshot worker for tests/test_snapshots.py.

Renders one deterministic shell screenshot and writes it to stdout path::

    python tests/_snapshot_capture.py <module> <theme> <outpath>

``QT_SCALE_FACTOR`` comes from the environment (the test sets 1.0 or 1.5);
each capture runs in a fresh process because Qt scale factors only apply at
application startup. Not a test module itself (leading underscore).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _calculate(shell, module: str) -> None:
    if module == "ups":
        window = shell.ups_window
        window.fields["kva"].setValue(200)
        window.fields["hours"].setValue(1)
        window.fields["minutes"].setValue(0)
        window.calculate()
    else:
        page = shell.pages[module]
        if module == "generator":
            page.fields["load_mode"].setCurrentIndex(page.fields["load_mode"].findData("kw"))
            page.fields["load_value"].setValue(120)
        elif module == "charger":
            page.fields["load_current_a"].setValue(10)
            page.fields["battery_ah"].setValue(200)
            page.fields["recharge_hours"].setValue(8)
        elif module == "solar":
            page.fields["panel_model"].setCurrentIndex(
                page.fields["panel_model"].findData("Mono 400W template"))
            for index in range(12):
                page.fields[f"psh_{index}"].setValue(4.5)
        page.calculate()


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from phylax.__main__ import configure_application
    from phylax.gui.shell import ShellWindow
    from phylax.gui.theme.manager import ThemeManager

    module, theme, outpath = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    app = QApplication([])
    configure_application(app)
    ThemeManager.instance().set_mode(theme)
    shell = ShellWindow()
    shell.show()
    app.processEvents()
    _calculate(shell, module)
    shell._select_module(module)
    app.processEvents()
    app.processEvents()
    outpath.parent.mkdir(parents=True, exist_ok=True)
    if not shell.grab().save(str(outpath)):
        raise RuntimeError(f"screenshot save failed: {outpath}")
    print(f"captured {module}/{theme} scale={app.devicePixelRatio()} -> {outpath}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
