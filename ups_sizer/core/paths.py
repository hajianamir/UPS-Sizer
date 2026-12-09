"""User data locations; never write into the PyInstaller _MEIPASS bundle."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def bundled_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "UPSSizer"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "UPSSizer"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "UPSSizer"


def data_dir() -> Path:
    override = os.environ.get("UPS_SIZER_DATA_DIR")
    path = Path(override).expanduser() if override else default_data_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path
