import hashlib
import sqlite3

import gamescan
import steamscan


def by_name(entries):
    return {e["name"]: e for e in entries}


def test_steam(pc):
    games = steamscan.steam()
    assert sorted(g["id"] for g in games if g["installed"]) == ["100", "200", "300", "301", "400", "600", "700"]
    assert [g["id"] for g in games if g["installing"]] == ["500"] and not next(g for g in games if g["id"] == "500")["launch"]
    found = {g["id"]: g for g in games}
    assert found["200"]["name"] == "Ashfall Keep Deluxe Edition"
    assert found["100"]["launch"] == {"url": "steam://rungameid/100"}
    assert found["100"]["last_played"] > 0


def test_vdf_with_quotes_and_backslashes():
    v = steamscan.parse_vdf(r'"A" { "Path" "D:\\Games" "Name" "The \"Best\" {One}" "in" { "x" "1" } }')
    assert v == {"a": {"path": "D:\\Games", "name": 'The "Best" {One}', "in": {"x": "1"}}}


def test_epic(pc):
    games = by_name(gamescan.epic())
    assert set(games) == {"Ashfall Keep", "Glass Orchard", "Paper Harbor", "Slow Boat"}  # no DLC, engines, half installs or broken files
    assert games["Glass Orchard"]["launch"]["url"] == \
        "com.epicgames.launcher://apps/ns1%3Aitem1%3AFinch?action=launch&silent=true"
    assert games["Paper Harbor"]["launch"]["url"] == "com.epicgames.launcher://apps/ns9%3Aitem9%3AGull?action=launch&silent=true"
    assert games["Slow Boat"]["installing"] and not games["Slow Boat"]["installed"]


def test_gog_through_galaxy_and_without(pc, monkeypatch):
    (g,) = gamescan.gog()
    assert g["launch"]["exe"].endswith("GalaxyClient.exe")
    assert g["launch"]["args"].startswith("/command=runGame /gameId=1001 /path=\"")
    monkeypatch.setattr(gamescan, "reg_value", lambda *a: "")
    (g,) = gamescan.gog()
    assert g["launch"]["exe"].endswith("court.exe") and g["launch"]["args"] == "-skip"


def test_installed_programs(pc):
    games = by_name(gamescan.programs())
    assert {n: g["store"] for n, g in games.items()} == {
        "Racer Y": "ea", "Racer X": "ea", "Overwatch 2": "battlenet", "Blizzard Newcomer": "battlenet",
        "Dust Riders": "rockstar", "VALORANT": "riot", "Tom Clancy's Quiet Harbor Division": "ubisoft",
        "Bramble Court": "gog", "Copper Trail": "amazon"}
    launch = {n: g["launch"] for n, g in games.items()}
    assert launch["Racer Y"] == {"url": "origin2://game/launch?offerIds=1026,71%20b"}
    assert launch["Overwatch 2"]["exe"].endswith(r"Battle.net\Battle.net.exe")
    assert launch["Overwatch 2"]["args"] == '--exec="launch Pro"'
    assert launch["Blizzard Newcomer"] is None  # a game this version doesn't know: listed, but no guess
    assert launch["Dust Riders"]["exe"].endswith("Launcher.exe")
    assert launch["Dust Riders"]["args"] == f'-launchTitleInFolder "{pc / "Rockstar" / "Dust Riders"}"'
    assert launch["VALORANT"]["exe"].endswith("RiotClientServices.exe")
    assert launch["VALORANT"]["args"] == "--launch-product=valorant --launch-patchline=live"
    assert launch["Tom Clancy's Quiet Harbor Division"] == {"url": "uplay://launch/55/0"}
    assert launch["Copper Trail"] == {"url": "amazon-games://play/amzn1.adg.1"}


def test_ubisoft_records(pc):
    assert {g["id"]: g["name"] for g in gamescan.ubisoft()} == {"55": "Quiet Harbor", "56": "Harvest Bell"}


def test_xbox(pc):
    games = by_name(gamescan.xbox())
    assert set(games) == {"Tide Runner", "Cloud Atlas Racing"}
    # Microsoft's own publisher code is well known, so this proves the calculation
    assert games["Tide Runner"]["launch"] == {
        "exe": "explorer.exe", "args": r"shell:AppsFolder\Studio.TideRunner_8wekyb3d8bbwe!TideGame"}
    assert games["Cloud Atlas Racing"]["launch"]["args"].endswith("!Game")


def test_galaxy(pc):
    games = by_name(gamescan.gog_galaxy())
    assert set(games) == {"Bramble Court", "Old Lighthouse", "Lantern Road", "Never Installed", "Star Harbor 2",
                          "Racer Y", "Tom Clancy's Quiet Harbor Division", "Overwatch 2", "Paper Harbor: The Voyage", "Kite Season",
                          "Copper Valley (PC)", "Tin Soldiers Club", "Racer Z", "Quiet Harbor Nights", "Quiet Harbor Dawn"}
    assert not any(g["installed"] for g in games.values())
    assert games["Bramble Court"]["last_played"] == 1797791400  # 20 December 2026, 18:30 UTC
    assert games["Old Lighthouse"]["cover_url"].startswith("https://images.gog.com/")
    (ps,) = [g for g in gamescan.gog_galaxy() if g["store"] == "psn" and g["name"] == "Star Harbor 2"]
    assert ps["minutes"] == 690 and ps["achieved"] == [3, 4] and ps["also"] == ["CUSA2", "PPSA3"] and ps["console"] and not ps["launch"]
    assert games["Old Lighthouse"]["launch"] == {"url": "goggalaxy://openGameView/1002"}


def test_galaxy_file_is_never_changed(pc):
    db = pc / "ProgramData" / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"
    before = hashlib.sha256(db.read_bytes()).digest(), db.stat().st_mtime_ns
    gamescan.gog_galaxy()
    assert (hashlib.sha256(db.read_bytes()).digest(), db.stat().st_mtime_ns) == before
    assert [f.name for f in db.parent.iterdir()] == ["galaxy-2.0.db"]


def test_galaxy_changes_still_in_its_wal_file(pc):
    """While Galaxy is open, its latest changes are only in the -wal file next to the database."""
    db = pc / "ProgramData" / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("INSERT INTO LibraryReleases (userId, releaseKey) VALUES (1, 'gog_2000')")
    con.execute("INSERT INTO GamePieces VALUES ('gog_2000', 1, 1, '{\"title\": \"Just Bought\"}')")
    con.commit()
    try:
        assert "Just Bought" in by_name(gamescan.gog_galaxy())
    finally:
        con.close()


def test_one_broken_reader_does_not_stop_the_rest(pc, monkeypatch):
    def broken():
        raise OSError("locked")
    monkeypatch.setitem(gamescan.READERS, "galaxy", broken)
    found, errors = gamescan.scan_all()
    assert errors == {"galaxy": "OSError: locked"} and found["steam"] and found["epic"]


def test_a_pc_with_nothing_on_it():
    for reader in ("steam", "epic", "xbox", "galaxy"):
        assert gamescan.READERS[reader]() == []
