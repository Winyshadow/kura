"""Puts the big window of GOG Galaxy or Ubisoft Connect away, once your game is there and when you stop playing.

Galaxy opens its big window for every game it starts and leaves it open, so you'd find it behind the game, or in front
of K.U.R.A. when you stop playing. K.U.R.A. only minimises it, and only when the game has a window of its own: until
then Galaxy may still have something to ask you, like which savegame to keep.

Ubisoft Connect brings its big window up when you stop playing, also when it was in the tray. Its small windows stay:
those are questions, or show that it's still busy."""

from __future__ import annotations

import os
import threading
import time

import library
import playtime
import questions
import store
import ubisoftpc

GALAXY = "galaxyclient.exe"
WAIT, NO_WINDOW = 300, 25  # seconds: for the game to start (Ubisoft first installs things like DirectX); and for a game whose window Windows doesn't show us
AFTER = 5                  # Galaxy's window can also come up just after the game
STILL_THERE = 2            # seconds between looks if you're still playing
AT_THE_END = 12            # this long after the game Ubisoft Connect's window can come up


def after_start(copy: dict) -> None:
    if os.path.basename((copy["launch"] or {}).get("exe") or "").lower() == GALAXY and len(copy["folder"]) > 3:
        threading.Thread(target=_put_away, args=(copy,), name="aside", daemon=True).start()
    elif copy["store"] == "ubisoft" and len(copy["folder"]) > 3:
        threading.Thread(target=_put_ubisoft_away, args=(copy,), name="aside", daemon=True).start()


def _programs(folder: str) -> set[str]:
    """The game's own programs that are running now."""
    inside = library._folder(folder) + os.sep
    return {os.path.basename(p).lower() for p in playtime.running()
            if os.path.normcase(p).startswith(inside) and not playtime._NOT_THE_GAME.search(os.path.basename(p))}


def _game_is_there(folder: str) -> bool:
    until, since = time.time() + WAIT, 0.0
    while time.time() < until:
        programs = _programs(folder)
        if programs:
            since = since or time.time()
            if questions._windows(programs) or time.time() - since > NO_WINDOW:
                return True
        else:
            since = 0.0
        time.sleep(1)
    return False


def _put_away(copy: dict) -> None:
    try:
        if not _game_is_there(copy["folder"]):
            return
        done: set[int] = set()  # each window once: if you open Galaxy again yourself, it stays
        for _ in range(AFTER):
            for h in questions._windows({GALAXY}).keys() - done:
                _minimise(h)
                done.add(h)
            time.sleep(1)
        if done:
            store.log(f"GOG Galaxy's window was minimised, now {copy['name']} runs.")
    except Exception as exc:
        store.log(f"GOG Galaxy's window: {exc.__class__.__name__}: {exc}", "error")


def _put_ubisoft_away(copy: dict) -> None:
    try:
        if not _game_is_there(copy["folder"]):
            return
        _minimise_ubisoft(AFTER)
        _until_you_stop(copy["folder"])
        if _minimise_ubisoft(AT_THE_END):
            store.log(f"Ubisoft Connect's window was minimised after {copy['name']}.")
    except Exception as exc:
        store.log(f"Ubisoft Connect's window: {exc.__class__.__name__}: {exc}", "error")


def _minimise_ubisoft(seconds: int) -> bool:
    for _ in range(seconds):
        big = [h for h, size in questions._windows({ubisoftpc.PROGRAM}).items() if size >= questions.SMALL]
        for h in big:
            _minimise(h)
        if big:
            return True  # once: if you open it again yourself, it stays
        time.sleep(1)
    return False


def _until_you_stop(folder: str) -> None:
    """As long as the game's window exists there's no need to look any further, so this costs your game nothing."""
    windows: set[int] = set()
    gone = 0
    while gone < 2:  # a game can close one program to start the next
        if not any(_exists(h) for h in windows):
            programs = _programs(folder)
            windows = set(questions._windows(programs)) if programs else set()
            gone = 0 if programs else gone + 1
        time.sleep(STILL_THERE)


def _exists(h: int) -> bool:
    import ctypes
    from ctypes import wintypes
    return bool(ctypes.windll.user32.IsWindow(wintypes.HWND(h)))


def _minimise(h: int) -> None:
    """In front: Windows then gives the front to what's behind it, the game. Not in front: nothing else changes."""
    import ctypes
    from ctypes import wintypes
    ctypes.windll.user32.ShowWindowAsync(wintypes.HWND(h), 6 if questions._in_front() == h else 7)
