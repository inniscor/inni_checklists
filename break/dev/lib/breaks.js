// Breaks: the standalone Break page's saved breaks, kept in this browser (localStorage "bk:breaks"). It starts as a copy of
// the widget's lib/breaks.js (v14), and differs in one way: a box is remembered by its set and its product, not by the
// product's name alone, so a break can mix sets.
//
// A break is one configuration: a name, its boxes (a count and a box price per product), Other costs (a flat amount) and
// Fees (a percentage on top), its type (team or player), and its custom spots, which are lists of players. A box price
// that's never typed over follows the set's Products.Box_Price, when that's public.
//
// Breaks change only in edit mode: edit() or create() starts a draft, which the page shows and every setter below
// changes; save() keeps it and cancel() drops it. An unfinished draft is stored too, so it comes back after a reload.
//
// Codes: Export copies a BK3: code. Import also takes the widget's BK2: and BK1: codes, whose boxes are then looked up in
// the set the code came from.
//
// A page uses it like this:
//   Breaks.mount({ doc, title, products, enabled, changed, toast, section })   once its data has loaded
//     doc(): this doc's id; title(): the set's name; products(): [{ id, key, name, docPrice }];
//     enabled(): whether the Break tab is available; changed(): a break changed (redraw);
//     section: false leaves Customize without its Break section
//   The break shown (the draft while editing, else the current break):
//     Breaks.type() → 'team' | 'player';  Breaks.name() / Breaks.label();  Breaks.spots() → [{ id, name, color, players }]
//     Breaks.line(id) → { qty, price, edited }   price: the typed price, else the doc's (null = none)
//     Breaks.other() / Breaks.fee()   the flat Other costs and the Fees percentage (null = none)
//     Breaks.lost() → [{ key, name, qty }]   counted boxes whose product isn't in the sets (renamed or removed there)
//     Breaks.waiting() → [{ key, name, qty, bad }]   counted boxes whose set's products haven't arrived; bad: couldn't be read
//     Breaks.docs() → the documents of the sets its boxes come from
//     Breaks.total() → { price, boxes, missing, lost, boxCost, fees }   price: (boxes + Other costs) + Fees, a percentage of
//       that sum; a box with no price counts as $0; null when nothing is priced, and
//       while any box is lost or waiting, so that a total never leaves one out (lost, wait: how many). boxCost and fees: those parts in
//       dollars. missing: how many counted boxes have no price
//   Edit mode: Breaks.editing(), edit(), create(), save(), cancel(), dirty(), isNew()
//     setName, setType, setQty(id, n), setPrice(id, n|null), setOther(n|null), setFee(pct|null), remove(id)
//     replaceLost(key, id), removeLost(key)
//     addSpot(name, players), addSpots([{ name, players }], ids of spots to drop first), renameSpot(id, name), deleteSpot(id), removePlayers(names)
//   The list: Breaks.list() → [{ id, label, type, boxes, price, at, sets }], currentId(), pick(id), duplicate(id), destroy(id)
//     price: its total (null while a box is lost or waiting); sets: the names of the sets its boxes come from;
//     failed: the names of those whose products couldn't be read
//   Breaks.refresh()   the sets have changed: the Customize drawer's total follows
(function () {
  const KEY = 'bk:breaks';
  const COLORS = ['#7048E8', '#D6336C', '#1C7ED6', '#F08C00', '#2B8A3E', '#0C8599'];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  const num = (x) => { const n = Number(x); return x != null && x !== '' && Number.isFinite(n) && n >= 0 ? n : null; };
  const pct = (x) => { const n = num(x); return n ? Math.min(100, Math.round(n * 100) / 100) : null; };
  const money = (x) => x >= 100 ? '$' + Math.round(x).toLocaleString('en-US') : '$' + x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  let seq = 0;
  const newId = (p) => p + Date.now().toString(36) + (seq++).toString(36);

  // ---------- storage ----------
  // { sets: { <doc id>: { name: set name, current: break id, draft: break | null, list: [break] } } }, a break being
  // { id, name, type, boxes: { <set and product, normalized>: { qty, price, name } }, other, fee, at, spots: [{ id, name, color, players }] }
  // at: when it was last saved. Breaks from before Dec 23 don't have it; their id says when they were made (madeAt).
  function clean(b) {
    const boxes = {};
    for (const [k, x] of Object.entries(b && b.boxes || {})) {
      const qty = Math.max(0, Math.min(99, Math.round(Number(x && x.qty) || 0))), price = num(x && x.price);
      // name: the product's own, to show if it can't be found later.
      const name = String(x && x.name || '').trim().slice(0, 80);
      if (qty || price != null) boxes[norm(k)] = { qty, ...(price != null ? { price } : {}), ...(name ? { name } : {}) };
    }
    const other = num(b && b.other), fee = pct(b && b.fee), taken = new Set(), spots = [];
    for (const s of Array.isArray(b && b.spots) ? b.spots : []) {
      const name = String(s && s.name || '').trim().slice(0, 40);
      const players = (Array.isArray(s && s.players) ? s.players : []).map((p) => String(p).trim()).filter((p) => { const k = norm(p); if (!k || taken.has(k)) return false; taken.add(k); return true; });
      if (name && players.length) spots.push({ id: String(s.id || newId('sp')), name, color: /^#[0-9a-f]{6}$/i.test(s.color) ? s.color : COLORS[spots.length % COLORS.length], players });
    }
    return { id: String(b && b.id || newId('bk')), name: String(b && b.name || '').trim().slice(0, 60), type: b && b.type === 'player' ? 'player' : 'team', boxes, ...(other ? { other } : {}), ...(fee ? { fee } : {}), ...(num(b && b.at) ? { at: num(b.at) } : {}), spots };
  }
  const cleanSet = (s) => {
    const list = (Array.isArray(s && s.list) ? s.list : []).map(clean);
    return { name: String(s && s.name || '').slice(0, 120), current: list.some((b) => b.id === (s && s.current)) ? s.current : null, draft: s && s.draft ? clean(s.draft) : null, list };
  };
  function load() {
    const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null') || {}; } catch (e) { return {}; } };
    const sets = {};
    for (const [d, s] of Object.entries(read(KEY).sets || {})) sets[d] = cleanSet(s);
    return { sets };
  }
  let B = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(B)); } catch (e) {} };

  let host = null;
  const NONE = { id: null, name: '', type: 'team', boxes: {}, spots: [] };
  const docKey = () => String(host && host.doc() || 'local');
  const set = () => B.sets[docKey()] || { name: '', current: null, draft: null, list: [] };
  const own = () => (B.sets[docKey()] = B.sets[docKey()] || { name: '', current: null, draft: null, list: [] });
  const current = () => set().list.find((b) => b.id === set().current) || null;
  const editing = () => !!set().draft;
  const work = () => set().draft || current() || NONE;
  const products = () => host ? host.products() : [];
  const prod = (id) => products().find((p) => p.id === id);
  function commit() { const s = own(); s.name = host.title() || s.name || ''; save(); ui.dirty = true; host.changed(); redraw(); }
  // Change the draft. Outside edit mode nothing changes.
  function edit(f) { if (!editing()) return; f(own().draft); commit(); }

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
    if (b.other) price += b.other;
    // Fees come last, on the boxes and Other costs together (owner, Dec 21).
    const fees = b.fee ? Math.round(price * b.fee) / 100 : 0;
    price += fees;
    // A counted box with no price counts as $0 (decided Dec 17); missing still says how many there are.
    return { price: price > 0 && !lost && !wait ? price : null, boxes, missing, lost, wait, boxCost, fees };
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
  const setFee = (n) => edit((d) => { const f = pct(n); if (f) d.fee = f; else delete d.fee; });
  const setName = (v) => edit((d) => { d.name = String(v || '').slice(0, 60); });
  const setType = (t) => edit((d) => { d.type = t === 'player' ? 'player' : 'team'; });

  // ---------- custom spots ----------
  // Take players out of the draft's spots; a spot left with none is gone.
  function release(d, names) {
    const ks = new Set(names.map(norm));
    for (const s of d.spots) {
      s.players = s.players.filter((p) => !ks.has(norm(p)));
      // A spot named after a player who just left it would share her own spot's name.
      if (ks.has(norm(s.name))) s.name = (s.name + ' (custom)').slice(0, 40);
    }
    d.spots = d.spots.filter((s) => s.players.length);
  }
  // Several spots made at once are one change.
  function addSpots(list, drop = []) {
    edit((d) => {
      d.spots = d.spots.filter((s) => !drop.includes(s.id));
      release(d, list.flatMap((x) => x.players));
      for (const { name, players } of list) {
        const color = COLORS.find((c) => !d.spots.some((s) => s.color === c)) || COLORS[d.spots.length % COLORS.length];
        d.spots.push({ id: newId('sp'), name: String(name).trim().slice(0, 40), color, players: [...players] });
      }
    });
  }
  const addSpot = (name, players) => addSpots([{ name, players }]);
  const renameSpot = (id, name) => edit((d) => { const s = d.spots.find((x) => x.id === id); if (s) s.name = String(name).trim().slice(0, 40); });
  const deleteSpot = (id) => edit((d) => { d.spots = d.spots.filter((x) => x.id !== id); });
  const removePlayers = (names) => edit((d) => release(d, names));

  // ---------- edit mode and the list ----------
  const copy = (b) => structuredClone(b);
  function start(d) { own().draft = d; commit(); }
  const beginEdit = () => { const c = current(); if (c && !editing()) start(copy(c)); };
  const create = () => { if (!editing()) start(clean({ type: current() ? current().type : 'team' })); };
  const saved = (d) => set().list.find((b) => b.id === d.id);
  const isNew = () => editing() && !saved(set().draft);
  const same = (a, b) => JSON.stringify(clean(a)) === JSON.stringify(clean(b));
  // Whether the draft differs from its saved break (or, for a new one, holds anything yet).
  function dirty() {
    if (!editing()) return false;
    const d = set().draft, b = saved(d);
    return b ? !same(d, b) : !!(d.name || Object.keys(d.boxes).length || d.other || d.fee || d.spots.length);
  }
  function saveDraft() {
    if (!editing()) return;
    const s = own(), d = clean(s.draft), i = s.list.findIndex((b) => b.id === d.id);
    if (i < 0) s.list.push(d); else s.list[i] = d;
    d.at = Date.now();
    s.current = d.id; s.draft = null;
    commit();
  }
  const cancel = () => { if (editing()) { own().draft = null; commit(); } };
  // null: no break is shown.
  const pick = (id) => { if (!editing() && (id === null || set().list.some((b) => b.id === id))) { own().current = id; commit(); } };
  // A copy of a break, opened for editing. It joins the list once saved.
  const duplicate = (id) => { const c = set().list.find((b) => b.id === id); if (c && !editing()) start({ ...copy(c), id: newId('bk'), name: (labelOf(c) + ' copy').slice(0, 60) }); };
  function destroy(id) {
    const s = own();
    s.list = s.list.filter((b) => b.id !== id);
    if (s.draft && s.draft.id === id) s.draft = null;
    if (!s.list.some((b) => b.id === s.current)) s.current = null;
    commit();
  }
  function madeAt(id) { const m = /^bk([0-9a-z]{8})/.exec(id), t = m ? parseInt(m[1], 36) : 0; return t > Date.UTC(2026, 0) && t <= Date.now() ? t : null; }
  const list = () => set().list.map((b) => { const t = totalOf(b); return { id: b.id, label: labelOf(b), type: b.type, boxes: t.boxes, price: t.lost || t.wait ? null : t.price || 0, failed: failedOf(b), at: b.at || madeAt(b.id), sets: Sets.named(Object.keys(b.boxes).filter((k) => b.boxes[k].qty)) }; });

  // ---------- share codes ----------
  // "BK3:" + base64 JSON: [{ d: 'mix', n, b: [{ n: break name, t: type, b: [[set and product, count, typed price or null, name]],
  // o: other, f: fee %, s: [[spot name, [players], color]] }] }]. One break at a time.
  function exportCode() {
    const b = current(); if (!b) return '';
    const x = { n: b.name, t: b.type, b: Object.entries(b.boxes).map(([k, v]) => [k, v.qty, v.price ?? null, ...(v.name ? [v.name] : [])]), ...(b.other ? { o: b.other } : {}), ...(b.fee ? { f: b.fee } : {}), s: b.spots.map((s) => [s.name, s.players, s.color]) };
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
        const b = clean({ name: y.n, type: y.t, boxes: boxesOf(y.b), other: y.o, fee: y.f, spots: (Array.isArray(y.s) ? y.s : []).filter(Array.isArray).map((s) => ({ name: s[0], players: s[1], color: s[2] })) });
        if (Object.keys(b.boxes).length || b.other || b.spots.length) out.push([String(x.d), String(x.n || ''), b]);
      }
    }
    return out;
  }
  // Import a code (from the Customize drawer's Import box, shared/teams.js): each break joins its set's list. Returns true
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

  // ---------- the Customize section (owner, Dec 18) ----------
  // This set's current break, as saved: its name, boxes and total ($0 when there's none), and Export (shown only when
  // there is one). Importing is the drawer's Import box. Everything else about a break is on the Break tab.
  const ui = { dirty: false };
  const redraw = () => window.MyTeams && MyTeams.redraw && MyTeams.redraw();
  const saidTotal = (t) => t.price != null ? money(t.price) : t.lost || t.wait ? '$—' : '$0';
  const refresh = () => { const el = document.getElementById('bktotal'); if (el) el.textContent = saidTotal(totalOf(current() || NONE)); };
  function html() {
    if (!host || !host.enabled()) return '';
    const b = current(), t = totalOf(b || NONE);
    return `<section class="ctsection" id="bksec" aria-labelledby="bkh">
      <div class="cthead"><span class="ctsec"><h3 id="bkh">Break</h3></span>${b ? '<button class="ctlink ctexport" id="bkexport">Export</button>' : ''}</div>
      <div class="bkhead"><span class="ctmeta">${b ? `${b.name ? esc(b.name) + ' · ' : ''}${t.boxes} box${t.boxes === 1 ? '' : 'es'}` : ''}</span><b id="bktotal">${saidTotal(t)}</b></div>
    </section>`;
  }
  function click(e) {
    const t = e.target;
    if (!t.closest('#bksec')) return false;
    if (t.closest('#bkexport') && window.MyTeams && MyTeams.exportCopy) MyTeams.exportCopy(exportCode());
    return true;
  }

  const STYLES = `
  .bkhead { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
  .bkhead .ctmeta { min-width: 0; overflow-wrap: anywhere; }
  .bkhead b { font-family: var(--cond); font-weight: 700; font-size: 22px; font-variant-numeric: tabular-nums; }`;

  function mount(h) {
    host = h;
    if (!document.getElementById('bk-styles')) { const s = document.createElement('style'); s.id = 'bk-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    if (h.section !== false && window.MyTeams && MyTeams.addSection) MyTeams.addSection({ html, click });
    // Another page (or another set's tab) changed a break: pick it up.
    window.addEventListener('storage', (e) => { if (e.key === KEY) { B = load(); ui.dirty = true; host.changed(); redraw(); } });
  }

  window.Breaks = { mount, type: () => work().type, name: () => work().name, label: () => labelOf(work()), boxLabel: () => boxLabel(work()), spots: () => work().spots, id: () => work().id,
    line, setQty, setPrice, setOther, setFee, setName, setType, other: () => work().other || null, fee: () => work().fee || null, total: () => totalOf(work()), remove, lost: () => lostOf(work()), waiting: () => waitingOf(work()), docs: () => docsOf(work()), refresh, removeLost, replaceLost,
    addSpot, addSpots, renameSpot, deleteSpot, removePlayers,
    editing, edit: beginEdit, create, save: saveDraft, cancel, dirty, isNew, list, currentId: () => set().current, pick, duplicate, destroy,
    exportCode, importCode, ready: () => !!host };
})();
