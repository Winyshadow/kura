"""Uninstalling: which way per store, that K.U.R.A. always asks first, and the card that follows."""

import shutil
import time

import fake_pc
import gamescan
import kura
import launch
import library
import paths
import playtime
import pytest
import questions
import window

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}

@pytest.fixture(autouse=True)
def scanned(pc):
    library.scan()
    return pc

@pytest.fixture
def web():
    return kura.app.test_client()

def copy(copy_id):
    return next((c for g in library.view()["games"] for c in g["copies"] if c["id"] == copy_id), None)

@pytest.mark.parametrize("copy_id, line", [
    ("steam:100", "steam://uninstall/100"),
    ("epic:Finch", "com.epicgames.launcher://apps/{}?action=uninstall"),
    ("ubisoft:55", "uplay://uninstall/55"),
    ("ubisoft:56", "uplay://uninstall/56"),
    ("ea:1026", r'"C:\x\EAInstaller\Racer Y\Cleanup.exe" uninstall_game'),
    ("battlenet:prometheus", r'"C:\ProgramData\Battle.net\Agent\Blizzard Uninstaller.exe" --lang=enUS --uid=prometheus --displayname="Overwatch 2"'),
    ("riot:valorant", 'RiotClientServices.exe" --uninstall-product=valorant --uninstall-patchline=live'),
    ("rockstar:dust", 'Launcher.exe" -enableFullMode -uninstall=dust'),
    ("amazon:amzn1.adg.1", r'"C:\Amazon Games\App\Amazon Game Remover.exe" -m Game -p amzn1.adg.1'),
    ("gog:1001", 'Bramble Court\\unins000.exe" /SILENT'),
    ("xbox:Studio.TideRunner_8wekyb3d8bbwe", "ms-settings:appsfeatures"),
])
def test_each_store_has_its_own_way(copy_id, line):
    assert copy(copy_id)["can_uninstall"]
    started = launch.uninstall(copy_id, sure=True)["started"]
    start, _, end = line.partition("{}")
    assert started.endswith(end) and (start in started)

def test_kura_always_asks_first(web, monkeypatch):
    monkeypatch.setattr(launch, "start", lambda *a: pytest.fail("it started without asking"))
    for body in ({"copy": "steam:100"}, {"copy": "steam:100", "sure": "yes"}, {"copy": "steam:100", "sure": 1}):
        r = web.post("/api/uninstall", json=body, headers=HOST).json
        assert r["ok"] and r["ask"] and r["name"] == "Lantern Road" and "started" not in r

def test_only_what_is_installed_can_go(web):
    assert not copy("steam:500")["can_uninstall"] and not copy("gog:1002")["can_uninstall"] and not copy("psn:CUSA5")["can_uninstall"]
    r = web.post("/api/uninstall", json={"copy": "gog:1002", "sure": True}, headers=HOST)
    assert r.status_code == 400 and "isn't installed" in r.json["error"]
    assert web.post("/api/uninstall", json={"copy": "steam:123456", "sure": True}, headers=HOST).status_code == 400

def test_not_while_you_play_it(monkeypatch):
    monkeypatch.setattr(playtime, "playing", lambda: {"steam:100"})
    with pytest.raises(launch.LaunchError, match="Close it first"):
        launch.uninstall("steam:100", sure=True)

def test_an_ea_game_from_steam_is_steams(web):
    """Racer X lists itself in Windows too, but it came from Steam."""
    assert launch.uninstall("steam:700", sure=True)["started"] == "steam://uninstall/700"

def test_when_the_uninstaller_is_gone(monkeypatch):
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(launch.os, "startfile", lambda *a: pytest.fail("started"), raising=False)
    with pytest.raises(launch.LaunchError, match="isn't there any more"):
        launch.uninstall("ea:1026", sure=True)

def test_it_starts_outside_the_games_folder(pc, monkeypatch):
    started, watched = [], []
    fake_pc.write(pc / "GOG" / "Bramble Court" / "unins000.exe", "")
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(launch.os, "startfile", lambda *a: started.append(a), raising=False)
    monkeypatch.setattr(library, "watch_uninstall", lambda *a: watched.append(a))
    launch.uninstall("gog:1001", sure=True)
    assert started[0][0].endswith("unins000.exe") and "Bramble" not in started[0][3] and watched == [("gog:1001", None)]
    assert (pc / "GOG" / "Bramble Court" / "unins000.exe").exists()       # K.U.R.A. itself deletes nothing

@pytest.mark.parametrize("line, exe, args", [
    (r'"C:\A b\un.exe" /x "y z"', r"C:\A b\un.exe", '/x "y z"'), (r"C:\A b\un.exe", r"C:\A b\un.exe", ""), (r"C:\A b\un.exe -q", r"C:\A b\un.exe", "-q"),
    ("MsiExec.exe /X{1-2}", "MsiExec.exe", "/X{1-2}")])
def test_windows_lines(line, exe, args):
    assert gamescan.uninstaller(line) == {"exe": exe, "args": args}

def test_a_line_that_makes_no_sense():
    assert gamescan.uninstaller("") is None and gamescan.uninstaller(None) is None and gamescan.uninstaller("remove me") is None

def test_the_card_changes_when_its_gone(pc, monkeypatch):
    front = []
    monkeypatch.setattr(library.time, "sleep", lambda s: None)
    monkeypatch.setattr(window, "take_over_from", lambda programs: front.append(programs) or True)
    looks = []

    def look_again(copy_id, really=library.is_gone):
        looks.append(copy(copy_id)["installed"])
        if len(looks) == 3:                                                # you took a moment to answer Steam
            (pc / "Steam" / "steamapps" / "appmanifest_100.acf").unlink()
        return really(copy_id)
    monkeypatch.setattr(library, "is_gone", look_again)
    library._uninstalling["steam:100"] = time.time()
    library._watch_uninstall("steam:100")
    assert looks == [True, True, True] and front == [questions.PROGRAMS["steam"]] and not library._uninstalling
    c = copy("steam:100")
    assert c is None or not c["installed"]

def test_you_said_no_in_the_store(monkeypatch):
    monkeypatch.setattr(library, "NOT_STARTED_AFTER", 0)
    library._uninstalling["steam:100"] = time.time() - 1
    library._watch_uninstall("steam:100")
    assert copy("steam:100")["installed"] and not library._uninstalling

def test_epic_and_gog_notice_too(pc):
    assert not library.is_gone("epic:Finch") and not library.is_gone("gog:1001")
    shutil.rmtree(pc / "GOG" / "Bramble Court")
    assert library.is_gone("gog:1001")
