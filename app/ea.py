"""Your EA games, without signing in to EA.

GOG Galaxy's list of EA games stopped in 2019 and has another kind of number than the EA app wants. So:
  1. the EA app's own log on this PC names the games in your EA library (only read, never changed);
  2. EA's public catalogue tells each one's name, its other number, and until when it could be played.
The same log says what the EA app is installing. How Install gets to one game: see eaapp.py.
The log starts over now and then, so what was seen in it is kept in ea.json.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import requests

import names
import store

FILE = "ea.json"
CATALOGUE = "https://service-aggregation-layer.juno.ea.com/graphql"
PROGRAM = "eadesktop.exe"
AT_ONCE = 50
ASK_AGAIN = 30 * 86400  # numbers EA's catalogue didn't know
_LINE = re.compile(r"offerId=\[([\w:.-]{3,60})\] (?:slug=\[([^\]]*)\]|externalType=\[(\w*)\])")
_STATUS = re.compile(r"onGameStatusUpdated signal to SPA: (\[.*\])\s*$", re.M)
_TASKBAR = re.compile(r"progress: value=(\d+), range=\[0, 100\], paused=(\w+), visible=(\w+)")
_NOT_WHOLE = re.compile(r"\(trial\)|friend pass|\b(beta|demo|installer|cpt)\b", re.I)
_NOT_DLC = re.compile(r"\b(beta|demo|test environment|edition(?! - )|trial)\b", re.I)

_lock = threading.RLock()
_kept: dict | None = None  # {"seen": {offer: {"slug": EA's short name, "shops": where it was bought, "" is EA}}, "offers": {offer: {"content", "name", "type", "ends", "title", "asked"}}}
_log = {"changed": None, "busy": {}}  # what the log said last: busy = offer -> {"pct", "paused"}


def _known() -> dict:
    global _kept
    with _lock:
        if _kept is None:
            _kept = store.load(FILE, {"seen": {}, "offers": {}})
        return _kept


def _save() -> None:
    store.save(FILE, _known(), compact=True)


def log_file() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or "") / "Electronic Arts" / "EA Desktop" / "Logs" / "EADesktopVerbose.log"


def number(offers: list[str]) -> str:
    """The game's other number, the one the EA app wants to be asked with. "" if EA didn't say."""
    with _lock:
        known = _known()["offers"]
        return next((known[i]["content"] for i in offers if _whole_game(known.get(i))), "")


def _read_log() -> None:
    log = log_file()
    try:
        changed = (str(log), log.stat().st_mtime_ns, log.stat().st_size)
        if changed == _log["changed"]:
            return
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return  # no EA app, or it's writing just now
    with _lock:
        _log.update(changed=changed, busy=_installs_in(text))
        seen = _known()["seen"]
        before = json.dumps(seen)
        for m in _LINE.finditer(text):
            it = seen.setdefault(m[1], {"slug": "", "shops": []})
            it["slug"] = m[2] or it["slug"]
            if m[3] is not None and m[3] not in it["shops"]:
                it["shops"].append(m[3])
        if before != json.dumps(seen):
            _save()


def _installs_in(text: str) -> dict[str, dict]:
    """The games that the EA app says it's installing. The last line about a game counts."""
    now: dict[str, dict] = {}
    for m in _STATUS.finditer(text):
        try:
            for g in json.loads(m[1]):
                said = str((g.get("installInfo") or {}).get("installStatusString"))
                if (g.get("gameStatus") or {}).get("installing") or said in ("QUEUED", "PAUSED"):
                    now[str(g.get("offerId"))] = {"pct": None, "paused": said == "PAUSED"}
                else:
                    now.pop(str(g.get("offerId")), None)
        except (ValueError, AttributeError, TypeError):
            continue  # half a line, or it says it another way now
    bars = _TASKBAR.findall(text)
    if len(now) == 1 and bars and bars[-1][2] == "true":  # the bar on its taskbar button is for everything together
        next(iter(now.values())).update(pct=min(99, int(bars[-1][0])), paused=bars[-1][1] == "true")
    return now


def installing() -> dict[str, dict]:
    """Offer -> {"pct": 0 to 99 or None, "paused"}. Nothing when the EA app is closed: then its log is old news."""
    import playtime
    _read_log()
    return dict(_log["busy"]) if _log["busy"] and any(p.lower().endswith(PROGRAM) for p in playtime.running()) else {}


def progress(offers: list[str]) -> dict:
    busy = installing()
    return next((busy[i] for i in offers if i in busy), {"pct": None, "paused": False})


def ended(offer: str) -> bool:
    """Its time is over, says EA: a free weekend, a beta, or a game that was closed."""
    with _lock:
        ends = (_known()["offers"].get(offer) or {}).get("ends") or ""
    return bool(ends) and ends < time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())


def _whole_game(o: dict | None) -> bool:
    return bool(o and o["content"] and o["type"] == "FullGame" and not o["content"].endswith("_oa") and not _NOT_WHOLE.search(o["name"]))


def games() -> list[dict]:
    """The games in your EA library. Those bought at Steam or Epic are left out: they belong there."""
    busy = installing()
    with _lock:
        k = _known()
        same: dict[str, list] = {}
        for offer, it in k["seen"].items():
            o = k["offers"].get(offer)
            if _whole_game(o) and not ended(offer) and (not it["shops"] or "" in it["shops"]):
                same.setdefault(it["slug"] or o["content"], []).append((len(o["name"]), o["name"], offer, o["content"]))  # the plain and the deluxe edition
    out = []
    for offers in same.values():
        offers.sort()
        out.append({"store": "ea", "id": offers[0][2], "also": [*(o[2] for o in offers[1:]), *dict.fromkeys(o[3] for o in offers)], "name": names.clean(offers[0][1]),
                    "installed": False, "installing": any(o[2] in busy for o in offers), "last_played": 0, "folder": "", "launch": None})
    return sorted(out, key=lambda e: e["id"])


def extras(offers: list[str]) -> list[tuple[str, str]]:
    """Your DLC for the game with these numbers, as far as the log showed them: [(offer, name)]. EA gives a game and its
    DLC the same title number. Those bought at Steam or Epic belong there."""
    _read_log()
    with _lock:
        k = _known()
        titles = {(k["offers"].get(i) or {}).get("title") for i in offers} - {"", None}
        found = {names.clean(o["name"]): offer for offer, it in k["seen"].items() if (o := k["offers"].get(offer)) and o.get("title") in titles
                 and o["type"] in ("Addon", "Expansion", "None") and not _NOT_DLC.search(o["name"]) and not ended(offer) and (not it["shops"] or "" in it["shops"])}
    return sorted(((offer, name) for name, offer in found.items() if name), key=lambda x: x[1].lower())


def _ask(offers: list[str]) -> list[dict]:
    query = f"query {{ legacyOffers(offerIds: {json.dumps(offers)}, locale: \"DEFAULT\") {{ offerId: id contentId displayName displayType useEndDate primaryMasterTitleId }} }}"
    r = requests.get(CATALOGUE, params={"query": query}, timeout=20, headers={"User-Agent": "KURA game library", "Accept": "application/json"})
    r.raise_for_status()
    return [o for o in (r.json().get("data") or {}).get("legacyOffers") or [] if isinstance(o, dict)]


def learn(more: list[str]) -> bool:
    """Ask EA's catalogue about numbers it wasn't asked about before: those in the log, and more (GOG Galaxy's).
    True if there's something new."""
    now = int(time.time())
    with _lock:
        offers = _known()["offers"]
        want = [i for i in dict.fromkeys([*_known()["seen"], *more]) if i not in offers or "title" not in offers[i] or (not offers[i]["content"] and now - offers[i]["asked"] > ASK_AGAIN)]
    if not want:
        return False
    try:
        for at in range(0, len(want), AT_ONCE):
            some = want[at:at + AT_ONCE]
            found = {str(o.get("offerId")): o for o in _ask(some)}
            with _lock:
                for i in some:
                    o = found.get(i) or {}
                    offers[i] = {"content": str(o.get("contentId") or ""), "name": str(o.get("displayName") or ""), "type": str(o.get("displayType") or ""),
                                 "ends": str(o.get("useEndDate") or ""), "title": str(o.get("primaryMasterTitleId") or ""), "asked": now}
    except (requests.RequestException, ValueError, AttributeError) as exc:
        store.log(f"EA's catalogue didn't answer ({exc.__class__.__name__}); trying again at the next scan.", "warn")
    with _lock:
        _save()
    return True
