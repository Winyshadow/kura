"""What's on a launcher's window, asked through Windows the way screen readers for blind people do: questions, buttons
and the address of the page. Used to see if a store still asks you something (questions.py) and to reach the EA app's
own install question (eaapp.py)."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

_AUTOMATION = "{e22ad333-b25f-460c-83d0-0581107395c9}"
_BUTTON, _INVOKE, _VALUE, _IS_DIALOG, _TYPE = 50000, 10000, 30045, 30174, 30003
_INSIDE = 4             # everything in it, however deep
_GETOBJECT = 0x003D
_mine = threading.local()


def _ask():
    """Windows' own service for this. Every thread needs its own."""
    if not hasattr(_mine, "ask"):
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitializeEx(0)
        except OSError:
            pass  # this thread was set up already: the first import of comtypes does that
        comtypes.client.gen_dir = None  # keep what it works out in memory, not in files
        _mine.words = comtypes.client.GetModule("UIAutomationCore.dll")
        _mine.ask = comtypes.client.CreateObject(_AUTOMATION, interface=_mine.words.IUIAutomation)
    return _mine.ask


def _page(h: int) -> int:
    """The part of the window with the web page in it (these launchers are web pages inside), or 0. A page only starts
    telling what's on it once it's asked, so ask."""
    found = []

    def each(child, _):
        name = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(wintypes.HWND(child), name, 64)
        if name.value == "Chrome_RenderWidgetHostHWND" and ctypes.windll.user32.IsWindowVisible(wintypes.HWND(child)):
            found.append(child)
        return True

    ctypes.windll.user32.EnumChildWindows(wintypes.HWND(h), ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(each), 0)
    for child in found:
        ctypes.windll.user32.SendMessageTimeoutW(wintypes.HWND(child), _GETOBJECT, wintypes.WPARAM(0), wintypes.LPARAM(1), 2, 500, ctypes.byref(wintypes.DWORD()))
    return found[0] if found else 0


def _all(whole, prop: int, value) -> list:
    some = whole.FindAll(_INSIDE, _ask().CreatePropertyCondition(prop, value))
    return [some.GetElement(i) for i in range(some.Length)]


def dialog(h: int):
    """The question in the middle of this window, or None. (Epic's list of friends, at the side, also says it's a dialog.)"""
    _page(h)
    whole = _ask().ElementFromHandle(h)
    box = whole.CurrentBoundingRectangle
    x, y = (box.left + box.right) / 2, (box.top + box.bottom) / 2
    for d in _all(whole, _IS_DIALOG, True):
        at = d.CurrentBoundingRectangle
        if at.left <= x <= at.right and at.top <= y <= at.bottom:
            return d
    return None


def address(h: int) -> str:
    """The web address of the page in this window."""
    page = _page(h)
    return str(_ask().ElementFromHandle(page).GetCurrentPropertyValue(_VALUE) or "") if page else ""


def buttons(h: int, inside=None) -> list[tuple[str, object]]:
    """The buttons you could press now, with what they say: in the whole page, or only inside a question."""
    page = _page(h)
    whole = inside or (_ask().ElementFromHandle(page) if page else None)
    return [(b.CurrentName or "", b) for b in _all(whole, _TYPE, _BUTTON) if b.CurrentIsEnabled] if whole else []


def press(button) -> None:
    _ask()
    button.GetCurrentPattern(_INVOKE).QueryInterface(_mine.words.IUIAutomationInvokePattern).Invoke()
