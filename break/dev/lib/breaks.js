// Breaks: the standalone Break page's saved breaks, kept in this browser (localStorage "bk:breaks"). It starts as a copy of
// the widget's lib/breaks.js (v14), and differs in one way: a box is remembered by its set and its product, not by the
// product's name alone, so a break can mix sets.
//
// A break is one configuration: a name, its boxes (a count and a box price per product), Other costs and Target profit (flat
// amounts), Fees (a percentage of what the spots sell for), its type (team or player), and its custom spots, which are lists
// of players, and the spots taken out of it, whose share the others take on. A box price that's never typed over follows the
// set's Products.Box_Price, when that's public.
//
// The boxes and Other costs are what the break costs. Its total is what the spots have to sell for to pay that, the target
// profit and the fees on those sales: (cost + profit) / (1 - fees). Break even is the same without the profit.
//
// Breaks change only in edit mode: edit() or create() starts a draft, which the page shows and every setter below
// changes; save() keeps it and cancel() drops it. An unfinished draft is stored too, so it comes back after a reload.
//
// Each window has its own break shown and its own draft, so two can be open side by side. Which ones they are is in that
// window's sessionStorage ("bk:window"); the breaks and the drafts themselves are shared. Two windows on one break show the
// same thing, its draft included. A new window opens the break changed last, or a draft whose window was closed: a window
// holds a lock on its draft, so one that isn't held has been left.
//
// Codes: Export copies a BK3: code. Import also takes the widget's BK2: and BK1: codes, whose boxes are then looked up in
// the set the code came from.
//
// A page uses it like this:
//   await Breaks.claim()   first: takes up a draft that was left
//   Breaks.mount({ doc, title, products, enabled, changed, toast })   once its data has loaded
//     doc(): this doc's id; title(): the set's name; products(): [{ id, key, name, docPrice }];
//     enabled(): whether the Break tab is available; alone(name): a player's team when she's the only one of it in the break, else null;
//     ended(name, now): a spot left with one player gave way to hers; changed(): a break changed (redraw);
//   The break shown (the draft while editing, else the current break):
//     Breaks.type() → 'team' | 'player';  Breaks.name() / Breaks.label();  Breaks.spots() → [{ id, name, color, players }]
//     Breaks.line(id) → { qty, price, edited }   price: the typed price, else the doc's (null = none)
//     Breaks.other() / Breaks.goal() / Breaks.fee()   Other costs, Target profit and the Fees percentage (null = none)
//     Breaks.lost() → [{ key, name, qty }]   counted boxes whose product isn't in the sets (renamed or removed there)
//     Breaks.waiting() → [{ key, name, qty, bad }]   counted boxes whose set's products haven't arrived; bad: couldn't be read
//     Breaks.docs() → the documents of the sets its boxes come from
//     Breaks.total() → { price, even, boxes, missing, lost, wait, boxCost, fees }   price: the total, and even: break even, as
//       above; a box with no price counts as $0; null when nothing is priced, and while any box is lost or waiting, so that a
//       total never leaves one out (lost, wait: how many). boxCost and fees: those parts in dollars. missing: how many
//       counted boxes have no price
//   Edit mode: Breaks.editing(), edit(), create(), save(), cancel(), dirty(), isNew()
//     setName, setType, setQty(id, n), setPrice(id, n|null), setOther(n|null), setGoal(n|null), setFee(pct|null), remove(id)
//     replaceLost(key, id), removeLost(key)
//     takeOut(names), putIn(name)   spots out of the break and back in;  Breaks.out() → their names, removed(id) → another break's
//     addSpot(name, players), addSpots([{ name, players }], ids of spots to drop first), renameSpot(id, name), deleteSpot(id),
//     addPlayers(id, names) moves players to a spot that's there, removePlayers(names)
//   The list: Breaks.list() → [{ id, label, type, boxes, price, even, at, sets, spots }], currentId(), pick(id), duplicate(id), destroy(id)
//     price: its total (null while a box is lost or waiting); even: break even, null without a target profit; sets: the names of the sets its boxes come from;
//     spots: what its spots are made from, { docs, products, type, custom, out }: its sets, the ids of its counted products, and its
//     type, custom spots and spots taken out;  failed: the names of those whose products couldn't be read
(function () {
  const KEY = 'bk:breaks', MINE = 'bk:window';
  const COLORS = ['#7048E8', '#D6336C', '#1C7ED6', '#F08C00', '#2B8A3E', '#0C8599'];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  const num = (x) => { const n = Number(x); return x != null && x !== '' && Number.isFinite(n) && n >= 0 ? n : null; };
  const pct = (x) => { const n = num(x); return n ? Math.min(90, Math.round(n * 100) / 100) : null; };
  const money = (x) => x >= 100 ? '$' + Math.round(x).toLocaleString('en-US') : '$' + x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  let seq = 0;
  const newId = (p) => p + Date.now().toString(36) + (seq++).toString(36);

  // ---------- storage ----------
  // { sets: { <doc id>: { name: set name, current: break id, drafts: [break], draft: break | null, list: [break] } } }.
  // current: the one shown by the window that saved last. draft: the last of drafts, for versions up to v10, which keep one.
  // In memory, current is this window's, and mine is the id of its draft. In sessionStorage: { <doc id>: { current, mine } }.
  // A break is
  // { id, name, type, boxes: { <set and product, normalized>: { qty, price, name } }, other, goal, fee, at, spots: [{ id, name, color, players }], out: [spot name] }
  // goal: the target profit, 0 for none. A break saved before v7 has no goal: its profit was in Other costs, so that moves here.
  // at: when it was last saved. Breaks from before Dec 23 don't have it; their id says when they were made (madeAt).
  function clean(b) {
    const boxes = {};
    for (const [k, x] of Object.entries(b && b.boxes || {})) {
      const qty = Math.max(0, Math.min(99, Math.round(Number(x && x.qty) || 0))), price = num(x && x.price);
      // name: the product's own, to show if it can't be found later.
      const name = String(x && x.name || '').trim().slice(0, 80);
      if (qty || price != null) boxes[norm(k)] = { qty, ...(price != null ? { price } : {}), ...(name ? { name } : {}) };
    }
    const old = !(b && b.goal != null), other = old ? null : num(b.other), goal = num(old ? b && b.other : b.goal) || 0, fee = pct(b && b.fee), taken = new Set(), spots = [];
    for (const s of Array.isArray(b && b.spots) ? b.spots : []) {
      const name = String(s && s.name || '').trim().slice(0, 40);
      const players = (Array.isArray(s && s.players) ? s.players : []).map((p) => String(p).trim()).filter((p) => { const k = norm(p); if (!k || taken.has(k)) return false; taken.add(k); return true; });
      if (name && players.length) spots.push({ id: String(s.id || newId('sp')), name, color: /^#[0-9a-f]{6}$/i.test(s.color) ? s.color : COLORS[spots.length % COLORS.length], players });
    }
    const out = [...new Set((Array.isArray(b && b.out) ? b.out : []).map((x) => String(x).trim().slice(0, 80)).filter(Boolean))];
    return { id: String(b && b.id || newId('bk')), name: String(b && b.name || '').trim().slice(0, 60), type: b && b.type === 'player' ? 'player' : 'team', boxes, ...(other ? { other } : {}), goal, ...(fee ? { fee } : {}), ...(num(b && b.at) ? { at: num(b.at) } : {}), spots, ...(out.length ? { out } : {}) };
  }
  const cleanSet = (s) => {
    const list = (Array.isArray(s && s.list) ? s.list : []).map(clean);
    const drafts = (Array.isArray(s && s.drafts) ? s.drafts : s && s.draft ? [s.draft] : []).filter(Boolean).map(clean);
    return { name: String(s && s.name || '').slice(0, 120), current: list.some((b) => b.id === (s && s.current)) ? s.current : null, mine: null, drafts, list };
  };
  function load() {
    let raw; try { raw = JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch (e) { raw = {}; }
    const sets = {};
    for (const [d, s] of Object.entries(raw.sets || {})) sets[d] = cleanSet(s);
    return { sets };
  }
  // What this window shows, over what was read. A break or a draft that's gone isn't shown.
  function keepMine(b, mine) {
    for (const [d, s] of Object.entries(b.sets)) {
      const m = mine[d]; if (!m) continue;
      s.current = s.list.some((x) => x.id === m.current) ? m.current : null;
      s.mine = s.drafts.some((x) => x.id === m.mine) ? m.mine : null;
    }
    return b;
  }
  const mineOf = (b) => Object.fromEntries(Object.entries(b.sets).map(([d, s]) => [d, { current: s.current, mine: s.mine }]));
  const stored = () => { try { return JSON.parse(sessionStorage.getItem(MINE) || 'null'); } catch (e) { return null; } };
  const saveMine = () => { try { sessionStorage.setItem(MINE, JSON.stringify(mineOf(B))); } catch (e) {} hold(); };
  const was = stored();
  let B = keepMine(load(), was || {});
  function save() {
    const sets = Object.fromEntries(Object.entries(B.sets).map(([d, { mine, ...s }]) => [d, { ...s, draft: s.drafts.at(-1) || null }]));
    try { localStorage.setItem(KEY, JSON.stringify({ sets })); } catch (e) {}
    saveMine();
  }
  // The lock on this window's draft. Windows on the same draft share it, and the browser lets go when a window closes.
  const lockOf = (id) => 'brt:draft:' + (Channel.dev ? 'dev:' : '') + id;
  let held = null, letGo = null;
  function hold() {
    const s = Object.values(B.sets).find((x) => x.mine), id = s ? s.mine : null;
    if (id === held || !navigator.locks) return;
    if (letGo) letGo();
    held = id; letGo = null;
    if (id) { const until = new Promise((done) => { letGo = done; }); navigator.locks.request(lockOf(id), { mode: 'shared' }, () => until).catch(() => {}); }
  }
  // A new window takes up the last draft that no window has open.
  async function claim() {
    if (!was) {
      let names = []; try { names = (await navigator.locks.query()).held.map((l) => l.name); } catch (e) {}
      for (const s of Object.values(B.sets)) { const left = s.drafts.filter((b) => !names.includes(lockOf(b.id))); if (left.length) s.mine = left.at(-1).id; }
    }
    saveMine();
  }

  let host = null;
  const NONE = { id: null, name: '', type: 'team', boxes: {}, spots: [] };
  const docKey = () => String(host && host.doc() || 'local');
  const none = () => ({ name: '', current: null, mine: null, drafts: [], list: [] });
  const set = () => B.sets[docKey()] || none();
  const own = () => (B.sets[docKey()] = B.sets[docKey()] || none());
  const current = () => set().list.find((b) => b.id === set().current) || null;
  const draft = () => set().drafts.find((b) => b.id === set().mine) || null;
  const editing = () => !!draft();
  const work = () => draft() || current() || NONE;
  const products = () => host ? host.products() : [];
  const prod = (id) => products().find((p) => p.id === id);
  function commit() { const s = own(); s.name = host.title() || s.name || ''; save(); host.changed(); }
  // Change the draft. Outside edit mode nothing changes.
  function edit(f) { if (!editing()) return; f(draft()); commit(); }

  // ---------- the break shown ----------
  function lineOf(b, p) {
    const x = b.boxes[p.key] || {}, edited = x.price != null;
    return { qty: x.qty || 0, price: edited ? x.price : num(p.docPrice) || null, edited };
  }
  // Counted boxes with no matching product. When their set has arrived, they stay in the break until they're replaced or
  // removed; until then nothing can be said about them.
  function unmatched(b) {
    const known = new Set(products().map((p) => p.key));
    return Object.entries(b.boxes).filter(([k, x]) => x.qty && !known.has(k)).map(([key, x]) => ({ key, name: x.name || Sets.nameOf(key), qty: x.qty, state: Sets.keyState(key) }));
  }
  const lostOf = (b) => unmatched(b).filter((x) => x.state === 'ok' || x.state === 'gone');
  const waitingOf = (b) => unmatched(b).filter((x) => x.state === 'wait' || x.state === 'bad').map((x) => ({ ...x, bad: x.state === 'bad' }));
  const failedOf = (b) => { const bad = waitingOf(b).filter((x) => x.bad); return !bad.length ? [] : Sets.state([]) === 'bad' ? Sets.failed() : Sets.named(bad.map((x) => x.key)); };
  // The sets a break's boxes come from. A lost box needs nothing from its set.
  function docsOf(b) {
    const lost = new Set(lostOf(b).map((x) => x.key));
    return [...new Set(Object.keys(b.boxes).filter((k) => b.boxes[k].qty && !lost.has(k)).map(Sets.docOf).filter(Boolean))].sort();
  }
  function totalOf(b) {
    const count = (l) => l.reduce((n, x) => n + x.qty, 0), lost = count(lostOf(b)), wait = count(waitingOf(b));
    let price = 0, boxes = lost + wait, missing = 0;
    for (const p of products()) {
      const l = lineOf(b, p); if (!l.qty) continue;
      boxes += l.qty;
      if (l.price != null) price += l.qty * l.price; else missing += l.qty;
    }
    const boxCost = price;
    const cost = price + (b.other || 0), keep = 1 - (b.fee || 0) / 100, cents = (x) => Math.round(x * 100) / 100;
    price = cents((cost + (b.goal || 0)) / keep);
    // A counted box with no price counts as $0 (decided Dec 17); missing still says how many there are.
    const known = price > 0 && !lost && !wait;
    return { price: known ? price : null, even: known ? cents(cost / keep) : null, boxes, missing, lost, wait, boxCost, fees: cents(price * (1 - keep)) };
  }
  const boxLabel = (b) => [...products().map((p) => [lineOf(b, p).qty, p.name]), ...unmatched(b).map((x) => [x.qty, x.name])].filter(([q]) => q).map(([q, n]) => `${q} ${n}`).join(' + ') || 'Break';
  const labelOf = (b) => b.name || boxLabel(b);
  const line = (id) => { const p = prod(id); return p ? lineOf(work(), p) : { qty: 0, price: null, edited: false }; };
  const box = (id, f) => { const p = prod(id); if (p) edit((d) => { const k = p.key, x = d.boxes[k] || { qty: 0 }; x.name = p.name; f(x); if (x.qty || x.price != null) d.boxes[k] = x; else delete d.boxes[k]; }); };
  const setQty = (id, n) => box(id, (x) => { x.qty = Math.max(0, Math.min(99, n)); });
  // A typed price is kept even when it matches the doc's; an empty one goes back to the doc's price.
  const setPrice = (id, n) => box(id, (x) => { if (n == null) delete x.price; else x.price = n; });
  const remove = (id) => box(id, (x) => { x.qty = 0; delete x.price; });
  const removeLost = (key) => edit((d) => { delete d.boxes[key]; });
  // The product takes the lost box's count and typed price.
  const replaceLost = (key, id) => { const p = prod(id); if (p) edit((d) => { const x = d.boxes[key]; if (!x) return; delete d.boxes[key]; d.boxes[p.key] = { ...x, name: p.name }; }); };
  const setOther = (n) => edit((d) => { if (n) d.other = n; else delete d.other; });
  const setGoal = (n) => edit((d) => { d.goal = n || 0; });
  const setFee = (n) => edit((d) => { const f = pct(n); if (f) d.fee = f; else delete d.fee; });
  const setName = (v) => edit((d) => { d.name = String(v || '').slice(0, 60); });
  const setType = (t) => edit((d) => { d.type = t === 'player' ? 'player' : 'team'; });

  // ---------- custom spots ----------
  // Take players out of the draft's spots; a spot left with none is gone. One left with one player ends too: she has her own spot
  // in a player break, her team's when she's its only player, and else one named after her, as Split gives.
  function release(d, names) {
    const ks = new Set(names.map(norm));
    for (const s of d.spots) {
      const had = s.players.length, name = s.name;
      s.players = s.players.filter((p) => !ks.has(norm(p)));
      // A spot named after a player who just left it would share her own spot's name.
      if (ks.has(norm(s.name))) s.name = (s.name + ' (custom)').slice(0, 40);
      if (had < 2 || had === s.players.length || s.players.length !== 1) continue;
      const [p] = s.players, used = (x) => d.spots.some((y) => y !== s && norm(y.name) === norm(x)); let to = p, n = 2;
      const home = d.type === 'player' ? p : host.alone(p); if (home) s.players = [];
      while (!home && used(to)) to = `${p} (${n++})`;
      s.name = home || to.slice(0, 40); outs(d, (l) => l.flatMap((x) => x !== name ? [x] : home ? [] : [s.name])); host.ended(name, s.name);
    }
    d.spots = d.spots.filter((s) => s.players.length);
  }
  // A spot out of the break is known by its name, so it follows a custom spot's.
  const outs = (d, f) => { const l = f(d.out || []); if (l.length) d.out = l; else delete d.out; };
  const takeOut = (names) => edit((d) => outs(d, (l) => [...new Set([...l, ...names])]));
  const putIn = (name) => edit((d) => outs(d, (l) => l.filter((x) => x !== name)));
  // Several spots made at once are one change.
  function addSpots(list, drop = []) {
    edit((d) => {
      d.spots = d.spots.filter((s) => !drop.includes(s.id));
      release(d, list.flatMap((x) => x.players));
      for (const { name, players } of list) {
        const color = COLORS.find((c) => !d.spots.some((s) => s.color === c)) || COLORS[d.spots.length % COLORS.length];
        outs(d, (l) => l.filter((x) => x !== name));
        d.spots.push({ id: newId('sp'), name: String(name).trim().slice(0, 40), color, players: [...players] });
      }
    });
  }
  const addSpot = (name, players) => addSpots([{ name, players }]);
  const renameSpot = (id, name) => edit((d) => { const s = d.spots.find((x) => x.id === id); if (!s) return; const to = String(name).trim().slice(0, 40); outs(d, (l) => l.map((x) => x === s.name ? to : x)); s.name = to; });
  const deleteSpot = (id) => edit((d) => { const s = d.spots.find((x) => x.id === id); if (s) outs(d, (l) => l.filter((x) => x !== s.name)); d.spots = d.spots.filter((x) => x.id !== id); });
  // Players moved to a spot that's there, which keeps its name, color and place.
  const addPlayers = (id, names) => edit((d) => {
    const s = d.spots.find((x) => x.id === id); if (!s) return;
    const has = new Set(s.players.map(norm)), more = names.filter((p) => !has.has(norm(p)));
    release(d, more); s.players.push(...more);
  });
  const removePlayers = (names) => edit((d) => release(d, names));

  // ---------- edit mode and the list ----------
  const copy = (b) => structuredClone(b);
  // A break that already has a draft goes on with that one.
  function start(d) { const s = own(); if (!s.drafts.some((b) => b.id === d.id)) s.drafts.push(d); s.mine = d.id; commit(); }
  const drop = (s, id) => { s.drafts = s.drafts.filter((b) => b.id !== id); if (s.mine === id) s.mine = null; };
  const beginEdit = () => { const c = current(); if (c && !editing()) start(copy(c)); };
  const create = () => { if (!editing()) start(clean({ goal: 0, type: current() ? current().type : 'team' })); };
  const saved = (d) => set().list.find((b) => b.id === d.id);
  const isNew = () => editing() && !saved(draft());
  const same = (a, b) => JSON.stringify(clean(a)) === JSON.stringify(clean(b));
  // Whether the draft differs from its saved break (or, for a new one, holds anything yet).
  function dirty() {
    if (!editing()) return false;
    const d = draft(), b = saved(d);
    return b ? !same(d, b) : !!(d.name || Object.keys(d.boxes).length || d.other || d.goal || d.fee || d.spots.length);
  }
  function saveDraft() {
    if (!editing()) return;
    const s = own(), d = clean(draft()), i = s.list.findIndex((b) => b.id === d.id);
    if (i < 0) s.list.push(d); else s.list[i] = d;
    d.at = Date.now();
    s.current = d.id; drop(s, d.id);
    commit();
  }
  const cancel = () => { if (editing()) { drop(own(), draft().id); commit(); } };
  // null: no break is shown.
  const pick = (id) => { if (!editing() && (id === null || set().list.some((b) => b.id === id))) { own().current = id; commit(); } };
  // A copy of a break, opened for editing. It joins the list once saved.
  const duplicate = (id) => { const c = set().list.find((b) => b.id === id); if (c && !editing()) start({ ...copy(c), id: newId('bk'), name: (labelOf(c) + ' copy').slice(0, 60) }); };
  function destroy(id) {
    const s = own();
    s.list = s.list.filter((b) => b.id !== id);
    drop(s, id);
    if (!s.list.some((b) => b.id === s.current)) s.current = null;
    commit();
  }
  function madeAt(id) { const m = /^bk([0-9a-z]{8})/.exec(id), t = m ? parseInt(m[1], 36) : 0; return t > Date.UTC(2026, 0) && t <= Date.now() ? t : null; }
  const list = () => set().list.map((b) => { const t = totalOf(b); return { id: b.id, label: labelOf(b), type: b.type, boxes: t.boxes, price: t.lost || t.wait ? null : t.price || 0, even: b.goal ? t.even : null, failed: failedOf(b), at: b.at || madeAt(b.id), sets: Sets.named(Object.keys(b.boxes).filter((k) => b.boxes[k].qty)),
    spots: { docs: docsOf(b), products: products().filter((p) => lineOf(b, p).qty).map((p) => p.id), type: b.type, custom: b.spots, out: b.out || [] } }; });

  // ---------- share codes ----------
  // "BK3:" + base64 JSON: [{ d: 'mix', n, b: [{ n: break name, t: type, b: [[set and product, count, typed price or null, name]],
  // o: other, g: target profit, f: fee %, r: spots out of the break, s: [[spot name, [players], color]] }] }]. One break at a time.
  function exportCode() {
    const b = current(); if (!b) return '';
    const x = { n: b.name, t: b.type, b: Object.entries(b.boxes).map(([k, v]) => [k, v.qty, v.price ?? null, ...(v.name ? [v.name] : [])]), ...(b.other ? { o: b.other } : {}), g: b.goal || 0, ...(b.fee ? { f: b.fee } : {}), ...(b.out ? { r: b.out } : {}), s: b.spots.map((s) => [s.name, s.players, s.color]) };
    return 'BK3:' + btoa(unescape(encodeURIComponent(JSON.stringify([{ d: docKey(), n: set().name, b: [x] }]))));
  }
  function parseCode(code) {
    const v = String(code).trim(), old = /^BK1:/i.test(v);
    let data;
    try { data = JSON.parse(decodeURIComponent(escape(atob(v.replace(/^BK[123]:/i, ''))))); } catch (e) { return null; }
    if (!Array.isArray(data)) return null;
    const boxesOf = (l) => Object.fromEntries((Array.isArray(l) ? l : []).filter(Array.isArray).map((r) => [r[0], { qty: r[1], price: r[2], name: r[3] }]));
    const out = [];
    for (const x of data) {
      if (!x || !x.d) continue;
      for (const y of old ? [{ b: x.b, o: x.o }] : Array.isArray(x.b) ? x.b : []) {
        const b = clean({ name: y.n, type: y.t, boxes: boxesOf(y.b), other: y.o, goal: y.g, fee: y.f, out: y.r, spots: (Array.isArray(y.s) ? y.s : []).filter(Array.isArray).map((s) => ({ name: s[0], players: s[1], color: s[2] })) });
        if (Object.keys(b.boxes).length || b.other || b.goal || b.spots.length) out.push([String(x.d), String(x.n || ''), b]);
      }
    }
    return out;
  }
  // Import a code (from the Import box, shared/teams.js): each break joins its set's list. Returns true
  // when it did.
  function importCode(code) {
    const got = parseCode(code);
    if (!got) { host.toast('Unrecognized code'); return false; }
    if (!got.length) { host.toast('Empty code'); return false; }
    // A set's own code names its boxes and its set in ways that need the list of sets.
    if (got.some(([d]) => d !== docKey()) && Sets.state([]) !== 'ok') { host.toast(Sets.state([]) === 'bad' ? 'Loading failed: Checklists' : 'Loading…'); return false; }
    for (const [d, , b] of got) {
      // From a set's own Break page: its boxes are named within that set.
      if (d !== docKey()) b.boxes = Object.fromEntries(Object.entries(b.boxes).map(([k, x]) => [Sets.keyOf(d, k), x]));
      const s = own();
      s.list.push(b); s.current = b.id;
    }
    // It's shown, in place of a run or a list.
    if (host.imported) host.imported();
    commit();
    host.toast(`Imported ${got.length} break${got.length === 1 ? '' : 's'}`);
    return true;
  }

  function mount(h) {
    host = h;
    own(); saveMine();
    // Another window changed a break: pick it up. The page is redrawn only when what it shows has changed, so that whatever
    // is being typed or chosen here stays.
    const shown = () => JSON.stringify([editing(), set().current, clean(work())]);
    window.addEventListener('storage', (e) => {
      if (e.key !== KEY) return;
      const before = shown(), there = work().id || window.Runs.active();
      B = keepMine(load(), mineOf(B)); saveMine();
      if (!there || BreakNav.page() || shown() !== before) host.changed();
    });
  }

  window.Breaks = { claim, mount, type: () => work().type, name: () => work().name, label: () => labelOf(work()), boxLabel: () => boxLabel(work()), spots: () => work().spots, id: () => work().id,
    line, setQty, setPrice, setOther, setGoal, setFee, setName, setType, other: () => work().other || null, goal: () => work().goal || null, fee: () => work().fee || null, total: () => totalOf(work()), remove, lost: () => lostOf(work()), waiting: () => waitingOf(work()), docs: () => docsOf(work()), removeLost, replaceLost,
    takeOut, putIn, out: () => work().out || [], removed: (id) => (set().list.find((b) => b.id === id) || {}).out || [], addSpot, addSpots, renameSpot, deleteSpot, addPlayers, removePlayers,
    editing, edit: beginEdit, create, save: saveDraft, cancel, dirty, isNew, list, currentId: () => set().current, pick, duplicate, destroy,
    exportCode, importCode, ready: () => !!host };
})();
