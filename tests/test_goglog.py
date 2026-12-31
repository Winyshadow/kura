"""GOG installs, read from Galaxy's own log. The lines are as they were on 31 December 2026."""

import time

import fake_pc
import goglog
import launch
import library
import paths
import playtime
import pytest

ME, HEAD = "gog:1002", "2026-12-31 22:28:46.167 [Information][JobQueueImpl (7)] [TID 41812][galaxy_client]: "


@pytest.fixture
def galaxy(pc, monkeypatch):
    fake_pc.write(goglog.log_file(), "")
    monkeypatch.setattr(playtime, "running", lambda: [r"C:\GOG Galaxy\GalaxyClient.exe"])
    library.scan()
    return pc / "Lighthouse's Folder"


def says(*lines, log=None):
    with (log or goglog.log_file()).open("a", encoding="utf-8") as f:
        f.writelines(HEAD + line + "\n" for line in lines)


def begin(folder, todo=1000, total=1000):
    says("Adding job ProductInstall (1002) id: 4 state: Scheduled.",
         "Storing new ProductState for product 1002 => operation state: installing, installation state: none.",
         f"InstallProductJob scheduled for product '1002' at location '{folder}'.",
         "Job 'ProductInstall (1002) id: 4 state: Running' state changed",
         f"Initializing download for product 1002 (buildId 5, language English, 0 DLCs), files to download 3 (uncompressed size {todo}); "
         f"target file count 3 (uncompressed size {total}); installed file count 1 (uncompressed size 0).")


def file_done(folder, name, size, end=""):
    fake_pc.write(folder / (name + end), "x" * size)
    says(f"Marking file '{name}' as complete.")


def now():
    library._look({"gog"})
    c = next(c for g in library.view()["games"] for c in g["copies"] if c["id"] == ME)
    return c["installing"], library.installs().get(ME)


def test_from_start_to_done(galaxy):
    assert now() == (False, None)
    says("Adding job ProductInstall (1002) id: 4 state: Scheduled.")
    assert now() == (True, {"pct": None, "paused": False})
    begin(galaxy)
    assert now()[1] == {"pct": 0, "paused": False}
    file_done(galaxy, "a.dat", 250)
    file_done(galaxy, "sub/b.dat", 300, end=".download")                    # not renamed yet
    assert now()[1]["pct"] == 55 and now()[1]["pct"] == 55                  # and nothing counts twice
    says("Job 'ProductInstall (1002) id: 4 state: Paused' state changed")
    assert now()[1] == {"pct": 55, "paused": True}
    says("Storing new ProductState for product 1002 => operation state: nothing, installation state: installed.")
    assert now() == (False, None)


def test_going_on_after_a_break_doesnt_start_at_zero(galaxy):
    begin(galaxy, todo=400)
    assert now()[1]["pct"] == 60


def test_a_new_log_halfway(galaxy):
    begin(galaxy)
    file_done(galaxy, "a.dat", 250)
    assert now()[1]["pct"] == 25
    log = goglog.log_file()
    file_done(galaxy, "b.dat", 250)
    log.rename(log.with_name(log.name + ".0"))
    fake_pc.write(log, "")
    file_done(galaxy, "c.dat", 100)
    assert now()[1]["pct"] == 60
    goglog._log["path"] = None                                              # K.U.R.A. was started again
    assert now()[1]["pct"] == 60


def test_a_new_log_that_is_longer_already(galaxy):
    """K.U.R.A. only looks now and then while nothing installs."""
    with goglog.log_file().open("a") as f:
        f.write("2026-12-31 07:00:00.000 [x]: the old log\n")
    assert not now()[0]
    log = goglog.log_file()
    log.rename(log.with_name(log.name + ".0"))
    fake_pc.write(log, "2026-12-31 11:00:00.000 [x]: the new log\n")
    begin(galaxy)
    assert now()[1]["pct"] == 0


def test_half_a_line_waits(galaxy):
    with goglog.log_file().open("a") as f:
        f.write(HEAD + "Adding job ProductInstall (10")
    assert not now()[0]
    with goglog.log_file().open("a") as f:
        f.write("02) id: 4 state: Scheduled.\n")
    assert now()[0]


@pytest.mark.parametrize("line", ["Job 'ProductInstall (1002) id: 4 state: Cancelled' state changed", "Job 'ProductInstall (1002) id: 4 state: Failed' state changed"])
def test_stopped(galaxy, line):
    begin(galaxy)
    assert now()[0]
    says(line)
    assert not now()[0]


def test_old_news_when_galaxy_is_closed(galaxy, monkeypatch):
    begin(galaxy)
    monkeypatch.setattr(playtime, "running", lambda: [])
    assert now() == (False, None)


def test_an_update_of_an_installed_game_is_no_install(galaxy):
    says("Storing new ProductState for product 1002 => operation state: installing, installation state: installed.")
    assert not now()[0]


REFUSED = "Error occurred while scheduling install job. Error Message: Base product '1002' missing when retrieving product family."


@pytest.mark.parametrize("line, said", [
    ("Adding job ProductInstall (1002) id: 4 state: Scheduled.", "started"), (REFUSED, "refused"), (REFUSED.replace("1002", "10025"), ""),
    ("Error while processing external message. Error Message: Failed locking product 1002. The product is already locked by 'x (InstallProductTask)'.", "started")])
def test_galaxys_answer(galaxy, line, said):
    says(REFUSED, "Adding job ProductInstall (1002) id: 3 state: Scheduled.")  # from an earlier try
    since = goglog.log_end()
    assert goglog.answer("1002", since, 0) == ""
    says(line)
    assert goglog.answer("1002", since, 0) == said


@pytest.fixture
def for_real(galaxy, monkeypatch):
    watched = []
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(goglog, "ANSWER", 0)
    monkeypatch.setattr(library, "watch_install", lambda copy_id, q=None: watched.append(copy_id))
    return watched


def asks(monkeypatch, *lines):
    monkeypatch.setattr(launch, "start", lambda copy, what: says(*lines) or "started")


def test_a_refusal_is_told_and_not_waited_for(for_real, monkeypatch):
    asks(monkeypatch, REFUSED)
    with pytest.raises(launch.LaunchError, match="can't install Old Lighthouse"):
        launch.install(ME, sure=True)
    assert not for_real


def test_yes_or_no_answer(for_real, monkeypatch):
    asks(monkeypatch, "Adding job ProductInstall (1002) id: 4 state: Scheduled.")
    assert not launch.install(ME, sure=True)["silent"]
    asks(monkeypatch)
    assert launch.install(ME, sure=True)["silent"] and for_real == [ME, ME]


def test_gifts_arent_games(galaxy):
    lighthouse = [c["id"] for g in library.view()["games"] for c in g["copies"] if "Lighthouse" in g["name"]]
    assert lighthouse == [ME]
