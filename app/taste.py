"""What kind of game each one is, and which games you own but hardly played you might like.

The kinds, themes and review scores come from GOG Galaxy's list on this PC. Everything is worked out
here: nothing about what you play is sent anywhere. Without Galaxy there are no kinds and no suggestions.
"""

from __future__ import annotations

import math
import re
import threading
import time
from collections import Counter

import gamescan
import names
import store

KINDS_FILE = "kinds.json"     # saved, so they're there before the first scan
HARDLY, PLAYED = 60, 60       # minutes: under this is "hardly played", from this it says something about your taste
MANY, PER_REASON = 24, 3
JUST_PLAYED = 30              # days: a game you only just started needs no suggesting
CLOSE = 0.55                  # how alike two games must be before one is the reason for the other
_NOT_A_GAME = re.compile(r"\b(pts|staging|test|beta|demo|playtest|trial|benchmark|server)\b", re.I)
_AGAIN = re.compile(r"\b(enhanced|definitive|complete|gold|goty|ultimate|deluxe|remastered|anniversary|directors cut|director s cut|"
                    r"\d+ year celebration|game of the year)( edition)?$")

_lock = threading.Lock()
_kinds: dict[str, list] | None = None


def _known() -> dict[str, list]:
    global _kinds
    with _lock:
        if _kinds is None:
            _kinds = store.load(KINDS_FILE)
        return _kinds


def _keys(copies: list[dict]) -> list[str]:
    return [k for c in copies for k in (*c["galaxy"], *([c["id"].replace(":", "_", 1)] if c["store"] == "steam" else []))]


def learn(games: list[dict]) -> bool:
    """Read the kinds of your games again. True if something changed."""
    global _kinds
    mine = {k for g in games for k in _keys(g["copies"])}
    try:
        with gamescan.galaxy_db(max_age=600) as con:
            rows = gamescan.maybe(con, "SELECT gp.releaseKey, gp.value FROM GamePieces gp JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId "
                                  "WHERE t.type = 'meta'") if con else []
    except (OSError, gamescan.sqlite3.Error):  # Galaxy's list can't be read just now: keep the kinds we know
        return False
    found = {}
    for key, value in rows:
        v = gamescan._json(value) if key in mine else {}
        genres, themes = ([str(x) for x in v.get(w) or []] for w in ("genres", "themes"))
        if genres or themes:
            score = v.get("criticsScore")
            found[key] = [genres, themes, round(score) if isinstance(score, (int, float)) else 0]
    if not found or found == _known():  # Galaxy gone or busy: keep what was known
        return False
    with _lock:
        _kinds = found
    store.save(KINDS_FILE, found, compact=True)
    return True


def of(copies: list[dict]) -> list:
    """[genres, themes, score of 0 to 100 or 0]"""
    known = _known()
    return next((known[k] for k in _keys(copies) if k in known), [[], [], 0])


def _same_game(name: str) -> str:
    """Also the same for a remaster: if you played one, the other needs no suggesting."""
    k = names.key(name)
    while _AGAIN.sub("", k).strip() not in ("", k):
        k = _AGAIN.sub("", k).strip()
    return k


def _series(name: str) -> str:
    """"Far Cry 4" -> "far cry". The first two words are enough to know a series by."""
    return " ".join(names.norm(name).removeprefix("the ").split()[:2])


def words(kind: str) -> str:
    """"Role-playing (RPG)" -> "role-playing"."""
    return re.sub(r"\s*\(.*\)", "", kind).lower()


def suggest(games: list[dict], dismissed: set[str], now: float = 0) -> tuple[dict[str, dict], list[str]]:
    """games as library.view() makes them, with "tags" and "score". Returns {game id: {"rank", "why"}} and your three main kinds."""
    now = now or time.time()
    tagged = [g for g in games if g["tags"]]
    often = Counter(t for g in tagged for t in g["tags"])
    rare = {t: math.log(len(tagged) / n) + .05 for t, n in often.items()}  # "Open world" says more than "Action"

    def unit(tags: dict[str, float]) -> dict[str, float]:
        length = math.sqrt(sum(a * a for a in tags.values())) or 1
        return {t: a / length for t, a in tags.items()}

    def alike(a: dict, b: dict) -> float:
        return sum(v * b.get(t, 0) for t, v in a.items())

    vec = {g["id"]: unit({t: rare[t] for t in g["tags"]}) for g in tagged}
    taste, played = Counter(), []
    for g in tagged:
        if g["minutes"] >= PLAYED:
            years = (now - g["last_played"]) / 86400 / 365 if g["last_played"] else 5
            weight = math.log2(1 + g["minutes"] / 60) * (3 if years < .5 else 2 if years < 1.5 else 1)
            played.append((g, weight))
            for t, a in vec[g["id"]].items():
                taste[t] += weight * a
    if len(played) < 3:  # too little to go on
        return {}, []
    taste = unit(taste)
    done = {_same_game(g["name"]) for g in games if g["minutes"] >= PLAYED}

    def fits(g: dict) -> bool:
        got = g["achieved"]
        return (len(g["tags"]) > 1 and not g["console"] and not g["hidden"] and g["id"] not in dismissed and g["minutes"] < HARDLY
                and not (g["last_played"] and (not g["minutes"] or now - g["last_played"] < JUST_PLAYED * 86400))  # played, but nobody knows how long
                and not (got and got[1] and got[0] / got[1] >= .2)
                and not _NOT_A_GAME.search(g["name"]) and _same_game(g["name"]) not in done)

    def fit(g: dict) -> float:
        return alike(vec[g["id"]], taste) * (.6 + .4 * (g["score"] or 60) / 100)

    out, seen, reasons = {}, set(), Counter()
    for g in sorted((g for g in tagged if fits(g)), key=lambda g: (-fit(g), g["name"])):
        same = _same_game(g["name"])
        if same in seen:
            continue
        near, _, because = max(((alike(vec[g["id"]], vec[p["id"]]) * (1.5 if _series(p["name"]) == _series(g["name"]) else 1), w, p) for p, w in played),
                               key=lambda x: x[0] * x[1] ** .2)
        # Without a game that's really like it, say which kinds you like in it
        why = f"Because of {because['name']}" if near >= CLOSE else ", ".join(
            words(t) for t in sorted(g["tags"], key=lambda t: -vec[g["id"]][t] * taste.get(t, 0))[:2]).capitalize()
        if reasons[why] >= PER_REASON:
            continue
        seen.add(same)
        reasons[why] += 1
        out[g["id"]] = {"rank": len(out) + 1, "why": why}
        if len(out) == MANY:
            break
    return out, [words(t) for t, _ in sorted(taste.items(), key=lambda x: -x[1])[:3]]
