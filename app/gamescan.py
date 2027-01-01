"""Games from the other launchers on this PC (read-only, no logins). Grown out of Loot Radar's scanner.

  Epic        the launcher's install files in ProgramData\\Epic\\EpicGamesLauncher\\Data\\Manifests, and
              the list of the new launcher (December 2026) in AppData\\Local\\com.epicgames.eglv2
  GOG         the GOG part of the Windows registry
  EA, Battle.net, Rockstar, Riot, Ubisoft, Amazon
              Windows' installed-programs list (what "Apps > Installed apps" shows)
  Ubisoft     also Ubisoft Connect's own install records in the registry
  Xbox        the XboxGames folders (Xbox app and Game Pass)
  EA app      its log names the games in your EA library, installed or not (ea.py)
  GOG Galaxy  its library database, which also knows the games of stores linked to it, installed or not

Each reader gives a list of entries:
  store, id, name, installed, last_played (0 = unknown), folder ("" = unknown), and
  launch: {"url": ...} or {"exe": ..., "args": ..., "cwd": ...}, or None when there's no known way.
Some also know: uninstall (the same kind of thing: the store's or the game's own way to remove it), minutes (played, says the store), achieved ([earned, all]), console (can't run on a PC),
  galaxy (what GOG Galaxy calls it), also (other ids of the same copy), guessed (the name is only a guess).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import string
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import ea
import goglog
import paths
import ubisoftpc
from names import clean, norm
from steamscan import steam

# Things in the installed-programs list that belong to a launcher but aren't games.
JUNK = re.compile(
    r"launcher|anti-?cheat|vanguard|redist|runtime|directx|vc_?redist|visual c\+\+|social club|"
    r"prerequisite|installer|updater|\bupdate\b|helper|overlay|background service|\bservices?$|sdk|benchmark|"
    r"^battle\.net$|^ea app$|^origin$|^ubisoft connect$|^riot client$|^gog galaxy|^xbox$|"
    r"punkbuster|easyanticheat|battleye|dedicated server|soundtrack|artbook",
    re.I,
)


def program_data() -> Path:
    return Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData")


def _entry(store: str, gid, name: str, launch: dict | None, folder="", **more) -> dict:
    return {"store": store, "id": str(gid), "name": clean(name), "installed": True, "last_played": 0,
            "folder": str(folder or ""), "launch": launch, **more}


# ------------------------------------------------------------------ the Windows registry
def reg_keys(path: str, fields: tuple, user: bool = False) -> list[dict]:
    """Every sub-key of a registry path with the asked fields ("" when missing), plus "key"."""
    try:
        import winreg
    except ImportError:
        return []
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER if user else winreg.HKEY_LOCAL_MACHINE, path)
    except OSError:
        return []
    out = []
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                sub = winreg.EnumKey(root, i)
                with winreg.OpenKey(root, sub) as k:
                    entry = {"key": sub}
                    for field in fields:
                        try:
                            entry[field] = winreg.QueryValueEx(k, field)[0]
                        except OSError:
                            entry[field] = ""
                    out.append(entry)
            except OSError:
                continue
    return out


def reg_value(path: str, field: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            return str(winreg.QueryValueEx(k, field)[0])
    except (ImportError, OSError):
        return ""


def installed_programs() -> list[dict]:
    fields = ("DisplayName", "Publisher", "UninstallString", "QuietUninstallString", "InstallLocation", "SystemComponent")
    end = r"Microsoft\Windows\CurrentVersion\Uninstall"
    return (reg_keys("SOFTWARE\\" + end, fields) + reg_keys("SOFTWARE\\WOW6432Node\\" + end, fields)
            + reg_keys("SOFTWARE\\" + end, fields, user=True))


def uninstaller(line) -> dict | None:
    """A line from Windows' list, such as "C:\\Game\\unins000.exe" /x, as a program and what to tell it."""
    m = re.match(r'\s*(?:"([^"]+)"|(.+?\.exe)(?=\s|$))\s*(.*)', str(line or ""), re.I | re.S)
    return {"exe": m[1] or m[2], "args": m[3].strip()} if m else None


# ------------------------------------------------------------------ Epic
def epic() -> list[dict]:
    folder = program_data() / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    out = []
    for f in sorted(folder.glob("*.item")) if folder.exists() else []:
        try:
            m = json.loads(f.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        if not isinstance(m, dict):
            continue
        name, app = clean(m.get("DisplayName", "")), str(m.get("AppName") or "")
        cats = [str(c).lower() for c in m.get("AppCategories") or []]
        if not name or not app or m.get("bIsIncompleteInstall"):
            continue
        if cats and "games" not in cats:
            continue  # Unreal Engine, plugins, etc.
        main = m.get("MainGameAppName")
        if main and main != app:
            continue  # DLC
        # Epic's own desktop shortcuts name a game as namespace:item:app
        space, item = m.get("CatalogNamespace"), m.get("CatalogItemId")
        full = ":".join((str(space), str(item), app)) if space and item else app
        out.append(_entry("epic", app, name,
                          {"url": f"com.epicgames.launcher://apps/{quote(full, safe='')}?action=launch&silent=true"},
                          m.get("InstallLocation"), uninstall={"url": f"com.epicgames.launcher://apps/{quote(full, safe='')}?action=uninstall"}))
    seen = {e["id"] for e in out}
    return out + [e for e in _epic_new() if e["id"] not in seen]


def epic_installs() -> list[dict]:
    """Epic's new launcher adds a line to one file for every change: the last line about a game counts."""
    try:
        text = (Path(os.environ.get("LOCALAPPDATA") or "") / "com.epicgames.eglv2" / "installations.jsonl").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        return []
    last: dict[str, dict] = {}
    for line in text.splitlines():
        m = _json(line)
        if m.get("installationId"):
            last[str(m["installationId"])] = m
    return list(last.values())


def _epic_new() -> list[dict]:
    out = []
    for m in epic_installs():
        app, folder = str(m.get("artifactId") or ""), str(m.get("dir") or "")
        if not app or not folder or m.get("parentInstallationId") or m.get("namespace") == "ue":
            continue  # a part of another game, or Unreal Engine
        if not Path(folder).is_dir():
            continue  # removed, or on a drive that isn't there
        full = ":".join((str(m.get("namespace")), str(m.get("itemId")), app))
        ready = bool(m.get("complete") or m.get("version"))  # an update isn't complete either, but has a version
        out.append(_entry("epic", app, Path(folder).name,  # the file has no names; GOG Galaxy often knows it
                          {"url": f"com.epicgames.launcher://apps/{quote(full, safe='')}?action=launch&silent=true"} if ready else None,
                          folder, installed=ready, installing=not ready, guessed=True,
                          uninstall={"url": f"com.epicgames.launcher://apps/{quote(full, safe='')}?action=uninstall"} if ready else None))
    return out


# ------------------------------------------------------------------ GOG
def galaxy_client() -> str:
    """GalaxyClient.exe, or "" when GOG Galaxy isn't installed."""
    folder = reg_value(r"SOFTWARE\WOW6432Node\GOG.com\GalaxyClient\paths", "client")
    exe = Path(folder) / "GalaxyClient.exe" if folder else None
    return str(exe) if exe and exe.exists() else ""


def gog() -> list[dict]:
    out = []
    client = galaxy_client()
    for g in reg_keys(r"SOFTWARE\WOW6432Node\GOG.com\Games",
                      ("gameID", "gameName", "path", "exe", "launchParam", "workingDir", "dependsOn", "uninstallCommand")):
        gid, name, folder = str(g["gameID"] or g["key"]), clean(g["gameName"]), str(g["path"]).rstrip("\\/")
        if not name or g["dependsOn"] or (folder and not Path(folder).exists()):
            continue  # dependsOn: it's DLC for that game
        if client and gid.isdigit():
            launch = {"exe": client, "args": f'/command=runGame /gameId={gid} /path="{folder}"'}
        elif g["exe"]:  # GOG games don't need Galaxy: start the game itself
            launch = {"exe": str(g["exe"]), "args": str(g["launchParam"]), "cwd": str(g["workingDir"] or folder)}
        else:
            launch = None
        remove = str(g.get("uninstallCommand") or "").strip().strip('"')
        # Quietly, as Windows' list has it too: K.U.R.A. asked you already. A question about your savegames still comes
        quiet = "/SILENT" if Path(remove).name.lower().startswith("unins") else ""
        out.append(_entry("gog", gid, name, launch, folder, uninstall={"exe": remove, "args": quiet} if remove else None))
    return out


# ------------------------------------------------------------------ Windows installed programs
# What Battle.net's uninstaller calls a game (--uid=...) -> what its launch command calls it.
# Checked against Playnite's Battle.net plugin (December 2026).
BLIZZARD = {
    "wow": "WoW", "diablo3": "D3", "s2": "S2", "s1": "S1", "hs_beta": "WTCG", "heroes": "Hero",
    "prometheus": "Pro", "viper": "VIPR", "odin": "ODIN", "w3": "W3", "lazarus": "LAZR", "zeus": "ZEUS",
    "wlby": "WLBY", "osi": "OSI", "rtro": "RTRO", "fore": "FORE", "anbs": "ANBS", "auks": "AUKS",
    "fen": "Fen", "fenris": "Fen", "d1": "D1", "w1r": "W1R", "w2r": "W2R", "w1": "W1", "w2": "W2",
    "gryphon": "GRY", "aris": "ARIS", "scorpio": "SCOR", "arkansas": "ARK", "libra": "LBRA",
    "pinta": "PNTA", "aqua": "AQUA",
}


def classify(entry: dict) -> str | None:
    """Which launcher installed this program (None = not a launcher game)."""
    name = clean(entry.get("DisplayName"))
    pub = str(entry.get("Publisher") or "").lower()
    un = str(entry.get("UninstallString") or "").lower()
    key = str(entry.get("key") or "").lower()
    if not name or str(entry.get("SystemComponent")) == "1" or JUNK.search(name):
        return None
    if "steam://" in un or key.startswith("steam app"):
        return None  # steamscan.py has those
    if "uplay://" in un or "ubisoft game launcher" in un or key.startswith("uplay install"):
        return "ubisoft"
    if "battle.net" in un or pub.startswith("blizzard"):
        return "battlenet"
    if "riotclientservices" in un or pub.startswith("riot games"):
        return "riot"
    if "ea desktop" in un or "eainstaller" in un or "\\origin" in un or pub.startswith("electronic arts"):
        return "ea"
    if pub.startswith("rockstar games"):
        return "rockstar"
    if pub.startswith("gog") or "gog.com" in un or "gog galaxy" in un:
        return "gog"
    if "amazon game" in un or pub.startswith("amazon game"):
        return "amazon"
    return None


def _program_folder(programs: list[dict], name: str) -> str:
    """Where a launcher itself is installed."""
    found = (str(p.get("InstallLocation") or "") for p in programs if clean(p.get("DisplayName")).lower() == name.lower())
    return next((f.strip('"').rstrip("\\/") for f in found if f), "")


def ea_ids(folder: str) -> list[str]:
    """The game's ids at EA, from the installer file EA puts in every game's folder."""
    try:
        tree = ET.parse(Path(folder) / "__Installer" / "installerdata.xml")
    except (OSError, ET.ParseError):
        return []
    ids = [(el.text or "").strip() for el in tree.iter() if el.tag.split("}")[-1].lower() == "contentid"]
    return [i for i in dict.fromkeys(ids) if i]


def program_launch(store: str, e: dict, programs: list[dict]) -> tuple[str, dict | None]:
    """The game's id at its store, and how to start it, worked out from its installed-programs entry."""
    key, un = str(e.get("key") or ""), str(e.get("UninstallString") or "")
    folder = str(e.get("InstallLocation") or "").strip('"').rstrip("\\/")
    if store == "ubisoft":
        m = re.search(r"uplay install (\d+)", key, re.I) or re.search(r"uplay://uninstall/(\d+)", un, re.I)
        if m:
            return m.group(1), {"url": f"uplay://launch/{m.group(1)}/0"}
    elif store == "riot":
        product = re.search(r"--uninstall-product=([\w.-]+)", un)
        patch = re.search(r"--uninstall-patchline=([\w.-]+)", un)
        exe = re.match(r'\s*"?(.+?RiotClientServices\.exe)', un, re.I)
        if product and exe:
            line = patch.group(1) if patch else "live"
            return product.group(1), {"exe": exe.group(1),
                                      "args": f"--launch-product={product.group(1)} --launch-patchline={line}"}
    elif store == "battlenet":
        uid = re.search(r'--uid="?([\w.-]+)', un)
        client = _program_folder(programs, "Battle.net") or r"C:\Program Files (x86)\Battle.net"
        code = BLIZZARD.get(uid.group(1).lower()) if uid else None
        if code:
            return uid.group(1), {"exe": client + r"\Battle.net.exe", "args": f'--exec="launch {code}"'}
        if uid:
            return uid.group(1), None
    elif store == "rockstar":
        title = re.search(r"uninstall=([\w.-]+)", un)
        exe = re.match(r'\s*"?(.+?\\Launcher\.exe)', un, re.I)
        client = exe.group(1) if exe else _program_folder(programs, "Rockstar Games Launcher") + r"\Launcher.exe"
        if folder and client != r"\Launcher.exe":
            return title.group(1) if title else key, {"exe": client, "args": f'-launchTitleInFolder "{folder}"'}
    elif store == "ea":
        ids = ea_ids(folder) if folder else []
        if ids:
            return ids[0], {"url": "origin2://game/launch?offerIds=" + ",".join(quote(i, safe="") for i in ids)}
    elif store == "amazon":
        m = re.search(r"-p\s+([\w.-]+)", un)
        if m:
            return m.group(1), {"url": f"amazon-games://play/{m.group(1)}"}
    elif store == "gog":
        return re.sub(r"_is1$", "", key), None  # gog() above knows how to start it
    return key, None


def programs() -> list[dict]:
    listed = installed_programs()
    out = []
    for e in listed:
        store = classify(e)
        folder = str(e.get("InstallLocation") or "").strip('"').rstrip("\\/")
        if not store or (folder and not Path(folder).exists()):
            continue  # an entry left behind by a game that's gone
        gid, launch = program_launch(store, e, listed)
        remove = {"url": f"uplay://uninstall/{gid}"} if store == "ubisoft" and gid.isdigit() else uninstaller(e.get("QuietUninstallString") or e.get("UninstallString"))
        busy = store == "ubisoft" and ubisoftpc.unfinished(folder)
        out.append({**_entry(store, gid, e["DisplayName"], launch, folder, uninstall=remove), "installed": not busy, "installing": busy})
    return out


# ------------------------------------------------------------------ Ubisoft Connect's own records
UBISOFT_INSTALLS = r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs"


def ubisoft() -> list[dict]:
    out = []
    for g in reg_keys(UBISOFT_INSTALLS, ("InstallDir",)):
        folder = str(g["InstallDir"]).rstrip("/\\")
        if folder and g["key"].isdigit() and Path(folder).exists():
            busy = ubisoftpc.unfinished(folder)
            out.append({**_entry("ubisoft", g["key"], Path(folder).name, {"url": f"uplay://launch/{g['key']}/0"}, folder,
                                 uninstall={"url": f"uplay://uninstall/{g['key']}"}), "installed": not busy, "installing": busy})
    return out


# ------------------------------------------------------------------ Xbox / Game Pass
def _gaming_root(drive: Path) -> Path | None:
    """The Xbox app writes a small '.GamingRoot' file at the top of each drive it installs to."""
    try:
        rel = (drive / ".GamingRoot").read_bytes()[8:].decode("utf-16-le").split("\x00")[0].strip()
    except (OSError, UnicodeDecodeError):
        return None
    return drive / rel if rel else None


def xbox_roots() -> list[Path]:
    if "KURA_XBOX" in os.environ:  # tests
        return [Path(p) for p in os.environ["KURA_XBOX"].split(os.pathsep) if p]
    roots = []
    for letter in string.ascii_uppercase if os.name == "nt" else "":
        drive = Path(f"{letter}:\\")
        try:
            for folder in (_gaming_root(drive), drive / "XboxGames"):
                if folder and folder.exists() and folder not in roots:
                    roots.append(folder)
        except OSError:  # an empty card reader or a sleeping network drive
            continue
    return roots


def package_family(name: str, publisher: str) -> str:
    """Windows' name for a Store app: its name plus a short code worked out from its publisher."""
    bits = "".join(f"{b:08b}" for b in hashlib.sha256(publisher.encode("utf-16-le")).digest()[:8]) + "0"
    code = "".join("0123456789abcdefghjkmnpqrstvwxyz"[int(bits[i:i + 5], 2)] for i in range(0, 65, 5))
    return f"{name}_{code}"


def _xml(path: Path):
    try:
        return ET.parse(path)
    except (OSError, ET.ParseError):
        return None


def _find(tree, tag: str):
    return next((el for el in tree.iter() if el.tag.split("}")[-1] == tag), None) if tree is not None else None


def xbox() -> list[dict]:
    out = []
    for root in xbox_roots():
        try:
            dirs = sorted(d for d in root.iterdir() if d.is_dir())
        except OSError:
            continue
        for d in dirs:
            content = next((c for c in (d / "Content", d) if (c / "MicrosoftGame.config").exists()), None)
            if not content:
                continue
            config, manifest = _xml(content / "MicrosoftGame.config"), _xml(content / "appxmanifest.xml")
            visuals, identity = _find(config, "ShellVisuals"), _find(config, "Identity")
            name = visuals.get("DefaultDisplayName") if visuals is not None else ""
            if not name or name.startswith("ms-resource:"):
                name = d.name
            app = _find(manifest, "Application")
            if app is None:
                app = _find(config, "Executable")
            launch, gid = None, d.name
            if identity is not None and identity.get("Name") and identity.get("Publisher"):
                gid = package_family(identity.get("Name"), identity.get("Publisher"))
                app_id = (app.get("Id") if app is not None else "") or "Game"
                launch = {"exe": "explorer.exe", "args": f"shell:AppsFolder\\{gid}!{app_id}"}
            # Windows' list of apps: it has a link for one app's own page, but Windows 11 shows the whole list anyway
            out.append(_entry("xbox", gid, name, launch, content, uninstall={"url": "ms-settings:appsfeatures"}))
    return out


# ------------------------------------------------------------------ GOG Galaxy (owned games, last played)
GALAXY_STORES = {"steam": "steam", "gog": "gog", "epic": "epic", "origin": "ea", "uplay": "ubisoft",
                 "battlenet": "battlenet", "xboxone": "xbox", "xbox": "xbox", "rockstar": "rockstar",
                 "riot": "riot", "amazon": "amazon", "psn": "psn"}
# On PlayStation, the extras and trials that come with a game are listed like games
_NOT_A_PS_GAME = re.compile(
    r"\bart ?book|\bcomics?\b|sound ?track|bonus content|digital content|\bavatars?\b|\btheme$|official music|^the art of|"
    r"\bdemo\b|\bdémo\b|demoversion|демо|体験版|體驗版|체험판|\bbeta\b|\btrial\b|アートブック|ボーナス|サウンドトラック|^(netflix|youtube|spotify|twitch|disney\+?|prime video|plex|apple tv|apple music|ign|media player|hulu|crunchyroll|tubi|dazn|pluto tv|hbo max|max|paramount\+?|peacock( tv)?)$", re.I)


def _when(value) -> int:
    """Galaxy writes dates as text in UTC; numbers are taken as they are."""
    if isinstance(value, (int, float)):
        return int(value)
    try:
        when = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return 0
    return max(0, int((when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()))


def _json(value) -> dict:
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


_galaxy_lock = threading.RLock()
_galaxy_copied: dict[Path, float] = {}


@contextmanager
def galaxy_db(max_age: float = 0):
    """GOG Galaxy's database, or None. Galaxy keeps the file open, so only a copy is ever read; the
    copy may be max_age seconds old. Its newest changes can still be in the -wal file."""
    db = Path(os.environ.get("KURA_GALAXY_DB") or program_data() / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db")
    if not db.exists():
        yield None
        return
    copy = paths.DATA_DIR / "galaxy-copy" / "galaxy.db"
    with _galaxy_lock:
        if not copy.exists() or time.time() - _galaxy_copied.get(copy, 0) > max_age:
            _galaxy_copied.pop(copy, None)
            copy.parent.mkdir(parents=True, exist_ok=True)
            for end in ("-wal", "-shm"):
                copy.with_name(copy.name + end).unlink(missing_ok=True)
            shutil.copy2(db, copy)
            wal = db.with_name(db.name + "-wal")
            if wal.exists():
                shutil.copy2(wal, copy.with_name(copy.name + "-wal"))
            _galaxy_copied[copy] = time.time()
        con = sqlite3.connect(str(copy))
        try:
            yield con
        finally:
            con.close()


def maybe(con: sqlite3.Connection, sql: str, *args) -> list:
    """For tables that only some Galaxy versions have."""
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def gog_galaxy() -> list[dict]:
    with galaxy_db() as con:
        return _read_galaxy(con) if con else []


def _read_galaxy(con: sqlite3.Connection) -> list[dict]:
    pieces: dict[str, dict] = {}
    for key, kind, value in con.execute(
            "SELECT gp.releaseKey, t.type, gp.value FROM GamePieces gp JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId "
            "WHERE t.type IN ('title', 'originalTitle', 'originalImages', 'dlcs', 'allGameReleases')"):
        pieces.setdefault(str(key), {})[kind] = value
    owned = [str(r[0]) for r in con.execute("SELECT DISTINCT releaseKey FROM LibraryReleases ORDER BY releaseKey")]
    played: dict[str, int] = {}
    for key, value in maybe(con, "SELECT gameReleaseKey, lastPlayedDate FROM LastPlayedDates"):
        played[str(key)] = max(played.get(str(key), 0), _when(value))
    minutes = {str(k): int(m or 0) for k, m in maybe(con, "SELECT releaseKey, MAX(minutesInGame) FROM GameTimes GROUP BY releaseKey")}
    achieved = {str(k): [int(got or 0), n] for k, got, n in maybe(
        con, "SELECT gameReleaseKey, SUM(isUnlocked), COUNT(*) FROM UserAchievements GROUP BY gameReleaseKey")}
    skip = {str(r[0]) for r in maybe(con, "SELECT releaseKey FROM ReleaseProperties WHERE isDlc = 1")}
    skip |= {str(r[0]) for r in maybe(con, "SELECT releaseKey FROM UserReleaseProperties WHERE isHidden = 1")}
    # What Galaxy itself doesn't show: gifts ("... - Amazon Prime") and bundles, whose games have an entry of their own, and
    # betas and goodies. Galaxy can't install them either.
    skip |= {str(r[0]) for r in maybe(con, "SELECT releaseKey FROM ReleaseProperties WHERE isVisibleInLibrary = 0")}
    for p in pieces.values():
        skip |= {str(d) for d in _json(p.get("dlcs")).get("dlcs") or []}

    out, playstation = [], []
    for key in owned:
        prefix, _, gid = key.partition("_")
        store, p = GALAXY_STORES.get(prefix.lower()), pieces.get(key, {})
        name = clean(_json(p.get("title")).get("title") or _json(p.get("originalTitle")).get("title"))
        if not store or not gid or key in skip or not name or JUNK.search(name):
            continue
        e = _entry(store, gid, name, {"url": "goggalaxy://openGameView/" + quote(gid if store == "gog" else key, safe="")},
                   installed=False, last_played=played.get(key, 0), minutes=minutes.get(key, 0),
                   achieved=achieved.get(key), galaxy=[key],
                   cover_url=str(_json(p.get("originalImages")).get("verticalCover") or ""))
        if store == "psn":
            if not _NOT_A_PS_GAME.search(name):
                same = [str(r) for r in _json(p.get("allGameReleases")).get("releases") or []]
                playstation.append((min(same, default=key), {**e, "launch": None, "console": True}))
        else:
            out.append(e)
    return out + _one_per_game(playstation)


def _one_per_game(entries: list[tuple[str, dict]]) -> list[dict]:
    """PlayStation has another number for every region, for PS4 and for PS5: one game can be there 30
    times. Joined by GOG Galaxy's own idea of what's the same game, and by name."""
    games: list[list[dict]] = []
    by: dict[tuple, list[dict]] = {}
    for same, e in entries:
        g = by.get(("game", same)) or by.get(("name", norm(e["name"])))
        if g is None:
            g = []
            games.append(g)
        g.append(e)
        by.setdefault(("game", same), g)
        by.setdefault(("name", norm(e["name"])), g)
    out = []
    for g in games:
        # The version you played most says what it's called; without one, a name in our alphabet
        g.sort(key=lambda e: (-e["minutes"], -e["last_played"], not e["name"].isascii(), e["id"]))
        best = max((e["achieved"] for e in g if e["achieved"]), default=None)
        out.append({**g[0], "id": min(e["id"] for e in g), "also": sorted(e["id"] for e in g)[1:],
                    "minutes": sum(e["minutes"] for e in g), "last_played": max(e["last_played"] for e in g),
                    "achieved": best, "galaxy": [k for e in g for k in e["galaxy"]],
                    "cover_url": next((e["cover_url"] for e in g if e["cover_url"]), "")})
    return out


# In order of trust: when two readers know the same copy, the first one's details win. EA is last, because its
# names have editions and years in them.
READERS = {"steam": steam, "epic": epic, "gog": gog, "programs": programs, "ubisoft": ubisoft, "xbox": xbox,
           "galaxy": gog_galaxy, "ea": ea.games, "gog_log": goglog.games}


def scan_all() -> tuple[dict[str, list[dict]], dict[str, str]]:
    """What every reader found, and the readers that failed (name -> what went wrong)."""
    found, errors = {}, {}
    for name, reader in READERS.items():
        try:
            found[name] = reader()
        except Exception as exc:  # one broken launcher must never stop the others
            errors[name] = f"{exc.__class__.__name__}: {exc}"
    return found, errors
