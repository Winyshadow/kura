# K.U.R.A.

**Keeper of Untold Realms & Adventures**, by solitary_samurai. One library for your games, whichever store they came from.

![The K.U.R.A. library, shown with made-up games](docs/screenshot.jpg)

**This is an early version.** It works, but not everything was tried on a real PC yet: see [What was tried](#what-was-tried).

## What it does

| Part | What you get |
| --- | --- |
| Home | Your last played games with a big picture and **Launch**, then your most played, drops you can earn now and games you nearly finished |
| Library | The games installed from Steam, Epic, GOG, EA, Ubisoft, Xbox, Battle.net, Rockstar and Riot (Amazon too), each with its store. No logins needed. Your whole EA library too, if you use the EA app |
| Not installed | Every Steam game you own, once you link Steam (see below). If you use GOG Galaxy, the other games it knows about too |
| Install | For Steam, Epic, GOG, Xbox, EA, Ubisoft and Amazon. The store's launcher asks where to install, and K.U.R.A. comes back when you've answered. GOG installs in the background, in Galaxy's usual folder, after K.U.R.A. asks if you're sure. Xbox opens at the game, and you press Install there. For EA, K.U.R.A. presses **Get the game** and **Download** in the EA app for you, up to its question where to install it. That takes a few seconds. In another language than English, press Download yourself. A bar shows that it's busy, with a percentage for Steam, GOG, EA and Ubisoft. The button changes to **Launch** when it's done |
| Uninstall | **⋯** on an installed game, or next to **Installed** on its page. K.U.R.A. asks first, then the store or the game's own uninstaller removes it; K.U.R.A. never deletes game files itself. Savegames can go with a game, so check that the store saves them online. For Xbox games it opens Windows' list of apps, where you choose Uninstall |
| Suggested | Games you own but hardly played, closest to what you play most, each with the reason. **✕** takes one out. Needs GOG Galaxy, which knows what kind of game each one is |
| Collections | Your own lists. Press **+ New** above the library; add games with **⋯** on a cover or **+ Collection** on a game's page |
| Hide | Point at a cover, press **⋯** (or right-click), then **Hide from library**. The **Hidden** filter brings them back |
| Played on Xbox | Games you played on Xbox but may not own, such as from Game Pass. They don't count as yours until you press **I own this** |
| Same game twice | A game you have at two stores is one card. It names the store it's installed from; if nothing is installed, Steam goes first. **⋯** on the cover, or the ▾ next to **Launch** on its page, chooses another store |
| Launch | Starts the game through its own launcher |
| A game's page | Click a cover or a name: playtime, last played, achievements and a description |
| DLC | The red **DLC** button on a game's page opens the list: what you have, what's on this PC and, for Steam and GOG, what you don't have. See [DLC](#dlc) |
| News and patch notes | On a game's page, for games you have on Steam |
| Drops and prices | From [Loot Radar](https://github.com/Winyshadow/loot-radar), if it runs on this PC (see below) |
| PlayStation | Through GOG Galaxy. You see your games, playtime and trophies. A PC can't start them or see what's installed on the console, so they're never under **Installed** |
| Find things | Search (or press **Ctrl+F**) looks through everything. Filters on top: installed, favourites, finished, store, kind and more. The list on the left has every game by letter; **Hide list** removes it |
| Covers and wide pictures | Taken from Steam's own files on your PC where possible, else from Steam's or GOG's picture servers |

## Show every game you own

**The easy way, for most stores at once:** install [GOG Galaxy](https://www.gog.com/galaxy) and connect your stores there. K.U.R.A. lists every game Galaxy shows; press **Rescan** after you connect a store. Games that aren't installed get an **Install** button. You need the launcher of the store it's from; if it's missing, K.U.R.A. gives you the link.

**Ubisoft:** GOG Galaxy can't connect to Ubisoft any more, so sign in from K.U.R.A. itself.

1. Open **Settings** and press **Link Ubisoft**. A window with Ubisoft's own page opens.
2. Sign in with your email and password, and leave **Keep me logged** on. The window closes by itself.
3. Your Ubisoft games appear within a few seconds. **Unlink Ubisoft**, under **Details**, deletes the sign-in from this PC.

Ubisoft has no official way for small apps, so this could stop working one day. The rest of K.U.R.A. doesn't need it.

**Only Steam, without GOG Galaxy:**

1. In K.U.R.A., open **Settings** and press **Link Steam**.
2. Click **Steam's key page**. It opens in your browser; sign in to Steam there.
3. If a key is already shown (you made one for Loot Radar, for example), copy it. If not, type `localhost` as the domain name, register, and copy the key you get.
4. Paste it in K.U.R.A. and press **Link**.

Keep the key to yourself, like a password. **Unlink Steam**, under **Details**, deletes it from this PC.

## What was tried

Everything is tested with made-up games. This is what was also done with real ones:

| Store | Launch | Install | Uninstall |
| --- | --- | --- | --- |
| Steam, GOG, EA, Ubisoft | Yes | Yes | Yes |
| Epic | Partly: Epic started, but the one game tried didn't come up | Yes | Yes |
| Xbox | Yes | Opens the game's page, you press Install there | Not yet |
| Amazon | Not yet | Not yet | Not yet |
| Battle.net, Rockstar, Riot | Not yet | No Install button | Not yet |

## Playtime and achievements

- **Playtime** comes from the store. Where the store doesn't say, K.U.R.A. counts it, but only while K.U.R.A. is running (in the tray is enough).
- **Steam achievements** need your Steam key (above). The first time, K.U.R.A. asks about every game you ever played, which takes a few minutes in the background. After that it only asks about games you played since.
- **PlayStation, Xbox, EA and GOG achievements** come from GOG Galaxy. Galaxy has to be opened now and then to stay up to date.
- **Hunt the ones you miss:** on a game's page, press **Show all** under Achievements, then **Hunt**. K.U.R.A. looks for guides on Steam (a few seconds the first time; this needs your Steam key) and shows a tip and a link per achievement. **Pin it** keeps the ones you're working on. For games that aren't on Steam, use the YouTube button.
- **Epic and Ubisoft** achievements aren't available. Games you marked as private on Steam are skipped.

## DLC

On the page of a game with DLC there's a small red **DLC** button. What the list can show depends on the store:

| Store | Which are yours | Which are on this PC | Which others there are |
| --- | --- | --- | --- |
| Steam | Yes | Yes | Yes, with prices |
| GOG | The ones GOG Galaxy lists; it can miss some | Yes | Yes, by name |
| Epic | Yes, with Epic's new launcher | Yes | No |
| EA | Only what the EA app showed in its log | No | No |
| Ubisoft, Xbox, PlayStation and the others | No | No | No |

- **Choose DLC in Steam** opens Steam's own window for that game. Pick **DLC** there and tick what you want. In the other stores you do that in the launcher itself. K.U.R.A. never installs or removes DLC.
- **Click a DLC you don't have** to see it in the shop. For Steam that opens in Steam itself, or in your browser if Steam isn't on this PC. For GOG it opens in your browser.
- **Part of the game** means a DLC has no download of its own: it's already in the game's files.
- DLC that only comes with a subscription, such as EA Play, doesn't count as yours.
- Steam writes its list of what you own now and then, so DLC you just bought can show up a few days late. If more people use Steam on this PC, their DLC can count too.
- The names, prices and "yours" of Steam come from files that Valve doesn't describe. If Steam changes them, the list stays, but K.U.R.A. says that it can't see which are yours.

## With Loot Radar

Nothing to set up: when Loot Radar runs, K.U.R.A. finds it within a minute or so. **Settings**, under **Loot Radar**, says whether it's connected and has a switch to turn it off. The button there, which is also on the welcome page and next to a game's Twitch drops, fits what's needed:

| Loot Radar is | The button | What it does |
| --- | --- | --- |
| Running | **Open Loot Radar** | Brings its window to the front |
| On this PC, but closed | **Start Loot Radar** | Starts it. K.U.R.A. never starts it by itself |
| Not found on this PC | **Get Loot Radar** | Opens its download page in your browser. Nothing is downloaded or installed by itself |

- **Twitch drops** show on the game's page. A red **Drops** label on a cover means you can earn some right now by watching; **Drops now** on Home and above the library shows only those games. Choosing what to earn stays in Loot Radar.
- **Prices** show for games on your deals list in Loot Radar. Games you only have on PlayStation get a **Check PC price** button. Prices with "about" are converted from another currency.
- When Loot Radar is closed, K.U.R.A. shows the last drops and prices it heard for up to a day, until you quit K.U.R.A.

## Install it (Windows 10 or 11)

1. Download **KURASetup.exe** from the [newest release](https://github.com/Winyshadow/kura/releases/latest).
2. Open it. Windows may show a blue screen, **Windows protected your PC**, with "unknown publisher". That's because the setup isn't signed with a paid certificate. Click **More info**, then **Run anyway**.
3. Click through the setup. It's for your Windows user only, so it doesn't ask for an administrator.
4. K.U.R.A. opens in its own window. Later you find it in the Start menu, as **KURA**.

The first time, a welcome page shows which games were found and which platforms you can link. All of that is optional. You find the page again in **Settings**, under **About**.

![The welcome page, shown with made-up games](docs/welcome.jpg)

To skip the gate when K.U.R.A. opens, click or press any key. To turn it off, use **Settings**, under **Look and covers**.

## Stop it

Closing the window leaves K.U.R.A. in the tray, so it opens again at once. The red roof icon is next to the clock (maybe behind the **^**): double-click it to open, right-click it and choose **Quit K.U.R.A.** to stop. Games you started keep running.

## Update it

When there's a new version, **K.U.R.A. ... is out** appears at the top, and a yellow exclamation mark next to **Settings** and **About**. Click the text at the top, then press **Update K.U.R.A.** It downloads the new version, closes, and opens again by itself. Your favourites, settings and sign-ins stay. **Look for updates**, under **About** in Settings, checks right away.

## Remove it

Windows **Settings**, **Apps**, **Installed apps**, **K.U.R.A.**, **Uninstall**. It asks whether to delete what K.U.R.A. saved too. Your games aren't touched.

## Where it keeps your things

In the folder `%LOCALAPPDATA%\KURA`. To open it, press **Windows key + R**, paste that and press Enter, or press **Open the folder** in **Settings**, under **About**. Below, this is called the data folder.

**To a new PC, or as a backup:** quit K.U.R.A. and copy that folder. On the new PC, install K.U.R.A., quit it, and put your copy in the same place. Then link Steam and Ubisoft again in Settings: what's saved for them only works on the PC where you entered it.

Only `user.json` (favourites, collections, pinned achievements, hidden games and settings) and `playtime.json` (time counted by K.U.R.A.) can't be made again. K.U.R.A. keeps a spare of each (`.bak`) and uses it by itself if the first one gets damaged.

## Without the setup: the folder with START.bat

K.U.R.A. also runs straight from its source code. Double-click **START.bat** in that folder. The first time takes a minute or two and needs internet; if Python is missing, press a key and it installs it for you. This copy keeps your things in its own `data` folder. It tells you when there's a new version, but doesn't update itself.

If you install K.U.R.A. later, the installed one closes this copy and takes over its favourites, settings, playtime, covers and sign-ins. The old folder stays as it was, but from then on only the installed one is kept up to date: start that one.

## When something is wrong

| Problem | What to do |
| --- | --- |
| The red roof icon is gone, so you can't quit | Look behind the **^** next to the clock. Not there: press **Windows key + R**, paste `"%LOCALAPPDATA%\Programs\KURA\KURA.exe" --quit` and press Enter. Then start K.U.R.A. again |
| Nothing opens | Start K.U.R.A. again. Still nothing: the last lines of `kura.log` in the data folder say why |
| A game is missing | Press **Rescan**. Still missing: check that its launcher shows it as installed |
| Steam says no games, or your list is private | In Steam: your profile, **Edit Profile**, **Privacy Settings**, set **Game details** to **Public** |
| It stays on "Installing…" | Look at the downloads in the store: it may be paused. If it isn't installing at all, press **⋯** and choose **It isn't installing** |
| Install opens the EA app, but it doesn't ask where to install | Press Download there. It happens after an update of the EA app, or when it isn't in English |
| An EA game is missing | Open the EA app once, look at your library there, then press **Rescan**. Games you bought at Steam or Epic are under that store |
| Ubisoft wants you to sign in again | Settings, **Sign in again**. Leave **Keep me logged** on. Your list stays as it was until then |
| An Xbox game is gone from the library | Look under **Played on Xbox**. If it's yours, open it and press **I own this** |
| Uninstalled, but the button still says Launch | Press **Rescan** |
| Installed, but the button still says Install | Press **Rescan** |
| The Xbox app shows a game you can't install | You own it for the console only. **Hide from library** (under **⋯** on the cover) takes it out of your list |
| "Didn't start" | The message says why, usually that the launcher isn't on this PC |
| A button says "Start it from ..." | K.U.R.A. lists that game but doesn't know its start command yet |
| A game has no cover | Settings, **Look and covers**, **Look up missing covers by name**, asks Steam's shop. It sends the game's name, nothing else |
| A hunt asks for your Steam key | Link Steam in **Settings**. The guides come from Steam, also for PlayStation, Xbox and other games |
| A hunt finds no guides | Not every game has one, and some guides use other names for the achievements. Try the link to all guides on Steam, or **Search YouTube** |
| DLC you own says it isn't yours | Steam's list on this PC can be a few days behind: open Steam, and look again later. At GOG, open GOG Galaxy once |
| No drops or prices | Look in Settings under **Loot Radar**. If it says that Loot Radar is closed, press **Start Loot Radar**. Drops also need its Twitch miner to be running |
| The update didn't work | Nothing is lost. Press **Try again**, or download KURASetup.exe yourself and open it: it updates the K.U.R.A. you have |
| It's all a mess | Quit, delete `library.json`, `library.json.bak` and `covers` in the data folder, and start again. Favourites and collections stay |

## What it reads and sends

K.U.R.A. has no server of its own and collects nothing. There's no account to make. What it saves (your list, favourites, settings, playtime) stays in the data folder on this PC.

**On this PC, it reads:**

| What | Why |
| --- | --- |
| The launchers' own files and Windows' list of installed programs | To find your games and DLC. It never changes them. From GOG Galaxy's list it makes a copy to read |
| Windows' registry: where Loot Radar is | For the **Start Loot Radar** button. K.U.R.A. also writes there where it is itself, so Loot Radar can open it |
| The newest lines of the EA app's and GOG Galaxy's logs | To see which games you have at EA, and how far an install is |
| Which programs are running, and in which folder | To time your games. It doesn't look inside them |
| The launchers' windows, after you press Install, Launch or Uninstall | To see if a store still asks you something, come back when it's done, and put away windows that stay open. In the EA app it also presses **Get the game** and **Download** for the game you chose |

**From the internet, it asks:**

| When | Whom | What is sent |
| --- | --- | --- |
| A cover or wide picture is missing | Steam's and GOG's picture servers | Which picture |
| Once a day, while K.U.R.A. is on screen | GitHub | Only the request for the newest version of K.U.R.A. |
| K.U.R.A. opens | Google Fonts | Only the request for the text font |
| You open the page of a Steam game | Steam's public news, and its shop for the DLC and their prices | The game's number |
| You open the page of a GOG game | GOG's public list, for the DLC | The game's number |
| You open the list of achievements | Steam's and GOG's picture servers | Which pictures |
| You linked Steam: once a day, on **Rescan** and after you played | Steam | Your key and your Steam number, for your games and achievements |
| You open a hunt | Steam | Your key and the game's number, for its public guides and their makers' names. For a game from another store, first its name |
| You have EA games | EA's public catalogue | The numbers of the games and DLC, to learn what they're called |
| You signed in to Ubisoft: once a day and on **Rescan** | Ubisoft | The code to stay signed in, for your list of games. It uses Ubisoft Connect's public app number and K.U.R.A.'s own name |
| The same, every two weeks | GitHub | Only the request for a public list of Ubisoft's game names |
| You press Install on an Xbox game | Microsoft's public store list | The game's number |
| You switched on **I have PC Game Pass**: every three days | Microsoft's public lists | Only the request for what's in Game Pass |
| You switched on **Look up missing covers by name** | Steam's shop | The game's name |
| You press **Search YouTube** or **Search the web** | YouTube or DuckDuckGo, in your browser | The name of the game and the achievement |

Like every website you visit, these companies see your internet address when K.U.R.A. asks them something.

**Your key and sign-in:** your Steam key and the Ubisoft code are saved encrypted, and only work on this PC and for your Windows user. The key only goes to Steam, the code only to Ubisoft. You type your passwords on the stores' own pages, and K.U.R.A. doesn't read them.

**Loot Radar:** K.U.R.A. asks the Loot Radar on this PC for drops and prices, never for its settings or keys. When you press **Check PC price**, Loot Radar looks that game's name up at Steam and GG.deals.

## Licence

K.U.R.A. © 2026 solitary_samurai. All rights reserved. It's free for your own personal use; copying, changing, re-uploading or selling its code or artwork needs written permission. See [LICENSE](LICENSE).

K.U.R.A. has nothing to do with other products called Kura, such as Eclipse Kura.

It's built with open source parts, each under its own licence:

| Part | What for | Licence |
| --- | --- | --- |
| Python | The language it's written in | PSF |
| pywebview, pythonnet, Microsoft WebView2 | The window | BSD, MIT, BSD |
| pystray | The icon next to the clock | LGPL |
| Flask, waitress | What the page talks to | BSD, ZPL |
| requests | Asking the stores | Apache 2.0 |
| Pillow | Covers and pictures | MIT-CMU |
| comtypes | Reading what's on a launcher's window | MIT |

The full list, with every licence text, is in **Open source licences.txt** in the program folder (`%LOCALAPPDATA%\Programs\KURA`).
