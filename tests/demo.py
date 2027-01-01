"""Shows K.U.R.A. with the made-up PC, in a browser at http://127.0.0.1:5598. Nothing real is
read, and Launch only says what it would start. To connect Steam, use the key in fake_pc.py.   app\\.venv\\Scripts\\python tests\\demo.py [extra games]
A first start:  demo.py empty  (nothing on the PC)  or  demo.py steam  (only Steam, and Loot Radar closed)"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

root = Path(tempfile.mkdtemp(prefix="kura-demo-"))
os.environ.update(KURA_HOME=str(root / "data"), KURA_PORT="5598", KURA_DRY_RUN="1")
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "app")]

import fake_pc

first = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("empty", "steam") else ""
if first:
    fake_pc.new_pc(root / "pc", os.environ.__setitem__, setattr, with_steam=first == "steam")
else:
    fake_pc.make(root / "pc", os.environ.__setitem__, setattr)
for i in range(int(sys.argv[1]) if len(sys.argv) > 1 and not first else 0):
    fake_pc.acf(root / "pc" / "SteamLibrary", 10_000 + i, f"Made Up Game {i + 1}")

(root / "data").mkdir()
if not first:
    (root / "data" / "playtime.json").write_text(json.dumps({i: [h * 3600, int(time.time()) - d * 86400] for i, h, d in (  # so there's something to suggest from
    ("steam:100", 41, 0), ("steam:400", 26, 1), ("ea:OFB-1", 12, 3), ("ubisoft:55", 9, 8))}))

import covers
import kura
import radar
import sister
import steamweb


def offline(*a, **k):  # the made-up Steam numbers belong to real games: don't fetch those covers
    raise covers.Offline("demo")


steamweb._get = fake_pc.steam_answers
sister.KEY += "-demo"  # never the real Loot Radar
runs = {"from": 0 if not first else float("inf")}


def loot_radar(*a, **k):  # made up: a few seconds after Start it's there
    if time.time() < runs["from"]:
        raise radar.Silent("closed")
    return fake_pc.radar_answers(*a, **k)


def start():
    runs["from"] = time.time() + 5
    return True


radar._get = loot_radar
if first == "steam":
    os.environ["LOCALAPPDATA"] = str(root / "local")
    fake_pc.loot_radar_here(root / "local")
    sister.start = start
covers._data = lambda r: r if isinstance(r, dict) else {}
covers._get = lambda address, params=None: (fake_pc.news_answers(params["appid"]) if "GetNewsForApp" in address else
                                            fake_pc.dlc_answers(address, params) if "dlcforapp" in address or "api.gog.com" in address else offline())

sys.argv = ["kura.py", "--server"]
kura.main()
