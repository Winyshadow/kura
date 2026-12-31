"""Is there a newer K.U.R.A., and getting it."""

import hashlib
import subprocess
import tempfile

import kura
import paths
import pytest
import store
import updates

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}
FILE = b"MZ" + b"setup" * 1000


@pytest.fixture
def web():
    return kura.app.test_client()


@pytest.fixture
def github(monkeypatch, tmp_path):
    """A made-up GitHub with one release; change "it" to make it something else."""
    it = {"status": 200, "file": FILE, "json": {
        "tag_name": "v9.1.0", "html_url": f"https://github.com/{updates.REPO}/releases/tag/v9.1.0",
        "assets": [{"name": updates.SETUP, "size": len(FILE), "digest": "sha256:" + hashlib.sha256(FILE).hexdigest(),
                    "browser_download_url": updates.FILES + "v9.1.0/KURASetup.exe"}]}}

    class Answer:
        status_code = property(lambda s: it["status"])
        def json(self): return it["json"]
        def iter_content(self, size): return [it["file"][:3000], it["file"][3000:]]
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self):
            if it["status"] >= 400:
                raise updates.requests.HTTPError(str(it["status"]))
    monkeypatch.setattr(updates.requests, "get", lambda url, **k: it.setdefault("asked", []).append(url) or Answer())
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(updates, "_now", {"error": "", "failed": 0.0, "job": "", "note": ""})
    monkeypatch.setattr(updates.time, "sleep", lambda s: None)
    return it


@pytest.mark.parametrize("a, b, yes", [
    ("0.9.1", "0.9.0", True), ("0.10.0", "0.9.9", True), ("0.9.0", "0.9.0", False), ("0.9.0", "0.9.1", False),
    ("0.9.0", "0.9.0-part4.1", True), ("0.9.0-part4.2", "0.9.0-part4.1", True), ("0.9.0-part4.10", "0.9.0-part4.9", True),
    ("0.9.0-part5.1", "0.9.0", False), ("v0.9.1", "0.9.0", True), ("", "0.9.0", False), ("latest", "0.9.0", False)])
def test_which_is_newer(a, b, yes):
    assert updates.newer(a, b) is yes


def test_a_new_version(github, web):
    r = web.post("/api/update/look", json={}, headers=HOST).json["update"]
    assert r["available"] and r["latest"] == "9.1.0" and not r["installed"] and r["page"].startswith("https://github.com/")
    assert web.get("/api/status", headers=HOST).json["update"]["available"]


def test_nothing_published_yet(github):
    github["status"] = 404
    updates.look()
    assert not updates.view()["available"] and updates.view()["checked"] and not updates.view()["error"]


def test_a_release_without_the_setup_does_not_count(github):
    github["json"]["assets"][0]["name"] = "Source.zip"
    updates.look()
    assert not updates.view()["available"]


def test_no_internet_keeps_what_was_known(github):
    updates.look()
    github["status"] = 500
    updates.look()
    v = updates.view()
    assert v["error"] and v["available"]


def test_it_looks_once_a_day(github, monkeypatch):
    began = []
    monkeypatch.setattr(updates.threading, "Thread", lambda **k: type("T", (), {"start": lambda s: began.append(k["name"])})())
    updates.keep_up()
    assert not began                                        # a test copy never asks the real GitHub
    monkeypatch.setattr(paths, "DRY_RUN", False)
    updates.keep_up()
    assert began == ["updates"]
    updates.look()
    updates.keep_up()
    assert len(began) == 1
    store.save(updates.KEPT, {"checked": 1})
    updates.keep_up()
    assert len(began) == 2


def test_the_start_bat_copy_only_says_it(github, web):
    r = web.post("/api/update", json={}, headers=HOST)
    assert r.status_code == 400 and "Only the installed" in r.json["error"]


@pytest.fixture
def installed(github, monkeypatch):
    done = []
    monkeypatch.setattr(paths, "INSTALLED", True)
    monkeypatch.setattr(subprocess, "Popen", lambda command, **k: done.append(command))
    monkeypatch.setattr(updates.threading, "Thread", lambda target, args, **k: type("T", (), {"start": lambda s: target(*args)})())
    updates.update(lambda: done.append("quit"))
    return done


def test_it_updates_itself(installed, tmp_path):
    setup = tmp_path / "KURASetup-9.1.0.exe"
    assert installed == [[str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LAUNCH=1"], "quit"]
    assert setup.read_bytes() == FILE
    updates.tidy_up()
    assert not list(tmp_path.glob("KURASetup*"))


@pytest.mark.parametrize("broken", ["half", "changed", "page", "elsewhere"])
def test_a_wrong_download_is_never_started(github, monkeypatch, tmp_path, broken):
    if broken == "half":
        github["file"] = FILE[:-1]
    if broken == "changed":
        github["file"] = FILE[:-1] + b"X"
    if broken == "page":
        github["file"] = b"<html>".ljust(len(FILE))
    if broken == "elsewhere":
        github["json"]["assets"][0]["browser_download_url"] = "https://example.com/KURASetup.exe"
    monkeypatch.setattr(paths, "INSTALLED", True)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("started it"))
    monkeypatch.setattr(updates.threading, "Thread", lambda target, args, **k: type("T", (), {"start": lambda s: target(*args)})())
    updates.update(lambda: pytest.fail("quit"))
    assert updates.view()["job"] == "failed" and updates.view()["note"] and not list(tmp_path.glob("KURASetup*"))
