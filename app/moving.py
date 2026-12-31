"""The first start of the installed K.U.R.A.: bring over what the copy with START.bat had saved.

It's copied: the old folder stays as it is. user.json comes last, so a copy that was broken off
halfway is simply done again at the next start."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import paths
import sister
import store

# Made again when needed. The other things in webview are how you set up the page (cover size and so on).
LEAVE = ("galaxy-copy", "kura*.log", "*.tmp", "*.damaged-*", "Cache", "Code Cache", "GPUCache", "Dawn*Cache", "GrShaderCache", "GraphiteDawnCache",
         "ShaderCache", "Service Worker", "component_crx_cache", "extensions_crx_cache", "Crashpad", "BrowserMetrics*", "lockfile")
LAST = (store.LIBRARY_FILE + ".bak", store.LIBRARY_FILE, store.USER_FILE + ".bak", store.USER_FILE)


def _has_user(data: Path) -> bool:
    return any((data / f).exists() for f in (store.USER_FILE, store.USER_FILE + ".bak"))


def old_data() -> Path | None:
    """The data folder of the copy with START.bat, when this one is still empty."""
    if _has_user(paths.DATA_DIR):
        return None
    said = os.environ.get("KURA_MOVE_FROM") or ("" if os.environ.get("KURA_HOME") else sister.read(sister.US))
    data = Path(said).parent / "data"
    return data if Path(said).name.lower() == "start.bat" and _has_user(data) and data.resolve() != paths.DATA_DIR.resolve() else None


def bring(old: Path) -> None:
    """Raises OSError when something that matters couldn't be copied; then nothing counts as moved."""
    new = paths.DATA_DIR
    try:
        shutil.copytree(old, new, ignore=lambda folder, names: shutil.ignore_patterns(*LEAVE)(folder, names) | (set(LAST) if Path(folder) == old else set()), dirs_exist_ok=True)
    except shutil.Error as exc:  # it copied what it could
        lost = [src for src, *_ in exc.args[0] if (old / "webview") not in Path(src).parents]
        if lost:
            raise OSError(f"{Path(lost[0]).name} couldn't be copied") from exc
    for name in LAST:
        if (old / name).exists():
            part = new / (name + ".part")
            shutil.copy2(old / name, part)
            os.replace(part, new / name)
    with store.edit_user() as u:
        u["moved_from"] = str(old)
