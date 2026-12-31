"""GOG Galaxy's window goes away once the game is there, and never before; Ubisoft Connect's when you stop playing."""

import os
import subprocess
import sys
import time

import aside
import launch
import library
import paths
import playtime
import pytest
import questions

GAME = {"name": "Bramble Court", "folder": r"C:\GOG\Bramble Court", "launch": {"exe": r"C:\GOG Galaxy\GalaxyClient.exe"}}


@pytest.fixture
def pc_now(monkeypatch):
    """One second per look. "at": what changes at which second."""
    now = {"s": 0, "running": [], "windows": {}, "put_away": [], "at": {}}

    def sleep(_):
        now["s"] += 1
        now.update(now["at"].get(now["s"], {}))
    monkeypatch.setattr(aside.time, "sleep", sleep)
    monkeypatch.setattr(aside.time, "time", lambda: 1000 + now["s"])
    monkeypatch.setattr(playtime, "running", lambda: now["running"])
    monkeypatch.setattr(questions, "_windows", lambda programs: {h: 9 for h, p in now["windows"].items() if p in programs})
    monkeypatch.setattr(aside, "_minimise", lambda h: now["put_away"].append((h, now["s"])))
    return now


COURT = [r"C:\GOG\Bramble Court\bin\Court.exe"]


def test_waits_for_the_games_own_window(pc_now):
    pc_now["windows"] = {1: aside.GALAXY}
    pc_now["at"] = {4: {"running": COURT}, 9: {"windows": {1: aside.GALAXY, 2: "court.exe"}}}
    aside._put_away(GAME)
    assert pc_now["put_away"] == [(1, 9)]  # once, and never the game's window


def test_galaxy_still_asks_something(pc_now):
    """No game yet (a savegame question, an update): its window stays."""
    pc_now["windows"] = {1: aside.GALAXY}
    aside._put_away(GAME)
    assert not pc_now["put_away"]


@pytest.mark.parametrize("program", [r"C:\GOG\Bramble Court\unins000.exe", r"C:\GOG\Bramble Court 2\court.exe"])
def test_other_programs_arent_the_game(pc_now, program):
    pc_now.update(windows={1: aside.GALAXY, 2: "court.exe", 3: "unins000.exe"}, running=[program])
    aside._put_away(GAME)
    assert not pc_now["put_away"]


def test_a_game_without_a_window_we_can_see(pc_now):
    pc_now.update(windows={1: aside.GALAXY}, running=COURT)
    aside._put_away(GAME)
    assert pc_now["put_away"] == [(1, aside.NO_WINDOW + 1)]


def test_a_late_galaxy_window_too(pc_now):
    pc_now.update(windows={2: "court.exe"}, running=COURT)
    pc_now["at"] = {2: {"windows": {1: aside.GALAXY, 2: "court.exe"}}}
    aside._put_away(GAME)
    assert pc_now["put_away"] == [(1, 2)]


JADE = {"store": "ubisoft", "name": "Quiet Harbor", "folder": r"C:\Ubi\Quiet Harbor", "launch": {"url": "uplay://launch/55/0"}}
HARBOR = [r"C:\Ubi\Quiet Harbor\Harbor.exe"]


@pytest.fixture
def ubisoft(pc_now, monkeypatch):
    """Windows with a size: 1 is Ubisoft Connect's big one, 3 a small one."""
    size = {1: questions.SMALL + 1, 2: 2_000_000, 3: 300_000}
    monkeypatch.setattr(questions, "_windows", lambda programs: {h: size[h] for h, p in pc_now["windows"].items() if p in programs})
    monkeypatch.setattr(aside, "_exists", lambda h: h in pc_now["windows"])
    return pc_now


def test_ubisoft_comes_up_when_you_stop(ubisoft):
    ubisoft["windows"] = {3: "upc.exe"}                                    # "Installing DirectX (1/5)": it's busy, so wait
    ubisoft["at"] = {60: {"running": HARBOR, "windows": {2: "harbor.exe"}}, 500: {"running": [], "windows": {}},
                     504: {"windows": {1: "upc.exe", 3: "upc.exe"}}}
    aside._put_ubisoft_away(JADE)
    assert [h for h, _ in ubisoft["put_away"]] == [1] and ubisoft["put_away"][0][1] < 508


def test_ubisofts_window_behind_the_game(ubisoft):
    ubisoft.update(windows={1: "upc.exe", 2: "harbor.exe"}, running=HARBOR)
    ubisoft["at"] = {40: {"windows": {}, "running": []}}
    aside._put_ubisoft_away(JADE)
    assert ubisoft["put_away"] == [(1, 0)]


def test_a_game_that_starts_a_second_program(ubisoft):
    ubisoft.update(windows={2: "harbor.exe"}, running=HARBOR)
    ubisoft["at"] = {20: {"windows": {}, "running": []}, 21: {"windows": {2: "harbor.exe"}, "running": HARBOR},
                     90: {"windows": {1: "upc.exe"}, "running": []}}
    aside._put_ubisoft_away(JADE)
    assert [h for h, _ in ubisoft["put_away"]] == [1] and ubisoft["put_away"][0][1] >= 90


def test_only_after_launch_of_a_gog_or_ubisoft_game(pc, monkeypatch):
    library.scan()
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(launch, "start", lambda copy, what="launch": "started")
    started = []
    monkeypatch.setattr(aside.threading, "Thread", lambda target, args, **_: type("T", (), {"start": lambda self: started.append(args[0]["store"])})())
    copies = [c for g in library.games() for c in g["copies"] if c["installed"]]
    for c in copies:
        launch.play(c["id"])
    through_galaxy = [c for c in copies if "galaxyclient" in str(launch._copy(c["id"])["launch"]).lower()]
    assert through_galaxy and sorted(started) == ["gog"] * len(through_galaxy) + ["ubisoft"] * 2


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_windows_really_minimises_it():
    code = "import tkinter as t; w=t.Tk(); w.geometry('300x200+40+40'); w.title('K.U.R.A. test'); w.after(15000, w.destroy); w.mainloop()"
    p = subprocess.Popen([sys.executable, "-c", code])
    me = {"python.exe", os.path.basename(sys.executable).lower()}
    try:
        for _ in range(40):
            mine = {h for h in questions._windows(me) if _title(h) == "K.U.R.A. test"}
            if mine:
                break
            time.sleep(0.25)
        assert mine
        h = mine.pop()
        aside._minimise(h)
        time.sleep(0.6)
        assert h not in questions._windows(me)
    finally:
        p.kill()


def _title(h):
    import ctypes
    text = ctypes.create_unicode_buffer(64)
    ctypes.windll.user32.GetWindowTextW(ctypes.wintypes.HWND(h), text, 64)
    return text.value
