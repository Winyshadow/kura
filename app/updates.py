"""Is there a newer K.U.R.A.? Grown out of Loot Radar's updates.py.

Once a day, while the page is on screen, K.U.R.A. looks at its newest release on GitHub. One counts
only when KURASetup.exe is attached to it. The installed K.U.R.A. can then update itself, when you
press the button: it downloads that setup, starts it silently and quits; the setup replaces the
program and opens the new one. The copy with START.bat only says that a new version is out."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import requests

import paths
import store

REPO = "Winyshadow/kura"
ASK = os.environ.get("KURA_RELEASE_API")  # tests: a made-up GitHub
API = ASK or f"https://api.github.com/repos/{REPO}/releases/latest"
FILES = "http://127.0.0.1:" if ASK else f"https://github.com/{REPO}/releases/download/"
PAGE = f"https://github.com/{REPO}/releases/latest"
SETUP = "KURASetup.exe"
KEPT = "updates.json"  # {"checked": when, "latest": version, "page", "url", "size", "sha256"}
EVERY = 86400
AGAIN_AFTER_ERROR = 3600
AGENT = {"User-Agent": "KURA game library", "Accept": "application/vnd.github+json"}

_lock = threading.Lock()
_asking = threading.Lock()
_now = {"error": "", "failed": 0.0, "job": "", "note": ""}  # job: "", "working", "failed"


class UpdateError(Exception):
    """Said to the owner as it is."""


def _order(version: str) -> tuple:
    """0.9.0-part4.1 comes before 0.9.0, and 0.10.0 after 0.9.0."""
    main, _, test = str(version).strip().lstrip("vV").partition("-")
    numbers = [int(n) for n in re.findall(r"\d+", main)][:3]
    return (*numbers, *[0] * (3 - len(numbers)), not test, *[int(n) for n in re.findall(r"\d+", test)])


def newer(a: str, b: str) -> bool:
    return bool(re.match(r"[vV]?\d", str(a))) and _order(a) > _order(b)


# ------------------------------------------------------------------ looking
def _newest() -> dict:
    r = requests.get(API, timeout=20, headers=AGENT)
    if r.status_code == 404:  # nothing published
        return {}
    r.raise_for_status()
    data = r.json()
    version = str(data.get("tag_name") or "").lstrip("vV")
    file = next((a for a in data.get("assets") or [] if a.get("name") == SETUP), None)
    if not file or not re.fullmatch(r"\d[0-9A-Za-z.\-]{0,40}", version):
        return {}
    url, digest = str(file.get("browser_download_url") or ""), str(file.get("digest") or "")
    page = str(data.get("html_url") or "")
    return {"latest": version, "url": url if url.startswith(FILES) else "", "size": int(file.get("size") or 0),
            "page": page if page.startswith(f"https://github.com/{REPO}/") else PAGE,
            "sha256": digest.removeprefix("sha256:") if digest.startswith("sha256:") else ""}


def look() -> None:
    if not _asking.acquire(blocking=False):
        return
    try:
        store.save(KEPT, {**_newest(), "checked": int(time.time())})
        _now["error"] = ""
    except (requests.RequestException, ValueError, AttributeError, TypeError) as exc:
        _now.update(error="Couldn't look for a new version. Is the internet working?", failed=time.time())
        store.log(f"Looking for updates: {exc.__class__.__name__}", "warn")
    finally:
        _asking.release()


def keep_up() -> None:
    """Called while the page is on screen: looks in the background when it's time."""
    if paths.DRY_RUN and not ASK:
        return
    now = time.time()
    if now - _now["failed"] > AGAIN_AFTER_ERROR and now - store.load(KEPT).get("checked", 0) > EVERY and not _asking.locked():
        threading.Thread(target=look, name="updates", daemon=True).start()


def view() -> dict:
    kept = store.load(KEPT)
    latest = str(kept.get("latest") or "")
    return {"latest": latest, "available": newer(latest, paths.version()), "page": kept.get("page") or PAGE, "checked": int(kept.get("checked") or 0),
            "installed": paths.INSTALLED, "error": _now["error"], "job": _now["job"], "note": _now["note"]}


# ------------------------------------------------------------------ updating (only the installed one)
def _download(new: dict) -> Path:
    if not new.get("url"):
        raise UpdateError("The newest release doesn't have the setup yet. Try again in a little while.")
    to = Path(tempfile.gettempdir()) / f"KURASetup-{new['latest']}.exe"
    part, check, done = to.with_suffix(".part"), hashlib.sha256(), 0
    try:
        with requests.get(new["url"], stream=True, timeout=60, headers={"User-Agent": AGENT["User-Agent"]}) as r, part.open("wb") as f:
            r.raise_for_status()
            for piece in r.iter_content(1 << 16):
                f.write(piece)
                check.update(piece)
                done += len(piece)
                if new.get("size"):
                    _now["note"] = f"Downloading K.U.R.A. {new['latest']}: {min(100, done * 100 // new['size'])}%"
        with part.open("rb") as f:
            program = f.read(2) == b"MZ"
        if not program or done != new.get("size") or (new.get("sha256") and check.hexdigest() != new["sha256"]):
            raise UpdateError("The download isn't complete or isn't K.U.R.A.'s setup, so nothing was changed. Try again.")
        os.replace(part, to)
    except requests.RequestException as exc:
        raise UpdateError("The download stopped. Check your internet connection and try again.") from exc
    finally:
        part.unlink(missing_ok=True)
    return to


def _run(setup: Path) -> None:
    """Start the setup so that it goes on when K.U.R.A. quits."""
    command = [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LAUNCH=1"]
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, close_fds=True)
    except OSError:  # not allowed to leave the group of programs it's in
        subprocess.Popen(command, creationflags=flags, close_fds=True)


def update(then_quit) -> None:
    """You pressed "Update K.U.R.A."."""
    if not paths.INSTALLED:
        raise UpdateError("Only the installed K.U.R.A. updates itself. Get the new version from its page.")
    with _lock:
        if _now["job"] == "working":
            return
        _now.update(job="working", note="Downloading the new version…")
    threading.Thread(target=_update, args=(then_quit,), name="update", daemon=True).start()


def _update(then_quit) -> None:
    try:
        new = _newest()
        if not newer(new.get("latest", ""), paths.version()):
            raise UpdateError("There's no newer version any more.")
        setup = _download(new)
        _now["note"] = f"Installing K.U.R.A. {new['latest']}. It closes now and opens again by itself."
        store.log(f"Updating from {paths.version()} to {new['latest']}.")
        time.sleep(2)  # so the page can say it
        _run(setup)
        then_quit()
    except (UpdateError, requests.RequestException, OSError, ValueError, AttributeError, TypeError) as exc:
        _now.update(job="failed", note=str(exc) if isinstance(exc, UpdateError) else "The update didn't work, so nothing was changed. Try again later.")
        store.log(f"The update failed: {exc.__class__.__name__}: {exc}", "error")


def tidy_up() -> None:
    """Remove setups that earlier updates downloaded. The one that just ran may still be busy: next time."""
    for f in Path(tempfile.gettempdir()).glob("KURASetup-*"):
        if f.suffix.lower() in (".exe", ".part"):
            try:
                f.unlink()
            except OSError:
                pass
