"""K.U.R.A., Keeper of Untold Realms & Adventures: the program itself.

A small web server that only this PC can reach (127.0.0.1) serves the page and does the work;
window.py shows that page in its own window and tray.py puts the symbol next to the clock.

  python kura.py            the app: window and tray
  python kura.py --server   only the server, for trying it in a browser and for tests
  KURA.exe --quit           ask the one that's running to quit (the setup does this)
  KURA.exe --check          are all parts packed in? Says so in the log (build.ps1 does this)
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import traceback
import urllib.request

from flask import Flask, jsonify, request, send_file, send_from_directory

import achievements
import another
import art
import covers
import dlc
import guides
import launch
import library
import moving
import news
import paths
import playtime
import radar
import signin
import sister
import steamweb
import store
import tray
import updates
import window

URL = f"http://127.0.0.1:{paths.PORT}"
LOCAL_HOSTS = {f"127.0.0.1:{paths.PORT}", f"localhost:{paths.PORT}"}
PING_TIMEOUT = 5
SCAN_AGAIN_AFTER = 600  # opening the window rescans when the last scan is older than this (seconds)

app = Flask(__name__, static_folder=None)
app.json.sort_keys = False  # the stores keep their own order

BRAND = {  # the finished artwork the page uses
    "icon.png": "icons/web/icon-192.png",
    "favicon.png": "icons/web/favicon-32.png",
    "symbol.svg": "symbol/kura-symbol-red.svg",
    "wolf-mask.png": "wolf-mask.png",
}
WEB_FILES = {"style.css", "app.js", "gate.webp", "loot-radar.webp", "fonts/lootradar-display-regular.woff", "fonts/lootradar-display-bold.woff"}


def _err(msg: str, code: int = 400, **more):
    return jsonify({"ok": False, "error": msg, **more}), code


@app.before_request
def _own_page_only():
    """Any website open in your browser can send requests to 127.0.0.1. Only K.U.R.A.'s own page
    may read the library or start games: it must be addressed as this PC (stops "DNS rebinding"),
    and a request sent by a web page must come from K.U.R.A.'s own address."""
    host = (request.host or "").lower()
    origin = (request.headers.get("Origin") or "").lower()
    if (host not in LOCAL_HOSTS or (origin and origin != f"http://{host}")
            or (request.path != "/" and request.headers.get("Sec-Fetch-Site", "").lower() in ("cross-site", "same-site"))):
        return _err("Refused: this request didn't come from K.U.R.A.'s own page.", 403)
    if request.method == "POST" and not request.is_json:
        return _err("Refused.", 400)
    return None


# ------------------------------------------------------------------ the page
def _settings() -> dict:
    return {**store.user()["settings"], "version": paths.version(), "data": str(paths.DATA_DIR), "moved_from": store.user()["moved_from"]}


@app.get("/")
def index():
    """The page with the saved game list already in it, so the games are there from the first moment."""
    html = (paths.WEB_DIR / "index.html").read_text(encoding="utf-8")
    boot = json.dumps({"library": library.view(), "settings": _settings()}, ensure_ascii=False)
    boot = boot.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = html.replace("/*BOOT*/null", boot, 1).replace("{{v}}", paths.version())
    return html, 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}


@app.get("/web/<path:name>")
def web_file(name):
    if name not in WEB_FILES:
        return _err("Not found.", 404)
    return send_from_directory(paths.WEB_DIR, name, max_age=0)


@app.get("/brand/<name>")
def brand_file(name):
    if name not in BRAND:
        return _err("Not found.", 404)
    return send_from_directory(paths.BRAND_DIR, BRAND[name], max_age=86400)


@app.get("/cover/<name>")
def cover(name):
    if not name.endswith(".jpg"):
        return _err("Not found.", 404)
    return send_from_directory(paths.COVER_DIR, name, max_age=30 * 86400)


@app.get("/art/<what>")
def wide_art(what):
    """A game's wide picture or its logo."""
    g = library.find_game(request.args.get("id") or "")
    file = {"wide": art.wide, "logo": art.logo}[what](g) if g and what in ("wide", "logo") else None
    if not file:
        return _err("Not found.", 404)
    return send_file(file, max_age=86400)


@app.get("/picture/<name>")
def picture(name):
    """An achievement's picture. The page only knows names that achievements.py gave it."""
    if not re.fullmatch(r"[0-9a-f]{40}\.webp", name):
        return _err("Not found.", 404)
    file = achievements.picture_file(name[:-5])
    if not file:
        return _err("Not found.", 404)
    return send_from_directory(paths.DATA_DIR / "pictures", file, mimetype="image/webp", max_age=30 * 86400)


# ------------------------------------------------------------------ what the page can ask
@app.get("/api/ping")
def ping():
    return jsonify({"ok": True, "app": "kura"})


@app.get("/api/status")
def status():
    radar.keep_up()  # the page asks this while it's on screen
    updates.keep_up()
    return jsonify({**library.status(), "installs": library.installs(), "update": updates.view()})


@app.get("/api/who")
def who():
    """For the installed K.U.R.A. and its setup: which copy is running?"""
    return jsonify({"ok": True, "opens": str(paths.OPENS_US)})


@app.post("/api/quit")
def quit_now():
    """For the same two. The answer goes out first."""
    threading.Timer(0.3, _quit).start()
    return jsonify({"ok": True})


@app.post("/api/update")
def update():
    try:
        updates.update(_quit)
    except updates.UpdateError as exc:
        return _err(str(exc))
    return jsonify({"ok": True, "update": updates.view()})


@app.post("/api/update/look")
def look_for_update():
    updates.look()
    return jsonify({"ok": True, "update": updates.view()})


@app.get("/api/library")
def get_library():
    return jsonify(library.view())


@app.get("/api/game")
def game():
    """What a game's own page shows on top of what's in the library."""
    g = library.find_game(request.args.get("id") or "")
    if not g:
        return _err("That game isn't in the library any more.", 404)
    return jsonify({"id": g["id"], "about": achievements.about(g["copies"]), "news": news.of(g["copies"]), "radar": radar.of(g["copies"]), "dlc": dlc.of(g["copies"]),
                    "achievements": {c["id"]: achievements.of(c) for c in g["copies"]}})


@app.route("/api/hunt", methods=["GET", "POST"])
def hunt():
    """Guides for the achievements you miss. POST looks for them (again), GET only says how far it is."""
    data = _body() if request.method == "POST" else request.args
    c = library.find_copy(str(data.get("copy") or ""))
    if not c:
        return _err("That game isn't in the library any more.", 404)
    if request.method == "POST":
        guides.hunt(c, again=bool(data.get("again")))
    return jsonify(guides.of(c))


@app.post("/api/pin")
def pin():
    """Pin an achievement you're working on, or let it go."""
    data = _body()
    c = library.find_copy(str(data.get("copy") or ""))
    if not c or not guides.pin(c, str(data.get("name") or ""), bool(data.get("on"))):
        return _err("That achievement isn't there any more.", 404)
    return jsonify({"ok": True})


@app.post("/api/price")
def price():
    """"Check PC price", for a game you only have on a console."""
    g = library.find_game(str(_body().get("id") or ""))
    if not g:
        return _err("That game isn't in the library any more.", 404)
    if not radar.enabled():
        return _err("The link with Loot Radar is switched off in Settings.")
    try:
        return jsonify({"ok": True, **radar.price(g["copies"])})
    except radar.Silent:
        return _err("Loot Radar isn't running. Start it, then try again.", 503)
    except radar.Refused as exc:
        return _err(f"Loot Radar couldn't look it up: {exc}", 502)


@app.post("/api/radar/show")
def show_radar():
    try:
        radar.show()
    except (radar.Silent, radar.Refused):
        radar.refresh()  # it was closed just now: the button becomes "Start"
        return _err("Loot Radar isn't running.", 503)
    return jsonify({"ok": True})


@app.post("/api/radar/start")
def start_radar():
    if not radar.enabled():
        return _err("The link with Loot Radar is switched off in Settings.")
    try:
        if not radar.start():
            return _err("Loot Radar isn't on this PC any more.", 404)
    except OSError as exc:
        return _err(f"Windows couldn't start Loot Radar ({exc.strerror or exc}).", 502)
    return jsonify({"ok": True})


def _body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@app.post("/api/rescan")
def rescan():
    library.refresh_in_background(by_hand=True)
    return jsonify({"ok": True})


@app.post("/api/mark")
def mark():
    """Favourite or hide a game, take it out of Suggested, or say that you own it."""
    data = _body()
    if data.get("what") not in ("favourites", "hidden", "not_interested", "owned"):
        return _err("Refused.")
    if not library.mark(data["what"], str(data.get("id")), bool(data.get("on"))):
        return _err("That game isn't in the library any more.", 404)
    return jsonify({"ok": True})


@app.post("/api/collection")
def collection():
    """Your own collections: make, rename, delete, bring back, and put a game in or take it out."""
    data = _body()
    do, cid, name = data.get("do"), str(data.get("id") or ""), data.get("name")
    try:
        if do == "new":
            cid = library.new_collection(name)
        elif do == "rename":
            library.rename_collection(cid, name)
        elif do == "delete":
            library.delete_collection(cid)
        elif do == "restore":
            library.restore_collection(cid)
        elif do != "put":
            return _err("Refused.")
        if data.get("game"):
            library.collect(cid, str(data["game"]), bool(data.get("on", True)))
    except ValueError as exc:
        return _err(str(exc))
    return jsonify({"ok": True, "id": cid})


@app.post("/api/launch")
def launch_game():
    try:
        return jsonify({"ok": True, **launch.play(str(_body().get("copy") or ""))})
    except launch.LaunchError as exc:
        store.log(f"Launch: {exc}", "warn")
        return _err(str(exc), get=exc.get)


@app.post("/api/dlc")
def choose_dlc():
    """Opens Steam's own window for this game, where you tick the DLC you want."""
    try:
        return jsonify({"ok": True, **launch.choose_dlc(str(_body().get("copy") or ""))})
    except launch.LaunchError as exc:
        store.log(f"DLC: {exc}", "warn")
        return _err(str(exc), get=exc.get)


@app.post("/api/dlc/show")
def show_dlc():
    """A DLC you don't have, on its page in Steam."""
    try:
        return jsonify({"ok": True, **launch.show_dlc(str(_body().get("copy") or ""), str(_body().get("dlc") or ""))})
    except launch.LaunchError as exc:
        store.log(f"DLC: {exc}", "warn")
        return _err(str(exc), get=exc.get)


@app.post("/api/install")
def install_game():
    try:
        return jsonify({"ok": True, **launch.install(str(_body().get("copy") or ""), bool(_body().get("look")), bool(_body().get("sure")))})
    except launch.LaunchError as exc:
        store.log(f"Install: {exc}", "warn")
        return _err(str(exc), get=exc.get)


@app.post("/api/uninstall")
def uninstall_game():
    """Without "sure" it only says what the page should ask you."""
    try:
        return jsonify({"ok": True, **launch.uninstall(str(_body().get("copy") or ""), _body().get("sure") is True)})
    except launch.LaunchError as exc:
        store.log(f"Uninstall: {exc}", "warn")
        return _err(str(exc), get=exc.get)


@app.post("/api/install/forget")
def not_installing():
    """You changed your mind in the store, which doesn't tell K.U.R.A."""
    library.stop_waiting(str(_body().get("copy") or ""))
    return jsonify({"ok": True})


@app.post("/api/steam/connect")
def steam_connect():
    data = _body()
    key, profile = str(data.get("key") or "").strip(), str(data.get("profile") or "")[:200]
    if not re.fullmatch(r"[0-9A-Fa-f]{32}", key):
        return _err("That isn't a whole Steam key. It's 32 letters and numbers, without spaces.")
    try:
        owned = library.connect_steam(key, profile)
    except steamweb.SteamError as exc:
        return _err(str(exc))
    threading.Thread(target=covers.fetch_missing, daemon=True).start()
    return jsonify({"ok": True, "owned": owned})


@app.post("/api/steam/disconnect")
def steam_disconnect():
    library.disconnect_steam()
    return jsonify({"ok": True})


@app.post("/api/ubisoft/connect")
def ubisoft_connect():
    """Opens Ubisoft's own sign-in page in a window of its own. The page asks /api/library how it went."""
    library.connect_ubisoft()
    return jsonify({"ok": True})


@app.post("/api/ubisoft/disconnect")
def ubisoft_disconnect():
    library.disconnect_ubisoft()
    return jsonify({"ok": True})


@app.post("/api/settings")
def settings():
    data = _body()
    with store.edit_user() as u:
        before = dict(u["settings"])
        for name in ("gate", "name_covers", "loot_radar", "game_pass", "welcomed"):
            if isinstance(data.get(name), bool):
                u["settings"][name] = data[name]
        after = dict(u["settings"])
    if after["loot_radar"] != before["loot_radar"]:
        radar.forget()
        library.touch()
    if after["game_pass"] != before["game_pass"]:
        library.touch()
        library.look_up_game_pass()
    if after["name_covers"] and not before["name_covers"]:
        threading.Thread(target=covers.fetch_missing, args=(True,), daemon=True).start()
    return jsonify({"ok": True, **_settings()})


@app.post("/api/folder")
def open_folder():
    """Shows the folder with everything you saved, in Windows' own file window."""
    store.log(f"{'Would open' if paths.DRY_RUN else 'Opened'} the data folder.")
    if not paths.DRY_RUN:
        sister.may_come_forward()
        try:
            os.startfile(paths.DATA_DIR)
        except OSError:
            return _err(f"Windows didn't open the folder. It's here: {paths.DATA_DIR}")
    return jsonify({"ok": True})


@app.post("/api/show")
def show():
    """A second start of K.U.R.A. asks the one that's running to come to the front."""
    open_library()
    return jsonify({"ok": True})


# ------------------------------------------------------------------ running it
def open_library() -> None:
    if window.active():
        window.show()
    else:
        import webbrowser
        webbrowser.open(URL)


def _scan_if_old() -> None:
    if library.scanned_ago() > SCAN_AGAIN_AFTER:
        library.refresh_in_background()


def _who_is_there() -> str:
    """Who answers on our port: "kura", "other" or "" (nobody)."""
    if another.port_is_free():
        return ""
    try:
        with urllib.request.urlopen(f"{URL}/api/ping", timeout=PING_TIMEOUT) as r:
            return "kura" if json.loads(r.read()).get("app") == "kura" else "other"
    except (OSError, ValueError, AttributeError):
        return "other"


def _message(text: str, buttons: int = 0x10) -> int:
    store.log(text, "error")
    if os.name == "nt" and "--server" not in sys.argv:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None, text, paths.APP_NAME, buttons)
    return 0


def _stand_alone() -> None:
    """The installed K.U.R.A. must not pass its own parts on to the games and launchers it starts:
    they could load K.U.R.A.'s copies of Windows' runtime files instead of their own."""
    import ctypes
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    for name in [n for n in os.environ if n.startswith(("_PYI_", "_MEI"))]:
        del os.environ[name]


def _take_over() -> bool:
    """The installed K.U.R.A. starts: the copy with START.bat makes room, and on the first start what
    it had saved is copied. False: not now."""
    OK, YES = 1, 6
    while _who_is_there() == "kura" and another.from_start_bat():
        if not another.ask_to_quit() and _message(
                "The K.U.R.A. that you started with START.bat is still running.\n\nRight-click the red roof next to the clock, choose "
                "Quit K.U.R.A., and then press OK here.", 0x31) != OK:
            return False
    old = moving.old_data()
    if old:
        try:
            moving.bring(old)
            store.log(f"Copied what was saved in {old}.")
        except OSError as exc:
            return _message(f"K.U.R.A. couldn't copy your favourites, settings and covers from\n{old}\n\n({exc})\n\nNothing is lost: they're still there. "
                            "Start with an empty library now? Choose No to try again later, for example after making some space on the disk.", 0x134) == YES
    return True


def _check_parts() -> int:
    """Everything that's only loaded when it's needed, so a build that misses something is noticed."""
    import importlib
    import accounts
    import screen
    wrong = []
    for name in ("webview.platforms.edgechromium", "clr", "pystray._win32", "comtypes.client", "PIL.Image", "waitress", "aside", "eaapp", "taste", "ubisoftweb"):
        try:
            importlib.import_module(name)
        except Exception as exc:
            wrong.append(f"{name}: {exc.__class__.__name__}: {exc}")
    for name, works in (("reading windows", screen._ask), ("encryption", lambda: accounts._windows("CryptProtectData", b"x"))):
        try:
            works()
        except Exception as exc:
            wrong.append(f"{name}: {exc.__class__.__name__}: {exc}")
    wrong += [f"missing: {f}" for f in (paths.WEB_DIR / "index.html", *(paths.WEB_DIR / f for f in WEB_FILES), *(paths.BRAND_DIR / f for f in BRAND.values()),
                                        paths.BRAND_DIR / "icons" / "windows" / "kura.ico", paths.ROOT / "VERSION", paths.ROOT / "LICENSE") if not f.is_file()]
    store.log(f"Checked {paths.version()}: " + ("; ".join(wrong) or "all parts are there."), "error" if wrong else "info")
    return 1 if wrong else 0


def _log_to_file() -> None:
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if paths.LOG_PATH.exists() and paths.LOG_PATH.stat().st_size > 2_000_000:
            paths.LOG_PATH.replace(paths.LOG_PATH.with_suffix(".old.log"))
    except OSError:
        pass
    sys.stdout = sys.stderr = open(paths.LOG_PATH, "a", encoding="utf-8", buffering=1)


def _server():
    """Takes the port at once, so the window can open; run() then answers."""
    from waitress import create_server
    return create_server(app, host="127.0.0.1", port=paths.PORT, threads=12)


def _quit() -> None:
    """From the tray menu. Games keep running: they belong to their own launchers."""
    store.log("K.U.R.A. quit.")
    playtime.save()
    window.close()
    t = threading.Thread(target=tray.stop, daemon=True)  # never let the icon block the exit
    t.start()
    t.join(2)
    os._exit(0)


def _first_close() -> None:
    with store.edit_user() as u:
        first, u["tray_tip_shown"] = not u["tray_tip_shown"], True
    if first:
        tray.notify("K.U.R.A. waits down here now. Double-click the red roof to open it again; right-click it to quit.")


def main() -> int:
    if paths.INSTALLED:
        _stand_alone()
    if "--quit" in sys.argv:
        return another.stop_this_program() if paths.INSTALLED else 1
    if "--check" in sys.argv:
        _log_to_file()
        return _check_parts()
    if "--sign-in" in sys.argv:  # a small window of its own, see signin.py
        return signin.main(sys.argv[-1]) if sys.argv[-1] in signin.PAGES else 1
    server_only = "--server" in sys.argv
    if not server_only:
        _log_to_file()
        if paths.INSTALLED and not _take_over():
            return 1
    there = _who_is_there()
    if there == "kura":
        if not server_only:
            urllib.request.urlopen(urllib.request.Request(
                f"{URL}/api/show", data=b"{}", headers={"Content-Type": "application/json"}), timeout=10).close()
        return 0
    if there == "other":
        _message(f"Another program is using K.U.R.A.'s spot on this PC (port {paths.PORT}), so K.U.R.A. can't start.\n\n"
                 "Restarting the PC usually helps.")
        return 1

    server = _server()
    store.log(f"K.U.R.A. {paths.version()} started.")
    sister.say_where_we_are()
    updates.tidy_up()
    store.greet_new()
    library.load_saved()
    library.refresh_in_background()
    playtime.start()
    if server_only:
        store.log(f"The page is at {URL}")
        server.run()
        return 0

    threading.Thread(target=server.run, name="web", daemon=True).start()
    if tray.available():
        threading.Thread(target=tray.run, args=(open_library, lambda: library.refresh(by_hand=True), _quit), name="tray", daemon=True).start()
    try:
        window.run(URL, on_first_close=_first_close, on_show=_scan_if_old)
    except Exception as exc:  # no WebView2 on this PC
        store.log(f"Couldn't open K.U.R.A.'s own window ({exc}); using your browser instead.", "warn")
        open_library()
        threading.Event().wait()  # the tray's Quit ends it
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        _message("K.U.R.A. couldn't start.\n\n" + traceback.format_exc(limit=-2) + f"\nThe full log is in:\n{paths.LOG_PATH}")
        sys.exit(1)
