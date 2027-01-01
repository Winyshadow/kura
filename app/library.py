"""The game library: the last scan (saved, so it shows at once), rescans, favourites and hidden games.

A *copy* is one game at one store. A *game* is what the page shows as one card: one or more
copies, because the same game can be owned at two stores.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from urllib.parse import quote

import accounts
import ea
import gamepass
import gamescan
import goglog
import names
import paths
import questions
import signin
import steamscan
import steamweb
import store
import ubisoftpc
import ubisoftweb
import window

STORES = {"steam": "Steam", "epic": "Epic", "gog": "GOG", "ea": "EA", "ubisoft": "Ubisoft", "xbox": "Xbox",
          "battlenet": "Battle.net", "rockstar": "Rockstar", "riot": "Riot", "amazon": "Amazon", "psn": "PlayStation"}
ORDER = list(STORES)
ACCOUNT = "steam_account"  # what Steam says you own, next to what the readers find on this PC
READERS = [*gamescan.READERS]
READERS.insert(READERS.index("steam") + 1, ACCOUNT)
UBISOFT = "ubisoft_account"  # the same for Ubisoft
READERS.insert(READERS.index("galaxy"), UBISOFT)
SYNC_EVERY = 86400         # ask Steam once a day, or when Rescan is pressed

_lock = threading.RLock()
_scanning = threading.Lock()
_state = {"raw": {}, "games": [], "scanned_at": 0, "synced_at": 0, "scanning": False, "errors": {}, "steam_error": "",
          "ubisoft_at": 0, "ubisoft_error": "", "rev": 0}
_installing: dict[str, float] = {}  # copies that are being installed -> since when K.U.R.A. watches them
_asked_here: set[str] = set()       # those whose Install button was pressed here, until they're done
_uninstalling: dict[str, float] = {}  # the same for copies you asked to uninstall
_come_back: set[str] = set()        # those whose Install button was pressed here, until the store has started on them
_boot = int(time.time())  # so a page left open notices that K.U.R.A. restarted


# ------------------------------------------------------------------ copies and games
def _folder(path: str) -> str:
    return os.path.normcase(os.path.normpath(path)) if path else ""


def _ids(e: dict) -> list[str]:
    return [f"{e['store']}:{i}" for i in (e["id"], *(e.get("also") or []))]


def merge_copies(raw: dict[str, list[dict]]) -> list[dict]:
    """One entry per game per store. The same copy is often found by two readers (GOG Galaxy and
    the game's own launcher): the details of the more trusted one win, the rest fills the gaps."""
    copies: list[dict] = []
    by_id: dict[tuple, dict] = {}
    by_name: dict[tuple, list[dict]] = {}
    by_folder: dict[str, dict] = {}
    for reader in READERS:
        for e in raw.get(reader) or []:
            st, folder, name = e["store"], _folder(e.get("folder", "")), names.on_pc(e["name"])
            if not name or st not in STORES:
                continue
            there = by_folder.get(folder) if folder else None
            if there and there["store"] != st:
                continue  # an EA or Ubisoft game bought on Steam or Epic also lists itself: same install
            have = next((by_id[(st, i)] for i in (e["id"], *(e.get("also") or [])) if (st, i) in by_id), None)
            if st != "steam":
                name = names.without_maker(name) or name
            if not have and st != "steam":  # Steam's numbers are the same everywhere, and "Prey" is there twice
                have = next((c for c in by_name.get((st, name), []) if reader not in c["readers"]), None)
            if have:
                have["readers"].append(reader)
                have["ids"] = list(dict.fromkeys([*have["ids"], *_ids(e)]))
                have["minutes"] = max(have["minutes"], e.get("minutes") or 0)
                have["achieved"] = max(have["achieved"] or [0, 0], e.get("achieved") or [0, 0]) if have["achieved"] or e.get("achieved") else None
                have["galaxy"] = have["galaxy"] + (e.get("galaxy") or [])
                have["folder"] = have["folder"] or (e.get("folder") or "" if e["installed"] else "")
                if have["guessed"] and not e.get("guessed"):
                    have["name"], have["guessed"] = e["name"], False
                have["last_played"] = max(have["last_played"], e.get("last_played") or 0)
                have["cover_url"] = have["cover_url"] or e.get("cover_url") or ""
                have["installing"] = have["installing"] or bool(e.get("installing"))
                if e["installed"]:
                    have["launch"] = have["launch"] or e.get("launch")
                    have["uninstall"] = have["uninstall"] or e.get("uninstall")
            else:
                have = {"id": f"{st}:{e['id']}", "ids": _ids(e), "store": st, "name": e["name"],
                        "installed": bool(e["installed"]), "last_played": e.get("last_played") or 0,
                        "launch": e.get("launch"), "installing": bool(e.get("installing")), "install": None, "uninstall": e.get("uninstall"),
                        "cover_url": e.get("cover_url") or "", "readers": [reader], "folder": e.get("folder") or "" if e["installed"] else "",
                        "minutes": e.get("minutes") or 0, "achieved": e.get("achieved"), "galaxy": list(e.get("galaxy") or []),
                        "console": bool(e.get("console")), "guessed": bool(e.get("guessed"))}
                copies.append(have)
                by_name.setdefault((st, name), []).append(have)
            for i in (e["id"], *(e.get("also") or [])):
                by_id.setdefault((st, i), have)
            if folder and e["installed"]:
                by_folder.setdefault(folder, have)
    if raw.get(UBISOFT):  # you're signed in, so GOG Galaxy's old list has nothing to add to what Ubisoft says
        copies = [c for c in copies if c["store"] != "ubisoft" or c["readers"] != ["galaxy"]]
    # The same for EA, once the EA app has shown its whole library: started by a Steam game, it may name only a few
    old = [c for c in copies if c["store"] == "ea" and c["readers"] == ["galaxy"]]
    whole = 2 * sum(c["store"] == "ea" and "ea" in c["readers"] for c in copies) >= len(old)
    gone = {c["id"] for c in old if whole or any(ea.ended(i.split(":", 1)[1]) for i in c["ids"])}
    copies = [c for c in copies if c["id"] not in gone]
    for c in copies:
        if c["installed"]:
            c["installing"] = False
        else:
            c["install"] = how_to_install(c)
    return copies


def how_to_install(c: dict) -> dict | None:
    """What the Install button opens. The store's launcher asks first, or shows the game's
    page with its own Install button (Xbox). GOG Galaxy starts at once, so for that one K.U.R.A. asks: see launch.py."""
    st, numbers = c["store"], [i.split(":", 1)[1] for i in c["ids"]]
    gid = numbers[0]
    safe = quote(gid, safe="")
    if st == "steam":
        return {"url": f"steam://install/{safe}"}
    if st == "epic":
        return {"url": f"com.epicgames.launcher://apps/{safe}?action=install"}
    if st == "gog" and gid.isdigit():
        return {"gog": gid}  # which way depends on whether Galaxy is here: see launch.py
    if st == "ea":
        number = ea.number(numbers)
        return {"url": f"origin2://game/launch?offerIds={quote(number, safe='')}", "ea": number} if number else {"url": "origin2://library/open", "library": True}
    if st == "ubisoft":  # GOG Galaxy has another kind of number for newer ones, which Ubisoft Connect doesn't open
        number = next((i for i in numbers if i.isdigit()), "")
        return {"url": f"uplay://install/{number}"} if number else None
    if st == "xbox" and gid.isdigit():
        return {"xbox": gid}  # looked up in Microsoft's store when it's needed
    if st == "amazon":
        return {"url": f"amazon-games://install/{safe}"}
    return None


def group(copies: list[dict]) -> list[list[dict]]:
    """Copies of the same game, together. Within one store only if the names are exactly the same: some stores
    list a game twice. Never on Steam, which really has two games called "Prey"."""
    groups: list[list[dict]] = []
    by_key: dict[str, list[list[dict]]] = {}

    def join(c: dict, keys) -> bool:
        for k in keys:
            for g in by_key.get(k, []):
                if all(o["store"] != c["store"] or (c["store"] != "steam" and names.norm(o["name"]) == names.norm(c["name"])) for o in g):
                    g.append(c)
                    return True
        return False

    # Longest names first, so "Tom Clancy's Rainbow Six Siege" is there when "Rainbow Six Siege" comes
    for c in sorted(copies, key=lambda c: (-len(names.key(c["name"]).split()), ORDER.index(c["store"]), c["id"])):
        k = names.key(c["name"])
        if join(c, [k]):
            continue
        g = [c]
        groups.append(g)
        by_key.setdefault(k, []).append(g)
        if names.without_maker(k):
            by_key.setdefault(names.without_maker(k), []).append(g)
    return groups


def build(raw: dict[str, list[dict]]) -> list[dict]:
    """The games for the page, without what's personal (favourites, hidden and starts are added by view())."""
    games = []
    for g in group(merge_copies(raw)):
        g.sort(key=lambda c: (not c["installed"], not (c["launch"] or c["install"]), ORDER.index(c["store"])))
        games.append({"id": min(c["id"] for c in g), "name": g[0]["name"], "copies": g})
    games.sort(key=lambda g: _sort_name(g["name"]))
    return games


def _sort_name(name: str) -> str:
    n = names.norm(name)
    return n[4:] if n.startswith("the ") else n


# ------------------------------------------------------------------ what the page gets
def view() -> dict:
    import achievements
    import covers
    import launch
    import playtime
    import radar
    import taste
    here = {st: launch.launcher_here(st) for st in STORES}
    u, own, now_playing, trophies = store.user(), playtime.times(), playtime.playing(), achievements.counts()
    favourites, hidden, launched = u["favourites"], u["hidden"], u["launched"]
    collections = [(cid, set(c["games"])) for cid, c in u["collections"].items()]
    in_pass = gamepass.games() if u["settings"]["game_pass"] else set()
    asked = waiting()
    with _lock:
        games, meta = _state["games"], {k: _state[k] for k in ("scanned_at", "scanning", "errors")}
        listed = len(_state["raw"].get("galaxy") or [])  # how many games GOG Galaxy shows
        rev = revision()
    out = []
    for g in games:
        copies = []
        for c in g["copies"]:
            mine = [own[i] for i in c["ids"] if i in own]
            last = max([c["last_played"], *(launched.get(i, 0) for i in c["ids"]), *(m[1] for m in mine)])
            timed = sum(m[0] for m in mine) // 60
            # GOG Galaxy lists every Xbox game you ever played, also from Game Pass, and can't say which are yours
            played_only = c["store"] == "xbox" and c["readers"] == ["galaxy"] and not any(i in u["owned"] for i in c["ids"])
            has_pass = played_only and any(i.split(":", 1)[1] in in_pass for i in c["ids"])
            copies.append({"id": c["id"], "store": c["store"], "name": c["name"], "installed": c["installed"],
                           "can_launch": bool(c["launch"]), "can_install": bool(c["install"]), "can_uninstall": c["installed"] and bool(c["uninstall"]),
                           "installing": c["installing"] or c["id"] in asked, "maybe": played_only and not has_pass, "pass": has_pass, "console": c["console"], "last_played": last,
                           # the store's own count already has what K.U.R.A. timed in it, so never add them up
                           "minutes": max(c["minutes"], timed), "timed_here": timed > c["minutes"],
                           "achieved": trophies.get(c["id"]) or c["achieved"], "playing": c["id"] in now_playing})
        # The first copy is the one the card shows and the button uses: an installed one, else one that can be
        # installed on this PC. Steam wins when there's a choice; after those a console copy, then one that may not be yours.
        copies.sort(key=lambda c: (c["maybe"], c["console"], not c["installed"], not c["installing"], not (c["can_launch"] or c["can_install"]),
                                   not c["installed"] and not (c["can_install"] and here[c["store"]]), c["store"] != "steam", -c["last_played"]))
        ids = [i for c in g["copies"] for i in c["ids"]]
        genres, themes, score = taste.of(g["copies"])
        out.append({"id": g["id"], "kinds": genres, "themes": themes, "score": score, "in": [cid for cid, has in collections if has & set(ids)],
                    "dismissed": any(i in u["not_interested"] for i in ids), "name": g["name"], "sort": _sort_name(g["name"]), "copies": copies,
                    "installed": any(c["installed"] for c in copies), "console": all(c["console"] for c in copies),
                    "maybe": all(c["maybe"] for c in copies), "said_owned": any(i in u["owned"] for i in ids),
                    "minutes": sum(c["minutes"] for c in copies), "playing": any(c["playing"] for c in copies),
                    "favourite": any(i in favourites for i in ids), "hidden": any(i in hidden for i in ids),
                    "drops": radar.drops_now(g["copies"]),
                    "last_played": max(c["last_played"] for c in copies),
                    "cover": next((u for u in (covers.url(c["id"]) for c in g["copies"]) if u), "")})
    suggested, likes = taste.suggest([{**g, "tags": [*g["kinds"], *g["themes"]], "achieved": best_achieved(g["copies"])} for g in out],
                                     {g["id"] for g in out if g["dismissed"] or g["maybe"]})
    for g in out:
        g["suggested"] = suggested.get(g["id"])
        del g["score"]
    return {"rev": rev, "games": out, "likes": likes, "collections": [{"id": cid, "name": c["name"]} for cid, c in u["collections"].items()], "stores": STORES, "steam": _steam_view(), "ubisoft": _ubisoft_view(), "installs": installs(), "radar": radar.status(),
            "here": [st for st in STORES if here[st]], "galaxy": listed, **meta}


def best_achieved(copies: list[dict]) -> list | None:
    """Of the copy you got furthest with."""
    return max((c["achieved"] for c in copies if c["achieved"] and c["achieved"][1]), key=lambda a: a[0] / a[1], default=None)


def _steam_view() -> dict:
    """The Steam account, for Settings. The key itself never goes to the page."""
    a, here = accounts.steam(), steamscan.users()
    with _lock:
        return {"connected": bool(a), "name": a["name"] if a else "", "here": here[0]["name"] if here else "",
                "owned": len(_state["raw"].get(ACCOUNT) or []) if a else 0,
                "synced_at": _state["synced_at"], "error": _state["steam_error"] if a else ""}


def _ubisoft_view() -> dict:
    a = accounts.get("ubisoft")
    with _lock:
        return {"connected": bool(a), "name": a["name"] if a else "", "waiting": signin.busy(), "owned": len(_state["raw"].get(UBISOFT) or []) if a else 0,
                "synced_at": _state["ubisoft_at"], "error": _state["ubisoft_error"]}


def revision() -> str:
    return f"{_boot}.{_state['rev']}"


def touch() -> None:
    """Something changed that the page should fetch."""
    with _lock:
        _state["rev"] += 1


def status() -> dict:
    with _lock:
        return {"rev": revision(), "scanning": _state["scanning"]}


def games() -> list[dict]:
    with _lock:
        return _state["games"]


def find_game(game_id: str) -> dict | None:
    """By the id of the game or of any of its copies: a game's own id can change when a copy comes in."""
    return next((g for g in games() if g["id"] == game_id), None) or next(
        (g for g in games() if any(game_id in c["ids"] for c in g["copies"])), None)


def find_copy(copy_id: str) -> dict | None:
    return next((c for g in games() for c in g["copies"] if copy_id in c["ids"]), None)


# ------------------------------------------------------------------ changes
def mark(what: str, game_id: str, on: bool) -> bool:
    """what: "favourites", "hidden", "not_interested" or "owned"."""
    g = find_game(game_id)
    if not g:
        return False
    ids = [i for c in g["copies"] for i in c["ids"]]
    with store.edit_user() as u:
        for i in ids:  # every copy, so it stays marked when you move it to another store
            if on:
                u[what][i] = u[what].get(i) or int(time.time())
            else:
                u[what].pop(i, None)
    touch()
    return True


# ---- your own collections
_deleted: dict[str, dict] = {}  # for Undo


def _free_name(u: dict, name: str, but: str = "") -> str:
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise ValueError("Give it a name first.")
    if any(c["name"].lower() == name.lower() for cid, c in u["collections"].items() if cid != but):
        raise ValueError(f"You already have a collection called {name}.")
    return name


def new_collection(name: str) -> str:
    with store.edit_user() as u:
        cid = secrets.token_hex(4)
        u["collections"][cid] = {"name": _free_name(u, name), "games": {}}
    touch()
    return cid


def rename_collection(cid: str, name: str) -> None:
    with store.edit_user() as u:
        _collection(u, cid)["name"] = _free_name(u, name, cid)
    touch()


def delete_collection(cid: str) -> None:
    """Only the collection: the games in it stay in the library."""
    with store.edit_user() as u:
        _deleted[cid] = _collection(u, cid)
        del u["collections"][cid]
    touch()


def restore_collection(cid: str) -> None:
    if cid not in _deleted:
        raise ValueError("That collection can't be brought back any more.")
    with store.edit_user() as u:
        u["collections"][cid] = {**_deleted[cid], "name": _free_name(u, _deleted[cid]["name"])}
    del _deleted[cid]
    touch()


def collect(cid: str, game_id: str, on: bool) -> None:
    g = find_game(game_id)
    if not g:
        raise ValueError("That game isn't in the library any more.")
    with store.edit_user() as u:
        games = _collection(u, cid)["games"]
        for i in (i for c in g["copies"] for i in c["ids"]):
            if on:
                games.setdefault(i, int(time.time()))
            else:
                games.pop(i, None)
    touch()


def _collection(u: dict, cid: str) -> dict:
    if cid not in u["collections"]:
        raise ValueError("That collection isn't there any more.")
    return u["collections"][cid]


def launched(copy_id: str) -> None:
    with store.edit_user() as u:
        u["launched"][copy_id] = int(time.time())
    touch()


# ------------------------------------------------------------------ saved list and scanning
def load_saved() -> None:
    """The list from last time, so the window opens with your games in it."""
    try:
        saved = store.load(store.LIBRARY_FILE)
        raw = saved.get("raw") or {}
        games = build(raw)
    except Exception as exc:  # it's only a saved scan: never let it stop K.U.R.A. from starting
        store.log(f"Couldn't use the saved game list ({exc}); scanning afresh.", "warn")
        raw, saved, games = {}, {}, []
    with _lock:
        _state.update(raw=raw, games=games, scanned_at=saved.get("scanned_at") or 0, synced_at=saved.get("synced_at") or 0, ubisoft_at=saved.get("ubisoft_at") or 0)
        _state["rev"] += 1


def _put(found: dict[str, list[dict]], **more) -> bool:
    """Replace what these readers found (the others keep theirs), and save. True if the games changed."""
    with _lock:
        raw = {k: v for k, v in {**_state["raw"], **found}.items() if v is not None}
        games = build(raw)
        changed = games != _state["games"]
        _state.update(raw=raw, games=games, **more)
        _state["rev"] += 1
        store.save(store.LIBRARY_FILE, {**{k: _state[k] for k in ("scanned_at", "synced_at", "ubisoft_at")}, "raw": raw}, compact=True)
    return changed


def scan() -> bool:
    """Look at every launcher on this PC again. False if a scan is already running."""
    if not _scanning.acquire(blocking=False):
        return False
    try:
        with _lock:
            _state["scanning"] = True
        started = time.time()
        found, errors = gamescan.scan_all()  # a reader that couldn't look keeps what it found last time
        changed = _put(found, scanned_at=int(time.time()), errors=errors)
        store.log(f"Scan: {len(_state['games'])} games in {time.time() - started:.1f} s"
                  + ("" if changed else ", nothing new")
                  + "".join(f"; {k} failed ({v})" for k, v in errors.items()))
        _follow()
    finally:
        with _lock:
            _state["scanning"] = False
            _state["rev"] += 1
        _scanning.release()
    return True


# ------------------------------------------------------------------ your Steam account
def connect_steam(key: str, profile: str) -> int:
    """Try the key, and keep it only if Steam answers with games. Raises steamweb.SteamError."""
    steam_id, name = steamweb.find_profile(key, profile)
    owned = steamweb.owned_games(key, steam_id)
    accounts.connect("steam", steam_id, name, key)
    _put({ACCOUNT: owned}, synced_at=int(time.time()), steam_error="")
    store.log(f"Steam connected: {len(owned)} games owned.")
    return len(owned)


def disconnect_steam() -> None:
    import achievements
    accounts.disconnect("steam")
    achievements.forget()
    _put({ACCOUNT: None}, synced_at=0, steam_error="")
    store.log("Steam disconnected.")


def sync_steam(force: bool = False) -> None:
    """Ask Steam again which games you own. If that fails, the list stays as it was."""
    a = accounts.steam()
    if not a or (not force and time.time() - _state["synced_at"] < SYNC_EVERY):
        return
    try:
        key = accounts.unprotect(a["secret"])
        if not key:
            raise steamweb.SteamError("Your Steam key was saved on another PC or Windows account. Unlink it under Details, then link it again.")
        owned = steamweb.owned_games(key, a["id"])
    except steamweb.SteamError as exc:
        store.log(f"Steam account: {exc}", "warn")
        with _lock:
            _state["steam_error"] = str(exc)
        return touch()
    with _lock:
        if accounts.steam() == a:  # not disconnected in the meantime
            _put({ACCOUNT: owned}, synced_at=int(time.time()), steam_error="")
            store.log(f"Steam account: {len(owned)} games owned.")


# ------------------------------------------------------------------ your Ubisoft account
def connect_ubisoft() -> None:
    """Open the sign-in window; what comes of it shows in Settings."""
    if signin.busy():
        return

    def wait():
        with _lock:
            _state["ubisoft_error"] = ""
        try:
            given = signin.ask("ubisoft")
            if given:
                _ubisoft_games(ubisoftweb.signed_in(given))
        except Exception as exc:
            _ubisoft_trouble(exc)
        touch()
    threading.Thread(target=wait, name="ubisoft", daemon=True).start()
    time.sleep(0.3)  # so the page hears at once that the window is opening
    touch()


def _ubisoft_games(who: dict) -> None:
    """Ask with a fresh sign-in, and keep only the code for the next one."""
    accounts.connect("ubisoft", who["id"], who["name"], who["stay"])  # first: each code works once
    with _lock:
        known = {i: e["name"] for e in _state["raw"].get("galaxy") or [] if e["store"] == "ubisoft" for i in (e["id"], *(e.get("also") or []))}
    owned = ubisoftweb.owned_games(who["ticket"], who["session"], known)
    with _lock:
        if accounts.get("ubisoft"):  # not disconnected in the meantime
            _put({UBISOFT: owned}, ubisoft_at=int(time.time()), ubisoft_error="")
            store.log(f"Ubisoft account: {len(owned)} games owned" + ("." if who["stay"] else "; it didn't give a code to stay signed in."))


def _ubisoft_trouble(exc: Exception) -> None:
    if not isinstance(exc, ubisoftweb.UbisoftError):
        store.log(f"Ubisoft account: {exc.__class__.__name__}", "error")  # never its text: that could have a code in it
        exc = "Something went wrong with Ubisoft's list. Your games stay as they were."
    else:
        store.log(f"Ubisoft account: {exc}", "warn")
    with _lock:
        _state["ubisoft_error"] = str(exc)
    touch()


def sync_ubisoft(force: bool = False) -> None:
    a = accounts.get("ubisoft")
    if not a or signin.busy() or (not force and time.time() - _state["ubisoft_at"] < SYNC_EVERY):
        return
    try:
        who = ubisoftweb.renew(accounts.unprotect(a["secret"]))
        _ubisoft_games({**who, "id": a["id"], "name": a["name"]})
    except Exception as exc:
        _ubisoft_trouble(exc)


def disconnect_ubisoft() -> None:
    accounts.disconnect("ubisoft")
    _put({UBISOFT: None}, ubisoft_at=0, ubisoft_error="")
    store.log("Ubisoft disconnected.")


# ------------------------------------------------------------------ public lists: EA's numbers, Game Pass
def sync_ea() -> None:
    with _lock:
        galaxy = [e["id"] for e in _state["raw"].get("galaxy") or [] if e["store"] == "ea"]
    if ea.learn(galaxy):
        _put({"ea": ea.games()})


def look_up_game_pass() -> None:
    def ask():
        if store.user()["settings"]["game_pass"] and gamepass.learn():
            touch()
    threading.Thread(target=ask, name="game-pass", daemon=True).start()


# ------------------------------------------------------------------ installs
LOOK_EVERY, LOOK_SLOWLY = 2, 10  # while a store shows that something moves, and otherwise
QUIET_AFTER = 180
SAYS_INSTALLING = ("steam", "epic", "ea", "gog", "ubisoft")  # these also show that they're still busy; the others only when they're done
LOOK_WITH = {"steam": ("steam",), "epic": ("epic",), "xbox": ("xbox",), "ea": ("programs", "ea"), "gog": ("gog", "programs", "gog_log")}  # the others: their own reader and Windows' list
NOT_STARTED_AFTER, GIVE_UP_AFTER = 15 * 60, 24 * 3600


def watch_install(copy_id: str, question: questions.Question | None = None) -> None:
    """Keep an eye on the store's own files, so the card changes to Launch by itself when it's done."""
    with _lock:
        _come_back.add(copy_id)
        _asked_here.add(copy_id)
    _watch_too([copy_id])
    if question:
        threading.Thread(target=_wait_for_answer, args=(copy_id, question), name="answer", daemon=True).start()
    touch()


def _wait_for_answer(copy_id: str, question: questions.Question) -> None:
    """Come back once the store's question is gone, whatever you answered. A store may ask a second one right after."""
    answered, until = questions.Answered(), time.time() + NOT_STARTED_AFTER
    while time.time() < until and (copy_id in _installing or copy_id in _uninstalling):
        if answered.tell(question.open(), time.time()):
            until = time.time() + 20
            with _lock:
                _come_back.discard(copy_id)
            _to_the_front(copy_id.split(":")[0], "has its answer")
        time.sleep(0.4)


def _to_the_front(st: str, why: str) -> None:
    store.log(f"{STORES[st]} {why}; " + ("K.U.R.A. came back to the front." if window.take_over_from(questions.PROGRAMS.get(st, set())) else "K.U.R.A. stayed where it was."))


def _follow() -> None:
    """Also what was started in the store itself, or before K.U.R.A. was restarted."""
    busy = [c["id"] for g in games() for c in g["copies"] if c["installing"] and c["store"] in SAYS_INSTALLING]
    if busy and not paths.DRY_RUN:
        _watch_too([i for i in busy if i not in _installing])


def _watch_too(copy_ids: list[str]) -> None:
    with _lock:
        running = bool(_installing)
        _installing.update({i: time.time() for i in copy_ids})
        start = bool(_installing) and not running
    if start:
        threading.Thread(target=_watch, name="installs", daemon=True).start()


def waiting() -> set[str]:
    """Copies you asked a store for that doesn't show how it's going, so K.U.R.A. can only wait."""
    with _lock:
        return {i for i in _installing if i.split(":")[0] not in SAYS_INSTALLING}


def stop_waiting(copy_id: str) -> None:
    with _lock:
        _installing.pop(copy_id, None)
        _come_back.discard(copy_id)
        _asked_here.discard(copy_id)
    touch()


def installs() -> dict[str, dict]:
    """How far each install is, as far as the stores say: copy id -> {"pct": 0 to 100 or None, "paused"}."""
    busy = {c["id"] for g in games() for c in g["copies"] if c["installing"]} | waiting()
    return {i: _progress(i) for i in sorted(busy)}


def _progress(copy_id: str) -> dict:
    if copy_id.startswith("steam:"):
        return steamscan.progress(copy_id.split(":", 1)[1])
    if copy_id.startswith("ea:"):
        return ea.progress([i.split(":", 1)[1] for i in (find_copy(copy_id) or {"ids": []})["ids"]])
    if copy_id.startswith("gog:"):
        return goglog.progress([i.split(":", 1)[1] for i in (find_copy(copy_id) or {"ids": []})["ids"]])
    if copy_id.startswith("ubisoft:"):
        return ubisoftpc.progress(next((i.split(":", 1)[1] for i in (find_copy(copy_id) or {"ids": []})["ids"] if i.split(":", 1)[1].isdigit()), ""))
    return {"pct": None, "paused": False}


def _look(stores: set[str]) -> None:
    """Read these stores' own files again."""
    wanted = {name for st in stores for name in LOOK_WITH.get(st, (st, "programs"))}
    found = {r: gamescan.READERS[r]() for r in gamescan.READERS if r in wanted}
    with _lock:
        if any(found[r] != _state["raw"].get(r) for r in found):
            _put(found)


def watch_uninstall(copy_id: str, question: questions.Question | None = None) -> None:
    """See when the store has removed it. You may still say no there, so the card doesn't change until it's gone."""
    with _lock:
        again = copy_id in _uninstalling
        _uninstalling[copy_id] = time.time()
        folder = (find_copy(copy_id) or {}).get("folder") or ""
    if question:
        threading.Thread(target=_wait_for_answer, args=(copy_id, question), name="answer", daemon=True).start()
    if not again:
        threading.Thread(target=_watch_uninstall, args=(copy_id, folder, question.before if question else set()), name="uninstall", daemon=True).start()


def _watch_uninstall(copy_id: str, folder: str = "", before: set[int] = frozenset()) -> None:
    while time.time() - _uninstalling[copy_id] < NOT_STARTED_AFTER:
        time.sleep(LOOK_EVERY)
        try:
            if is_gone(copy_id):
                if copy_id.startswith("ubisoft:"):  # first: it uses that window again, and shouldn't find it minimised then
                    _close_ubisofts_message(copy_id, folder, before)
                _to_the_front(copy_id.split(":")[0], f"has uninstalled {copy_id}")
                break
        except Exception as exc:  # a file the store is just writing: look again
            store.log(f"Uninstall: {exc.__class__.__name__}: {exc}", "warn")
    with _lock:
        _uninstalling.pop(copy_id, None)


def _close_ubisofts_message(copy_id: str, folder: str, before: set[int]) -> None:
    """Ubisoft Connect keeps a small window open to say it's done. Wait until it really is; and it has only one such
    window, so when it's also busy with another game, leave it alone."""
    if os.name != "nt" or paths.DRY_RUN:
        return
    for _ in range(30):
        if not (folder and os.path.exists(folder)):
            break
        time.sleep(1)
    for _ in range(5):
        time.sleep(LOOK_EVERY)
        with _lock:
            if any(i.startswith("ubisoft:") and i != copy_id for i in (*_uninstalling, *_installing)):
                return
        if ubisoftpc.close_message(before):
            store.log("Ubisoft's message that it's done was closed.")
            return


def is_gone(copy_id: str) -> bool:
    _look({copy_id.split(":")[0]})
    copy = find_copy(copy_id)
    return not copy or not copy["installed"]


def _watch() -> None:
    before, moved = None, time.time()
    while True:
        with _lock:
            now = [sorted(_installing), installs()]
            quick = any(c.split(":")[0] in SAYS_INSTALLING for c in _installing)
        if now != before:
            before, moved = now, time.time()
        time.sleep(LOOK_EVERY if quick and time.time() - moved < QUIET_AFTER else LOOK_SLOWLY)
        try:
            if not look_at_installs():
                return
        except Exception as exc:  # a file the store is just writing: look again
            store.log(f"Installs: {exc.__class__.__name__}: {exc}", "warn")


def look_at_installs() -> bool:
    """False when there's nothing left to wait for."""
    started, done = [], []
    with _lock:
        stores = {copy_id.split(":")[0] for copy_id in _installing}
    _look(stores)
    with _lock:
        for copy_id, since in list(_installing.items()):
            copy, waited = find_copy(copy_id), time.time() - since
            busy = copy_id.split(":")[0] not in SAYS_INSTALLING or (copy and copy["installing"])
            if copy and copy["store"] in questions.PROGRAMS and copy_id in _come_back and (copy["installed"] or copy["installing"]):
                started.append(copy["store"])
                _come_back.discard(copy_id)
            if copy and copy["installed"]:
                store.log(f"{STORES[copy['store']]} has installed {copy['name']}.")
                if copy["store"] == "ubisoft" and copy_id in _asked_here:
                    done.append((copy["name"], os.path.basename(copy["folder"].rstrip("/\\"))))
            if not copy or copy["installed"] or waited > (GIVE_UP_AFTER if busy else NOT_STARTED_AFTER):
                del _installing[copy_id]
                _come_back.discard(copy_id)
                _asked_here.discard(copy_id)
                _state["rev"] += 1
        left = bool(_installing)
        more = any(i.startswith("ubisoft:") for i in _installing)
    for st in started:  # you answered the store's question, so its window has done its job
        _to_the_front(st, "started installing")
    for called in done:
        _tidy_up_ubisoft(called, only_one=not more and len(done) == 1)
    return left


def _tidy_up_ubisoft(called: tuple[str, ...], only_one: bool) -> None:
    """Ubisoft Connect leaves the window of an install open, in front of everything or in the taskbar."""
    if os.name != "nt" or paths.DRY_RUN:
        return
    try:
        if ubisoftpc.wizards():
            _to_the_front("ubisoft", "is done")  # first, so closing it doesn't bring up something else
            if ubisoftpc.close_wizard(list(called), only_one):
                store.log(f"Ubisoft's window for {called[0]} was closed.")
    except Exception as exc:
        store.log(f"Ubisoft's window: {exc.__class__.__name__}: {exc}", "error")


def refresh(by_hand: bool = False) -> None:
    """Scan this PC, ask Steam if it's time, then look for kinds, new achievements and missing covers."""
    import achievements
    import covers
    import taste
    try:
        if scan():
            sync_steam(by_hand)
            sync_ubisoft(by_hand)
            sync_ea()
            look_up_game_pass()
            if taste.learn(games()):
                touch()
            achievements.sync_in_background()
            covers.fetch_missing()
    except Exception as exc:
        store.log(f"The scan stopped: {exc.__class__.__name__}: {exc}", "error")


def refresh_in_background(by_hand: bool = False) -> None:
    threading.Thread(target=refresh, args=(by_hand,), name="scan", daemon=True).start()


def scanned_ago() -> float:
    return time.time() - _state["scanned_at"]
