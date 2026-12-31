"""The installed K.U.R.A. takes over from the copy with START.bat."""

import json
import os

import another
import kura
import moving
import paths
import pytest
import sister
import store

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


@pytest.fixture
def old(tmp_path, monkeypatch):
    data = tmp_path / "old K.U.R.A" / "data"
    for name, text in {"user.json": json.dumps({"favourites": {"steam:1": 5}, "settings": {"gate": False}}), "user.json.bak": "{}", "library.json": '{"games": []}',
                       "accounts.json": '{"steam": 1}', "playtime.json": '{"steam:1": [60, 1]}', "covers/a.jpg": "x", "kura.log": "old", "kura.old.log": "old",
                       "galaxy-copy/galaxy.db": "big", "webview/EBWebView/Default/Local Storage/leveldb/1.log": "size", "webview/EBWebView/Default/Cache/f": "cache"}.items():
        f = data / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    (data.parent / "START.bat").touch()
    monkeypatch.setenv("KURA_MOVE_FROM", str(data.parent / "START.bat"))
    return data


def everything(folder):
    return {str(f.relative_to(folder)): (f.read_bytes(), f.stat().st_mtime_ns) for f in folder.rglob("*") if f.is_file()}


def test_everything_that_matters_is_copied(old):
    before = everything(old)
    assert moving.old_data() == old
    moving.bring(old)
    new = paths.DATA_DIR
    u = store.user()
    assert u["favourites"] == {"steam:1": 5} and u["settings"]["gate"] is False and u["moved_from"] == str(old)
    for name in ("accounts.json", "playtime.json", "library.json", "covers/a.jpg", "webview/EBWebView/Default/Local Storage/leveldb/1.log"):
        assert (new / name).read_bytes() == (old / name).read_bytes(), name
    for name in ("kura.log", "kura.old.log", "galaxy-copy", "webview/EBWebView/Default/Cache"):
        assert not (new / name).exists(), name
    assert everything(old) == before                        # the old folder is as it was
    assert moving.old_data() is None                        # only once


def test_it_never_replaces_what_is_there(old):
    with store.edit_user() as u:
        u["favourites"]["gog:2"] = 1
    assert moving.old_data() is None


def test_broken_off_halfway_it_starts_again(old, monkeypatch):
    real = moving.shutil.copy2

    def full(src, dst, **k):
        if str(src).endswith("library.json"):
            raise OSError(28, "No space left on device")
        return real(src, dst, **k)
    monkeypatch.setattr(moving.shutil, "copy2", full)
    with pytest.raises(OSError):
        moving.bring(old)
    assert moving.old_data() == old and not (paths.DATA_DIR / "user.json").exists()
    monkeypatch.setattr(moving.shutil, "copy2", real)
    moving.bring(old)
    assert store.user()["favourites"]


@pytest.mark.parametrize("which, stops", [("accounts.json", True), ("1.log", False)])
def test_a_file_that_cannot_be_read(old, monkeypatch, which, stops):
    real = moving.shutil.copytree

    def some(src, dst, *a, **k):
        real(src, dst, *a, **k)
        if src == old:                                      # it calls itself for every folder in it
            raise moving.shutil.Error([(str(next(old.rglob(which))), "x", "in use")])
    monkeypatch.setattr(moving.shutil, "copytree", some)
    if stops:
        with pytest.raises(OSError, match="accounts.json"):
            moving.bring(old)
        assert moving.old_data() == old
    else:                                                   # only how the page was set up
        moving.bring(old)
        assert store.user()["favourites"]


def test_only_from_a_start_bat(old, monkeypatch):
    for said in ("", str(old / "user.json"), str(old.parent / "KURA.exe"), str(old / "START.bat")):
        monkeypatch.setenv("KURA_MOVE_FROM", said)
        assert moving.old_data() is None, said
    monkeypatch.delenv("KURA_MOVE_FROM")
    monkeypatch.setattr(sister, "read", lambda app: pytest.fail("a test copy looked for the real one"))
    assert moving.old_data() is None
    monkeypatch.delenv("KURA_HOME")
    monkeypatch.setattr(sister, "read", lambda app: str(old.parent / "START.bat"))
    assert moving.old_data() == old


def test_the_start_bat_copy_makes_room(old, monkeypatch):
    said, there = [], ["kura", "kura", ""]
    monkeypatch.setattr(kura, "_who_is_there", lambda: there.pop(0))
    monkeypatch.setattr(another, "opens", lambda: "")       # an older one that doesn't say
    monkeypatch.setattr(another, "ask_to_quit", lambda: False)
    monkeypatch.setattr(kura, "_message", lambda text, buttons=0: said.append(text) or 1)
    assert kura._take_over() and len(said) == 2 and "START.bat" in said[0]
    assert store.user()["favourites"]


def test_cancel_leaves_everything(old, monkeypatch):
    monkeypatch.setattr(kura, "_who_is_there", lambda: "kura")
    monkeypatch.setattr(another, "opens", lambda: r"C:\K\START.bat")
    monkeypatch.setattr(another, "ask_to_quit", lambda: False)
    monkeypatch.setattr(kura, "_message", lambda text, buttons=0: 2)
    assert not kura._take_over() and not (paths.DATA_DIR / "user.json").exists()


def test_the_installed_one_is_left_alone(monkeypatch):
    monkeypatch.setattr(kura, "_who_is_there", lambda: "kura")
    monkeypatch.setattr(another, "opens", lambda: r"C:\P\KURA.exe")
    monkeypatch.setattr(another, "ask_to_quit", lambda: pytest.fail("asked it to quit"))
    assert kura._take_over()


def test_when_copying_fails_you_choose(old, monkeypatch):
    monkeypatch.setattr(kura, "_who_is_there", lambda: "")

    def no(data):
        raise OSError("the disk is full")
    monkeypatch.setattr(moving, "bring", no)
    for answer, goes_on in ((7, False), (6, True)):
        monkeypatch.setattr(kura, "_message", lambda text, buttons=0: answer)
        assert kura._take_over() is goes_on


def test_who_and_quit(monkeypatch):
    web, quits = kura.app.test_client(), []
    assert web.get("/api/who", headers=HOST).json["opens"] == str(paths.OPENS_US)
    assert web.get("/api/ping", headers=HOST).json == {"ok": True, "app": "kura"}  # Loot Radar asks this one
    monkeypatch.setattr(kura, "_quit", lambda: quits.append(1))
    monkeypatch.setattr(kura.threading, "Timer", lambda s, f: type("T", (), {"start": lambda self: f()})())
    assert web.post("/api/quit", json={}, headers={**HOST, "Origin": "https://example.com"}).status_code == 403 and not quits
    assert web.post("/api/quit", json={}, headers=HOST).status_code == 200 and quits


def test_only_this_very_program_is_stopped():
    import sys
    from pathlib import Path
    assert os.getpid() not in another._same_program(Path(sys.executable))
    assert another._same_program(Path(r"C:\nowhere\KURA.exe")) == []
