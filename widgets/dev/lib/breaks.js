// Break prices: the Break tab's boxes (a count and a box price per product) and Other, saved per set in this browser
// (localStorage "cl:breaks"), never in the doc, like My teams. A break comes back as it was left, on either page and
// after a reload. A box price that's never typed over follows the doc's Products.Box_Price; clearing a typed price
// goes back to the doc's. Products are matched by name (case and accents ignored).
//
// The Customize drawer (lib/teams.js) gets a Break section: this set's saved break total and Export, which copies a
// BK1: code that holds every set's saved break (a backup, since Safari and private windows may clear storage). The
// drawer's Import box takes the code back.
// It shows only where the Break tab is available (the owner, in a doc with player weights).
//
// A page uses it like this:
//   Breaks.mount({ doc, title, products, enabled, changed, toast })   once its data has loaded
//     doc(): this doc's id; title(): the set's name; products(): [{ id, name, docPrice }];
//     enabled(): whether the Break tab is available; changed(): the saved break changed (redraw)
//   Breaks.line(id) → { qty, price, edited }   price: the typed price, else the doc's (null = none)
//   Breaks.setQty(id, n) / setPrice(id, n|null) / setOther(n|null) / reset()
//   Breaks.other() / Breaks.total() → { price, boxes, missing }   price: boxes + Other (a box with no price counts as
//     $0); null when nothing is priced. missing: how many counted boxes have no price
//   Breaks.remove(id)   drops a product's line (its count and typed price)
(function () {
  const KEY = 'cl:breaks';
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  const num = (x) => { const n = Number(x); return x != null && x !== '' && Number.isFinite(n) && n >= 0 ? n : null; };
  const money = (x) => x >= 100 ? '$' + Math.round(x).toLocaleString('en-US') : '$' + x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  // ---------- storage ----------
  // { sets: { <doc id>: { name, boxes: { <product name, normalized>: { qty, price } }, other } } }
  function clean(s) {
    const boxes = {};
    for (const [k, b] of Object.entries(s && s.boxes || {})) {
      const qty = Math.max(0, Math.min(99, Math.round(Number(b && b.qty) || 0))), price = num(b && b.price);
      if (qty || price != null) boxes[norm(k)] = { qty, ...(price != null ? { price } : {}) };
    }
    const other = num(s && s.other);
    return { name: String(s && s.name || '').slice(0, 120), boxes, ...(other ? { other } : {}) };
  }
  const empty = (s) => !Object.keys(s.boxes).length && !s.other;
  function load() {
    let raw = {};
    try { raw = JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch (e) {}
    const sets = {};
    for (const [d, s] of Object.entries(raw.sets || {})) { const c = clean(s); if (!empty(c)) sets[d] = c; }
    return { sets };
  }
  let B = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(B)); } catch (e) {} };

  let host = null;
  const docKey = () => String(host && host.doc() || 'local');
  const cur = () => B.sets[docKey()] || { name: '', boxes: {} };
  const prod = (id) => (host ? host.products() : []).find((p) => p.id === id);
  // Write this set's break back (dropping it when it's empty) and tell the page.
  function commit(s) {
    s.name = host.title() || s.name || '';
    const c = clean(s);
    if (empty(c)) delete B.sets[docKey()]; else B.sets[docKey()] = c;
    save(); ui.dirty = true; host.changed(); redraw();
  }
  function line(id) {
    const p = prod(id); if (!p) return { qty: 0, price: null, edited: false };
    const b = cur().boxes[norm(p.name)] || {};
    const edited = b.price != null;
    return { qty: b.qty || 0, price: edited ? b.price : num(p.docPrice) || null, edited };
  }
  function edit(id, f) {
    const p = prod(id); if (!p) return;
    const s = structuredClone(cur()), k = norm(p.name);
    const b = s.boxes[k] || { qty: 0 };
    f(b);
    s.boxes[k] = b;
    commit(s);
  }
  const setQty = (id, n) => edit(id, (b) => { b.qty = Math.max(0, Math.min(99, n)); });
  // A typed price is kept even when it matches the doc's; an empty one goes back to the doc's price.
  const setPrice = (id, n) => edit(id, (b) => { if (n == null) delete b.price; else b.price = n; });
  const setOther = (n) => { const s = structuredClone(cur()); if (n) s.other = n; else delete s.other; commit(s); };
  const other = () => cur().other || null;
  function total() {
    let price = 0, boxes = 0, missing = 0;
    for (const p of host ? host.products() : []) {
      const l = line(p.id); if (!l.qty) continue;
      boxes += l.qty;
      if (l.price != null) price += l.qty * l.price; else missing += l.qty;
    }
    if (other() != null) price += other();
    // A counted box with no price counts as $0 (decided Dec 17); missing still says how many there are.
    return { price: price > 0 ? price : null, boxes, missing };
  }
  const remove = (id) => edit(id, (b) => { b.qty = 0; delete b.price; });
  function reset() { delete B.sets[docKey()]; save(); ui.dirty = true; host.changed(); redraw(); }

  // ---------- share codes ----------
  // "BK1:" + base64 JSON: [{ d: doc id, n: set name, b: [[product name, count, typed price or null]], o: other }].
  // Export holds this set's break only (owner, Dec 18: one at a time); Import still takes a code with several.
  function exportCode() {
    const list = Object.entries(B.sets).filter(([d]) => d === docKey()).map(([d, s]) => ({ d, n: s.name, b: Object.entries(s.boxes).map(([k, b]) => [k, b.qty, b.price ?? null]), ...(s.other ? { o: s.other } : {}) }));
    return 'BK1:' + btoa(unescape(encodeURIComponent(JSON.stringify(list))));
  }
  function parseCode(code) {
    let list;
    try { list = JSON.parse(decodeURIComponent(escape(atob(String(code).trim().replace(/^BK1:/, ''))))); } catch (e) { return null; }
    if (!Array.isArray(list)) return null;
    const out = [];
    for (const x of list) {
      if (!x || !x.d) continue;
      const boxes = {};
      for (const r of Array.isArray(x.b) ? x.b : []) if (Array.isArray(r)) boxes[r[0]] = { qty: r[1], price: r[2] };
      const c = clean({ name: x.n, boxes, other: x.o });
      if (!empty(c)) out.push([String(x.d), c]);
    }
    return out;
  }
  // Importing a break code (from the Customize drawer's Import box, lib/teams.js): returns { ask: n } when it would
  // replace n breaks saved here and isn't confirmed yet (decided Dec 17), { done: true } once imported.
  function importCode(code, confirmed) {
    const list = parseCode(code);
    if (!list) { host.toast('Unrecognized code'); return null; }
    if (!list.length) { host.toast('Empty code'); return null; }
    const replacing = list.filter(([d]) => B.sets[d]).length;
    if (replacing && !confirmed) return { ask: replacing };
    for (const [d, c] of list) B.sets[d] = c;
    save(); ui.dirty = true; host.changed(); redraw();
    host.toast(`Imported ${list.length} break${list.length === 1 ? '' : 's'}`);
    return { done: true };
  }

  // ---------- the Customize section (owner, Dec 18) ----------
  // This set's saved break, as its total ($0 when there's none), and Export, which copies a code for this set's
  // break (shown only when there is one). Importing is the drawer's Import box. The break's lines and
  // Clear are in the Break tab's box editor.
  const ui = { dirty: false };
  const redraw = () => window.MyTeams && MyTeams.redraw && MyTeams.redraw();
  function html() {
    if (!host || !host.enabled()) return '';
    const n = B.sets[docKey()] ? 1 : 0, t = total();
    return `<section class="ctsection" id="bksec" aria-labelledby="bkh">
      <div class="cthead"><span class="ctsec"><h3 id="bkh">Break</h3></span>${n ? '<button class="ctlink ctexport" id="bkexport">Export</button>' : ''}</div>
      <div class="bkhead"><span class="ctmeta">${t.boxes ? `${t.boxes} box${t.boxes === 1 ? '' : 'es'}` : ''}</span><b id="bktotal">${t.price != null ? money(t.price) : '$0'}</b></div>
    </section>`;
  }
  function click(e) {
    const t = e.target;
    if (!t.closest('#bksec')) return false;
    if (t.closest('#bkexport') && window.MyTeams && MyTeams.exportCopy) MyTeams.exportCopy(exportCode());
    return true;
  }

  const STYLES = `
  .bkbtns { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 10px; }
  .bkbtns .ctbtn { justify-content: center; min-height: 38px; font-weight: 600; }
  .bkbtns .ctbtn[aria-expanded="true"] { border-color: var(--ink); }
  .bkact { display: flex; justify-content: flex-end; gap: 14px; align-items: center; }
  .ctbtn.dark { background: var(--accent, #2B5C8F); border-color: var(--accent, #2B5C8F); color: #fff; }
  .bkhead { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
  .bkhead strong { font-family: var(--cond); font-weight: 700; font-size: 19px; line-height: 1.2; min-width: 0; }
  .bkhead b { font-family: var(--cond); font-weight: 700; font-size: 22px; font-variant-numeric: tabular-nums; }
  .bklines { margin-top: 6px; display: grid; gap: 2px; }
  .bkline { display: flex; justify-content: space-between; gap: 10px; font-size: 14px; font-variant-numeric: tabular-nums; }`;

  function mount(h) {
    host = h;
    if (!document.getElementById('bk-styles')) { const s = document.createElement('style'); s.id = 'bk-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    if (window.MyTeams && MyTeams.addSection) MyTeams.addSection({ html, click });
    // Another page (or another set's tab) changed a saved break: pick it up.
    window.addEventListener('storage', (e) => { if (e.key === KEY) { B = load(); ui.dirty = true; host.changed(); redraw(); } });
  }

  window.Breaks = { mount, line, setQty, setPrice, setOther, other, total, reset, remove, exportCode, importCode, ready: () => !!host };
})();
