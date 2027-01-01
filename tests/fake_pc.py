"""A made-up PC with every launcher on it, for the tests and for demo.py. Nothing here is real."""

import json
import os
import sqlite3
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

NOW = 1_798_500_000
KEY = "0123456789ABCDEF0123456789ABCDEF"  # made up, like everything here
ME = 76561190000000001
OWNED = {100: "Lantern Road", 200: "Ashfall Keep™ Deluxe Edition", 300: "Paper Moon", 301: "Paper Moon", 302: "Paper Moon",
         500: "Still Downloading", 910: "Salt and Cinders", 911: "Glass Orchard", 912: "The Ninth Ferry", 913: "Quiet Orbit",
         914: "Marrow Gate", 915: "Little Tin Kingdom", 916: "Thornwood Express", 917: "Old Lighthouse", 918: "",
         1493710: "Proton Experimental"}


def steam_answers(path: str, params: dict, inside: str = "response") -> dict:
    """Stands in for steamweb._get: Steam, as asked by the owner of ME with KEY."""
    import steamweb
    if "GlobalAchievement" in path:
        return {"achievements": [{"name": "A", "percent": "81.4"}, {"name": "B", "percent": "12.5"}, {"name": "C", "percent": 0.7}]}
    if params["key"].upper() != KEY:
        raise steamweb.SteamError("Steam doesn't accept this key. Copy it again from Steam's key page.")
    if "IPublishedFileService" in path or "GetPlayerSummaries" in path:
        return guide_answers(path, params)
    if "ResolveVanityURL" in path:
        return {"success": 1, "steamid": str(ME)} if params["vanityurl"] == "ronin" else {"success": 42}
    if "GetSchemaForGame" in path:
        return {"availableGameStats": {"achievements": [
            {"name": "A", "displayName": "First Light", "description": "Light a lantern.", "hidden": 0, "icon": "https://steamcdn-a.akamaihd.net/a.jpg", "icongray": "https://steamcdn-a.akamaihd.net/a_off.jpg"},
            {"name": "B", "displayName": "Long Way Home", "description": "Walk the whole road in one night.", "hidden": 0, "icon": "", "icongray": ""},
            {"name": "C", "displayName": "It Was the Moth", "hidden": 1, "icon": "", "icongray": ""}]}}
    if "GetPlayerAchievements" in path:
        return {"achievements": [{"apiname": "A", "achieved": 1, "unlocktime": NOW - 5 * 86400}, {"apiname": "B", "achieved": 0, "unlocktime": 0},
                                 {"apiname": "C", "achieved": 0, "unlocktime": 0}]} if params["appid"] == "100" else {}
    if params["steamid"] != str(ME):
        return {}  # a private profile
    return {"game_count": len(OWNED), "games": [
        {"appid": i, "name": n, "rtime_last_played": NOW - 90 * 86400 if i == 910 else NOW - 3600 if i == 100 else 0,
         "playtime_forever": {100: 2475, 910: 37}.get(i, 0)} for i, n in OWNED.items()]}


def loot_radar_here(local) -> Path:
    """Loot Radar where its setup puts it: an empty file, it can't start."""
    exe = Path(local) / "Programs" / "Loot Radar" / "LootRadar.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    return exe


def radar_answers(path: str, params: dict | None = None, post: bool = False) -> dict:
    """Stands in for radar._get: a running Loot Radar."""
    import time

    def iso(days):
        return time.strftime("%Y-%m-%dT%H:%M:%S.500000+00:00", time.gmtime(time.time() + days * 86400))

    def campaign(name, rewards, start=-3, end=5, got=0, total=None, **more):
        return {"name": name, "rewards": rewards, "starts_at": iso(start), "ends_at": iso(end), "claimed_drops": got, "total_drops": total or len(rewards),
                "linked": True, "no_link": False, "link_url": "https://example.com/link", "sub_only": False, **more}

    def price(appid, name, **more):
        return {"appid": appid, "name": name, "steam": {"text": "R 199.00", "initial_text": "R 398.00", "discount": 50, "price": 199.0, "currency": "ZAR"},
                "gg": {"retail": 9.5, "low_retail": 7.25, "keyshop": 3.1, "currency": "USD"}, "gg_url": "https://gg.deals/game/made-up/", "free": False, "soon": False, **more}

    fx = {"from": "USD", "to": "ZAR", "rate": 18.0}
    if path == "/api/twitch-drops":
        return {"ok": True, "games": [
            {"game_name": "Lantern Road", "appid": "100", "mode": "miner", "campaigns": [
                campaign("Winter Lanterns", ["Frost Lantern", "Frost Lantern", "Ember Cloak"], got=1),
                campaign("Spring Lanterns", ["Blossom Lantern"], start=9, end=20),
                campaign("Autumn Lanterns", ["Old Lantern"], got=1),
                campaign("Long Gone", ["Dust"], end=-1)]},
            {"game_name": "STAR HARBOR 2", "appid": None, "mode": "off", "campaigns": [
                campaign("Harbor Week", ["Gull Hat"], end=0.5, linked=False), campaign("Harbor Friends", ["Gold Gull"], sub_only=True)]},
            {"game_name": "Racer Y", "appid": "ea:racer-y", "mode": "alerts", "campaigns": [campaign("Paid Laps", ["Gold Wheel"], sub_only=True)]},
            {"game_name": "Not Yours", "appid": None, "mode": "off", "campaigns": [campaign("x", ["y"])]},
            {"game_name": "", "campaigns": "?"}, "?"]}
    if path == "/api/deals":
        return {"ok": True, "fx": fx, "rows": [price(4100, "Copper Valley"), price(4200, "Somebody Else's Wish"), {"appid": "x"}, None]}
    if path == "/api/deals/search":
        rows = [price(4301, "Kite Season: The Soundtrack", kind="addon"), price(4300, "Kite Season", kind="game")] if params["q"] == "Kite Season" else []
        return {"ok": True, "rows": rows, "errors": [], "fx": fx}
    return {"ok": True}


def news_answers(appid: str) -> dict:
    """What Steam's news list says about a game."""
    import time
    return {"appnews": {"newsitems": [
        {"title": f"Update {9 - i}" if i % 2 else f"Hello from the road, part {9 - i}", "date": int(time.time()) - i * 6 * 86400 - 60,
         "contents": '[p][img src="{STEAM_CLAN_IMAGE}/1/a.png"][/img][b]Fixed[/b] the lamps &amp; the <i>moths</i>.[/p][list][*][p]Rain.[/p][/*][/list]' * 12, "tags": ["patchnotes"] if i % 2 else [],
         "url": "https://steamstore-a.akamaihd.net/news/externalpost/x/1" if i else "javascript:alert(1)"} for i in range(8)]}}


# DLC on Steam: number -> (name, game, yours, its own download: "" none, or a system)
DLC = {10001: ("Lantern Road - High Resolution Textures", 100, True, "windows"), 10002: ("Lantern Road: Crowns of the North", 100, True, "windows"),
       10003: ("Lantern Road: The Glass Desert", 100, True, "windows"), 10004: ("Lantern Road - Royal Banner Pack", 100, True, ""),
       10005: ("Lantern Road: The Old Expansion", 100, True, ""),  # not sold any more, and it doesn't say which game it's for
       10006: ("Songs of the Road", 100, True, "macos"), 10007: ("Lantern Road: Only With Your Subscription", 100, False, ""),
       **{10010 + i: (f"Lantern Road: {n}", 100, False, "") for i, n in enumerate((
           "The Iron Coast", "Voices of the Old Kings", "Ships and Storms", "Court Fashion Pack", "The Salt Road", "Festivals", "Heirs and Houses",
           "Map Painter's Kit", "The Long Siege", "Free Hat", "Cathedrals", "Beasts of the Hunt", "The Last Emperor", "Wandering Nobles"))},
       20001: ("Ashfall Keep: The Drowned City", 200, True, "windows"), 20002: ("Ashfall Keep: Tides of Ash", 200, False, ""),
       90001: ("Never Installed: The Attic", 900, True, ""), 90002: ("Never Installed: The Cellar", 900, False, "")}


def dlc_answers(address: str, params: dict) -> dict:
    """What the shops of Steam and GOG say about a game's DLC."""
    import time
    if "dlcforapp" in address:
        price = lambda i: {} if i in (10017, 10019) else {"price_overview": {"currency": "ZAR", "initial": 32900, "final": 16450 if i == 10011 else 32900, "discount_percent": 50 if i == 10011 else 0}}
        return {"status": 1, "appid": str(params["appid"]), "dlc": [
            {"id": i, "name": n, "release_date": {"steam": str(int(time.time()) + 9 * 86400) if i == 10017 else "1600000000"}, **price(i)}
            for i, (n, game, _, _) in DLC.items() if str(game) == str(params["appid"]) and i != 10005]}
    sold = lambda i, title, when="2020-01-01T00:00:00+0200", url="https://www.gog.com/en/game/made_up": {"id": i, "title": title, "release_date": when, "links": {"product_card": url}}
    return {"id": 1001, "expanded_dlcs": [sold(1004, "Bramble Court: The Cellar"), sold(1008, "Bramble Court: The Attic"), sold(1009, "Bramble Court [QA]", None),
                                          sold(1010, "Bramble Court: The Trap", url="javascript:alert(1)")]} if address.endswith("/1001") else {"expanded_dlcs": []}


def _packed(d: dict, words: list | None = None) -> bytes:
    """Valve's own format in bytes, as in Steam's files."""
    out = b""
    for k, v in d.items():
        if words is None:
            key = k.encode() + b"\0"
        else:
            if k not in words:
                words.append(k)
            key = struct.pack("<I", words.index(k))
        out += b"\0" + key + _packed(v, words) if isinstance(v, dict) else b"\2" + key + struct.pack("<i", v) if isinstance(v, int) else b"\1" + key + v.encode() + b"\0"
    return out + b"\x08"


def steam_knows(home: Path) -> None:
    """Steam's list of your packages, and what it knows about your games."""
    yours = [*OWNED, 900, *(i for i, d in DLC.items() if d[2])]
    packages = {1: {"status": 0, "appids": {str(n): i for n, i in enumerate(yours) if i != 10004}}, 2: {"status": 2, "appids": {"0": 10004}},  # 2: not sold any more, still yours
                3: {"status": 0, "appids": {"0": 10010}, "extended": {"freeweekend": "1", "expirytime": str(NOW - 86400)}},
                4: {"status": 0, "appids": {"0": 10007}, "extended": {"mastersubscriptionappid": "77"}}}
    data = struct.pack("<II", 0x06565528, 1) + b"".join(struct.pack("<I", i) + bytes(32) + _packed({str(i): {"packageid": i, **p}}) for i, p in packages.items())
    (home / "appcache" / "appinfo").mkdir(parents=True)
    (home / "appcache" / "packageinfo.vdf").write_bytes(data + struct.pack("<I", 0xFFFFFFFF))
    apps = {}
    for i, (name, game, yours, _) in DLC.items():
        if yours:
            apps[i] = {"appinfo": {"appid": i, "common": {"name": name, "type": "DLC", **({} if i == 10005 else {"parent": game})}}}
    for game in (100, 200, 300, 900):
        its = {i: d for i, d in DLC.items() if d[1] == game}
        apps[game] = {"appinfo": {"appid": game, "common": {"name": OWNED.get(game, ""), "type": "Game"}, "extended": {"listofdlc": ",".join(map(str, its))},
                                  "depots": {"1": {"config": {"oslist": "windows"}}, "baselanguages": "english",
                                             **{str(i + 5): {"dlcappid": i, "config": {"oslist": d[3]}} for i, d in its.items() if d[3]}}}}
    for shard in range(4):
        words: list[str] = []
        blobs = [(i, bytes(20) + _packed(x, words)) for i, x in apps.items() if i % 4 == shard]
        index, at = b"", 0
        for i, blob in blobs:
            index += struct.pack("<3I", i, at, len(blob)) + bytes(68)
            at += len(blob)
        table, body = b"\0".join(w.encode() for w in words) + b"\0", b"".join(b for _, b in blobs)
        (home / "appcache" / "appinfo" / f"appinfo_{shard:02x}.vdf").write_bytes(
            struct.pack("<9I", 0x0756442A, 1, shard, 256, len(blobs), len(index), len(words), len(table), len(body)) + bytes(8) + index + table + body)


def guide_answers(path: str, params: dict) -> dict:
    """Steam's service for guides: Lantern Road has some, other games have none."""
    if "QueryFiles" in path:
        assert params["requiredtags[0]"] == "Achievements" and params["filetype"] == 10
        return {"total": 4, "publishedfiledetails": [{"publishedfileid": i, "title": title, "creator": by} for i, title, by in (
            ("11", "How to cheat: 100% Achievements", "1"), ("12", "Moth recipes", "2"), ("13", "A small achievement guide", "3"),
            ("14", "100% Achievements & Secrets", "4"))]} if params["appid"] == "100" else {"total": 0}
    if "GetPlayerSummaries" in path:
        return {"players": [{"steamid": "3", "personaname": "Wick"}, {"steamid": "4", "personaname": "Old Lamp"}]}
    return {"sub_sections": {
        "13": [{"sectionid": "131", "title": "All of them", "sort_order": 0, "description_text":
                "1. First Light\n2. Long Way Home\n[previewyoutube=abcdefghijk;full][/previewyoutube]\nYou need the walk, then [b]It Was the Moth[/b] comes later."}],
        "14": [{"sectionid": "142", "title": "Secrets", "sort_order": 1, "description_text":
                "Achievement #3 - It Was the Moth: leave one lantern open and wait [u]inside[/u]. " + "The moth takes its time. " * 30},
               {"sectionid": "141", "title": "The road", "sort_order": 0, "description_text":
                "[b]First Light[/b]\nLight a lantern.\nAny lantern will do.\n\n[h1]Long Way Home[/h1]\n[previewimg=1;sizeThumb;walk.jpg][/previewimg]\n[b]Requirements[/b]: Walk the whole road in one night."
                "\n[b]Description[/b]: start at dusk, and don't stop at the [Red] inn. See https://example.com/map for a map."}]}[params["publishedfileid"]]}


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=encoding)
    return path


def acf(library: Path, appid, name, played=0, flags=4, folder=None, size=0, dlc=()):
    folder = folder or name.replace(":", "")
    (library / "steamapps" / "common" / folder).mkdir(parents=True, exist_ok=True)
    write(library / "steamapps" / f"appmanifest_{appid}.acf",
          f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n'
          f'\t"SizeOnDisk"\t\t"{size}"\n\t"installdir"\t\t"{folder}"\n\t"LastPlayed"\t\t"{played}"\n'
          + '\t"InstalledDepots"\n\t{\n' + "".join(f'\t\t"{i + 5}"\n\t\t{{\n\t\t\t"manifest"\t\t"1"\n\t\t\t"dlcappid"\t\t"{i}"\n\t\t}}\n' for i in dlc) + '\t}\n'
          + f'\t"UserConfig"\n\t{{\n\t\t"language"\t\t"english"\n\t}}\n}}\n')


def steam(root: Path) -> Path:
    home, second = root / "Steam", root / "SteamLibrary"
    esc = lambda p: str(p).replace("\\", "\\\\")
    write(home / "steamapps" / "libraryfolders.vdf",
          f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{esc(home)}"\n\t\t"apps"\n\t\t{{\n\t\t\t"100"\t\t"5"\n\t\t}}\n\t}}\n'
          f'\t"1"\n\t{{\n\t\t"path"\t\t"{esc(second)}"\n\t}}\n\t"2"\n\t{{\n\t\t"path"\t\t"Q:\\\\Gone"\n\t}}\n}}\n')
    write(home / "config" / "loginusers.vdf",
          f'"users"\n{{\n\t"{ME - 1}"\n\t{{\n\t\t"PersonaName"\t\t"Old Friend"\n\t\t"MostRecent"\t\t"0"\n\t\t"Timestamp"\t\t"1798400000"\n\t}}\n'
          f'\t"{ME}"\n\t{{\n\t\t"PersonaName"\t\t"Test Ronin"\n\t\t"MostRecent"\t\t"1"\n\t\t"Timestamp"\t\t"1798300000"\n\t}}\n}}\n')
    steam_knows(home)
    acf(home, 100, "Lantern Road", NOW - 3600, dlc=(10002, 10003))
    acf(home, 228980, "Steamworks Common Redistributables")
    acf(home, 1493710, "Proton Experimental")
    acf(second, 200, "Ashfall Keep™ Deluxe Edition", NOW - 86400, dlc=(20001,))
    acf(second, 300, "Paper Moon")
    acf(second, 301, "Paper Moon", folder="Paper Moon Remake")          # another game with the same name
    acf(second, 400, "Star Harbor 2", NOW - 9 * 86400)
    acf(second, 500, "Still Downloading", flags=1026)
    acf(second, 600, "Being Updated", NOW - 40 * 86400, flags=1026, size=5000)
    acf(second, 700, "Racer X", folder="Racer X")                      # an EA game bought on Steam
    return home


def epic(root: Path):
    folder = root / "ProgramData" / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    base = {"AppCategories": ["public", "games", "applications"], "CatalogNamespace": "ns1", "CatalogItemId": "item1"}
    items = [
        {**base, "DisplayName": "Ashfall Keep", "AppName": "Emu", "InstallLocation": str(root / "Epic" / "Ashfall")},
        {**base, "DisplayName": "Glass Orchard", "AppName": "Finch", "MainGameAppName": "Finch"},
        {**base, "DisplayName": "Glass Orchard: Bonus Level", "AppName": "FinchDLC", "MainGameAppName": "Finch"},
        {**base, "DisplayName": "Unreal Engine", "AppName": "UE_5", "AppCategories": ["public", "engines"]},
        {**base, "DisplayName": "Half There", "AppName": "Half", "bIsIncompleteInstall": True},
    ]
    for i, m in enumerate(items):
        write(folder / f"{i}.item", json.dumps(m))
    write(folder / "broken.item", "{ not json")


def epic_new(root: Path):
    """Epic's new launcher: one line for every change."""
    folder = root / "Local" / "com.epicgames.eglv2"
    (root / "Epic" / "Paper Harbor").mkdir(parents=True)
    (root / "Epic" / "Slow Boat").mkdir()
    game = {"installationId": "I1", "dir": str(root / "Epic" / "Paper Harbor"), "namespace": "ns9", "itemId": "item9", "artifactId": "Gull"}
    lines = [{"version": 1, "entries": 0}, {**game, "complete": False, "pendingVersion": "1"}, {**game, "complete": True, "version": "1"},
             {**game, "installationId": "I2", "artifactId": "GullPart", "complete": True, "version": "1", "parentInstallationId": "I1"},
             {**game, "installationId": "I3", "artifactId": "Snail", "dir": str(root / "Epic" / "Slow Boat"), "complete": False, "pendingVersion": "1"},
             {**game, "installationId": "I4", "artifactId": "Ghost", "dir": str(root / "Epic" / "Removed"), "complete": True, "version": "1"}]
    write(folder / "installations.jsonl", "\n".join(json.dumps(x) for x in lines) + "\n{ cut o")
    mine = lambda app, item: {"appId": {"namespaceId": "ns9", "itemId": item, "appName": app}, "title": app, "owned": True}
    item = lambda i, title, main=None, others=(): {"item": {"id": i, "title": title, "mainGameItem": {"id": main} if main else None, "dlcItemList": [{"id": o} for o in others]}}
    cache = folder / "cache" / "prod"
    write(cache / "account" / "made-up" / "library-cache.json", json.dumps({"items": [
        mine("Gull", "item9"), mine("GullPart", "part1"), mine("GullMore", "part2"), mine("Snail", "item10"), mine("Heron", "item11"), "?"]}))
    write(cache / "catalog-cache.json", json.dumps({"items": {
        "a": item("item9", "Paper Harbor: The Voyage", others=("part1", "part2", "part3")), "b": item("part1", "Paper Harbor: The Voyage - Night Shift", "item9"),
        "c": item("part2", "Harbor Lights", "item9"), "d": item("item10", "Slow Boat"), "e": item("item11", "Star Harbor 2", others=("part4",)), "f": "?"}}))


def xbox(root: Path) -> Path:
    games = root / "XboxGames"
    write(games / "Tide Runner" / "Content" / "MicrosoftGame.config",
          '<?xml version="1.0"?><Game configVersion="1"><Identity Name="Studio.TideRunner" '
          'Publisher="CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US"/>'
          '<ExecutableList><Executable Name="tide.exe" Id="TideGame"/></ExecutableList>'
          '<ShellVisuals DefaultDisplayName="Tide Runner" PublisherDisplayName="Studio"/></Game>')
    write(games / "Cloud Atlas Racing" / "Content" / "MicrosoftGame.config",
          '<Game><Identity Name="Studio.Cloud" Publisher="CN=X"/><ShellVisuals DefaultDisplayName="ms-resource:Title"/></Game>')
    (games / "GameSave").mkdir()
    return games


def galaxy(root: Path) -> Path:
    db = root / "ProgramData" / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE LibraryReleases (id INTEGER PRIMARY KEY, userId INTEGER, releaseKey TEXT);
        CREATE TABLE GamePieceTypes (id INTEGER PRIMARY KEY, type TEXT);
        CREATE TABLE GamePieces (releaseKey TEXT, gamePieceTypeId INTEGER, userId INTEGER, value TEXT);
        CREATE TABLE LastPlayedDates (userId INTEGER, gameReleaseKey TEXT, lastPlayedDate TEXT);
        CREATE TABLE ReleaseProperties (releaseKey TEXT, isDlc INTEGER, isVisibleInLibrary INTEGER);
        CREATE TABLE GameTimes (userId INTEGER, releaseKey TEXT, minutesInGame INTEGER);
        CREATE TABLE Achievements (gameReleaseKey TEXT, apikey TEXT, imageUnlockedUrl TEXT, imageLockedUrl TEXT, isVisible INTEGER, rarity REAL);
        CREATE TABLE LocalizedAchievements (gameReleaseKey TEXT, apikey TEXT, name TEXT, description TEXT);
        CREATE TABLE UserAchievements (gameReleaseKey TEXT, userId INTEGER, apikey TEXT, unlockTime TEXT, isUnlocked INTEGER);
        CREATE TABLE UserReleaseProperties (releaseKey TEXT, userId INTEGER, isHidden INTEGER);
        INSERT INTO GamePieceTypes VALUES (1, 'title'), (2, 'originalImages'), (3, 'dlcs'), (4, 'originalTitle'),
               (5, 'allGameReleases'), (6, 'summary'), (7, 'meta');
    """)
    owned = {
        "gog_1001": "Bramble Court",             # also installed
        "gog_1002": "Old Lighthouse",            # owned, not installed
        "gog_1003": "Bramble Court Soundtrack",
        "gog_1004": "Bramble Court: The Cellar",  # DLC by the dlcs list
        "gog_1005": "Season Pass",               # DLC by its property
        "gog_1006": "Hidden By Me",
        "gog_1007": "Old Lighthouse - Amazon Prime",  # a gift: Galaxy hides it and can't install it
        "steam_100": "Lantern Road",             # the copy Steam already showed
        "steam_900": "Never Installed",
        "epic_Heron": "Star Harbor 2",           # owned on Epic, installed on Steam
        "origin_OFB-1": "Racer Y",
        "uplay_55": "Tom Clancy's Quiet Harbor Division",
        "epic_Gull": "Paper Harbor: The Voyage",  # installed with Epic's new launcher
        "psn_CUSA1": "Star Harbor 2",            # one PlayStation game under three numbers
        "psn_CUSA2": "スターハーバー2",
        "psn_PPSA3": "Star Harbor 2™",
        "psn_CUSA4": "Star Harbor 2 Digital Art Book",
        "psn_CUSA5": "Kite Season",
        "xboxone_777": "Copper Valley (PC)",     # these five: owned, not installed
        "epic_Wren": "Tin Soldiers Club",
        "origin_OFB-EAST:9": "Racer Z",
        "uplay_66": "Quiet Harbor Nights",
        "uplay_0a1b-2c": "Quiet Harbor Dawn",    # a number Ubisoft Connect doesn't open
        "humble_x": "Unknown Store Game",
        "battlenet_5272175": "Overwatch 2",      # Galaxy numbers Blizzard's games differently
    }
    for key, title in owned.items():
        con.execute("INSERT INTO LibraryReleases (userId, releaseKey) VALUES (1, ?)", (key,))
        con.execute("INSERT INTO GamePieces VALUES (?, 1, 1, ?)", (key, json.dumps({"title": title})))
    con.execute("INSERT INTO GamePieces VALUES ('gog_1002', 2, 1, ?)",
                (json.dumps({"verticalCover": "https://images.gog.com/abc_glx_vertical_cover.webp?namespace=gamesdb", "background": "https://images.gog.com/abc_glx_bg.webp"}),))
    con.execute("INSERT INTO GamePieces VALUES ('gog_1001', 3, 1, ?)", (json.dumps({"dlcs": ["gog_1004"]}),))
    con.execute("INSERT INTO ReleaseProperties VALUES ('gog_1005', 1, 1), ('gog_1007', 0, 0), ('gog_1002', 0, 1)")
    con.execute("INSERT INTO UserReleaseProperties VALUES ('gog_1006', 1, 1)")
    con.execute("INSERT INTO LastPlayedDates VALUES (1, 'gog_1001', '2026-12-20 18:30:00')")
    for key in ("psn_CUSA1", "psn_CUSA2", "psn_PPSA3"):
        con.execute("INSERT INTO GamePieces VALUES (?, 5, 1, ?)", (key, json.dumps({"releases": ["generic_7", *sorted(("psn_CUSA1", "psn_CUSA2", "psn_PPSA3"))]})))
    con.executemany("INSERT INTO GameTimes VALUES (1, ?, ?)", [("psn_CUSA1", 600), ("psn_PPSA3", 90), ("gog_1001", 45), ("gog_1002", 0)])
    con.execute("INSERT INTO LastPlayedDates VALUES (1, 'psn_CUSA1', '2026-11-02 20:00:00')")
    con.execute("INSERT INTO GamePieces VALUES ('gog_1001', 6, 1, ?)", (json.dumps({"summary": "A quiet game about a court full of brambles. " * 12}),))
    con.execute("INSERT INTO GamePieces VALUES ('gog_1001', 7, 1, ?)", (json.dumps(
        {"developers": ["Made Up Studio"], "genres": ["Adventure", "Puzzle"], "releaseDate": 1421971200}),))
    for key, genres, themes, score in (
            ("steam_100", ["Adventure", "Role-playing (RPG)"], ["Fantasy", "Open world"], 88), ("steam_900", ["Adventure", "Role-playing (RPG)"], ["Fantasy", "Horror"], 80),
            ("epic_Heron", ["Strategy", "Simulator"], ["Open world"], 74), ("gog_1002", ["Adventure", "Puzzle"], ["Mystery"], 81), ("epic_Wren", ["Strategy"], ["Comedy"], 0),
            ("origin_OFB-1", ["Racing"], ["Action"], 70), ("origin_OFB-EAST:9", ["Racing"], ["Action"], 77), ("uplay_66", ["Shooter", "Tactical"], ["Stealth", "Open world"], 72),
            ("uplay_55", ["Shooter", "Tactical"], ["Stealth"], 83), ("xboxone_777", ["Simulator"], ["Open world", "Sandbox"], 79)):
        con.execute("INSERT INTO GamePieces VALUES (?, 7, 1, ?)", (key, json.dumps({"genres": genres, "themes": themes, "criticsScore": score})))
    for release, n, got in (("psn_CUSA1", 4, 3), ("psn_PPSA3", 4, 1), ("gog_1001", 6, 2)):
        for i in range(n):
            con.execute("INSERT INTO Achievements VALUES (?, ?, 'https://images.gog.com/on.png', 'https://images.gog.com/off.png', 1, ?)", (release, str(i), 90 / (i + 1) ** 2))
            con.execute("INSERT INTO LocalizedAchievements VALUES (?, ?, ?, 'Do the thing.')", (release, str(i), f"Thing {i + 1}"))
            con.execute("INSERT INTO UserAchievements VALUES (?, 1, ?, ?, ?)", (release, str(i), f"2026-10-0{i + 1} 12:00:00" if i < got else None, int(i < got)))
    con.commit()
    con.close()
    return db


def registry(root: Path):
    """Stand-ins for gamescan.reg_keys and reg_value."""
    def made(*parts) -> str:
        p = root.joinpath(*parts)
        p.mkdir(parents=True, exist_ok=True)
        return str(p)

    write(root / "Galaxy" / "GalaxyClient.exe", "")
    write(root / "EA" / "Racer Y" / "__Installer" / "installerdata.xml",
          "<DiPManifest><contentIDs><contentID>1026</contentID><contentID>71 b</contentID></contentIDs></DiPManifest>")
    rockstar, riot = made("Rockstar", "Launcher"), made("Riot Games", "Riot Client")

    def p(key, name, publisher="", uninstall="", where="", component=""):
        return {"key": key, "DisplayName": name, "Publisher": publisher, "UninstallString": uninstall,
                "InstallLocation": where, "SystemComponent": component}

    uninstall = [
        p("Steam App 100", "Lantern Road", "Someone", '"steam.exe" steam://uninstall/100'),
        p("{EA-1}", "Racer Y", "Electronic Arts", r'"C:\x\EAInstaller\Racer Y\Cleanup.exe" uninstall_game', str(root / "EA" / "Racer Y")),
        p("{EA-2}", "Racer X", "Electronic Arts", r'"C:\x\EAInstaller\Racer X\Cleanup.exe"',
          str(root / "SteamLibrary" / "steamapps" / "common" / "Racer X") + "\\"),
        p("{EA-3}", "EA app", "Electronic Arts", r"EA Desktop\setup.exe"),
        p("Battle.net", "Battle.net", "Blizzard Entertainment", "Battle.net.exe --uninstall", made("Battle.net")),
        p("Overwatch", "Overwatch 2", "Blizzard Entertainment",
          r'"C:\ProgramData\Battle.net\Agent\Blizzard Uninstaller.exe" --lang=enUS --uid=prometheus --displayname="Overwatch 2"', made("OW")),
        p("NewGame", "Blizzard Newcomer", "Blizzard Entertainment", '"Blizzard Uninstaller.exe" --uid=newthing', made("BN")),
        p("Rockstar Games Launcher", "Rockstar Games Launcher", "Rockstar Games", rockstar + r"\uninstall.exe", rockstar),
        p("{RS-1}", "Dust Riders", "Rockstar Games", f'"{rockstar}\\Launcher.exe" -enableFullMode -uninstall=dust', made("Rockstar", "Dust Riders")),
        p("Riot Game valorant.live", "VALORANT", "Riot Games, Inc",
          f'"{riot}\\RiotClientServices.exe" --uninstall-product=valorant --uninstall-patchline=live', made("Riot Games", "VALORANT")),
        p("Riot Vanguard", "Riot Vanguard", "Riot Games, Inc.", "x"),
        p("Uplay Install 55", "Tom Clancy's Quiet Harbor Division®", "Ubisoft", '"Ubisoft\\upc.exe" uplay://uninstall/55', made("Ubi", "Quiet Harbor")),
        p("1001_is1", "Bramble Court", "GOG.com", r"C:\GOG\unins000.exe", made("GOG", "Bramble Court")),
        p("Amazon/x", "Copper Trail", "Amazon Games", r'"C:\Amazon Games\App\Amazon Game Remover.exe" -m Game -p amzn1.adg.1', made("Amazon", "Copper")),
        p("Ghost", "Long Gone", "Electronic Arts", "eainstaller", str(root / "not there")),
        p("7zip", "7-Zip", "Igor Pavlov", "uninstall.exe"),
    ]
    tables = {
        r"SOFTWARE\WOW6432Node\GOG.com\Games": [
            {"key": "1001", "gameID": "1001", "gameName": "Bramble Court", "path": str(root / "GOG" / "Bramble Court"),
             "exe": str(root / "GOG" / "Bramble Court" / "court.exe"), "launchParam": "-skip", "workingDir": "", "dependsOn": "",
             "uninstallCommand": str(root / "GOG" / "Bramble Court" / "unins000.exe")},
            {"key": "1004", "gameID": "1004", "gameName": "Bramble Court: The Cellar", "path": "", "exe": "",
             "launchParam": "", "workingDir": "", "dependsOn": "1001"}],
        r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs": [
            {"key": "55", "InstallDir": str(root / "Ubi" / "Quiet Harbor") + "/"},
            {"key": "56", "InstallDir": made("Ubi", "Harvest Bell") + "/"}],
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall": uninstall,
    }

    def reg_keys(path, fields, user=False):
        return [] if user else [dict(e) for e in tables.get(path, [])]

    def reg_value(path, field):
        return str(root / "Galaxy") if path.endswith(r"GalaxyClient\paths") else ""

    return reg_keys, reg_value


def new_pc(root: Path, setenv, patch, with_steam: bool) -> Path:
    """Somebody's PC with nothing on it for games, or only Steam: for the first start."""
    import gamescan
    import launch
    nothing = str(root / "none")
    setenv("KURA_STEAM", str(steam(root)) if with_steam else nothing)
    for name in ("PROGRAMDATA", "LOCALAPPDATA", "KURA_GALAXY_DB"):
        setenv(name, nothing)
    setenv("KURA_XBOX", "")
    patch(gamescan, "reg_keys", lambda path, fields, user=False: [])
    patch(gamescan, "reg_value", lambda *a, **k: "")
    patch(launch, "_registered", lambda scheme: with_steam and scheme == "steam")
    return root


def make(root: Path, setenv, patch) -> Path:
    """Build it all in root. setenv(name, value) and patch(object, name, value) come from the caller."""
    setenv("KURA_STEAM", str(steam(root)))
    setenv("PROGRAMDATA", str(root / "ProgramData"))
    setenv("LOCALAPPDATA", str(root / "Local"))
    epic(root)
    epic_new(root)
    setenv("KURA_XBOX", str(xbox(root)))
    setenv("KURA_GALAXY_DB", str(galaxy(root)))
    import gamescan
    keys, value = registry(root)
    patch(gamescan, "reg_keys", keys)
    patch(gamescan, "reg_value", value)
    return root
