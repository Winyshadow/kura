"""To the EA app's own install question for one game.

The EA app has no link for that. But asked to start a game that isn't installed, it offers a button to the game's page,
and that page has a Download button. K.U.R.A. presses those two, and nothing else: only for the game you chose, and it
stops at EA's question, where you choose the folder. Anything unexpected: it stops, and you see where it got."""

from __future__ import annotations

import re
import time
from pathlib import Path

import ea
import questions
import screen
import store

DOWNLOAD = "download"     # in another language K.U.R.A. leaves this last button to you
STARTING, SHORT = 90, 15  # the EA app may still have to start, and sign you in
_REFUSED = re.compile(r"GamePreLaunchError: \[(\w+)\] for IDs=\[.*?contentIds=\[([^\]]*)\], slug=\[([^\]]*)\]")


def log_end() -> int:
    """Ask before the EA app is asked anything, to read only what it says after that."""
    try:
        return ea.log_file().stat().st_size
    except OSError:
        return 0


def _answer(content: str, since: int) -> tuple[str, str] | None:
    """Why the EA app didn't start the game, and the game's name in its addresses."""
    log: Path = ea.log_file()
    try:
        with log.open("rb") as f:
            f.seek(since if log.stat().st_size >= since else 0)  # it starts its log over now and then
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    said = [m for m in _REFUSED.finditer(text) if m[2] == content]
    return (said[-1][1], said[-1][3]) if said else None


def _wait(seconds: float, look):
    until = time.time() + seconds
    while time.time() < until:
        try:
            found = look()
        except Exception:  # the page is just changing
            found = None
        if found:
            return found
        time.sleep(0.3)
    return None


def _window() -> int:
    there = questions._windows({ea.PROGRAM})
    return max(there, key=there.get) if there else 0


def _to_its_page():
    h = _window()
    asks = screen.dialog(h) if h else None
    choices = screen.buttons(h, asks) if asks else []
    return choices[0][1] if len(choices) == 2 else None  # "Get the game" and "Close", in any language


def _download(slug: str):
    h = _window()
    if not h or screen.dialog(h) or screen.address(h).split("?")[0].rstrip("/").rsplit("/games/", 1)[-1] != slug:
        return None
    it = [b for says, b in screen.buttons(h) if says.strip().lower() == DOWNLOAD]
    return it[0] if len(it) == 1 else None


def to_the_question(content: str, since: int) -> bool:
    """True when the EA app asks where to install the game."""
    got = "the EA app's answer"
    said = _wait(STARTING, lambda: _answer(content, since))
    if said and said[0] == "GameNotInstalled" and said[1]:
        got = "the button to the game's page"
        button = _wait(SHORT, _to_its_page)
        if button:
            screen.press(button)
            got = "the Download button"
            button = _wait(SHORT, lambda: _download(said[1]))
            if button:
                screen.press(button)
                got = "EA's question"
                if _wait(SHORT, lambda: screen.dialog(_window())):
                    return True
    store.log(f"The EA app: didn't get {got} ({said[0] if said else 'it said nothing'}).", "warn")
    return False
