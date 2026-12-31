"""Open, Start or Get Loot Radar, and telling it where K.U.R.A. is."""

import os
import winreg

import fake_pc
import kura
import library
import paths
import pytest
import radar
import sister

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


@pytest.fixture
def web():
    return kura.app.test_client()


@pytest.fixture
def registry():
    """The throwaway key from conftest, gone again afterwards."""
    def write(app, path):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{sister.KEY}\\{app}") as k:
            winreg.SetValueEx(k, "Open", 0, winreg.REG_SZ, str(path))
    yield write
    for key in (f"{sister.KEY}\\KURA", f"{sister.KEY}\\Loot Radar", sister.KEY):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass


@pytest.fixture
def closed(monkeypatch):
    """Loot Radar is on this PC, and answers as soon as "on" is set."""
    exe, now = fake_pc.loot_radar_here(os.environ["LOCALAPPDATA"]), {"on": False, "asked": []}

    def answers(path, *a, **k):
        now["asked"].append(path)
        if not now["on"]:
            raise radar.Silent("closed")
        return fake_pc.radar_answers(path, *a, **k)
    monkeypatch.setattr(radar, "_get", answers)
    monkeypatch.setattr(radar.time, "sleep", lambda s: now.update(on=True))
    now["exe"] = str(exe)
    return now


def test_get_when_it_is_not_here(pc, web, monkeypatch):
    monkeypatch.setattr(radar, "_get", lambda *a, **k: (_ for _ in ()).throw(radar.Silent("closed")))
    radar.refresh()
    r = library.view()["radar"]
    assert r["state"] == "off" and not r["here"] and r["get"].startswith("https://github.com/")
    monkeypatch.setattr(os, "startfile", lambda *a, **k: pytest.fail("started something"))
    assert web.post("/api/radar/start", json={}, headers=HOST).status_code == 404


def test_start_when_it_is_closed(closed, web, monkeypatch):
    radar.refresh()
    assert library.view()["radar"]["here"] and library.view()["radar"]["state"] == "off"
    threads = []
    monkeypatch.setattr(radar.threading, "Thread", lambda target, **k: threads.append(target) or type("T", (), {"start": lambda s: None})())
    started = []
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(sister, "may_come_forward", lambda: None)
    monkeypatch.setattr(os, "startfile", lambda path, cwd: started.append((path, cwd)))
    for _ in range(2):                                      # pressed twice: it's looked for once
        assert web.post("/api/radar/start", json={}, headers=HOST).status_code == 200
    assert started[0] == (closed["exe"], os.path.dirname(closed["exe"])) and threads == [radar._wait_for_it]
    assert library.view()["radar"]["starting"]
    radar._wait_for_it()
    r = library.view()["radar"]
    assert r["state"] == "on" and not r["starting"]


def test_open_when_it_runs(closed, web):
    closed["on"] = True
    radar.refresh()
    closed["asked"].clear()
    assert web.post("/api/radar/show", json={}, headers=HOST).status_code == 200
    assert closed["asked"] == ["/api/show"]


def test_start_opens_it_when_it_runs_already(closed, web, monkeypatch):
    closed["on"] = True
    monkeypatch.setattr(sister, "start", lambda: pytest.fail("started it twice"))
    assert web.post("/api/radar/start", json={}, headers=HOST).status_code == 200


def test_open_turns_into_start_when_it_was_just_closed(closed, web):
    closed["on"] = True
    radar.refresh()
    closed["on"] = False
    assert web.post("/api/radar/show", json={}, headers=HOST).status_code == 503
    assert library.view()["radar"]["state"] == "off"


def test_only_started_by_the_button(closed, web, monkeypatch):
    monkeypatch.setattr(sister, "start", lambda: pytest.fail("started by itself"))
    radar.refresh()
    web.get("/api/status", headers=HOST)
    library.view()
    web.post("/api/settings", json={"loot_radar": False}, headers=HOST)
    assert web.post("/api/radar/start", json={}, headers=HOST).status_code == 400


def test_windows_refuses(closed, web, monkeypatch):
    def no():
        raise OSError(5, "Access is denied")
    monkeypatch.setattr(sister, "start", no)
    r = web.post("/api/radar/start", json={}, headers=HOST)
    assert r.status_code == 502 and "Access is denied" in r.json["error"]


def test_where_it_says_it_is(registry, tmp_path):
    assert sister.where() == ""
    usual = fake_pc.loot_radar_here(os.environ["LOCALAPPDATA"])
    assert sister.where() == str(usual)                     # older than 3.0: it doesn't say
    bat = tmp_path / "radar" / "START.bat"
    bat.parent.mkdir()
    bat.touch()
    registry("Loot Radar", bat)
    assert sister.where() == str(bat)
    bat.unlink()
    assert sister.where() == str(usual)                     # moved or deleted since


def test_nothing_else_is_ever_started(registry, tmp_path):
    other = tmp_path / "other.exe"
    other.touch()
    folder = tmp_path / "START.bat"
    folder.mkdir()
    for path in (other, folder, "START.bat", r"\\server\share\LootRadar.exe", paths.ROOT / "START.bat", "", "https://example.com/START.bat"):
        registry("Loot Radar", path)
        assert sister.where() == "", path


def test_kura_says_where_it_is(registry, monkeypatch):
    sister.say_where_we_are()
    assert sister.read("KURA") == ""                       # a test copy (KURA_HOME) never does
    monkeypatch.delenv("KURA_HOME")
    sister.say_where_we_are()
    assert sister.read("KURA") == str(paths.ROOT / "START.bat")
    registry("KURA", r"C:\Old\START.bat")
    sister.say_where_we_are()                               # the folder was moved: the last start counts
    assert sister.read("KURA") == str(paths.ROOT / "START.bat")
