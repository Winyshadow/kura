"""Game covers (tall, 2:3), kept as small JPEGs in the data folder.

Where a cover comes from, in this order:
  1. Steam's own picture cache on this PC (nothing is downloaded)
  2. the picture GOG Galaxy uses for the game (GOG's server)
  3. Steam's server, asked by the game's Steam number
  4. only with "Look up missing covers by name" on: Steam's shop search, for games of other stores
A game without one gets a placeholder drawn by the page.
"""

from __future__ import annotations

import io
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import library
import names
import paths
import steamscan
import store

SIZE = (400, 600)
RETRY = 7 * 86400            # look again for a missing cover after a week
MAX_BYTES = 12_000_000
HOSTS = ("steamstatic.com", "steamcdn-a.akamaihd.net", "gog.com", "gog-statics.com")
AGENT = {"User-Agent": "KURA game library"}
_running = threading.Lock()
_again = threading.Event()   # asked for while it was already looking: new games may have come in
_known: dict[str, int] | None = None  # copy id's file name -> when it was saved


class Offline(Exception):
    """The internet or the server isn't there: not a sign that a cover doesn't exist."""


def _file(copy_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9.-]+", "_", copy_id)[:120]


def _index() -> dict[str, int]:
    global _known
    if _known is None:
        try:
            _known = {f.stem: int(f.stat().st_mtime) for f in paths.COVER_DIR.glob("*.jpg")}
        except OSError:
            _known = {}
    return _known


def url(copy_id: str) -> str:
    """The page's address for a cover, or "". The number changes with the picture, so it can be cached."""
    when = _index().get(_file(copy_id))
    return f"/cover/{_file(copy_id)}.jpg?v={when}" if when else ""


def _save(copy_id: str, data: bytes) -> bool:
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width > im.height * 0.85:
                return False  # a banner or a square: it would be cut to pieces
            pic = ImageOps.fit(im.convert("RGB"), SIZE, Image.LANCZOS)
    except Exception:  # not a picture
        return False
    paths.COVER_DIR.mkdir(parents=True, exist_ok=True)
    target = paths.COVER_DIR / f"{_file(copy_id)}.jpg"
    tmp = target.with_suffix(".tmp")
    pic.save(tmp, "JPEG", quality=88)
    tmp.replace(target)
    _index()[_file(copy_id)] = int(time.time())
    return True


# ------------------------------------------------------------------ 1. on this PC
def from_steam_cache(appid: str) -> bytes | None:
    home = steamscan.steam_dir()
    if not home:
        return None
    cache = home / "appcache" / "librarycache"
    places = [*sorted(home.glob(f"userdata/*/config/grid/{appid}p.*")),  # a cover you chose yourself in Steam
              cache / f"{appid}_library_600x900.jpg", cache / appid / "library_600x900.jpg",
              *sorted((cache / appid).glob("*/library_600x900.jpg")), *sorted((cache / appid).glob("*/library_capsule.jpg"))]
    for f in places:
        try:
            return f.read_bytes()
        except OSError:
            continue
    return None


# ------------------------------------------------------------------ 2 to 4. online
def _get(address: str, params: dict | None = None):
    import requests
    try:
        r = requests.get(address, params=params, timeout=15, headers=AGENT)
    except requests.RequestException as exc:
        raise Offline(exc.__class__.__name__) from exc
    if r.status_code == 429 or r.status_code >= 500:
        raise Offline(f"HTTP {r.status_code}")
    return r if r.status_code == 200 else None


def picture(address: str) -> bytes | None:
    """Download a picture, only from Steam's and GOG's picture servers."""
    if address.startswith("//"):
        address = "https:" + address
    try:
        u = urlsplit(address)
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not any(host == h or host.endswith("." + h) for h in HOSTS):
        return None
    r = _get(address)
    return r.content if r is not None and len(r.content) <= MAX_BYTES else None


def _data(r) -> dict:
    try:
        data = r.json() if r is not None else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def from_steam_server(appid: str) -> bytes | None:
    found = picture(f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg")
    if found:
        return found
    # Newer games keep theirs at an address only Steam knows
    ask = {"ids": [{"appid": int(appid)}], "context": {"language": "english", "country_code": "US"},
           "data_request": {"include_assets": True}}
    answer = _data(_get("https://api.steampowered.com/IStoreBrowseService/GetItems/v1/", {"input_json": json.dumps(ask)}))
    items = (answer.get("response") or {}).get("store_items") or [{}]
    assets = items[0].get("assets") or {}
    name, form = assets.get("library_capsule"), assets.get("asset_url_format")
    return picture("https://shared.akamai.steamstatic.com/store_item_assets/"
                   + form.replace("${FILENAME}", name)) if name and form else None


def steam_number(name: str) -> str:
    """Steam's number of the game with exactly this name, or ""."""
    answer = _data(_get("https://store.steampowered.com/api/storesearch/", {"term": name, "l": "english", "cc": "US"}))
    for item in answer.get("items") or []:
        if names.key(item.get("name")) == names.key(name) and item.get("id"):
            return str(item["id"])
    return ""


def from_name(name: str) -> bytes | None:
    number = steam_number(name)
    return from_steam_server(number) if number else None


# ------------------------------------------------------------------ all games
def _find(game: dict, online: bool, by_name: bool) -> bool:
    for c in game["copies"]:
        if c["store"] == "steam":
            appid = c["id"].split(":", 1)[1]
            data = from_steam_cache(appid) or (from_steam_server(appid) if online else None)
            if data and _save(c["id"], data):
                return True
        if online and c.get("cover_url"):
            data = picture(c["cover_url"])
            if data and _save(c["id"], data):
                return True
    if online and by_name:
        c = game["copies"][0]
        data = from_name(c["name"])
        return bool(data and _save(c["id"], data))
    return False


def fetch_missing(force: bool = False) -> int:
    """Look for the covers that aren't there yet. force: also those tried not long ago."""
    _again.set()
    if not _running.acquire(blocking=False):
        return 0
    try:
        found = 0
        while _again.is_set():
            _again.clear()
            found += _fetch_missing(force)
        return found
    finally:
        _running.release()


def _fetch_missing(force: bool) -> int:
    by_name = store.user()["settings"]["name_covers"]
    tried = store.load(store.COVERS_FILE)
    missing = [g for g in library.games() if not any(url(c["id"]) for c in g["copies"])]
    found, last_told, offline = 0, time.time(), False
    for online in (False, True):  # first everything that's on this PC: that takes no time
        for g in list(missing):
            if online and (offline or (not force and time.time() - tried.get(g["id"], 0) < RETRY)):
                continue
            try:
                ok = _find(g, online, by_name)
            except Offline as exc:
                store.log(f"Covers: no answer from the internet ({exc}); trying again at the next scan.", "warn")
                offline = True
                continue
            except Exception as exc:
                store.log(f"Cover for {g['id']}: {exc.__class__.__name__}: {exc}", "warn")
                ok = False
            if ok:
                found += 1
                missing.remove(g)
            elif online:
                tried[g["id"]] = int(time.time())
            if found and time.time() - last_told > 1:
                last_told = time.time()
                library.touch()
    if found:
        library.touch()
        store.log(f"Covers: {found} new.")
    store.save(store.COVERS_FILE, tried, compact=True)
    return found
