"use strict";
// The page. The server puts the saved game list in BOOT, so the games are here from the first moment;
// after that it asks /api/status every few seconds and fetches the list again when it changed.

const $ = (sel, root = document) => root.querySelector(sel);
const BUSY_MS = 5000;
let lib = BOOT.library, settings = BOOT.settings;
let hidden = false;                 // is the window hidden in the tray?
let installs = lib.installs;        // copy id -> how far its install is
const starting = new Set();         // copies whose Launch button was just pressed
const FRESH = { list: "all", store: "", kind: "", sort: "name", search: "" };
const view = { ...FRESH, sort: localStorage.sort || "name" };  // what the library shows; only the order is kept for next time

// ---------------------------------------------------------------- small helpers
function el(tag, props = {}, ...kids) {  // names come from the launchers' files, so always as text, never as HTML
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in e ? e[k] = v : e.setAttribute(k, v);
  e.append(...kids.filter(k => k != null));
  return e;
}
const plain = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f'’`]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const storeName = id => lib.stores[id] || id;

function ago(ts) {
  const days = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(ts * 1000).setHours(0, 0, 0, 0)) / 864e5);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 14) return `${days} days ago`;
  if (days < 60) return `${Math.round(days / 7)} weeks ago`;
  if (days < 365) return `${Math.round(days / 30)} months ago`;
  return new Date(ts * 1000).toLocaleDateString(undefined, { month: "short", year: "numeric" });
}

async function ask(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || "K.U.R.A. didn't answer. Close it from the tray and open it again."), { get: data.get });
  return data;
}

let toastTimer;
function toast(text, { problem = "", undo = null, get = "", ms = 4000 } = {}) {
  const t = $("#toast");
  t.replaceChildren(...[problem && el("b", { className: "bad" }, problem), text,
    undo && el("button", { type: "button", onclick: () => { t.hidden = true; undo(); } }, "Undo"),
    get && el("a", { className: "link", href: get, target: "_blank", rel: "noopener" }, "Get it")].filter(Boolean));
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.hidden = true, get ? 15000 : problem ? 9000 : undo ? 7000 : ms);
}

// ---------------------------------------------------------------- one game
function cover(g) {
  const box = el("div", { className: "cover" });
  const placeholder = () => el("div", { className: "ph" }, el("span", {}, g.name), el("img", { src: "/brand/symbol.svg", alt: "" }));
  if (g.cover) {
    const img = el("img", { src: g.cover, alt: "", loading: "lazy", decoding: "async", draggable: false });
    img.onerror = () => img.replaceWith(placeholder());
    box.append(img);
  } else box.append(placeholder());
  return box;
}

// The wide picture behind a game. Until it's there, or if there is none, the cover does it, blurred.
const pictures = new Map();  // address -> true (it's there) or false (there is none), so it's only asked for once
function backdrop(g) {
  const box = el("div", { className: "backdrop soft" }), src = `/art/wide?id=${encodeURIComponent(g.id)}`;
  const show = () => { box.classList.remove("soft"); box.style.backgroundImage = `url("${src}")`; };
  if (g.cover) box.style.backgroundImage = `url("${g.cover}")`;
  if (pictures.get(src)) show();
  else if (pictures.get(src) !== false) {
    const img = new Image();
    img.onload = () => { pictures.set(src, true); show(); };
    img.onerror = () => pictures.set(src, false);
    img.src = src;
  }
  return box;
}
function nameplate(g, tag) {  // the game's own logo, else its name in letters
  const src = `/art/logo?id=${encodeURIComponent(g.id)}`, h = el(tag, { className: "nameplate" });
  const letters = () => h.replaceChildren(g.name);
  if (pictures.get(src) === false) letters();
  else {
    const img = el("img", { src, alt: g.name, draggable: false });
    img.onload = () => pictures.set(src, true);
    img.onerror = () => { pictures.set(src, false); letters(); };
    h.append(img);
  }
  return h;
}

// What the button does for this copy: launch, install, installing (the store is at it), galaxy (show it there),
// look (an Xbox game you played, which may not be yours: see it in the Xbox app) or nothing
const action = c => c.maybe ? c.can_install && "look" : c.console ? "console" : c.installed ? c.can_launch && "launch" : c.installing ? "installing" : c.can_install ? "install" : c.can_launch && "galaxy";

// How far an install is. Only the words and the bar change, so nothing jumps while it runs.
function installing(id) {
  const now = installs[id] || {}, known = now.pct != null;
  return { text: now.paused ? `Paused in ${storeName(id.split(":")[0])}` : known ? `Installing… ${now.pct}%` : "Installing…", known, pct: now.pct || 0 };
}
function installBar(c) {
  const b = el("div", { className: "bar install" }, el("i"));
  b.dataset.bar = c.id;
  return moveBar(b);
}
function moveBar(b) {
  const now = installing(b.dataset.bar);
  b.classList.toggle("unknown", !now.known);
  b.firstChild.style.width = now.known ? now.pct + "%" : "";
  return b;
}
function moveBars() {
  for (const b of document.querySelectorAll("[data-bar]")) moveBar(b);
  for (const b of document.querySelectorAll("[data-installing]")) b.textContent = installing(b.dataset.installing).text;
}

const pageOf = g => "#/game/" + encodeURIComponent(g.id);
function played(minutes) {
  if (minutes < 1) return "";
  if (minutes < 60) return `${minutes} min`;
  const h = minutes / 60;
  return `${h < 10 ? h.toFixed(1).replace(".0", "") : Math.round(h).toLocaleString()} h`;
}
const day = ts => new Date(ts * 1000).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
// Achievements of the copy you got furthest with: [earned, all], or undefined
const earned = g => g.copies.map(c => c.achieved).filter(a => a && a[1]).sort((a, b) => b[0] / b[1] - a[0] / a[1])[0];

function mainButton(g, className) {
  const c = g.copies[0], busy = starting.has(c.id), does = action(c);
  const label = g.playing ? "Playing now" : busy && does !== "installing" ? (does === "install" || does === "look" ? `Opening ${storeName(c.store)}…` : "Starting…")
    : { launch: "Launch", install: "Install", installing: installing(c.id).text, look: "See it in the Xbox app", galaxy: "Open in GOG Galaxy", console: "On PlayStation" }[does] || `Start it from ${storeName(c.store)}`;
  const b = el("button", { type: "button", className, disabled: busy || !does || does === "installing" || does === "console" || g.playing, onclick: () => go(c) }, label);
  if (does === "installing" && !g.playing) b.dataset.installing = c.id;
  else b.setAttribute("aria-label", `${label}: ${g.name}`);
  return b;
}
function moreButton(g, className, sign) {
  const what = g.copies.length > 1 ? "Choose the store, and more" : "More";
  const b = el("button", { type: "button", className, title: what }, sign);
  b.setAttribute("aria-label", `${what}: ${g.name}`);
  b.setAttribute("aria-haspopup", "menu");
  b.onclick = ev => { ev.stopPropagation(); openMenu(b, g); };
  return b;
}

// A card names the store it's installed from, else the one Install would use (Steam if it can choose).
// The other stores are on the game's page; here only when you're looking at one of them.
const storesOf = copies => [...new Set(copies.map(c => storeName(c.store)))];
function where(g) {
  const here = g.copies.filter(c => c.installed), main = storesOf(here.length ? here : g.copies.slice(0, 1));
  if (g.maybe) return "Played on Xbox";
  if (g.copies[0].pass) return "Xbox · Game Pass";
  const looking = shows("library") && g.copies.some(c => c.store === view.store && !c.maybe) && storeName(view.store);
  return main.join(" · ") + (looking && !main.includes(looking) ? ` · also on ${looking}` : "");
}

function gameCard(g, sub, bare) {  // bare: on Home, without the Drops label
  const open = el("a", { href: pageOf(g), className: "open", tabIndex: -1, draggable: false }, cover(g));
  open.setAttribute("aria-hidden", "true");  // the name below is the same link
  const box = el("div", { className: "art" }, open);
  if (g.drops && !bare) box.append(el("span", { className: "tag", title: "Twitch drops you can earn now" }, "Drops"));
  box.append(mainButton(g, "quick"));
  if (action(g.copies[0]) === "installing") box.append(installBar(g.copies[0]));
  const line = sub || (g.playing ? "Playing now" : g.copies[0].installing ? `${where(g)} · installing` : g.installed ? `${where(g)} · installed` : where(g));
  const card = el("article", { className: "game" }, box, el("div", { className: "corner" },
      g.suggested && !bare && view.list === "sug" ? el("button", { type: "button", title: "Not interested", onclick: () => dismiss(g, true) }, "✕") : null, moreButton(g, "", "⋯")),
    el("a", { className: "name", title: g.name, href: pageOf(g) }, g.name),
    el("div", { className: "where" + (!sub && (g.installed || g.playing) ? " here" : ""), title: g.copies.length > 1 ? `You have it on ${storesOf(g.copies.filter(c => !c.maybe)).join(", ")}` : "" }, line));
  card.oncontextmenu = ev => { ev.preventDefault(); openMenu($(".corner [aria-haspopup]", card), g, ev); };
  return card;
}

// ---------------------------------------------------------------- drawing: only cards that changed are made again
function fill(box, games, sub = () => "", bare = false) {
  const old = box._cards || new Map(), now = new Map();
  games.forEach((g, i) => {
    const sig = JSON.stringify([g, where(g), sub(g), view.list === "sug", starting.has(g.copies[0].id), new Date().toDateString()]);
    let card = old.get(g.id);
    if (!card || card.sig !== sig) {
      const fresh = { sig, el: gameCard(g, sub(g), bare) };
      if (card) card.el.replaceWith(fresh.el);
      card = fresh;
    }
    now.set(g.id, card);
    if (box.children[i] !== card.el) box.insertBefore(card.el, box.children[i] || null);
  });
  while (box.children.length > games.length) box.lastChild.remove();
  box._cards = now;
}
let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(draw, 150); });

const shows = id => $("#" + id).classList.contains("on");
const visible = () => lib.games.filter(g => !g.hidden && !g.maybe);
const byRecent = (a, b) => b.last_played - a.last_played, byMost = (a, b) => b.minutes - a.minutes;
const togo = g => { const a = earned(g); return a && a[0] && a[0] < a[1] ? a[0] / a[1] : 0; };
const byNearly = (a, b) => togo(b) - togo(a);

function draw() {
  drawStatus(); drawSettings();
  if (shows("start")) drawStart();
  if (shows("home")) drawHome();
  if (shows("library")) drawLibrary();
  if (!$("#rooms").hidden) drawSide();
  drawGame(); drawHunt();
}

// ---------------------------------------------------------------- the welcome page: what was found, and what else you can link
let startSig = "";
const steamViaGalaxy = () => !!lib.galaxy && !lib.steam.connected && lib.games.some(g => g.copies.some(c => c.store === "steam" && c.can_install && !c.installing));
function drawStart() {
  const busy = lib.scanning || !lib.scanned_at, games = visible().filter(g => g.installed);
  const copies = lib.games.flatMap(g => g.copies), of = (s, test) => copies.filter(c => c.store === s && test(c)).length;
  const sig = JSON.stringify([busy, games.length, copies.length, lib.steam, lib.ubisoft, lib.here, lib.galaxy, lib.radar, lib.scanned_at]);
  if (sig === startSig) return;
  startSig = sig;
  const here = Object.keys(lib.stores).map(s => [s, of(s, c => c.installed)]).filter(([, n]) => n);
  $("#found").replaceChildren(...games.length ? [el("b", {}, games.length === 1 ? "1 game is installed" : `${games.length} games are installed`), ...here.map(([s, n]) => el("span", {}, `${storeName(s)} `, el("i", {}, String(n))))]
    : [el("b", {}, busy ? "Looking for your games…" : "No installed games found"), busy ? "" : el("small", {}, "That's fine. Link a platform below and install one from K.U.R.A., or install it with its launcher and press Rescan.")]);

  const step = (name, done, text, ...acts) => el("div", { className: "step" + (done ? " done" : "") }, el("div", {}, el("b", {}, name), el("small", {}, text)), done ? el("em", {}, name === "Loot Radar" ? "Connected" : name === "EA" ? "Found" : "Linked") : null, ...acts);
  const again = () => el("button", { type: "button", disabled: lib.scanning, onclick: () => $("#rescan").click() }, "Rescan");
  const n = howMany;
  const s = lib.steam, u = lib.ubisoft, r = lib.radar, viaGalaxy = steamViaGalaxy(), ea = of("ea", () => true);
  $("#connect").replaceChildren(...[
    s.connected ? step("Steam", true, `${n(s.owned, "game")}, as ${s.name}.`)
      : step("Steam", false, viaGalaxy ? "GOG Galaxy already lists your Steam games. With a free key from Steam you also get your achievements, and tips for the ones you miss."
        : "Every Steam game you own, and your achievements. It takes about two minutes: Steam gives you a free key to paste here.", el("button", { type: "button", onclick: () => toSettings("platforms", "steam") }, "Link Steam")),
    lib.galaxy ? step("GOG Galaxy", true, `It shows ${n(lib.galaxy, "game")}, from every store you connected there.`)
      : lib.here.includes("gog") ? step("GOG Galaxy", false, "It's on this PC, but doesn't show any games yet. Connect your stores in its Settings, under Integrations. Then press Rescan here.", again())
      : step("GOG Galaxy", false, "GOG's free app can list your games from GOG, Epic, Xbox, PlayStation and more. Connect those stores there, and K.U.R.A. shows them too.", outside("https://www.gog.com/galaxy", "Get GOG Galaxy", "ghost")),
    u.connected ? step("Ubisoft", true, `${n(u.owned, "game")}, as ${u.name}.`)
      : lib.here.includes("ubisoft") ? step("Ubisoft", false, u.error || "Sign in once, on Ubisoft's own page. K.U.R.A. doesn't read your password.", el("button", { type: "button", disabled: u.waiting, onclick: signInToUbisoft }, u.waiting ? "Waiting for you to sign in…" : "Link Ubisoft")) : null,
    !lib.here.includes("ea") ? null : ea ? step("EA", true, `${n(ea, "game")}, from the EA app.`)
      : step("EA", false, "Open the EA app once and look at your library there. Then press Rescan here.", again()),
    !r.on || !r.state ? null : r.state === "on" ? step("Loot Radar", true, "Its Twitch drops and prices show with your games.")
      : step("Loot Radar", false, "By the same maker: free games, deals and Twitch drops. When it runs on this PC, K.U.R.A. shows its drops and prices with your games.", radarButton()),
  ].filter(Boolean));
}

// ---------------------------------------------------------------- Home
const home = { id: "", sig: "" };
function drawHome() {
  const games = visible(), stage = $("#home .stage"), shelves = $("#shelves");
  const recent = games.filter(g => g.installed && g.last_played).sort(byRecent).slice(0, 5);
  if (!recent.length) recent.push(...games.filter(g => !g.console && g.last_played).sort(byRecent).slice(0, 5));
  if (!recent.length) recent.push(...games.filter(g => g.installed).slice(0, 5));
  const g = recent.find(g => g.id === home.id) || recent[0];
  stage.hidden = !g; $("#welcome").hidden = !!g;
  if (!g) emptyWords($("#welcome"));
  else {
    const sig = JSON.stringify([g, recent.map(g => [g.id, g.cover, g.last_played]), starting.has(g.copies[0].id), new Date().toDateString()]);
    if (home.sig !== sig) {
      home.sig = sig;
      const fact = (name, value) => value ? el("div", {}, el("small", {}, name), el("b", {}, value)) : null;
      const focused = [...$(".next", stage)?.children || []].indexOf(document.activeElement);
      const next = el("div", { className: "next", role: "group" }, ...recent.map(o => {
        const b = el("button", { type: "button", title: o.name, className: o === g ? "on" : "", onclick: () => { home.id = o.id; drawHome(); } }, cover(o));
        b.setAttribute("aria-label", o.name); b.setAttribute("aria-pressed", o === g);
        return b;
      }));
      next.setAttribute("aria-label", "Last played");
      stage.replaceChildren(backdrop(g), el("div", { className: "say" }, nameplate(g, "h2"),
        el("div", { className: "facts" }, fact("Last played", g.playing ? "Now" : g.last_played ? ago(g.last_played) : "Not yet"), fact("Played", played(g.minutes)), fact("From", where(g))),
        el("div", { className: "acts" }, mainButton(g, "strong"), el("a", { className: "ghost", href: pageOf(g) }, "Open its page"))), next);
      if (focused >= 0) next.children[focused]?.focus();
    }
  }
  const fits = Math.max(2, Math.floor((shelves.clientWidth - 2 * parseFloat(getComputedStyle(shelves).paddingLeft) + 16) / (150 + 16)));  // whole covers only
  const row = (id, title, note, list, sub, all) => {
    let s = $(`[data-shelf=${id}]`);
    if (!s) shelves.append(s = el("section", { "data-shelf": id }, el("div", { className: "part-head" }, el("h2", {}, title), el("small", {}), el("a", { className: "link", href: "#/library" }, "See all")), el("div", { className: "shelf" })));
    s.hidden = !list.length;
    $("small", s).textContent = note;
    $(".link", s).onclick = () => setView({ ...FRESH, ...all });
    $(".shelf", s).style.setProperty("--n", fits);
    fill($(".shelf", s), list.slice(0, fits), sub, true);
  };
  row("most", "Your most played", "", games.filter(g => g.minutes >= 60).sort(byMost), g => played(g.minutes), { sort: "most" });
  const drops = games.filter(g => g.drops);
  row("drops", "Drops now", `${drops.length} ${drops.length === 1 ? "game" : "games"} you can earn something in by watching Twitch`, drops, where, { list: "drops" });
  row("near", "Nearly finished", "Only a few achievements to go", games.filter(g => togo(g) > .5).sort(byNearly), g => { const [n, all] = earned(g); return `${all - n} to go`; }, { sort: "near" });
}

function emptyWords(box) {
  const [title, text] = lib.scanning || !lib.scanned_at ? ["Opening the storehouse…", "Looking for your games. The first time takes a few seconds."]
    : ["No games found on this PC", "Install a game with Steam or another launcher, then press Rescan. Or link a platform, to see what you own and install it from here."];
  box.replaceChildren(el("b", {}, title), text, ...(lib.scanning || !lib.scanned_at ? [] : [el("a", { className: "button", href: "#/start" }, "Link a platform")]));
}

// ---------------------------------------------------------------- the library: filters on top, covers with their names
const gotAll = g => { const a = earned(g); return a && a[0] === a[1]; };
function lists() {  // [id, name, which games, only when there are any]
  return [["all", "All games", () => true], ["in", "Installed", g => g.installed], ["drops", "Drops now", g => g.drops, true], ["sug", "Suggested", g => g.suggested, true],
    ["fav", "Favourites", g => g.favourite], null, ["done", "Finished", gotAll, true], ...lib.collections.map(c => [c.id, c.name, g => g.in.includes(c.id)])];
}
// Under Installed only copies that are installed count for a store
const inStore = (g, s) => g.copies.some(c => c.store === s && (!c.maybe || view.list === "played") && (view.list !== "in" || c.installed));

function drawLibrary() {
  const games = visible(), hiddenOnes = lib.games.filter(g => g.hidden), playedOnly = lib.games.filter(g => g.maybe && !g.hidden), all = lists();
  if (playedOnly.length) all.push(["played", "Played on Xbox", () => true]);
  if (hiddenOnes.length) all.push(["hidden", "Hidden", () => true]);
  const has = l => (l[0] === "hidden" ? hiddenOnes : l[0] === "played" ? playedOnly : games).filter(l[2]);
  let list = all.find(l => l && l[0] === view.list);
  if (!list || (list[3] && !has(list).length && !lib.scanning && !(list[0] === "drops" && lib.radar.state === ""))) { view.list = "all"; list = all[0]; }

  const button = l => {
    const b = el("button", { type: "button", className: l === list ? "on" : "", onclick: () => setView({ list: l[0] }) }, l[1], el("span", {}, has(l).length.toLocaleString()));
    b.setAttribute("aria-pressed", l === list);
    return b;
  };
  $("#lists").replaceChildren(...all.filter(l => !l || !l[3] || l === list || has(l).length).map(l => l ? button(l) : el("i")),
    el("button", { type: "button", className: "new", title: "Make your own collection", onclick: () => nameCollection() }, "+ New"));

  const pool = has(list), count = (key, of) => { const n = {}; for (const g of pool) for (const k of new Set(of(g))) n[k] = (n[k] || 0) + 1; if (view[key] && !n[view[key]]) n[view[key]] = 0; return n; };
  const options = n => Object.keys(n).sort((a, b) => a.localeCompare(b)).map(k => el("option", { value: k }, `${k} (${n[k].toLocaleString()})`));
  const stores = count("store", g => g.copies.map(c => c.store).filter(s => inStore(g, s)));
  $("#store").replaceChildren(el("option", { value: "" }, "Any store"), ...Object.keys(lib.stores).filter(s => s in stores).map(s => el("option", { value: s }, `${storeName(s)} (${stores[s].toLocaleString()})`)));
  const kinds = count("kind", g => [...g.kinds, ...g.themes]), themes = new Set(lib.games.flatMap(g => g.themes)), genres = new Set(lib.games.flatMap(g => g.kinds));
  const some = set => options(Object.fromEntries(Object.entries(kinds).filter(([k]) => set(k))));
  $("#kind").replaceChildren(el("option", { value: "" }, "Any kind"), ...some(k => genres.has(k)), el("optgroup", { label: "Themes" }, ...some(k => themes.has(k) && !genres.has(k))));
  $("#kind").hidden = !genres.size && !view.kind;
  $("#sort option").textContent = view.list === "sug" ? "Best match first" : "By name";
  for (const key of ["store", "kind", "sort"]) { $("#" + key).value = view[key]; $("#" + key).classList.toggle("set", key !== "sort" && !!view[key]); }
  const mine = lib.collections.find(c => c.id === view.list);
  $("#edit").hidden = !mine; $("#edit").onclick = () => nameCollection(mine);
  $("#clear").hidden = view.list === "all" && !view.store && !view.kind && !view.search;

  const words = plain(view.search).split(" ").filter(Boolean);
  const shown = pool.filter(g => (!view.store || inStore(g, view.store)) && (!view.kind || g.kinds.includes(view.kind) || g.themes.includes(view.kind))
    && words.every(w => plain([g.name, ...g.copies.map(c => c.name)].join(" ")).includes(w)));
  if (view.sort === "name" && view.list === "sug") shown.sort((a, b) => a.suggested.rank - b.suggested.rank);  // else already by name
  if (view.sort === "recent") shown.sort(byRecent);
  if (view.sort === "most") shown.sort(byMost);
  if (view.sort === "near") shown.sort(byNearly);
  const sub = view.list === "sug" ? g => g.suggested.why : view.sort === "most" ? g => played(g.minutes) : view.sort === "recent" ? g => g.last_played && !g.playing ? ago(g.last_played) : ""
    : view.sort === "near" ? g => togo(g) ? `${earned(g)[1] - earned(g)[0]} to go` : "" : undefined;
  fill($("#grid"), shown, sub);
  $("#hint").hidden = view.list !== "played" && (view.list !== "sug" || !lib.likes.length);
  $("#hint").textContent = view.list === "played" ? "Games you played on Xbox, maybe with Game Pass. K.U.R.A. can't see which ones are yours, so they don't count as your games. If you own one, choose I own this." + (settings.game_pass ? "" : " If you have PC Game Pass now, switch it on in Settings.") : `Games you own but hardly played, closest to what you play most: ${lib.likes.join(", ")}.`;

  const empty = $("#empty");
  empty.hidden = shown.length > 0;
  if (shown.length) return;
  if (!lib.games.length) return emptyWords(empty);
  const [title, text] = words.length ? [`Nothing called "${view.search.trim()}"`, "Check the spelling."]
    : view.store || view.kind ? ["Nothing here", "Clear the filters above to see the rest."]
    : view.list === "fav" ? ["No favourites yet", "Click ⋯ on a cover, or the star on a game's page."]
    : mine ? ["Nothing in this collection yet", "Click ⋯ on a cover, then Collections. Or use + Collection on a game's page."]
    : ["Nothing here", ""];
  empty.replaceChildren(el("b", {}, title), text);
}

function setView(change) {
  Object.assign(view, change);
  localStorage.sort = view.sort;
  $("#search").value = view.search;
  scrolls.library = 0; side.letter = "";
  draw();
  if (shows("library")) scrollTo(0, 0);  // another list: start at its beginning
}

// ---------------------------------------------------------------- the list beside it: names only, and one letter at a time
const side = { letter: "", sig: "", shut: JSON.parse(localStorage.shut || '{"sug":1}'), away: localStorage.away === "1" };
const letterOf = g => { const c = g.sort.normalize("NFD")[0]?.toUpperCase() || ""; return /[A-Z]/.test(c) ? c : "#"; };
function drawSide() {
  $("#rooms").classList.toggle("wide", side.away);
  $("#hide-side").textContent = side.away ? "☰ Show list" : "☰ Hide list";
  $("#hide-side").setAttribute("aria-expanded", !side.away);
  if (side.away) return;
  const games = visible(), current = page.id && (lib.games.find(g => g.id === page.id) || lib.games.find(g => g.copies.some(c => c.id === page.id)))?.id;
  const groups = [["in", "Installed", games.filter(g => g.installed)], ["sug", "Suggested", games.filter(g => g.suggested).sort((a, b) => a.suggested.rank - b.suggested.rank)],
    ...lib.collections.map(c => [c.id, c.name, games.filter(g => g.in.includes(c.id))])].filter(x => x[2].length);
  const sig = JSON.stringify([current, side.letter, side.shut, groups.map(([id, name, list]) => [id, name, list.map(g => g.id + g.name)]), games.length, lib.rev]);
  if (sig === side.sig) return;
  side.sig = sig;
  const box = $("#side"), top = box.scrollTop;
  const isShut = id => side.shut[id] ?? !["in", "all"].includes(id);  // your own collections start closed
  const link = g => { const a = el("a", { href: pageOf(g), title: g.name, className: g.id === current ? "on" : "" }, g.name); if (g.id === current) a.setAttribute("aria-current", "page"); return a; };
  const group = (id, name, n, body) => {
    const b = el("button", { type: "button", className: "group", onclick: () => { side.shut[id] = isShut(id) ? 0 : 1; localStorage.shut = JSON.stringify(side.shut); drawSide(); $(`#side [data-group="${id}"]`)?.focus(); } }, el("b", {}, name), el("span", {}, n.toLocaleString()));
    b.dataset.group = id; b.setAttribute("aria-expanded", !isShut(id));
    return [b, ...(isShut(id) ? [] : body())];
  };
  const letters = {};
  for (const g of games) (letters[letterOf(g)] ||= []).push(g);
  box.replaceChildren(...groups.flatMap(([id, name, list]) => group(id, name, list.length, () => [el("div", { className: "names" }, ...list.map(link))])),
    ...group("all", "All games", games.length, () => [
      el("div", { className: "letters" }, ...[..."#ABCDEFGHIJKLMNOPQRSTUVWXYZ"].map(x => {
        const b = el("button", { type: "button", disabled: !letters[x], className: x === side.letter ? "on" : "", title: `${(letters[x] || []).length} games`, onclick: () => jump(x) }, x);
        b.setAttribute("aria-label", x === "#" ? "Numbers and other signs" : x); b.setAttribute("aria-pressed", x === side.letter);
        return b;
      })),
      el("div", { className: "names" }, ...(side.letter && letters[side.letter] || []).map(link)),
      side.letter ? null : el("small", {}, "Choose a letter")].filter(Boolean)));
  box.scrollTop = top;
}
function jump(letter) {
  side.letter = side.letter === letter ? "" : letter;
  drawSide();
  $("#side .letters .on")?.focus({ preventScroll: true });
  if (!side.letter || !shows("library")) return;
  if (view.sort !== "name") { view.sort = "name"; localStorage.sort = "name"; drawLibrary(); }
  const cards = [...$("#grid")._cards], at = cards.findIndex(([id]) => letterOf(lib.games.find(g => g.id === id)) === letter);
  if (at >= 0) reach(cards[at][1].el);
}
function reach(card, tries = 6) {  // cards far away only get their real height when they come near, so look again
  const off = card.getBoundingClientRect().top - $(".filters").getBoundingClientRect().bottom - 20;
  scrollBy(0, off);
  if (Math.abs(off) > 2 && tries) requestAnimationFrame(() => reach(card, tries - 1));
}

// ---------------------------------------------------------------- your own collections
function nameCollection(c = null, game = null) {  // no c: a new one, with this game in it
  const box = $("#naming"), form = $("form", box), field = $("input", box), problem = $(".problem", box);
  $("h2", box).textContent = c ? "Your collection" : "New collection";
  $(".strong", box).textContent = c ? "Save" : "Make it";
  $(".delete", box).hidden = !c;
  field.value = c ? c.name : ""; problem.hidden = true;
  form.onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await ask("/api/collection", { do: c ? "rename" : "new", id: c?.id, name: field.value, game: game?.id });
      box.close();
      await sync(true);
      if (game) toast(`${game.name} is in ${field.value.trim()}.`);
      else if (!c) setView({ ...FRESH, sort: view.sort, list: r.id });
    } catch (err) { problem.textContent = err.message; problem.hidden = false; }
  };
  $(".delete", box).onclick = async () => {
    box.close();
    if (await collection({ do: "delete", id: c.id })) toast(`${c.name} is deleted. The games in it are still in your library.`, { undo: () => collection({ do: "restore", id: c.id }) });
  };
  box.showModal(); field.select();
}
async function collection(what) {
  try { await ask("/api/collection", what); await sync(true); return true; }
  catch (e) { toast(e.message, { problem: "Not saved" }); return false; }
}
function openCollections(button, g) {
  const now = () => lib.games.find(o => o.id === g.id) || g;
  showMenu(button, [...lib.collections.map(c => {
    const on = now().in.includes(c.id);
    const b = el("button", { type: "button", onclick: () => { closeMenu(); collection({ do: "put", id: c.id, game: g.id, on: !on }).then(ok => ok && toast(on ? `${g.name} is out of ${c.name}.` : `${g.name} is in ${c.name}.`)); } }, on ? "✓ " : "", c.name);
    b.setAttribute("role", "menuitemcheckbox"); b.setAttribute("aria-checked", on);
    return b;
  }), el("button", { type: "button", className: "apart", onclick: () => { closeMenu(); nameCollection(null, g); } }, "New collection…")]);
}
async function dismiss(g, on) {
  closeMenu();
  if (await mark("not_interested", g.id, on)) { await sync(true); if (on) toast(`${g.name} won't be suggested again.`, { undo: () => dismiss(g, false) }); }
}

// ---------------------------------------------------------------- a game's own page
const page = { id: "" };
const FRESH_PAGE = { details: null, store: "", show: "all", more: false, news: "all", allNews: false, price: null, full: false, dlc: false, dlcStore: "", dlcShow: "all", allDlc: false, sig: "" };

async function openGame(id, same = false) {  // same: back from this game's hunt, so leave it as it was
  if (!same) Object.assign(page, FRESH_PAGE, { id });
  page.sig = "";
  drawGame();
  await loadGame();
}
async function loadGame() {
  const id = page.id;
  if (!id) return;
  try {
    const d = await ask("/api/game?id=" + encodeURIComponent(id));
    if (page.id === id) { page.details = d; drawGame(); drawHunt(); }
  } catch { /* it left the library: drawGame says so */ }
}

function drawGame() {
  if (!page.id || !shows("game")) return;
  const g = lib.games.find(g => g.id === page.id) || lib.games.find(g => g.copies.some(c => c.id === page.id));
  const d = page.details, box = $("#game");
  const sig = JSON.stringify([g, d, { ...page, details: 0, sig: 0 }, lib.radar.state, lib.radar.here, lib.radar.starting, lib.collections, backTo, g && starting.has(g.copies[0].id), new Date().toDateString()]);
  if (sig === page.sig) return;
  page.sig = sig;
  const back = el("a", { className: "ghost back", href: `#/${backTo}` }, backTo === "home" ? "← Home" : "← Library");
  if (!g) return box.replaceChildren(back, el("div", { className: "nothing" }, el("b", {}, "This game isn't in your library any more"), "Press Rescan if you think it should be."));

  const notMine = g.maybe ? el("div", { className: "note" }, el("p", {}, el("b", {}, "You played this on Xbox."), " K.U.R.A. can't see if it's yours or if it was Game Pass, so it doesn't count as one of your games."),
    el("button", { type: "button", onclick: () => own(g, true) }, "I own this")) : null;
  const about = d?.about || {}, text = el("p", { className: "text" + (page.more ? " all" : "") }, about.text || "");
  const fav = el("button", { type: "button", className: "ghost" + (g.favourite ? " marked" : ""), onclick: () => mark("favourites", g.id, !g.favourite) }, g.favourite ? "★ Favourite" : "☆ Favourite");
  fav.setAttribute("aria-pressed", g.favourite);
  const mine = lib.collections.filter(c => g.in.includes(c.id));
  const put = el("button", { type: "button", className: "ghost", title: mine.map(c => c.name).join(", ") }, mine.length ? `✓ ${mine[0].name}${mine.length > 1 ? ` +${mine.length - 1}` : ""}` : "+ Collection");
  put.setAttribute("aria-haspopup", "menu");
  put.onclick = ev => { ev.stopPropagation(); lib.collections.length ? openCollections(put, g) : nameCollection(null, g); };
  const [small, full] = trophies(g, d), [extra, extraLine] = dlcPart(g, d);
  const main = [
    about.text ? el("section", {}, text, about.text.length > 330 ? el("button", { type: "button", className: "link", onclick: () => { page.more = !page.more; drawGame(); } }, page.more ? "Less" : "More") : null) : null,
    ...extra, ...dropsPart(d), ...pricePart(g, d), ...newsPart(d)].filter(Boolean);
  if (d && !main.length) main.push(el("p", { className: "fine" }, "There's no description or news for this game."));

  box.replaceChildren(
    el("section", { className: "stage" }, backdrop(g), back, el("div", { className: "say" }, nameplate(g, "h1"))),
    el("div", { className: "strip" }, el("div", { className: "go" }, mainButton(g, "strong"), moreButton(g, "strong more", "▾")), facts(g), el("div", { className: "acts" }, fav, put)),
    el("div", { className: "body" }, el("div", {}, action(g.copies[0]) === "installing" ? installBar(g.copies[0]) : null, notMine, ...main), el("div", {}, copiesPart(g), detailsPart(about, extraLine), small), full));
}

function facts(g) {
  const fact = (name, value, title) => el("div", { title: title || "" }, el("small", {}, name), el("b", {}, value));
  return el("div", { className: "facts" },
    fact("Played", played(g.minutes) || (g.last_played ? "Not known" : "Not yet"), g.copies.some(c => c.timed_here) ? "Timed by K.U.R.A." : ""),
    fact("Last played", g.playing ? "Now" : g.last_played ? ago(g.last_played) : "Never", g.last_played ? day(g.last_played) : ""),
    fact("From", where(g)));
}
function bar([got, all]) {
  const b = el("div", { className: "bar" }, el("i"));
  b.firstChild.style.width = `${100 * got / all}%`;
  return b;
}

function copiesPart(g) {
  return el("section", { className: "copies" }, el("h2", {}, g.copies.length > 1 ? "Your copies" : "Your copy"), ...g.copies.map(c => {
    const more = [c.name !== g.name && c.name, g.copies.length > 1 && played(c.minutes), g.copies.length > 1 && c.achieved && c.achieved[1] && `★ ${c.achieved[0]} of ${c.achieved[1]}`].filter(Boolean).join(" · ");
    return el("div", { className: "pair" }, el("span", {}, storeName(c.store), more ? el("small", {}, more) : null),
      el("span", {}, c.console ? "Can't be seen from a PC" : c.maybe ? "Played, maybe not yours" : c.pass && !c.installed ? "In Game Pass" : c.installed ? "Installed" : c.installing ? "Installing" : "Not installed",
        c.can_uninstall ? " · " : null, c.can_uninstall ? el("button", { type: "button", className: "link", onclick: () => uninstall(c) }, "Uninstall") : null));
  }));
}
function detailsPart(about, extraLine) {
  const rows = [["Released", about.year], ["Made by", (about.makers || []).join(", ")], ["Kind", (about.kinds || []).join(", ")], ["DLC", extraLine]].filter(r => r[1]);
  return rows.length ? el("section", {}, el("h2", {}, "Details"), ...rows.map(([k, v]) => el("div", { className: "pair" }, el("span", {}, k), el("span", {}, String(v))))) : null;
}

const pick = (options, now, set) => el("div", { className: "pick" }, ...options.map(([id, name]) => {
  const b = el("button", { type: "button", className: id === now ? "on" : "", onclick: () => { set(id); drawGame(); } }, name);
  b.setAttribute("aria-pressed", id === now);
  return b;
}));

const outside = (href, text, className = "link") => el("a", { className, href, target: "_blank", rel: "noopener" }, text);

// ---- DLC: closed behind a small red button. Returns that part, or what Details says when there's nothing to open
const DLC_STATE = { in: ["Installed"], game: ["Part of the game", "It has no download of its own: it's already in the game's files."], not: ["Not installed"], yours: ["Yours"] };
const FEW_DLC = 6;
function dlcPart(g, d) {
  const told = c => d?.dlc[c.id] || {}, having = g.copies.filter(c => told(c).list?.length);
  if (!having.length) {
    if (!d || g.copies.some(c => told(c).asking)) return [[], ""];
    return [[], g.copies.some(c => told(c).all) ? "None" : g.copies.some(c => c.store === "epic" && told(c).list) ? "None of yours" : `${storeName(g.copies[0].store)} doesn't say`];
  }
  const open = el("button", { type: "button", className: "strong dlc-go", onclick: () => { page.dlc = !page.dlc; drawGame(); $(".dlc-go")?.focus({ preventScroll: true }); } }, page.dlc ? "DLC ▴" : "DLC ▾");
  open.setAttribute("aria-expanded", page.dlc); open.setAttribute("aria-label", page.dlc ? "Hide DLC" : "Show DLC");
  if (!page.dlc) return [[el("section", { id: "dlc" }, el("div", { className: "part-head" }, open))], ""];

  const c = having.find(c => c.id === page.dlcStore) || having[0], it = told(c), store = storeName(c.store);
  const own = it.list.filter(x => x.state), others = it.list.filter(x => !x.state), here = own.filter(x => x.state === "in" || x.state === "game").length;
  const list = page.dlcShow === "mine" ? own : page.dlcShow === "shop" ? others : it.list, n = it.list.length;
  const known = own.every(x => x.state !== "yours"), b = text => el("b", {}, String(text));
  const sum = !it.sure ? el("p", { className: "dlc-sum" }, c.store === "gog" ? "Without GOG Galaxy, K.U.R.A. can't see which of these are yours." : "K.U.R.A. can't see which of these are yours.")
    : el("p", { className: "dlc-sum" }, ...(own.length ? ["You have ", b(it.all ? `${own.length} of ${n}` : own.length)] : ["You don't have any of these yet"]),
      own.length && c.installed && known ? (here === own.length ? (here > 1 ? ", all on this PC." : ", and it's on this PC.") : `, and ${here || "none"} of those ${here === 1 ? "is" : "are"} on this PC.`) : ".");
  const note = { steam: !c.installed ? "Steam lets you choose DLC once the game is installed." : !it.all ? "Steam's shop didn't say which others there are." : "",
    gog: (it.all ? "" : "GOG didn't say which others there are. ") + (it.sure && others.length ? "GOG Galaxy can miss some that are yours. " : "") + (c.installed ? "You choose DLC in GOG Galaxy itself." : ""),
    epic: "Epic doesn't say which others there are." + (c.installed ? " You choose DLC in the Epic Games Launcher itself." : ""),
    ea: "The EA app doesn't say which are installed, or which others there are." }[c.store];
  return [[el("section", { id: "dlc" },
    el("div", { className: "part-head" }, el("h2", {}, "DLC"),
      having.length > 1 ? pick(having.map(c => [c.id, storeName(c.store)]), c.id, id => Object.assign(page, { dlcStore: id, dlcShow: "all", allDlc: false })) : null,
      n > FEW_DLC && own.length && others.length ? pick([["all", `All ${n}`], ["mine", `Yours ${own.length}`], ["shop", `Not yours ${others.length}`]], page.dlcShow, s => page.dlcShow = s) : null,
      it.choose && c.installed ? el("button", { type: "button", onclick: () => chooseDlc(c) }, `Choose DLC in ${store}`) : null, open),
    sum, el("div", { className: "dlcs" }, ...(page.allDlc ? list : list.slice(0, FEW_DLC)).map(x => dlcRow(x, c))),
    list.length > FEW_DLC || note ? el("p", { className: "fine" }, list.length > FEW_DLC ? el("button", { type: "button", className: "link", onclick: () => { page.allDlc = !page.allDlc; drawGame(); } }, page.allDlc ? "Show fewer" : `Show all ${list.length}`) : null,
      list.length > FEW_DLC && note ? " · " : "", note || null) : null)], ""];
}
function dlcRow(x, c) {
  if (x.state) return el("div", { className: "dlc mine" }, el("b", {}, x.name), el("span", { className: x.state === "in" ? "in" : "", title: DLC_STATE[x.state][1] || "" }, DLC_STATE[x.state][0]));
  const row = outside(x.url, null, "dlc");
  if (c.store === "steam" && lib.here.includes("steam")) row.onclick = e => {  // in Steam itself; the browser is for a PC without Steam
    e.preventDefault();
    ask("/api/dlc/show", { copy: c.id, dlc: x.id }).then(() => toast(`Steam opens the page of ${x.name}.`), e => toast(e.message, { problem: "Not opened", get: e.get }));
  };
  row.append(el("b", {}, x.name), el("span", {}, x.off ? el("em", {}, `${x.off}% off`) : null, x.price != null ? x.price ? money(x.price, x.currency) : "Free" : x.soon ? "Not out yet" : `See it at ${storeName(c.store)}`));
  return row;
}
async function chooseDlc(c) {
  try {
    const r = await ask("/api/dlc", { copy: c.id });
    toast(`Steam opens the settings of ${r.name}. Choose DLC there, and tick what you want.`, { ms: 9000 });
  } catch (e) { toast(e.message, { problem: "Not opened", get: e.get }); }
}

// ---- from Loot Radar: Twitch drops and prices
const MODES = { miner: "Loot Radar is set to earn these for you.", muted: "Loot Radar is set to watch a muted stream for these.", alerts: "Loot Radar tells you about these, but doesn't earn them." };
function left(ts) {
  const h = (ts - Date.now() / 1000) / 3600;
  return h < 1 ? "less than an hour" : h < 48 ? `${Math.round(h)} ${Math.round(h) === 1 ? "hour" : "hours"}` : `${Math.round(h / 24)} days`;
}
function dropsPart(d) {
  const r = d?.radar;
  if (!r?.drops.length) return [];
  return [el("section", {}, el("div", { className: "part-head" }, el("h2", {}, "Twitch drops"),
      radarButton()),
    el("div", { className: "drops-list" }, ...r.drops.map(c => {
      const done = c.all && c.got >= c.all, later = c.starts * 1000 > Date.now();
      return el("div", { className: "drop" + (done ? " done" : "") },
        el("div", {}, el("b", {}, c.rewards.length ? c.rewards.join(", ") : c.name), c.rewards.length ? el("small", {}, c.name) : null,
          c.sub_only ? el("small", {}, "Only by subscribing to a streamer, which costs money.") : null,
          c.link && !done ? el("small", {}, outside(c.link, "Link your game account"), " to receive these.") : null),
        el("div", { className: "when" }, el("b", {}, done ? "All claimed" : later ? `Starts ${day(c.starts)}` : `Ends in ${left(c.ends)}`),
          c.all && !done ? el("small", {}, `${c.got} of ${c.all} claimed`) : null));
    })),
    el("p", { className: "fine" }, r.on ? MODES[r.mode] || "Loot Radar isn't earning these. You can switch the game on there." : "Loot Radar isn't running, so this is what it knew last."))];
}
// Open it when it runs, Start it when it's closed, Get it when it isn't on this PC
function radarButton() {
  const r = lib.radar;
  if (!r.on || !r.state) return null;
  if (r.state !== "on" && !r.here) return outside(r.get, "Get Loot Radar", "ghost");
  const go = async e => {
    e.target.disabled = true;
    try { await ask(r.state === "on" ? "/api/radar/show" : "/api/radar/start", {}); } catch (err) { toast(err.message); }
    e.target.disabled = false; sync();
  };
  return el("button", { type: "button", disabled: r.starting && r.state !== "on", onclick: go }, r.state === "on" ? "Open Loot Radar" : r.starting ? "Starting Loot Radar…" : "Start Loot Radar");
}

function money(value, currency, fx) {
  const show = (v, c) => { try { return new Intl.NumberFormat("en", { style: "currency", currency: c, currencyDisplay: "narrowSymbol" }).format(v); } catch { return `${v.toFixed(2)} ${c}`; } };
  return fx && fx.from === currency && fx.to !== currency ? `about ${show(value * fx.rate, fx.to)}` : show(value, currency);
}
function pricePart(g, d) {
  const looked = page.price, deal = looked?.deal || d?.radar?.deal, fx = looked?.deal ? looked.fx : d?.radar?.fx;
  if (!deal && !(g.console && lib.radar.on && lib.radar.state === "on")) return [];
  const facts = el("div", { className: "facts" });
  const fact = (name, value, small) => facts.append(el("div", {}, el("small", {}, name), el("b", {}, value), small ? el("small", {}, small) : null));
  if (deal) {
    fact("Steam", deal.free ? "Free" : deal.price || (deal.soon ? "Not out yet" : "No price"), deal.discount ? `${deal.discount}% off, was ${deal.before}` : "");
    // GG.deals' prices can be from another country: only worth showing when they beat Steam's
    const rate = deal.currency === deal.steam_currency ? 1 : fx && fx.from === deal.currency && fx.to === deal.steam_currency ? fx.rate : 0;
    const beats = v => v != null && (!rate || deal.amount == null || v * rate < deal.amount);
    if (!deal.free && beats(deal.other)) fact("Best official store", money(deal.other, deal.currency, fx));
    if (!deal.free && beats(deal.lowest)) fact("Lowest ever", money(deal.lowest, deal.currency, fx));
  }
  return [el("section", { id: "price" }, el("h2", {}, g.console ? "Price on PC" : "On your deals list"),
    deal ? facts : looked ? el("p", { className: "fine" }, "Steam doesn't sell this one, so there's no PC price.")
      : el("button", { type: "button", onclick: checkPrice }, "Check PC price"),
    deal ? el("p", { className: "fine" }, outside(deal.url, "See it on Steam"), deal.gg_url ? " · " : "", deal.gg_url ? outside(deal.gg_url, "All prices on GG.deals") : "") : null)];
}
async function checkPrice(e) {
  const b = e.target, id = page.id;
  b.disabled = true; b.textContent = "Asking Loot Radar…";
  try {
    const r = await ask("/api/price", { id });
    if (page.id === id) { page.price = r; drawGame(); }
  } catch (err) { b.disabled = false; b.textContent = "Check PC price"; toast(err.message, { problem: "No price" }); }
}

// ---- from Steam: what the makers wrote
const FEW = 3;
function newsPart(d) {
  const n = d?.news;
  if (!n?.list.length) return n?.asking ? [el("section", {}, el("h2", {}, "News and patch notes"), el("p", { className: "fine" }, "Asking Steam…"))] : [];
  const patches = n.list.filter(x => x.patch), list = page.news === "patch" ? patches : n.list, shown = page.allNews ? list : list.slice(0, FEW);
  return [el("section", {},
    el("div", { className: "part-head" }, el("h2", {}, "News and patch notes"),
      patches.length && patches.length < n.list.length ? pick([["all", "All"], ["patch", `Patch notes ${patches.length}`]], page.news, s => page.news = s) : null),
    el("div", { className: "news" }, ...shown.map(x => { const a = outside(x.url, null, "post"); a.append(el("small", {}, el("span", {}, ago(x.date)), x.patch ? el("i", {}, "Patch notes") : null), el("b", {}, x.title), el("p", {}, x.text)); return a; })),
    el("p", { className: "fine" }, list.length > FEW ? el("button", { type: "button", className: "link", onclick: () => { page.allNews = !page.allNews; drawGame(); } }, page.allNews ? "Show less" : `Show ${list.length - FEW} more`) : null,
      list.length > FEW ? " · " : "", outside(n.more, "All news on Steam")))];
}

// Returns the small box beside the page, and the whole list under it once you ask for it
function trophies(g, d) {
  const best = earned(g), having = g.copies.filter(c => d?.achievements[c.id]?.list.length);
  const title = () => el("h2", {}, "Achievements");
  if (!having.length) {
    const asking = g.copies.some(c => d?.achievements[c.id]?.asking);
    return best || asking ? [el("section", { className: "trophy-box" }, el("div", { className: "pair" }, title(), best ? el("small", {}, `${best[0]} of ${best[1]}`) : null), best ? bar(best) : null, asking ? el("small", {}, "Asking Steam…") : null), null] : [null, null];
  }
  const got = c => d.achievements[c.id].list.filter(a => a.got).length;
  // the copy you got furthest with, until you choose another
  const c = having.find(c => c.id === page.store) || [...having].sort((a, b) => got(b) / d.achievements[b.id].list.length - got(a) / d.achievements[a.id].list.length)[0];
  const list = d.achievements[c.id].list, n = got(c);
  const toggle = () => { page.full = !page.full; drawGame(); if (page.full) $("#all-trophies").scrollIntoView({ block: "start", behavior: "smooth" }); };
  const few = [...list.filter(a => a.got), ...list.filter(a => !a.got && !a.hidden)].slice(0, 6);
  const small = el("section", { className: "trophy-box" }, el("div", { className: "pair" }, title(), el("small", {}, `${n} of ${list.length}`)), bar([n, list.length]),
    el("div", { className: "few" }, ...few.map(a => { const p = trophyPicture(a, false); p.title = a.name; if (!a.got) p.classList.add("not-yet"); return p; })),
    el("button", { type: "button", className: "link", onclick: toggle }, page.full ? "Hide the list" : "Show all"));
  if (!page.full) return [small, null];
  const shown = list.filter(a => page.show === "all" || !!a.got === (page.show === "got"));
  return [small, el("section", { id: "all-trophies" },
    el("div", { className: "part-head" }, title(),
      having.length > 1 ? pick(having.map(c => [c.id, storeName(c.store)]), c.id, id => page.store = id) : null,
      pick([["all", `All ${list.length}`], ["got", `Earned ${n}`], ["left", `To get ${list.length - n}`]], page.show, s => page.show = s),
      n < list.length ? el("a", { className: "strong hunt-go", href: huntOf(c.id) }, list.length - n === 1 ? "Hunt the last one" : `Hunt the ${list.length - n} you're missing`) : null),
    el("div", { className: "trophies" }, ...shown.map(trophy)),
    shown.length ? null : el("p", { className: "fine" }, page.show === "got" ? "None yet. The first one is waiting." : "You have them all!"))];
}

function trophyPicture(a, secret) {
  const none = () => el("span", { className: "nopic" }, secret ? "?" : "★");
  if (!a.picture || secret) return none();
  const img = el("img", { src: a.picture, alt: "", loading: "lazy", width: 48, height: 48 });
  img.onerror = () => { const o = none(); o.title = img.title; img.replaceWith(o); };
  return img;
}
function trophy(a) {
  const secret = a.hidden && !a.got;
  const img = trophyPicture(a, secret);
  const name = el("b", {}, secret ? "Hidden achievement" : a.name), text = el("small", {}, secret ? "Click to see what it is" : a.text || "");
  const row = el(secret ? "button" : "div", { className: "trophy" + (a.got ? " got" : "") }, img, el("div", {}, name, text),
    el("small", { className: "when" }, a.got ? (a.got > 1 ? day(a.got) : "Earned") : a.share ? `${a.share}% have it` : ""));
  if (secret) row.onclick = () => row.replaceWith(trophy({ ...a, hidden: false }));
  return row;
}

// ---------------------------------------------------------------- the hunt: achievements you miss, and what Steam's guides say
const hunt = { copy: "" };
const FRESH_HUNT = { d: null, open: "", show: "all", sort: "easy", shown: {}, touched: false, failed: "", sig: "" };
const huntOf = copy => "#/hunt/" + encodeURIComponent(copy);

async function openHunt(copy) {
  if (hunt.copy !== copy) Object.assign(hunt, FRESH_HUNT, { copy, shown: {} });
  hunt.sig = "";
  drawHunt();
  await Promise.all([page.details ? null : loadGame(), lookForGuides()]);
}
async function lookForGuides(again = false) {
  const copy = hunt.copy;
  try {
    let d = await ask("/api/hunt", { copy, again });
    for (;;) {
      if (hunt.copy !== copy || !shows("hunt")) return;
      hunt.d = d; hunt.failed = "";
      drawHunt();
      if (d.state !== "asking") return;
      await new Promise(r => setTimeout(r, 1000));
      d = await ask("/api/hunt?copy=" + encodeURIComponent(copy));
    }
  } catch (e) { if (hunt.copy === copy) { hunt.failed = e.message; drawHunt(); } }
}

const toGet = () => (page.details?.achievements[hunt.copy]?.list || []).filter(a => !a.got);
const isSecret = a => a.hidden && !hunt.shown[a.name];
function huntList() {
  const tips = hunt.d?.tips || {}, pins = hunt.d?.pins || [];
  return toGet().filter(a => hunt.show === "all" || (hunt.show === "told" ? tips[a.name]?.text : pins.includes(a.name)))
    .sort((a, b) => hunt.sort === "name" ? isSecret(a) - isSecret(b) || a.name.localeCompare(b.name) : hunt.sort === "rare" ? (a.share ?? 101) - (b.share ?? 101) : (b.share || 0) - (a.share || 0));
}

function drawHunt() {
  if (!hunt.copy || !shows("hunt")) return;
  if (!hunt.touched && !hunt.open) hunt.open = huntList().find(a => hunt.d?.tips[a.name]?.text)?.name || "";  // so you see at once what a tip looks like
  const g = lib.games.find(g => g.copies.some(c => c.id === hunt.copy)), box = $("#hunt"), d = hunt.d, all = page.details?.achievements[hunt.copy];
  const sig = JSON.stringify([g, d, all, { ...hunt, d: 0, sig: 0 }]);
  if (sig === hunt.sig) return;
  hunt.sig = sig;
  if (!g) return box.replaceChildren(el("a", { className: "ghost back", href: "#/library" }, "← Library"), el("div", { className: "nothing" }, el("b", {}, "This game isn't in your library any more"), "Press Rescan if you think it should be."));

  const focus = document.activeElement?.dataset.key, c = g.copies.find(c => c.id === hunt.copy);
  const missing = toGet(), total = all?.list.length || 0, tips = d?.tips || {}, busy = !d || d.state === "asking";
  const told = missing.filter(a => tips[a.name]?.text), pins = missing.filter(a => d?.pins.includes(a.name)), list = huntList();
  const set = change => { Object.assign(hunt, change, { touched: true }); drawHunt(); };
  const fact = (name, value) => el("div", {}, el("small", {}, name), el("b", {}, value));
  const tab = (id, name, n) => { const b = el("button", { type: "button", className: hunt.show === id ? "on" : "", onclick: () => set({ show: id }) }, `${name} ${n}`); b.dataset.key = "tab " + id; b.setAttribute("aria-pressed", hunt.show === id); return b; };
  const sort = el("select", { onchange: () => set({ sort: sort.value }) }, ...[["easy", "Easiest first"], ["rare", "Rarest first"], ["name", "By name"]].map(([value, name]) => el("option", { value }, name)));
  sort.value = hunt.sort; sort.dataset.key = "sort"; sort.setAttribute("aria-label", "Sort by");
  const again = el("button", { type: "button", className: "ghost", disabled: busy && !hunt.failed, onclick: () => { hunt.failed = ""; lookForGuides(true); } }, "Look for guides again");

  let rows;
  if (list.length) rows = list.map(a => prey(g, c, a, tips[a.name], busy, set));
  else {
    const [title, text] = !all ? ["Fetching your achievements…", ""] : !total ? ["No achievements to hunt here", "K.U.R.A. can't see any for this copy."] : !missing.length ? ["You have them all!", "Nothing left to hunt in this game."]
      : hunt.show === "pin" ? ["Nothing pinned yet", "Open an achievement and press Pin it."] : [busy ? "Still looking…" : "No guide explains these", busy ? "" : "Under All, every achievement has a button to search YouTube."];
    rows = [el("div", { className: "nothing" }, el("b", {}, title), text)];
  }
  const step = d?.step, wait = step ? bar([step.done + .5, step.of]) : null;
  const trouble = hunt.failed || (!busy && d.problem);
  box.replaceChildren(
    el("section", { className: "stage" }, backdrop(g), el("a", { className: "ghost back", href: pageOf(g) }, "← " + g.name), el("div", { className: "say" }, nameplate(g, "h1"), el("p", { className: "kicker" }, "Achievement hunt"))),
    el("div", { className: "strip" }, el("div", { className: "facts" }, fact("Still to get", String(missing.length)), fact("Explained in a guide", busy && !told.length ? "…" : String(told.length)), fact("Earned", `${total - missing.length} of ${total}`),
      g.copies.length > 1 ? fact("On", storeName(c.store)) : null), missing.length && d?.state !== "nokey" ? el("div", { className: "acts" }, again) : null),
    el("div", { className: "body" },
      el("div", {}, trouble ? el("p", { className: "problem", role: "alert" }, trouble) : null,
        step ? el("div", { className: "busy", role: "status" }, wait, step.words) : null,
        missing.length ? el("div", { className: "sorting" }, el("div", { className: "pick" }, tab("all", "All", missing.length), tab("told", "Explained", told.length), tab("pin", "Pinned", pins.length)), sort) : null,
        ...rows),
      el("div", { className: "aside" }, pins.length ? el("section", {}, el("h2", {}, "Working on"), ...pins.map(a => el("button", { type: "button", className: "pinned", onclick: () => { set({ show: "all", open: a.name }); $(".prey.open")?.scrollIntoView({ block: "center" }); } }, trophyPicture(a, false), el("span", {}, a.name)))) : null,
        missing.length ? guidesPart(d, busy, missing.length) : null)));
  if (focus) for (const e of box.querySelectorAll("[data-key]")) if (e.dataset.key === focus) { e.focus({ preventScroll: true }); break; }
}

function prey(g, c, a, tip, busy, set) {
  const open = hunt.open === a.name, secret = isSecret(a), pinned = hunt.d?.pins.includes(a.name), what = c.console ? "trophy" : "achievement";
  const head = el("button", { type: "button", className: "head", onclick: () => { if (secret) hunt.shown[a.name] = true; set({ open: open ? "" : a.name }); } }, trophyPicture(a, secret),
    el("div", {}, el("b", {}, secret ? "Hidden achievement" : a.name), el("small", {}, secret ? "Click to see what it is" : a.text || "")),
    el("small", { className: "num" }, a.share ? `${a.share}% have it` : "", tip?.text ? el("span", { className: "told" }, "Explained") : null));
  head.setAttribute("aria-expanded", open); head.dataset.key = "row " + a.name;
  const row = el("div", { className: "prey" + (open ? " open" : "") }, head);
  if (!open) return row;
  const guide = tip && hunt.d.guides[tip.guide];
  const pin = el("button", { type: "button", className: "ghost" + (pinned ? " marked" : ""), onclick: () => pinIt(a.name, !pinned) }, pinned ? "✓ Pinned" : "Pin it");
  pin.setAttribute("aria-pressed", !!pinned); pin.dataset.key = "pin";
  row.append(el("div", { className: "how" },
    el("p", {}, tip ? tip.text || "A guide lists this one, without explaining more." : busy ? "Still looking…" : "No guide names this one. A video or a search may help."),
    guide ? el("small", {}, "From ", outside(guide.url, guide.title), guide.by ? ` by ${guide.by}` : "") : null,
    el("div", { className: "acts" }, tip ? outside(tip.url, "Read it in the guide", "ghost first") : null, tip?.video ? outside(tip.video, "Watch the video", "ghost") : null,
      outside("https://www.youtube.com/results?search_query=" + encodeURIComponent(`${g.name} ${a.name} ${what}`), "Search YouTube", "ghost"),
      tip?.text ? null : outside("https://duckduckgo.com/?q=" + encodeURIComponent(`${g.name} "${a.name}" ${what} how to`), "Search the web", "ghost"), pin)));
  return row;
}
async function pinIt(name, on) {
  const copy = hunt.copy, change = on => { if (hunt.copy === copy && hunt.d) { hunt.d.pins = hunt.d.pins.filter(n => n !== name).concat(on ? name : []); hunt.touched = true; drawHunt(); } };
  change(on);
  try { await ask("/api/pin", { copy, name, on }); } catch (e) { change(!on); toast(e.message, { problem: "Not saved" }); }
}

function guidesPart(d, busy, missing) {
  const words = !d || (busy && !d.guides.length) ? "Asking Steam…"
    : { none: "Steam has no English achievement guide for this game.", elsewhere: "Steam doesn't have this game under this name, so there are no guides to look through.",
        useless: "The guides K.U.R.A. read don't name the ones you're missing.", nokey: "To show tips from guides here, K.U.R.A. needs your free Steam key." }[d.state] || "";
  return el("section", {}, el("h2", {}, "Guides on Steam"),
    ...(d?.guides || []).map(x => { const a = outside(x.url, null, "guide"); a.append(el("b", {}, x.title), el("small", {}, x.tells ? `Explains ${x.tells} of the ${missing} you're missing` : `Lists ${x.names} of the ${missing} you're missing`)); return a; }),
    words ? el("p", { className: "fine" }, words) : null,
    d?.state === "nokey" ? el("p", { className: "fine" }, el("button", { type: "button", className: "link", onclick: () => toSettings("platforms", "steam") }, "Link Steam in Settings")) : null,
    d?.all ? el("p", { className: "fine" }, outside(d.all, "All achievement guides on Steam")) : null);
}

// ---------------------------------------------------------------- the top bar and Settings
function drawStatus() {
  const n = visible().length, bad = Object.keys(lib.errors || {}).length;
  $("#scan-note").textContent = lib.scanning ? "Looking for changes…" : bad ? "A launcher couldn't be read, see Settings" : lib.steam.error ? "Steam didn't answer, see Settings" : lib.ubisoft.error ? "Ubisoft didn't answer, see Settings" : "";
  $("#rescan").title = `Look for new games again. ${n.toLocaleString()} ${n === 1 ? "game" : "games"} now.`;
  $("#rescan").disabled = lib.scanning;
}

// ---- is there a new version?
let update = {}, updateSig = "";
function drawUpdate(now) {
  if (now) update = now;
  const u = update, sig = JSON.stringify(u);
  if (sig === updateSig) return;
  updateSig = sig;
  drawSettings();
  const note = $("#update-note");
  note.hidden = !u.available || u.job === "working";
  for (const mark of document.querySelectorAll(".new")) mark.hidden = note.hidden;  // next to Settings and About
  note.textContent = `K.U.R.A. ${u.latest} is out`;
  $("#update-state").textContent = u.job ? u.note : u.available ? `K.U.R.A. ${u.latest} is out.` + (u.installed ? " It downloads, closes and opens again by itself. Your data stays." : "")
    : u.error || (u.checked ? `No newer version. Last looked ${ago(u.checked).toLowerCase()}.` : "");
  const press = (path, text, className = "") => {
    const b = el("button", { type: "button", className, onclick: async () => {
      b.disabled = true;
      try { drawUpdate((await ask(path, {})).update); } catch (e) { toast(e.message, { problem: "No update" }); }
      b.disabled = false; sync();
    } }, text);
    return b;
  };
  $("#update-button").replaceChildren(u.job === "working" ? "" : !u.available ? press("/api/update/look", "Look for updates")
    : u.installed ? press("/api/update", u.job === "failed" ? "Try again" : "Update K.U.R.A.", "strong") : outside(u.page, "See the new version", "ghost"));
}
// ---- Settings: a menu on the left and one part at a time. Coming here always starts at Platforms.
let part = "platforms", unfolded = "", going = null;  // the part you see, the platform whose details are open, and where a link wants to go
function toSettings(...where) {  // from a link: to one part, or to the details of one platform
  if (was === "settings") return showPart(...where);
  going = where; location.hash = "#/settings";
}
function showPart(name = "platforms", platform = "") {
  part = name; unfolded = platform;
  drawSettings();
  scrollTo(0, 0);
  if (platform === "steam") $("#steam-key").focus({ preventScroll: true });
}
const fold = id => { unfolded = unfolded === id ? "" : id; drawSettings(); if (unfolded === "steam") $("#steam-key").focus({ preventScroll: true }); };
$("#update-note").onclick = e => { e.preventDefault(); toSettings("about"); };
$(".tabs [data-page=settings]").onclick = () => { if (was === "settings") showPart(); };  // already here: back to the first part
for (const b of document.querySelectorAll("#parts button")) b.onclick = () => showPart(b.dataset.part);
for (const p of document.querySelectorAll(".plat")) {  // the line of each platform: name, what it gives, two numbers, how it is, and its buttons
  const number = (name, label) => el("span", { className: "number" }, el("b", { className: name }), el("small", {}, label));
  p.prepend(el("div", { className: "line" }, el("b", {}, p.dataset.name), el("small", { className: "says" }), number("games", "games"), number("here", "installed"), el("span", { className: "state" }),
    el("span", { className: "does" }, $(".own", p), el("button", { type: "button", className: "first" }), el("button", { type: "button", className: "second" }))));
}

const howMany = (n, one) => `${n.toLocaleString()} ${n === 1 ? one : one + "s"}`;
const write = (e, text) => { if (e.textContent !== text) e.textContent = text; };
function drawSettings() {
  if (!shows("settings")) return;
  for (const b of document.querySelectorAll("#parts button")) { b.classList.toggle("on", b.dataset.part === part); b.setAttribute("aria-current", b.dataset.part === part); }
  for (const p of document.querySelectorAll(".part")) p.hidden = p.id !== "part-" + part;
  for (const box of document.querySelectorAll("[data-setting]")) box.checked = settings[box.dataset.setting];
  const says = (name, text) => write($(`#parts [data-part=${name}] small`), text);
  says("platforms", drawPlatforms());
  says("radar", drawRadar());
  says("about", update.available ? `${update.latest} is out` : `Version ${settings.version}`);
  write($("#version"), settings.version);
  $("#moved").hidden = !settings.moved_from; write($("#moved code"), settings.moved_from || "");
}

const UNREAD = "K.U.R.A. couldn't read it. Its games are shown as they were last time.";
const OTHERS = { epic: "Epic", programs: "Windows' list of installed programs", ea: "the EA app" };  // readers without a line of their own
function drawPlatforms() {
  const s = lib.steam, u = lib.ubisoft, broken = lib.errors || {}, pass = settings.game_pass, count = {};
  for (const c of lib.games.flatMap(g => g.copies)) if (!c.maybe) { const n = count[c.store] ||= [0, 0]; n[0]++; if (c.installed) n[1]++; }
  const again = { text: "Try again", act: () => $("#rescan").click(), off: lib.scanning };
  const details = id => ({ text: unfolded === id ? "Less ▴" : "Details ▾", act: () => fold(id), folds: true });
  const how = (id, text) => ({ text: unfolded === id ? "Close" : text, act: () => fold(id), folds: true, strong: unfolded !== id });
  const signIn = text => ({ text: u.waiting ? "Waiting for you…" : text, act: signInToUbisoft, off: u.waiting, strong: true });
  const checked = a => `Linked as ${a.name}.${a.synced_at ? ` Checked ${ago(a.synced_at).toLowerCase()}.` : ""} K.U.R.A. looks again once a day, or when you press Rescan.`;
  const lines = {
    steam: { store: "steam", linked: s.connected, problem: broken.steam ? UNREAD : s.connected && s.error,
      says: s.connected ? `Every game you own, and your achievements. As ${s.name}.` : steamViaGalaxy() ? "GOG Galaxy already lists your Steam games. Link Steam too for your achievements, and tips for the ones you miss."
        : "Link it to see every game you own, and your achievements. It takes about two minutes.",
      first: (broken.steam || s.connected && s.error) && again, second: s.connected ? details("steam") : how("steam", "Link Steam") },
    galaxy: { store: "gog", linked: !!lib.galaxy, problem: (broken.galaxy || broken.gog) && UNREAD,
      says: lib.galaxy ? `It shows ${howMany(lib.galaxy, "game")}, from every store you connected there. The numbers here are GOG's own.`
        : `GOG's free app. Connect your other stores there, and K.U.R.A. shows those games too.${lib.here.includes("gog") ? " It's on this PC, but doesn't show any games yet." : ""}`,
      first: (broken.galaxy || broken.gog) && again, second: lib.galaxy ? details("galaxy") : how("galaxy", "How to link it") },
    ubisoft: { store: "ubisoft", linked: u.connected, problem: broken.ubisoft ? UNREAD : u.error,
      says: u.connected ? `Every game you own, and Install opens the right one. As ${u.name}.` : "Sign in once on Ubisoft's own page to see every game you own. K.U.R.A. doesn't read your password.",
      first: u.connected ? (u.error || u.waiting ? signIn("Sign in again") : broken.ubisoft && again) : signIn("Link Ubisoft"), second: u.connected && !u.waiting && details("ubisoft") },
    xbox: { store: "xbox", problem: broken.xbox && UNREAD,
      says: pass ? "Installed games, and games you played that are in PC Game Pass." : "Installed games show by themselves. Do you have PC Game Pass? Then switch it on.",
      first: broken.xbox && again, second: details("xbox") },
  };
  for (const [id, l] of Object.entries(lines)) {
    const box = $("#" + id), [games, here] = count[l.store] || [0, 0], state = $(".state", box);
    write($(".says", box), l.problem || l.says); write($(".games", box), games.toLocaleString()); write($(".here", box), here.toLocaleString());
    write(state, l.problem ? "Needs a look" : l.linked ? "Linked" : "linked" in l ? "Not linked" : "");
    state.classList.toggle("bad", !!l.problem); state.classList.toggle("ok", !l.problem && !!l.linked);
    for (const which of ["first", "second"]) {
      const b = $("." + which, box), want = l[which];
      b.hidden = !want;
      if (!want) continue;
      write(b, want.text); b.onclick = want.act; b.disabled = !!want.off; b.classList.toggle("strong", !!want.strong);
      if (want.folds) { b.setAttribute("aria-expanded", unfolded === id); b.setAttribute("aria-controls", id + "-more"); }
    }
    $(".more", box).hidden = unfolded !== id && !(id === "ubisoft" && u.waiting);
  }
  $("#steam .off").hidden = s.connected; $("#steam .on").hidden = !s.connected;
  write($("#steam-linked"), checked(s));
  const profile = $("#steam-profile"), who = $("#steam-who");
  if (!s.here) profile.hidden = false;
  who.hidden = !s.here || !profile.hidden;
  if (who.dataset.name !== s.here) {
    who.dataset.name = s.here;
    who.replaceChildren("For ", el("b", {}, s.here), ", who uses Steam on this PC. ", el("button", { type: "button", className: "link", onclick: () => { profile.hidden = false; who.hidden = true; profile.focus(); } }, "Someone else?"));
  }
  $("#galaxy .off").hidden = !!lib.galaxy; $("#galaxy .on").hidden = !lib.galaxy; $("#galaxy-get").hidden = lib.here.includes("gog");
  $("#ubisoft .off").hidden = !u.waiting; $("#ubisoft .on").hidden = !u.connected || u.waiting; $("#ubisoft-stop").hidden = !u.connected || u.waiting;
  write($("#ubisoft-linked"), checked(u));

  const own = Object.values(lines).map(l => l.store), others = Object.keys(lib.stores).filter(st => count[st] && !own.includes(st));
  const notes = [...Object.keys(broken).filter(r => OTHERS[r]).map(r => `K.U.R.A. couldn't read ${OTHERS[r]}. Those games are shown as they were last time.`),
    lib.here.includes("ea") && !count.ea && "EA: open the EA app once and look at your library there. Then press Rescan here."].filter(Boolean);
  write($("#others-lead"), others.length ? `Nothing to link here. K.U.R.A. reads these from your PC${lib.galaxy ? " and from GOG Galaxy" : ""}.` : "Games from Epic, EA and other launchers show here as soon as they're on this PC.");
  $("#others").replaceChildren(...others.map(st => el("div", {}, el("b", {}, storeName(st)), el("span", {}, howMany(count[st][0], "game")), el("span", {}, st === "psn" ? "on the console" : `${count[st][1].toLocaleString()} installed`))));
  $("#others-notes").replaceChildren(...notes.map(text => el("p", { className: "problem" }, text)));
  const bad = Object.values(lines).filter(l => l.problem).length + notes.length, linked = Object.values(lines).filter(l => l.linked).length;
  return bad ? `${bad} ${bad === 1 ? "needs" : "need"} a look` : `${linked} of 3 linked`;
}

function drawRadar() {  // gives the words for the menu
  const r = lib.radar, on = r.on && r.state === "on", button = radarButton();
  write($("#radar-state"), !r.on ? "Switched off. K.U.R.A. works the same without it." : on ? "Connected. Its Twitch drops and prices show with your games."
    : r.starting ? "Starting. This can take a moment." : !r.state ? "Looking for it…" : r.here ? "It's on this PC, but closed. Start it to see drops and prices with your games."
    : "By the same maker: free games, deals and Twitch drops. When it runs on this PC, K.U.R.A. shows its drops and prices with your games.");
  if ($("#radar-button").textContent !== (button?.textContent || "")) $("#radar-button").replaceChildren(button || "");
  $("#radar-facts").hidden = !on; write($("#radar-drops"), String(r.drops)); write($("#radar-deals"), String(r.deals));
  return !r.on ? "Off" : on ? "Connected" : r.starting ? "Starting" : !r.state ? "Looking for it" : r.here ? "Closed" : "Not on this PC";
}

// ---------------------------------------------------------------- actions
const OWN_PAGE = { xbox: "The Xbox app" };  // this one shows the game's page, the others ask where to install
function areYouSure(does, name, ...why) {
  const box = $("#sure");
  $("#sure-title").textContent = `${does} ${name}?`;
  $(".why", box).replaceChildren(...why.map(line => el("p", {}, line)));
  $(".strong", box).textContent = does;
  box.showModal();
  if (does === "Uninstall") $("button[value='']", box).focus();  // so Enter alone never removes a game
  return new Promise(done => {  // not from the "close" event: that can come late, and answer the next question
    $("form", box).onsubmit = e => { e.preventDefault(); box.close(); done(e.submitter?.value === "yes"); };
    box.oncancel = () => done(false);  // Esc
  });
}
async function go(copy, does = action(copy), sure = false) {
  closeMenu();
  if (starting.has(copy.id)) return;
  const look = does === "look", install = does === "install" || look;
  starting.add(copy.id); draw();
  if (install && !look) asked = Date.now();
  try {
    const r = await ask(install ? "/api/install" : "/api/launch", { copy: copy.id, look, sure });
    if (r.ask) { starting.delete(copy.id); draw(); return await areYouSure("Install", r.name, "GOG Galaxy starts right away, in its usual folder and in the background. You stay in K.U.R.A.") && go(copy, does, true); }
    const where = OWN_PAGE[r.store];
    if (look) toast(`The Xbox app opens at ${r.name}. It says there if you can install it.`, { ms: 8000 });
    else if (r.library) toast(`The EA app opens your library. Find ${r.name} there and press Download. The button here changes when it starts.`, { ms: 12000 });
    else if (install && r.store === "ea") toast(`The EA app opens at ${r.name} and asks where to install it. That takes a few seconds. If it doesn't ask, press Download there.`, { ms: 12000 });
    else if (r.silent) toast(`GOG Galaxy hasn't answered yet. If ${r.name} doesn't start installing here in a minute, open GOG Galaxy to see why.`, { ms: 12000 });
    else if (install && sure) toast(`GOG Galaxy is installing ${r.name} in the background. The bar shows how far it is.`, { ms: 8000 });
    else if (install) toast((where ? `${where} opens at ${r.name}. Press Install there.` : `${storeName(r.store)} asks where to install ${r.name}.`) + " The button changes to Launch when it's done.", { ms: 8000 });
    else toast(r.installed ? `Starting ${r.name} through ${storeName(r.store)}` : `Opening ${r.name} in GOG Galaxy`);
    sync();
  } catch (e) {
    starting.delete(copy.id); draw();
    return toast(e.message, { problem: install ? "Not installed" : "Didn't start", get: e.get });
  }
  setTimeout(() => { starting.delete(copy.id); draw(); }, BUSY_MS);  // a second click would start it twice
}

// Who removes it, and what you'll see: before you say yes, and after
const REMOVES = {
  steam: ["Steam asks once more, then removes it.", n => `Steam asks if you're sure, then removes ${n}.`],
  epic: ["The Epic launcher removes it. It may ask once more.", n => `Epic takes over to remove ${n}.`],
  ubisoft: ["Ubisoft Connect removes it. It may ask once more.", n => `Ubisoft Connect takes over to remove ${n}.`],
  gog: ["The game's uninstaller starts right away. Windows may ask for permission.", n => `${n} is being removed.`],
  xbox: ["Windows opens its list of apps. Find the game there, press ⋯ next to it and choose Uninstall.", n => `Windows opens its list of apps. Find ${n} there, press ⋯ and choose Uninstall.`],
};
const OWN_WAY = ["Its own uninstaller opens and removes it.", n => `The uninstaller of ${n} opens.`];
async function uninstall(c) {
  closeMenu();
  const [before, after] = REMOVES[c.store] || OWN_WAY;
  try {
    const r = await ask("/api/uninstall", { copy: c.id });
    if (!await areYouSure("Uninstall", r.name, `This removes the ${storeName(c.store)} copy from this PC. ${before}`,
      "Your savegames can go with it. If you want to keep them, first check that the store also saves them online.")) return;
    await ask("/api/uninstall", { copy: c.id, sure: true });
    asked = Date.now();
    toast(`${after(r.name)} The button here changes when it's gone.`, { ms: 9000 });
    sync();
  } catch (e) { toast(e.message, { problem: "Not uninstalled", get: e.get }); }
}

async function mark(what, id, on) {
  const set = v => { const g = lib.games.find(g => g.id === id); if (g) g[{ hidden: "hidden", favourites: "favourite", not_interested: "dismissed", owned: "said_owned" }[what]] = v; draw(); };
  set(on);
  try { await ask("/api/mark", { what, id, on }); return true; }
  catch (e) { set(!on); toast(e.message, { problem: "Not saved" }); return false; }
}
async function own(g, on) {
  closeMenu();
  if (await mark("owned", g.id, on)) { await sync(true); toast(on ? `${g.name} is one of your games now.` : `${g.name} is back under Played on Xbox.`, { undo: () => own(g, !on) }); }
}
async function notInstalling(c) {
  closeMenu();
  try { await ask("/api/install/forget", { copy: c.id }); await sync(true); } catch (e) { toast(e.message); }
}
async function hide(g, on) {
  closeMenu();
  if (await mark("hidden", g.id, on)) toast(on ? `${g.name} is hidden.` : `${g.name} is back in your library.`, { undo: () => mark("hidden", g.id, !on) });
}

function openMenu(button, g, at = null) {
  const seen = !g.copies.some(c => action(c) === "galaxy") && g.copies.find(c => c.can_launch && action(c) === "install");  // GOG Galaxy knows this one too
  const words = { launch: "Launch from ", install: "Install from ", installing: "Installing from ", look: "See it on ", galaxy: "Show in Galaxy: ", console: "On " };
  const collect = ev => { ev.stopPropagation(); closeMenu(); lib.collections.length ? openCollections(button, g) : nameCollection(null, g); };
  const different = g.copies.filter((c, i) => g.copies.findIndex(o => o.store === c.store && action(o) === action(c) && plain(o.name) === plain(c.name)) === i);  // a store can list a game twice
  showMenu(button, [...(g.copies.length > 1 ? different : []).map(c => {
    const does = action(c);
    return el("button", { type: "button", disabled: !does || does === "installing" || does === "console", onclick: () => go(c) }, (words[does] || "Start it from ") + storeName(c.store),
      c.name !== g.name || does === "galaxy" ? el("small", {}, c.installed || does !== "galaxy" ? c.name : "Not installed") : null);
  }), ...(seen ? [el("button", { type: "button", onclick: () => go(seen, "galaxy") }, "Show in GOG Galaxy")] : []),
    ...g.copies.filter(c => action(c) === "installing" && !["steam", "epic", "ea", "gog", "ubisoft"].includes(c.store)).map(c => el("button", { type: "button", onclick: () => notInstalling(c) }, "It isn't installing")),
    g.copies.some(c => c.maybe) ? el("button", { type: "button", onclick: () => own(g, true) }, g.maybe ? "I own this" : "I own it on Xbox too") : g.said_owned ? el("button", { type: "button", onclick: () => own(g, false) }, "I don't own it on Xbox") : null,
    el("button", { type: "button", className: "apart", onclick: () => { closeMenu(); mark("favourites", g.id, !g.favourite); } }, g.favourite ? "Remove from favourites" : "Add to favourites"),
    el("button", { type: "button", onclick: collect }, "Collections…"),
    g.suggested || g.dismissed ? el("button", { type: "button", onclick: () => dismiss(g, !g.dismissed) }, g.dismissed ? "Suggest it again" : "Not interested") : null,
    el("button", { type: "button", onclick: () => hide(g, !g.hidden) }, g.hidden ? "Show in library again" : "Hide from library"),
    ...g.copies.filter(c => c.can_uninstall).map((c, i) => el("button", { type: "button", className: i ? "" : "apart", onclick: () => uninstall(c) }, `Uninstall from ${c.store === "xbox" ? "this PC" : storeName(c.store)}…`))], at);
}
function showMenu(button, items, at = null) {  // at: the click it opens at, else it hangs under the button
  const menu = $("#menu"), again = !menu.hidden && menu._for === button && !at;
  closeMenu();
  if (again) return;
  menu._for = button;
  menu.replaceChildren(...items.filter(Boolean));
  for (const b of menu.children) if (!b.hasAttribute("role")) b.setAttribute("role", "menuitem");
  menu.hidden = false;
  const r = at ? { left: at.clientX, right: at.clientX + menu.offsetWidth, top: at.clientY, bottom: at.clientY } : button.getBoundingClientRect(), below = r.bottom + 6 + menu.offsetHeight < innerHeight;
  menu.style.left = Math.max(8, Math.min(r.right - menu.offsetWidth, innerWidth - menu.offsetWidth - 8)) + scrollX + "px";
  menu.style.top = (below ? r.bottom + 6 : r.top - 6 - menu.offsetHeight) + scrollY + "px";
  $("button:enabled", menu)?.focus({ preventScroll: true });
}
function closeMenu() { $("#menu").hidden = true; }
addEventListener("click", e => { if (!$("#menu").contains(e.target)) closeMenu(); });

// ---------------------------------------------------------------- keeping up with the server
let timer, syncing = false, asked = 0;  // asked: when Install was pressed last
async function sync(now = false) {  // now: something was just changed here, so don't skip it
  clearTimeout(timer);
  while (now && syncing) await new Promise(r => setTimeout(r, 50));
  if (hidden || syncing) return;
  syncing = true;
  try {
    const s = await ask("/api/status");
    installs = s.installs;
    moveBars(); drawUpdate(s.update);
    if (s.rev !== lib.rev || s.scanning !== lib.scanning) {
      const news = s.rev !== lib.rev;
      const copies = () => lib.games.flatMap(g => g.copies.map(c => ({ ...c, game: g.name }))), busy = new Set(copies().filter(c => c.installing).map(c => c.id));
      lib = await ask("/api/library"); installs = lib.installs; draw();
      const done = busy.size ? copies().filter(c => c.installed && busy.has(c.id)) : [];
      if (done.length) toast(`${done.map(c => c.game).join(" and ")} is installed. You can press Launch now.`, { ms: 8000 });
      if (news && page.id && !now) await loadGame();
    }
  } catch { /* K.U.R.A. is closing or restarting: try again later */ }
  syncing = false;
  clearTimeout(timer);
  // quicker while something installs, or when a store was just asked to
  timer = setTimeout(sync, lib.scanning ? 700 : Object.keys(installs).length || update.job === "working" || lib.ubisoft.waiting || Date.now() - asked < 180000 ? 1500 : 4000);
}
let asleepAt = 0;  // how far down the page was
window.kuraHidden = (on, asleep = false) => {  // window.py calls this
  hidden = on;
  if (asleep && !document.body.hidden) { asleepAt = scrollY; document.body.hidden = true; }  // else the browser draws every cover once more as it hides
  if (on) return;
  const wasAsleep = document.body.hidden;
  document.body.hidden = false;
  draw(); sync();
  if (wasAsleep) scrollTo(0, asleepAt);
};
document.addEventListener("visibilitychange", () => { if (!document.hidden) sync(); });
addEventListener("focus", () => { if (page.id && page.dlc) loadGame(); });  // back from the store, where you may have chosen DLC

// ---------------------------------------------------------------- pages, keys and fields
let was = "", backTo = "library";    // where a game's page was opened from
const scrolls = { home: 0, library: 0 };
function route() {
  const [, kind, name] = location.hash.match(/^#\/(game|hunt)\/(.+)$/) || [];
  const id = name ? decodeURIComponent(name) : "";
  const now = kind || { "#/settings": "settings", "#/library": "library", "#/start": "start" }[location.hash] || "home";
  const from = was, inGame = from === "game" || from === "hunt";
  if (id && !inGame) backTo = was === "home" ? "home" : "library";
  for (const p of document.querySelectorAll(".page")) p.classList.toggle("on", p.id === now);
  for (const a of document.querySelectorAll(".tabs a")) { a.classList.toggle("on", a.dataset.page === (id ? "library" : now)); a.classList.contains("on") ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); }
  $("#rooms").hidden = now !== "library" && !id;
  $("#to-start").hidden = from !== "start";
  if (now === "start") startSig = "";
  else if (now !== "settings" && !settings.welcomed) { settings.welcomed = true; ask("/api/settings", { welcomed: true }).catch(() => {}); }  // you went in, so next time it starts with your games
  closeMenu();
  if (!id) { page.id = hunt.copy = ""; for (const p of ["#game", "#hunt"]) $(p).replaceChildren(); }
  const back = inGame && now === backTo;
  was = now;
  if (now === "hunt") {
    const g = lib.games.find(g => g.copies.some(c => c.id === id)), gid = g ? g.id : id;
    if (page.id !== gid) Object.assign(page, FRESH_PAGE, { id: gid });
    Object.assign(page, { store: id, full: true });  // on the way back you see the list this came from
    openHunt(id);
  } else if (id) openGame(id, from === "hunt" && page.id === id);
  if (now === "settings") showPart(...going || []);
  going = null;
  draw();
  scrollTo(0, back ? scrolls[now] : 0);  // back to where you were
  if (from === "hunt" && now === "game") $("#all-trophies")?.scrollIntoView({ block: "start" });
  overHero();
}
// On Home the top bar lies over the picture until you scroll
const overHero = () => document.body.classList.toggle("over", was === "home" && !$("#home .stage").hidden && scrollY < 140);
addEventListener("scroll", () => { $("#to-top").hidden = scrollY < innerHeight; if (was in scrolls && shows(was)) scrolls[was] = scrollY; overHero(); }, { passive: true });
addEventListener("hashchange", route);
addEventListener("keydown", e => {
  if (e.key === "Escape") {
    if (!$("#menu").hidden) { closeMenu(); $("#menu")._for.focus(); }
    else if (page.id && !$("#naming").open) location.hash = shows("hunt") ? "#/game/" + encodeURIComponent(page.id) : "#/" + backTo;
    else if (view.search) { $("#search").value = ""; setView({ search: "" }); }
  } else if ((e.ctrlKey && e.key.toLowerCase() === "f") || (e.key === "/" && !/INPUT|SELECT/.test(document.activeElement.tagName))) {
    e.preventDefault(); $("#search").focus(); $("#search").select();
  }
});
$("#to-top").onclick = () => { scrollTo(0, 0); $("#to-top").blur(); };
// The filters stay right under the top bar, however high that is
new ResizeObserver(([bar]) => document.documentElement.style.setProperty("--top", `${bar.target.offsetHeight}px`)).observe($(".top"));
$("#search").oninput = e => { setView({ ...FRESH, sort: view.sort, search: e.target.value }); if (!shows("library")) location.hash = "#/library"; };  // it searches everything
for (const key of ["store", "kind", "sort"]) $("#" + key).onchange = e => setView({ [key]: e.target.value });
$("#clear").onclick = () => setView({ ...FRESH, sort: view.sort });
$("#hide-side").onclick = () => { side.away = !side.away; localStorage.away = +side.away; side.sig = ""; drawSide(); };
const size = $("#size"), resize = () => $("#grid").style.setProperty("--size", size.value + "px");
size.value = localStorage.size || 158; resize();
size.oninput = () => { localStorage.size = size.value; resize(); };
$("#naming .cancel").onclick = () => $("#naming").close();
$("#rescan").onclick = async () => { try { await ask("/api/rescan", {}); lib.scanning = true; drawStatus(); setTimeout(sync, 300); } catch (e) { toast(e.message); } };
for (const box of document.querySelectorAll("[data-setting]")) box.onchange = async () => {
  try { settings = await ask("/api/settings", { [box.dataset.setting]: box.checked }); } catch (e) { toast(e.message); }
  drawSettings();
};

$("#steam form").onsubmit = async e => {
  e.preventDefault();
  const button = $("#steam form [type=submit]"), problem = $("#steam form .problem");
  button.disabled = true; button.textContent = "Asking Steam…"; problem.hidden = true;
  try {
    await ask("/api/steam/connect", { key: $("#steam-key").value, profile: $("#steam-profile").value });
    $("#steam-key").value = "";
    unfolded = "";
    toast("Steam is linked.");
    await sync();
  } catch (err) { problem.textContent = err.message; problem.hidden = false; }
  button.disabled = false; button.textContent = "Link";
};
$("#steam-stop").onclick = async () => {
  unfolded = "";
  try { await ask("/api/steam/disconnect", {}); toast("Steam is unlinked and the key is deleted."); await sync(); }
  catch (e) { toast(e.message, { problem: "Not done" }); }
};

async function signInToUbisoft() {
  try { await ask("/api/ubisoft/connect", {}); await sync(true); } catch (e) { toast(e.message, { problem: "Not opened" }); }
}
$("#ubisoft-stop").onclick = async () => {
  unfolded = "";
  try { await ask("/api/ubisoft/disconnect", {}); toast("Ubisoft is unlinked and the sign-in is deleted."); await sync(true); }
  catch (e) { toast(e.message, { problem: "Not done" }); }
};

$("#open-folder").onclick = async () => { try { await ask("/api/folder", {}); } catch (e) { toast(e.message, { problem: "Not opened" }); } };

if (!settings.welcomed && !location.hash) history.replaceState(null, "", "#/start");
route(); sync();
