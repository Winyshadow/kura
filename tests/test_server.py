import json
import os
import re

import kura
import library
import pytest

HOST = {"Host": f"127.0.0.1:{kura.paths.PORT}"}


@pytest.fixture
def web():
    return kura.app.test_client()


def test_page_has_the_games_in_it_and_nothing_can_break_out(web, pc):
    library.scan()
    library._state["games"][0]["name"] = "</script><script>alert(1)//"
    html = web.get("/", headers=HOST).text
    assert "Lantern Road" in html and "</script><script>alert(1)" not in html
    boot = html.split("window.BOOT = ", 1)[1].split(";</script>", 1)[0]
    assert json.loads(boot)["settings"]["gate"] is True


def test_every_file_the_page_uses_is_there(web):
    for path in [*(f"/web/{f}" for f in kura.WEB_FILES), *(f"/brand/{f}" for f in kura.BRAND)]:
        assert web.get(path, headers=HOST).status_code == 200, path
    for path in ("/web/index.html", "/web/../kura.py", "/cover/..%2f..%2fuser.json", "/cover/user.json"):
        assert web.get(path, headers=HOST).status_code == 404, path


@pytest.mark.parametrize("headers", [
    {"Host": "evil.com"}, {**HOST, "Origin": "https://evil.com"}, {**HOST, "Sec-Fetch-Site": "cross-site"}])
def test_other_websites_are_refused(web, pc, headers):
    library.scan()
    assert web.post("/api/launch", json={"copy": "steam:100"}, headers=headers).status_code == 403
    assert web.get("/api/library", headers=headers).status_code == 403


def test_a_plain_form_is_refused(web):
    assert web.post("/api/rescan", data="x", headers=HOST).status_code == 400


def test_settings_start_with_the_platforms(web, pc):
    """Four parts, each with its own button in the menu, and Platforms first."""
    page = web.get("/", headers=HOST).text
    menu = re.findall(r'data-part="(\w+)"', page)
    assert menu == ["platforms", "radar", "look", "about"] == re.findall(r'id="part-(\w+)"', page)
    assert re.findall(r'class="plat" id="(\w+)"', page) == ["steam", "galaxy", "ubisoft", "xbox"]
    assert sorted(re.findall(r'data-setting="(\w+)"', page)) == ["game_pass", "gate", "loot_radar", "name_covers"]
    assert page.count('class="new"') == 2 == page.count("hidden>!</span>")  # the marks for a new version: not there until there is one
    assert web.get("/web/loot-radar.webp", headers=HOST).status_code == 200


def test_open_the_folder_with_what_you_saved(web, pc, monkeypatch):
    opened = []
    monkeypatch.setattr(os, "startfile", lambda path: opened.append(path), raising=False)
    monkeypatch.setattr(kura.sister, "may_come_forward", lambda: None)
    monkeypatch.setattr(kura.paths, "DRY_RUN", True)
    assert web.post("/api/folder", json={}, headers=HOST).json["ok"] and not opened  # a test copy opens nothing
    monkeypatch.setattr(kura.paths, "DRY_RUN", False)
    assert web.post("/api/folder", json={"path": "C:/Windows"}, headers=HOST).json["ok"] and opened == [kura.paths.DATA_DIR]  # only ever this one
    assert web.post("/api/folder", json={}, headers={**HOST, "Origin": "http://evil.example"}).status_code == 403


def test_launch_favourite_settings(web, pc):
    library.scan()
    assert web.post("/api/launch", json={"copy": "steam:100"}, headers=HOST).json["started"] == "steam://rungameid/100"
    bad = web.post("/api/launch", json={"copy": "nope"}, headers=HOST)
    assert bad.status_code == 400 and "Rescan" in bad.json["error"]
    rev = web.get("/api/status", headers=HOST).json["rev"]
    assert web.post("/api/mark", json={"what": "favourites", "id": "steam:100", "on": True}, headers=HOST).json["ok"]
    assert web.get("/api/status", headers=HOST).json["rev"] != rev
    assert web.post("/api/settings", json={"gate": False, "x": 1}, headers=HOST).json["gate"] is False
    assert "x" not in web.post("/api/settings", json={}, headers=HOST).json


def test_who_is_on_our_port(monkeypatch):
    import socket
    import threading
    from werkzeug.serving import make_server
    assert kura._who_is_there() == ""
    server = make_server("127.0.0.1", kura.paths.PORT, kura.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert kura._who_is_there() == "kura"
    finally:
        server.shutdown()
        server.server_close()
    with socket.socket() as other:  # another program that never answers properly
        other.bind(("127.0.0.1", kura.paths.PORT))
        other.listen()
        monkeypatch.setattr(kura, "PING_TIMEOUT", 0.3)
        assert kura._who_is_there() == "other"


def test_the_welcome_page_is_only_for_somebody_new(web, monkeypatch):
    import store
    store.greet_new()
    assert web.post("/api/settings", json={}, headers=HOST).json["welcomed"] is False
    store.greet_new()                                                      # closed before going in: it's still there next time
    assert web.post("/api/settings", json={"welcomed": True}, headers=HOST).json["welcomed"] is True
    store.greet_new()
    assert web.post("/api/settings", json={}, headers=HOST).json["welcomed"] is True


def test_somebody_who_already_uses_it_sees_no_welcome(web):
    import store
    store.save(store.LIBRARY_FILE, {"raw": {}})
    store.greet_new()
    assert web.post("/api/settings", json={}, headers=HOST).json["welcomed"] is True
