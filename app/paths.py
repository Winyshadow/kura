"""Where K.U.R.A.'s files live. Every other module asks this one. There are two kinds of copy:

* Installed (KURASetup.exe). The program is in %LOCALAPPDATA%\\Programs\\KURA and is replaced by every
  update; everything personal is in %LOCALAPPDATA%\\KURA and stays.
* The folder with START.bat. Everything personal is in its data folder.

KURA_HOME and KURA_PORT point a test copy somewhere else, so it never touches the real one.
The folders are called KURA: Windows drops a dot at the end of a folder's name.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "K.U.R.A."
INSTALLED = bool(getattr(sys, "frozen", False))  # made into a program by build/
CODE_DIR = Path(__file__).resolve().parent
if INSTALLED:
    OPENS_US = Path(sys.executable).resolve()
    ROOT = Path(getattr(sys, "_MEIPASS", OPENS_US.parent))  # what the setup brought along: the page, the artwork, VERSION
    WEB_DIR = ROOT / "web"
    _HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "KURA"
else:
    ROOT = CODE_DIR.parent
    OPENS_US = ROOT / "START.bat"
    WEB_DIR = CODE_DIR / "web"
    _HOME = ROOT / "data"
BRAND_DIR = ROOT / "brand"
DATA_DIR = Path(os.environ.get("KURA_HOME") or _HOME)
COVER_DIR = DATA_DIR / "covers"
LOG_PATH = DATA_DIR / "kura.log"
PORT = int(os.environ.get("KURA_PORT") or 5590)  # Loot Radar uses 5577 and 5578
DRY_RUN = bool(os.environ.get("KURA_DRY_RUN"))    # tests: say what would start, start nothing


def version() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "?"
