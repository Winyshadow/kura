import io

import covers
import library
import pytest
import store
from PIL import Image


def picture(w=600, h=900, kind="JPEG"):
    f = io.BytesIO()
    Image.new("RGB", (w, h), "#400").save(f, kind)
    return f.getvalue()


def have():
    return {g["id"] for g in library.view()["games"] if g["cover"]}


def test_steams_own_cache_in_all_its_shapes(pc):
    cache = pc / "Steam" / "appcache" / "librarycache"
    for name in ("100_library_600x900.jpg", "200/library_600x900.jpg", "300/abc/library_capsule.jpg"):
        (cache / name).parent.mkdir(parents=True, exist_ok=True)
        (cache / name).write_bytes(picture())
    library.scan()
    covers.fetch_missing()  # the internet is off in tests: this comes from the PC alone
    assert have() == {"steam:100", "epic:Emu", "steam:300"}  # epic:Emu is the card with Steam's 200 in it
    with Image.open(covers.paths.COVER_DIR / "steam_100.jpg") as im:
        assert im.size == covers.SIZE


def test_banners_and_junk_are_refused():
    assert not covers._save("steam:1", picture(460, 215))
    assert not covers._save("steam:1", b"<html>nope</html>")
    assert not covers.url("steam:1")


def test_only_steam_and_gog_picture_servers(monkeypatch):
    asked = []
    monkeypatch.setattr(covers, "_get", lambda a, p=None: asked.append(a))
    for bad in ("http://images.gog.com/a.jpg", "https://evil.com/a.jpg", "https://gog.com.evil.com/a", "file:///C:/a.jpg"):
        covers.picture(bad)
    assert not asked
    covers.picture("//images.gog.com/a.webp")
    assert asked == ["https://images.gog.com/a.webp"]


def test_names_are_only_sent_when_switched_on(pc, monkeypatch):
    asked = []

    class Answer:
        status_code, content = 200, picture(kind="WEBP")
        def json(self):
            return {"items": [{"id": 77, "name": "Glass Orchard"}, {"id": 78, "name": "Glass Orchard 2"}]}

    def get(address, params=None):
        asked.append((address, params))
        return Answer() if "storesearch" in address or "/77/" in address or "gog.com" in address else None
    monkeypatch.setattr(covers, "_get", get)
    library.scan()
    covers.fetch_missing()
    assert not any("storesearch" in a for a, _ in asked)
    assert have() == {"gog:1002"}                          # Galaxy's own picture address
    with store.edit_user() as u:
        u["settings"]["name_covers"] = True
    covers.fetch_missing(force=True)
    assert "epic:Finch" in have()
    asked.clear()
    covers.fetch_missing()                                 # asked a moment ago: not again for a week
    assert not asked


def test_offline_is_not_the_same_as_no_cover(pc):
    library.scan()
    covers.fetch_missing()
    assert store.load(store.COVERS_FILE) == {}
