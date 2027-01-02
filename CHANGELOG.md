# What's new in K.U.R.A.

## 0.11.0 (2 January 2027)

Settings made over: a menu on the left, and one part at a time.

- **Platforms** comes first, every time you open Settings. Steam, GOG Galaxy, Ubisoft and Xbox each have one line: what it gives you, how many games, how many are installed, and one button. The explanation only opens when you click.
- **Found automatically**, right under it, shows Epic, EA, PlayStation, Battle.net and the others, where there's nothing to link. It replaces the table of stores.
- **When something's wrong**, the line of that platform says what happened, with the button to fix it. The menu shows how many need a look.
- **Loot Radar** has its own part, with its icon, what it shows now, its button and its switch.
- **Look and covers** has the switches for the gate and for missing covers.
- **About** has the version and updates, the welcome page, and a new button: **Open the folder** shows where your favourites, settings and covers are saved.
- **A yellow exclamation mark** next to **Settings** and **About** shows that a new version is out.
- K.U.R.A. now says **Link** and **Unlink** everywhere for your platforms, also on the welcome page.

## 0.10.0 (1 January 2027)

DLC on a game's page: what you have, what's on this PC, and what else there is.

- **DLC** is a small red button on the page of a game that has DLC. Click it to open the list, and again to close it. Games without DLC don't get the button; under **Details** it then says "None", or that the store doesn't say.
- **Yours come first**, and of those the ones you still have to install. "Part of the game" means that a DLC has no download of its own: it's already in the game's files.
- **The ones you don't have** are there too for Steam, with the price and any discount, and for GOG by name. Click one to see it in the shop: Steam's open in Steam itself, GOG's in your browser.
- **Choose DLC in Steam** opens Steam's own window for that game, where you tick what you want. K.U.R.A. never installs or removes DLC itself.
- **Epic and EA** only say which DLC you have, not which others there are, and EA doesn't say what's installed. Ubisoft, Xbox, PlayStation and the other stores don't say anything K.U.R.A. can use yet.
- **The red roof icon** next to the clock comes back by itself within half a minute if Windows loses it. Without it you couldn't quit K.U.R.A.

## 0.9.0 (1 January 2027)

The first version other people can install. Installing from K.U.R.A., and the right games for each store.

- **A welcome for new people:** the very first start shows what was found on the PC and which stores you can connect. Everything there is optional. You find it again under **About** in Settings.
- **Home** shows your most played games right under your last played ones, then the drops you can earn now, and the games you nearly finished at the bottom.
- **Loot Radar:** one button in Settings, on the welcome page and next to a game's Twitch drops. It opens Loot Radar when it runs, starts it when it's closed, and shows where to get it when it isn't on your PC.
- **A real setup:** `KURASetup.exe` installs K.U.R.A. like any other program, with a place in the Start menu, for your Windows user only. Python isn't needed. If you used the folder with START.bat, the installed K.U.R.A. copies your favourites, settings, playtime, covers and sign-ins the first time; the old folder stays as it was.
- **Updates:** K.U.R.A. says when a new version is out, and updates itself when you press the button.
- **Uninstalling K.U.R.A.** asks before it deletes what you saved.
- **Coming back:** when you've answered a store's install question, also with Cancel, K.U.R.A. minimises that store's window and comes back to the front. If you're looking at something else by then, it stays out of your way. Ubisoft's "Download completed" and "successfully uninstalled" windows close by themselves, and its big window goes to the taskbar when you stop playing.
- **Progress:** a bar on the cover and on the game's page. With a percentage for Steam, GOG, EA and Ubisoft; the other stores don't say how far they are, so there the bar just moves. **Launch** appears within a few seconds of the store being done, and K.U.R.A. tells you.
- **GOG:** Install happens without leaving K.U.R.A. GOG Galaxy starts at once and asks nothing, so K.U.R.A. asks if you're sure first. If Galaxy can't install a game, K.U.R.A. says so. Gifts ("... - Amazon Prime") and bundles that Galaxy itself hides are gone from your library; the games in them stay. When you start a game, Galaxy's window is minimised as soon as the game's own window is there.
- **EA:** your real list, taken from the EA app on your PC, without a sign-in. Free weekends, betas and closed games are gone, and so are games that only GOG Galaxy's old list had. **Install** goes to the right game in the EA app and presses its **Download** button, up to EA's question where to install it. The card says **Installing…** only when the EA app really is.
- **Ubisoft:** sign in once in **Settings**, on Ubisoft's own page. Then K.U.R.A. shows your real list of Ubisoft games, and Install opens the right one in Ubisoft Connect. **Launch** waits until the download is really done.
- **Xbox:** games you only played, maybe with Game Pass, have their own filter, **Played on Xbox**, and don't count as yours any more. **I own this** puts one back. If you have PC Game Pass, switch that on in **Settings**.
- **Uninstall:** in the **⋯** menu of an installed game, and next to **Installed** on its page. K.U.R.A. asks first; then the store or the game's own uninstaller removes it, and the button changes to **Install** by itself. GOG games go without more windows to click through. For Xbox games, Windows' list of apps opens.
- **Lighter:** in the tray K.U.R.A.'s window goes to sleep, and minimised it gives memory back, so more is left for your game. It opens again at the same spot. It also keeps far fewer copies of covers on your disk.
- If a store shows **Installing…** but you changed your mind there, press **⋯** and choose **It isn't installing**.

## 0.8.0 (31 December 2026)

The achievement hunt: guides for the achievements you don't have yet.

- **Hunt** is a new button in a game's full achievements list (**Show all**). It opens a page with only the ones you miss, easiest first.
- **Tips from Steam's guides.** K.U.R.A. looks up the best rated achievement guides for that game and shows, per achievement, the first lines of what the guide says. **Read it in the guide** opens the guide at the right place.
- **Watch the video** is there when the guide has a video for that achievement. **Search YouTube** opens a search for exactly that achievement in your browser. If no guide explains it, there's also a normal web search.
- **Pin it** keeps the ones you're working on in a short list.
- **PlayStation, Xbox and other stores:** K.U.R.A. uses the Steam guides if the same game is on Steam. Otherwise you still have YouTube.
- The tips need your free Steam key, the same one that shows your Steam games. Without it you still get the list, the pins and the searches.
- K.U.R.A. asks Steam only when you open a hunt, which takes a few seconds. Guides stay on your PC for a month; **Look for guides again** fetches them sooner.

## 0.7.0 (30 December 2026)

A new look, a Home page, suggestions and your own collections.

- **Home** opens first: your last played games over a big picture, with **Launch** right there. Below it are games with Twitch drops now, games you nearly finished, and your most played. **See all** opens the library with that filter on.
- **The library** has a calm list of names beside the covers: what's installed, what's suggested, your collections, and every other game by letter. Click a letter to jump there. **Hide list** gives the covers more room.
- **Filters are at the top:** installed, drops, suggested, favourites, finished, your collections, plus store, kind of game and cover size. Search always looks through all your games.
- **Suggested** shows games you own but hardly played, closest to what you play most, and says why. **✕** (Not interested) takes one out. It's worked out on your PC from GOG Galaxy's list of kinds; nothing about what you play is sent anywhere.
- **Collections:** press **+ New** and give it a name. Add games with **+ Collection** on a game's page, or with **⋯** on a cover. Deleting a collection never deletes the games.
- **A game's page** has its own wide picture and logo. The news and description come first; achievements are a small box beside them, with the whole list behind **Show all**.
- **Launch and Install** show when you point at a cover. The star, hiding a game and choosing another store are under **⋯** (or right-click the cover).
- **Not installed** is no longer a separate button. Installed games have a red dot.
- **Fixed:** a game that a store lists twice under the same name, such as The Outer Worlds: Spacer's Choice Edition on GOG, is one card now.

## 0.6.0 (30 December 2026)

Clearer stores and filters, and no more getting lost in a long list.

- **One store on a card:** the one the game is installed from. Your other copies are on the game's page and in the small ▾ menu.
- **Installed really means installed.** The store buttons only count games installed from that store, so a game you play on Steam no longer shows up under Xbox. Stores with nothing to show are left out.
- **PlayStation games** are only under **All**, because a PC can't see what's installed on your console.
- **Steam comes first** when you have a game at more than one store. If it's only installed from another store, that one stays first, so Launch keeps working.
- **Search, sorting and the filters stay in view** while you scroll. You can search from any page.
- **↑ Top** takes you back to the start of the list. Choosing another filter does that too.
- **Settings** now shows per store how many games you have and how many are installed.

## 0.5.0 (30 December 2026)

Twitch drops, prices and patch notes with your games.

- **Twitch drops**, if Loot Radar runs on this PC. A game's page shows the rewards, when they end, how many you claimed, and whether you still have to link your game account.
- **A Drops label** on the cover, and a **Drops now** button above the library, for games with drops you can earn right now by watching. Drops you have to pay for (by subscribing) are only on the game's page.
- **Prices.** A game that's also on your deals list in Loot Radar shows its Steam price, and a cheaper official store if there is one. For a game you only have on PlayStation, **Check PC price** looks it up.
- **News and patch notes** for your Steam games, straight from the makers' posts on Steam. The **Patch notes** button leaves out the rest. These don't need Loot Radar.
- **Settings** has a switch for the Loot Radar link. Without Loot Radar everything else works as before.

## 0.4.0 (30 December 2026)

Install buttons for your other stores.

- **Install** now also works for Epic, GOG, Xbox, EA, Ubisoft and Amazon. K.U.R.A. never installs by itself. Epic, EA, Ubisoft and Amazon open their own install window; GOG Galaxy and the Xbox app open at the game, and you press Install there.
- **The button changes to Launch** by itself when the install is done, for these stores too. For Epic it also shows "Installing…" meanwhile.
- **A launcher is missing?** K.U.R.A. says which one and gives you a link to its maker's download page.
- **A game you have at two stores** is offered from the store whose launcher is on this PC. The small ▾ next to the button still lets you choose.
- **Show in GOG Galaxy** is in that ▾ menu for games Galaxy knows.
- Some newer Ubisoft games still say "Open in GOG Galaxy": Ubisoft Connect has no known link to install those.

## 0.3.0 (30 December 2026)

Every game has its own page, with your playtime and achievements.

- **Click a cover or a name** to open the game's page: how long you played, when you last played, your achievements and what the game is about. If you have it at more than one store, a small table compares your copies.
- **Achievements**, with picture, date and how many players have each one. Hidden ones stay hidden until you click them. Steam's come from Steam with your key; PlayStation, Xbox and EA come from GOG Galaxy. They're kept on this PC, so they're there without internet too.
- **Playtime from your stores.** For games where the store doesn't say, K.U.R.A. times you itself while it runs (the tray is enough), however you start the game.
- **PlayStation games** are in your library, through GOG Galaxy. One game is one card, although PlayStation lists it for every region. They say "On PlayStation", because a PC can't start them.
- **Epic's new launcher** is supported: it keeps its games in a different place than the old one.
- Sort by **Most played**, and a **Playing now** label on a game that's running.
- Better at seeing that two copies are the same game, such as "RAGE 2" and "RAGE 2 (PC)" from Xbox.

## 0.2.0 (30 December 2026)

Every Steam game you own, not just the installed ones.

- **Your whole Steam library.** Connect Steam once in Settings with your free Steam key. K.U.R.A. looks again once a day, or when you press Rescan.
- **Install button.** Steam opens its own install window. The button shows "Installing…" and changes to Launch by itself when Steam is done.
- **All, Installed or Not installed:** three buttons above your games, instead of the "Installed only" box.
- **Hide what isn't a game**, or what you don't want to see: press ▾ next to Launch. Hidden games have their own button at the end of the row, and you can always bring them back.
- Your Steam key is saved encrypted, only on this PC. Disconnect deletes it.
- Fixed: two different games could end up on one card when one name was the end of the other ("The Walking Dead" and "Bridge Constructor: The Walking Dead").
- Games that Steam is still downloading are now shown, marked "Installing".

## 0.1.0 (29 December 2026)

The first version: your games in one library.

- Lists installed games from Steam, Epic, GOG, EA, Ubisoft, Xbox, Battle.net, Rockstar, Riot and Amazon, each with its store.
- Games GOG Galaxy knows about but that aren't on this PC are marked "Not installed".
- The same game at two stores is one card, and you choose where to launch it from.
- Launch starts a game through its own launcher.
- Search, a button per store, favourites, recently played, and sorting by name or last played.
- Covers, with a clean placeholder for games without one.
- Its own window, a tray icon, and the gate opening (skip it with a click, or turn it off in Settings).
- Opens with your saved game list straight away and looks for changes in the background.
