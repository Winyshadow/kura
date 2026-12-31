"""What Loot Radar, the sister app, knows about your games: Twitch drops and prices.

Only when it's running on this PC, and only by asking its own local address. K.U.R.A. never reads
its files, starts it only when you press the button (sister.py), and asks just these questions:
  /api/twitch-drops   drop campaigns
  /api/deals          prices for your wishlist
  /api/deals/search   one price, when you press "Check PC price"
  /api/show           "Open Loot Radar"
Not /api/state: that one also has Loot Radar's keys and Discord links in it.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from functools import lru_cache
from urllib.parse import urlsplit

import requests

import names
import sister
import store

URL = "http://127.0.0.1:5577"
AGAIN, AGAIN_OFF = 300, 60   # ask again after so many seconds: while it runs, while it doesn't
STARTING = 120               # Loot Radar was just started: look for it this long, every 2 seconds
KEEP = 86400                 # Loot Radar was closed: what it said stays true for a while

_lock = threading.RLock()
_asking = threading.Lock()
_web = requests.Session()
_web.trust_env = False       # never through a proxy: it's this PC
EMPTY = {"state": "", "here": False, "starting": False, "asked": 0, "heard": 0, "looked": 0, "drops": [], "deals": [], "fx": None}
_now = dict(EMPTY)
_index: dict = {"drops": {}, "deals": {}}


class Silent(Exception):
    """Loot Radar isn't running (or something else answers there)."""


class Refused(Exception):
    """It's running but couldn't answer this; its own words."""


def enabled() -> bool:
    return bool(store.user()["settings"]["loot_radar"])


def _get(path: str, params: dict | None = None, post: bool = False) -> dict:
    try:
        r = _web.request("POST" if post else "GET", URL + path, params=params, json={} if post else None, timeout=(2, 45))
        data = r.json()
    except (requests.RequestException, ValueError) as exc:
        raise Silent(exc.__class__.__name__) from None
    if not isinstance(data, dict) or "ok" not in data:
        raise Silent("another program answers there")
    if r.status_code != 200 or not data["ok"]:
        raise Refused(str(data.get("error") or f"error {r.status_code}"))
    return data


# ------------------------------------------------------------------ asking
def keep_up() -> None:
    """Called while the page is on screen: asks again, in the background, when it's time."""
    if not enabled():
        return
    with _lock:
        if time.time() - _now["asked"] < (AGAIN if _now["state"] == "on" else AGAIN_OFF):
            return
        _now["asked"] = time.time()
    threading.Thread(target=refresh, name="loot-radar", daemon=True).start()


def refresh() -> None:
    import library
    if not _asking.acquire(blocking=False):
        return
    try:
        new, now = {}, time.time()
        try:
            try:
                deals = _get("/api/deals")
                new = {"deals": [d for d in map(_deal, _list(deals.get("rows"))) if d], "fx": _fx(deals.get("fx"))}
            except Refused:  # no prices just now: keep what we had
                pass
            try:
                new["drops"] = [d for d in map(_campaigns, _list(_get("/api/twitch-drops").get("games"))) if d]
            except Refused:  # its Twitch miner isn't running: the same
                pass
            new.update(state="on", heard=now)
        except Silent:
            new = {"state": "off"}
            if now - _now["heard"] > KEEP:
                new.update(drops=[], deals=[], fx=None)
        new["here"] = bool(sister.where())
        with _lock:
            if not enabled():  # switched off while we were asking
                return
            changed = any(_now[k] != v for k, v in new.items() if k != "heard")
            # a campaign that began or ended since last time changes the labels too
            changed |= any(_now["looked"] < t <= now for d in new.get("drops", _now["drops"]) for c in d["campaigns"] for t in (c["starts"], c["ends"]))
            _now.update(new, asked=now, looked=now)
            if changed:
                _index["drops"], _index["deals"] = _by(_now["drops"]), _by(_now["deals"])
        if changed:
            library.touch()
    except Exception as exc:  # never let it bother the library
        store.log(f"Loot Radar: {exc.__class__.__name__}: {exc}", "warn")
    finally:
        _asking.release()


def forget() -> None:
    """Switched off in Settings."""
    with _lock:
        _now.update(EMPTY)
        _index.update(drops={}, deals={})


# ------------------------------------------------------------------ its answers, checked and made small
def _list(value) -> list[dict]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _when(text) -> int:
    try:
        return int(datetime.fromisoformat(str(text)).timestamp())
    except ValueError:
        return 0


def _link(address) -> str:
    """Only real web addresses get onto the page."""
    try:
        u = urlsplit(str(address or ""))
    except ValueError:
        return ""
    return u.geturl() if u.scheme == "https" and u.hostname else ""


def _campaigns(g: dict) -> dict | None:
    name, appid = str(g.get("game_name") or ""), str(g.get("appid") or "")
    found = []
    for c in _list(g.get("campaigns")):
        rewards = [str(r) for r in c.get("rewards") or []] if isinstance(c.get("rewards"), list) else []
        found.append({"name": str(c.get("name") or "Twitch drops"), "starts": _when(c.get("starts_at")), "ends": _when(c.get("ends_at")),
                      "rewards": list(dict.fromkeys(rewards)), "got": int(c.get("claimed_drops") or 0), "all": int(c.get("total_drops") or 0),
                      "sub_only": bool(c.get("sub_only")), "link": "" if c.get("linked") or c.get("no_link") else _link(c.get("link_url")),
                      "linked": bool(c.get("linked") or c.get("no_link"))})
    return {"name": name, "appid": appid if appid.isdigit() else "", "mode": str(g.get("mode") or "off"), "campaigns": found} if name and found else None


def _money(value) -> float | None:
    return round(float(value), 2) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _deal(r: dict) -> dict | None:
    steam, gg = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("steam", "gg"))
    appid, name = str(r.get("appid") or ""), str(r.get("name") or "")
    if not appid.isdigit() or not name:
        return None
    return {"name": name, "appid": appid, "price": str(steam.get("text") or ""),
            "amount": _money(steam.get("price")), "steam_currency": str(steam.get("currency") or ""),
            "before": str(steam.get("initial_text") or ""),
            "discount": int(steam.get("discount") or 0), "free": bool(r.get("free")), "soon": bool(r.get("soon")),
            "other": _money(gg.get("retail")), "lowest": _money(gg.get("low_retail")), "currency": str(gg.get("currency") or ""),
            "url": f"https://store.steampowered.com/app/{appid}/", "gg_url": _link(r.get("gg_url"))}


def _fx(f) -> dict | None:
    if isinstance(f, dict) and isinstance(f.get("rate"), (int, float)):
        return {"from": str(f.get("from") or ""), "to": str(f.get("to") or ""), "rate": float(f["rate"])}
    return None


# ------------------------------------------------------------------ which game is it about
@lru_cache(maxsize=20000)
def _keys(name: str) -> tuple[str, ...]:
    k = names.key(name)
    return tuple(x for x in (k, names.without_maker(k)) if x)


def _by(found: list[dict]) -> dict[str, dict]:
    """The same names that make one card of two copies, and Steam's number."""
    out: dict[str, dict] = {}
    for d in found:
        for k in (*_keys(d["name"]), *([f"steam:{d['appid']}"] if d["appid"] else [])):
            out.setdefault(k, d)
    return out


def _find(what: str, copies: list[dict]) -> dict | None:
    index = _index[what]
    if not index:
        return None
    for c in copies:
        if c["id"] in index:
            return index[c["id"]]
    return next((index[k] for c in copies for k in _keys(c["name"]) if k in index), None)


def drops_now(copies: list[dict]) -> bool:
    """Are there drops you can earn right now, just by watching?"""
    d, now = _find("drops", copies), time.time()
    return bool(d) and any(c["starts"] <= now < c["ends"] and c["got"] < c["all"] and not c["sub_only"] for c in d["campaigns"])


# ------------------------------------------------------------------ for the page
def status() -> dict:
    with _lock:
        return {"on": enabled(), "state": _now["state"], "here": _now["here"], "starting": _now["starting"], "get": sister.PAGE,
                "drops": len(_now["drops"]), "deals": len(_now["deals"])}


def of(copies: list[dict]) -> dict:
    with _lock:
        d, deal, now = _find("drops", copies), _find("deals", copies), time.time()
        campaigns = sorted((c for c in d["campaigns"] if c["ends"] > now), key=lambda c: (c["starts"] > now, bool(c["all"]) and c["got"] >= c["all"], c["ends"])) if d else []
        return {"on": _now["state"] == "on", "mode": d["mode"] if d else "", "drops": campaigns, "deal": deal, "fx": _now["fx"] if deal else None}


def price(copies: list[dict]) -> dict:
    """"Check PC price": Loot Radar looks this one game up. {"deal": None} when Steam doesn't sell it."""
    name = copies[0]["name"]
    found = _get("/api/deals/search", {"q": names.clean(name)[:100]})
    rows = [r for r in _list(found.get("rows")) if r.get("kind") != "addon" and set(_keys(str(r.get("name") or ""))) & set(_keys(name))]
    exact = sorted(rows, key=lambda r: names.norm(str(r.get("name"))) != names.norm(name))
    if not rows and found.get("errors"):
        raise Refused(str(found["errors"][0]))
    return {"deal": next((d for d in map(_deal, exact) if d), None), "fx": _fx(found.get("fx"))}


def show() -> None:
    sister.may_come_forward()
    _get("/api/show", post=True)


def start() -> bool:
    """You pressed "Start Loot Radar". False when it isn't on this PC (any more)."""
    try:  # it runs already, only the page didn't know yet
        show()
        threading.Thread(target=refresh, name="loot-radar", daemon=True).start()
        return True
    except (Silent, Refused):
        pass
    if not sister.start():
        refresh()
        return False
    with _lock:
        begun, _now["starting"] = not _now["starting"], True
    if begun:
        threading.Thread(target=_wait_for_it, name="loot-radar-start", daemon=True).start()
    return True


def _wait_for_it() -> None:
    import library
    library.touch()
    end = time.time() + STARTING
    while time.time() < end and enabled():
        time.sleep(2)
        refresh()
        if _now["state"] == "on":
            break
    with _lock:
        _now["starting"] = False
    library.touch()
