"""Every Steam game you own, Install, and hiding."""

import accounts
import fake_pc
import kura
import launch
import library
import paths
import pytest
import steamscan
import steamweb
import store

REAL_GET = steamweb._get  # conftest.py replaces it in every test
HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


def copies():
    return {c["id"]: c for g in library.view()["games"] for c in g["copies"]}


def named(name):
    return [g for g in library.view()["games"] if g["name"] == name]


@pytest.fixture
def web():
    return kura.app.test_client()


@pytest.fixture
def connected(pc, monkeypatch):
    monkeypatch.setattr(steamweb, "_get", fake_pc.steam_answers)
    library.scan()
    library.connect_steam(fake_pc.KEY, "")
    return pc


def test_everything_owned_is_listed_once(connected):
    c = copies()
    assert c["steam:910"]["can_install"] and not c["steam:910"]["installed"] and c["steam:910"]["last_played"]
    assert c["steam:100"]["installed"] and not c["steam:100"]["can_install"]
    assert len(named("Paper Moon")) == 3 and sum(g["installed"] for g in named("Paper Moon")) == 2  # 302 isn't one of the installed ones
    assert "steam:1493710" not in c and named("Steam game 918")
    assert [x["store"] for x in named("Glass Orchard")[0]["copies"]] == ["epic", "steam"]  # installed at Epic, so that one first
    assert [x["store"] for x in named("Old Lighthouse")[0]["copies"]] == ["steam", "gog"]


def test_steam_games_galaxy_knows_can_be_installed_without_a_key(pc):
    library.scan()
    assert copies()["steam:900"]["can_install"]
    assert launch.install("steam:900")["started"] == "steam://install/900"


def test_install(connected):
    assert launch.install("steam:910")["started"] == "steam://install/910"
    assert not library._installing and "steam:910" not in store.user()["launched"]
    with pytest.raises(launch.LaunchError, match="already installed"):
        launch.install("steam:100")


def test_the_card_follows_an_install(connected):
    import time
    library._installing["steam:910"] = time.time()
    assert library.look_at_installs()                       # Steam is still asking where to put it
    fake_pc.acf(connected / "SteamLibrary", 910, "Salt and Cinders", flags=1026)
    assert library.look_at_installs() and copies()["steam:910"]["installing"]
    fake_pc.acf(connected / "SteamLibrary", 910, "Salt and Cinders", flags=4)
    assert not library.look_at_installs()
    assert copies()["steam:910"]["installed"] and copies()["steam:910"]["can_launch"] and not copies()["steam:910"]["installing"]
    library._installing["steam:912"] = time.time() - library.NOT_STARTED_AFTER - 1  # cancelled in Steam
    assert not library.look_at_installs()


def test_the_key_is_encrypted_and_never_shown(connected, web):
    everything = b"".join(f.read_bytes() for f in paths.DATA_DIR.iterdir() if f.is_file())
    assert fake_pc.KEY.encode() not in everything
    assert accounts.unprotect(accounts.steam()["secret"]) == fake_pc.KEY
    page = web.get("/", headers=HOST).text + web.get("/api/library", headers=HOST).text
    assert fake_pc.KEY not in page and accounts.steam()["secret"] not in page


def test_disconnect_deletes_the_key(connected):
    accounts.connect("steam", "1", "again", fake_pc.KEY)   # so there's a spare copy too
    library.disconnect_steam()
    assert not list(paths.DATA_DIR.glob("accounts*"))
    assert "steam:910" not in copies() and "steam:100" in copies() and not library.view()["steam"]["connected"]


def test_the_list_survives_a_restart_and_steam_being_down(connected, monkeypatch):
    library._state.update(raw={}, games=[], synced_at=0)
    library.load_saved()
    assert "steam:910" in copies() and library._state["synced_at"]
    def down(*a, **k):
        raise steamweb.SteamError("Couldn't reach Steam.")
    monkeypatch.setattr(steamweb, "_get", down)
    library.sync_steam()                                    # asked today already: doesn't ask
    assert not library.view()["steam"]["error"]
    library.sync_steam(force=True)
    library.scan()
    assert library.view()["steam"]["error"] and "steam:910" in copies()


def test_a_key_from_another_pc(connected, monkeypatch):
    monkeypatch.setattr(accounts, "unprotect", lambda s: "")
    library.sync_steam(force=True)
    assert "another PC" in library.view()["steam"]["error"] and "steam:910" in copies()


def test_connecting_goes_wrong(web, pc, monkeypatch):
    monkeypatch.setattr(steamweb, "_get", fake_pc.steam_answers)
    monkeypatch.setattr(kura.covers, "fetch_missing", lambda *a: 0)
    say = lambda **k: web.post("/api/steam/connect", json=k, headers=HOST)
    assert "32" in say(key="abc").json["error"]
    assert "accept" in say(key="F" * 32).json["error"]
    assert "private" in say(key=fake_pc.KEY, profile="76561190000000009").json["error"]
    assert "nobody" in say(key=fake_pc.KEY, profile="https://steamcommunity.com/id/nobody/").json["error"]
    assert not accounts.steam()
    assert say(key=fake_pc.KEY.lower(), profile="https://steamcommunity.com/id/ronin/").json["ok"]
    assert library.view()["steam"]["name"] == "ronin"


def test_errors_never_contain_the_key(monkeypatch):
    import requests
    monkeypatch.setattr(steamweb, "_get", REAL_GET)
    def fail(url, params, **k):
        raise requests.ConnectionError(f"{url}?key={params['key']}")
    monkeypatch.setattr(steamweb.requests, "get", fail)
    with pytest.raises(steamweb.SteamError) as e:
        steamweb.owned_games(fake_pc.KEY, "1")
    assert fake_pc.KEY not in str(e.value) and e.value.__suppress_context__


def test_who_uses_steam_here(pc, monkeypatch, tmp_path):
    assert [u["name"] for u in steamscan.users()] == ["Test Ronin", "Old Friend"]
    monkeypatch.setenv("KURA_STEAM", str(tmp_path / "none"))
    assert steamscan.users() == []


def test_hide_and_show_again(web, pc):
    library.scan()
    hide = lambda on: web.post("/api/mark", json={"what": "hidden", "id": "epic:Heron", "on": on}, headers=HOST)
    assert hide(True).json["ok"]
    library._state.update(raw={}, games=[])
    library.load_saved()
    assert named("Star Harbor 2")[0]["hidden"] and not named("Lantern Road")[0]["hidden"]
    assert hide(False).json["ok"] and not named("Star Harbor 2")[0]["hidden"]
    assert web.post("/api/mark", json={"what": "settings", "id": "epic:Heron", "on": True}, headers=HOST).status_code == 400
