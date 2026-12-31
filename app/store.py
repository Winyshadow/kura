"""Saves K.U.R.A.'s small files (JSON). Grown out of Loot Radar's store.

A save is written to a new file first and the old one is kept as a .bak, so a power cut or a
crash in the middle of saving never loses favourites or settings.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import paths

USER_FILE = "user.json"        # favourites, settings, what was started from here: can't be made again
LIBRARY_FILE = "library.json"  # the last scan: only there for a fast start
COVERS_FILE = "covers.json"    # when a cover was last looked for

DEFAULT_USER = {
    "favourites": {},   # copy id ("steam:570") -> when it was marked
    "hidden": {},       # copy id -> when it was hidden
    "not_interested": {},  # copy id -> when it was taken out of Suggested
    "collections": {},  # id -> {"name", "games": {copy id -> when it was added}}
    "pinned": {},       # copy id -> {achievement's name -> when it was pinned in a hunt}
    "owned": {},        # copy id of an Xbox game you only seemed to have played -> when you said it's yours
    "launched": {},     # copy id -> when it was last started from K.U.R.A.
    "settings": {"gate": True, "name_covers": False, "loot_radar": True, "game_pass": False, "welcomed": True},
    "tray_tip_shown": False,
    "moved_from": "",   # the installed K.U.R.A. copied this data folder of the START.bat copy (moving.py)
}

_lock = threading.RLock()
_damaged: set[Path] = set()


class StoreError(OSError):
    """A file is there but can't be read right now. Never answered with empty defaults: saving
    those would overwrite what's in it."""


def _backup(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def _parse(path: Path) -> dict | None:
    for attempt in range(10):  # a lock by antivirus or OneDrive usually lasts a moment
        try:
            raw = path.read_bytes()
            break
        except FileNotFoundError:
            return None
        except OSError as exc:
            if attempt == 9:
                raise StoreError(f"Couldn't read {path.name}; it was left as it is.") from exc
            time.sleep(0.2)
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def load(name: str, default: dict | None = None) -> dict:
    path = paths.DATA_DIR / name
    with _lock:
        data = copy.deepcopy(default or {})
        loaded = _parse(path)
        if loaded is None:
            if path.exists() and path not in _damaged:
                _damaged.add(path)
                try:
                    shutil.copy2(path, path.with_name(f"{path.stem}.damaged-{int(time.time())}{path.suffix}"))
                except OSError:
                    pass
                log(f"{name} was damaged; using its backup.", "warn")
            loaded = _parse(_backup(path))
        for key, value in (loaded or {}).items():
            if isinstance(data.get(key), dict) and not isinstance(value, dict):
                continue
            if key == "settings" and isinstance(data.get(key), dict):
                data[key].update(value)  # settings added by a newer version keep their default
            else:
                data[key] = value
        return data


def save(name: str, data: dict, compact: bool = False) -> None:
    path = paths.DATA_DIR / name
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=None if compact else 2))
            f.flush()
            os.fsync(f.fileno())
        if path.exists() and path not in _damaged:  # a damaged file never replaces the good backup
            try:
                os.replace(path, _backup(path))
            except OSError:
                pass
        os.replace(tmp, path)
        _damaged.discard(path)


def user() -> dict:
    return load(USER_FILE, DEFAULT_USER)


@contextmanager
def edit_user():
    """with store.edit_user() as u: u["x"] = 1   (saved at the end if nothing went wrong)"""
    with _lock:
        data = user()
        yield data
        save(USER_FILE, data)


def greet_new() -> None:
    """Nothing saved here yet: somebody's very first start, so the page begins with a welcome until they've seen it."""
    with _lock:
        if not any(f.exists() for name in (USER_FILE, LIBRARY_FILE) for f in (paths.DATA_DIR / name, _backup(paths.DATA_DIR / name))):
            with edit_user() as u:
                u["settings"]["welcomed"] = False


def log(msg: str, level: str = "info") -> None:
    try:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), level.upper(), msg, flush=True)
    except (OSError, ValueError, AttributeError):  # no console and no log file
        pass
