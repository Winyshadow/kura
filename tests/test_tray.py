"""The icon next to the clock."""

import threading

import tray


class Icon:
    visible = True

    def __init__(self):
        self.shown, self.twice = 0, threading.Event()

    def _show(self):
        self.shown += 1
        if self.shown == 1:
            raise OSError("Windows is busy")  # once: it has to try again
        self.twice.set()


def test_the_icon_is_offered_again_until_you_quit(monkeypatch):
    icon = Icon()
    monkeypatch.setattr(tray, "SHOW_AGAIN", 0.01)
    monkeypatch.setattr(tray, "_icon", icon)
    t = threading.Thread(target=tray._keep_showing, args=(icon,), daemon=True)
    t.start()
    assert icon.twice.wait(5)
    tray._icon = None  # quitting
    t.join(5)
    assert not t.is_alive()
