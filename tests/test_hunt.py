"""The achievement hunt: finding guides on Steam, matching them to what you miss, and pins."""

import time

import covers
import fake_pc
import guides
import kura
import library
import paths
import pytest
import steamweb
import store

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}
ROAD = "steam:100"


@pytest.fixture
def asked(pc, monkeypatch):
    """Steam with guides, connected. Gives the list of guides (or lists of guides) it was asked for."""
    pages = []

    def answer(path, params, *inside):
        if "IPublishedFileService" in path:
            pages.append(params.get("publishedfileid") or "list " + params["appid"])
        return fake_pc.steam_answers(path, params, *inside)
    monkeypatch.setattr(steamweb, "_get", answer)
    library.scan()
    library.connect_steam(fake_pc.KEY, "")
    get("/api/game?id=" + ROAD)  # opening a game's page fetches its achievements
    until(lambda: get("/api/game?id=" + ROAD).json["achievements"][ROAD]["list"])
    return pages


def get(path):
    return kura.app.test_client().get(path, headers=HOST)


def post(path, body):
    return kura.app.test_client().post(path, json=body, headers=HOST)


def until(ready):
    for _ in range(200):
        if ready():
            return
        time.sleep(0.02)
    pytest.fail("it never came")


def hunted(copy=ROAD, **more):
    assert post("/api/hunt", {"copy": copy, **more}).status_code == 200
    until(lambda: get("/api/hunt?copy=" + copy).json["state"] != "asking")
    return get("/api/hunt?copy=" + copy).json


def test_a_hunt(asked):
    h = hunted()
    assert h["state"] == "ok" and not h["problem"]
    assert asked == ["list 100", "14"]                       # it explains everything you miss, so the others aren't read
    (g,) = h["guides"]
    assert g["title"] == "100% Achievements & Secrets" and g["by"] == "Old Lamp" and (g["tells"], g["names"]) == (2, 2)
    walk, moth = h["tips"]["Long Way Home"], h["tips"]["It Was the Moth"]
    assert walk["text"] == "Start at dusk, and don't stop at the [Red] inn. See for a map."
    assert walk["url"].endswith("/?id=14#141:~:text=Long%20Way%20Home")
    assert moth["text"].startswith("Leave one lantern open") and len(moth["text"]) <= guides.LONG
    assert "First Light" not in h["tips"]                    # you have that one


def test_guides_are_kept(asked, monkeypatch):
    first = hunted()
    asked.clear()
    assert hunted() == first and not asked                   # the next hunt asks nothing
    hunted(again=True)
    assert len(asked) == 2                                   # "Look for guides again"
    asked.clear()
    monkeypatch.setattr(guides, "FRESH", -1)                 # a month later
    hunted()
    assert len(asked) == 2


def test_only_fair_guides_are_read(asked, monkeypatch):
    monkeypatch.setattr(guides, "ENOUGH", 2)                 # never enough: read all it would read
    h = hunted()
    assert asked == ["list 100", "14", "13"]                 # no cheats, no recipes
    walk = h["tips"]["Long Way Home"]
    assert walk["text"].startswith("Start at dusk") and walk["video"] == "https://www.youtube.com/watch?v=abcdefghijk"  # the best of both
    assert [g["by"] for g in h["guides"]] == ["Old Lamp", "Wick"]


def failing(monkeypatch, when, problem):
    real = steamweb._get

    def answer(path, params, *inside):
        if when(path, params):
            raise problem
        return real(path, params, *inside)
    monkeypatch.setattr(steamweb, "_get", answer)
    return real


def test_a_problem_halfway_keeps_what_was_read(asked, monkeypatch):
    monkeypatch.setattr(guides, "ENOUGH", 2)
    real = failing(monkeypatch, lambda path, params: params.get("publishedfileid") == "13", steamweb.SteamError("Steam has a problem right now (error 429). Try again later."))
    h = hunted()
    assert h["tips"]["Long Way Home"]["text"] and "error 429" in h["problem"]
    monkeypatch.setattr(steamweb, "_get", real)
    h = hunted()                                             # the next hunt goes on by itself
    assert len(h["guides"]) == 2 and not h["problem"]


def test_without_internet(asked, monkeypatch):
    kept = hunted()
    failing(monkeypatch, lambda *a: True, steamweb.SteamError("Couldn't reach Steam."))
    h = hunted(again=True)
    assert "Couldn't reach Steam" in h["problem"] and h["tips"] == kept["tips"]


def test_a_guide_without_its_makers_name(asked, monkeypatch):
    failing(monkeypatch, lambda path, params: "GetPlayerSummaries" in path, steamweb.SteamError("no"))
    h = hunted()
    assert h["guides"][0]["by"] == "" and not h["problem"]


def test_games_without_guides(asked):
    h = hunted("steam:910")
    assert h["state"] == "none" and "/app/910/guides/" in h["all"]


def test_without_a_key(pc):
    library.scan()
    h = hunted()
    assert h["state"] == "nokey" and not h["problem"] and "/app/100/guides/" in h["all"]


def test_the_key_stays_here(asked):
    text = str(hunted())
    files = [f.read_text(encoding="utf-8") for f in (paths.DATA_DIR / "guides").iterdir()]
    assert files and fake_pc.KEY not in text and not any(fake_pc.KEY in f for f in files)


def test_a_console_game_is_looked_up_by_name(asked, monkeypatch):
    assert "/app/400/" in hunted("psn:CUSA1")["all"]         # you have it on Steam too: nothing to look up
    names = []
    monkeypatch.setattr(covers, "steam_number", lambda name: names.append(name) or "100")
    one, other = [g["copies"][0] for g in library.games() if all(c["store"] != "steam" for c in g["copies"])][:2]
    asked.clear()
    assert [hunted(one["id"])["state"] for _ in range(2)] == ["useless"] * 2 and asked[0] == "list 100"  # it has no achievements to match
    assert names == [one["name"]]                            # once
    monkeypatch.setattr(covers, "steam_number", lambda name: "")
    asked.clear()
    assert hunted(other["id"])["state"] == "elsewhere" and not asked


def test_pins(asked):
    assert post("/api/pin", {"copy": ROAD, "name": "Long Way Home", "on": True}).status_code == 200
    assert get("/api/hunt?copy=" + ROAD).json["pins"] == ["Long Way Home"]
    assert store.user()["pinned"] == {ROAD: {"Long Way Home": pytest.approx(time.time(), abs=5)}}
    assert post("/api/pin", {"copy": ROAD, "name": "Not one of them", "on": True}).status_code == 404
    assert post("/api/pin", {"copy": "steam:1", "name": "Long Way Home", "on": True}).status_code == 404
    assert post("/api/pin", {"copy": ROAD, "name": "Long Way Home", "on": False}).status_code == 200
    assert store.user()["pinned"] == {}


def test_unknown_copy():
    assert get("/api/hunt?copy=steam:1").status_code == 404 and post("/api/hunt", {}).status_code == 404


def a(name, text="", got=0):
    return {"name": name, "text": text, "got": got}


def told(lines, *mine):
    return {k: v["text"] for k, v in guides.match([["1", False, x] for x in lines], list(mine)).items()}


def test_matching():
    night = a("Night Owl", "Play after dark.")
    assert told(["Night Owl: stay up late"], night) == {"Night Owl": "Stay up late"}
    assert told(["12. NIGHT OWL (secret)", "Play after dark", "Wait at the lake"], night) == {"Night Owl": "Wait at the lake"}
    assert told(["Night Owls are birds"], night) == {}
    assert told(["You get the Night Owl one by itself"], night) == {"Night Owl": ""}      # only mentioned
    assert told(["That was a win for us"], a("Win")) == {}                                 # too common a word
    assert told(["Achievement #7 – Night Owl: Play after dark", "Wait."], night) == {"Night Owl": "Wait."}
    assert told(["Night Owl", "See above."], night) == {"Night Owl": ""}
    assert told(["7 Lamps", "Light them."], a("7 Lamps")) == {"7 Lamps": "Light them."}
    assert told(["Night Owl", "Play after dark: https://youtu.be/abcdefghijk?t=5"], night) == {"Night Owl": guides.VIDEO_ONLY}
    # a list of names first, then the real text; and an achievement you have ends the one before it
    assert told(["Night Owl", "Early Bird", "Night Owl", "Stay up.", "Early Bird", "Get up."], night, a("Early Bird", got=5)) == {"Night Owl": "Stay up."}
    # a place with the same name comes first, but the text that repeats the achievement is the right one
    assert told(["Night Owl", "The inn at the end of the road, where you find three coins and a map.", "Night Owl", "Play after dark", "Just wait."], night) == {"Night Owl": "Just wait."}
    assert told(["Café d'Été", "Drink."], a("Cafe d’Ete")) == {"Cafe d’Ete": "Drink."}
