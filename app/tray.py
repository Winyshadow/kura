"""K.U.R.A.'s icon in the Windows system tray (next to the clock): the roof-and-door symbol.

Double-click opens the library; right-click for the rest. Grown out of Loot Radar's tray."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import paths

SIZES = (16, 20, 24, 32, 48)  # each picture was made to stay sharp at its own size
SHOW_AGAIN = 30                # seconds
_icon = None


def available() -> bool:
    try:
        import pystray  # noqa: F401
        return True
    except Exception:
        return False


def stop() -> None:
    """Take the icon away before the program ends, so no ghost icon is left behind."""
    global _icon
    if _icon is not None:
        try:
            _icon.stop()
        except Exception:
            pass
        _icon = None


def notify(text: str) -> None:
    try:
        if _icon is not None:
            _icon.notify(text[:255], paths.APP_NAME)
    except Exception:
        pass


def _wanted_size() -> int:
    """Windows' small-icon size at the taskbar's display scaling: 16 at 100%, 24 at 150%, ..."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.FindWindowW.argtypes, user32.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        dpi = user32.GetDpiForWindow(user32.FindWindowW("Shell_TrayWnd", None)) or 96
        return user32.GetSystemMetricsForDpi(49, dpi) or 16  # 49 = SM_CXSMICON
    except Exception:
        return 16


def picture(size: int) -> Path:
    """The picture for a size: that exact one, else the next bigger one."""
    best = next((s for s in SIZES if s >= size), SIZES[-1])
    return paths.BRAND_DIR / "icons" / "tray" / f"tray-{best}.png"


def _icon_class():
    """pystray's icon, but drawn at the tray's exact size. pystray itself always makes a 32-pixel
    icon that Windows then shrinks, which blurs it."""
    import pystray
    if os.name != "nt":
        return pystray.Icon
    import ctypes
    from ctypes import wintypes
    make = ctypes.WinDLL("user32").CreateIconFromResourceEx
    make.argtypes = [ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    make.restype = wintypes.HICON

    class SharpIcon(pystray.Icon):
        def _assert_icon_handle(self):
            if self._icon_handle:
                return
            size = _wanted_size()
            try:
                data = picture(size).read_bytes()
                self._icon_handle = make(data, len(data), True, 0x00030000, size, size, 0)
            except OSError:
                pass
            if not self._icon_handle:
                super()._assert_icon_handle()

    return SharpIcon


def _keep_showing(icon) -> None:
    """Windows can lose an icon, for example when the screen changes while it's busy, and pystray doesn't notice.
    Without it there's no way to quit. So it's offered again now and then; Windows ignores that when it's still there."""
    while True:
        time.sleep(SHOW_AGAIN)
        if _icon is not icon:
            return  # quitting
        try:
            if icon.visible:
                icon._show()
        except Exception:
            pass


def run(on_open, on_rescan, on_quit) -> None:
    """Show the icon. Blocks until K.U.R.A. quits, so it gets a thread of its own."""
    global _icon
    import pystray
    from PIL import Image

    def later(fn):
        return lambda icon=None, item=None: threading.Thread(target=fn, daemon=True).start()

    def show_log():
        try:
            os.startfile(str(paths.LOG_PATH))
        except (OSError, AttributeError):
            pass

    _icon = _icon_class()("KURA", Image.open(picture(32)), paths.APP_NAME, pystray.Menu(
        pystray.MenuItem("Open K.U.R.A.", later(on_open), default=True),
        pystray.MenuItem("Rescan games", later(on_rescan)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Show log", later(show_log)),
        pystray.MenuItem("Quit K.U.R.A.", later(on_quit)),
    ))
    threading.Thread(target=_keep_showing, args=(_icon,), name="tray-icon", daemon=True).start()
    _icon.run()
