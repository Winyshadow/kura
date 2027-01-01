import os
import sys
import tempfile
from pathlib import Path

# Before any K.U.R.A. module is loaded: a throwaway data folder, another port, and never start a game.
os.environ.update(KURA_HOME=tempfile.mkdtemp(prefix="kura-test-"), KURA_PORT="5597", KURA_DRY_RUN="1")
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "app")]

import pytest

import achievements
import art
import covers
import dlc
import ea
import fake_pc
import gamepass
import guides
import gamescan  # noqa: F401
import launch
import library
import news
import paths
import playtime
import radar
import signin
import sister
import steamfiles
import steamweb
import taste
import ubisoftweb
import window


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    """Every test starts with an empty data folder and no internet."""
    data = tmp_path / "data"
    monkeypatch.setattr(paths, "DATA_DIR", data)
    monkeypatch.setattr(paths, "COVER_DIR", data / "covers")
    monkeypatch.setattr(covers, "_known", None)
    library._state.update(raw={}, games=[], scanned_at=0, synced_at=0, scanning=False, errors={}, steam_error="", ubisoft_at=0, ubisoft_error="", rev=0)
    library._installing.clear()
    library._come_back.clear()
    library._uninstalling.clear()
    monkeypatch.setattr(sister, "KEY", r"Software\solitary_samurai-test")  # never the real one
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(ea, "_kept", None)
    monkeypatch.setattr(ea, "_log", {"changed": None, "busy": {}})
    monkeypatch.setattr(gamepass, "_kept", None)

    def no_web(*a, **k):
        raise ea.requests.ConnectionError
    monkeypatch.setattr(ea, "_ask", no_web)
    monkeypatch.setattr(gamepass, "_get", no_web)
    monkeypatch.setattr(ubisoftweb.requests, "request", no_web)
    monkeypatch.setattr(ubisoftweb, "_numbers", dict)
    monkeypatch.setattr(signin, "ask", lambda which: {})
    monkeypatch.setattr(window, "take_over_from", lambda programs: False)
    monkeypatch.setattr(taste, "_kinds", None)
    art._none.clear()

    def offline(*a, **k):
        raise covers.Offline("test")
    monkeypatch.setattr(covers, "_get", offline)
    monkeypatch.setattr(launch, "_registered", lambda scheme: True)  # every launcher is on the made-up PC

    def no_steam(*a, **k):
        raise steamweb.SteamError("Couldn't reach Steam (test).")
    monkeypatch.setattr(steamweb, "_get", no_steam)

    def no_loot_radar(*a, **k):  # never the real one on this PC
        raise radar.Silent("test")
    monkeypatch.setattr(radar, "_get", no_loot_radar)
    radar.forget()
    for kept in (guides._busy, guides._problems, guides._matched):
        kept.clear()
    dlc._kept.clear()
    dlc._asking.clear()
    steamfiles._owned.update({"from": None, "apps": None})
    news._kept.clear()
    news._asking.clear()
    monkeypatch.setenv("KURA_STEAM", str(tmp_path / "none"))
    monkeypatch.setattr(achievements, "_summary", None)
    monkeypatch.setattr(playtime, "_times", None)
    playtime._playing.clear()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "none"))
    monkeypatch.setenv("KURA_XBOX", "")
    monkeypatch.setenv("KURA_GALAXY_DB", str(tmp_path / "none.db"))


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return fake_pc.make(tmp_path / "pc", monkeypatch.setenv, monkeypatch.setattr)
