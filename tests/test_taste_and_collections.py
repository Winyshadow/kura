"""0.7.0: suggestions, your own collections, wide pictures, and one card for a game a store lists twice."""
import json
import time

import art
import covers
import kura
import library
import pytest
import store
import taste
from PIL import Image
from test_covers import picture

HOST = {"Host": f"127.0.0.1:{kura.paths.PORT}"}
NOW = 1_800_000_000


def g(name, tags="", minutes=0, last=0, score=0, **more):
    return {"id": name, "name": name, "tags": tags.split(), "minutes": minutes, "last_played": last or (NOW - 90 * 86400 if minutes else 0), "score": score,
            "console": False, "hidden": False, "achieved": None, **more}


MINE = [g("Iron Coast 2", "Shooter Coast Action", 3000), g("Moon Farm", "Farming Cosy", 90), g("Dust Riders", "Shooter Desert Action", 900),
        *(g(f"Filler {i}", "Puzzle Action") for i in range(9))]


def suggested(*games, dismissed=()):
    return taste.suggest([*MINE, *games], set(dismissed), NOW)[0]


def test_suggestions_follow_what_you_play():
    out, likes = taste.suggest([*MINE, g("Iron Coast 4", "Shooter Coast Action"), g("Card Attic", "Cards Attic")], set(), NOW)
    assert min(out, key=lambda i: out[i]["rank"]) == "Iron Coast 4" and out["Iron Coast 4"]["why"] == "Because of Iron Coast 2"
    assert "shooter" in likes and "Moon Farm" not in out  # you play that one already


@pytest.mark.parametrize("more", [
    {"console": True}, {"hidden": True}, {"minutes": 200}, {"last_played": NOW - 5 * 86400, "minutes": 10},
    {"last_played": NOW - 900 * 86400}, {"achieved": [5, 10]}, {"tags": []}, {"name": "Iron Shore Playtest"}, {"name": "Iron Coast 2: Remastered"}])
def test_what_is_never_suggested(more):
    new = g("Iron Shore", "Shooter Coast Action")
    assert "Iron Shore" in suggested(new)
    assert "Iron Shore" not in suggested({**new, **more})
    assert "Iron Shore" not in suggested(new, dismissed={"Iron Shore"})


def test_one_game_is_not_the_reason_for_everything():
    why = [s["why"] for s in suggested(*(g(f"{w} Shore", "Shooter Coast Action") for w in "ABCDEFG")).values()]
    assert why.count("Because of Iron Coast 2") == taste.PER_REASON


def test_too_little_played_suggests_nothing():
    assert taste.suggest([g("A", "x y", 100), g("B", "x y")], set(), NOW) == ({}, [])


def test_kinds_come_from_galaxy_and_are_kept(pc, monkeypatch):
    library.scan()
    assert taste.learn(library.games()) and not taste.learn(library.games())
    lantern = next(x for x in library.view()["games"] if x["name"] == "Lantern Road")
    assert lantern["kinds"] == ["Adventure", "Role-playing (RPG)"] and lantern["themes"] == ["Fantasy", "Open world"]
    monkeypatch.setenv("KURA_GALAXY_DB", "gone.db")
    monkeypatch.setattr(taste, "_kinds", None)  # restart, without Galaxy
    assert not taste.learn(library.games())
    assert next(x for x in library.view()["games"] if x["name"] == "Lantern Road")["kinds"]


def test_the_same_name_twice_at_one_store():
    c = lambda st, i, n="The Outer Reach: Captain's Edition": {"id": f"{st}:{i}", "store": st, "name": n}
    assert len(library.group([c("gog", 1), c("gog", 2, "The Outer Reach: Captain’s Edition"), c("epic", 1)])) == 1
    assert len(library.group([c("steam", 1), c("steam", 2)])) == 2                      # Steam really has two games called Prey
    assert len(library.group([c("gog", 1, "Reach"), c("gog", 2, "Reach Gold Edition")])) == 2  # another edition is another entry


def test_collections(pc):
    library.scan()
    web = kura.app.test_client()
    ask = lambda **what: web.post("/api/collection", json=what, headers=HOST)
    mine = lambda: {x["name"]: x["in"] for x in web.get("/api/library", headers=HOST).json["games"] if x["in"]}
    cid = ask(do="new", name="  Co-op   nights ", game="epic:Heron").json["id"]
    assert mine() == {"Star Harbor 2": [cid]}
    assert web.get("/api/library", headers=HOST).json["collections"] == [{"id": cid, "name": "Co-op nights"}]
    assert "already" in ask(do="new", name="CO-OP nights").json["error"]
    assert ask(do="new", name=" ").status_code == 400 and ask(do="rename", id="nope", name="x").status_code == 400
    assert ask(do="burn", id=cid, game="steam:100").status_code == 400
    assert ask(do="rename", id=cid, name="CO-OP nights").json["ok"]  # only other letters: that's still its own name
    ask(do="put", id=cid, game="steam:100", on=True)
    ask(do="put", id=cid, game="epic:Heron", on=False)
    assert mine() == {"Lantern Road": [cid]}
    assert ask(do="delete", id=cid).json["ok"] and not mine()
    assert ask(do="restore", id=cid).json["ok"] and mine() == {"Lantern Road": [cid]}
    assert ask(do="restore", id=cid).status_code == 400
    assert store.user()["collections"][cid]["games"]


def test_not_interested(pc):
    library.scan()
    assert library.mark("not_interested", "steam:100", True)
    assert next(x for x in library.view()["games"] if x["name"] == "Lantern Road")["dismissed"]


def test_wide_pictures(pc, monkeypatch):
    library.scan()
    web = kura.app.test_client()
    get = lambda what, i: web.get(f"/art/{what}?id={i}", headers=HOST)
    folder = pc / "Steam" / "appcache" / "librarycache" / "100" / "abc"
    folder.mkdir(parents=True)
    (folder / "library_hero.jpg").write_bytes(picture(1920, 620))
    (folder / "logo.png").write_bytes(picture(300, 100, "PNG"))
    before = sorted(p for p in (pc / "Steam").rglob("*"))
    assert get("wide", "steam:100").mimetype == "image/jpeg" and get("logo", "steam:100").mimetype == "image/png"
    assert get("wide", "gog:1002").status_code == 404  # no internet: asked again later
    asked = []

    def answer(address, params=None):
        asked.append(address)
        return type("R", (), {"content": picture(2400, 1350)})
    monkeypatch.setattr(covers, "_get", answer)
    assert get("wide", "gog:1002").status_code == 200 and get("wide", "gog:1002").status_code == 200
    assert len(asked) == 1 and asked[0].startswith("https://images.gog.com/")
    with Image.open(kura.paths.DATA_DIR / "wide" / "gog_1002.jpg") as im:
        assert im.width == art.WIDTH
    assert get("wide", "nope").status_code == get("secret", "steam:100").status_code == 404
    assert sorted(p for p in (pc / "Steam").rglob("*")) == before  # Steam's own folder is only read


def test_galaxy_cannot_be_read_just_now(pc, monkeypatch):
    library.scan()
    taste.learn(library.games())
    before = dict(taste._kinds)

    def locked(**k):
        raise PermissionError("in use")
    monkeypatch.setattr(taste.gamescan, "galaxy_db", locked)
    assert taste.learn(library.games()) is False and taste._kinds == before and before
