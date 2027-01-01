"""Starts a game through its own launcher.

What to start always comes from K.U.R.A.'s own scan, never from the page: the page only says
which game."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

import aside
import eaapp
import gamescan
import goglog
import library
import paths
import playtime
import questions
import store
import xboxstore

OPENERS = {"steam": "Steam", "com.epicgames.launcher": "the Epic Games Launcher", "goggalaxy": "GOG Galaxy",
           "uplay": "Ubisoft Connect", "origin2": "the EA app", "amazon-games": "Amazon Games", "msxbox": "the Xbox app", "ms-settings": "Windows' settings"}
# Where to get a launcher that isn't on this PC: always the maker's own page
GET = {"steam": "https://store.steampowered.com/about/", "com.epicgames.launcher": "https://store.epicgames.com/download",
       "goggalaxy": "https://www.gog.com/galaxy", "uplay": "https://www.ubisoft.com/en-us/ubisoft-connect/download",
       "origin2": "https://www.ea.com/ea-app", "msxbox": "https://www.xbox.com/apps/xbox-app-for-pc"}


class LaunchError(Exception):
    """Said to the owner as it is, so in plain words. "get": the page where the missing launcher is."""

    def __init__(self, text: str, get: str = ""):
        super().__init__(text)
        self.get = get


def _registered(scheme: str) -> bool:
    """Does a program on this PC open links like steam://...?"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme) as k:
            winreg.QueryValueEx(k, "URL Protocol")
        return True
    except (ImportError, OSError):
        return False


LAUNCHERS = {"steam": "steam", "epic": "com.epicgames.launcher", "gog": "goggalaxy", "ubisoft": "uplay", "ea": "origin2",
             "amazon": "amazon-games", "xbox": "msxbox"}


def launcher_here(st: str) -> bool:
    """Is this store's launcher on this PC?"""
    return st in LAUNCHERS and _registered(LAUNCHERS[st])


def start(copy: dict, what: str = "launch") -> str:
    """Start this copy (or its "install"); returns what was started, for the log and the tests."""
    how = copy.get(what)
    if not how:
        raise LaunchError(f"K.U.R.A. doesn't know how to start this one yet. Start it from {library.STORES[copy['store']]}.")
    if how.get("url"):
        scheme = how["url"].split(":", 1)[0]
        if scheme not in OPENERS:
            raise LaunchError("That start link isn't one K.U.R.A. knows.")
        if not paths.DRY_RUN:
            if not _registered(scheme):
                raise LaunchError(f"{OPENERS[scheme][0].upper() + OPENERS[scheme][1:]} isn't installed on this PC, so it can't open this game.", GET.get(scheme, ""))
            try:
                os.startfile(how["url"])
            except OSError as exc:
                raise LaunchError(f"Windows couldn't open {OPENERS[scheme]} ({exc.strerror or exc}).") from exc
        return how["url"]
    exe, args = how["exe"], how.get("args") or ""
    line = f'"{exe}" {args}'.strip()
    if not paths.DRY_RUN:
        if "\\" in exe and not Path(exe).exists():
            raise LaunchError(f"{Path(exe).name} isn't where it used to be. Press Rescan, then try again.")
        try:
            # One line of text, not a list: Battle.net and GOG Galaxy want their quotes exactly like this
            subprocess.Popen(line, cwd=how.get("cwd") or None, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise LaunchError(f"Windows couldn't start {Path(exe).name} ({exc.strerror or exc}).") from exc
    return line


def _copy(copy_id: str) -> dict:
    copy = library.find_copy(copy_id)
    if not copy:
        raise LaunchError("That game isn't in the library any more. Press Rescan.")
    return copy


def install(copy_id: str, only_look: bool = False, sure: bool = False) -> dict:
    """The Install button: the store's launcher opens its own install window and does the rest.
    only_look: to see the game there, so there's no install to wait for.
    sure: you already said yes in K.U.R.A., for a store that doesn't ask (GOG)."""
    copy = _copy(copy_id)
    if copy["installed"]:
        raise LaunchError(f"{copy['name']} is already installed. Press Rescan.")
    how = copy["install"] or {}
    if how.get("xbox"):
        if not paths.DRY_RUN and not _registered("msxbox"):
            raise LaunchError("The Xbox app isn't installed on this PC, so it can't open this game.", GET["msxbox"])
        try:
            number = xboxstore.product(how["xbox"], copy["name"])
        except xboxstore.StoreError as exc:
            raise LaunchError(str(exc)) from exc
        if not number:
            raise LaunchError(f"Microsoft's store doesn't have {copy['name']} any more. If you own it, look for it in the Xbox app.")
        copy = {**copy, "install": {"url": f"msxbox://game/?productId={number}"}}
    if how.get("gog"):  # Galaxy has a link for the game's page, but only its program has a command to install
        client = gamescan.galaxy_client()
        if client and not sure:
            return {"name": copy["name"], "store": "gog", "ask": True}  # Galaxy starts at once, without asking anything
        copy = {**copy, "install": {"exe": client, "args": f"/command=installGame /gameId={how['gog']}"} if client else {"url": f"goggalaxy://openGameView/{how['gog']}"}}
    wait = not paths.DRY_RUN and not only_look
    question = questions.Question(copy["store"]) if wait and copy["store"] in questions.PROGRAMS else None
    since = eaapp.log_end() if how.get("ea") and wait else 0
    galaxy = wait and how.get("gog") and copy["install"].get("exe")  # it installs by itself, so only its log says if it does
    if galaxy:
        since, patience = goglog.log_end(), goglog.ANSWER if goglog.running() else goglog.STARTING
    started = start(copy, "install")
    store.log(f"{'Would install' if paths.DRY_RUN else 'Asked to install'} {copy['name']}: {started}")
    said = goglog.answer(how["gog"], since, patience) if galaxy else ""
    if galaxy:
        store.log(f"GOG Galaxy about {copy['name']}: {said or 'nothing yet'}.")
    if said == "refused":
        raise LaunchError(f"GOG Galaxy can't install {copy['name']}. Look it up in GOG Galaxy itself: it may be a gift or a bundle, with the game under another name.")
    if how.get("ea") and wait:  # it takes a few steps to get to the question, and only then there's an answer to wait for
        def go():
            if not eaapp.to_the_question(how["ea"], since):
                store.log(f"The EA app was left where it is, for {copy['name']}.")
            library.watch_install(copy["id"], question)
        threading.Thread(target=go, name="ea", daemon=True).start()
    elif wait:
        library.watch_install(copy["id"], question)
    return {"name": copy["name"], "store": copy["store"], "started": started, "library": bool(how.get("library")), "silent": bool(galaxy and not said)}


def uninstall(copy_id: str, sure: bool = False) -> dict:
    """The store, or the game's own uninstaller, removes the game. K.U.R.A. never deletes game files itself,
    and always asks you first."""
    copy = _copy(copy_id)
    if not copy["installed"]:
        raise LaunchError(f"{copy['name']} isn't installed any more. Press Rescan.")
    if copy["id"] in playtime.playing():
        raise LaunchError(f"{copy['name']} is running. Close it first, then uninstall it.")
    how = copy["uninstall"]
    if not how:
        raise LaunchError(f"K.U.R.A. doesn't know how to uninstall this one. Do it in {library.STORES[copy['store']]}.")
    said = {"name": copy["name"], "store": copy["store"]}
    if not sure:
        return {**said, "ask": True}
    question = questions.Question(copy["store"]) if not paths.DRY_RUN and copy["store"] in questions.PROGRAMS else None
    if how.get("url"):
        started = start(copy, "uninstall")
    else:
        started = f'"{how["exe"]}" {how["args"]}'.strip()
        if not paths.DRY_RUN:
            if "\\" in how["exe"] and not Path(how["exe"]).exists():
                raise LaunchError(f"The uninstaller of {copy['name']} isn't there any more. Uninstall it in {library.STORES[copy['store']]}.")
            try:  # through Windows, which asks for permission itself if the uninstaller needs it
                os.startfile(how["exe"], "open", how["args"], os.environ.get("SYSTEMROOT") or "C:\\")  # not from the game's folder: then that couldn't be deleted
            except OSError as exc:
                raise LaunchError(f"The uninstaller of {copy['name']} didn't start ({exc.strerror or exc}).") from exc
    store.log(f"{'Would uninstall' if paths.DRY_RUN else 'Asked to uninstall'} {copy['name']}: {started}")
    if not paths.DRY_RUN:
        library.watch_uninstall(copy["id"], question)
    return {**said, "started": started}


def choose_dlc(copy_id: str) -> dict:
    """Steam's window with the settings of one game: DLC is one of the parts in it. Nothing changes until you tick something there."""
    copy = _copy(copy_id)
    number = copy["id"].split(":", 1)[1]
    if copy["store"] != "steam" or not number.isdigit():
        raise LaunchError(f"You choose DLC for {copy['name']} in {library.STORES[copy['store']]} itself.")
    if not copy["installed"]:
        raise LaunchError(f"{copy['name']} isn't installed any more. Steam lets you choose DLC once it is.")
    started = start({**copy, "dlc": {"url": f"steam://gameproperties/{number}"}}, "dlc")
    store.log(f"{'Would open' if paths.DRY_RUN else 'Opened'} Steam's DLC list of {copy['name']}: {started}")
    return {"name": copy["name"], "started": started}


def show_dlc(copy_id: str, number: str) -> dict:
    """The shop's page of one DLC, in Steam itself instead of the browser."""
    copy = _copy(copy_id)
    if copy["store"] != "steam" or not (number.isascii() and number.isdigit()):
        raise LaunchError("K.U.R.A. can only show DLC from Steam in its own launcher.")
    started = start({**copy, "shop": {"url": f"steam://store/{number}"}}, "shop")
    store.log(f"{'Would show' if paths.DRY_RUN else 'Showed'} a DLC of {copy['name']} in Steam: {started}")
    return {"started": started}


def play(copy_id: str) -> dict:
    """The Launch button: start this game at this store."""
    copy = _copy(copy_id)
    started = start(copy)
    store.log(f"{'Would start' if paths.DRY_RUN else 'Started'} {copy['name']}: {started}")
    if copy["installed"]:
        library.launched(copy["id"])
        if not paths.DRY_RUN:
            aside.after_start(copy)
    return {"name": copy["name"], "store": copy["store"], "installed": copy["installed"], "started": started}
