"""A Ubisoft game that's still downloading, and Ubisoft Connect's windows that stay open. The files are as they were for Beyond Good and Evil on 31 December 2026: Windows
said it was installed 16 seconds after Install was pressed, with 4 minutes of download to go."""

import os
import time

import fake_pc
import library
import playtime
import pytest
import ubisoftpc

ME = "ubisoft:55"  # in Windows' list and in Ubisoft's own


@pytest.fixture
def game(pc, monkeypatch):
    monkeypatch.setattr(playtime, "running", lambda: [r"C:\Ubisoft\upc.exe"])
    folder = pc / "Ubi" / "Quiet Harbor"
    fake_pc.write(folder / "uplay_install.state", "x")
    return folder


def pieces(folder, here, to_come, age=0):
    note = folder / "uplay_download" / "55" / "2F3A.state"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_bytes(bytes([1] * here + [0] * to_come))
    os.utime(note, (time.time() - age,) * 2)


def done(folder):
    fake_pc.write(folder / "Harbor.exe", "x")
    fake_pc.write(folder / "uplay_install.manifest", "x")


def now():
    library._look({"ubisoft"})
    c = next(c for g in library.view()["games"] for c in g["copies"] if c["id"] == ME)
    return c["installed"], c["installing"], library.installs().get(ME)


def test_from_start_to_done(game):
    assert now() == (False, True, {"pct": None, "paused": False})
    pieces(game, 0, 1531)
    assert now()[2] == {"pct": 0, "paused": False}
    pieces(game, 1128, 403)
    assert now() == (False, True, {"pct": 73, "paused": False})
    pieces(game, 1531, 0)
    assert now() == (False, True, {"pct": 99, "paused": False})             # it still moves everything to its place
    fake_pc.write(game / "Harbor.exe", "x")
    assert now() == (False, True, {"pct": 99, "paused": False})             # still moving: Ubisoft's list of files comes last
    done(game)
    assert now() == (True, False, None)


def test_an_update_doesnt_take_launch_away(game):
    done(game)
    pieces(game, 5, 95)
    assert now() == (True, False, None)


def test_paused(game, monkeypatch):
    pieces(game, 50, 50, age=600)
    assert now()[2] == {"pct": 50, "paused": True}                          # nothing new for ten minutes
    pieces(game, 50, 50)
    assert not now()[2]["paused"]
    monkeypatch.setattr(playtime, "running", lambda: [])
    assert now()[2] == {"pct": 50, "paused": True}                          # Ubisoft Connect is closed


def test_another_kind_of_note_gives_no_percentage(game):
    pieces(game, 1, 1)
    (game / "uplay_download" / "55" / "2F3A.state").write_bytes(b"\x08\x01\x12\x05hello")
    assert now() == (False, True, {"pct": None, "paused": False})


@pytest.fixture
def windows(monkeypatch):
    """Ubisoft's windows for installs that are open, and what K.U.R.A. does with them."""
    class Now:
        open, did, said = {}, [], []
    Now.open, Now.did, Now.said = {7: "Installing Tom Clancy's Quiet Harbor Division®"}, [], []
    monkeypatch.setattr(library.paths, "DRY_RUN", False)
    monkeypatch.setattr(ubisoftpc, "wizards", lambda: dict(Now.open))
    monkeypatch.setattr(ubisoftpc, "_close", lambda h: (Now.did.append(h), Now.open.pop(h)))
    monkeypatch.setattr(library, "_to_the_front", lambda st, why: Now.did.append(why))
    monkeypatch.setattr(library.store, "log", lambda text, *a: Now.said.append(text))
    yield Now
    library._installing.clear()
    library._come_back.clear()
    library._asked_here.clear()


def ask_for_it():
    library._installing[ME] = time.time()
    library._come_back.add(ME)
    library._asked_here.add(ME)


def test_its_window_goes_once_the_game_is_there(game, windows):
    pieces(game, 5, 95)
    ask_for_it()
    assert library.look_at_installs() and library.look_at_installs()
    assert windows.did == ["started installing"] and not any("has installed" in s for s in windows.said)
    done(game)
    assert not library.look_at_installs()
    assert windows.did == ["started installing", "is done", 7] and any("has installed" in s for s in windows.said)
    assert not library._asked_here


def test_a_window_you_opened_in_ubisoft_itself_stays(game, windows):
    pieces(game, 5, 95)
    ask_for_it()
    library._asked_here.clear()
    done(game)
    library.look_at_installs()
    assert windows.open and 7 not in windows.did


def test_never_the_window_of_another_game(windows):
    windows.open = {7: "Installing Quiet Harbor", 8: "Installing Beyond Good and Evil™"}
    assert ubisoftpc.close_wizard(["Good Harbor", ""], only_one=True) == 0
    assert ubisoftpc.close_wizard(["Beyond Good and Evil"], only_one=False) == 1 and list(windows.open) == [7]
    assert ubisoftpc.close_wizard(["Called Something Else"], only_one=False) == 0
    assert ubisoftpc.close_wizard(["Called Something Else"], only_one=True) == 1  # the only one, and nothing else is going on


@pytest.fixture
def gone(windows, monkeypatch):
    """You said yes, Ubisoft removed it, and says so in a small window (5). Another one (4) was already open."""
    monkeypatch.setattr(library.time, "sleep", lambda s: windows.did.append("wait") if s == library.LOOK_EVERY else None)
    monkeypatch.setattr(library, "is_gone", lambda i: True)
    windows.open = {4: "", 5: ""}
    monkeypatch.setattr(ubisoftpc, "messages", lambda: set(windows.open))
    yield windows
    library._uninstalling.clear()


def test_the_message_after_an_uninstall_goes(gone, tmp_path):
    library._uninstalling[ME] = time.time()
    library._watch_uninstall(ME, str(tmp_path / "not there"), {4})
    assert gone.did == ["wait", "wait", 5, f"has uninstalled {ME}"] and list(gone.open) == [4]


def test_its_small_window_stays_when_its_busy_with_another_game(gone, tmp_path):
    library._uninstalling.update({ME: time.time(), "ubisoft:56": time.time()})
    library._watch_uninstall(ME, str(tmp_path / "not there"), {4})
    assert set(gone.open) == {4, 5}
