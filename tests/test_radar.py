"""Loot Radar's drops and prices, and Steam's news, on a game's page."""

import threading
import time

import covers
import fake_pc
import kura
import library
import news
import paths
import pytest
import radar
import store

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


@pytest.fixture
def web():
    return kura.app.test_client()


@pytest.fixture
def running(pc, monkeypatch):
    monkeypatch.setattr(radar, "_get", fake_pc.radar_answers)
    library.scan()
    radar.refresh()
    return pc


def game(name):
    return next(g for g in library.view()["games"] if g["name"] == name)


def page(web, name):
    return web.get("/api/game", query_string={"id": game(name)["id"]}, headers=HOST).json


def test_drops_on_the_page(running, web):
    r = page(web, "Lantern Road")["radar"]
    assert r["on"] and r["mode"] == "miner"
    assert [c["name"] for c in r["drops"]] == ["Winter Lanterns", "Autumn Lanterns", "Spring Lanterns"]  # to earn, claimed, later; not the ended one
    assert r["drops"][0]["rewards"] == ["Frost Lantern", "Ember Cloak"] and r["drops"][0]["got"] == 1
    harbor = page(web, "Star Harbor 2")["radar"]["drops"]
    assert harbor[0]["link"] == "https://example.com/link" and not harbor[1]["link"]
    assert page(web, "Bramble Court")["radar"]["drops"] == []


def test_the_label_is_only_for_drops_you_can_earn_by_watching(running, monkeypatch):
    assert {g["name"] for g in library.view()["games"] if g["drops"]} == {"Lantern Road", "Star Harbor 2"}  # Racer Y's cost money
    now = time.time()
    monkeypatch.setattr(radar.time, "time", lambda: now + 6 * 86400)
    assert not any(g["drops"] for g in library.view()["games"])


def test_prices(running, web):
    r = page(web, "Copper Valley (PC)")["radar"]
    assert r["deal"]["price"] == "R 199.00" and r["deal"]["discount"] == 50 and r["deal"]["other"] == 9.5 and r["fx"]["rate"] == 18
    assert "keyshop" not in r["deal"] and r["deal"]["url"] == "https://store.steampowered.com/app/4100/"
    found = web.post("/api/price", json={"id": game("Kite Season")["id"]}, headers=HOST).json
    assert found["deal"]["appid"] == "4300"                 # the game, not its soundtrack
    assert web.post("/api/price", json={"id": game("Racer Z")["id"]}, headers=HOST).json["deal"] is None
    assert web.post("/api/price", json={"id": "x"}, headers=HOST).status_code == 404


def test_without_loot_radar_nothing_is_missing(pc, web):
    library.scan()
    radar.refresh()
    v = library.view()
    assert v["radar"]["state"] == "off" and v["games"] and not any(g["drops"] for g in v["games"])
    p = page(web, "Lantern Road")
    assert p["radar"] == {"on": False, "mode": "", "drops": [], "deal": None, "fx": None}
    r = web.post("/api/price", json={"id": game("Kite Season")["id"]}, headers=HOST)
    assert r.status_code == 503 and "isn't running" in r.json["error"]
    assert web.post("/api/radar/show", json={}, headers=HOST).status_code == 503


def test_loot_radar_closes(running, web, monkeypatch):
    def gone(*a, **k):
        raise radar.Silent("closed")
    monkeypatch.setattr(radar, "_get", gone)
    radar.refresh()
    r = page(web, "Lantern Road")["radar"]
    assert not r["on"] and len(r["drops"]) == 3             # still true, and the page says it's from before
    monkeypatch.setattr(radar, "KEEP", -1)
    radar.refresh()
    assert not page(web, "Lantern Road")["radar"]["drops"]


def test_its_miner_is_not_running(running, web, monkeypatch):
    def no_miner(path, *a, **k):
        if path == "/api/twitch-drops":
            raise radar.Refused("The miner isn't running.")
        return fake_pc.radar_answers(path, *a, **k)
    monkeypatch.setattr(radar, "_get", no_miner)
    radar.refresh()
    assert library.view()["radar"]["state"] == "on" and page(web, "Lantern Road")["radar"]["drops"]


def test_no_prices_is_not_the_same_as_not_running(running, web, monkeypatch):
    def no_prices(path, *a, **k):
        if path == "/api/deals":
            raise radar.Refused("Try again later.")
        return fake_pc.radar_answers(path, *a, **k)
    monkeypatch.setattr(radar, "_get", no_prices)
    radar.refresh()
    assert library.view()["radar"]["state"] == "on" and page(web, "Copper Valley (PC)")["radar"]["deal"]


def test_a_campaign_that_begins_while_kura_is_open(running, monkeypatch):
    same = {p: fake_pc.radar_answers(p) for p in ("/api/deals", "/api/twitch-drops")}
    monkeypatch.setattr(radar, "_get", lambda path, *a, **k: same[path])
    radar.refresh()
    rev, now = library.revision(), time.time()
    radar.refresh()
    assert library.revision() == rev                        # nothing new: the page isn't bothered
    monkeypatch.setattr(radar.time, "time", lambda: now + 9.5 * 86400)
    radar.refresh()
    assert library.revision() != rev and game("Lantern Road")["drops"]  # Spring Lanterns began


def test_switched_off_it_never_asks(running, web, monkeypatch):
    assert web.post("/api/settings", json={"loot_radar": False}, headers=HOST).json["loot_radar"] is False
    monkeypatch.setattr(radar, "_get", lambda *a, **k: pytest.fail("asked Loot Radar"))
    monkeypatch.setattr(radar.threading, "Thread", lambda *a, **k: pytest.fail("asked Loot Radar"))
    web.get("/api/status", headers=HOST)
    v = library.view()
    assert not v["radar"]["on"] and not any(g["drops"] for g in v["games"])
    assert web.post("/api/price", json={"id": game("Kite Season")["id"]}, headers=HOST).status_code == 400


def test_it_asks_only_now_and_then(running, web, monkeypatch):
    started = []
    monkeypatch.setattr(radar.threading, "Thread", lambda **k: started.append(k["name"]) or threading.Timer(0, lambda: None))
    for _ in range(3):
        web.get("/api/status", headers=HOST)
    assert not started                                      # just asked
    radar._now["asked"] -= radar.AGAIN + 1
    for _ in range(3):
        web.get("/api/status", headers=HOST)
    assert started == ["loot-radar"]


def test_only_its_harmless_questions(running, monkeypatch):
    """/api/state has Loot Radar's keys in it: K.U.R.A. must never ask for it."""
    asked = []
    monkeypatch.setattr(radar, "_get", lambda path, *a, **k: asked.append(path) or fake_pc.radar_answers(path, *a, **k))
    radar.refresh()
    radar.price(library.find_game(game("Kite Season")["id"])["copies"])
    assert asked == ["/api/deals", "/api/twitch-drops", "/api/deals/search"]
    assert "/api/state\"" not in (paths.WEB_DIR.parent / "radar.py").read_text(encoding="utf-8")


def test_another_program_on_its_port(pc, monkeypatch):
    class Answer:
        status_code = 200
        def json(self): return ["hello"]
    monkeypatch.undo()
    monkeypatch.setattr(radar._web, "request", lambda *a, **k: Answer())
    with pytest.raises(radar.Silent):
        radar._get("/api/deals")


def test_strange_answers_never_reach_the_page():
    assert radar._link("javascript:alert(1)") == "" and radar._link("http://x.com") == "" and radar._link(None) == ""
    assert radar._campaigns({"game_name": "X", "campaigns": [{"rewards": 5, "ends_at": 7, "link_url": "file:///c:/x"}]})["campaigns"][0]["link"] == ""
    assert radar._deal({"appid": 5}) is None and radar._deal({"appid": 5, "name": "X", "steam": None, "gg": []})["price"] == ""
    assert radar._fx({"rate": "x"}) is None


def test_news(pc, web, monkeypatch):
    library.scan()
    monkeypatch.setattr(covers, "_get", lambda address, params: fake_pc.news_answers(params["appid"]))
    monkeypatch.setattr(covers, "_data", lambda r: r)
    assert page(web, "Lantern Road")["news"]["asking"]
    for _ in range(100):
        n = page(web, "Lantern Road")["news"]
        if n["list"]:
            break
        time.sleep(.02)
    assert len(n["list"]) == 8 and not n["asking"] and sum(x["patch"] for x in n["list"]) == 4
    assert n["list"][0]["text"].startswith("Fixed the lamps & the moths. Rain. Fixed") and n["list"][0]["text"].endswith("…") and "STEAM" not in n["list"][0]["text"]
    assert n["list"][0]["url"] == n["more"] == "https://store.steampowered.com/news/app/100"  # not the javascript: one
    assert page(web, "Bramble Court")["news"] == {"list": [], "asking": False, "more": ""}   # not on Steam


def test_patch_notes_without_steams_label():
    for title in ("WARDOGS | Minor Patch 0.3.3", "10.3.0 | Terrifier Patch Notes", "Hotfix is live", "Update 5", "Live Balance Update"):
        assert news._is_patch({"title": title}), title
    for title in ("What's Next in 2027?", "Dispatch from the road", "Season 03 is now live", "Content update coming"):
        assert not news._is_patch({"title": title, "tags": None}), title


def test_news_without_internet(pc, web):
    library.scan()
    news._fetch("100")
    assert page(web, "Lantern Road")["news"]["list"] == [] and news._kept["100"][2] is False
