# K.U.R.A.: notes for Claude

K.U.R.A. (Keeper of Untold Realms & Adventures) is a Windows game library and launcher by Solitary_Samurai.
The owner is not a programmer: explain changes in plain words, prefer tables, and do the technical steps yourself.

- `..\kura-private\PLAN.md`: what each version ships. Build one version at a time.
- `..\kura-private\DECISIONS.md`: what was chosen and rejected. Read it before proposing a different approach; add major decisions.
- Those two are private: only on the owner's PC, in a small git repository of their own (commit there, never push it). It also has the history from before K.U.R.A. went public. Never copy them in here.
- `brand/BRAND.md`: which icon goes where, colours and logo rules.
- Sister app: Loot Radar (github.com/Winyshadow/loot-radar). Reuse its code, especially `app/gamescan.py`, `app/window.py`, `app/updates.py` and `build/`.

## Rules

- Versions are MAJOR.MINOR.PATCH in a `VERSION` file, with a plain-language entry in `CHANGELOG.md`: fixes bump PATCH, features bump MINOR.
- Keep a plain-language `README.md`: run, update, stop and recover, including on a new PC.
- This repository is public. Personal data, covers, logins and keys stay out of git, and so does the owner's email: commits use GitHub's no-reply address (set in this folder's git settings).
- Reading other launchers' files is read-only. Never change or delete them.
- Never start the owner's own copy from Claude's shell. The Claude desktop app runs it in a container, so its settings go to the wrong place and it closes when Claude updates. Start it with `explorer.exe "<path>"` or ask the owner to. (Learned on Loot Radar.)
- Test with a throwaway data folder, on a different port from Loot Radar (5577).

## Where things are

| Part | File |
| --- | --- |
| Start, web server, what the page can ask | `START.bat`, `app/kura.py` (port 5590) |
| Your Steam account (every owned game), encrypted key | `app/steamweb.py`, `app/accounts.py` |
| Finding games | `app/steamscan.py` (Steam), `app/gamescan.py` (all others and GOG Galaxy) |
| One card per game, favourites, hidden, collections, saved list, watching installs | `app/library.py`, `app/names.py` |
| EA without a sign-in (the EA app's log, EA's public catalogue) | `app/ea.py` |
| Install at EA: to the game's page and its Download button (`app/eaapp.py`), through what's on a window (`app/screen.py`, how screen readers do it) | see also `app/questions.py` |
| The Ubisoft sign-in: its window (a program of its own), its questions | `app/signin.py`, `app/ubisoftweb.py` |
| What's in PC Game Pass | `app/gamepass.py` |
| Achievements, descriptions | `app/achievements.py` |
| DLC on a game's page, per store; Steam's own files for it (Valve doesn't describe them) | `app/dlc.py`, `app/steamfiles.py` |
| The hunt: guides on Steam for achievements you miss, pins (through Steam's service with the key, never its website) | `app/guides.py` |
| Twitch drops and prices from Loot Radar (only its harmless questions, never `/api/state`) | `app/radar.py` |
| Open, Start or Get Loot Radar, and telling it where K.U.R.A. is (registry) | `app/sister.py` |
| Is there a new version, and the installed one updating itself | `app/updates.py` |
| The setup: PyInstaller, then Inno Setup | `build/` (`build.ps1` says how), `.github/workflows/release.yml` |
| The licences of others, put next to `KURA.exe` by the build | `build/licences.py` |
| Where files are (installed or START.bat) | `app/paths.py`; the first installed start copies the data: `app/moving.py`; asking a running K.U.R.A. to quit: `app/another.py` |
| News and patch notes from Steam | `app/news.py` |
| Timing games | `app/playtime.py` |
| Kinds and suggestions, wide pictures | `app/taste.py`, `app/art.py` |
| Covers, starting and installing games | `app/covers.py`, `app/launch.py`; what Install opens per store: `how_to_install` in `app/library.py`; what Uninstall starts: `uninstall` in each reader (`app/gamescan.py`, `app/steamscan.py`); Xbox numbers in `app/xboxstore.py` |
| Is a store's install question still open? (to come back after it) | `app/questions.py` |
| How far a GOG install is, and if Galaxy refused it (Galaxy's log) | `app/goglog.py` |
| Is a Ubisoft game finished or still downloading, and how far | `app/ubisoftpc.py` |
| GOG Galaxy's window out of the way once a game runs, Ubisoft Connect's when you stop playing | `app/aside.py` |
| Window (also how it sleeps out of sight: `_rest`) and tray | `app/window.py`, `app/tray.py` |
| The page | `app/web/`; `gate.webp` is a smaller copy of `brand/art/gate-loading-screen.png`, `loot-radar.webp` one of Loot Radar's own icon |

- Tests: `app\.venv\Scripts\python -m pytest -q tests` (needs `pip install pytest` in that `.venv`). `tests/fake_pc.py` is a made-up PC with every launcher.
- To look at the page: `app\.venv\Scripts\python tests\demo.py` (made-up games, port 5598, starts nothing).
- For a test copy of the real app, set `KURA_HOME` (data folder), `KURA_PORT` and `KURA_DRY_RUN=1` (Launch only writes to the log).
- To try the setup: `build.ps1 -Test` (its own name, place and entry in Windows), always with `KURA_HOME` and `KURA_PORT` set. Never run the real `KURASetup.exe` from Claude's shell.
- Start commands were checked against Playnite's plugins, GOG's and EA's forums. Only those of stores on the owner's PC can really be tried; keep the table in the plan current.

Words: a *copy* is one game at one store; a *game* is one card, with one or more copies. A *reader* is the code that looks at one launcher.
