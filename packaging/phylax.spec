# -*- mode: python ; coding: utf-8 -*-
# Windows one-file, windowed build. Equivalent to:
# pyinstaller --onefile --windowed --name Phylax --icon assets/app.ico run_app.py
#
# Bundled asset groups (single PyInstaller run; the Inno installer in
# installer/ wraps this exact output and never rebuilds it):
#   phylax/catalogs            screening catalogs (JSON)
#   phylax/gui/resources       light/dark QSS, app icon, Lucide SVG icon set
#                              (icons/*.svg), bundled Inter + JetBrains Mono
#                              variable fonts (fonts/*.ttf)
#   phylax/help                compiled CHM container + HTML topic sources
#   assets/app.ico             Windows application/exe icon
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
datas = [
    (str(root / "phylax" / "catalogs"), "phylax/catalogs"),
    (str(root / "phylax" / "gui" / "resources"), "phylax/gui/resources"),
    (str(root / "phylax" / "help"), "phylax/help"),
    (str(root / "assets" / "app.ico"), "assets"),
] + collect_data_files("resvg_py") + collect_data_files("matplotlib") + collect_data_files("uniwire")

a = Analysis(
    [str(root / "run_app.py")],
    pathex=[str(root)],
    binaries=[],
    datas=datas,
    hiddenimports=collect_submodules("uniwire") + ["PySide6.QtSvg", "PySide6.QtSvgWidgets", "resvg_py"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngine", "PySide6.QtQuick", "PySide6.QtQml"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Phylax",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "assets" / "app.ico"),
)
