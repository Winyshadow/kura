"""The achievement hunt: which guide on Steam tells how to get the ones you miss.

Asked only when you open a hunt, through Steam's own service for programs, with your key. (Steam's
website refuses programs that read its guide pages.) What was read is kept in data/guides.
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from urllib.parse import quote

import accounts
import achievements
import covers
import library
import steamweb
import store

FOLDER = "guides"
NUMBERS = f"{FOLDER}/numbers.json"  # copy id -> [Steam's number or "", when asked], for games from other stores
FRESH = 30 * 86400                  # after this a hunt looks for new guides
MANY = 3                            # so many guides are read per game
ENOUGH = 0.9                        # one guide that explains this much will do
LONG = 280                          # letters of a guide that are shown; the rest is behind its link
SITE = "https://steamcommunity.com"
GOOD = re.compile(r"achiev|100\s*%|troph|platin|complet", re.I)
BEST = re.compile(r"100\s*%|\b(all|every|full|complete)\b", re.I)
BAD = re.compile(r"\b(cheats?|cheating|hacks?|unlocker|trainer|mods?|enable|disable)\b", re.I)
LEAD = re.compile(r"^\W*(?:achievement|trophy)?\s*#?\s*\d*[\W_]*", re.I)  # "Achievement #12 - "
EMPTY = re.compile(r"(see|same as) (above|below|before|the one above)|tbd|todo|n a|self explanatory", re.I)
VIDEO = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:\S*?&)?v=|shorts/|embed/))([\w-]{11})(?![\w-])", re.I)
VIDEO_ONLY = "The guide has a video for this one."
LABEL = re.compile(r"^\W*(requirements?|objective|description|how to(?: get| unlock)?(?: it)?|unlock(?:ed)?(?: by)?|guide|tips?|notes?)\s*[:\-–—]\s*", re.I)

_lock = threading.RLock()
_one = threading.Lock()                     # one game at a time
_busy: dict[str, tuple[int, int, str]] = {}  # copy id -> how far: (done, of, words)
_problems: dict[str, str] = {}              # copy id -> why it didn't work


def _words(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+|_", " ", re.sub(r"['’`‘´]", "", text)).split())


# ------------------------------------------------------------------ reading guides
def _worth(found: list[dict]) -> list[dict]:
    """The guides worth reading, best first. Steam gives the best rated first."""
    fair = [g for g in found if not BAD.search(g["title"])]
    good = [g for g in fair if GOOD.search(g["title"])]
    good.sort(key=lambda g: -bool(BEST.search(g["title"])) - bool(re.search("achiev|troph", g["title"], re.I)))  # else Steam's own order
    return good[:MANY] or fair[:MANY - 1]


PICTURE = re.compile(r"\[(previewimg|previewicon|previewyoutube|screenshot|img)\b[^\]]*\].*?\[/\1\]", re.I | re.S)
BLOCK = re.compile(r"\[/?(?:h[1-6]|list|olist|\*|table|tr|td|th|hr|quote|code|p)(?:[=\s][^\]]*)?\]", re.I)
INLINE = re.compile(r"\[/?(?:b|i|u|url|strike|spoiler|noparse|color|size)\b[^\]]*\]", re.I)  # other brackets are the maker's own


def _lines(parts: list[dict]) -> list[list]:
    """The words of a guide, line by line: [part of the guide, is it that part's title, text]."""
    out = []
    for p in parts:
        out.append([p["id"], True, p["title"]])
        text = re.sub(r"\[previewyoutube=([\w-]{11})[^\]]*\]", r"\nhttps://youtu.be/\1\n[previewyoutube]", p["text"], flags=re.I)
        text = re.sub(r"\[url=([^\]]*youtu[^\]]*)\]", r" \1 ", text, flags=re.I)  # videos count, other links don't
        text = INLINE.sub("", BLOCK.sub("\n", PICTURE.sub("\n", text)))
        out += [[p["id"], False, " ".join(x.split())] for x in text.split("\n") if re.search(r"\w", x)]
    return out


# ------------------------------------------------------------------ which achievement a line is about
def _alike(a: str, b: str) -> float:
    a, b = set(a.split()), set(b.split())
    return len(a & b) / max(len(a), len(b)) if a and b else 0.0


def _after(line: str, name: str) -> str | None:
    """What follows an achievement's name on the same line: "Night Owl: play after dark" -> "play after dark".
    None if the line isn't about it (a sentence can start with the same words)."""
    m = re.search(r"\s*[:\-–—|=(]+\s*", line)
    while m:
        head = _words(line[:m.start()])
        if head == name:
            rest = re.sub(r"^\s*\([^)]*\)", "", line[m.start():])  # "Night Owl (secret)"
            return re.sub(r"^[\s:\-–—|=]+", "", rest)
        if len(head) > len(name) + 4:
            return None
        m = re.compile(r"\s*[:\-–—|=(]+\s*").search(line, m.end())
    return None


def _short(text: str) -> str:
    if len(text) <= LONG:
        return text
    cut = text[:LONG]
    end = max(cut.rfind(s) for s in (". ", "! ", "? "))
    return cut[:end + 1] if end > LONG // 2 else cut.rsplit(" ", 1)[0] + "…"


def match(lines: list[list], everything: list[dict]) -> dict[str, dict]:
    """For the achievements you miss: name -> {"text": how to get it ("" if the guide only mentions it),
    "part": where in the guide, "video": the number of a video on YouTube, if it has one}. The ones you have count too, to see where a piece of the guide ends."""
    names = {_words(a["name"]): a for a in everything}
    names.pop("", None)
    first: dict[str, list[str]] = {}
    for n in names:
        first.setdefault(n.split()[0], []).append(n)
    plain = [_words(text) for _, _, text in lines]
    heads: dict[int, tuple[str, str]] = {}  # line -> (the achievement it starts, the rest of that line)
    for i, line in enumerate(lines):
        for text in (line[2], LEAD.sub("", line[2])):
            k = _words(text)
            n = k if k in names else re.sub(r" (achievement|trophy)$", "", k)
            if n in names:
                heads[i] = (n, "")
                break
            for n in sorted(first.get(k.split(" ")[0], ()), key=len, reverse=True):
                rest = _after(text, n)
                if rest is not None:
                    heads[i] = (n, rest)
                    break
            if i in heads:
                break
    out: dict[str, dict] = {}
    rank: dict[str, tuple] = {}
    for i, (n, rest) in heads.items():
        if names[n]["got"]:
            continue
        about = _words(names[n]["text"])
        body, sure = [rest] if rest else [], False
        for j in range(i + 1, min(i + 13, len(lines))):
            if j in heads or lines[j][1]:
                break
            body.append(lines[j][2])
        told = []
        video = next((m[1] for text in body if (m := VIDEO.search(text))), "")
        for text in body:
            label = LABEL.match(text)
            text = " ".join(re.sub(r"https?://\S+", "", text[label.end():] if label else text).split())
            same = _alike(_words(text), about)
            if same >= (0.3 if label and label[1].lower().startswith(("req", "obj")) else 0.6):
                sure = True  # it repeats what the achievement says itself
            elif _words(text) not in ("", n) and not EMPTY.fullmatch(_words(text)):
                told.append(text)
        tip = _short(" ".join(told))
        tip = tip[:1].upper() + tip[1:] or (VIDEO_ONLY if video else "")
        mine = (bool(tip) and sure, bool(tip), bool(video), len(tip), sure)
        if n not in rank or mine > rank[n]:
            rank[n] = mine
            out[names[n]["name"]] = {"text": tip, "part": lines[i][0], "video": video}
    for n, a in names.items():  # named somewhere in a sentence. Only names that can't be a coincidence
        if not a["got"] and a["name"] not in out and " " in n and len(n) >= 8:
            i = next((i for i, k in enumerate(plain) if f" {n} " in f" {k} "), None)
            if i is not None:
                out[a["name"]] = {"text": "", "part": lines[i][0], "video": ""}
    return out


# ------------------------------------------------------------------ asking Steam
def _file(appid: str) -> str:
    return f"{FOLDER}/steam_{appid}.json"


def _number(copy: dict) -> str | None:
    """Steam's number of a game. "": it isn't on Steam. None: not looked up yet."""
    g = library.find_game(copy["id"]) or {"copies": [copy]}
    for c in [copy, *g["copies"]]:
        if c["store"] == "steam" and c["id"].split(":", 1)[1].isdigit():
            return c["id"].split(":", 1)[1]
    known = store.load(NUMBERS).get(copy["id"])
    return known[0] if isinstance(known, list) and len(known) == 2 and time.time() - known[1] < FRESH else None


_matched: dict[tuple, dict] = {}


def _match(guide: dict, everything: list[dict]) -> dict[str, dict]:
    """The page asks every second while guides come in, and a long guide takes a moment."""
    key = (guide["id"], len(guide["lines"]), hash(tuple((a["name"], bool(a["got"])) for a in everything)))
    if key not in _matched:
        while len(_matched) >= 40:
            _matched.pop(next(iter(_matched)), None)
        _matched[key] = match(guide["lines"], everything)
    return _matched[key]


def _tells(found: dict[str, dict]) -> int:
    return sum(bool(t["text"]) for t in found.values())


def _key() -> str:
    a = accounts.steam()
    return accounts.unprotect(a["secret"]) if a else ""


def _look(copy: dict, key: str) -> None:
    cid = copy["id"]
    appid = _number(copy)
    if appid is None:
        appid = covers.steam_number(copy["name"])
        store.save(NUMBERS, {**store.load(NUMBERS), cid: [appid, int(time.time())]}, compact=True)
    if not appid:
        return
    before = store.load(_file(appid)).get("guides") or []
    todo = _worth(steamweb.guides(key, appid))
    makers = steamweb.names(key, [g["by"] for g in todo]) if todo else {}
    read: list[dict] = []

    def keep(when: int) -> None:  # until it's finished, the guides from last time stay as well
        new = {g["id"] for g in read}
        store.save(_file(appid), {"when": when, "guides": read + ([] if when else [g for g in before if g["id"] not in new])}, compact=True)

    for i, g in enumerate(todo):
        _busy[cid] = (i + 1, len(todo) + 1, f"Reading guide {i + 1} of {len(todo)}…")
        read.append({"id": g["id"], "title": g["title"], "by": makers.get(g["by"], ""), "lines": _lines(steamweb.guide(key, g["id"]))})
        keep(0)
        mine = achievements.of(copy)["list"]  # asked each time: they can come in while the guides do
        missing = sum(not a["got"] for a in mine)
        if missing and _tells(_match(read[-1], mine)) >= ENOUGH * missing:
            break
    keep(int(time.time()))


def hunt(copy: dict, again: bool = False) -> None:
    """Look for guides in the background, unless they're here already."""
    cid, key = copy["id"], _key()
    if not key:
        return
    appid = _number(copy)
    if not again and (appid == "" or (appid and time.time() - (store.load(_file(appid)).get("when") or 0) < FRESH)):
        return
    with _lock:
        if cid in _busy:
            return
        _busy[cid] = (0, MANY + 1, "Looking for guides on Steam…")
        _problems.pop(cid, None)

    def run():
        try:
            with _one:
                _look(copy, key)
        except steamweb.SteamError as exc:
            _problems[cid] = str(exc)
        except covers.Offline:
            _problems[cid] = "Couldn't reach Steam. Check your internet connection and try again."
        except Exception as exc:
            store.log(f"Guides of {copy['name']}: {exc.__class__.__name__}: {exc}", "error")
            _problems[cid] = "Something went wrong while reading Steam's guides."
        finally:
            _busy.pop(cid, None)
    threading.Thread(target=run, name="guides", daemon=True).start()


# ------------------------------------------------------------------ for the page
def _address(gid: str, part: str = "", name: str = "") -> str:
    """Opens the guide at the right part; browsers that can also jump to the achievement's name there."""
    jump = f"#{part}" + (f":~:text={quote(name, safe='').replace('-', '%2D')}" if name else "") if part else ""
    return f"{SITE}/sharedfiles/filedetails/?id={gid}{jump}"


def of(copy: dict) -> dict:
    appid, cid = _number(copy), copy["id"]
    busy = _busy.get(cid)
    saved = store.load(_file(appid)) if appid else {}
    mine = achievements.of(copy)["list"] if saved.get("guides") else []
    useful = [(g, found) for g in saved.get("guides") or [] if (found := _match(g, mine))]  # the rest says nothing about what you miss
    useful.sort(key=lambda u: (-_tells(u[1]), -len(u[1])))
    guides, tips = [], {}
    for n, (g, found) in enumerate(useful):
        guides.append({"title": g["title"], "by": g["by"], "url": _address(g["id"]), "tells": _tells(found), "names": len(found)})
        for name, t in found.items():
            if name not in tips or (t["text"] and not tips[name]["text"]):
                tips[name] = {"text": t["text"], "guide": n, "url": _address(g["id"], t["part"], name), "video": ""}
            if t["video"] and not tips[name]["video"]:
                tips[name]["video"] = f"https://www.youtube.com/watch?v={t['video']}"
    state = ("asking" if busy else "elsewhere" if appid == "" else "ok" if guides else "nokey" if not _key()
             else "" if not saved.get("when") else "useless" if saved.get("guides") else "none")
    return {"state": state, "step": {"done": busy[0], "of": busy[1], "words": busy[2]} if busy else None, "problem": _problems.get(cid, ""),
            "all": f"{SITE}/app/{appid}/guides/?browsefilter=toprated&requiredtags%5B%5D=Achievements" if appid else "", "guides": guides, "tips": tips, "pins": list(store.user()["pinned"].get(cid) or {})}


def pin(copy: dict, name: str, on: bool) -> bool:
    if on and name not in {a["name"] for a in achievements.of(copy)["list"]}:
        return False
    with store.edit_user() as u:
        mine = u["pinned"].setdefault(copy["id"], {})
        if on:
            mine.setdefault(name, int(time.time()))
        else:
            mine.pop(name, None)
        if not mine:
            del u["pinned"][copy["id"]]
    return True
