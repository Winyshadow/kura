import json

import gamescan
import launch
import library
import names
import pytest
import store


def games():
    return {g["id"]: g for g in library.view()["games"]}


def named(name):
    return [g for g in library.view()["games"] if g["name"] == name]


def stores(g):
    return [(c["store"], c["installed"]) for c in g["copies"]]


@pytest.mark.parametrize("a, b, same", [
    ("Baldur's Gate 3", "Baldurs Gate III", False),
    ("Baldur's Gate 3", "BALDURS GATE 3", True),
    ("Control", "Control Ultimate Edition", True),
    ("The Witcher 3: Wild Hunt - Game of the Year Edition", "The Witcher 3: Wild Hunt", True),
    ("Skyrim", "Skyrim Special Edition", False),
    ("Path of Exile", "Path of Exile 2", False),
    ("Tom Clancy's Rainbow Six Siege", "Rainbow Six Siege", True),
    ("Total War: Warhammer 2", "Warhammer 2", False),
    ("Superhot", "SUPERHOT - Windows 10", True),
    ("Watch Dogs 2", "WATCH_DOGS® 2", True),
    ("Rage 2", "RAGE 2 (PC)", True),
    ("Bridge Constructor: The Walking Dead", "The Walking Dead", False),
    ("Sid Meier's Civilization VI", "Civilization VI", True),
    ("Ultimate Edition", "Ultimate Edition", True),
])
def test_same_game(a, b, same):
    c = lambda st, n: {"id": f"{st}:1", "store": st, "name": n}
    assert (len(library.group([c("steam", a), c("epic", b)])) == 1) is same
    assert len(library.group([c("steam", a), {**c("steam", b), "id": "steam:2"}])) == 2  # never within one store


def test_other_alphabets_keep_their_name():
    assert names.key("原神") == "原神"


def test_the_whole_pc(pc):
    library.scan()
    assert stores(*named("Ashfall Keep Deluxe Edition")) == [("steam", True), ("epic", True)]
    assert len(named("Paper Moon")) == 2                       # two different games, both on Steam
    assert stores(*named("Star Harbor 2")) == [("steam", True), ("epic", False), ("psn", False)]
    assert stores(*named("Paper Harbor: The Voyage")) == [("epic", True)]  # the name comes from Galaxy
    assert stores(*named("Lantern Road")) == [("steam", True)]  # Galaxy knew the same copy
    assert stores(*named("Racer X")) == [("steam", True)]       # EA lists it too, but it's Steam's
    assert stores(*named("Bramble Court")) == [("gog", True)]
    assert stores(*named("Overwatch 2")) == [("battlenet", True)]
    assert stores(*named("Tom Clancy's Quiet Harbor Division")) == [("ubisoft", True)]
    assert not named("Quiet Harbor")
    assert not named("Old Lighthouse")[0]["installed"]
    assert {c["store"] for g in library.view()["games"] for c in g["copies"] if c["installed"]} == set(library.STORES) - {"psn"}


def test_favourites_survive_a_restart_and_a_move(pc):
    library.scan()
    g = named("Star Harbor 2")[0]
    assert library.mark("favourites", g["id"], True)
    library._state.update(raw={}, games=[])  # "restart"
    library.load_saved()
    assert named("Star Harbor 2")[0]["favourite"]
    raw = {k: [e for e in v if e["id"] != "400"] for k, v in library._state["raw"].items()}  # gone from Steam
    library._state["games"] = library.build(raw)
    assert named("Star Harbor 2")[0]["favourite"]            # still marked, as the Epic copy
    library.mark("favourites", named("Star Harbor 2")[0]["id"], False)
    assert not named("Star Harbor 2")[0]["favourite"]


def test_saved_list_is_there_before_any_scan(pc, monkeypatch):
    library.scan()
    before = [g["id"] for g in library.view()["games"]]
    library._state.update(raw={}, games=[])
    monkeypatch.setattr(gamescan, "scan_all", lambda: pytest.fail("scanned"))
    library.load_saved()
    assert [g["id"] for g in library.view()["games"]] == before


def test_a_failed_reader_keeps_its_games(pc, monkeypatch):
    library.scan()
    def broken():
        raise OSError("locked")
    monkeypatch.setitem(gamescan.READERS, "galaxy", broken)
    library.scan()
    assert named("Old Lighthouse") and library.view()["errors"].keys() == {"galaxy"}


def test_damaged_files(pc, tmp_path):
    library.scan()
    library.mark("favourites", "steam:100", True)
    library.mark("favourites", "steam:300", True)               # now user.json has a backup with the first one
    (tmp_path / "data" / "user.json").write_bytes(b"\x00" * 50)
    (tmp_path / "data" / "library.json").write_text("{ cut o")
    assert "steam:100" in store.user()["favourites"]
    library.load_saved()                                   # doesn't raise; the scan that follows fills it again
    library.scan()
    library.mark("favourites", "steam:301", True)
    assert {"steam:100", "steam:301"} <= set(json.loads((tmp_path / "data" / "user.json").read_text())["favourites"])


def test_launch_and_recently_played(pc):
    library.scan()
    r = launch.play("epic:Emu")
    assert r["started"].startswith("com.epicgames.launcher://apps/")
    g = named("Ashfall Keep Deluxe Edition")[0]
    assert [c["store"] for c in g["copies"]] == ["steam", "epic"]  # installed at both: Steam, whichever was played last
    assert max(library.view()["games"], key=lambda x: x["last_played"])["id"] == g["id"]
    assert launch.play("battlenet:prometheus")["started"].endswith('Battle.net.exe" --exec="launch Pro"')


def test_steam_goes_first_but_only_when_it_can(monkeypatch):
    def order(steam=False, epic=False, psn_played=9):
        library._put({"steam": [{"store": "steam", "id": "7", "name": "Three Shops", "installed": steam, "launch": {"url": "steam://rungameid/7"}, "last_played": 1}],
                      "epic": [{"store": "epic", "id": "Tern", "name": "Three Shops", "installed": epic, "launch": {"url": "com.epicgames.launcher://apps/Tern"}, "last_played": 5}],
                      "galaxy": [{"store": "psn", "id": "CUSA7", "name": "Three Shops", "installed": False, "launch": None, "console": True, "last_played": psn_played}]})
        (g,) = library.view()["games"]
        return [c["store"] for c in g["copies"]], g["installed"]
    assert order() == (["steam", "epic", "psn"], False)
    assert order(steam=True) == (["steam", "epic", "psn"], True)
    assert order(epic=True) == (["epic", "steam", "psn"], True)    # it's installed from Epic, so that's what Launch starts
    assert order(steam=True, epic=True) == (["steam", "epic", "psn"], True)


def test_showing_a_game_in_galaxy_is_not_playing_it(pc):
    library.scan()
    assert launch.play("gog:1002")["installed"] is False
    assert not named("Old Lighthouse")[0]["last_played"]


def test_launch_says_no(pc):
    library.scan()
    for copy_id in ("steam:999", "battlenet:newthing"):
        with pytest.raises(launch.LaunchError):
            launch.play(copy_id)
    with pytest.raises(launch.LaunchError):
        launch.start({"store": "steam", "launch": {"url": "file:///C:/x.exe"}})


def test_missing_launcher_is_said_in_words(monkeypatch):
    monkeypatch.setattr(launch.paths, "DRY_RUN", False)
    monkeypatch.setattr(launch, "_registered", lambda s: False)
    monkeypatch.setattr(launch.os, "startfile", lambda *a: pytest.fail("started something"), raising=False)
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: pytest.fail("started something"))
    with pytest.raises(launch.LaunchError, match="The EA app isn't installed"):
        launch.start({"store": "ea", "launch": {"url": "origin2://game/launch?offerIds=1"}})
    with pytest.raises(launch.LaunchError, match="Rescan"):
        launch.start({"store": "riot", "launch": {"exe": r"C:\gone\RiotClientServices.exe", "args": ""}})


def test_a_large_library_is_quick():
    import time
    raw = {"steam": [{"store": "steam", "id": str(i), "name": f"Game Number {i} of the Long List", "installed": True} for i in range(3000)],
           "galaxy": [{"store": "epic", "id": str(i), "name": f"Game Number {i} of the Long List", "installed": False} for i in range(3000)]}
    started = time.perf_counter()
    raw[library.ACCOUNT] = [{**e, "installed": False} for e in raw["steam"]]
    built = library.build(raw)
    assert len(built) == 3000 and time.perf_counter() - started < 3
