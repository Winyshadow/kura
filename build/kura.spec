# PyInstaller's recipe for the installed K.U.R.A. (KURA.exe and its _internal folder).
# Not by hand: build.ps1 runs it, then makes KURASetup.exe of the result.
import os

import comtypes.client  # makes its folder "gen" on a fresh PC (such as GitHub's), so that is packed in too

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = os.path.join(ROOT, "app")
BRAND = os.path.join(ROOT, "brand")
# All of K.U.R.A.'s own files, so nothing that's only loaded inside a function is left out
MODULES = sorted(f[:-3] for f in os.listdir(APP) if f.endswith(".py") and f != "kura.py")

a = Analysis(
    [os.path.join(APP, "kura.py")],
    pathex=[APP],
    datas=[
        (os.path.join(APP, "web"), "web"),
        (os.path.join(BRAND, "icons", "web"), "brand/icons/web"),
        (os.path.join(BRAND, "icons", "tray"), "brand/icons/tray"),
        (os.path.join(BRAND, "icons", "windows"), "brand/icons/windows"),
        (os.path.join(BRAND, "symbol"), "brand/symbol"),
        (os.path.join(BRAND, "wolf-mask.png"), "brand"),
        (os.path.join(os.environ["KURA_WORK"], "VERSION"), "."),
        (os.path.join(ROOT, "LICENSE"), "."),
    ],
    hiddenimports=MODULES + ["pystray._win32", "webview.platforms.edgechromium", "webview.platforms.winforms", "clr", "comtypes.client", "comtypes.stream", "comtypes.gen"],
    excludes=["tkinter"],
    module_collection_mode={"pystray": "py"},  # as separate files: its licence (LGPL) says people may swap it
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="KURA",
    console=False,  # no black window: everything goes to kura.log
    icon=os.path.join(BRAND, "icons", "windows", "kura.ico"),
    version=os.path.join(os.environ["KURA_WORK"], "version_info.txt"),
    upx=False,  # packed programs upset virus scanners
)
coll = COLLECT(exe, a.binaries, a.datas, name="KURA", upx=False)
