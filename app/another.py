"""Another K.U.R.A. that's running on this PC: which one is it, and asking it to quit.

Two moments need this: an update replaces the installed program, so that one has to stop first; and
the installed K.U.R.A. takes over from the copy with START.bat, which would keep its spot (the port)."""

from __future__ import annotations

import ctypes
import json
import os
import socket
import time
import urllib.request
from pathlib import Path

import paths

URL = f"http://127.0.0.1:{paths.PORT}"


def _post(path: str) -> None:
    urllib.request.urlopen(urllib.request.Request(URL + path, data=b"{}", headers={"Content-Type": "application/json"}), timeout=5).close()


def opens() -> str:
    """The full path of what opened the K.U.R.A. that runs now. "" for one from before 0.9.0's part 4."""
    try:
        with urllib.request.urlopen(f"{URL}/api/who", timeout=5) as r:
            return str(json.loads(r.read()).get("opens") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def from_start_bat() -> bool:
    """Is it the copy with START.bat? Only asked when a K.U.R.A. does run."""
    return Path(opens() or "START.bat").name.lower() == "start.bat"


def port_is_free() -> bool:
    with socket.socket() as s:  # can we have the port ourselves? Asking an empty one takes Windows 2 seconds
        s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        try:
            s.bind(("127.0.0.1", paths.PORT))
            return True
        except OSError:
            return False


def _until(true, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            return False
        time.sleep(0.2)
    return True


def ask_to_quit(wait: float = 15) -> bool:
    """It saves and quits by itself, like Quit in its own menu. False when it's still there."""
    try:
        _post("/api/quit")
    except OSError:
        pass
    return _until(port_is_free, wait)


def _same_program(exe: Path) -> list[int]:
    """The running programs that are exactly this file, except this one itself."""
    kernel, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    kernel.OpenProcess.restype = ctypes.c_void_p
    pids, used = (ctypes.c_uint32 * 8192)(), ctypes.c_uint32()
    psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(used))
    found = []
    for pid in pids[:used.value // 4]:
        handle = kernel.OpenProcess(0x1000, False, pid) if pid and pid != os.getpid() else None  # only its name
        if not handle:
            continue
        name, length = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
        if kernel.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, name, ctypes.byref(length)) and os.path.normcase(name.value) == os.path.normcase(str(exe)):
            found.append(pid)
        kernel.CloseHandle(ctypes.c_void_p(handle))
    return found


def stop_this_program(wait: float = 10) -> int:
    """KURA.exe --quit: the setup runs this before it replaces or removes the program. It only ever
    stops this very file, never a K.U.R.A. in another folder."""
    exe = paths.OPENS_US
    if _same_program(exe):
        if os.path.normcase(opens()) == os.path.normcase(str(exe)):
            ask_to_quit(wait)
        if not _until(lambda: not _same_program(exe), 3):
            kernel = ctypes.WinDLL("kernel32")
            kernel.OpenProcess.restype = ctypes.c_void_p
            for pid in _same_program(exe):
                handle = kernel.OpenProcess(0x0001, False, pid)
                if handle:
                    kernel.TerminateProcess(ctypes.c_void_p(handle), 0)
                    kernel.CloseHandle(ctypes.c_void_p(handle))
            _until(lambda: not _same_program(exe), 5)
    return 0
