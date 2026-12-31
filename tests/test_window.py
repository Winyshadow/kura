"""Out of sight, the window uses as little as it can: see _rest in app/window.py."""

import sys
import types

import pytest
import window


@pytest.fixture
def did(monkeypatch):
    """A made-up window that writes down what's asked of it."""
    done = []

    class Core:
        IsSuspended = False

        def __setattr__(self, name, value):
            done.append(f"memory {value}") if name == "MemoryUsageTargetLevel" else object.__setattr__(self, name, value)

        def TrySuspendAsync(self):
            done.append("sleep")
            self.IsSuspended = True

        def Resume(self):
            done.append("wake")
            self.IsSuspended = False
    web = types.SimpleNamespace(CoreWebView2=Core(), Visible=True)
    win = types.SimpleNamespace(evaluate_js=lambda js: done.append(js.split("&& ")[1]), show=lambda: done.append("show"), restore=lambda: None,
                                native=types.SimpleNamespace(browser=types.SimpleNamespace(webview=web), Invoke=lambda do: do()))
    monkeypatch.setitem(sys.modules, "System", types.SimpleNamespace(Action=lambda do: do))
    monkeypatch.setitem(sys.modules, "Microsoft.Web.WebView2.Core", types.SimpleNamespace(
        CoreWebView2MemoryUsageTargetLevel=types.SimpleNamespace(Low="low", Normal="normal")))
    monkeypatch.setattr(window, "_win", win)
    monkeypatch.setattr(window, "_paint_title_bar", lambda: None)
    monkeypatch.setattr(window, "_state", {"hidden": False, "small": False, "quitting": False})
    window._ready.set()
    yield done
    window._ready.clear()


def test_in_the_tray_it_sleeps_and_wakes_before_it_shows(did):
    window._state["hidden"] = True
    window._rest()
    assert did == ["window.kuraHidden(true, true)", "memory low", "sleep"]  # told first: asleep it hears nothing
    did.clear()
    window.show()
    assert did == ["wake", "memory normal", "window.kuraHidden(false, false)", "show"] and not window._state["hidden"]


def test_minimised_it_only_gives_memory_back(did):
    window._state["small"] = True
    window._rest()
    assert did == ["window.kuraHidden(true, false)", "memory low"]


def test_an_older_webview_just_stays_awake(did, monkeypatch):
    monkeypatch.delitem(sys.modules, "Microsoft.Web.WebView2.Core")
    monkeypatch.setitem(sys.modules, "Microsoft.Web.WebView2.Core", types.SimpleNamespace())
    window._state["hidden"] = True
    window._rest()
    window.show()
    assert did[-1] == "show"
