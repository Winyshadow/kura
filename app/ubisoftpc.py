"""Is a Ubisoft game on this PC finished, or still coming in?

Ubisoft Connect tells Windows a game is installed as soon as its download begins. Until it's done, everything is in the
folder "uplay_download" inside the game's own folder, which has nothing else in it but Ubisoft's notes. One of those notes
has a mark for every piece of the game: 1 is here, 0 is still to come."""

from __future__ import annotations

import os
import time
from pathlib import Path

from names import norm

PROGRAM = "upc.exe"
LIST = "uplay_install.manifest"
WIZARD = "uplay_download"  # what Windows calls the window that asks, shows the download and then stays open
MESSAGE = "ModalViewClassName"  # its small window for "Are you sure?" and "The game was successfully uninstalled."
STILL_AFTER = 180  # seconds without a new piece: paused, or no internet


def unfinished(folder: str) -> bool:
    """When everything is here, Ubisoft moves it to its place, with its list of the game's files last. A finished game
    that's only being updated has that list already, so that one still counts as installed."""
    try:
        there = {e.name.lower() for e in os.scandir(folder)}
        if not there or LIST in there:
            return False
        return all(name.startswith("uplay_") for name in there) or any(os.scandir(Path(folder, "uplay_download")))
    except OSError:
        return False


def progress(gid: str) -> dict:
    """{"pct": 0 to 99 or None, "paused"}"""
    import gamescan
    import playtime
    folder = next((g["InstallDir"] for g in gamescan.reg_keys(gamescan.UBISOFT_INSTALLS, ("InstallDir",)) if g["key"] == gid), "")
    marks, newest = b"", 0.0
    if folder:
        for note in Path(folder, "uplay_download", gid).glob("*.state"):
            try:
                marks += note.read_bytes()
                newest = max(newest, note.stat().st_mtime)
            except OSError:  # just being written: the next look has it
                pass
    if not marks or set(marks) - {0, 1}:  # nothing yet, or Ubisoft changed how it keeps this
        return {"pct": None, "paused": False}
    pct = 100 * marks.count(1) // len(marks)
    still = pct < 100 and time.time() - newest > STILL_AFTER
    return {"pct": min(99, pct), "paused": still or not any(p.lower().endswith("\\" + PROGRAM) for p in playtime.running())}


def wizards() -> dict[int, str]:
    """The windows Ubisoft Connect opened for an install."""
    return _windows(WIZARD)


def _windows(kind: str) -> dict[int, str]:
    """Its windows of this kind, also minimised ones, with what's in their title bar."""
    import ctypes
    from ctypes import wintypes

    import window
    user32 = ctypes.windll.user32
    found: dict[int, str] = {}

    def text(ask, h: int) -> str:
        said = ctypes.create_unicode_buffer(256)
        ask(wintypes.HWND(h), said, 256)
        return said.value

    def each(h, _):
        if user32.IsWindowVisible(wintypes.HWND(h)) and text(user32.GetClassNameW, h) == kind and window.program_of(h) == PROGRAM:
            found[h] = text(user32.GetWindowTextW, h)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(each), 0)
    return found


def close_wizard(names: list[str], only_one: bool) -> int:
    """The game is there, so its window ("Download completed") can go, as if you pressed its X. Never another game's: that
    one may still be downloading. only_one: no other install is going on, so a window without a known name is this one's."""
    open_now = wizards()
    called = [norm(n) for n in names if norm(n)]
    done = [h for h, title in open_now.items() if any((" " + norm(title)).endswith(" " + n) for n in called)]
    if not done and only_one and len(open_now) == 1:
        done = list(open_now)
    for h in done:
        _close(h)
    return len(done)


def messages() -> set[int]:
    return set(_windows(MESSAGE))


def close_message(before: set[int]) -> bool:
    """The game is gone, so the small window that says so can go too, as if you pressed its X. before: what was already
    open when the uninstall was asked, which is about something else."""
    done = messages() - before
    for h in done:
        _close(h)
    return bool(done)


def _close(h: int) -> None:
    import ctypes
    from ctypes import wintypes
    ctypes.windll.user32.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)  # WM_CLOSE
