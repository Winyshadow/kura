"""Games installed (or being installed) through Steam, read from Steam's own files on this PC (read-only, no login).

steamapps/libraryfolders.vdf lists the library folders on every drive, and each of those has an
appmanifest_<id>.acf per game with its name, folder and when it was last played.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from names import clean

_TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([{}])')
# Things Steam installs that aren't games
_TOOLS = re.compile(r"^(steamworks common|steam linux runtime|proton\b|steamvr$)|dedicated server|\bsdk$", re.I)
INSTALLED, PAUSED = 4, 512  # bits in StateFlags: "fully installed", "update paused"


def parse_vdf(text: str) -> dict:
    """Valve's text format: "key" "value" and "key" { ... }, nested. Keys are lower-cased."""
    root: dict = {}
    stack, name = [root], None
    for quoted, brace in _TOKEN.findall(text):
        if brace == "{":
            child: dict = {}
            stack[-1][(name or "").lower()] = child
            stack.append(child)
            name = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            name = None
        elif name is None:
            name = quoted
        else:
            stack[-1][name.lower()] = re.sub(r"\\(.)", r"\1", quoted)
            name = None
    return root


def steam_dir() -> Path | None:
    if os.environ.get("KURA_STEAM"):  # tests
        p = Path(os.environ["KURA_STEAM"])
        return p if p.exists() else None
    try:
        import winreg
    except ImportError:
        return None
    for hive, path, field in (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ):
        try:
            with winreg.OpenKey(hive, path) as k:
                p = Path(winreg.QueryValueEx(k, field)[0])
            if p.exists():
                return p
        except OSError:
            continue
    return None


def is_tool(name: str) -> bool:
    return bool(_TOOLS.search(name))


def users() -> list[dict]:
    """Who has signed in to Steam on this PC, the last one first: [{"id", "name"}]."""
    home = steam_dir()
    try:
        listed = parse_vdf((home / "config" / "loginusers.vdf").read_text(encoding="utf-8", errors="replace")) if home else {}
    except OSError:
        return []
    found = [(i, u) for i, u in (listed.get("users") or {}).items() if i.isdigit() and isinstance(u, dict)]
    found.sort(key=lambda x: (x[1].get("mostrecent") == "1", _number(x[1].get("timestamp"))), reverse=True)
    return [{"id": i, "name": u.get("personaname") or i} for i, u in found]


def _number(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _library_folders() -> list[Path]:
    home = steam_dir()
    if not home:
        return []
    folders = [home]
    try:
        listed = parse_vdf((home / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))
        for entry in (listed.get("libraryfolders") or {}).values():
            path = entry.get("path") if isinstance(entry, dict) else entry  # very old files: just the path
            if path and Path(path) not in folders and Path(path).is_dir():
                folders.append(Path(path))
    except OSError:
        pass
    return folders


def manifest(appid: str) -> dict:
    """What Steam keeps about one game on this PC, or {}."""
    for folder in _library_folders():
        try:
            return parse_vdf((folder / "steamapps" / f"appmanifest_{appid}.acf").read_text(encoding="utf-8", errors="replace")).get("appstate") or {}
        except OSError:
            continue
    return {}


def progress(appid: str) -> dict:
    """How far Steam is with installing this game: {"pct": 0 to 100, or None when it doesn't say (yet), "paused"}."""
    app = manifest(appid)
    done, todo = (sum(_number(app.get(k)) for k in keys) for keys in (("bytesdownloaded", "bytesstaged"), ("bytestodownload", "bytestostage")))
    return {"pct": min(99, 100 * done // todo) if todo else None, "paused": bool(_number(app.get("stateflags")) & PAUSED)}


def steam() -> list[dict]:
    out, seen = [], set()
    for folder in _library_folders():
        for f in sorted((folder / "steamapps").glob("appmanifest_*.acf")):
            try:
                app = parse_vdf(f.read_text(encoding="utf-8", errors="replace")).get("appstate") or {}
            except OSError:
                continue
            appid, name, played = str(app.get("appid") or ""), clean(app.get("name")), _number(app.get("lastplayed"))
            if not appid.isdigit() or not name or appid in seen or is_tool(name):
                continue
            # While an installed game updates, the bit can be off: then its files are there already
            ready = bool(_number(app.get("stateflags")) & INSTALLED or (played and _number(app.get("sizeondisk"))))
            seen.add(appid)
            out.append({"store": "steam", "id": appid, "name": name, "installed": ready, "installing": not ready, "last_played": played,
                        "folder": str(folder / "steamapps" / "common" / str(app.get("installdir") or "")),
                        "launch": {"url": f"steam://rungameid/{appid}"} if ready else None,
                        "uninstall": {"url": f"steam://uninstall/{appid}"} if ready else None})
    return out
