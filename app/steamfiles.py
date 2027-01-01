"""Two of Steam's own files on this PC, for DLC (only read, never changed):

  appcache/packageinfo.vdf       every package of your account, with the numbers of what's in it
  appcache/appinfo/appinfo_*.vdf what Steam knows about each game and DLC, spread over 256 small files

Valve doesn't describe them, so they can change with any update. Then everything here answers None, and
K.U.R.A. goes on with what Steam's shop says.
"""

from __future__ import annotations

import struct
import threading
import time

import steamscan
import store

PACKAGES, APPS = 0x06565528, 0x0756442A  # the number each file starts with; another one means another layout
_END = 0xFFFFFFFF
_lock = threading.RLock()
_owned = {"from": None, "apps": None}


def _text(data: bytes, at: int) -> tuple[str, int]:
    end = data.index(0, at)
    return data[at:end].decode("utf-8", "replace"), end + 1


def _block(data: bytes, at: int, words: list[bytes] | None = None) -> tuple[dict, int]:
    """Valve's {key: value} in bytes. With words, a key is a place in that list. Keys are lower-cased."""
    out: dict = {}
    while at < len(data):
        kind = data[at]
        at += 1
        if kind == 8:
            return out, at
        if words is None:
            key, at = _text(data, at)
        else:
            key, at = words[struct.unpack_from("<I", data, at)[0]].decode("utf-8", "replace"), at + 4
        if kind == 0:
            value, at = _block(data, at, words)
        elif kind == 1:
            value, at = _text(data, at)
        elif kind in (2, 3):
            value, at = struct.unpack_from("<i", data, at)[0], at + 4
        elif kind == 7:
            value, at = struct.unpack_from("<Q", data, at)[0], at + 8
        else:
            raise ValueError(f"kind {kind}")
        out[key.lower()] = value
    return out, at


def _number(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


_BAD = (OSError, ValueError, IndexError, KeyError, struct.error, RecursionError)


def owned() -> frozenset[int] | None:
    """The numbers of everything on the Steam account: games and DLC. Not what was free for a weekend, or only
    comes with a subscription. None when Steam or its file isn't there, or K.U.R.A. can't read it."""
    home = steamscan.steam_dir()
    if not home:
        return None
    f = home / "appcache" / "packageinfo.vdf"
    try:
        state = (str(f), f.stat().st_mtime_ns, f.stat().st_size)
        with _lock:
            if _owned["from"] == state:
                return _owned["apps"]
        apps = _packages(f.read_bytes())
    except OSError:
        return None
    except _BAD as exc:
        store.log(f"Steam's list of packages can't be read ({exc.__class__.__name__}: {exc}).", "warn")
        apps = None
    with _lock:
        _owned.update({"from": state, "apps": apps})
    return apps


def _packages(data: bytes) -> frozenset[int]:
    if struct.unpack_from("<I", data, 0)[0] != PACKAGES:
        raise ValueError("another layout")
    at, now, apps = 8, time.time(), set()
    while True:
        if struct.unpack_from("<I", data, at)[0] == _END:
            return frozenset(apps)
        root, at = _block(data, at + 36)  # its number, a checksum, the change and a token come first
        for p in root.values():
            more = _dict(_dict(p).get("extended"))
            if ("freeweekend" in more and _number(more.get("expirytime")) < now) or more.get("mastersubscriptionappid"):
                continue
            apps.update(_number(a) for a in _dict(_dict(p).get("appids")).values())


def _shard(data: bytes):
    """(number, its bytes, the words) of everything in one of the small files."""
    magic, _, _, _, count, index, _, words, _ = struct.unpack_from("<9I", data, 0)
    if magic != APPS:
        raise ValueError("another layout")
    table = data[44 + index:44 + index + words].split(b"\0")
    for n in range(count):
        app, at, size = struct.unpack_from("<3I", data, 44 + 80 * n)
        at += 44 + index + words
        yield app, data[at:at + size], table


def _info(data: bytes, words: list[bytes]) -> dict:
    root = _block(data, 20, words)[0]
    return _dict(root.get("appinfo")) or root


def _parent(info: dict) -> int:
    return _number(_dict(info.get("common")).get("parent") or _dict(info.get("extended")).get("dlcforappid"))


def dlc_of(game: int, mine: frozenset[int]) -> dict | None:
    """{"names": your DLC of this game, number -> name, "files": numbers of the DLC that have a download of their own}.
    mine: what owned() said. None when Steam's files don't say."""
    home = steamscan.steam_dir()
    files = sorted((home / "appcache" / "appinfo").glob("appinfo_*.vdf")) if home else []
    found: dict[int, dict] = {}
    it, number = None, struct.pack("<i", game)
    try:
        for f in files:
            for app, data, words in _shard(f.read_bytes()):
                if app == game:
                    it = _info(data, words)
                elif app in mine and number in data:  # first a quick look: reading them all takes ten times as long
                    info = _info(data, words)
                    if _parent(info) == game and str(_dict(info.get("common")).get("type")).lower() == "dlc":
                        found[app] = info
        if it is None:
            return None
        listed = {_number(i) for i in str(_dict(it.get("extended")).get("listofdlc") or "").split(",")}
        rest = (listed & mine) - set(found)
        for f in files if rest else []:  # a few DLC don't name their game, but the game does name them
            found.update({app: _info(data, words) for app, data, words in _shard(f.read_bytes()) if app in rest})
    except _BAD as exc:
        store.log(f"Steam's information about games can't be read ({exc.__class__.__name__}: {exc}).", "warn")
        return None
    return {"names": {i: str(_dict(x.get("common")).get("name") or "") for i, x in found.items()},
            "files": {_number(d.get("dlcappid")) for d in _dict(it.get("depots")).values() if isinstance(d, dict) and _for_windows(d)} - {0}}


def _for_windows(depot: dict) -> bool:
    systems = str(_dict(depot.get("config")).get("oslist") or "")
    return not systems or "windows" in systems
