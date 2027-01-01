"""Part 1 of 0.9.0: how far installs are, coming back to the front, EA's numbers, the Ubisoft sign-in, and Xbox games you only played."""

import json
import sys
import time
import types

import accounts
import ea
import fake_pc
import gamepass
import kura
import launch
import library
import paths
import playtime
import pytest
import questions
import signin
import steamscan
import store
import ubisoftweb
import window

HOST = {"Host": f"127.0.0.1:{paths.PORT}"}


@pytest.fixture(autouse=True)
def scanned(pc):
    library.scan()
    return pc


@pytest.fixture
def web():
    return kura.app.test_client()


def game(name):
    return next((g for g in library.view()["games"] if g["name"] == name), None)


def copy(copy_id):
    return next((c for g in library.view()["games"] for c in g["copies"] if c["id"] == copy_id), None)


# ------------------------------------------------------------------ installs
def manifest(pc, flags, **sizes):
    lines = "".join(f'"{k}" "{v}"\n' for k, v in sizes.items())
    fake_pc.write(pc / "SteamLibrary" / "steamapps" / "appmanifest_500.acf", f'"AppState" {{ "appid" "500" "name" "Still Downloading" "StateFlags" "{flags}" "installdir" "S"\n{lines}}}')


def test_steam_says_how_far_it_is(pc, web):
    assert steamscan.progress("500") == {"pct": None, "paused": False}      # it's only just begun
    manifest(pc, 1026, BytesToDownload=1000, BytesDownloaded=600, BytesToStage=3000, BytesStaged=400)
    assert web.get("/api/status", headers=HOST).json["installs"]["steam:500"] == {"pct": 25, "paused": False}
    manifest(pc, 1026 | 512, BytesToDownload=1000, BytesDownloaded=1000, BytesToStage=10, BytesStaged=10)
    assert steamscan.progress("500") == {"pct": 99, "paused": True}         # 100 is for when it's really there
    assert steamscan.progress("123456") == {"pct": None, "paused": False}


def test_a_store_that_says_nothing_shows_installing_until_you_say_no(web):
    assert not copy("xbox:777")["installing"]
    library._installing["xbox:777"] = time.time()
    assert copy("xbox:777")["installing"] and library.installs()["xbox:777"] == {"pct": None, "paused": False}
    web.post("/api/install/forget", json={"copy": "xbox:777"}, headers=HOST)
    assert not copy("xbox:777")["installing"] and "xbox:777" not in library.installs()


def test_it_comes_back_once_when_the_store_has_started(pc, monkeypatch):
    came = []
    monkeypatch.setattr(window, "take_over_from", lambda programs: came.append(programs) or True)
    library._installing["steam:100"] = library._installing["steam:500"] = library._installing["epic:Wren"] = time.time()
    library._come_back.update({"steam:500", "epic:Wren"})
    library.look_at_installs()
    library.look_at_installs()
    assert came == [questions.PROGRAMS["steam"]] and library._come_back == {"epic:Wren"}  # Epic is still asking


def test_an_install_from_before_a_restart_is_followed_again(monkeypatch):
    followed = []
    monkeypatch.setattr(library.paths, "DRY_RUN", False)
    monkeypatch.setattr(library, "_watch_too", followed.extend)
    library._follow()
    assert sorted(followed) == ["epic:Snail", "steam:500"] and not library._come_back


def test_gog_doesnt_ask_so_kura_does(web):
    """GOG Galaxy starts at once, found out the hard way on 31 December 2026."""
    ask = web.post("/api/install", json={"copy": "gog:1002"}, headers=HOST).json
    assert ask["ok"] and ask["ask"] and "started" not in ask
    assert "installGame" in web.post("/api/install", json={"copy": "gog:1002", "sure": True}, headers=HOST).json["started"]
    assert "ask" not in web.post("/api/install", json={"copy": "steam:200"}, headers=HOST).json


@pytest.fixture
def screen(monkeypatch):
    """What's on the screen: windows of the store with their size, which one is in front, which has a dialog."""
    now = {"windows": {1: 2_000_000}, "front": 1, "dialog": set()}
    monkeypatch.setattr(questions, "_windows", lambda programs: dict(now["windows"]))
    monkeypatch.setattr(questions, "_in_front", lambda: now["front"])
    monkeypatch.setattr(questions, "_dialog_in", lambda h: h in now["dialog"])
    return now


def test_steams_question_is_a_small_window(screen):
    screen["windows"][2] = 500_000                                          # the list of friends was already there
    q = questions.Question("steam")
    assert q.open() is False
    screen["windows"][3] = 540 * 480
    assert q.open() is True
    screen["front"] = 99                                                   # also when you look at something else
    assert q.open() is True
    del screen["windows"][3]
    assert q.open() is False


def test_steam_just_starting_up_is_no_question(screen):
    screen["windows"] = {}
    q = questions.Question("steam")
    screen["windows"] = {5: 2_000_000}
    assert q.open() is False


def test_epics_question_is_inside_its_window(screen):
    q = questions.Question("epic")
    assert q.open() is False
    screen["dialog"].add(1)
    assert q.open() is True
    screen["front"] = 99
    assert q.open() is None


def said(*what):
    """What Answered makes of this, one look every half second."""
    a = questions.Answered()
    return [i for i, o in enumerate(what) if a.tell(o, 100 + i / 2)]


def test_when_you_have_answered():
    assert said(False, True, True, False, False, False, False, False) == [6]   # once, and not at the first glimpse
    assert said(False, False, False, False, False) == []                       # never asked: a store that opens isn't an answer
    assert said(True, False, True, True, False, False, False, False) == [7]    # a second question right after the first
    assert said(True, None, False, False, False, False) == [5]                 # Windows couldn't tell for a moment
    assert said(True, *[None] * 9, False, False, False, False) == []           # you left by yourself, and came back later


def test_cancel_brings_kura_back(monkeypatch):
    came, looks = [], iter([True, False])
    monkeypatch.setattr(questions.Answered, "SURE_AFTER", 0)
    monkeypatch.setattr(window, "take_over_from", lambda programs: came.append(programs) or library._installing.clear() or True)
    monkeypatch.setattr(library.time, "sleep", lambda s: None)
    library._installing["epic:Wren"] = time.time()
    library._come_back.add("epic:Wren")
    library._wait_for_answer("epic:Wren", types.SimpleNamespace(open=lambda: next(looks)))
    assert came == [questions.PROGRAMS["epic"]] and not library._come_back
    assert not copy("epic:Wren")["installing"]                             # you said Cancel, so the card still says Install


# ------------------------------------------------------------------ EA
CATALOGUE = {
    "OFB-1": ("1111", "Racer Y™", "FullGame"), "OFB-EAST:9": ("2222", "Racer Z", "FullGame"),
    "Origin.OFR.50.1": ("racer_n", "Racer New Deluxe Edition", "FullGame"), "Origin.OFR.50.2": ("racer_n", "Racer New™", "FullGame"),
    "Origin.OFR.50.3": ("3333_oa", "Racer Tomorrow (Trial)", "FullGame"), "Origin.OFR.50.4": ("4444", "Gold Paint", "Addon"),
    "Origin.OFR.50.5": ("5555", "Racer From Steam", "FullGame"), "Origin.OFR.50.6": ("6666", "Racer New (2010 Edition)", "FullGame"),
    "Origin.OFR.50.7": ("7777", "Racer Weekend", "FullGame", "2019-11-11T15:00:00.000Z"), "Origin.OFR.50.8": ("8888", "Racer Forever", "FullGame", "2999-01-01T00:00:00.000Z")}


def says(offer, installing, status):
    """A line of the EA app's log, as it was on 31 December 2026."""
    g = {"dlcChildren": [], "gameStatus": {"externalSource": "EA", "installed": status == "INSTALLED", "installing": installing, "playing": False},
         "installInfo": {"installPhaseString": "DOWNLOAD", "installStatusString": status}, "offerId": offer}
    return f"\n 60\t[x]\tVERBOSE \t(eax::ui::GamesManagerProxy::sendInstallStatus)\tWe will emit onGameStatusUpdated signal to SPA: [{json.dumps(g)}]"


def bar(value, paused="false", visible="true"):
    return f"\n 61\t[x]\tVERBOSE \t(eax::ProgressManager::Impl::updateTaskbar)\tprogress: value={value}, range=[0, 100], paused={paused}, visible={visible}"


@pytest.fixture
def ea_app(pc, monkeypatch):
    log = pc / "Local" / "Electronic Arts" / "EA Desktop" / "Logs" / "EADesktopVerbose.log"
    fake_pc.write(log, "\n".join([*(f"  12\t[x]\tDEBUG\t(eax::getGameStatusV2)\tofferId=[{o}] slug=[{s}]" for o, s in (
        ("Origin.OFR.50.1", "racer-new"), ("Origin.OFR.50.2", "racer-new"), ("Origin.OFR.50.6", "racer-new"), ("Origin.OFR.50.3", "racer-tomorrow"), ("Origin.OFR.50.4", "gold-paint"),
        ("Origin.OFR.50.5", "racer-steam"), ("Origin.OFR.50.7", ""), ("Origin.OFR.50.8", "racer-forever"), ("Origin.OFR.50.9", "nobody-knows"))),
        "searching for offerId=[Origin.OFR.50.5] externalType=[STEAM]", "searching for offerId=[Origin.OFR.50.2] externalType=[]"]))
    asked = []

    def answer(offers):
        asked.extend(offers)
        return [{"offerId": o, "contentId": CATALOGUE[o][0], "displayName": CATALOGUE[o][1], "displayType": CATALOGUE[o][2], "useEndDate": CATALOGUE[o][3] if len(CATALOGUE[o]) > 3 else None} for o in offers if o in CATALOGUE]
    monkeypatch.setattr(ea, "_ask", answer)
    library.scan()
    library.sync_ea()
    return log, asked


def test_ea_games_come_from_the_ea_app(ea_app):
    new = copy("ea:Origin.OFR.50.2")
    assert new["name"] == "Racer New" and new["can_install"] and not new["installed"]
    assert launch.install("ea:Origin.OFR.50.2")["started"] == "origin2://game/launch?offerIds=racer_n"
    assert library.find_copy("ea:Origin.OFR.50.1")["id"] == "ea:Origin.OFR.50.2" == library.find_copy("ea:Origin.OFR.50.6")["id"]  # one game, three editions
    names = {g["name"] for g in library.view()["games"]}
    assert not names & {"Racer Tomorrow (Trial)", "Gold Paint", "Racer From Steam", "Racer Weekend"} and "Racer Forever" in names


def test_ea_games_only_in_galaxys_old_list_go(ea_app):
    assert not copy("ea:OFB-EAST:9") and copy("ea:1026")["installed"]


def test_but_not_when_the_ea_app_named_only_a_few(pc, monkeypatch):
    """A game from Steam starts the EA app for a moment: its log then has that one game."""
    old = [{**library.gamescan._entry("ea", f"old-{n}", f"Racer {n}", None), "installed": False, "galaxy": ["x"]} for n in ("One", "Two", "Three")]
    raw = {"galaxy": old, "ea": [{**old[0], "id": "new-1", "name": "Racer Four"}]}
    assert len(library.merge_copies(raw)) == 4
    ea._known()["offers"]["old-Two"] = {"content": "2", "name": "Racer Two", "type": "FullGame", "ends": "2019-11-11T15:00:00.000Z", "asked": 1}
    assert {c["name"] for c in library.merge_copies(raw)} == {"Racer One", "Racer Three", "Racer Four"}


def test_numbers_from_before_are_asked_again_for_what_is_new(ea_app):
    log, asked = ea_app
    del ea._known()["offers"]["Origin.OFR.50.7"]["title"], asked[:]
    assert ea.learn([]) and asked == ["Origin.OFR.50.7"] and ea.ended("Origin.OFR.50.7") and not ea.ended("Origin.OFR.50.8")


def test_ea_installs_show_only_what_the_ea_app_says(ea_app, monkeypatch):
    log, _ = ea_app
    start, me = log.read_text(encoding="utf-8"), "ea:Origin.OFR.50.2"
    monkeypatch.setattr(playtime, "running", lambda: [r"C:\EA\EADesktop.exe"])
    library._installing[me] = time.time()                                  # you pressed Install, and the library opened

    def then(*lines):
        log.write_text(start + "".join(lines), encoding="utf-8")
        library.look_at_installs()
        return copy(me)["installing"], library.installs().get(me)
    assert then() == (False, None)                                         # nothing yet, so it still says Install
    begun = says("Origin.OFR.50.1", True, "INSTALLING")                    # the deluxe edition: the same card
    assert then(begun, bar(0, visible="false")) == (True, {"pct": None, "paused": False})
    assert then(begun, bar(34)) == (True, {"pct": 34, "paused": False})
    assert then(begun, bar(34), says("Origin.OFR.50.1", True, "PAUSED"), bar(34, paused="true")) == (True, {"pct": 34, "paused": True})
    assert then(begun, says("Origin.OFR.50.8", True, "QUEUED"), bar(50))[1]["pct"] is None   # one bar for two games says nothing about one
    assert then(begun, "\n onGameStatusUpdated signal to SPA: [{half a line") == (True, {"pct": None, "paused": False})
    monkeypatch.setattr(playtime, "running", lambda: [])
    assert then(begun, bar(35)) == (False, None)                           # the EA app was closed
    monkeypatch.setattr(playtime, "running", lambda: [r"C:\EA\EADesktop.exe"])
    assert then(begun, bar(90), says("Origin.OFR.50.1", False, "NOT_INSTALLED")) == (False, None)


def test_ea_is_asked_once_and_remembers(ea_app, monkeypatch):
    log, asked = ea_app
    library.sync_ea()
    assert len(asked) == len(set(asked))
    log.write_text("a new day", encoding="utf-8")                          # the log started over
    monkeypatch.setattr(ea, "_kept", None)                                 # and K.U.R.A. too
    library.scan()
    assert copy("ea:Origin.OFR.50.2")


def test_eas_catalogue_does_not_answer():
    library.sync_ea()                                                      # conftest: no internet
    r = launch.install("ea:OFB-EAST:9")
    assert r["library"] and r["started"] == "origin2://library/open" and not ea._known()["offers"]


# ------------------------------------------------------------------ Ubisoft
GIVEN = {"ticket": "TICKET-1", "sessionId": "SESSION-1", "rememberMeTicket": "STAY-1", "userId": "u1", "nameOnPlatform": "Ronin"}


def row(number, space, kind="game", level="owned", playable=True):
    return {"productId": number, "spaceId": space, "type": kind, "accessLevel": level, "playable": playable}


ROWS = [row(900, "0a1b-2c"), row(901, "0a1b-2c"), row(66, "s66"), row(70, "s70"), row(71, "s71", level="locked", playable=False), row(72, "s72", kind="addon"),
        row(73, "s73", playable=False), row(74, "s74"), row(75, "s75"), row(76, "s76")]
NODES = [{"spaceId": "0a1b-2c", "name": "Quiet Harbor Dawn®"}, {"spaceId": "s70", "name": "Harbor of Feathers"}, {"spaceId": "s71", "name": "Only Rented"}, {"spaceId": "s73", "name": "Closed Harbor"},
         {"spaceId": "s74", "name": "Harbor Beta"}]


@pytest.fixture
def ubisoft(monkeypatch):
    said = []

    def answer(method, url, auth, session="", body=None):
        said.append((method, url.rsplit("/", 1)[-1], auth))
        if url.endswith("sessions"):
            return {"ticket": "TICKET-2", "sessionId": "SESSION-2", "rememberMeTicket": "STAY-2"}
        return {"entitlements": ROWS} if url.endswith("entitlements") else {"data": {"viewer": {"ownedGames": {"nodes": NODES}}}}
    monkeypatch.setattr(ubisoftweb, "_ask", answer)
    monkeypatch.setattr(ubisoftweb, "_numbers", lambda: {"75": "Harbor on Steam (Steam Version)"})
    return said


def sign_in():
    library._ubisoft_games(ubisoftweb.signed_in(GIVEN))


def test_ubisofts_own_list_counts(ubisoft):
    assert copy("ubisoft:0a1b-2c")["can_install"] is False                 # GOG Galaxy's kind of number
    sign_in()
    dawn = library.find_copy("ubisoft:0a1b-2c")
    assert dawn["id"] == "ubisoft:900" and launch.install("ubisoft:0a1b-2c")["started"] == "uplay://install/900"
    names = {c["name"] for g in library.games() for c in g["copies"] if c["store"] == "ubisoft"}
    assert names == {"Quiet Harbor Dawn", "Quiet Harbor Nights", "Harbor of Feathers", "Tom Clancy's Quiet Harbor Division", "Harvest Bell"}  # the last two are installed
    assert library.view()["ubisoft"]["name"] == "Ronin" and library.view()["ubisoft"]["owned"] == 3


def test_a_game_only_in_galaxys_old_list_goes(ubisoft, monkeypatch):
    monkeypatch.setitem(library.gamescan.READERS, "galaxy", lambda: [{**library.gamescan._entry("ubisoft", "old-1", "Long Closed Harbor", None), "installed": False}])
    library.scan()
    assert game("Long Closed Harbor")
    sign_in()
    assert not game("Long Closed Harbor")
    library.disconnect_ubisoft()
    assert game("Long Closed Harbor")


def test_the_sign_in_stays_secret_and_leaves(ubisoft, web, capsys):
    accounts.connect("steam", "1", "Me", fake_pc.KEY)
    sign_in()
    kept = (paths.DATA_DIR / "accounts.json").read_text(encoding="utf-8")
    page = web.get("/", headers=HOST).text + capsys.readouterr().out + (paths.DATA_DIR / "library.json").read_text(encoding="utf-8")
    assert not any(code in text for text in (kept, page) for code in ("TICKET-1", "SESSION-1", "STAY-1"))
    assert accounts.unprotect(accounts.get("ubisoft")["secret"]) == "STAY-1" and accounts.get("ubisoft")["secret"] not in page
    assert web.post("/api/ubisoft/disconnect", json={}, headers=HOST).json["ok"]
    assert not accounts.get("ubisoft") and accounts.unprotect(accounts.steam()["secret"]) == fake_pc.KEY
    assert not any("ubisoft" in f.read_text(encoding="utf-8") for f in paths.DATA_DIR.glob("accounts.json*"))


def test_the_next_day_it_uses_the_code_to_stay_signed_in(ubisoft):
    sign_in()
    library.sync_ubisoft()
    assert len(ubisoft) == 2                                               # not again on the same day
    library._state["ubisoft_at"] = 0
    library.sync_ubisoft()
    assert ubisoft[2] == ("POST", "sessions", "rm_v1 t=STAY-1") and ubisoft[3][2] == "Ubi_v1 t=TICKET-2"
    assert accounts.unprotect(accounts.get("ubisoft")["secret"]) == "STAY-2" and accounts.get("ubisoft")["name"] == "Ronin"


@pytest.mark.parametrize("code, words", [(401, "sign in again"), (403, "refused"), (429, "refused"), (500, "has a problem")])
def test_ubisoft_says_no(ubisoft, monkeypatch, code, words):
    sign_in()
    monkeypatch.undo()
    calls = []

    def no(method, url, **k):
        calls.append(url)
        return types.SimpleNamespace(status_code=code, json=lambda: {})
    monkeypatch.setattr(ubisoftweb.requests, "request", no)
    with pytest.raises(ubisoftweb.UbisoftError, match=words):
        ubisoftweb.renew("STAY-1")
    assert len(calls) == 1                                                 # it asks once, and doesn't try to get around it


def test_a_problem_keeps_your_games(ubisoft, monkeypatch):
    sign_in()

    def broken(*a, **k):
        raise KeyError("TICKET-2")
    monkeypatch.setattr(ubisoftweb, "_ask", broken)
    library.sync_ubisoft(force=True)
    said = library.view()["ubisoft"]
    assert said["owned"] == 3 and "Something went wrong" in said["error"] and "TICKET" not in said["error"]


def test_connect_goes_through_the_window(ubisoft, web, monkeypatch):
    monkeypatch.setattr(signin, "ask", lambda which: dict(GIVEN))
    web.post("/api/ubisoft/connect", json={}, headers=HOST)
    for _ in range(40):
        if library.view()["ubisoft"]["owned"]:
            break
        time.sleep(0.05)
    assert library.view()["ubisoft"]["connected"]


def test_the_window_only_reads_the_stores_own_page(monkeypatch, capsysbinary):
    """And only takes the few things it needs from it."""
    monkeypatch.undo()
    pages = iter(["https://connect.ubisoft.com.evil.example/login", "http://connect.ubisoft.com/", "https://connect.ubisoft.com/ready"])
    read = []

    class Window:
        at = ""

        def get_current_url(self):
            Window.at = next(pages, "https://connect.ubisoft.com/ready")
            return Window.at

        def evaluate_js(self, text):
            read.append(Window.at)
            return json.dumps({**GIVEN, "email": "someone@example.com"} if "PRODloginData" in text else None)

        def destroy(self):
            pass
    made = Window()
    fake = types.SimpleNamespace(windows=[made], create_window=lambda *a, **k: made, start=lambda f, w, **k: f(w))
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(signin.time, "sleep", lambda s: None)
    assert signin.main("ubisoft") == 0
    assert set(read) == {"https://connect.ubisoft.com/ready"} and json.loads(capsysbinary.readouterr().out) == GIVEN


# ------------------------------------------------------------------ Xbox
def test_an_xbox_game_you_only_played_does_not_count(web):
    g = game("Copper Valley (PC)")
    assert g["maybe"] and g["copies"][0]["maybe"] and not g["suggested"]
    assert not game("Tide Runner")["maybe"]                                # installed
    assert web.post("/api/mark", json={"what": "owned", "id": g["id"], "on": True}, headers=HOST).json["ok"]
    assert not game("Copper Valley (PC)")["maybe"] and game("Copper Valley (PC)")["said_owned"]
    library.mark("owned", g["id"], False)
    assert game("Copper Valley (PC)")["maybe"]


def test_a_copy_that_may_not_be_yours_comes_last():
    library._put({"galaxy": [{**library.gamescan._entry("xbox", "5", "Two Homes", None), "installed": False, "last_played": 9},
                             {**library.gamescan._entry("psn", "P5", "Two Homes", None), "installed": False, "console": True}]})
    g = game("Two Homes")
    assert [c["store"] for c in g["copies"]] == ["psn", "xbox"] and not g["maybe"]


def test_game_pass_makes_them_playable(web, monkeypatch):
    def microsoft(url, params):
        return [{"siglId": "x"}, {"id": "PRODUCT1"}] if "sigls" in url else {"Products": [{"AlternateIds": [{"IdType": "XboxTitleId", "Value": "777"}, {"IdType": "Other", "Value": "8"}]}]}
    monkeypatch.setattr(gamepass, "_get", microsoft)
    assert gamepass.learn() and gamepass.games() == {"777"} and not gamepass.learn()
    assert game("Copper Valley (PC)")["maybe"]                             # you didn't say that you have it
    with store.edit_user() as u:
        u["settings"]["game_pass"] = True
    c = game("Copper Valley (PC)")["copies"][0]
    assert c["pass"] and not c["maybe"]
