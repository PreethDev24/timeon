"""Shared filesystem locations for source and packaged TimeOn builds."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def config_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TimeOn"
    return Path(os.environ.get("APPDATA", Path.home())) / "TimeOn"


ROOT = resource_root()
UI_INDEX = ROOT / "ui" / "index.html"
LOGO_PNG = ROOT / "assets" / "logo.png"
WINDOWS_ICON = ROOT / "assets" / "timeon.ico"
MAC_ICON = ROOT / "assets" / "timeon.icns"
