"""DLC on a game's page: what you have, what's on this PC, what you don't have."""

import json
import struct
import threading
import time

import covers
import dlc
import ea
import fake_pc
import kura
import launch
import library
import paths
import pytest
import steamfiles
import steamscan

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


@pytest.fixture(autouse=True)
def nobody_still_looking():
    """A look that's still going on must not answer in the next test."""
    yield
    for t in [t for t in threading.enumerate() if t.name == "dlc"]:
        t.join(5)


@pytest.fixture
def shop(monkeypatch):
    monkeypatch.setattr(covers, "_data", lambda r: r if isinstance(r, dict) else {})
    monkeypatch.setattr(covers, "_get", lambda address, params=None: fake_pc.dlc_answers(address, params or {}))


@pytest.fixture
def scanned(pc):
    library.scan()
    return pc


def told(name, st="steam"):
    """Ask as the page does, until it's known."""
    copy = next(c for g in library.games() for c in g["copies"] if c["store"] == st and c["name"] == name)
    for _ in range(200):
        said = dlc.of([copy])[copy["id"]]
        if not said.get("asking"):
            return said
        time.sleep(0.02)
    pytest.fail("no answer")


def states(said):
    return {r["name"]: r["state"] for r in said["list"]}


# ------------------------------------------------------------------ Steam
def test_steam_says_what_you_have_and_what_is_here(scanned, shop):
    said = told("Lantern Road")
    got = states(said)
    assert got["High Resolution Textures"] == "not"          # yours, with a download, and not on this PC
    assert got["Crowns of the North"] == got["The Glass Desert"] == "in"
    assert got["Royal Banner Pack"] == "game" and got["Songs of the Road"] == "game"  # the second only has files for a Mac
    assert got["The Old Expansion"] == "game"                # not in the shop any more, and only the game names it
    assert got["The Iron Coast"] == ""                       # a free weekend that's over doesn't make it yours
    assert got["Only With Your Subscription"] == ""
    assert said["all"] and said["sure"] and said["choose"] and len(got) == 21
    assert [r["state"] for r in said["list"][:3]] == ["not", "in", "in"]  # what you still have to install comes first


def test_prices_and_links(scanned, shop):
    rows = {r["name"]: r for r in told("Lantern Road")["list"]}
    half = rows["Voices of the Old Kings"]
    assert (half["price"], half["currency"], half["off"]) == (164.5, "ZAR", 50)
    assert half["url"] == "https://store.steampowered.com/app/10011/"
    assert rows["Map Painter's Kit"]["soon"] and rows["Map Painter's Kit"]["price"] is None
    assert not rows["Free Hat"]["soon"] and rows["Free Hat"]["price"] is None


def test_not_installed_only_says_yours(scanned, shop):
    said = told("Never Installed")
    assert states(said) == {"The Attic": "yours", "The Cellar": ""} and not said["choose"]


def test_no_dlc_at_all(scanned, shop):
    said = told("Paper Moon")
    assert said["list"] == [] and said["all"]


def test_unticked_in_steam(scanned, shop, monkeypatch):
    real = steamscan.manifest
    monkeypatch.setattr(steamscan, "manifest", lambda n: {**real(n), "userconfig": {"disableddlc": "10004,10006"}})
    assert states(told("Lantern Road"))["Royal Banner Pack"] == "not"


def test_without_the_shop_yours_still_show(scanned):
    said = told("Lantern Road")
    assert len(said["list"]) == 6 and all(r["state"] for r in said["list"]) and not said["all"]
    assert told("Paper Moon")["list"] == [] and not dlc.of([library.find_copy("steam:300")])["steam:300"]["all"]  # so the page doesn't say "None"


@pytest.mark.parametrize("damage", ["gone", "another layout", "cut off", "nonsense"])
def test_steam_changed_its_files(scanned, shop, damage):
    home = steamscan.steam_dir()
    for f in [home / "appcache" / "packageinfo.vdf", *(home / "appcache" / "appinfo").glob("*.vdf")]:
        data = f.read_bytes()
        if damage == "gone":
            f.unlink()
        else:
            f.write_bytes({"another layout": struct.pack("<I", 7) + data[4:], "cut off": data[:len(data) * 2 // 3], "nonsense": data[:60] + b"\x09\xff" * 400}[damage])
    said = told("Lantern Road")
    assert not said["sure"] and said["all"]
    assert {n for n, s in states(said).items() if s} == {"Crowns of the North", "The Glass Desert"}  # the game's own file still says what's here


def test_only_the_games_information_is_gone(scanned, shop):
    for f in (steamscan.steam_dir() / "appcache" / "appinfo").glob("*.vdf"):
        f.unlink()
    got = states(told("Lantern Road"))
    assert got["Crowns of the North"] == "in" and got["Royal Banner Pack"] == "yours"  # nobody says if it needs a download


def test_the_list_of_packages_is_read_once(scanned, monkeypatch):
    first = steamfiles.owned()
    monkeypatch.setattr(steamfiles, "_packages", lambda data: pytest.fail("read again"))
    assert steamfiles.owned() is first and 10004 in first and 10010 not in first


# ------------------------------------------------------------------ the other stores
def test_gog(scanned, shop):
    said = told("Bramble Court", "gog")
    assert states(said) == {"The Cellar": "in", "The Attic": ""} and said["all"] and said["sure"]  # no tests of GOG's own, no odd links
    assert told("Old Lighthouse", "gog") == {"list": [], "all": True, "sure": True, "choose": False}


def test_gog_without_galaxy(scanned, shop, monkeypatch, tmp_path):
    monkeypatch.setenv("KURA_GALAXY_DB", str(tmp_path / "gone.db"))
    said = told("Bramble Court", "gog")
    assert states(said) == {"The Cellar": "in", "The Attic": ""} and not said["sure"]


def test_epic(scanned):
    said = told("Paper Harbor: The Voyage", "epic")
    assert states(said) == {"Harbor Lights": "not", "Night Shift": "in"} and not said["all"]
    assert told("Star Harbor 2", "epic") == {"list": [], "all": False, "sure": True, "choose": False}  # it has DLC, but none is yours
    assert states(told("Glass Orchard", "epic")) == {"Bonus Level": "in"}                             # Epic's old launcher


def test_ea(scanned):
    offer = lambda name, kind, title, **more: {"content": "1", "name": name, "type": kind, "ends": "", "title": title, "asked": 1, **more}
    ea._known().update(seen={"OFB-1": {"slug": "racer-y", "shops": [""]}, **{i: {"slug": "", "shops": []} for i in ("A", "C", "D", "E")}, "B": {"slug": "", "shops": ["EPIC"]}},
                       offers={"OFB-1": offer("Racer Y", "FullGame", "77"), "A": offer("Racer Y Night Laps", "Expansion", "77"), "B": offer("Racer Y: Bought At Epic", "Addon", "77"),
                               "C": offer("Racer Y Open Beta", "None", "77"), "D": offer("Other Game's Pack", "Addon", "78"), "E": offer("Racer Y Old Pass", "Addon", "77", ends="2019-01-01T00:00:00")})
    said = told("Racer Y", "ea")
    assert states(said) == {"Night Laps": "yours"} and not said["all"]


def test_a_store_that_doesnt_say(scanned, shop):
    assert told("Racer Z", "ea") == {}
    for g in library.games():
        for c in g["copies"]:
            if c["store"] in ("xbox", "psn", "ubisoft", "battlenet"):
                assert dlc.of([c]) == {c["id"]: {}}


# ------------------------------------------------------------------ names, keeping it, the page
@pytest.mark.parametrize("name, short", [("Lantern Road - Old Lamps", "Old Lamps"), ("Lantern Road™: Old Lamps", "Old Lamps"), ("Lantern Road Old Lamps", "Old Lamps"),
                                         ("Lantern Road 2 Soundtrack", "Lantern Road 2 Soundtrack"), ("Lantern Road II - Lamps", "Lantern Road II - Lamps"),
                                         ("Lantern Roadside", "Lantern Roadside"), ("Lantern Road", "Lantern Road"), ("Lantern Road - ", "Lantern Road -"), ("Lamps", "Lamps")])
def test_short_names(name, short):
    assert dlc._short(name, "Lantern Road") == short == dlc._short(name, "Lantern Road: Deluxe Edition")


def test_the_shop_is_asked_once_and_this_pc_again(scanned, monkeypatch):
    asked, told_page = [], []
    monkeypatch.setattr(covers, "_data", lambda r: r)
    monkeypatch.setattr(covers, "_get", lambda address, params=None: asked.append(1) or fake_pc.dlc_answers(address, params))
    assert states(told("Lantern Road"))["High Resolution Textures"] == "not"
    monkeypatch.setattr(library, "touch", lambda: told_page.append(1))
    monkeypatch.setattr(dlc, "HERE_FRESH", -1)

    def again():
        told("Lantern Road")
        for t in [t for t in threading.enumerate() if t.name == "dlc"]:
            t.join(5)
    again()
    assert not told_page                                      # nothing new, so the page isn't sent round in circles
    fake_pc.acf(steamscan.steam_dir(), 100, "Lantern Road", dlc=(10001, 10002, 10003))  # you ticked it in Steam
    again()
    assert told_page and states(told("Lantern Road"))["High Resolution Textures"] == "in" and len(asked) == 1


def test_what_the_page_gets_and_the_button(scanned, shop):
    web = kura.app.test_client()
    told("Lantern Road")
    d = web.get("/api/game", query_string={"id": "steam:100"}, headers=HOST).json
    assert json.dumps(d["dlc"]) and len(d["dlc"]["steam:100"]["list"]) == 21
    r = web.post("/api/dlc", json={"copy": "steam:100", "url": "steam://uninstall/100"}, headers=HOST)
    assert r.json["started"] == "steam://gameproperties/100"  # K.U.R.A. makes the link itself
    for copy, words in (("steam:900", "once it is"), ("gog:1001", "in GOG itself"), ("steam:1; x", "Rescan")):
        r = web.post("/api/dlc", json={"copy": copy}, headers=HOST)
        assert r.status_code == 400 and words in r.json["error"]
    with pytest.raises(launch.LaunchError):
        launch.choose_dlc("")


def test_a_dlc_opens_in_steam_itself(scanned):
    web = kura.app.test_client()
    show = lambda copy, number: web.post("/api/dlc/show", json={"copy": copy, "dlc": number}, headers=HOST)
    assert show("steam:100", "10011").json["started"] == "steam://store/10011"
    assert show("steam:900", "90002").json["started"] == "steam://store/90002"  # the game doesn't have to be installed
    for copy, number in (("steam:100", "1/../../uninstall/100"), ("steam:100", ""), ("gog:1001", "1008"), ("steam:1", "2")):
        assert show(copy, number).status_code == 400
