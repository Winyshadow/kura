"""K.U.R.A.'s own window: the page in a normal Windows window, using Microsoft Edge WebView2,
which is built into Windows 10 and 11. Grown out of Loot Radar's window.

Closing the window only hides it: K.U.R.A. stays in the tray, and opening it again is instant.
"""

from __future__ import annotations

import os
import threading
import time

import paths
import store

TITLE = paths.APP_NAME
CHROME, TEXT = "#0b0b0d", "#efe8dc"  # title bar: the page's top bar colour (--bg1 in style.css)
_win = None
_ready = threading.Event()
_state = {"hidden": False, "small": False, "quitting": False}
_on_show = None
_resting = threading.Lock()
# The covers are on this PC already, so the browser part doesn't have to keep many of them a second time
BROWSER = "--disk-cache-size=20000000"


def _colorref(hex_color: str) -> int:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return r | g << 8 | b << 16


def _hwnds() -> list[int]:
    """Our own top-level windows with our title (hidden ones too)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found, me = [], os.getpid()
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(h, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == me:
            buf = ctypes.create_unicode_buffer(64)
            user32.GetWindowTextW(h, buf, 64)
            if buf.value == TITLE:
                found.append(h)
        return True

    user32.EnumWindows(proc(each), 0)
    return found


def _paint_title_bar() -> None:
    """The title bar and border in the page's colour, so window and page look like one surface
    (Windows 11). Windows 10 only takes the dark title bar."""
    try:
        import ctypes
        from ctypes import wintypes
        dwm = ctypes.windll.dwmapi
        for h in _hwnds():
            for attr, value in ((20, 1), (35, _colorref(CHROME)), (34, _colorref(CHROME)), (36, _colorref(TEXT))):
                v = ctypes.c_int(value)
                dwm.DwmSetWindowAttribute(wintypes.HWND(h), attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


def _own_taskbar_button() -> None:
    """Without this the taskbar groups the window with Python and shows Python's icon."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SolitarySamurai.KURA")
    except Exception:
        pass


def active() -> bool:
    return _win is not None


def show() -> None:
    """Bring the window to the front (safe from any thread)."""
    if _win is None:
        return
    _ready.wait(10)
    if _state["hidden"]:
        _state["hidden"] = False
        _rest()
    try:
        _win.show()
        _win.restore()
    except Exception:
        pass
    _paint_title_bar()
    if _on_show:
        _on_show()


def _program_in_front() -> str:
    import ctypes
    from ctypes import wintypes
    ctypes.windll.user32.GetForegroundWindow.restype = wintypes.HWND
    return program_of(ctypes.windll.user32.GetForegroundWindow())


def program_of(h: int) -> str:
    """The file name of the program a window belongs to, in small letters."""
    import ctypes
    from ctypes import wintypes
    user32, kernel = ctypes.windll.user32, ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # only its name, no other rights
    if not handle:
        return ""
    name, length = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
    known = kernel.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, name, ctypes.byref(length))
    kernel.CloseHandle(ctypes.c_void_p(handle))
    return os.path.basename(name.value).lower() if known else ""


def take_over_from(programs: set[str]) -> bool:
    """A store's window is in front because of an Install pressed here: minimise it and come back. If anything
    else is in front, you're busy with that, so nothing happens."""
    if _win is None or _state["hidden"] or os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    if _program_in_front() not in programs:
        return False
    for _ in range(4):  # the store's question can have its main window behind it
        user32.ShowWindowAsync(wintypes.HWND(user32.GetForegroundWindow()), 6)  # minimise; Windows then shows what's behind it
        time.sleep(0.35)
        if _program_in_front() not in programs:
            break
    for h in _hwnds():
        if user32.GetForegroundWindow() != h:
            if user32.IsIconic(wintypes.HWND(h)):
                user32.ShowWindowAsync(wintypes.HWND(h), 9)
            user32.SetForegroundWindow(wintypes.HWND(h))
        time.sleep(0.1)
        if user32.GetForegroundWindow() == h:
            return True
        user32.FlashWindow(wintypes.HWND(h), True)  # Windows said no: at least the taskbar button lights up
    return False


def close() -> None:
    """Close it for real (Quit in the tray menu)."""
    _state["quitting"] = True
    try:
        if _win is not None:
            _win.destroy()
    except Exception:
        pass


def _rest() -> None:
    """Out of sight, so out of the way of your game. Minimised: the page stops asking for news and gives memory back. In
    the tray: it's put to sleep altogether. Shown again, it catches up."""
    with _resting:
        away = _state["hidden"] or _state["small"]
        if not away:
            _browser(asleep=False, low=False)  # first, because a sleeping page doesn't hear anything
        _tell_page()
        if away:
            _browser(asleep=_state["hidden"], low=True)


def _tell_page() -> None:
    away, asleep = ("true" if on else "false" for on in (_state["hidden"] or _state["small"], _state["hidden"]))
    try:
        _win.evaluate_js(f"window.kuraHidden && window.kuraHidden({away}, {asleep})")
    except Exception:
        pass


def _on_its_thread(do) -> None:
    from System import Action
    _win.native.Invoke(Action(do))


def _page_visible(on: bool) -> None:
    try:
        _win.native.browser.webview.Visible = on
    except Exception:  # another kind of window than WebView2's
        pass


def _browser(asleep: bool, low: bool) -> None:
    """WebView2's own ways to use less. An older one may not have them: then it just stays awake."""
    try:
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Level

        def go():
            try:
                core = _win.native.browser.webview.CoreWebView2
                if core.IsSuspended and not asleep:
                    core.Resume()
                _page_visible(not asleep)
                core.MemoryUsageTargetLevel = Level.Low if low else Level.Normal
                if asleep:
                    core.TrySuspendAsync()
            except Exception as exc:
                store.log(f"The window couldn't {'rest' if low else 'wake up'}: {exc.__class__.__name__}: {exc}", "warn")
        _on_its_thread(go)
    except Exception:  # it's closing, or there's no WebView2
        pass


def run(url: str, on_first_close=None, on_show=None) -> None:
    """Open the window and run it until K.U.R.A. quits. Must be called on the main thread. Raises
    if the window can't be made (no WebView2), so the caller can use the browser instead."""
    global _win, _on_show
    import webview
    _own_taskbar_button()
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", BROWSER)
    _on_show = on_show
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    told = {"done": False}

    def closing():
        if _state["quitting"]:
            return True
        _state["hidden"] = True
        threading.Thread(target=to_tray, daemon=True).start()
        if on_first_close and not told["done"]:
            told["done"] = True
            on_first_close()
        return False  # stay in the tray

    def to_tray():
        told = threading.Thread(target=_tell_page, daemon=True)  # it puts the library away first
        told.start()
        told.join(0.4)  # a page that's too busy to answer never keeps the window open
        if not _state["hidden"]:
            return  # opened again already
        try:
            _on_its_thread(lambda: _page_visible(False))  # before the window, else Windows thinks it's still on screen and won't let it sleep
        except Exception:
            pass
        try:
            _win.hide()
        except Exception:
            pass
        _rest()

    def small(is_small):
        if _state["small"] != is_small:
            _state["small"] = is_small
            threading.Thread(target=_rest, daemon=True).start()

    def ready():
        _paint_title_bar()
        _ready.set()

    _win = webview.create_window(TITLE, url, width=1380, height=900, min_size=(420, 560),
                                 background_color="#070708")
    _win.events.closing += closing
    _win.events.shown += ready
    _win.events.loaded += ready
    _win.events.minimized += lambda: small(True)
    _win.events.restored += lambda: small(False)
    _win.events.maximized += lambda: small(False)
    try:
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(paths.DATA_DIR / "webview"),
                      icon=str(paths.BRAND_DIR / "icons" / "windows" / "kura.ico"))
    except Exception:
        _win = None
        raise
