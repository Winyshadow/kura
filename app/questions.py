"""Is a store still asking you its install question? So K.U.R.A. can come back once you've answered, also with Cancel.

Steam and Ubisoft ask in a small window of their own. The others ask inside their big window, where Windows only tells
programs like screen readers that there is a dialog. K.U.R.A. asks for nothing more than that: not what it says."""

from __future__ import annotations

import os

PROGRAMS = {"steam": {"steam.exe", "steamwebhelper.exe"}, "epic": {"epicgameslauncher.exe"}, "ea": {"eadesktop.exe"},
            "ubisoft": {"upc.exe", "ubisoftconnect.exe", "uplaywebcore.exe"}, "xbox": {"xboxpcapp.exe"}}
INSIDE = {"epic", "ea", "xbox"}  # these ask inside their big window; Steam and Ubisoft in a small one
SMALL = 700_000                  # Steam's is 540 x 480, Ubisoft's 714 x 454; a store's main window is much bigger


def _windows(programs: set[str]) -> dict[int, int]:
    """The windows of these programs that you can see now, with their size."""
    import ctypes
    from ctypes import wintypes

    import window
    user32 = ctypes.windll.user32
    found: dict[int, int] = {}

    def each(h, _):
        box = wintypes.RECT()
        if user32.IsWindowVisible(wintypes.HWND(h)) and not user32.IsIconic(wintypes.HWND(h)):
            user32.GetWindowRect(wintypes.HWND(h), ctypes.byref(box))
            size = (box.right - box.left) * (box.bottom - box.top)
            if size > 10_000 and window.program_of(h) in programs:  # smaller ones only do something behind the scenes
                found[h] = size
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(each), 0)
    return found


def _in_front() -> int:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow() or 0


def _dialog_in(h: int) -> bool:
    import screen
    return screen.dialog(h) is not None


class Question:
    """Make it before the store is asked, so windows that were already there don't count."""

    def __init__(self, store: str):
        self.programs, self.inside, self.biggest = PROGRAMS[store], store in INSIDE, 0
        self.before = set(_windows(self.programs)) if os.name == "nt" else set()

    def open(self) -> bool | None:
        """None: can't be seen now, because you're looking at something else."""
        now = _windows(self.programs)
        self.biggest = max(self.biggest, *now.values(), 0)
        if any(h not in self.before and size < max(self.biggest * 0.6, SMALL) for h, size in now.items()):
            return True
        if not self.inside:
            return False
        front = _in_front()
        if front not in now:
            return None
        try:
            return _dialog_in(front)
        except Exception:  # the window closed just now, or Windows can't tell
            return None


class Answered:
    """Turns what Question says over time into one moment: now you've answered."""
    SURE_AFTER, LOST_AFTER = 1.2, 3  # a store can close one window to show the next; and you may have gone elsewhere

    def __init__(self):
        self.seen, self.gone, self.away = False, 0.0, 0.0

    def tell(self, is_open: bool | None, now: float) -> bool:
        if is_open is None:
            self.away = self.away or now
            if now - self.away > self.LOST_AFTER:
                self.seen = False  # you left by yourself: opening the store again later is no answer
            return False
        self.away = 0.0
        if is_open:
            self.seen, self.gone = True, 0.0
            return False
        if not self.seen:
            return False
        self.gone = self.gone or now
        if now - self.gone < self.SURE_AFTER:
            return False
        self.seen, self.gone = False, 0.0
        return True
