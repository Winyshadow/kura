"""Asks Ubisoft which games you own, after you signed in on Ubisoft's own page (signin.py).

There's no official way for small apps, so this asks what Ubisoft's website asks, with K.U.R.A.'s own name. If
Ubisoft refuses, K.U.R.A. says so and stops there. It only reads. Errors never contain the sign-in codes.
"""

from __future__ import annotations

import re
import time

import requests

import names
import signin
import store

API = "https://public-ubiservices.ubi.com"
OWNED = "https://api-ubiservices.ubi.com/v1/profiles/me/global/ubiconnect/entitlement/api/entitlements"
GAMES = ("query AllGames { viewer { id ownedGames: games(filterBy: {isOwned: true}) { totalCount nodes { id spaceId name } } } }")
# Ubisoft's list has no names for older games. This public list of Ubisoft's game numbers does.
NUMBERS = "https://raw.githubusercontent.com/Haoose/UPLAY_GAME_ID/master/README.md"
NUMBERS_FILE, NUMBERS_FOR = "ubisoft-names.json", 14 * 86400
_NOT_WHOLE = re.compile(r"\b(demo|beta|trial|test server|public test)\b", re.I)
_FROM_STEAM = re.compile(r"\(steam\b", re.I)


class UbisoftError(Exception):
    """Said to the owner as it is, so in plain words."""


class SignInAgain(UbisoftError):
    pass


def _ask(method: str, url: str, auth: str, session: str = "", body: dict | None = None) -> dict:
    head = {"Authorization": auth, "Ubi-AppId": signin.UBISOFT_APP, "User-Agent": "KURA game library", "Ubi-LocaleCode": "en-US",
            "Content-Type": "application/json", **({"Ubi-SessionId": session} if session else {})}
    try:
        r = requests.request(method, url, headers=head, json=body, timeout=25)
    except requests.RequestException as exc:
        raise UbisoftError(f"Couldn't reach Ubisoft ({exc.__class__.__name__}). Is the internet working?") from None
    if r.status_code == 401:
        raise SignInAgain("Ubisoft wants you to sign in again.")
    if r.status_code in (403, 429):
        raise UbisoftError(f"Ubisoft refused to answer K.U.R.A. (error {r.status_code}). Your games stay as they were.")
    try:
        data = r.json()
    except ValueError:
        data = None
    if r.status_code != 200 or not isinstance(data, dict):
        raise UbisoftError(f"Ubisoft has a problem right now (error {r.status_code}). Try again later.")
    return data


def signed_in(data: dict) -> dict:
    """What K.U.R.A. needs out of Ubisoft's answer to a sign-in."""
    return {"ticket": str(data.get("ticket") or ""), "session": str(data.get("sessionId") or ""), "stay": str(data.get("rememberMeTicket") or ""),
            "id": str(data.get("userId") or data.get("profileId") or "ubisoft"), "name": str(data.get("nameOnPlatform") or "your Ubisoft account")}


def renew(stay: str) -> dict:
    """A sign-in lasts a few hours. "Keep me logged" gives a code for the next one, and each time a new code."""
    if not stay:
        raise SignInAgain("Ubisoft wants you to sign in again. Leave \"Keep me logged\" on, then this happens less often.")
    new = signed_in(_ask("POST", f"{API}/v3/profiles/sessions", f"rm_v1 t={stay}", body={"rememberMe": True}))
    if not new["ticket"]:
        raise SignInAgain("Ubisoft wants you to sign in again.")
    return {**new, "stay": new["stay"] or stay}


def _numbers() -> dict[str, str]:
    """Ubisoft's game number -> name."""
    kept = store.load(NUMBERS_FILE)
    if time.time() - (kept.get("asked") or 0) < NUMBERS_FOR:
        return kept["names"]
    try:
        r = requests.get(NUMBERS, timeout=20)
        r.raise_for_status()
        found = dict(re.findall(r"(?m)^\D{0,3}(\d+)\s*[-|]\s*(.+?)\s*$", r.text))
    except requests.RequestException:
        found = {}
    if not found:
        return kept.get("names") or {}
    store.save(NUMBERS_FILE, {"asked": int(time.time()), "names": found}, compact=True)
    return found


def _tidy(name: str) -> str:
    return names.clean(re.sub(r"\s*\((uplay|ubisoft|worldwide|ww|ru|emea|steam)[^)]*\)", "", name, flags=re.I))


def owned_games(ticket: str, session: str, known: dict[str, str]) -> list[dict]:
    """The games you own and can play, one entry per game. known: names K.U.R.A. already has, by Ubisoft's number."""
    auth = "Ubi_v1 t=" + ticket
    rows = _ask("GET", OWNED, auth, session).get("entitlements")
    if not isinstance(rows, list):
        raise UbisoftError("Ubisoft sent back something K.U.R.A. doesn't understand. Your games stay as they were.")
    answer = _ask("POST", f"{API}/v1/profiles/me/uplay/graphql", auth, session, {"operationName": "AllGames", "variables": {}, "query": GAMES})
    listed = (((answer.get("data") or {}).get("viewer") or {}).get("ownedGames") or {}).get("nodes") or []
    called = {str(n.get("spaceId")): str(n.get("name") or "") for n in listed if isinstance(n, dict)}
    numbers = _numbers()
    same: dict[str, list[int]] = {}
    for r in rows:
        if (isinstance(r, dict) and r.get("type") == "game" and r.get("accessLevel") == "owned" and r.get("playable") and str(r.get("productId")).isdigit()
                and not _FROM_STEAM.search(numbers.get(str(r["productId"]), ""))):  # bought on Steam: it's there already
            same.setdefault(str(r.get("spaceId") or r["productId"]), []).append(int(r["productId"]))
    out, nameless = [], 0
    for space, ids in same.items():
        ids = [str(i) for i in sorted(set(ids))]  # the lowest number is the usual version, the others are for a shop or a region
        name = called.get(space) or next((n for n in (*(known.get(i) for i in (space, *ids)), *(numbers.get(i) for i in ids)) if n), "")
        if not name:
            nameless += 1
        elif not _NOT_WHOLE.search(name):
            out.append({"store": "ubisoft", "id": ids[0], "also": [*ids[1:], *([space] if space not in ids else [])], "name": _tidy(name),
                        "installed": False, "last_played": 0, "folder": "", "launch": None})
    if nameless:
        store.log(f"Ubisoft: {nameless} games without a name are left out.")
    if not out:
        raise UbisoftError("Ubisoft says there are no games in this account.")
    return sorted(out, key=lambda e: int(e["id"]))
