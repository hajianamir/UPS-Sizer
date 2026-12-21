"""Application entry point, first-run welcome and packaged smoke test."""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import traceback
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QDialog

from .core.project import load_project, save_project
from .core.workspace import load_workspace, save_workspace
from .diagrams.block_diagram import diagram_to_png
from .diagrams.sld import svg_to_png
from .gui.help_viewer import find_help_file
from .gui.main_window import APP_VERSION, MainWindow
from .gui.shell import ALL_MODULES as MODULE_ORDER
from .gui.shell import PlatformWelcomeDialog, ShellWindow, settings_bool
from .gui.theme.manager import ThemeManager
from .report.module_reports import build_module_excel, build_module_pdf
from .report.cable_report import export_cable_report
from .report.transformer_report import export_transformer_report
from .report.ats_report import export_ats_report
from .report.capacitor_report import export_capacitor_report
from .report.harmonic_report import export_harmonic_report
from .report.conduit_report import export_conduit_report
from .report.cable_tray_report import export_cable_tray_report
from .report.ground_grid_report import export_ground_grid_report
from .report.protection_coordination_report import export_protection_coordination_report
from .report.busbar_report import export_busbar_report
from .report.pdf_builder import build_bom_csv, build_excel_report, build_pdf_report


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


def configure_application(app: QApplication) -> QApplication:
    """Apply the modern baseline look: Fusion style + Segoe UI typeface.

    The token-driven theme manager then layers the generated QSS, the
    matching QPalette, and the bundled Inter/JetBrains Mono faces on top;
    Fusion keeps every control visually consistent across Windows, Linux
    and macOS. High-DPI scale factors pass through unrounded so 125/150%
    displays render crisply.
    """
    app.setStyle("Fusion")
    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)
    manager = ThemeManager.instance()
    manager.apply_baseline()
    manager.watch_system_theme()
    return app


def run_smoke_test(output_dir: Path) -> int:
    """Exercise the real GUI/engine/export paths without a human at the screen."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    output_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([sys.argv[0]])
    configure_application(app)
    app.setApplicationName("Phylax")
    app.setOrganizationName("Phylax")
    # A completed smoke run also seeds first-run state so the subsequent normal
    # launch test opens the workspace rather than the welcome dialog.
    settings = QSettings("Phylax", "Phylax")
    settings.setValue("welcome_ok", True)
    settings.sync()
    window = MainWindow()
    # Exercise a non-zero startup event through calculation, curve, report and
    # project serialization rather than only the no-inrush default path.
    window._add_inrush_row("Smoke motor group", 180, 0.2, 0.25)
    window.calculate()
    if window.results is None:
        raise RuntimeError("Smoke calculation failed: " + window.output.toPlainText())
    if window.results["inrush"]["event_count"] != 1 or window.results["inrush"]["max_dc_current_a"] <= 0:
        raise RuntimeError("Smoke inrush screen was not populated")
    if not window.sld_svg:
        raise RuntimeError("Smoke SLD render failed")
    svg_to_png(window.sld_svg, output_dir / "sld.png")
    (output_dir / "sld.svg").write_text(window.sld_svg, encoding="utf-8")
    curve_paths = []
    for name, figure in window.curve_figures.items():
        path = output_dir / f"curve_{name}.png"
        figure.savefig(path, dpi=120, bbox_inches="tight")
        curve_paths.append(path)
    project = {"name": window.results["inputs"]["project_name"], "date": "smoke-test", "inputs": window.results["inputs"]}
    build_pdf_report(output_dir / "report.pdf", project, window.results, sld_svg_path=output_dir / "sld.png", curve_pngs=curve_paths)
    build_excel_report(output_dir / "report.xlsx", project, window.results)
    build_bom_csv(output_dir / "bom.csv", window.results["bom"])
    project_path = output_dir / "sample.upsproj"
    save_project(project_path, inputs=window.results["inputs"], custom_models=window.custom_models,
                 results=window.results, sld_svg=window.sld_svg, metadata={"smoke_test": True})
    reloaded = load_project(project_path)
    if reloaded["inputs"].model_dump(mode="json") != window.results["inputs"]:
        raise RuntimeError("Project round-trip mismatch")
    module_results = _run_module_smoke_tests(output_dir)
    artifacts = {path.name: path.stat().st_size for path in output_dir.iterdir() if path.is_file()}
    if any(size <= 0 for size in artifacts.values()):
        raise RuntimeError("One or more smoke artifacts are empty")
    manifest = {
        "status": "PASS", "app_version": APP_VERSION, "python": sys.version.split()[0],
        "pyside6": _package_version("PySide6"), "pyinstaller": _package_version("PyInstaller"),
        "uniwire": _package_version("uniwire"), "platform": sys.platform,
        "sld_renderer": window.sld_renderer, "autonomy": window.results["autonomy"],
        "battery_configuration": {key: window.results["battery"][key] for key in ("series_blocks", "parallel_strings", "total_blocks", "sizing_method")},
        "ups_selection": {
            "status": window.results["ups_selection"]["status"],
            "product_backed": window.results["ups_selection"]["product_backed"],
            "module_kva": window.results["ups_selection"]["selected"]["module_kva"],
            "total_modules": window.results["ups_selection"]["selected"]["total_modules"],
        },
        "inrush": {
            "event_count": window.results["inrush"]["event_count"],
            "max_output_kva": window.results["inrush"]["max_output_kva"],
            "max_dc_current_a": window.results["inrush"]["max_dc_current_a"],
            "max_c_rate_per_string_h1": window.results["inrush"]["max_c_rate_per_string_h1"],
            "governing_transient_source": window.results["ups_selection"]["demand"]["governing_transient_source"],
        },
        "modules": module_results,
        "help_chm_present": (Path(__file__).parent / "help" / "Phylax_Help.chm").is_file(),
        "help_resolved": str(find_help_file()),
        "help_resolved_exists": find_help_file().is_file(),
        "runtime_minutes": window.results["runtime"]["minutes_by_load_percent"],
        "artifacts": artifacts,
    }
    (output_dir / "smoke_result.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    window.close()
    return 0


def _run_module_smoke_tests(output_dir: Path) -> dict:
    """Drive module pages and verify every workspace section round-trips."""
    shell = ShellWindow()
    generator = shell.pages["generator"]
    generator.fields["load_mode"].setCurrentIndex(generator.fields["load_mode"].findData("kw"))
    generator.fields["load_value"].setValue(120)
    generator.fields["motor_mode"].setCurrentIndex(generator.fields["motor_mode"].findData("flc"))
    generator.fields["motor_flc_a"].setValue(60)
    generator.calculate()
    if generator.results is None or generator.results["selected_rating_kva"] != 250:
        raise RuntimeError("Generator smoke calculation failed: " + generator.output.toPlainText())
    charger = shell.pages["charger"]
    charger.fields["load_current_a"].setValue(10)
    charger.fields["battery_ah"].setValue(200)
    charger.fields["recharge_hours"].setValue(8)
    charger.calculate()
    if charger.results is None or charger.results["selected_current_a"] != 40.0:
        raise RuntimeError("Charger smoke calculation failed: " + charger.output.toPlainText())
    solar = shell.pages["solar"]
    solar.fields["panel_model"].setCurrentIndex(solar.fields["panel_model"].findData("Mono 400W template"))
    for index in range(12):
        solar.fields[f"psh_{index}"].setValue(4.5)
    solar.calculate()
    if solar.results is None or solar.results["panel_count"] != 6:
        raise RuntimeError("Solar smoke calculation failed: " + solar.output.toPlainText())
    new_pages = {
        "cable": shell.pages["cable"],
        "transformer": shell.pages["transformer"],
        "ats": shell.pages["ats"],
        "capacitor": shell.pages["capacitor"],
        "harmonic": shell.pages["harmonic"],
        "conduit": shell.pages["conduit"],
        "cable_tray": shell.pages["cable_tray"],
        "ground_grid": shell.pages["ground_grid"],
        "protection_coordination": shell.pages["protection_coordination"],
        "busbar": shell.pages["busbar"],
    }
    for key, page in new_pages.items():
        page.calculate()
        if page.results is None:
            raise RuntimeError(f"{key.title()} smoke calculation failed: " + page.output.toPlainText())
    exporters = {
        "cable": export_cable_report,
        "transformer": export_transformer_report,
        "ats": export_ats_report,
        "capacitor": export_capacitor_report,
        "harmonic": export_harmonic_report,
        "conduit": export_conduit_report,
        "cable_tray": export_cable_tray_report,
        "ground_grid": export_ground_grid_report,
        "protection_coordination": export_protection_coordination_report,
        "busbar": export_busbar_report,
    }
    for key in ("generator", "charger", "solar", *new_pages):
        page = shell.pages[key]
        diagram_png = diagram_to_png(page.diagram_svg, output_dir / f"{key}_diagram.png")
        if key in exporters:
            exporters[key](output_dir / f"{key}_report.pdf", "pdf", page.results)
            exporters[key](output_dir / f"{key}_report.xlsx", "xlsx", page.results)
        else:
            build_module_pdf(output_dir / f"{key}_report.pdf", key,
                             page.results["inputs"]["project_name"], page.results,
                             diagram_png_path=diagram_png)
            build_module_excel(output_dir / f"{key}_report.xlsx", key,
                               page.results["inputs"]["project_name"], page.results)
    workspace_path = output_dir / "smoke.phylax"
    sections = shell._collect_sections()
    save_workspace(workspace_path, **sections, metadata={"smoke_test": True})
    reloaded = load_workspace(workspace_path)
    for key, model in sections.items():
        expected = model.model_dump(mode="json") if hasattr(model, "model_dump") else model
        if reloaded["modules"][key].model_dump(mode="json") != expected:
            raise RuntimeError(f"Workspace round-trip mismatch for {key}")
    selections = {
        "generator_kva": generator.results["selected_rating_kva"],
        "charger_a": charger.results["selected_current_a"],
        "solar_panels": solar.results["panel_count"],
        "cable_mm2": new_pages["cable"].results["selected_size_mm2"],
        "transformer_kva": new_pages["transformer"].results["selected_kva"],
        "ats_frame_a": new_pages["ats"].results["frame_a"],
        "capacitor_kvar": new_pages["capacitor"].results["selected_rated_kvar"],
        "harmonic_tdd_pct": new_pages["harmonic"].results["post_filter_tdd_pct"],
        "conduit_size": new_pages["conduit"].results["selected_nominal"],
        "cable_tray_width_mm": new_pages["cable_tray"].results["selected_width_mm"],
        "ground_grid_rg_ohm": new_pages["ground_grid"].results["grid_resistance_ohm"],
        "protection_min_cti_s": new_pages["protection_coordination"].results["min_cti_s"],
        "busbar_area_mm2": new_pages["busbar"].results["selected_area_mm2"],
    }
    shell.load_workspace_file(workspace_path)
    modules = dict(selections, workspace_modules=sorted(reloaded["modules"].keys()))
    shell.close()
    return modules


def run_gui_launch_test(output_path: Path) -> int:
    """Create and show the real workspace using the native Qt platform plugin."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([sys.argv[0]])
    configure_application(app)
    app.setApplicationName("Phylax")
    app.setOrganizationName("Phylax")
    window = ShellWindow()
    window.show()
    app.processEvents()
    navigated = []
    for key, _, _ in MODULE_ORDER:
        window._select_module(key)
        app.processEvents()
        navigated.append(window.current_module())
    theme_before = window.ups_window._dark
    window.toggle_theme()
    window.toggle_theme()
    app.processEvents()
    help_file = find_help_file()
    result = {
        "status": "PASS" if window.isVisible() else "FAIL",
        "main_window_created": True,
        "modules": [key for key, _, _ in MODULE_ORDER],
        "modules_navigated": navigated,
        "theme_toggle_restored": window.ups_window._dark is theme_before,
        "ups_embedded": window.pages["ups"] is window.ups_window,
        "help_chm_present": (Path(__file__).parent / "help" / "Phylax_Help.chm").is_file(),
        "help_html_present": (Path(__file__).parent / "help" / "index.html").is_file(),
        "help_resolved": str(help_file),
        "help_resolved_exists": help_file.is_file(),
        "visible": window.isVisible(),
        "window_title": window.windowTitle(),
        "platform_name": app.platformName(),
        "python": sys.version.split()[0],
        "pyside6": _package_version("PySide6"),
    }
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    window.close()
    app.processEvents()
    return 0 if result["status"] == "PASS" else 1


def main() -> int:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--gui-launch-test", action="store_true")
    parser.add_argument("--output-dir", default="smoke-output")
    args, _ = parser.parse_known_args()
    gui_hook_output = os.environ.get("PHYLAX_GUI_TEST_OUTPUT")
    if args.smoke_test or args.gui_launch_test or gui_hook_output:
        output_dir = Path(args.output_dir).resolve()
        try:
            if args.smoke_test:
                return run_smoke_test(output_dir)
            output_path = Path(gui_hook_output).resolve() if gui_hook_output else output_dir / "gui_launch_result.json"
            return run_gui_launch_test(output_path)
        except Exception:
            # Windowed PyInstaller builds have no console. Preserve the failure
            # beside the requested artifacts so CI can report the real cause.
            output_dir.mkdir(parents=True, exist_ok=True)
            error_name = "smoke_error.txt" if args.smoke_test else "launch_error.txt"
            (output_dir / error_name).write_text(traceback.format_exc(), encoding="utf-8")
            if gui_hook_output:
                Path(gui_hook_output).parent.mkdir(parents=True, exist_ok=True)
                (Path(gui_hook_output).with_suffix(".error.txt")).write_text(traceback.format_exc(), encoding="utf-8")
            raise
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    try:
        # Must precede the QApplication instance to take effect: fractional
        # scales (125/150%) pass through unrounded for crisp rendering.
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except (AttributeError, RuntimeError):  # pragma: no cover - old Qt
        pass
    app = QApplication(sys.argv)
    configure_application(app)
    app.setApplicationName("Phylax")
    app.setOrganizationName("Phylax")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "gui" / "resources" / "app.ico")))
    settings = QSettings("Phylax", "Phylax")
    if not settings_bool(settings, "welcome_ok", False):
        welcome = PlatformWelcomeDialog()
        ThemeManager.instance().apply(welcome)
        if welcome.exec() == QDialog.Accepted:
            settings.setValue("welcome_ok", not welcome.show_again.isChecked())
    window = ShellWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
