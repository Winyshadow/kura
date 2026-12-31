"""Store accounts you connect yourself, in accounts.json. Never a password.

A key or sign-in is encrypted by Windows (DPAPI) before it's saved: only your Windows account on this PC can
read it back. On another PC the file is worthless, so there you connect again.
"""

from __future__ import annotations

import base64
import ctypes

import paths
import store

FILE = "accounts.json"


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _windows(function: str, data: bytes) -> bytes:
    held = ctypes.create_string_buffer(data, len(data))
    given, back = _Blob(len(data), ctypes.cast(held, ctypes.c_void_p)), _Blob()
    no_questions = 1  # CRYPTPROTECT_UI_FORBIDDEN
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    if not getattr(crypt, function)(ctypes.byref(given), None, None, None, None, no_questions, ctypes.byref(back)):
        raise OSError(f"{function} failed ({ctypes.get_last_error()})")
    try:
        return ctypes.string_at(back.data, back.size)
    finally:
        kernel.LocalFree(ctypes.c_void_p(back.data))


def protect(text: str) -> str:
    return base64.b64encode(_windows("CryptProtectData", text.encode())).decode()


def unprotect(text: str) -> str:
    """The key again, or "" when this isn't the PC or Windows account that saved it."""
    try:
        return _windows("CryptUnprotectData", base64.b64decode(text)).decode()
    except (OSError, ValueError):
        return ""


def get(which: str) -> dict | None:
    """{"id", "name", "secret"} of "steam" or "ubisoft", or None when it isn't connected."""
    a = store.load(FILE).get(which)
    return a if isinstance(a, dict) and a.get("id") else None


def connect(which: str, account_id: str, name: str, secret: str) -> None:
    """secret: the Steam key, or what Ubisoft gave to stay signed in."""
    store.save(FILE, {**store.load(FILE), which: {"id": account_id, "name": name, "secret": protect(secret)}})


def disconnect(which: str) -> None:
    """Really gone: from the spare copy too."""
    left = {k: v for k, v in store.load(FILE).items() if k != which}
    for f in (FILE, FILE + ".bak"):
        (paths.DATA_DIR / f).unlink(missing_ok=True)
    if left:
        store.save(FILE, left)


def steam() -> dict | None:
    return get("steam")
