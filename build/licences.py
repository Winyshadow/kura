"""Writes "Open source licences.txt": everything the setup packs that others made, with their licences.

build.ps1 runs it with the Python it builds with, so the list always fits what's really in there.
It stops the build when a part has no licence text, instead of leaving it out.
"""
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = "=" * 78

MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."""

WEBVIEW2 = """Copyright (C) Microsoft Corporation. All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted
provided that the following conditions are met:

   * Redistributions of source code must retain the above copyright notice, this list of
conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above copyright notice, this list of
conditions and the following disclaimer in the documentation and/or other materials provided with
the distribution.
   * The name of Microsoft Corporation, or the names of its contributors may not be used to
endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR
IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND
FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR
CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER
IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT
OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE."""

# Packages that came without a licence file
WITHOUT_FILE = {"proxy-tools": "Copyright (c) 2013 Armin Ronacher, adapted by Jonathan Tushman 2014. "
                               "Its page says MIT:\n\n" + MIT + "\n\nIts code came from Werkzeug, whose licence is further down."}
LGPL = ("K.U.R.A. uses pystray unchanged. It's in the program folder as separate, readable files "
        "(_internal\\pystray), so you can replace it with your own version. Its source code is at "
        "https://github.com/moses-palmer/pystray\n\n")


def plain(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def packed():
    """What app/requirements.txt asks for, and what those need in turn."""
    names = [re.split(r"[^\w.-]", line)[0] for line in (ROOT / "app" / "requirements.txt").read_text().splitlines() if line.strip() and line[0] != "#"]
    found = {}
    while names:
        name = plain(names.pop())
        if name in found:
            continue
        try:
            found[name] = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue  # only needed on another system or an older Python
        names += [re.split(r"[^\w.-]", need)[0] for need in found[name].requires or [] if "extra ==" not in need]
    return [found[name] for name in sorted(found)]


def texts(part):
    files = [f for f in part.files or [] if ".dist-info" in str(f) and re.search(r"licen[sc]e|copying|notice", f.name, re.I)]
    return "\n\n".join(f.locate().read_text("utf-8", "replace").strip() for f in sorted(files, key=str))


def main(to):
    out = ["Open source parts in K.U.R.A., with their licences.",
           "K.U.R.A. itself is covered by its own licence (LICENSE), these parts by theirs. Thank you to everyone who made them."]

    def add(name, text):
        if not text.strip():
            sys.exit(f"{name} has no licence text. Look it up and add it to build/licences.py.")
        out.append(f"{LINE}\n{name}\n{LINE}\n\n{text.strip()}")

    add(f"Python {sys.version.split()[0]} - https://www.python.org", Path(sys.base_prefix, "LICENSE.txt").read_text("utf-8", "replace"))
    for part in packed():
        name = plain(part.metadata["Name"])
        add(f"{part.metadata['Name']} {part.version} - https://pypi.org/project/{name}/",
            (LGPL if name == "pystray" else "") + (texts(part) or WITHOUT_FILE.get(name, "")))
    add("Microsoft Edge WebView2 SDK (comes with pywebview) - https://www.nuget.org/packages/Microsoft.Web.WebView2", WEBVIEW2)
    packer = metadata.distribution("pyinstaller")
    add(f"PyInstaller {packer.version}, the part that starts KURA.exe - https://pyinstaller.org", texts(packer))
    Path(to).write_text("\n\n\n".join(out) + "\n", "utf-8", newline="\r\n")


if __name__ == "__main__":
    main(sys.argv[1])
