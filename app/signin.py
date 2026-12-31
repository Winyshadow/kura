"""The window where you sign in to a store, on the store's own page.

It's a small program of its own (kura.py --sign-in ubisoft), so nothing you do in it stays behind: its
browser is private and forgotten when it closes. K.U.R.A. doesn't read what you type. When the store says
you're signed in, the sign-in codes go straight to K.U.R.A., never into a file or the log.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import paths

KEEP = ("ticket", "sessionId", "rememberMeTicket", "userId", "nameOnPlatform")  # everything else the page has is left alone
WAIT = 20 * 60  # seconds, then the window closes by itself
UBISOFT_APP = "f68a4bb5-608a-4ff2-8123-be8ef797e0a6"  # Ubisoft Connect's own number: small apps can't get one
PAGES = {"ubisoft": {
    "title": "Sign in to Ubisoft for K.U.R.A.", "host": "connect.ubisoft.com", "kept": ("PRODloginData", "PRODrememberMe"),
    # without genomeId the page turns into "create an account"
    "url": f"https://connect.ubisoft.com/login?appId={UBISOFT_APP}&genomeId=954e66a0-be1b-4aa0-9690-fb75201e4e9e&lang=en-US&nextUrl="
           + quote("https://connect.ubisoft.com/", safe="")}}

_open: subprocess.Popen | None = None
_lock = threading.Lock()


def busy() -> bool:
    return _open is not None


def ask(which: str) -> dict:
    """Open the window and wait. What the store gave, or {} when the window was closed without signing in."""
    global _open
    frozen = getattr(sys, "frozen", False)
    command = [sys.executable, *([] if frozen else [str(Path(__file__).with_name("kura.py"))]), "--sign-in", which]
    with _lock:
        if _open is not None or paths.DRY_RUN:
            return {}
        _open = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        said = _open.communicate(timeout=WAIT + 60)[0]
        return json.loads(said.decode("utf-8") or "{}")
    except subprocess.TimeoutExpired:
        _open.kill()
        return {}
    except ValueError:
        return {}
    finally:
        _open = None


def main(which: str) -> int:
    """The window itself, in its own program."""
    import webview
    page, found = PAGES[which], {}

    def watch(win):
        end = time.time() + WAIT
        while time.time() < end:
            time.sleep(1)
            if not webview.windows:
                return
            try:
                at = urlsplit(win.get_current_url() or "")
                if at.scheme == "https" and at.hostname == page["host"]:  # only ever on the store's own page
                    data = {}
                    for name in page["kept"]:
                        data.update({k: v for k, v in (json.loads(win.evaluate_js(f"window.localStorage.getItem('{name}')") or "{}") or {}).items() if k in KEEP and v})
                    if data.get("ticket") and data.get("sessionId"):
                        if found or data.get("rememberMeTicket"):
                            found.update(data)
                            break
                        found.update(data)  # one more look: the code to stay signed in can come a moment later
            except Exception:  # the page is just loading
                continue
        try:
            win.destroy()
        except Exception:
            pass

    win = webview.create_window(page["title"], page["url"], width=520, height=820, background_color="#f2f2f2")
    webview.start(watch, win, gui="edgechromium", private_mode=True, icon=str(paths.BRAND_DIR / "icons" / "windows" / "kura.ico"))
    if found:
        sys.stdout.buffer.write(json.dumps(found).encode("utf-8"))
        sys.stdout.buffer.flush()
    return 0
