"""Patch notes and news from a game's makers, from Steam's public news list. No key or account needed.

Asked when you open a game's page, for games with a copy on Steam.
"""

from __future__ import annotations

import html
import re
import threading
import time
from urllib.parse import urlsplit

import covers
import store

FRESH, FRESH_AFTER_PROBLEM = 1800, 60
MANY, LONG = 30, 400
PATCH = re.compile(r"\bpatch(es|ed)?\b|\bhotfix|\bbug ?fix|\bchange ?log|\brelease notes|\bbalance update|\bupdate v?\d", re.I)
HOSTS = ("steampowered.com", "steamcommunity.com", "steamstore-a.akamaihd.net")
_lock = threading.RLock()
_kept: dict[str, tuple[float, list[dict], bool]] = {}  # Steam's number -> (when, news, did it work)
_asking: set[str] = set()


def _plain(text: str) -> str:
    """Steam's posts come with BBCode, sometimes HTML. Only the words stay."""
    text = re.sub(r"\[img\b[^\]]*\][^\[]*\[/img\]", " ", str(text or ""), flags=re.I)
    text = re.sub(r"\[/?(b|i|u|url|strike|color)\b[^\]]*\]|</?(b|i|u|a|em|strong)\b[^>]*>", "", text, flags=re.I)  # inside a line
    text = re.sub(r"\[/?[a-z*][^\]\n]{0,300}\]|<[^>]{1,300}>", " ", text, flags=re.I)                    # paragraphs, lists
    text = re.sub(r"\{STEAM_\w+\}\S*", " ", text)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return re.sub(r" ([.,;:!?])(?=\s|$)", r"\1", text)


def _is_patch(item: dict) -> bool:
    """Not every maker uses Steam's "patch notes" label, so the title counts too."""
    return "patchnotes" in (item.get("tags") or []) or bool(PATCH.search(str(item.get("title") or "")))


def _address(url, appid: str) -> str:
    try:
        u = urlsplit(str(url or ""))
    except ValueError:
        u = urlsplit("")
    host = (u.hostname or "").lower()
    if u.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS):
        return u.geturl()
    return f"https://store.steampowered.com/news/app/{appid}"


def _short(text: str) -> str:
    return text if len(text) <= LONG else text[:LONG].rsplit(" ", 1)[0] + "…"


def ask(appid: str) -> list[dict]:
    """The makers' own posts, newest first. Raises covers.Offline."""
    r = covers._get("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/",
                    {"appid": appid, "count": MANY, "feeds": "steam_community_announcements", "format": "json"})
    items = (covers._data(r).get("appnews") or {}).get("newsitems") or []
    return [{"title": _plain(i.get("title")) or "News", "text": _short(_plain(i.get("contents"))), "date": int(i.get("date") or 0),
             "patch": _is_patch(i), "url": _address(i.get("url"), appid)} for i in items if isinstance(i, dict)]


def _fetch(appid: str) -> None:
    import library
    try:
        found, fine = ask(appid), True
    except Exception as exc:
        found, fine = (_kept.get(appid) or (0, [], False))[1], False
        if not isinstance(exc, covers.Offline):
            store.log(f"News of {appid}: {exc.__class__.__name__}: {exc}", "warn")
    with _lock:
        _kept[appid] = (time.time(), found, fine)
        while len(_kept) > 200:
            _kept.pop(next(iter(_kept)))
        _asking.discard(appid)
    library.touch()


def of(copies: list[dict]) -> dict:
    """{"list", "asking", "more"}; empty for a game that isn't on Steam."""
    appid = next((c["id"].split(":", 1)[1] for c in copies if c["store"] == "steam"), "")
    if not appid.isdigit():
        return {"list": [], "asking": False, "more": ""}
    with _lock:
        when, found, fine = _kept.get(appid) or (0, [], False)
        if time.time() - when > (FRESH if fine else FRESH_AFTER_PROBLEM) and appid not in _asking:
            _asking.add(appid)
            threading.Thread(target=_fetch, args=(appid,), name="news", daemon=True).start()
        return {"list": found, "asking": appid in _asking and not found, "more": f"https://store.steampowered.com/news/app/{appid}"}
