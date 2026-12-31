"""Asks Steam for every game you own, installed or not, with your own free Steam key.

From Loot Radar's steam.py. Errors never contain the address that was asked: your key is in it."""

from __future__ import annotations

import re

import requests

import steamscan
from names import clean

API = "https://api.steampowered.com"
TIMEOUT = 20


class SteamError(Exception):
    """Said to the owner as it is, so in plain words."""


class PrivateProfile(SteamError):
    pass


class Hiccup(SteamError):
    """Steam couldn't answer this one question; the next one may be fine."""


def _get(path: str, params: dict, inside: str = "response") -> dict:
    try:
        r = requests.get(f"{API}/{path}", params=params, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise SteamError(f"Couldn't reach Steam ({exc.__class__.__name__}). Is the internet working?") from None
    try:
        answer = r.json()[inside]
    except (ValueError, KeyError, TypeError):
        answer = None
    if inside == "playerstats" and isinstance(answer, dict) and r.status_code in (400, 403):
        if "public" in str(answer.get("error")).lower():
            raise PrivateProfile("Steam keeps your achievements private. In Steam: your profile, Edit Profile, "
                                 "Privacy Settings, set Game details to Public.")
        return {}  # "Requested app has no stats"
    if inside in ("game", "achievementpercentages") and r.status_code in (400, 403):
        return {}  # also how Steam says that this game has none
    if r.status_code in (401, 403):
        raise SteamError("Steam doesn't accept this key. Copy it again from Steam's key page.")
    if r.status_code == 404 and inside != "response":
        return {}
    if r.status_code != 200:
        raise (Hiccup if r.status_code >= 500 else SteamError)(f"Steam has a problem right now (error {r.status_code}). Try again later.")
    if answer is None and inside == "response":
        raise SteamError("Steam sent back something K.U.R.A. doesn't understand. Try again later.")
    return answer if isinstance(answer, dict) else {}


def find_profile(key: str, text: str) -> tuple[str, str]:
    """(Steam number, name) for a profile link, a Steam number or a custom profile name. With
    nothing given: whoever signed in to Steam on this PC last."""
    text = text.strip().rstrip("/")
    here = steamscan.users()
    if not text:
        if not here:
            raise SteamError("K.U.R.A. can't see who uses Steam on this PC. Paste the link to your Steam profile too.")
        return here[0]["id"], here[0]["name"]
    number = re.search(r"\b(7656\d{13})\b", text)
    if number:
        return number[1], next((u["name"] for u in here if u["id"] == number[1]), number[1])
    link = re.search(r"steamcommunity\.com/id/([^/?#]+)", text)
    name = link[1] if link else text
    answer = _get("ISteamUser/ResolveVanityURL/v1/", {"key": key, "vanityurl": name})
    if answer.get("success") == 1 and answer.get("steamid"):
        return str(answer["steamid"]), name
    raise SteamError(f"Steam doesn't know a profile called \"{name}\". Paste the whole link to your profile.")


def owned_games(key: str, steam_id: str) -> list[dict]:
    answer = _get("IPlayerService/GetOwnedGames/v1/", {
        "key": key, "steamid": steam_id, "include_appinfo": 1, "include_played_free_games": 1, "format": "json"})
    if not isinstance(answer.get("games"), list):  # also what Steam says for a private profile
        raise SteamError("Steam didn't show any games. Your game list is probably private. In Steam: your profile, "
                         "Edit Profile, Privacy Settings, set Game details to Public.")
    out = []
    for g in answer["games"]:
        appid, name = str(g.get("appid") or ""), clean(g.get("name"))
        if appid.isdigit() and not steamscan.is_tool(name):
            out.append({"store": "steam", "id": appid, "name": name or f"Steam game {appid}", "installed": False,
                        "last_played": int(g.get("rtime_last_played") or 0), "minutes": int(g.get("playtime_forever") or 0)})
    return out


def guides(key: str, appid: str) -> list[dict]:
    """English achievement guides for a game, best rated first. "by" is the maker's Steam number."""
    answer = _get("IPublishedFileService/QueryFiles/v1/", {
        "key": key, "appid": appid, "filetype": 10, "query_type": 0, "page": 1, "numperpage": 30, "return_details": 1,
        "requiredtags[0]": "Achievements", "requiredtags[1]": "English", "match_all_tags": 1})
    return [{"id": str(g["publishedfileid"]), "title": clean(g.get("title")), "by": str(g.get("creator") or "")}
            for g in answer.get("publishedfiledetails") or [] if str(g.get("publishedfileid") or "").isdigit() and clean(g.get("title"))]


def guide(key: str, number: str) -> list[dict]:
    """The parts of one guide, in its own order. The text has Steam's [b]marks[/b]."""
    answer = _get("IPublishedFileService/GetSubSectionData/v1/", {"key": key, "publishedfileid": number})
    parts = sorted(answer.get("sub_sections") or [], key=lambda p: int(p.get("sort_order") or 0))
    return [{"id": str(p.get("sectionid") or ""), "title": clean(p.get("title")), "text": str(p.get("description_text") or "")} for p in parts]


def names(key: str, people: list[str]) -> dict[str, str]:
    """Steam number -> the name on that profile. {} if Steam doesn't say: nothing depends on it."""
    try:
        answer = _get("ISteamUser/GetPlayerSummaries/v2/", {"key": key, "steamids": ",".join(sorted(set(people)))})
    except SteamError:
        return {}
    return {str(p.get("steamid")): clean(p.get("personaname")) for p in answer.get("players") or []}


def achievements(key: str, steam_id: str, appid: str) -> list[dict]:
    """All achievements of a game; "got" is when you earned it (1 = Steam doesn't know when), else 0."""
    mine = _get("ISteamUserStats/GetPlayerAchievements/v1/", {"key": key, "steamid": steam_id, "appid": appid, "l": "english"}, "playerstats")
    mine = {a.get("apiname"): a for a in mine.get("achievements") or []}
    if not mine:
        return []
    game = _get("ISteamUserStats/GetSchemaForGame/v2/", {"key": key, "appid": appid, "l": "english"}, "game")
    rare = _get("ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/", {"gameid": appid}, "achievementpercentages")
    rare = {a.get("name"): a.get("percent") for a in rare.get("achievements") or []}
    known = {a.get("name"): a for a in (game.get("availableGameStats") or {}).get("achievements") or []}
    out = []
    for name, a in mine.items():
        s = known.get(name) or {}
        try:
            share = round(float(rare[name]), 1)
        except (KeyError, TypeError, ValueError):
            share = None
        out.append({"name": clean(s.get("displayName") or a.get("name") or name), "text": clean(s.get("description") or a.get("description")),
                    "got": (int(a.get("unlocktime") or 0) or 1) if a.get("achieved") else 0, "hidden": bool(s.get("hidden")),
                    "on": str(s.get("icon") or ""), "off": str(s.get("icongray") or ""), "share": share})
    return out
