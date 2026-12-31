"""Playtime, achievements and what a game's own page gets."""

import time

import achievements
import fake_pc
import kura
import library
import paths
import playtime
import pytest
import steamweb

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


def game(name):
    return next(g for g in library.view()["games"] if g["name"] == name)


def page(name):
    r = kura.app.test_client().get("/api/game", query_string={"id": game(name)["id"]}, headers=HOST)
    assert r.status_code == 200
    return r.json


@pytest.fixture
def connected(pc, monkeypatch):
    monkeypatch.setattr(steamweb, "_get", fake_pc.steam_answers)
    library.scan()
    library.connect_steam(fake_pc.KEY, "")
    return pc


def test_achievements_from_steam_are_kept(connected, monkeypatch):
    assert achievements.sync() == 5                         # only the games you played
    assert game("Lantern Road")["copies"][0]["achieved"] == [1, 3] and game("Lantern Road")["minutes"] == 2475
    assert game("Salt and Cinders")["copies"][0]["achieved"] is None
    assert achievements.sync() == 0                         # nothing played since
    monkeypatch.setattr(achievements, "_summary", None)     # "restart", without internet
    monkeypatch.setattr(steamweb, "_get", lambda *a: pytest.fail("asked Steam"))
    (a,) = page("Lantern Road")["achievements"].values()
    assert [x["name"] for x in a["list"]] == ["First Light", "Long Way Home", "It Was the Moth"]
    assert a["list"][0]["got"] and a["list"][0]["picture"].startswith("/picture/") and a["list"][2]["hidden"]
    assert not a["asking"]


def test_steam_down_in_the_middle(connected, monkeypatch):
    def down(*a):
        raise steamweb.SteamError("Couldn't reach Steam.")
    monkeypatch.setattr(steamweb, "_get", down)
    assert achievements.sync() == 0 and not achievements.counts()
    monkeypatch.setattr(steamweb, "_get", fake_pc.steam_answers)
    assert achievements.sync() == 5                         # the next scan does what's left


def test_one_game_steam_cannot_answer_does_not_stop_the_rest(connected, monkeypatch):
    def hiccup(path, params, *a):
        if params.get("appid") == "200":
            raise steamweb.Hiccup("Steam has a problem right now (error 500).")
        return fake_pc.steam_answers(path, params, *a)
    monkeypatch.setattr(steamweb, "_get", hiccup)
    assert achievements.sync() == 4
    assert achievements.sync() == 0                         # still only that one, still no answer


def test_one_private_game_does_not_stop_the_rest(connected, monkeypatch):
    hidden = {"200"}
    def private(path, params, *a):
        if params.get("appid") in hidden:
            raise steamweb.PrivateProfile("Steam keeps your achievements private.")
        return fake_pc.steam_answers(path, params, *a)
    monkeypatch.setattr(steamweb, "_get", private)
    assert achievements.sync() == 4
    assert achievements._known()["steam:200"][:2] == [0, 0]  # asked, so not again after every scan
    asked = []
    monkeypatch.setattr(achievements, "_fetch", lambda *a: asked.append(a))
    assert achievements.sync() == 0 and not asked


def test_a_private_profile_is_said_and_asked_again(connected, monkeypatch):
    def private(path, params, *a):
        raise steamweb.PrivateProfile("Steam keeps your achievements private.")
    monkeypatch.setattr(steamweb, "_get", private)
    assert achievements.sync() == 0 and not achievements._known()
    monkeypatch.setattr(steamweb, "_get", fake_pc.steam_answers)
    assert achievements.sync() == 5


def test_disconnecting_steam_forgets_its_achievements(connected):
    achievements.sync()
    library.disconnect_steam()
    assert not achievements.counts() and not (paths.DATA_DIR / "achievements").exists()


def test_galaxys_achievements_and_description(pc):
    library.scan()
    p = page("Bramble Court")
    (a,) = p["achievements"].values()
    assert [bool(x["got"]) for x in a["list"]] == [True, True, False, False, False, False]
    assert a["list"][0]["got"] > a["list"][1]["got"]        # newest first
    assert p["about"]["year"] == 2015 and p["about"]["makers"] == ["Made Up Studio"] and "brambles" in p["about"]["text"]
    three = page("Star Harbor 2")["achievements"]
    assert sum(bool(x["got"]) for x in three["psn:CUSA1"]["list"]) == 3  # the PlayStation version you got furthest with
    assert three["epic:Heron"]["list"] == []


def test_private_profile_and_games_without_achievements(monkeypatch):
    real = REAL_GET
    class Answer:
        def __init__(self, code, body): self.status_code, self.body = code, body
        def json(self): return self.body
    say = lambda code, body: monkeypatch.setattr(steamweb.requests, "get", lambda *a, **k: Answer(code, body))
    say(403, {"playerstats": {"error": "Profile is not public", "success": False}})
    with pytest.raises(steamweb.PrivateProfile):
        real("x", {}, "playerstats")
    say(400, {"playerstats": {"error": "Requested app has no stats", "success": False}})
    assert real("x", {}, "playerstats") == {}
    say(403, {})
    with pytest.raises(steamweb.SteamError, match="key"):
        real("x", {}, "playerstats")
    assert real("x", {}, "achievementpercentages") == {}
    say(200, {"game": {}})
    assert real("x", {}, "game") == {}


def test_pictures(pc, monkeypatch):
    import io
    from PIL import Image
    made = io.BytesIO()
    Image.new("RGB", (256, 256), "red").save(made, "PNG")
    asked = []
    monkeypatch.setattr(achievements.covers, "picture", lambda address: asked.append(address) or made.getvalue())
    library.scan()
    (a,) = page("Bramble Court")["achievements"].values()
    web = kura.app.test_client()
    for _ in range(2):
        r = web.get(a["list"][0]["picture"], headers=HOST)
        assert r.status_code == 200 and r.mimetype == "image/webp"
    assert asked == ["https://images.gog.com/on.png"]        # once, then it's on this PC
    assert web.get("/picture/" + "a" * 40 + ".webp", headers=HOST).status_code == 404
    assert web.get("/picture/..%2fuser.json", headers=HOST).status_code == 404


def test_timing_a_game(pc):
    library.scan()
    exe = [str(pc / "GOG" / "Bramble Court" / "bin" / "court.exe"), r"C:\Windows\explorer.exe", str(pc / "Epic" / "Paper Harbor" / "CrashReporter.exe")]
    now = time.time()
    assert playtime.look(now, 10, exe) == set() and game("Bramble Court")["playing"]
    for i in range(1, 6):
        playtime.look(now + 3600 * i, 3600, exe)
    assert playtime.look(now + 20000, 10, []) == {"gog:1001"}
    g = game("Bramble Court")
    assert g["minutes"] == 300 and g["copies"][0]["timed_here"] and not g["playing"] and g["last_played"] == int(now + 18000)
    playtime.save()
    playtime._times = None                                  # "restart"
    assert game("Bramble Court")["minutes"] == 300
    assert not game("Paper Harbor: The Voyage")["last_played"]  # only its crash reporter ran


def test_the_stores_own_time_counts_when_its_more(pc):
    library.scan()
    playtime.look(1, 0, [str(pc / "GOG" / "Bramble Court" / "court.exe")])
    playtime.look(61, 60, [str(pc / "GOG" / "Bramble Court" / "court.exe")])
    g = game("Bramble Court")
    assert g["minutes"] == 45 and not g["copies"][0]["timed_here"]


def test_windows_tells_which_programs_run():
    import sys
    assert any(p.lower().endswith("python.exe") or p.lower() == sys.executable.lower() for p in playtime.running())


def test_unknown_game():
    assert kura.app.test_client().get("/api/game?id=steam:1", headers=HOST).status_code == 404


REAL_GET = steamweb._get
