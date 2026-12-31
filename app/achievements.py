"""Achievements: which ones there are, and which you have.

Steam's come from Steam with your key and are kept in data/achievements, so they're there without
internet too. The other stores' (and Steam's, without a key) come from GOG Galaxy's database, which
keeps them on this PC already.
"""

from __future__ import annotations

import hashlib
import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import accounts
import covers
import gamescan
import library
import paths
import steamweb
import store

FOLDER = "achievements"
SUMMARY = f"{FOLDER}/summary.json"  # copy id -> [earned, all, when asked]
FRESH = 600                         # a page that's opened asks again after this many seconds
AT_ONCE = 4
MANY = 25                           # so many games without an answer: Steam itself is down
_lock = threading.RLock()
_syncing = threading.Lock()
_summary: dict[str, list[int]] | None = None
_asking: set[str] = set()
_pictures: dict[str, str] = {}      # name of a picture for the page -> its real address


def _known() -> dict[str, list[int]]:
    global _summary
    with _lock:
        if _summary is None:
            saved = store.load(SUMMARY)
            _summary = {k: v for k, v in saved.items() if isinstance(v, list) and len(v) == 3}
        return _summary


def counts() -> dict[str, list[int]]:
    """copy id -> [earned, all], for games that have achievements."""
    with _lock:
        return {k: v[:2] for k, v in _known().items() if v[1]}


def forget() -> None:
    """Steam was disconnected."""
    global _summary
    import shutil
    with _lock:
        _summary = {}
        shutil.rmtree(paths.DATA_DIR / FOLDER, ignore_errors=True)


# ------------------------------------------------------------------ Steam
def _appid(copy: dict) -> str:
    return copy["id"].split(":", 1)[1] if copy["store"] == "steam" else ""


def _fetch(copy: dict, key: str, me: str) -> None:
    found = steamweb.achievements(key, me, _appid(copy))
    store.save(f"{FOLDER}/steam_{_appid(copy)}.json", {"list": found}, compact=True)
    with _lock:
        if accounts.steam():  # not disconnected in the meantime
            _known()[copy["id"]] = [sum(bool(a["got"]) for a in found), len(found), int(time.time())]


def _login() -> tuple[str, str] | None:
    a = accounts.steam()
    key = accounts.unprotect(a["secret"]) if a else ""
    return (key, a["id"]) if key else None


def sync() -> int:
    """Ask Steam about every game you played since it was last asked. Returns how many it asked about."""
    login = _login()
    if not login or not _syncing.acquire(blocking=False):
        return 0
    try:
        with _lock:
            known = dict(_known())
        todo = [c for g in library.games() for c in g["copies"] if c["store"] == "steam"
                and (c["minutes"] or c["last_played"]) and (c["id"] not in known or known[c["id"]][2] < c["last_played"])]
        todo.sort(key=lambda c: -c["last_played"])
        if not todo:
            return 0
        problem: list[str] = []
        hiccups: list[str] = []
        private: list[tuple[dict, str]] = []
        done, saved_at = 0, time.time()

        def one(copy: dict) -> bool:
            if problem:
                return False
            try:
                _fetch(copy, *login)
                return True
            except steamweb.PrivateProfile as exc:  # one hidden game, or the whole profile: known after the rest
                private.append((copy, str(exc)))
                if len(private) >= MANY and not done:
                    problem.append(str(exc))
                return False
            except steamweb.Hiccup as exc:  # only this game: it's asked again after the next scan
                hiccups.append(copy["name"])
                if len(hiccups) >= MANY:
                    problem.append(str(exc))
                return False
            except steamweb.SteamError as exc:  # no internet, too many questions: the next scan goes on from here
                problem.append(str(exc))
                return False

        with ThreadPoolExecutor(AT_ONCE) as pool:
            for ok in pool.map(one, todo):
                done += ok
                if time.time() - saved_at > 5:
                    saved_at = time.time()
                    _save()
                    library.touch()
        if private and not done and not problem:
            problem.append(private[0][1])
        elif done:  # you marked these games as private on Steam: don't ask after every scan
            with _lock:
                for copy, _ in private:
                    _known().setdefault(copy["id"], [0, 0, 0])[2] = int(time.time())
        _save()
        library.touch()
        store.log(f"Achievements: asked Steam about {done} of {len(todo)} games." + (f" {len(private)} are private on Steam." if done and private else "")
                  + (f" Stopped: {problem[0]}" if problem else ""),
                  "warn" if problem else "info")
        return done
    finally:
        _syncing.release()


def _save() -> None:
    with _lock:
        store.save(SUMMARY, dict(_known()), compact=True)


def sync_in_background() -> None:
    def run():
        try:
            sync()
        except Exception as exc:
            store.log(f"Achievements: {exc.__class__.__name__}: {exc}", "error")
    threading.Thread(target=run, name="achievements", daemon=True).start()


def ask_again(copy: dict, wait: float = 0) -> None:
    """One game, now (in the background): its page was opened, or you just stopped playing."""
    if copy["store"] != "steam" or copy["id"] in _asking or not accounts.steam():
        return
    _asking.add(copy["id"])

    def run():
        try:
            time.sleep(wait)
            login = _login()
            if login:
                _fetch(copy, *login)
                _save()
        except steamweb.SteamError as exc:
            store.log(f"Achievements of {copy['name']}: {exc}", "warn")
        except Exception as exc:
            store.log(f"Achievements of {copy['name']}: {exc.__class__.__name__}: {exc}", "error")
        finally:
            _asking.discard(copy["id"])
            library.touch()
    threading.Thread(target=run, name="achievements-one", daemon=True).start()


# ------------------------------------------------------------------ GOG Galaxy
def _from_galaxy(keys: list[str]) -> list[dict]:
    if not keys:
        return []
    with gamescan.galaxy_db(max_age=300) as con:
        if not con:
            return []
        marks = ",".join("?" * len(keys))
        best = gamescan.maybe(con, "SELECT gameReleaseKey FROM UserAchievements WHERE gameReleaseKey IN (" + marks + ") "
                              "GROUP BY gameReleaseKey ORDER BY SUM(isUnlocked) DESC, COUNT(*) DESC, gameReleaseKey LIMIT 1", *keys)
        if not best:
            return []
        rows = gamescan.maybe(con, """
            SELECT MAX(l.name), MAX(l.description), MAX(u.isUnlocked), MAX(u.unlockTime), a.isVisible, a.imageUnlockedUrl, a.imageLockedUrl, a.rarity
            FROM UserAchievements u
            JOIN Achievements a ON a.gameReleaseKey = u.gameReleaseKey AND a.apikey = u.apikey
            LEFT JOIN LocalizedAchievements l ON l.gameReleaseKey = u.gameReleaseKey AND l.apikey = u.apikey
            WHERE u.gameReleaseKey = ? GROUP BY u.apikey""", best[0][0])
    return [{"name": gamescan.clean(name) or "Achievement", "text": gamescan.clean(text), "got": (gamescan._when(when) or 1) if got else 0,
             "hidden": not visible, "on": str(on or ""), "off": str(off or ""), "share": round(share, 1) if share else None}
            for name, text, got, when, visible, on, off, share in rows]


# ------------------------------------------------------------------ for a game's page
def of(copy: dict) -> dict:
    """{"list": [...], "asking": bool}: the earned ones first (newest on top), then the easiest."""
    found = []
    if _appid(copy):
        with _lock:
            asked = (_known().get(copy["id"]) or [0, 0, 0])[2]
        found = store.load(f"{FOLDER}/steam_{_appid(copy)}.json").get("list") or [] if asked else []
        if time.time() - asked > FRESH:
            ask_again(copy)
    found = found or _from_galaxy(copy["galaxy"])
    found = sorted(found, key=lambda a: (not a["got"], -a["got"], -(a["share"] or 0), a["name"]))
    return {"list": [{**{k: a[k] for k in ("name", "text", "got", "hidden", "share")},
                      "picture": _picture(a["on"] if a["got"] else a["off"] or a["on"])} for a in found],
            "asking": copy["id"] in _asking}


# ------------------------------------------------------------------ their pictures
def _picture(address: str) -> str:
    if not address:
        return ""
    name = hashlib.sha1(address.encode()).hexdigest()
    _pictures[name] = address
    return f"/picture/{name}.webp"


def picture_file(name: str) -> str | None:
    """Fetch a picture the first time it's shown; after that it's on this PC. None: there isn't one."""
    file = paths.DATA_DIR / "pictures" / f"{name}.webp"
    if file.exists():
        return file.name
    address = _pictures.get(name)
    if not address:
        return None
    try:
        moved = address.replace("steamcdn-a.akamaihd.net/steamcommunity/public/", "shared.akamai.steamstatic.com/community_assets/")
        data = covers.picture(moved) or (covers.picture(address) if moved != address else None)
        if not data:
            return None
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            small = im.convert("RGBA")
            small.thumbnail((96, 96))
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_name(f"{name}.{threading.get_ident()}.tmp")
        small.save(tmp, "WEBP", quality=85)
        tmp.replace(file)
    except (covers.Offline, OSError, ValueError):
        return None
    return file.name


# ------------------------------------------------------------------ what a game is about
def about(copies: list[dict]) -> dict:
    """Description, year, makers and kinds, as far as GOG Galaxy knows."""
    keys = [k for c in copies for k in c["galaxy"]]
    out = {"text": "", "year": 0, "makers": [], "kinds": []}
    if not keys:
        return out
    with gamescan.galaxy_db(max_age=300) as con:
        rows = gamescan.maybe(con, "SELECT gp.releaseKey, t.type, gp.value FROM GamePieces gp JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId "
                              "WHERE t.type IN ('summary', 'meta') AND gp.releaseKey IN (" + ",".join("?" * len(keys)) + ")", *keys) if con else []
    for _, kind, value in sorted(rows, key=lambda r: keys.index(r[0])):
        v = gamescan._json(value)
        if kind == "summary":
            out["text"] = out["text"] or str(v.get("summary") or "").strip()
        else:
            when = v.get("releaseDate")
            out["year"] = out["year"] or (time.gmtime(when).tm_year if isinstance(when, (int, float)) and when > 0 else 0)
            out["makers"] = out["makers"] or [str(x) for x in v.get("developers") or []][:3]
            out["kinds"] = out["kinds"] or [str(x) for x in v.get("genres") or []][:4]
    return out
