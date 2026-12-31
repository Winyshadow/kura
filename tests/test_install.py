"""Install at the other stores: which link opens, what's said when it can't, and the card that follows."""

import json
import time

import fake_pc
import kura
import launch
import library
import paths
import pytest
import xboxstore

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


def copies():
    return {c["id"]: c for g in library.view()["games"] for c in g["copies"]}


@pytest.fixture(autouse=True)
def scanned(pc):
    library.scan()
    return pc


@pytest.fixture
def microsoft(monkeypatch):
    def game(number, title, kind="Game"):
        return {"ProductId": number, "ProductKind": kind, "LocalizedProperties": [{"ProductTitle": title}]}
    answer = [game("ADDONADDON12", "Copper Valley", "Durable"), game("CONSOLE00001", "Copper Valley"), game("WINDOWS00001", "Copper Valley (Win)")]
    asked = []
    monkeypatch.setattr(xboxstore, "_get", lambda title_id: asked.append(title_id) or answer)
    return asked, answer


@pytest.mark.parametrize("copy_id, link", [
    ("epic:Wren", "com.epicgames.launcher://apps/Wren?action=install"),
    ("ea:OFB-EAST:9", "origin2://library/open"),            # EA's catalogue wasn't asked yet: see test_eaapp.py
    ("ubisoft:66", "uplay://install/66"),
])
def test_each_store_has_its_own_link(copy_id, link):
    assert copies()[copy_id]["can_install"]
    assert launch.install(copy_id)["started"] == link


def test_gog_installs_with_galaxys_own_program(monkeypatch):
    assert launch.install("gog:1002")["ask"]
    started = launch.install("gog:1002", sure=True)["started"]
    assert started.endswith('GalaxyClient.exe" /command=installGame /gameId=1002')
    monkeypatch.setattr(launch.gamescan, "galaxy_client", lambda: "")
    assert launch.install("gog:1002")["started"] == "goggalaxy://openGameView/1002"


def test_no_install_button_when_there_is_no_way(pc):
    c = copies()
    assert not c["ubisoft:0a1b-2c"]["can_install"] and c["ubisoft:0a1b-2c"]["can_launch"]  # "Open in GOG Galaxy"
    assert not c["psn:CUSA5"]["can_install"]
    assert not any(x["can_install"] for x in c.values() if x["installed"])


def test_xbox_is_looked_up_only_when_asked(microsoft):
    asked, answer = microsoft
    assert not asked and copies()["xbox:777"]["can_install"]
    assert launch.install("xbox:777")["started"] == "msxbox://game/?productId=WINDOWS00001"
    answer[:] = [answer[1]]
    assert launch.install("xbox:777")["started"].endswith("CONSOLE00001")
    answer[:] = [{"ProductId": "../evil", "ProductKind": "Game"}]
    with pytest.raises(launch.LaunchError, match="doesn't have Copper Valley"):
        launch.install("xbox:777")


def test_microsoft_does_not_answer(monkeypatch):
    def offline(*a, **k):
        raise xboxstore.requests.ConnectionError
    monkeypatch.setattr(xboxstore.requests, "get", offline)
    with pytest.raises(launch.LaunchError, match="Couldn't reach Microsoft's store"):
        launch.install("xbox:777")


def test_a_missing_launcher_comes_with_a_link(monkeypatch):
    monkeypatch.setattr(launch.paths, "DRY_RUN", False)
    monkeypatch.setattr(launch, "_registered", lambda s: False)
    monkeypatch.setattr(launch.os, "startfile", lambda *a: pytest.fail("started something"), raising=False)
    web = kura.app.test_client()
    for copy_id, name, site in (("ea:OFB-EAST:9", "The EA app", "https://www.ea.com/"), ("ubisoft:66", "Ubisoft Connect", "https://www.ubisoft.com/"),
                                ("xbox:777", "The Xbox app", "https://www.xbox.com/")):
        r = web.post("/api/install", json={"copy": copy_id}, headers=HOST)
        assert r.status_code == 400 and r.json["error"].startswith(name + " isn't installed") and r.json["get"].startswith(site)
    assert not library._installing


def test_the_epic_card_follows_an_install(pc):
    log = pc / "Local" / "com.epicgames.eglv2" / "installations.jsonl"
    library._installing["epic:Wren"] = time.time()
    assert library.look_at_installs() and not copies()["epic:Wren"]["installing"]
    folder = pc / "Epic" / "Tin Soldiers"
    folder.mkdir(parents=True)
    line = {"installationId": "I9", "dir": str(folder), "namespace": "n", "itemId": "i", "artifactId": "Wren", "complete": False}
    with log.open("a", encoding="utf-8") as f:
        f.write("\n" + json.dumps(line) + "\n")
    assert library.look_at_installs() and copies()["epic:Wren"]["installing"]
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**line, "complete": True, "version": "1"}) + "\n")
    assert not library.look_at_installs()
    c = copies()["epic:Wren"]
    assert c["installed"] and c["can_launch"] and c["name"] == "Tin Soldiers Club"


def test_an_xbox_install_ends_under_another_number(pc, monkeypatch):
    """Not installed it has its Xbox number, installed its Windows name: still the same card."""
    library._installing["xbox:777"] = time.time()
    assert library.look_at_installs()                       # Xbox doesn't say it's busy, so keep waiting
    real = library.gamescan.READERS["xbox"]
    there = library.gamescan._entry("xbox", "Maker.CopperValley_abc", "Copper Valley", {"exe": "explorer.exe", "args": "x"}, str(pc))
    monkeypatch.setitem(library.gamescan.READERS, "xbox", lambda: [*real(), there])
    assert not library.look_at_installs()
    assert copies()["xbox:Maker.CopperValley_abc"]["installed"] and "xbox:777" not in copies()
    assert library.find_copy("xbox:777")["installed"]


def test_install_takes_a_store_that_is_on_this_pc(monkeypatch):
    def first():
        return next(g for g in library.view()["games"] if g["name"] == "Two Shops")["copies"][0]["store"]
    owned = {"name": "Two Shops", "installed": False}
    galaxy = {"url": "goggalaxy://openGameView/x"}
    library._put({"galaxy": [{**owned, "store": "ubisoft", "id": "a-b", "launch": galaxy, "last_played": 9},
                             {**owned, "store": "ea", "id": "OFB-1", "launch": galaxy, "last_played": 5},
                             {**owned, "store": "epic", "id": "Kiwi", "launch": galaxy}]})
    assert first() == "ea"                                  # Ubisoft Connect can't open that one; EA was played last
    monkeypatch.setattr(launch, "_registered", lambda scheme: scheme != "origin2")
    assert first() == "epic"
