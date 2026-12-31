"""Which games are in PC Game Pass now, from Microsoft's public list. Only asked when you say in Settings that you have it."""

from __future__ import annotations

import threading
import time

import requests

import store
import xboxstore

FILE = "gamepass.json"
LIST = "https://catalog.gamepass.com/sigls/v2"
ALL_PC_GAMES = "fdd9e2a7-0fee-49f6-ad69-4354098401ff"
KEEP, AT_ONCE = 3 * 86400, 20

_lock = threading.Lock()
_kept: dict | None = None


def _known() -> dict:
    global _kept
    with _lock:
        if _kept is None:
            _kept = store.load(FILE, {"asked": 0, "games": []})
        return _kept


def games() -> set[str]:
    """Xbox' own numbers of the games in it, which is what GOG Galaxy calls them too."""
    return set(_known()["games"])


def _get(url: str, params: dict):
    r = requests.get(url, params={"market": "US", **params}, timeout=30, headers={"User-Agent": "KURA game library"})
    r.raise_for_status()
    return r.json()


def learn() -> bool:
    """Fetch the list again if it's old. True if it changed."""
    global _kept
    if time.time() - _known()["asked"] < KEEP:
        return False
    try:
        products = [x["id"] for x in _get(LIST, {"id": ALL_PC_GAMES, "language": "en-us"}) if isinstance(x, dict) and x.get("id")]
        found = set()
        for at in range(0, len(products), AT_ONCE):
            answer = _get(xboxstore.LIST.replace("/lookup", ""), {"bigIds": ",".join(products[at:at + AT_ONCE]), "languages": "en-US", "fieldsTemplate": "Details"})
            found |= {str(a["Value"]) for p in answer.get("Products") or [] for a in p.get("AlternateIds") or [] if a.get("IdType") == "XboxTitleId"}
    except (requests.RequestException, ValueError, KeyError, AttributeError, TypeError) as exc:
        store.log(f"Microsoft's Game Pass list didn't answer ({exc.__class__.__name__}); trying again at the next scan.", "warn")
        return False
    if not found:
        return False
    changed = found != games()
    with _lock:
        _kept = {"asked": int(time.time()), "games": sorted(found)}
    store.save(FILE, _kept, compact=True)
    store.log(f"Game Pass: {len(found)} games in Microsoft's list.")
    return changed
