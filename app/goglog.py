"""What GOG Galaxy is installing, and how far it is, from its own log.

Galaxy installs in the background and tells nobody. Its log does say which game it started on, how big that is and
which files are done. A big file only counts once it's whole, so the percentage can stand still for a while."""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

PROGRAM = "galaxyclient.exe"
ANSWER, STARTING = 12, 45  # seconds for Galaxy to answer: when it's running, and when it still has to start

_LINE = re.compile("|".join((
    r"Adding job ProductInstall \((?P<added>\d+)\)",
    r"Job 'ProductInstall \((?P<job>\d+)\)[^']*?state: (?P<how>\w+)' state changed",
    r"Storing new ProductState for product (?P<state>\d+) => operation state: (?P<does>\w+), installation state: (?P<has>\w+)",
    r"InstallProductJob scheduled for product '(?P<place>\d+)' at location '(?P<folder>.+)'",
    r"Initializing download for product (?P<sized>\d+) .*?files to download \d+ \(uncompressed size (?P<todo>\d+)\); target file count \d+ \(uncompressed size (?P<total>\d+)\)",
    r"Marking file '(?P<file>.+)' as complete")))
_lock = threading.RLock()
_log = {"path": None, "at": 0, "head": b"", "busy": {}}


def log_file() -> Path:
    import gamescan
    return gamescan.program_data() / "GOG.com" / "Galaxy" / "logs" / "GalaxyClient.log"


def _from(path: Path, at: int, most: int = -1) -> bytes:
    try:
        with path.open("rb") as f:
            f.seek(at)
            return f.read(most)
    except OSError:
        return b""


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _head(log: Path) -> bytes:
    """Its first line has the time in it, so this tells one log from the next."""
    return _from(log, 0, 60)


def _news(log: Path, at: int, head: bytes) -> tuple[bytes, int]:
    """What was written since, and where in the log that starts: below 0 when part of it is in the log before this one.
    Galaxy starts a new log every few hours and calls the old one .log.0."""
    if _size(log) >= at and _head(log).startswith(head):
        return _from(log, at), at
    old = log.with_name(log.name + ".0")
    rest = _from(old, at if _head(old).startswith(head) else 0)
    return rest + _from(log, 0), -len(rest)


def _read() -> dict[str, dict]:
    """The games Galaxy is busy installing: number -> what the log said about it."""
    with _lock:
        log = log_file()
        if _log["path"] != log:
            _log.update(path=log, at=0, head=b"", busy={})
            _take(_from(log.with_name(log.name + ".0"), 0))
        new, start = _news(log, _log["at"], _log["head"])
        whole = new[:new.rfind(b"\n") + 1]  # the last line may still be half written
        if whole:
            _log.update(at=max(0, start + len(whole)), head=_head(log))
            _take(whole)
        return _log["busy"]


def _take(text: bytes) -> None:
    busy = _log["busy"]

    def start(gid: str) -> dict:
        return busy.setdefault(gid, {"folder": "", "todo": 0, "total": 0, "files": [], "paused": False})
    for line in text.decode("utf-8", "replace").splitlines():
        m = _LINE.search(line)
        if not m:
            continue
        if m["added"]:
            start(m["added"])
        elif m["job"]:
            how = m["how"].lower()
            if how in ("running", "scheduled") or how.startswith("paus"):
                start(m["job"])["paused"] = how.startswith("paus")
            else:
                busy.pop(m["job"], None)
        elif m["state"]:
            if m["does"] == "installing" and m["has"] == "none":
                start(m["state"])
            else:
                busy.pop(m["state"], None)
        elif m["place"]:
            start(m["place"])["folder"] = m["folder"]
        elif m["sized"] in busy:
            busy[m["sized"]].update(todo=int(m["todo"]), total=int(m["total"]), files=[], done=0)
        elif m["file"]:
            for b in busy.values():  # the log doesn't say of which game: its folder tells
                if b["total"]:
                    b["files"].append(m["file"])


def running() -> bool:
    import playtime
    return any(p.lower().endswith("\\" + PROGRAM) for p in playtime.running())


def _done(b: dict) -> int:
    """How big the finished files are together. Each is measured once."""
    later = []
    for name in b["files"]:
        size = _size(Path(b["folder"], name)) or _size(Path(b["folder"], name + ".download"))
        b["done"] = b.get("done", 0) + size
        if not size:
            later.append(name)
    b["files"] = later
    return b.get("done", 0)


def installing() -> dict[str, dict]:
    """Number -> {"pct": 0 to 99 or None, "paused"}. Nothing when Galaxy is closed: then its log is old news."""
    with _lock:
        busy = _read()
        if not busy or not running():
            return {}
        return {gid: {"pct": max(0, min(99, int(100 * (1 - (b["todo"] - _done(b)) / b["total"])))) if b["total"] and b["folder"] else None,
                      "paused": b["paused"]} for gid, b in busy.items()}


def progress(numbers: list[str]) -> dict:
    now = installing()
    return next((now[i] for i in numbers if i in now), {"pct": None, "paused": False})


def games() -> list[dict]:
    """Only what's being installed now. The other readers know the rest about these games."""
    now = installing()
    with _lock:
        return [{"store": "gog", "id": gid, "name": os.path.basename(_log["busy"].get(gid, {}).get("folder") or "") or gid, "guessed": True,
                 "installed": False, "installing": True, "last_played": 0, "folder": "", "launch": None} for gid in now]


# ------------------------------------------------------------------ did it say yes?
def log_end() -> tuple[int, bytes]:
    """Ask before Galaxy is asked anything, to read only what it says after that."""
    return _size(log_file()), _head(log_file())


def answer(gid: str, since: tuple[int, bytes], seconds: float) -> str:
    """"started", "refused", or "" when Galaxy didn't say anything about it in time."""
    yes = re.compile(rf"Adding job ProductInstall \({gid}\)|ProductState for product {gid} => operation state: installing|Failed locking product {gid}\b")
    no = re.compile(rf"Error occurred while scheduling install job\..*'{gid}'")
    until = time.time() + seconds
    while True:
        text = _news(log_file(), *since)[0].decode("utf-8", "replace")
        if yes.search(text):
            return "started"  # or it was busy with it already
        if no.search(text):
            return "refused"
        if time.time() >= until:
            return ""
        time.sleep(0.4)
