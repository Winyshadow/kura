"""How K.U.R.A. and Loot Radar, the sister app, find each other on this PC.

Every time one of them starts, it writes the full path of what opens it in Windows' registry: value
"Open" in the key of its own name (see KEY). The other one looks there. Loot Radar is only
started when you press the button, and never downloaded: "Get" opens its page in the browser.
"""

from __future__ import annotations

import os
from pathlib import Path

import paths
import store

KEY = r"Software\solitary_samurai"
US, THEM, VALUE = "KURA", "Loot Radar", "Open"
OPENS_IT = ("lootradar.exe", "start.bat")  # nothing else is ever started, whatever the registry says
PAGE = "https://github.com/Winyshadow/loot-radar/releases/latest"


def read(app: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{KEY}\\{app}") as k:
            return str(winreg.QueryValueEx(k, VALUE)[0])
    except (ImportError, OSError):
        return ""


def say_where_we_are() -> None:
    """So Loot Radar's own button can open K.U.R.A. A test copy never says it."""
    us = paths.OPENS_US
    if os.environ.get("KURA_HOME") or not us.is_file() or read(US) == str(us):
        return
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, f"{KEY}\\{US}", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, str(us))
    except (ImportError, OSError) as exc:
        store.log(f"Couldn't note where K.U.R.A. is for Loot Radar: {exc}", "warn")


def _opens_loot_radar(path: str) -> bool:
    p = Path(path)
    return (len(p.drive) == 2 and p.is_absolute()             # on this PC, not on a network
            and p.name.lower() in OPENS_IT and p.is_file()
            and p != paths.OPENS_US)


def where() -> str:
    """What opens Loot Radar on this PC, or "". Before 3.0 it didn't say, so look where its setup puts it."""
    usual = os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs", "Loot Radar", "LootRadar.exe")
    return next((p for p in (read(THEM), usual) if _opens_loot_radar(p)), "")


def start() -> bool:
    """Start Loot Radar, like a double-click on it. False when it isn't on this PC."""
    path = where()
    if not path:
        return False
    if not paths.DRY_RUN:
        os.startfile(path, cwd=os.path.dirname(path))
    store.log(f"{'Would start' if paths.DRY_RUN else 'Started'} Loot Radar: {path}")
    return True


def may_come_forward() -> None:
    """Windows only lets the program you're using bring another one to the front: pass that on."""
    if os.name == "nt" and not paths.DRY_RUN:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
