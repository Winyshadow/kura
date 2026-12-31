"""Times how long you play, for stores that don't say.

While K.U.R.A. runs (the tray is enough), it looks every few seconds which programs are running. A
program inside an installed game's folder means you're playing that game, however you started it. Only
the programs' locations are looked at, nothing inside them.
"""

from __future__ import annotations

import ctypes
import os
import re
import threading
import time

import library
import store

FILE = "playtime.json"  # copy id -> [seconds, when last]: can't be made again
LOOK_EVERY = 10
SAVE_EVERY = 60
_NOT_THE_GAME = re.compile(r"crash|report|unins|setup|redist|helper|updater|service|installer|dxweb|vcredist|launcherpatcher", re.I)
_lock = threading.RLock()
_times: dict[str, list[int]] | None = None
_playing: dict[str, float] = {}     # copy id -> when it was last seen running


def _load() -> dict[str, list[int]]:
    global _times
    with _lock:
        if _times is None:
            _times = {k: v for k, v in store.load(FILE).items() if isinstance(v, list) and len(v) == 2}
        return _times


def times() -> dict[str, list[int]]:
    with _lock:
        return {k: list(v) for k, v in _load().items()}


def playing() -> set[str]:
    with _lock:
        return set(_playing)


# ------------------------------------------------------------------ which programs are running
def running() -> list[str]:
    """The full path of every program that Windows lets us see."""
    if os.name != "nt":
        return []
    kernel, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    kernel.OpenProcess.restype = ctypes.c_void_p
    ids, size = (ctypes.c_uint32 * 8192)(), ctypes.c_uint32()
    if not psapi.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(size)):
        return []
    out, name = [], ctypes.create_unicode_buffer(1024)
    for pid in ids[:size.value // 4]:
        handle = kernel.OpenProcess(0x1000, False, pid)  # only its name, no other rights
        if not handle:
            continue
        length = ctypes.c_uint32(len(name))
        if kernel.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, name, ctypes.byref(length)):
            out.append(name.value)
        kernel.CloseHandle(ctypes.c_void_p(handle))
    return out


def games_among(programs: list[str]) -> set[str]:
    """The installed copies these programs belong to."""
    folders = [(library._folder(c["folder"]) + os.sep, c["id"]) for g in library.games() for c in g["copies"]
               if c["installed"] and len(c["folder"]) > 3]
    found = set()
    for p in programs:
        if _NOT_THE_GAME.search(os.path.basename(p)):
            continue
        p = os.path.normcase(p)
        found.update(i for f, i in folders if p.startswith(f))
    return found


# ------------------------------------------------------------------ keeping time
def look(now: float, passed: float, programs: list[str]) -> set[str]:
    """One look; returns the games that stopped since the last one. passed: seconds since then."""
    here = games_among(programs)
    with _lock:
        t = _load()
        for i in here & _playing.keys():  # it ran the whole time in between
            t.setdefault(i, [0, 0])
            t[i][0] += int(passed)
        for i in here:
            t.setdefault(i, [0, 0])[1] = int(now)
        stopped = set(_playing) - here
        changed = stopped or here - _playing.keys()
        _playing.clear()
        _playing.update({i: now for i in here})
    if changed:
        library.touch()
    return stopped


def _run() -> None:
    import achievements
    last, saved = time.time(), 0.0
    while True:
        time.sleep(LOOK_EVERY)
        now = time.time()
        passed, last = now - last, now
        try:
            # A long gap means the PC slept: that wasn't playing
            stopped = look(now, passed if passed < 5 * LOOK_EVERY else 0, running())
            if stopped or (_playing and now - saved > SAVE_EVERY):
                saved = now
                save()
            for i in stopped:
                copy = library.find_copy(i)
                if copy:
                    store.log(f"Stopped playing {copy['name']}.")
                    achievements.ask_again(copy, wait=20)  # the store needs a moment to hear about them
        except Exception as exc:
            store.log(f"Playtime: {exc.__class__.__name__}: {exc}", "error")
            time.sleep(60)


def save() -> None:
    with _lock:
        store.save(FILE, _load(), compact=True)


def start() -> None:
    threading.Thread(target=_run, name="playtime", daemon=True).start()
