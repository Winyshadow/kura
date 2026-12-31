"""Install for one EA game: which buttons K.U.R.A. presses in the EA app, and above all when it doesn't."""

import threading

import ea
import eaapp
import fake_pc
import launch
import library
import paths
import pytest
import questions
import screen

NUMBER, SLUG = "racer_n", "racer-new"


def refused(why="GameNotInstalled", number=NUMBER, slug=SLUG):
    """A line of the EA app's log, as it was on 31 December 2026."""
    return (f"\n 9\t[x]\tWARN\t(eax::handleContentLaunchRequest)\tGamePreLaunchError: [{why}] for IDs=[offerKey.offerId=[OFB-1], offerId=[], "
            f"contentIds=[{number}], slug=[{slug}]] Retry Available? [false], context: [x]")


class EA:
    """A made-up EA app: what's on its window, and what was pressed."""

    def __init__(self):
        self.address, self.asks, self.pressed = "https://pc.ea.com/en/collection", ["Get the game", "Close"], []
        self.page, self.after_download = ["Library", "Download"], ["Close", "NEXT", "Cancel"]
        self.goes_to = f"https://pc.ea.com/en/games/{SLUG}"

    def press(self, button):
        self.pressed.append(button)
        if self.asks:
            self.asks, self.address = None, self.goes_to
        elif button == "Download":
            self.asks = self.after_download


@pytest.fixture
def app(pc, monkeypatch):
    now = EA()
    monkeypatch.setattr(questions, "_windows", lambda programs: {7: 2_000_000})
    monkeypatch.setattr(screen, "dialog", lambda h: now.asks)
    monkeypatch.setattr(screen, "address", lambda h: now.address)
    monkeypatch.setattr(screen, "buttons", lambda h, inside=None: [(b, b) for b in (inside or now.page)])
    monkeypatch.setattr(screen, "press", now.press)
    monkeypatch.setattr(eaapp, "STARTING", 0.2)
    monkeypatch.setattr(eaapp, "SHORT", 0.2)
    monkeypatch.setattr(eaapp.time, "sleep", lambda s: None)
    fake_pc.write(ea.log_file(), "old news" + refused())
    return now


def says(text):
    with ea.log_file().open("a", encoding="utf-8") as f:
        f.write(text)


def test_to_eas_own_question(app):
    since = eaapp.log_end()
    says(refused())
    assert eaapp.to_the_question(NUMBER, since) and app.pressed == ["Get the game", "Download"]  # and never Next


def test_old_news_doesnt_count(app):
    assert not eaapp.to_the_question(NUMBER, eaapp.log_end()) and not app.pressed


def test_the_log_started_over(app):
    since = eaapp.log_end() + 999
    assert eaapp.to_the_question(NUMBER, since)


@pytest.mark.parametrize("line", [refused("PlayableDateEnded"), refused("NoEntitlement"), refused(number="another"), refused(slug=""), ""])
def test_any_other_answer_is_left_alone(app, line):
    since = eaapp.log_end()
    says(line)
    assert not eaapp.to_the_question(NUMBER, since) and not app.pressed


@pytest.mark.parametrize("change", [
    {"goes_to": "https://pc.ea.com/en/games/racer-old"}, {"goes_to": "https://pc.ea.com/en/browse"}, {"page": ["Library", "Buy now"]},
    {"page": ["Download", "Download"]}, {"page": ["Télécharger"]}])
def test_it_stops_at_a_page_it_doesnt_expect(app, change):
    vars(app).update(change)
    since = eaapp.log_end()
    says(refused())
    assert not eaapp.to_the_question(NUMBER, since) and app.pressed == ["Get the game"]


def test_a_question_with_other_choices_is_yours(app):
    app.asks = ["Accept", "Decline", "Close"]
    since = eaapp.log_end()
    says(refused())
    assert not eaapp.to_the_question(NUMBER, since) and not app.pressed


def test_then_kura_waits_for_your_answer(app, monkeypatch):
    done, seen = threading.Event(), []
    library.scan()
    ea._known()["offers"]["OFB-EAST:9"] = {"content": "2222", "name": "Racer Z", "type": "FullGame", "ends": "", "asked": 1}
    library.scan()
    monkeypatch.setattr(paths, "DRY_RUN", False)
    monkeypatch.setattr(launch, "start", lambda copy, what: seen.append(copy["install"]["url"]) or copy["install"]["url"])
    monkeypatch.setattr(eaapp, "to_the_question", lambda number, since: seen.append((number, since)) or True)
    monkeypatch.setattr(library, "watch_install", lambda *a: seen.append(a[0]) or done.set())
    assert not launch.install("ea:OFB-EAST:9")["library"] and done.wait(5)
    assert seen == ["origin2://game/launch?offerIds=2222", ("2222", eaapp.log_end()), "ea:OFB-EAST:9"]


@pytest.mark.skipif(paths.os.name != "nt", reason="Windows only")
def test_windows_own_service_answers_in_every_thread():
    """The first thread and the next ones are set up differently: that went wrong once, and nobody saw."""
    got = []

    def go():
        got.append(screen._ask() is screen._ask())
    go()
    for _ in range(2):
        t = threading.Thread(target=go)
        t.start()
        t.join()
    assert got == [True] * 3
