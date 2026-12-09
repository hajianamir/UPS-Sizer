# -*- mode: python ; coding: utf-8 -*-
# Windows one-file, windowed build. Equivalent to:
# pyinstaller --onefile --windowed --name UPSSizer --icon assets/app.ico run_app.py
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
datas = [
    (str(root / "ups_sizer" / "catalogs"), "ups_sizer/catalogs"),
    (str(root / "ups_sizer" / "gui" / "resources"), "ups_sizer/gui/resources"),
    (str(root / "ups_sizer" / "help"), "ups_sizer/help"),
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
    name="UPSSizer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "assets" / "app.ico"),
)
