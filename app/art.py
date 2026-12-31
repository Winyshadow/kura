"""The wide picture and the logo behind a game's name, on Home and on its own page.

Steam keeps both on this PC for most of its games: those are shown from where they are, never copied
or changed. Else GOG Galaxy's or Steam's wide picture is downloaded once, when it's first looked at.
A game without one gets its own cover, blurred, by the page.
"""

from __future__ import annotations

import io
import threading
from pathlib import Path

import covers
import gamescan
import paths
import steamscan
import store

WIDTH = 1920
_none: set[str] = set()  # nothing found this time; asked again after a restart
_lock = threading.Lock()


def _steam_file(copies: list[dict], own: str, names: tuple[str, ...]) -> Path | None:
    """own: the end of a picture you chose yourself in Steam ("_hero")."""
    home = steamscan.steam_dir()
    for c in copies if home else []:
        appid = c["id"].split(":", 1)[1]
        if c["store"] != "steam" or not appid.isdigit():
            continue
        cache = home / "appcache" / "librarycache"
        for f in (*sorted(home.glob(f"userdata/*/config/grid/{appid}{own}.*")),
                  *(p for n in names for p in (cache / f"{appid}_{n}", cache / appid / n, *sorted((cache / appid).glob(f"*/{n}"))))):
            if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and f.is_file():
                return f
    return None


def logo(game: dict) -> Path | None:
    return _steam_file(game["copies"], "_logo", ("logo.png",))


def wide(game: dict) -> Path | None:
    here = _steam_file(game["copies"], "_hero", ("library_hero.jpg",))
    if here:
        return here
    kept = paths.DATA_DIR / "wide" / f"{covers._file(game['id'])}.jpg"
    if kept.is_file():
        return kept
    with _lock:
        if game["id"] in _none:
            return None
    try:
        for data in _online(game["copies"]):
            if data and _save(kept, data):
                return kept
    except covers.Offline:
        return None  # not a sign that there is none
    except Exception as exc:
        store.log(f"Wide picture for {game['id']}: {exc.__class__.__name__}: {exc}", "warn")
    with _lock:
        _none.add(game["id"])
    return None


def _online(copies: list[dict]):
    keys = [k for c in copies for k in c["galaxy"]]
    if keys:
        with gamescan.galaxy_db(max_age=3600) as con:
            rows = gamescan.maybe(con, "SELECT gp.value FROM GamePieces gp JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId "
                                  "WHERE t.type = 'originalImages' AND gp.releaseKey IN (" + ",".join("?" * len(keys)) + ")", *keys) if con else []
        for address in dict.fromkeys(str(gamescan._json(r[0]).get("background") or "") for r in rows):
            if address:
                yield covers.picture(address)
    for c in copies:
        if c["store"] == "steam" and c["id"][6:].isdigit():
            yield covers.picture(f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{c['id'][6:]}/library_hero.jpg")


def _save(target: Path, data: bytes) -> bool:
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width < im.height * 1.3 or im.width < 600:
                return False
            pic = im.convert("RGB")
            pic.thumbnail((WIDTH, WIDTH))
    except Exception:  # not a picture
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.stem}.{threading.get_ident()}.tmp")  # Home and the game's page can ask at once
    pic.save(tmp, "JPEG", quality=86)
    tmp.replace(target)
    return True
