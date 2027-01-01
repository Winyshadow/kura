"""DLC on a game's own page: which you have, which are on this PC, and which others there are.

  Steam   yours: Steam's own files (steamfiles.py). On this PC: the game's appmanifest. The others: Steam's shop
  GOG     yours: GOG Galaxy's database. On this PC: the registry and the game's folder. The others: GOG's public list
  Epic    yours and on this PC: the launcher's own lists. It has no names of the others
  EA      yours: what the EA app's log showed (ea.py). Nothing about the rest
The other stores don't say.

Asked when a game's page opens, and only kept in memory. What's on this PC is read again each time, because
you can change it in the store while the page is open; a shop is asked at most twice an hour.
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import covers
import ea
import gamescan
import steamfiles
import steamscan
import store
from names import clean, without_edition

SHOP_FRESH, AFTER_PROBLEM = 1800, 60
HERE_FRESH = 5  # seconds: a page that was just told something new asks again at once
MANY = 20       # so many games are kept
_lock = threading.RLock()
_kept: dict[str, dict] = {}  # copy id -> {"shop", "shop_at", "shop_ok", "said", "at"}
_asking: set[str] = set()


def _numbers(copy: dict) -> list[str]:
    return [i.split(":", 1)[1] for i in copy["ids"]]


def _short(name: str, game: str) -> str:
    """Without the game's own name in front: "Lantern Road - Old Lamps" is "Old Lamps" on that game's page. But
    "Lantern Road 2" and "Lantern Road II" are another game's name."""
    name, game = clean(name), clean(game)
    for front in (game, without_edition(game)):
        rest = re.match(r"(?:\s*[:\-–—|]+\s*|\s+(?![IVX]+\b)(?=[A-Z]))(\S.*)$", name[len(front):]) if name.lower().startswith(front.lower()) else None
        if rest:
            return rest[1]
    return name


def _row(number, name: str, state: str = "", url: str = "", **more) -> dict:
    """state: "in" on this PC, "game" in the game's own files, "not" yours but not on this PC, "yours" nothing more
    is known, "" not yours."""
    return {"id": str(number), "name": name, "state": state, "url": url, **more}


def _said(rows: list[dict], **more) -> dict:
    """all: are the ones you don't have in it too?  sure: does the store say which are yours?  choose: has Steam a window for it?"""
    order = {"not": 0, "in": 1, "game": 2, "yours": 2, "": 3}
    return {"list": sorted((r for r in rows if r["name"]), key=lambda r: order[r["state"]]), "all": False, "sure": True, "choose": False, **more}


# ------------------------------------------------------------------ Steam
def _steam_shop(copy: dict) -> list[dict]:
    answer = covers._data(covers._get("https://store.steampowered.com/api/dlcforapp", {"appid": _numbers(copy)[0], "l": "english"}))
    if answer.get("status") != 1:
        raise covers.Offline("no list")  # also for a game that isn't in the shop any more
    out = []
    for d in answer.get("dlc") or []:
        if not isinstance(d, dict) or not str(d.get("id")).isdigit():
            continue
        price = d.get("price_overview") if isinstance(d.get("price_overview"), dict) else {}
        out.append({"id": int(d["id"]), "name": clean(d.get("name")), "soon": _later((d.get("release_date") or {}).get("steam")),
                    "price": price["final"] / 100 if isinstance(price.get("final"), (int, float)) else None,
                    "currency": str(price.get("currency") or ""), "off": int(price.get("discount_percent") or 0)})
    return out


def _later(when) -> bool:
    return str(when or "").isdigit() and int(when) > time.time()


def _steam(copy: dict, shop: list[dict] | None) -> dict | None:
    number = _numbers(copy)[0]
    mine = steamfiles.owned()
    files = steamfiles.dlc_of(int(number), mine) if mine is not None else None
    app = steamscan.manifest(number) if copy["installed"] else {}
    parts = app.get("installeddepots")
    here = {int(d["dlcappid"]) for d in (parts if isinstance(parts, dict) else {}).values() if isinstance(d, dict) and str(d.get("dlcappid")).isdigit()}
    choices = app.get("userconfig")
    off = {int(i) for i in re.findall(r"\d+", str(choices.get("disableddlc") or ""))} if isinstance(choices, dict) else set()  # you unticked them in Steam
    if shop is None and not files:
        return None
    names = {**{d["id"]: d["name"] for d in shop or []}, **{i: n for i, n in (files["names"] if files else {}).items() if n}}
    yours = {i for i in names if i in (mine or ()) or i in here}

    def state(i: int) -> str:
        if not copy["installed"]:
            return "yours"
        if i in here:
            return "in"
        return "not" if i in off or (files and i in files["files"]) else "game" if files else "yours"
    rows = [_row(i, _short(names[i], copy["name"]), state(i)) for i in sorted(yours, key=lambda i: names[i].lower())]
    rows += [_row(d["id"], _short(d["name"], copy["name"]), url=f"https://store.steampowered.com/app/{d['id']}/", price=d["price"], currency=d["currency"],
                  off=d["off"], soon=d["soon"]) for d in shop or [] if d["id"] not in yours]
    return _said(rows, all=shop is not None, sure=mine is not None, choose=copy["installed"] and bool(rows))


# ------------------------------------------------------------------ GOG
def _gog_number(copy: dict) -> str:
    return next((i for i in _numbers(copy) if i.isdigit()), "")


def _gog_shop(copy: dict) -> list[dict]:
    number = _gog_number(copy)
    r = covers._get(f"https://api.gog.com/products/{number}", {"expand": "expanded_dlcs", "locale": "en-US"}) if number else None
    if r is None:
        raise covers.Offline("no list")
    listed = covers._data(r).get("expanded_dlcs")
    return [{"id": str(d.get("id")), "name": clean(d.get("title")), "url": _gog_link((d.get("links") or {}).get("product_card")),
             "sold": bool(d.get("release_date"))} for d in (listed if isinstance(listed, list) else []) if isinstance(d, dict)]


def _gog_link(url) -> str:
    try:
        u = urlsplit(str(url or ""))
    except ValueError:
        return ""
    return u.geturl() if u.scheme == "https" and u.hostname in ("www.gog.com", "gog.com") else ""


def _gog_here(copy: dict, number: str) -> dict[str, str]:
    """On this PC: number -> name."""
    out = {str(g["gameID"] or g["key"]): clean(g["gameName"]) for g in gamescan.reg_keys(
        r"SOFTWARE\WOW6432Node\GOG.com\Games", ("gameID", "gameName", "dependsOn")) if str(g["dependsOn"]) == number}
    for f in Path(copy["folder"]).glob("goggame-*.info") if copy["folder"] else []:
        try:
            m = gamescan._json(f.read_text(encoding="utf-8-sig", errors="replace"))
        except OSError:
            continue
        gid = str(m.get("gameId") or "")
        if gid and gid != number and str(m.get("rootGameId")) == number:
            out.setdefault(gid, clean(m.get("name")))
    return out


def _gog(copy: dict, shop: list[dict] | None) -> dict | None:
    number = _gog_number(copy)
    here = _gog_here(copy, number) if copy["installed"] else {}
    names = {d["id"]: d["name"] for d in shop or []}
    with gamescan.galaxy_db(max_age=300) as con:
        known = con is not None
        mine: set[str] = set()
        if con:
            in_galaxy = "SELECT gp.value FROM GamePieces gp JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId WHERE gp.releaseKey = ? AND t.type = ?"
            listed = [str(k) for v in gamescan.maybe(con, in_galaxy, "gog_" + number, "dlcs") for k in gamescan._json(v[0]).get("dlcs") or []]
            for key in dict.fromkeys([*listed, *("gog_" + i for i in names)]):
                if key.startswith("gog_") and gamescan.maybe(con, "SELECT 1 FROM LibraryReleases WHERE releaseKey = ? LIMIT 1", key):
                    i = key[4:]
                    mine.add(i)
                    if not names.get(i):
                        names[i] = next((clean(gamescan._json(v[0]).get("title")) for v in gamescan.maybe(con, in_galaxy, key, "title")), "")
    for i, name in here.items():
        mine.add(i)
        names[i] = names.get(i) or name
    if shop is None and not mine:
        return None
    rows = [_row(i, _short(names[i], copy["name"]), "in" if i in here else "not" if copy["installed"] else "yours") for i in sorted(mine, key=lambda i: names[i].lower())]
    # Without a date it was never for sale: free extras that are in the game already, and GOG's own tests
    rows += [_row(d["id"], _short(d["name"], copy["name"]), url=d["url"]) for d in shop or [] if d["id"] not in mine and d["sold"] and d["url"]]
    return _said(rows, all=shop is not None, sure=known)


# ------------------------------------------------------------------ Epic
def _epic_file(path: Path):
    try:
        return gamescan._json(path.read_text(encoding="utf-8", errors="replace")).get("items")
    except OSError:
        return None


def _epic(copy: dict, shop=None) -> dict | None:
    numbers = set(_numbers(copy))
    here: dict[str, str] = {}
    for f in (gamescan.program_data() / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests").glob("*.item"):  # the old launcher
        try:
            m = gamescan._json(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if m.get("MainGameAppName") in numbers and m.get("AppName") not in numbers and not m.get("bIsIncompleteInstall"):
            here[str(m.get("AppName"))] = clean(m.get("DisplayName"))
    home = Path(os.environ.get("LOCALAPPDATA") or "") / "com.epicgames.eglv2"
    here.update({m["artifactId"]: "" for m in gamescan.epic_installs() if m.get("parentInstallationId") and m.get("artifactId") and (m.get("complete") or m.get("version"))})
    lists = sorted((home / "cache" / "prod" / "account").glob("*/library-cache.json"), key=lambda f: f.stat().st_mtime)
    library, catalogue = _epic_file(lists[-1]) if lists else None, _epic_file(home / "cache" / "prod" / "catalog-cache.json")
    rows, others = [], False
    known = isinstance(library, list) and isinstance(catalogue, dict)
    if known:
        items = {str(x["item"].get("id")): x["item"] for x in catalogue.values() if isinstance(x, dict) and isinstance(x.get("item"), dict)}
        owned = [(str(e["appId"].get("itemId")), str(e["appId"].get("appName")), e) for e in library if isinstance(e, dict) and isinstance(e.get("appId"), dict) and e.get("owned")]
        game = next((i for i, app, _ in owned if app in numbers), "")
        known = game in items
        others = bool((items.get(game) or {}).get("dlcItemList"))
        for i, app, e in owned:
            main = (items.get(i) or {}).get("mainGameItem")
            if game and i != game and isinstance(main, dict) and str(main.get("id")) == game:
                name = clean(items[i].get("title")) or clean(e.get("title"))
                rows.append(_row(app, _short(name, copy["name"]), ("in" if app in here else "not") if copy["installed"] else "yours"))
                here.pop(app, None)
    rows += [_row(app, _short(name, copy["name"]), "in") for app, name in here.items() if name]
    if not rows and not known:
        return None
    return _said(sorted(rows, key=lambda r: r["name"].lower()), all=known and not rows and not others)


# ------------------------------------------------------------------ EA
def _ea(copy: dict, shop=None) -> dict | None:
    found = ea.extras(_numbers(copy))
    return _said([_row(i, _short(name, copy["name"]), "yours") for i, name in found]) if found else None  # the log never shows everything, so "none" isn't certain


# ------------------------------------------------------------------ all of them
SHOPS = {"steam": _steam_shop, "gog": _gog_shop}
READERS = {"steam": _steam, "gog": _gog, "epic": _epic, "ea": _ea}


def _look(copy: dict) -> None:
    import library
    st, now = copy["store"], time.time()
    with _lock:
        kept = dict(_kept.get(copy["id"]) or {"shop": None, "shop_at": 0, "shop_ok": False, "said": None, "at": 0})
    if st in SHOPS and now - kept["shop_at"] > (SHOP_FRESH if kept["shop_ok"] else AFTER_PROBLEM):
        try:
            kept.update(shop=SHOPS[st](copy), shop_ok=True)
        except covers.Offline:
            kept["shop_ok"] = False  # what it said before stays
        except Exception as exc:
            kept["shop_ok"] = False
            store.log(f"DLC of {copy['id']} in the shop: {exc.__class__.__name__}: {exc}", "warn")
        kept["shop_at"] = time.time()
    try:
        said = READERS[st](copy, kept["shop"])
    except Exception as exc:  # a file the store is just writing, or that looks different now
        store.log(f"DLC of {copy['id']}: {exc.__class__.__name__}: {exc}", "warn")
        said = kept["said"]
    with _lock:
        news = not kept["at"] or said != kept["said"]
        _kept.pop(copy["id"], None)
        _kept[copy["id"]] = {**kept, "said": said, "at": time.time()}
        while len(_kept) > MANY:
            _kept.pop(next(iter(_kept)))
        _asking.discard(copy["id"])
    if news:
        library.touch()


def of(copies: list[dict]) -> dict[str, dict]:
    """Copy id -> {"list", "all", "sure", "choose"}; {"asking": True} while K.U.R.A. looks; {} when the store doesn't say."""
    out = {}
    for c in copies:
        if c["store"] not in READERS or c["console"]:
            out[c["id"]] = {}
            continue
        with _lock:
            kept = _kept.get(c["id"])
            if (not kept or time.time() - kept["at"] > HERE_FRESH) and c["id"] not in _asking:
                _asking.add(c["id"])
                threading.Thread(target=_look, args=(dict(c),), name="dlc", daemon=True).start()
            out[c["id"]] = {"asking": True} if not kept else kept["said"] or {}
    return out
