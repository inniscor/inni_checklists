// Runs: breaks being sold (owner, Dec 21). Starting a saved break makes a run: a copy with its spots and their costs
// locked, so a 1/1 logged mid-break, or an edit to the saved break, changes nothing in it. A break can be run any
// number of times. Runs are kept in this browser (localStorage "cl:runs"), never in the doc; an export code (RN1:)
// moves one to another browser. Which run is shown is each window's own (sessionStorage "cl:runwindow"), so two breaks can
// sell side by side; a new window shows the one changed last.
//
// Every spot has a target price (its share of the break's total, which covers the costs, the target profit and the fees), an
// asking price (20% over, fixed) and a note, and is one of:
//   open    for sale
//   sold    for a price, the asking price unless changed; free: a sale with no fees, such as one made by hand
//           bundle: an id that the spots one Whatnot order sold share. They're one entry in the sold list, and undone together
//           pending: the payment is still to come. It's sold in every other way
//   part    in a bundle: into is the number of the spot made of it and others, which has its players, target and note and is never
//           in another. It counts for nothing until it's out again. picked: a player's, who left her spot to be in the bundle
//   kept    taken off the sale: unsold, as one still open when the break finishes is
//   spread  only in runs from before v7: removed, its target spread over the spots that were open at the time
// Those spreads are kept as a list of moves replayed from the starting targets, so they can be undone and the targets still
// add up to the break's. A sold spot's price never moves.
//
// from: the spot the sale started with that a player's own spot was taken out of, never a bundle made while selling;
// whole: that spot's name before. The target is
// split between them, so the break's stays the same and no other spot's price moves.
//
// out: the names of the spots removed from the break in edit mode, before it started. The side and the record list them.
//
// While it sells, a run shows the sales against two lines, break even and the target, and each sold spot against its own
// target. The fees are only in those prices: they're listed, with the costs and the profit, in the finished record.
//
// plan: what the break costs, its target profit and its fees, as they were at the start. A run from before v7 has none: it
// shows the target line only, and its record has the break price as its cost.
//
// sync: the Whatnot show whose sales come into this run, and its orders (lib/whatnot.js).
//
// breakdown.html draws a run on the Break tab in place of the break:
//   Runs.mount({ doc, toast, changed, mix }) doc(): this doc's id; changed(): redraw everything; mix([hex]): the color between some
//   Runs.active() → the run shown, or null;  Runs.pick(id|null);  Runs.start({ name, breakId, type, set, boxes, products, spots, plan, out })
//   Runs.list() → [{ id, breakId, name, label, small, money, sum, current }]   sum: { open, sold, waiting, of }, how many spots, { sales,
//     fees, profit }, in dollars, as in the record of a finished break, and { even, aim, target, gap } in words: its two lines, even null
//     with one, what the other is called, and how far the sales are from the next. Runs.whole(n): whole dollars in words.   money: { said, sales, pending, got, wait, even, goal },
//     its sales on the bar: what it says in words, every sale and the pending part of them in dollars ('' with none pending), how
//     wide the paid and pending parts are, and where its two lines are, in %. even is null with one line
//   Runs.unsold(target, even) → that money for a break that hasn't started. even: null without a target profit; target: null while unknown
//   Runs.get(id) → a run, or null;  Runs.all() → every run
//   Runs.summaryHtml(copyButton)             the bar above (Finish break, after the button given while spots are for sale; Print and Reopen once finished)
//   Runs.askDelete()                         ask in that bar whether to delete the run shown
//   Runs.render({ q, byName, open })         the money, the actions (#rsel), how many are for sale, the list and the side. q is for the spots for sale
//   Runs.click(e) / input(e) / keydown(e)    from the page's handlers; true when handled
//   Runs.spot(i)                             a spot for sale, for its page (shared/group.js), or null
//   Runs.forSale() → [[name, asking price, players' names]] of the spots still for sale;  Runs.ask(target) → its asking price
//   Runs.asks({ base, players: [[name, target]] }) → what each player of a spot is asked for, adding up to its asking price; one more
//     amount at the end is for what the spot has beyond them.  Runs.split(total, weights) → whole dollars that add up to it
//   Runs.sellAt(run, [i], price, at), putBack(run, [i]), commit(run)   for lib/whatnot.js: changes to a run, then save it and redraw; the run shown
//     unless another is given. Changes to any other run aren't saved
//   Runs.importCode(code)
(function () {
  const KEY = 'cl:runs', MINE = 'cl:runwindow', MARKUP = 20;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  // Whole dollars, or cents when there are some.
  const usd = (x) => { const n = Math.round(Math.abs(x) * 100) / 100; return (x < 0 ? '−$' : '$') + n.toLocaleString('en-US', Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  const parse = (t) => { const s = String(t).replace(/[$,\s]/g, ''); return /^\d+(\.\d{0,2})?$|^\.\d{1,2}$/.test(s) ? Number(s) : null; };
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const ask = (cost) => Math.round(cost * (100 + MARKUP) / 100);
  const when = (t) => new Date(t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const day = (t) => new Date(t).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const REST = ' - Others';
  let seq = 0;
  const newId = () => 'rn' + Date.now().toString(36) + (seq++).toString(36);

  // ---------- storage: { sets: { <doc id>: { current, list: [run] } } } ----------
  const amount = (x) => { const n = Number(x); return Number.isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : 0; };
  function clean(r) {
    const text = (s, n) => String(s ?? '').slice(0, n);
    const spots = (Array.isArray(r && r.spots) ? r.spots : []).map((s) => ({
      name: text(s && s.name, 80) || 'Spot', color: /^#[0-9a-f]{6}$/i.test(s && s.color) ? s.color : '#D6D2C9', custom: !!(s && s.custom), base: Math.round(amount(s && s.base)),
      players: (Array.isArray(s && s.players) ? s.players : []).filter(Array.isArray).map((p) => [text(p[0], 80), Math.round(amount(p[1]))]),
      state: ['sold', 'kept', 'spread', 'part'].includes(s && s.state) ? s.state : 'open', price: amount(s && s.price), at: Number(s && s.at) || 0, note: text(s && s.note, 500), ...(s && s.free && s.state === 'sold' ? { free: true } : {}), ...(s && s.pending && s.state === 'sold' ? { pending: true } : {}) }));
    const ok = (i) => Number.isInteger(i) && i >= 0 && i < spots.length;
    // A bundle comes after what's in it. A part without one is for sale.
    spots.forEach((s, i) => { if (s.state !== 'part') return; const x = r.spots[i]; if (ok(x.into) && x.into > i) { s.into = x.into; if (x.picked) s.picked = true; } else s.state = 'open'; });
    const moves = (Array.isArray(r && r.moves) ? r.moves : []).map((m) => ({ from: m && m.from, to: (Array.isArray(m && m.to) ? m.to : []).filter((i) => ok(i) && i !== m.from) }))
      .filter((m, i, all) => ok(m.from) && m.to.length && spots[m.from].state === 'spread' && all.findIndex((x) => x.from === m.from) === i);
    // A removed spot with nowhere recorded for its cost would lose it: it counts as unsold.
    spots.forEach((s, i) => { if (s.state === 'spread' && !moves.some((m) => m.from === i)) s.state = 'kept'; });
    const y = r && r.sync, listings = y && [...new Set((Array.isArray(y.listings) ? y.listings : [y.listing]).filter((x) => typeof x === 'string').map((x) => text(x, 300)))], sync = y && y.show && y.show.id ? { on: !!y.on, show: { id: text(y.show.id, 80), title: text(y.show.title, 200), created: Number(y.show.created) || 0 }, listings, listing: listings[0] ?? null, top: y.top ? text(y.top, 80) : null,
      items: (Array.isArray(y.items) ? y.items : []).filter((x) => x && x.id).map((x) => ({ id: text(x.id, 80), order: text(x.order, 80), title: text(x.title, 300), price: amount(x.price), at: Number(x.at) || 0, spots: (Array.isArray(x.spots) ? x.spots : [x.spot]).filter((i, k, all) => ok(i) && spots[i].state === 'sold' && all.indexOf(i) === k), ...(x.hand ? { hand: true } : {}), ...(x.off ? { off: true } : {}), ...(x.wait ? { wait: true } : {}), ...(x.late ? { late: true } : {}) })) } : null;
    // The spots sold together. An order that sold several before bundles were kept makes them one.
    const mark = (i) => { const b = r.spots[i] && r.spots[i].bundle, x = sync && sync.items.find((y) => y.spots.length > 1 && y.spots.includes(i)); return b ? text(b, 90) : x ? 'o' + x.id : ''; }, marks = spots.map((s, i) => s.state === 'sold' ? mark(i) : '');
    spots.forEach((s, i) => { if (marks[i] && marks.filter((m) => m === marks[i]).length > 1) s.bundle = marks[i]; });
    // Where a player's spot was taken out of, which needs that spot's own name to go back.
    spots.forEach((s, i) => { const f = (r.spots[i] || {}).from, x = ok(f) && f !== i && r.spots[f]; if (x && x.whole && x.from == null) s.from = f; });
    spots.forEach((s, i) => { if (spots.some((x) => x.from === i)) s.whole = text(r.spots[i].whole, 80); });
    // Runs from before Split took players out of a bundle's own spots. A bundle whose spots don't have just its players is a spot like any
    // other, without them, and one in another bundle gives that its spots.
    const all = { spots, moves, sync }, within = (s) => spots.filter((x) => x.into === spots.indexOf(s)), who = (l) => JSON.stringify(l.flatMap((x) => x.players.map(([n]) => n)).sort());
    const empty = (s) => { for (const x of within(s)) { empty(x); drop(all, spots.indexOf(x)); } };
    for (const s of [...spots]) if (within(s).length && who(within(s)) !== who([s])) empty(s);
    for (const s of spots.filter((x) => x.state === 'part' && within(x).length)) { for (const x of within(s)) x.into = s.into; drop(all, spots.indexOf(s)); }
    const p = r && r.plan, plan = p && amount(p.boxes) + amount(p.other) > 0 ? { boxes: amount(p.boxes), other: amount(p.other), goal: amount(p.goal), fee: Math.min(90, amount(p.fee)) } : null;
    return { id: text(r && r.id, 40) || newId(), breakId: text(r && r.breakId, 40), name: text(r && r.name, 60) || 'Break', set: text(r && r.set, 120), boxes: text(r && r.boxes, 300),
      products: Array.isArray(r && r.products) ? r.products.map(Number).filter(Number.isInteger) : null,
      type: r && r.type === 'player' ? 'player' : 'team', started: Number(r && r.started) || Date.now(), finished: Number(r && r.finished) || null, ...(plan ? { plan } : {}), ...(sync ? { sync } : {}), ...(Array.isArray(r && r.out) ? { out: r.out.map((x) => text(x, 80)).filter(Boolean) } : {}), spots, moves };
  }
  function load() {
    let raw; try { raw = JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch (e) { raw = {}; }
    const sets = {};
    for (const [d, s] of Object.entries(raw.sets || {})) { const list = (Array.isArray(s && s.list) ? s.list : []).map(clean).filter((r) => r.spots.length); sets[d] = { current: list.some((r) => r.id === s.current) ? s.current : null, list }; }
    return { sets };
  }
  // The run this window shows, over what was read: { <doc id>: run id }.
  function keepMine(r, mine) { for (const [d, s] of Object.entries(r.sets)) if (d in mine) s.current = s.list.some((x) => x.id === mine[d]) ? mine[d] : null; return r; }
  const mineOf = (r) => Object.fromEntries(Object.entries(r.sets).map(([d, s]) => [d, s.current]));
  const saveMine = () => { try { sessionStorage.setItem(MINE, JSON.stringify(mineOf(R))); } catch (e) {} };
  const stored = () => { try { return JSON.parse(sessionStorage.getItem(MINE) || 'null') || {}; } catch (e) { return {}; } };
  let R = keepMine(load(), stored()), host = null;
  const own = () => { const d = String(host && host.doc() || 'local'); return (R.sets[d] = R.sets[d] || { current: null, list: [] }); };
  const active = () => host ? own().list.find((r) => r.id === own().current) || null : null;
  // A run that can't be stored would be lost on a reload, so say so.
  // Saves one run. The others are written as they're stored: a sale just made in another window stays, even when this one
  // hasn't heard of it yet. gone: the id of the run being deleted.
  function save(run, gone) {
    try {
      if (localStorage.getItem(KEY)) {
        const now = load();
        for (const [d, s] of Object.entries(R.sets)) {
          const mine = s.list.find((r) => r === run), list = ((now.sets[d] || {}).list || []).filter((r) => r.id !== gone), i = mine ? list.findIndex((r) => r.id === mine.id) : -1;
          if (i >= 0) list[i] = mine; else if (mine) list.push(mine);
          s.list = list;
        }
      }
      localStorage.setItem(KEY, JSON.stringify(R));
    } catch (e) { host.toast('Save error: browser storage'); }
    saveMine();
  }
  function commit(run = active(), gone) { save(run, gone); host.changed(); }

  // ---------- the money ----------
  // Split a total over some weights: whole dollars, or cents when the total has them, adding up exactly.
  function split(total, weights) {
    const unit = Number.isInteger(total) ? 1 : 100, t = Math.round(total * unit), sum = weights.reduce((a, b) => a + b, 0);
    const raw = weights.map((w) => sum ? t * w / sum : t / weights.length), out = raw.map(Math.floor);
    let left = t - out.reduce((a, b) => a + b, 0);
    for (const i of raw.map((_, i) => i).sort((a, b) => (raw[b] - out[b]) - (raw[a] - out[a]) || raw[b] - raw[a])) { if (left-- <= 0) break; out[i]++; }
    return out.map((x) => x / unit);
  }
  // Each spot's target now. A spread spot keeps showing the target it had when it was removed.
  function costsOf(r, moves = r.moves) {
    const c = r.spots.map((s) => s.base);
    for (const m of moves) { const add = split(c[m.from], m.to.map((i) => c[i])); m.to.forEach((i, k) => { c[i] += add[k]; }); }
    return c;
  }
  // The names of the spots removed in edit mode. A run that started before it kept them has its break's.
  const outOf = (r) => r.out || (host.removed && host.removed(r.breakId)) || [];
  // The spots in a bundle, by number.
  const partsOf = (r, i) => r.spots.map((_, k) => k).filter((k) => r.spots[k].state === 'part' && r.spots[k].into === i);
  // A spot taken out of another comes right after it, and a bundle where the first of its spots was.
  const placed = (r) => { const at = (i) => r.spots[i].from != null ? at(r.spots[i].from) : Math.min(i, ...partsOf(r, i).map(at)); return r.spots.map((_, i) => i).sort((a, b) => at(a) - at(b) || (r.spots[a].from != null) - (r.spots[b].from != null) || a - b); };
  const openOf = (r) => placed(r).filter((i) => r.spots[i].state === 'open');
  // The break's total. A bundle's parts are in the bundle.
  const priceOf = (r) => r.spots.reduce((a, s) => a + (s.state === 'part' ? 0 : s.base), 0), counts = (s) => s.state !== 'spread' && s.state !== 'part';
  // Break even: what the spots have to sell for to pay the costs and the fees.
  const spentOf = (p) => p.boxes + p.other, evenOf = (p) => spentOf(p) / (1 - p.fee / 100);
  // What a part of the target cost, and what it breaks even at.
  const part = (r, target, f) => r.plan ? target * f(r.plan) / (evenOf(r.plan) + r.plan.goal / (1 - r.plan.fee / 100)) : target;
  // What each spot cost: the break's costs split by the targets, adding up to them. A spread spot's went to the others.
  function paidOf(r, c = costsOf(r)) { return split(r.plan ? spentOf(r.plan) : priceOf(r), r.spots.map((s, i) => counts(s) ? c[i] : 0)); }
  const feeOf = (r, s) => r.plan && !s.free ? Math.round(s.price * r.plan.fee) / 100 : 0;
  // What a sold spot had to bring in: its target, or that without the fees for a sale with none. Whole dollars.
  const goalOf = (r, s, target) => s.free && r.plan ? Math.round(target * (1 - r.plan.fee / 100)) : target;
  // collected: every sale: those paid for (received) and those pending, of which there are waiting. over: how far the sold
  // spots' prices are from what they had to bring in. fill: the sales as a part of the bar, whose lines have the fees in
  // them, so a sale with no fees goes further; got and wait are its paid and pending parts. spent and unsold: what the sold
  // spots and the others cost.
  function totals(r) {
    const c = costsOf(r), paid = paidOf(r, c), sum = (st, f) => r.spots.reduce((a, s, i) => a + (s.state === st ? f(s, i) : 0), 0);
    const price = priceOf(r), collected = sum('sold', (s) => s.price), long = (s) => s.free && r.plan ? s.price / (1 - r.plan.fee / 100) : s.price;
    return { price, even: r.plan && r.plan.goal ? evenOf(r.plan) : null, collected, received: sum('sold', (s) => s.pending ? 0 : s.price), fill: sum('sold', long), got: sum('sold', (s) => s.pending ? 0 : long(s)), wait: sum('sold', (s) => s.pending ? long(s) : 0), pending: sum('sold', (s) => s.pending ? s.price : 0), waiting: r.spots.filter((s) => s.pending).length, over: collected - sum('sold', (s, i) => goalOf(r, s, c[i])), fees: sum('sold', (s) => feeOf(r, s)), spent: sum('sold', (s, i) => paid[i]), unsold: sum('open', (s, i) => paid[i]) + sum('kept', (s, i) => paid[i]),
      sold: r.spots.filter((s) => s.state === 'sold').length, open: openOf(r).length, of: r.spots.filter(counts).length };
  }
  // "$43 under", "$4 over" or "On target".
  const gap = (x) => Math.abs(x) < 0.005 ? 'On target' : `${usd(Math.abs(x))} ${x < 0 ? 'under' : 'over'}`;

  // ---------- changes ----------
  function start(x) {
    const r = clean({ ...x, id: newId(), started: Date.now() }); if (!r.spots.length) return;
    own().list.push(r); own().current = r.id; clearSel(); commit();
  }
  const pick = (id) => { if (own().current === id) return; own().current = id; clearSel(); commit(); };
  // One price for some spots, shared between them by their asking prices.
  const shareOut = (r, idx, total) => { const c = costsOf(r); return split(total, idx.map((i) => ask(c[i]))); };
  // The spots one order sold with this one, itself included.
  const bundleOf = (r, i) => r.spots[i].bundle ? r.spots.map((_, k) => k).filter((k) => r.spots[k].bundle === r.spots[i].bundle) : [i];
  // Their note is kept on the first.
  function bundle(r, idx) { const id = newId(), [first, ...rest] = [...idx].sort((a, b) => a - b), notes = [first, ...rest].map((i) => r.spots[i].note).filter(Boolean); for (const i of idx) r.spots[i].bundle = id; for (const i of rest) r.spots[i].note = ''; r.spots[first].note = notes.join(' · ').slice(0, 500); }
  function sell(r, idx, total, free) { const p = shareOut(r, idx, total); const at = Date.now(); idx.forEach((i, k) => { Object.assign(r.spots[i], { state: 'sold', price: p[k], at }); if (free) r.spots[i].free = true; }); }
  // For one Whatnot order. The spots it sold are one entry, and are apart again when it's undone.
  function sellAt(r, idx, price, at) { sell(r, idx, amount(price)); for (const i of idx) r.spots[i].at = at; if (idx.length > 1) bundle(r, idx); }
  // Take spots off the sale, as unsold.
  function removeSpots(r, idx) { for (const i of idx) r.spots[i].state = 'kept'; }
  // Players of spots for sale get spots of their own, each with her part of the target. picks: ['spot:player', …], by number.
  // The spot they leave keeps the rest, as "Washington Spirit - Others", or the name of the one player left. When every player is
  // picked, the last one keeps that spot. A bundle's players come out of its own spots, and one who has hers to herself, or is
  // the last in it, takes it out as it is. Returns the numbers of the spots the picked players have. Those of others can change.
  function takeOut(r, picks) {
    const by = new Map(), got = [], bundles = new Map();
    for (const x of picks) {
      const [i, k] = x.split(':').map(Number), s = r.spots[i]; if (!s || s.state !== 'open' || s.players.length < 2 || !s.players[k]) continue;
      const name = s.players[k][0], at = isBundle(r, i) ? partsOf(r, i).find((q) => r.spots[q].players.some(([n]) => n === name)) : i;
      if (at !== i) bundles.set(i, s.note !== notesOf(partsOf(r, i).map((q) => r.spots[q])));
      by.set(at, [...(by.get(at) || []), r.spots[at].players.findIndex(([n]) => n === name)]);
    }
    for (const [i, ks] of by) {
      const s = r.spots[i], all = ks.length === s.players.length, top = topOf(r, i); if (all) leave(s);
      if (s.players.length === 1) { got.push(i); continue; }
      const out = ks.sort((a, b) => a - b).slice(0, all ? -1 : undefined);
      // What the spot has beyond its players, such as a team's cards, stays in it.
      const stay = s.players.reduce((a, [, p], k) => out.includes(k) ? a : a + p, 0) + Math.max(0, s.base - s.players.reduce((a, [, p]) => a + p, 0));
      const bases = split(s.base, [...out.map((k) => s.players[k][1]), stay]);
      if (!s.whole) s.whole = s.name;
      out.forEach((k, n) => {
        const j = r.spots.length, name = s.players[k][0];
        r.spots.push({ name: freeName(r, name, [i, top]), color: s.color, custom: true, base: bases[n], players: [[name, bases[n]]], state: 'open', price: 0, at: 0, note: '', from: i });
        for (const m of r.moves) if (m.to.includes(i)) m.to.push(j);
        got.push(j);
      });
      s.players = s.players.filter((_, k) => !out.includes(k)); s.base = bases[out.length];
      rename(r, i, top); if (all) got.push(i);
    }
    const out = got.map((i) => r.spots[i]), left = [...bundles].map(([i, own]) => [r.spots[i], own]); for (const [s, own] of left) refill(r, s, own, out[0]);
    return out.map((s) => r.spots.indexOf(s));
  }
  const topOf = (r, i) => r.spots[i].into ?? i;
  const leave = (s) => { if (s.state !== 'part') return; s.state = 'open'; delete s.into; delete s.picked; };
  // A bundle has what its spots have. Down to one, it ends, and that one is for sale by itself. own: its note was changed, so it
  // stays, and goes to the spot left, or to out, one that just left. The bundle gives up a name that one of them has now.
  function refill(r, s, own, out) {
    const j = r.spots.indexOf(s), idx = partsOf(r, j), of = idx.map((k) => r.spots[k]);
    if (of.length < 2) { of.forEach(leave); const x = of[0] || out; if (own && s.note && x) x.note = notesOf([x, s]); drop(r, j); return; }
    if (!own) s.note = notesOf(of);
    s.players = playersOf(of); s.base = of.reduce((a, x) => a + x.base, 0);
    if (freeName(r, s.name, [j, ...idx]) !== s.name) s.name = freeName(r, s.name.replace(OTHERS, '').slice(0, 80 - REST.length) + REST, [j, ...idx]);
  }
  const playersOf = (l) => l.flatMap((s) => s.players.map((p) => [...p])).sort((a, b) => b[1] - a[1]);
  const notesOf = (l) => l.map((s) => s.note).filter(Boolean).join(' · ').slice(0, 500);
  // Spots for sale become one, with their players, targets and notes. They stay in the run as its parts. A bundle among them gives
  // its spots, and is gone. Returns the new one's number.
  function join(r, idx, name) {
    const l = [...idx].sort((a, b) => a - b), of = l.map((i) => r.spots[i]), j = r.spots.length;
    r.spots.push({ name, color: host.mix([...new Set(of.map((s) => s.color))]), custom: true, base: of.reduce((a, s) => a + s.base, 0), players: playersOf(of),
      state: 'open', price: 0, at: 0, note: notesOf(of) });
    const made = r.spots[j], old = l.filter((i) => isBundle(r, i)).map((i) => [r.spots[i], partsOf(r, i)]);
    for (const s of of) { s.state = 'part'; s.into = j; }
    for (const [, parts] of old) for (const k of parts) r.spots[k].into = j;
    for (const [s] of old) drop(r, r.spots.indexOf(s));
    return r.spots.indexOf(made);
  }
  // The same for players of spots for sale, who leave those first. One who had a spot of her own goes back to that.
  function joinPlayers(r, picks, name) { const own = new Set(r.spots.filter((s) => s.from != null && !s.picked)), got = takeOut(r, picks); for (const i of got) if (r.spots[i].from != null && !own.has(r.spots[i])) r.spots[i].picked = true; return join(r, got, name); }
  // A name to start from: the one bundle's that others are put in, the spots' or the players' names joined, or none when that's too long.
  function nameFor(r) {
    const old = [...ui.sel].filter((i) => isBundle(r, i)); if (old.length === 1) return r.spots[old[0]].name;
    const l = ui.who.size ? [...ui.who].map((x) => { const [i, k] = x.split(':'); return r.spots[i].players[k][0].split(' ').pop(); }) : [...ui.sel].map((i) => r.type === 'player' && r.spots[i].players.length === 1 ? r.spots[i].name.split(' ').pop() : r.spots[i].name.replace(/ (FC|SC|CF)$/, ''));
    const name = l.join(' + '); return l.length <= 3 && name.length <= 40 ? name : '';
  }
  // Whether another spot has a name. What's going into the bundle can give it its own.
  const taken = (r, name, idx) => { const mine = (i) => idx.includes(i) || r.spots[i].state === 'part' && mine(r.spots[i].into); return r.spots.some((s, i) => !mine(i) && norm(s.name) === norm(name)); };
  // but: the spots that don't count, by number.
  const freeName = (r, name, but = []) => { const has = (x) => r.spots.some((s, k) => !but.includes(k) && norm(s.name) === norm(x)); let x = name, n = 2; while (has(x)) x = `${name} (${n++})`; return x; };
  // The name of a spot that players were taken out of, or came back to. A spot made in the editor is its Others only when one of
  // them has its name. top: the bundle it's in, or was in, whose name doesn't count.
  const restName = (s) => s.custom || s.whole.endsWith(REST) ? s.whole : s.whole + REST;
  function rename(r, i, top = topOf(r, i)) {
    const s = r.spots[i], left = s.players.length === 1 && s.base - s.players[0][1] <= 2;
    if (!r.spots.some((x) => x.from === i)) { s.name = s.whole; delete s.whole; return; }
    let name = left ? s.players[0][0] : restName(s); if (!left && r.spots.some((x) => x.from === i && norm(x.name) === norm(name))) name += REST;
    s.name = freeName(r, name, [i, top]);
  }
  // What a bundle holds, for the line under its name: [[name, target]], highest first. Its spots go by their names, and one made in
  // the editor by its players: the run doesn't have what it was made from. Empty for any other spot, and where it would only
  // repeat the name.
  const OTHERS = / - Others( \(\d+\))?$/;
  function holds(r, i) {
    const s = r.spots[i], made = (x) => x.custom && x.from == null && !OTHERS.test(x.whole || x.name), bare = (n) => norm(n).replace(/ \(\d+\)$/, '');
    // Every player of a spot was picked, and the last one kept it.
    const last = (x, k) => x.players.length === 1 && r.spots.some((y) => y.picked && y.from === k && y.into === i);
    const l = (isBundle(r, i) ? partsOf(r, i).flatMap((k) => { const x = r.spots[k]; return made(x) || last(x, k) ? x.players : [[x.name, x.base]]; }) : made(s) ? [...s.players] : []).sort((a, b) => b[1] - a[1]);
    return l.length === 1 && bare(l[0][0]) === bare(s.name) ? [] : l;
  }
  // That line: the first six and how many more, as the price sheet has three, or all of them.
  const HELD = 6;
  function holdsHtml(r, i, all) { const l = holds(r, i).map(([n]) => n), n = all ? l.length : HELD; return l.length ? `<small class="rholds">${esc(l.slice(0, n).join(', '))}${l.length > n ? ` +${l.length - n}` : ''}</small>` : ''; }
  // What Return can take: a bundle, and a player's own spot while the one she left is for sale, by itself or in a bundle.
  const isBundle = (r, i) => partsOf(r, i).length > 0;
  const canReturn = (r, idx) => idx.length > 0 && idx.every((i) => { const f = r.spots[i].from; return f != null ? r.spots[topOf(r, f)].state === 'open' : isBundle(r, i); });
  // The names of the spots that will have what goes back.
  function goesTo(r, idx) {
    const l = idx.flatMap((i) => r.spots[i].from != null ? [i] : partsOf(r, i)), back = l.filter((i) => idx.includes(i) || r.spots[i].picked && canReturn(r, [i]));
    return [...new Set(l.map((i) => {
      const k = back.includes(i) ? r.spots[i].from : i, s = r.spots[k], top = topOf(r, k), out = r.spots.map((_, x) => x).filter((x) => r.spots[x].from === k);
      if (top !== k && !idx.includes(top)) return r.spots[top].name;
      return !out.some((x) => back.includes(x)) ? s.name : out.every((x) => back.includes(x)) ? s.whole : restName(s);
    }))];
  }
  // Takes a spot out of the run. The numbers of the spots after it move up.
  function drop(r, i) {
    const to = (k) => k > i ? k - 1 : k;
    r.spots.splice(i, 1);
    for (const x of r.spots) { if (x.from === i) { delete x.from; delete x.picked; } if (x.from != null) x.from = to(x.from); if (x.into != null) x.into = to(x.into); }
    for (const m of r.moves) { m.from = to(m.from); m.to = m.to.filter((k) => k !== i).map(to); }
    if (r.sync) for (const x of r.sync.items) x.spots = x.spots.filter((k) => k !== i).map(to);
  }
  // A bundle is its spots again, and players picked for it go back to theirs. Their notes are as they were, unless
  // the bundle's was changed: then the first has it.
  function takeApart(r, i) {
    const s = r.spots[i], of = partsOf(r, i).map((k) => r.spots[k]);
    for (const x of of) { x.state = 'open'; delete x.into; }
    if (s.note !== notesOf(of)) of.forEach((x, k) => { x.note = k ? '' : s.note; });
    drop(r, i);
    const at = (x) => r.spots.indexOf(x), back = of.filter((x) => x.picked).map((x) => { delete x.picked; return x; }).filter((x) => canReturn(r, [at(x)])), homes = back.map((x) => r.spots[x.from]);
    if (back.length) giveBack(r, back.map(at));
    return [...new Set([...of.filter((x) => !back.includes(x)), ...homes].map((x) => topOf(r, at(x))))];
  }
  // Returns the numbers of the spots that have what went back.
  function returnAll(r, idx) {
    const all = idx.map((i) => r.spots[i]), at = (x) => r.spots.indexOf(x), own = all.filter((s) => s.from != null), got = own.length ? giveBack(r, own.map(at)).map((i) => r.spots[i]) : [];
    for (const s of all.filter((x) => !own.includes(x))) got.push(...takeApart(r, at(s)).map((i) => r.spots[i]));
    return [...new Set(got)].map(at).filter((i) => i >= 0);
  }
  // Players go back with their targets. A bundle with the spot they left in it has them too. The numbers of the spots after theirs move up.
  function giveBack(r, idx) {
    const homes = [...new Set(idx.map((i) => r.spots[i].from))].map((f) => r.spots[f]);
    const tops = new Map(homes.filter((h) => h.into != null).map((h) => { const s = r.spots[h.into]; return [s, s.note !== notesOf(partsOf(r, h.into).map((k) => r.spots[k]))]; }));
    for (const i of [...idx].sort((a, b) => b - a)) {
      const s = r.spots[i], home = r.spots[s.from];
      home.base += s.base; home.players.push(...s.players); home.players.sort((a, b) => b[1] - a[1]);
      if (s.note) home.note = [home.note, s.note].filter(Boolean).join(' · ').slice(0, 500);
      drop(r, i);
    }
    for (const h of homes) rename(r, r.spots.indexOf(h));
    for (const [s, own] of tops) refill(r, s, own);
    return [...new Set(homes.map((h) => topOf(r, r.spots.indexOf(h))))];
  }
  // A Whatnot order whose sale is undone is unmatched again, and a bundle goes back whole.
  function putBack(r, some) {
    const idx = [...new Set(some.flatMap((i) => bundleOf(r, i)))]; if (r.sync) for (const x of r.sync.items) if (x.spots.some((i) => idx.includes(i))) { for (const i of x.spots) if (!idx.includes(i)) idx.push(i); x.spots = []; delete x.hand; }
    for (const i of idx) { r.spots[i].state = 'open'; r.spots[i].price = 0; delete r.spots[i].free; delete r.spots[i].pending; delete r.spots[i].bundle; } r.moves = r.moves.filter((m) => !idx.includes(m.from));
  }

  // ---------- what's selected and asked ----------
  // row: the sold or unsold spot opened in the side list.
  // asking: 'finish' or 'delete', a question in the bar above. more: the unsold and removed spots, and the ignored orders, are listed.
  // naming: a bundle is being named. free: the sale being entered has no fees. of: the spots its price was typed for.
  // selling: Sell was pressed, and the price is asked for. pressed: where the last click was, 'bar' or 'list', or after Sell and Cancel what has the focus.
  // who: the players ticked in an opened spot, as 'spot:player'. Ticking one lets go of the spots selected, and the reverse.
  const ui = { sel: new Set(), who: new Set(), asking: null, bar: '', row: null, more: false, free: false, naming: false, selling: false, pressed: '', of: '' };
  // What's opened in the side list may have no place there once the mode changes.
  function closeSide() { ui.row = null; ui.more = false; }
  function clearSel() { ui.sel = new Set(); ui.who = new Set(); ui.asking = null; ui.row = null; ui.more = false; ui.free = false; ui.naming = false; ui.selling = false; }

  const CHEV = Page.icons.chev;
  // In streamer mode (lib/streamer.js) this window has asking and sold prices, and nothing of targets, totals or notes.
  const live = () => Streamer.on();
  function summaryHtml(copy) {
    const r = active(), t = totals(r), type = r.type === 'player' ? 'Player break' : 'Team break';
    const small = `<small>${r.finished ? `Finished ${esc(when(r.finished))}` : `Started ${esc(when(r.started))}`} · ${type}</small>`;
    let acts;
    if (ui.asking === 'finish') acts = `<span class="bq">Finish with ${plural(t.open, 'spot')} unsold?</span><button class="bbtn" data-rno>Cancel</button><button class="bbtn dark" id="rfinishyes">Finish</button>`;
    else if (ui.asking === 'delete') acts = '<span class="bq">Delete this run?</span><button class="bbtn" data-rno>Cancel</button><button class="bbtn dark" id="rdelyes">Delete</button>';
    else acts = `${copy}${r.finished ? '<button class="bbtn" id="rreopen">Reopen</button><button class="bbtn" id="rprint">Print</button>' : '<button class="bbtn" id="rfinish">Finish</button>'}`;
    return `<div class="bsum1">${live() ? '' : `<b id="btotal">${usd(t.price)}</b>`}${small}</div><div class="bchips">${r.boxes ? `<span class="bchip">${esc(r.boxes)}</span>` : ''}</div><div class="racts">${acts}</div>`;
  }
  // The same bar in a list of breaks: its places, and what it says in words. With sales pending, those give the total and its two parts.
  function moneyOf(r, t) {
    const { at } = barOf(t), paid = `Collected ${usd(t.received)}`, said = [t.waiting ? `Sales ${usd(t.collected)} (${paid}, Pending ${usd(t.pending)})` : paid, ...(t.even != null ? [`Break even ${usd(Math.round(t.even))}`] : []), `${goalName(r)} ${usd(t.price)}`].join(', ');
    return { said, sales: usd(t.collected), pending: t.waiting ? usd(t.pending) : '', got: at(t.got), wait: at(t.wait), even: t.even != null ? at(t.even) : null, goal: at(t.price) };
  }
  const whole = (x) => usd(Math.round(x) || 0);
  function sumOf(r, t) {
    const aim = goalName(r), low = aim[0].toLowerCase() + aim.slice(1);
    const even = t.even != null ? Math.round(t.even) : null, past = t.fill - t.price, over = even == null ? null : t.fill - t.even;
    const gap = past >= 0 ? `${whole(past)} over ${low}` : over == null ? `${whole(-past)} to ${low}` : over >= 0 ? `${whole(over)} over break even` : `${whole(-over)} to break even`;
    return { open: t.open, sold: t.sold - t.waiting, waiting: t.waiting, of: t.of, sales: t.collected, fees: t.fees, profit: t.collected - t.spent - t.fees, even: even == null ? null : usd(even), aim, target: usd(t.price), gap };
  }
  function unsold(target, even) {
    const none = { said: `Collected ${usd(0)}`, sales: usd(0), pending: '', got: '0%', even: null, goal: null };
    return target ? moneyOf({ plan: { goal: even != null } }, { price: Math.round(target), even, collected: 0, received: 0, fill: 0, got: 0 }) : none;
  }
  const get = (id) => own().list.find((r) => r.id === id) || null;
  function list() {
    const s = own();
    return [...s.list].sort((a, b) => b.started - a.started).map((r) => { const t = totals(r); return { id: r.id, breakId: r.breakId, name: r.name, label: when(r.started), small: `${r.finished ? 'Finished' : 'Running'} · ${live() ? t.sold : t.sold - t.waiting} of ${t.of} sold${t.waiting && !live() ? ` · ${t.waiting} pending` : ''}`, money: moneyOf(r, t), sum: sumOf(r, t), current: r.id === s.current }; });
  }

  // ---------- the actions: selling and removing spots, and giving players spots of their own ----------
  const feeBox = (id, r, free) => r.plan && r.plan.fee ? `<label class="rfee"><input type="checkbox" class="ck" id="${id}"${free ? '' : ' checked'}>Fees</label>` : '';
  function renderBar(r) {
    const c = costsOf(r), idx = [...ui.sel], n = idx.length;
    const cost = idx.reduce((a, i) => a + c[i], 0), asking = idx.reduce((a, i) => a + ask(c[i]), 0);
    // What's selected, with Clear beside it. While naming or selling, Cancel is after those instead.
    const clear = () => ui.selling || ui.naming ? '' : `<button class="eclr" id="rclear" aria-label="Clear selection">Clear</button>`;
    const what = (a, b, more = '') => `<span class="ewhat"><b>${esc(a)}</b><small>${esc(b)}${more}</small></span>${clear()}`, name = n <= 2 ? idx.map((i) => r.spots[i].name).join(', ') : `${n} spots`;
    // Bundling is for what isn't all one spot already. A run from before v7 whose targets moved keeps its spots.
    const from = new Set([...ui.who].map((x) => x.split(':')[0])), whole = from.size === 1 && ui.who.size === r.spots[[...from][0]].players.length;
    const bundles = !r.moves.length && (n > 1 || ui.who.size > 1 && !whole); if (!bundles) ui.naming = false;
    const naming = () => `<input id="rname" aria-label="Spot name" placeholder="Spot name" maxlength="40" autocomplete="off" value="${esc(nameFor(r))}"><button class="ego" id="rcreate">Create</button><button id="rnameno">Cancel</button>`;
    // The price is for the spots that were selected when Sell was pressed.
    if (ui.selling && (!n || ui.of !== idx.join())) { ui.selling = false; ui.free = false; }
    const pricing = () => `<span class="rfor"><label class="rpl" for="rprice">Sold for</label><input id="rprice" class="rprice" inputmode="decimal" autocomplete="off" value="${esc(usd(asking))}"></span>${feeBox('rfee', r, ui.free)}<button class="ego" id="rsellyes">Sell</button><button id="rsellno">Cancel</button>`;
    let h = '';
    if (ui.who.size) {
      const l = [...ui.who].map((x) => { const [i, k] = x.split(':').map(Number), s = r.spots[i]; return [s.players[k][0], live() ? asks(s, c[i])[k] : s.base ? s.players[k][1] * c[i] / s.base : 0]; }), m = l.length;
      h = what(m <= 2 ? l.map(([x]) => x).join(', ') : `${m} players`, `${live() ? 'Asking' : 'Target'} ${usd(Math.round(l.reduce((a, [, x]) => a + x, 0)))}`) + (ui.naming ? naming() : `<button class="ego" id="rout">Split</button>${bundles ? '<button id="rbundle">Bundle</button>' : ''}`);
    }
    else if (n) h = what(name, live() ? `Asking ${usd(asking)}` : `Target ${usd(ui.free ? idx.reduce((a, i) => a + goalOf(r, { free: true }, c[i]), 0) : cost)}`, !live() && r.plan && r.plan.goal && r.type === 'player' ? `<span class="rphone"> · Break even ${usd(Math.ceil(part(r, cost, ui.free ? spentOf : evenOf)))}</span>` : '')
      + (ui.selling ? pricing() : ui.naming ? naming() : `<button class="ego" id="rsell">Sell</button>${bundles ? '<button id="rbundle">Bundle</button>' : ''}${canReturn(r, idx) ? `<button id="rjoin" title="${esc(`Return ${idx.some((i) => r.spots[i].from == null) ? '' : 'to '}${goesTo(r, idx).join(', ')}`)}">Return</button>` : ''}<button id="rrem">Remove</button>`);
    $('#toolbar').classList.toggle('naming', ui.naming);
    // Redrawn only when it changes, so a price or a name being typed keeps its text and focus.
    // What had the focus keeps it, or passes it to the first action, or to Search when they go.
    if (h !== ui.bar || !$('#rsel').innerHTML) {
      const at = document.activeElement.closest('#rsel') && document.activeElement, caret = at && at.selectionStart, typed = $('#rprice') && ui.of === idx.join() ? $('#rprice').value : null;
      ui.bar = h; $('#rsel').innerHTML = h; $('#rsel').hidden = !h;
      if (typed != null && $('#rprice')) $('#rprice').value = typed;
      const same = at && at.id && $('#' + at.id), to = at && (same || $('#rsel .ego') || $('#q'));
      if (to) { to.focus({ preventScroll: true }); if (same && caret != null) to.setSelectionRange(caret, caret); }
    }
    ui.of = idx.join();
  }

  // ---------- the side: the money, and the spots that are sold or taken off the sale ----------
  // The bar runs from $0 to a little past the target. Its lines don't move, unless the sales go past its end.
  const barOf = (t) => { const full = Math.max(t.price / 0.94, t.fill) || 1; return { full, at: (x) => (100 * x / full).toFixed(2) + '%' }; };
  const goalName = (r) => r.plan && !r.plan.goal ? 'Break even' : 'Target';
  function moneyHtml(r, t) {
    const { full, at } = barOf(t);
    const mark = (k, l, x) => `<i class="rline ${k}" style="left:${at(x)}"></i><span class="rlab ${k}${x < full / 2 ? ' start' : ''}" style="left:${at(x)}">${l} ${usd(Math.round(x))}</span>`;
    return `<div class="rbig"><small class="vh">Sales</small><b>${usd(t.collected)}</b>${t.sold ? `<span>${gap(t.over)}</span>` : ''}</div>
      <div class="rprog"><div class="rfill"><i class="got" style="width:${at(t.got)}"></i>${t.waiting ? `<i class="wait" style="width:${at(t.wait)}"></i>` : ''}</div>${t.even != null ? mark('even', 'Break even', t.even) : ''}${mark('goal', goalName(r), t.price)}</div>`;
  }
  function renderSide(r, c) {
    const t = totals(r), paid = paidOf(r, c);
    $('#rmoney').hidden = live(); $('#rmoney').innerHTML = live() ? '' : moneyHtml(r, t);
    const inState = (st) => r.spots.map((_, i) => i).filter((i) => r.spots[i].state === st);
    const row = (i) => {
      const s = r.spots[i], open = ui.row === i, sold = s.state === 'sold', all = sold ? bundleOf(r, i) : [i], many = all.length > 1, sum = (f) => all.reduce((a, k) => a + f(k), 0), over = (k) => r.spots[k].price - goalOf(r, r.spots[k], c[k]), price = sum((k) => r.spots[k].price);
      const small = sold && !live() ? usd(price) : '', v = sold ? live() ? usd(price) : gap(sum(over)) : usd(s.state === 'kept' ? paid[i] : c[i]);
      return `<li${open ? ' class="on"' : ''}><button class="rrow${many ? ' many' : ''}" data-rrow="${i}" aria-expanded="${open}"><i style="background:${many ? `linear-gradient(${all.map((k, n) => `${esc(r.spots[k].color)} ${100 * n / all.length}% ${100 * (n + 1) / all.length}%`).join(', ')})` : esc(s.color)}" aria-hidden="true"></i><span>${all.map((k) => `<b>${esc(r.spots[k].name)}</b>${holdsHtml(r, k, open)}`).join('')}${small ? `<small>${small}</small>` : ''}</span><b class="rv">${v}</b></button>${open ? `<div class="redit">${many ? `<table class="rparts"><tbody>${all.map((k) => `<tr><th scope="row">${esc(r.spots[k].name)}</th><td>${usd(r.spots[k].price)}</td>${live() ? '' : `<td>${gap(over(k))}</td>`}</tr>`).join('')}</tbody></table>` : ''}
        ${sold ? `<label for="rsoldfor">Sold for</label><input id="rsoldfor" inputmode="decimal" autocomplete="off" value="${esc(usd(price))}"><div class="rticks">${feeBox('rsoldfee', r, s.free)}<label class="rfee"><input type="checkbox" class="ck" id="rpend"${s.pending ? ' checked' : ''}>Pending</label></div>` : ''}${live() ? '' : `<label for="rnotein">Note</label><textarea id="rnotein" rows="2" maxlength="500">${esc(s.note)}</textarea>`}
        <div><button class="bbtn" id="rback">Return</button><button class="bbtn dark" id="rdone">Done</button></div></div>` : ''}</li>`;
    };
    const sold = [...new Set(inState('sold').map((i) => bundleOf(r, i)[0]))].sort((a, b) => r.spots[b].at - r.spots[a].at || a - b), waiting = sold.filter((i) => r.spots[i].pending), paidFor = sold.filter((i) => !r.spots[i].pending), group = (idx) => idx.length ? `<ul>${idx.map(row).join('')}</ul>` : '';
    // The field being typed in keeps its text, focus and cursor when the list is redrawn.
    const el = document.activeElement, at = el && el.closest('.redit') && el.id && /^(INPUT|TEXTAREA)$/.test(el.tagName) && el.type !== 'checkbox' ? [el.id, el.value, el.selectionStart, el.selectionEnd] : null;
    // The unsold and removed spots are a line under the sold ones, which opens to list them under the record's headings.
    // Those removed in edit mode are names alone: the others took on their targets before the sale.
    // Whatnot orders that are ignored are counted apart, and come after them (lib/whatnot.js).
    const kept = inState('kept'), gone = inState('spread'), names = outOf(r), off = kept.length + gone.length + names.length, more = ui.more, orders = window.Whatnot ? Whatnot.ignored(r) : { count: 0, html: '' }, said = [off && `${off} removed`, orders.count && `${orders.count} ignored`].filter(Boolean).join(' · ');
    const offHtml = () => (kept.length ? `<h3>Unsold</h3>${group(kept)}` : '') + (gone.length + names.length ? `<h3>Removed</h3>${group(gone)}${names.length ? `<ul class="rgone">${names.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}` : '') + orders.html;
    const paidN = t.sold - t.waiting;
    $('#rsold').innerHTML = live() ? `<h2>Sold <small>${plural(t.sold, 'spot')}</small></h2>${group(sold)}` : `${t.waiting ? `<h2 class="wait">Pending <small>${plural(t.waiting, 'spot')}</small><b>${usd(t.pending)}</b></h2>${group(waiting)}` : ''}<h2>Sold <small>${plural(paidN, 'spot')}</small><b>${usd(t.received)}</b></h2>${group(paidFor)}${said ? `<button class="rmore" id="rmore" aria-expanded="${more}"><span>${said}</span><span class="chev">${CHEV}</span></button>${more ? offHtml() : ''}` : ''}`;
    const back = at && ui.row != null && $('#' + at[0]);
    if (back) { back.value = at[1]; back.focus({ preventScroll: true }); back.setSelectionRange(at[2], at[3]); }
  }

  // ---------- the list ----------
  const box = (s, i) => `<input type="checkbox" class="ck" data-rpick="${i}" aria-label="Select ${esc(s.name)}"${ui.sel.has(i) ? ' checked' : ''}>`;
  // A spot's players at their share of its target now.
  const share = (s, cost, p) => usd(Math.round(s.base ? p * cost / s.base : 0));
  // What each of a spot's players is asked for: its asking price split by their targets, adding up to it. What the spot has
  // beyond its players, such as a team's cards, keeps its part; a dollar or two is only from rounding.
  function asks(s, cost) { const rest = s.base - s.players.reduce((a, [, p]) => a + p, 0); return split(ask(cost), [...s.players.map(([, p]) => p), ...(rest > 2 ? [rest] : [])]); }
  // The same for a break that hasn't started. s: { base, players: [[name, target]] }, as start() takes its spots.
  const asksAt = (s) => asks(s, s.base);
  const figures = (s, cost) => live() ? asks(s, cost).map(usd) : s.players.map(([, p]) => share(s, cost, p));
  function panel(s, cost, i) {
    const figs = figures(s, cost);
    return Ranks.panel({ name: s.name, link: GroupView.openButton(`spot:${i}`, s.name), players: s.players.map(([n], k) => ({ name: n, figure: figs[k], ...(s.players.length > 1 ? { check: `<input type="checkbox" class="ck" data-rwho="${i}:${k}" aria-label="Select ${esc(n)}"${ui.who.has(`${i}:${k}`) ? ' checked' : ''}>` } : {}) })) });
  }
  const picked = (i) => [...ui.who].filter((x) => x.startsWith(i + ':')).length;
  const matcher = (q) => { const x = norm(q); return (s) => !x || norm(s.name).includes(x) || s.players.some(([n]) => norm(n).includes(x)); };
  function renderList(r, c, view) {
    const match = matcher(view.q), all = openOf(r), order = all.filter((i) => match(r.spots[i]));
    if (view.byName) order.sort((a, b) => r.spots[a].name.localeCompare(r.spots[b].name));
    $('#count').textContent = order.length === all.length ? plural(all.length, 'spot') : `${order.length} of ${plural(all.length, 'spot')}`;
    if (!all.length) { $('#list').innerHTML = ''; return; }
    if (!order.length) { $('#list').innerHTML = '<div class="empty"><p class="ebig">0</p><button class="btn ghost" data-clear-all>Clear filters</button></div>'; return; }
    const even = (i) => !live() && r.plan && r.plan.goal ? usd(Math.ceil(part(r, c[i], evenOf))) : '';
    if (r.type === 'player') {
      $('#list').innerHTML = `<table class="ptable rtable"><thead><tr><td class="c-ck"></td><th scope="col">Spot</th><th scope="col" class="c-team">Players</th>${live() ? '' : `${r.plan && r.plan.goal ? '<th scope="col" class="c-num c-even">Break even</th>' : ''}<th scope="col" class="c-num">Target</th>`}<th scope="col" class="c-num">Asking</th></tr></thead><tbody>${order.map((i) => {
        const s = r.spots[i], many = s.players.length !== 1, open = many && view.open.has('r' + i);
        const who = many ? `<button class="pmore" data-toggle="r${i}" aria-expanded="${open}" aria-label="${esc(s.name)}: ${plural(s.players.length, 'player')}">${plural(s.players.length, 'player')}${picked(i) ? ` · <b class="tsome">${picked(i)} selected</b>` : ''}<span class="chev">${CHEV}</span></button>` : esc(s.players[0][0]);
        const price = `<b>${usd(ask(c[i]))}</b>`;
        return `<tr class="group${ui.sel.has(i) ? ' sel' : ''}" data-rspot="${i}"><td class="c-ck">${box(s, i)}</td><th scope="row" class="c-name"><b class="pn">${esc(s.name)}</b>${holdsHtml(r, i, open)}${s.note && !live() ? `<span class="rnotet">${esc(s.note)}</span>` : ''}${many ? `<span class="pt pt-m">${who}</span>` : ''}</th><td class="c-team pt">${who}</td>${even(i) ? `<td class="c-num c-even">${even(i)}</td>` : ''}${live() ? '' : `<td class="c-num">${usd(c[i])}</td>`}<td class="c-num rp">${price}</td></tr>${open ? `<tr class="pxrow"><td colspan="${live() ? 4 : even(i) ? 6 : 5}">${panel(s, c[i], i)}</td></tr>` : ''}`;
      }).join('')}</tbody></table>`;
      return;
    }
    $('#list').innerHTML = `<div class="tgrid">${order.map((i) => {
      const s = r.spots[i], open = view.open.has('r' + i), rest = / - Others$/.test(s.name);
      return Ranks.card({ attrs: `data-rspot="${i}"`, said: `${s.name}: asking ${usd(ask(c[i]))}${live() ? '' : `, target ${usd(c[i])}`}`, color: s.color, name: rest ? { name: s.name.slice(0, -9), rest: '- Others' } : { name: s.name }, check: box(s, i),
        figure: `${holdsHtml(r, i, open)}<b>${usd(ask(c[i]))}</b>`, top: live() ? [] : [['Target', usd(c[i])], ...(even(i) ? [['Break even', even(i)]] : [])],
        note: s.note && !live() ? `<div class="rnotet">${esc(s.note)}</div>` : '', key: 'r' + i, players: s.players.length, some: picked(i), open, on: ui.sel.has(i) }) + (open ? panel(s, c[i], i) : '');
    }).join('')}</div>`;
  }

  // A spot for sale and the others beside it, biggest first, for its page.
  function spot(i) {
    const r = active(), s = r && !r.finished && r.spots[i]; if (!s || s.state !== 'open') return null;
    const c = costsOf(r), dot = (x) => GroupView.dot(x.color);
    return { label: 'For sale', items: openOf(r).map((k) => ({ id: String(k), name: r.spots[k].name, mark: dot(r.spots[k]), figure: usd(ask(c[k])) })), id: String(i), name: s.name, mark: dot(s), nums: [[usd(ask(c[i])), 'asking'], ...(live() ? [] : [[usd(c[i]), 'target']])],
      players: figures(s, c[i]).map((figure, k) => ({ name: s.players[k] && s.players[k][0], figure })).filter((p) => p.name), team: s.name.replace(/ - Others$/, ''), custom: s.custom, products: r.products };
  }

  // ---------- the record of a finished break: a balance sheet, printable ----------
  // Sales, less what the sold spots cost and the fees on them, is the profit. What the unsold spots cost is apart, under it:
  // the seller still has them. Then every spot, in columns with a total under the sold ones and one under the unsold, the same
  // as above. The spots removed from the break are a list of their own: the others took on what they'd have cost.
  function recordHtml(r) {
    const t = totals(r), paid = paidOf(r), p = r.plan, fees = !!(p && p.fee), all = placed(r).map((i) => ({ s: r.spots[i], i })), isSold = (x) => x.s.state === 'sold';
    const cents = (x) => { const n = Math.round(Math.abs(x) * 100) / 100; return !n ? '$—' : (x < 0 ? '−$' : '$') + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
    const profit = t.collected - t.spent - t.fees, sold = all.filter(isSold), left = all.filter((x) => x.s.state === 'open' || x.s.state === 'kept');
    // Spots whose cost was spread during a sale, before v7, are out of the break too.
    const out = [...outOf(r), ...r.spots.filter((s) => s.state === 'spread').map((s) => s.name)];
    const line = (a, b, cls = '') => `<tr class="${cls}"><th scope="row">${a}</th><td>${cents(b)}</td></tr>`, count = (l) => ` <small>${plural(l.length, 'spot')}</small>`;
    const spotRow = ({ s, i }) => { const own = s.state !== 'sold', got = own ? 0 : s.price, fee = got ? feeOf(r, s) : 0; return `<tr><th scope="row">${esc(s.name)}${holdsHtml(r, i, true)}${s.pending || s.note ? `<small>${[s.pending ? 'Pending' : '', esc(s.note)].filter(Boolean).join(' · ')}</small>` : ''}</th>${[paid[i], got, ...(fees ? [fee] : []), own ? 0 : got - fee - paid[i]].map((x) => `<td>${cents(x)}</td>`).join('')}</tr>`; };
    const sumRow = (name, cost, got, fee, rest) => `<tr class="rsum"><th scope="row">${name}</th>${[cost, got, ...(fees ? [fee] : []), rest].map((x) => `<td>${cents(x)}</td>`).join('')}</tr>`;
    const head = `<h2 class="rh">${esc(r.name)}</h2><p>${esc([r.set, r.boxes, r.type === 'player' ? 'Player break' : 'Team break', day(r.started)].filter(Boolean).join(' · '))}</p>`;
    if (live()) return `<article class="rdoc">${head}<table class="rspots"><thead><tr><th scope="col">Spot</th><th scope="col">Sold for</th></tr></thead><tbody>${sold.map(({ s, i }) => `<tr><th scope="row">${esc(s.name)}${holdsHtml(r, i, true)}</th><td>${cents(s.price)}</td></tr>`).join('')}</tbody></table></article>`;
    return `<article class="rdoc">${head}
      <table class="rsheet"><tbody>${line(`Sales${count(sold)}${t.waiting ? ` <small>${usd(t.pending)} pending</small>` : ''}`, t.collected)}${line('Costs', -t.spent)}${fees ? line(`Fees <small>${p.fee}%</small>`, -t.fees) : ''}${line('Profit', profit, 'rtotal')}${p && p.goal ? line('Target profit', p.goal, 'rgoal') : ''}</tbody></table>${left.length ? `<table class="rsheet rapart"><tbody>${line(`Unsold <small>${plural(left.length, 'spot')} at cost</small>`, t.unsold)}</tbody></table>` : ''}
      <table class="rspots"><thead><tr>${['Spot', 'Cost', 'Sold for', ...(fees ? ['Fees'] : []), 'Profit'].map((x) => `<th scope="col">${x}</th>`).join('')}</tr></thead>${sold.length ? `<tbody>${sold.map(spotRow).join('')}${sumRow('Total sold', t.spent, t.collected, t.fees, profit)}</tbody>` : ''}${left.length ? `<tbody class="rleft"><tr><th scope="colgroup" colspan="${fees ? 5 : 4}">Unsold</th></tr>${left.map(spotRow).join('')}${sumRow('Total unsold', t.unsold, 0, 0, 0)}</tbody>` : ''}</table>${out.length ? `<section class="rout"><h3>Removed <small>${plural(out.length, 'spot')}</small></h3><ul>${out.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></section>` : ''}</article>`;
  }

  // open: which spots show their players; q: the search, of the spots for sale; byName: sorted A–Z instead of by cost.
  function render(view) {
    const r = active(); if (!r) return;
    for (const i of ui.sel) if (!r.spots[i] || r.spots[i].state !== 'open') ui.sel.delete(i);
    for (const x of ui.who) { const [i, k] = x.split(':'), s = r.spots[i]; if (!s || s.state !== 'open' || !s.players[k]) ui.who.delete(x); }
    ui.open = view.open;
    if (ui.row != null && (!r.spots[ui.row] || r.spots[ui.row].state === 'open')) ui.row = null;
    const done = !!r.finished, list = $('#list');
    // Where the actions are on lines of their own, the bar grows as they open. The list keeps its place on the screen.
    const top = ui.drawn === r.id && $('#rcols').classList.contains('running') && list.offsetParent ? list.getBoundingClientRect().top : null;
    ui.drawn = r.id;
    $('#toolbar').hidden = $('#summary').hidden = $('#rside').hidden = done; if (done) $('#rmoney').hidden = true;
    $('#rcols').classList.toggle('running', !done);
    $('#list').classList.remove('tfocus');
    if (done) { $('#list').innerHTML = recordHtml(r); return; }
    const c = costsOf(r);
    renderBar(r); renderList(r, c, view); renderSide(r, c);
    const off = top == null ? 0 : list.getBoundingClientRect().top - top; if (off) window.scrollBy({ top: off, behavior: 'instant' });
    if (window.Whatnot) Whatnot.render();
  }

  // ---------- events ----------
  const focus = (s) => { const el = $(s); if (el) { el.focus({ preventScroll: true }); if (el.select && el.type !== 'checkbox') el.select(); } };
  const show = (i) => { const el = $(`#list [data-rspot="${i}"]`); if (el) el.scrollIntoView({ block: 'nearest' }); };
  // A spot or a player is ticked or cleared, here or while a break is edited, which passes its own change. Where the bar grows
  // over its box, the box moves down to just under it.
  function tick(box, change = () => { ui.asking = null; ui.naming = false; host.changed(); }) {
    const gap = () => $(box).getBoundingClientRect().top - $('#toolbar').getBoundingClientRect().bottom, was = gap();
    change(); focus(box);
    const now = gap(); if (was >= 0 && now < 0) window.scrollBy({ top: now - 28, behavior: 'instant' });
  }
  // After a sale or removal the search box is ready for the next team.
  function finishChange() { clearSel(); commit(); focus('#q'); }
  // A bundle is left selected, ready for a price, as a split is.
  function create() {
    const r = active(), el = $('#rname'), name = el.value.replace(/\s+/g, ' ').trim(); if (!name) { focus('#rname'); return; }
    const who = [...ui.who], idx = who.length ? [] : [...ui.sel];
    if (taken(r, name, idx)) { host.toast(`“${name}” is already in use`); focus('#rname'); return; }
    const j = who.length ? joinPlayers(r, who, name) : join(r, idx, name);
    clearSel(); ui.sel = new Set([j]); ui.open.clear(); if (window.Whatnot) Whatnot.forget(); commit(); host.toast(`${name} · ${plural(r.spots[j].players.length, 'player')}`); show(j); focus('#rsell');
  }
  // Back to the actions, with the same spots selected.
  function stopSelling() { ui.selling = false; ui.free = false; host.changed(); focus('#rsell'); }
  function stopNaming() { ui.naming = false; host.changed(); focus('#rbundle'); }
  function trySell() {
    const r = active(), v = parse($('#rprice').value);
    if (v == null) { host.toast('Invalid entry'); focus('#rprice'); return; }
    const idx = [...ui.sel]; sell(r, idx, v, ui.free); finishChange();
  }
  // The answer in focus keeps the run, so Enter pressed twice doesn't delete it.
  function askDelete() { if (!active()) return; ui.asking = 'delete'; host.changed(); focus('#bsummary [data-rno]'); }
  function click(e) {
    const r = active(); if (!r) return false;
    const t = e.target, is = (s) => t.closest(s), redraw = () => host.changed();
    // The price opens under the pointer, so the rest of a double click on Sell would land on Fees or a button. Where
    // the bar grows and shrinks, actions come and go there too, over a spot. An action comes back where Cancel was.
    const place = is('#rsel') ? 'bar' : is('#list') ? 'list' : '';
    if (e.detail > 1 && ui.pressed && ui.pressed !== place) { e.preventDefault(); if (ui.pressed[0] === '#') focus(ui.pressed); return true; }
    ui.pressed = is('#rsell') ? '#rprice' : is('#rsellno') ? '#rsell' : is('#rnameno') ? '#rbundle' : place;
    if (is('#rfinish')) { if (openOf(r).length) { ui.asking = 'finish'; redraw(); focus('#rfinishyes'); } else { clearSel(); r.finished = Date.now(); commit(); focus('#rprint'); } return true; }
    if (is('#rfinishyes')) { clearSel(); r.finished = Date.now(); commit(); focus('#rprint'); return true; }
    if (is('#rreopen')) { r.finished = null; commit(); focus('#rfinish'); return true; }
    if (is('#rprint')) { window.print(); return true; }
    if (is('#rdelyes')) { const s = own(); s.list = s.list.filter((x) => x !== r); s.current = null; clearSel(); commit(null, r.id); focus('#bmenu'); return true; }
    if (is('[data-rno]')) { const was = ui.asking; ui.asking = null; redraw(); focus(was === 'delete' ? '#bdelete' : '#rfinish'); return true; }
    if (is('#rfee')) { ui.free = !ui.free; redraw(); focus('#rfee'); return true; }
    if (is('#rsoldfee')) { flip(r, 'free', '#rsoldfee'); return true; }
    if (is('#rsell')) { ui.selling = true; redraw(); focus('#rprice'); return true; }
    if (is('#rsellyes')) { trySell(); return true; }
    if (is('#rsellno')) { stopSelling(); return true; }
    if (is('#rbundle')) { ui.naming = true; redraw(); focus('#rname'); return true; }
    if (is('#rcreate')) { create(); return true; }
    if (is('#rnameno')) { stopNaming(); return true; }
    if (is('#rrem')) { removeSpots(r, [...ui.sel]); finishChange(); return true; }
    // The new spots are left selected, ready for a price.
    if (is('#rout')) { const got = takeOut(r, [...ui.who]); clearSel(); ui.sel = new Set(got); ui.open.clear(); if (window.Whatnot) Whatnot.forget(); commit(); host.toast(got.length === 1 ? `${r.spots[got[0]].name} · 1 spot` : `${got.length} spots`); show(got[0]); focus('#rsell'); return true; }
    if (is('#rjoin')) { const own = [...ui.sel].every((i) => r.spots[i].from != null), homes = returnAll(r, [...ui.sel]); clearSel(); ui.open.clear(); if (window.Whatnot) Whatnot.forget(); commit(); host.toast(`Returned ${own ? 'to ' : ''}${homes.map((i) => r.spots[i].name).join(', ')}`); show(homes[0]); focus(`[data-rpick="${homes[0]}"]`); return true; }
    if (is('[data-rrow]')) { const i = Number(is('[data-rrow]').dataset.rrow); ui.row = ui.row === i ? null : i; redraw(); if (ui.row == null) focus(`[data-rrow="${i}"]`); else { const n = $('#rnotein') || $('#rsoldfor'); n.focus({ preventScroll: true }); n.setSelectionRange(n.value.length, n.value.length); } return true; }
    if (is('#rback')) { putBack(r, [ui.row]); ui.row = null; commit(); focus('#q'); return true; }
    if (is('#rpend')) { flip(r, 'pending', '#rpend'); return true; }
    if (is('#rdone')) { closeRow(); return true; }
    if (is('#rmore')) { ui.more = !ui.more; if (!ui.more && r.spots[ui.row] && r.spots[ui.row].state !== 'sold') ui.row = null; redraw(); focus('#rmore'); return true; }
    if (is('#rclear')) { clearSel(); redraw(); focus('#q'); return true; }
    const one = is('#list .tpanel .tp'), ck = one && one.querySelector('[data-rwho]');
    if (ck) { const k = ck.dataset.rwho; if (!ui.who.delete(k)) ui.who.add(k); ui.sel = new Set(); tick(`[data-rwho="${k}"]`); return true; }
    const g = is('#list .group');
    if (g && !is('.tmore, .pmore')) {
      const i = Number(g.dataset.rspot);
      if (!ui.sel.delete(i)) ui.sel.add(i);
      ui.who = new Set();
      tick(`[data-rpick="${i}"]`);
      return true;
    }
    return !!is('#list');
  }
  // Fees and Pending on the opened sale, for every spot sold in it. Pending moves it to the other list, where it's still open
  // and in view. A price that can't be read yet stays as it's typed.
  function flip(r, key, box) {
    const on = !r.spots[ui.row][key], typed = $('#rsoldfor').value;
    for (const i of bundleOf(r, ui.row)) if (on) r.spots[i][key] = true; else delete r.spots[i][key];
    commit();
    if (parse(typed) == null) $('#rsoldfor').value = typed;
    focus(box); for (const x of ['#rsold li.on', box]) $(x).scrollIntoView({ block: 'nearest' });
  }
  function closeRow() {
    const i = ui.row, p = $('#rsoldfor');
    if (p && parse(p.value) == null) { host.toast('Invalid entry'); focus('#rsoldfor'); return; }
    ui.row = null; host.changed(); focus(`[data-rrow="${i}"]`);
  }
  // A sold spot's price and a spot's note are saved as they're typed.
  function input(e) {
    const r = active(), s = r && r.spots[ui.row]; if (!s) return;
    if (e.target.id === 'rnotein') s.note = e.target.value.slice(0, 500);
    else if (e.target.id === 'rsoldfor') { const v = parse(e.target.value); if (v == null) return; const all = bundleOf(r, ui.row), p = shareOut(r, all, v); all.forEach((i, k) => { r.spots[i].price = p[k]; }); } else return;
    commit();
  }
  // Enter on a spot's or a player's checkbox goes up to the actions.
  function keydown(e) {
    if (e.key === 'Enter' && e.target.matches('#list .ck')) { if (ui.sel.size || ui.who.size) { e.preventDefault(); focus('#rsel .ego'); } }
    else if (e.target.id === 'rprice' && e.key === 'Enter') { e.preventDefault(); if (!e.repeat) trySell(); } // held since Sell, it isn't an answer
    else if (e.target.id === 'rname' && e.key === 'Enter') { e.preventDefault(); create(); }
    else if (e.key === 'Escape' && ui.naming) { e.stopPropagation(); stopNaming(); }
    else if (e.key === 'Escape' && ui.selling && e.target.closest('#toolbar')) { e.stopPropagation(); stopSelling(); }
    else if (e.key === 'Enter' && !e.shiftKey && e.target.closest('.redit') && e.target.tagName !== 'BUTTON') { e.preventDefault(); closeRow(); }
    else if (e.key === 'Escape' && ui.row != null && e.target.closest('#rside')) { e.stopPropagation(); closeRow(); }
    else if (e.key === 'Escape' && (ui.sel.size || ui.who.size) && e.target.closest('#toolbar')) { e.stopPropagation(); clearSel(); host.changed(); focus('#q'); }
  }

  // ---------- export and import: "RN1:" + base64 JSON { d: doc id, r: run } ----------
  const exportCode = (r) => 'RN1:' + btoa(unescape(encodeURIComponent(JSON.stringify({ d: String(host.doc() || 'local'), r }))));
  function importCode(code) {
    let x; try { x = JSON.parse(decodeURIComponent(escape(atob(String(code).trim().replace(/^RN1:/i, ''))))); } catch (e) { x = null; }
    const r = x && x.d && x.r && Array.isArray(x.r.spots) && x.r.spots.length ? clean(x.r) : null;
    if (!r) { host.toast('Unrecognized code'); return false; }
    const s = R.sets[String(x.d)] = R.sets[String(x.d)] || { current: null, list: [] }, i = s.list.findIndex((y) => y.id === r.id);
    // A run already here is shown rather than added twice; one that has moved on since keeps both copies.
    if (i >= 0 && JSON.stringify(s.list[i]) !== JSON.stringify(r)) { r.id = newId(); s.list.push(r); } else if (i < 0) s.list.push(r);
    s.current = r.id; clearSel(); commit();
    host.toast('Imported 1 run');
    return true;
  }

  const STYLES = `
  .toolbar[hidden], .summary[hidden] { display: none !important; }
  /* While a break sells, and while it's edited, the toolbar is one bar across the page, with Search and what acts on what's selected. Beside the two
     columns it's one line, as tall with nothing selected. On narrower screens the actions are under Search. */
  .toolbar.editing { min-height: 60px; margin-bottom: 12px; padding: 4px 14px 4px 10px; gap: 16px; }
  @media (min-width: 900px) { .toolbar.editing { flex-wrap: nowrap; } .toolbar.editing .search { flex: none; width: 260px; } .toolbar.editing .esel { flex: 1; flex-wrap: nowrap; } .toolbar.editing #rname { flex: 0 1 200px; } }
  @media (max-width: 899px) { .toolbar.editing { gap: 8px; padding: 8px 10px; } }
  /* The summary is a heading like Pending and Sold, and level with them. */
  :root { --for-sale: #6B3A5B; }
  #rcols.running .summary { flex-wrap: nowrap; min-height: 44px; margin: 0 0 6px; padding: 4px 6px 4px 16px; border-radius: 8px; background: var(--for-sale); color: #fff; } #rcols.running .summary .left { flex: 1; gap: 0 8px; }
  #rcols.running .summary .seglabel { color: inherit; } #rcols.running .summary .sortbtn { min-height: 36px; border-color: transparent; } #rcols.running .summary :focus-visible { outline-color: var(--mustard); }
  @media (max-width: 600px) { #rcols.running .summary .right { display: flex !important; } #rcols.running .summary .seglabel { display: none; } #rcols.running .summary .sortbtn { min-height: 44px; } }
  .rprice { width: 88px; height: 44px; box-sizing: border-box; padding: 0 12px; border: 0; border-radius: 6px; background: #fff; color: var(--ink); font-size: 16px; }
  .rsync:not([hidden]) { border-radius: 8px 8px 0 0; overflow: hidden; } .rsync:not([hidden]) + .rsold { border-radius: 0 0 8px 8px; }
  .racts { flex: none; } .bchip { white-space: nowrap; } .toolbar.editing .ewhat { flex: 1 1 auto; } .toolbar.editing .ewhat small { line-height: 1.25; }
  .rfor { display: inline-flex; align-items: center; gap: 8px; flex: none; }
  .rfee { display: inline-flex; align-items: center; gap: 7px; flex: none; min-height: 44px; font-size: 14px; font-weight: 600; white-space: nowrap; cursor: pointer; } .redit .rfee { margin: 0; color: var(--ink); display: flex; } .redit .rfee input { width: 22px; min-height: 0; height: 22px; padding: 0; }
  /* The name of what's being sold in full, on two lines if it needs them. */
  .toolbar.editing .ewhat b { white-space: normal; line-height: 1.2; }
  @media (max-width: 600px) { .toolbar.editing .rpl { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); } #rcols.running .ttop .tp { display: flex; } }
  .rphone { display: none; } @media (max-width: 600px) { .rphone { display: inline; } .rtable .c-even { display: none; } }
  .rpl { font-size: 13px; color: #D8D3BC; white-space: nowrap; }
  .racts { margin-left: auto; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  
  /* The money, beside the break's summary, and the sold list, beside the spots and level with the heading over them. On a narrow screen
     the money is under the summary and the list is last. */
  .rmoney, .rsold { background: var(--surface); } .rmoney { padding: 16px 16px 12px; border-radius: 8px; } .rsold { border-radius: 8px; overflow: hidden; }
  .rbig { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 12px; } .rbig span { font-size: 17px; font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; } .rbig b { font: 800 46px/1 var(--cond); font-variant-numeric: tabular-nums; }
  .rprog { position: relative; height: 58px; margin-top: 10px; } .rfill { position: absolute; left: 0; right: 0; top: 22px; display: flex; height: 14px; border-radius: 3px; overflow: hidden; background: var(--line); } .got { background: var(--sold); }
  /* What's pending is orange, on the bar and over its list. A white line parts it from the green. */
  .wait { background: var(--pitch); } .got + .wait { box-shadow: inset 2px 0 var(--surface); }
  /* Two lines on the bar. Break even is labeled above it and the target below, so the labels never meet, and each line
     reaches past the bar to its own label. */
  .rline { position: absolute; top: 4px; width: 3px; height: 34px; margin-left: -1.5px; background: var(--ink); } .rline.goal { top: 20px; background: var(--accent); }
  .rlab { position: absolute; top: 0; transform: translateX(-100%); padding-right: 6px; font-size: 13px; line-height: 17px; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; } .rlab.start { transform: none; padding: 0 0 0 6px; } .rlab.goal { top: 41px; color: var(--accent); }
  .rmore { width: 100%; display: flex; align-items: center; justify-content: space-between; min-height: 40px; padding: 0 16px; border: 0; border-top: 1px solid #EFEDE8; background: none; font-size: 13px; font-weight: 600; color: var(--muted); cursor: pointer; } .rmore .chev { transform: rotate(90deg); } .rmore[aria-expanded="true"] .chev { transform: rotate(-90deg); }
  .rsold h2.wait { background: var(--pitch); }
  .rsold h2 { min-height: 44px; box-sizing: border-box; display: flex; align-items: baseline; gap: 8px; margin: 0; padding: 9px 16px; background: var(--sold); color: #fff; } :is(.rsold h2, #rhead) { margin: 0; font: 800 22px var(--cond); text-transform: uppercase; letter-spacing: .04em; } .rsold h2 small, #rcols.running #count { font: 500 14px var(--body); text-transform: none; letter-spacing: 0; white-space: nowrap; } .rsold h2 b { margin-left: auto; font: inherit; letter-spacing: 0; }
  .rsold h3 { margin: 0; padding: 14px 16px 4px; font-size: 13px; font-weight: 700; color: var(--muted); } .rsold ul { margin: 0; padding: 0; list-style: none; } .rsold li + li { border-top: 1px solid #EFEDE8; }
  .rgone li { padding: 8px 16px 8px 32px; font-size: 15px; font-weight: 600; line-height: 1.3; overflow-wrap: anywhere; }
  .rrow { width: 100%; display: flex; align-items: center; gap: 10px; padding: 8px 16px; border: 0; background: none; text-align: left; font-size: 15px; color: var(--ink); cursor: pointer; } .rrow:hover { background: #FAF9F6; } .rrow > i { flex: none; width: 6px; height: 26px; border-radius: 3px; } .rrow > span { flex: 1; min-width: 0; line-height: 1.3; overflow-wrap: anywhere; } .rrow span b { font-weight: 600; } .rrow small { display: block; font-size: 13px; color: var(--muted); } .rrow small.rnotet { color: var(--ink); } .rv { font-variant-numeric: tabular-nums; }
  /* Spots sold together: their colors run down the side, and their parts of the price are listed when it's open. */
  .rrow.many > i { align-self: stretch; height: auto; margin: 3px 0; } .rrow.many span b { display: block; } .rrow.many .rv { flex: none; }
  .rparts { width: 100%; margin: 0 0 8px; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; } .rparts :is(th, td) { padding: 5px 0 5px 8px; border-bottom: 1px solid #E3DFD7; font-weight: 400; text-align: right; white-space: nowrap; } .rparts th { padding-left: 0; text-align: left; white-space: normal; overflow-wrap: anywhere; } .rparts td:last-child { font-weight: 600; }
  .rsold li.on, .rticks input { scroll-margin-top: var(--stick-h, 0px); } .rsold li.on { background: #FAF9F6; } .redit { padding: 2px 16px 14px 32px; } .redit label { display: block; margin: 6px 0 3px; font-size: 13px; color: var(--muted); } .redit :is(input, textarea) { width: 100%; box-sizing: border-box; min-height: 40px; padding: 8px 10px; border: 1px solid #8A857A; border-radius: 6px; background: #fff; color: var(--ink); font: 400 16px/1.35 var(--body); resize: vertical; } .redit > div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 4px; margin-top: 10px; } .redit > .rticks { justify-content: flex-start; gap: 0 24px; margin-top: 4px; }
  @media (max-width: 360px), (min-width: 900px) and (max-width: 1060px) { .redit > div .bbtn { padding: 0 8px; } }
  @media (min-width: 900px) {
    #rcols.running :is(.rtop:has(> #rmoney:not([hidden])), .rlow) { display: grid; grid-template-columns: minmax(0, 1fr) clamp(270px, 29%, 316px); column-gap: 16px; } #rcols.running .rlow { align-items: start; }
    #rcols.running #breakbar { display: grid; } #rcols.running .rmoney { margin-bottom: 12px; }
    #rcols.running .tgrid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .rmoney, .rside { border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9, 0 4px 12px rgba(0,0,0,.05); }
  }
  @media (max-width: 899px) {
    #rcols.running { display: flex; flex-direction: column; } #rcols.running :is(.rtop, .rlow, .rside) { display: contents; }
    #rcols.running .rmoney { margin-bottom: 10px; } #rcols.running .rsync { order: 1; } #rcols.running .toolbar { order: 2; } #rcols.running .rmain { order: 3; min-width: 0; } #rcols.running .rsold { order: 4; margin-top: 18px; border-radius: 8px; }
    .redit .bbtn, .rmore { min-height: 44px; }
  }
  /* What a bundle holds, under its name. On a card it has a line of its own over the price. */
  small.rholds { display: block; font: 400 13px/1.35 var(--body); color: var(--muted); letter-spacing: 0; text-transform: none; overflow-wrap: anywhere; } .tfig:has(> .rholds) { flex-wrap: wrap; } .tfig > .rholds { flex: 1 0 100%; margin-bottom: 6px; }
  /* On a phone it goes under the record's figures too, which are beside the name. */
  @media (max-width: 600px) { .rdoc { container-type: inline-size; } .rdoc .rspots .rholds { width: 100cqw; margin-right: -100cqw; font-size: inherit; } }
  div.rnotet { padding: 9px 14px; border-top: 1px solid #EFEDE8; font-size: 13px; line-height: 1.4; overflow-wrap: anywhere; } span.rnotet { display: block; font-weight: 400; font-size: 13px; white-space: normal; overflow-wrap: anywhere; }
  .rtable .rp { white-space: nowrap; } .rtable .rp small { color: var(--muted); } .rtable .c-num { font-variant-numeric: tabular-nums; }
  .rdoc { max-width: 816px; margin: 0 auto; padding: 44px 52px; box-sizing: border-box; background: var(--surface); border-radius: 10px; } .rdoc .rh { margin: 0 0 4px; font: 800 38px/1.1 var(--cond); text-transform: uppercase; } .rdoc p { margin: 0; color: var(--muted); }
  .rdoc h3 { margin: 28px 0 6px; font: 800 20px var(--cond); text-transform: uppercase; letter-spacing: .06em; } .rdoc table { width: 100%; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
  .rdoc :is(td, th) { padding: 7px 0 7px 12px; border-bottom: 1px solid #EFEDE8; text-align: right; font-weight: 400; vertical-align: top; } .rdoc tr > :first-child { padding-left: 0; text-align: left; } .rdoc thead th { font-size: 12px; font-weight: 600; color: var(--muted); } .rdoc .rt > * { font-weight: 700; } .rdoc th small { display: block; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
  .rdoc tr { break-inside: avoid; } .rdoc td { white-space: nowrap; }
  /* The balance sheet: a line over each total, and a double one under the profit. */
  .rdoc .rsheet { margin-top: 24px; font-size: 17px; } .rsheet th small { display: inline; margin-left: 6px; } .rsheet .rgoal > * { border: 0; padding-top: 9px; color: var(--muted); font-size: 14px; }
  .rsheet .rtotal > * { border-top: 1px solid var(--ink); border-bottom: 4px double var(--ink); font: 800 28px var(--cond); font-variant-numeric: tabular-nums; }
  .rdoc tr:has(+ :is(.rtotal, .rsum)) > * { border-bottom-color: var(--ink); }
  /* What the unsold spots cost is a sheet of its own. */
  .rdoc .rapart { margin-top: 28px; } .rapart tr > * { border-top: 1px solid #EFEDE8; }
  .rdoc .rspots { margin-top: 36px; } .rdoc .rspots thead th { border-bottom: 2px solid var(--ink); } .rdoc .rsum > * { border-top: 1px solid var(--ink); border-bottom: 0; font-weight: 700; }
  .rspots .rleft tr:first-child th { padding-top: 18px; font-weight: 700; color: var(--muted); } .rout { margin-top: 32px; break-inside: avoid; } .rdoc .rout h3 { margin: 0 0 6px; padding-bottom: 6px; border-bottom: 2px solid var(--ink); } .rout h3 small { font: 500 14px Barlow, system-ui, sans-serif; text-transform: none; letter-spacing: 0; color: var(--muted); } .rout ul { margin: 0; padding: 0; list-style: none; } .rout li { padding: 7px 0; border-bottom: 1px solid #EFEDE8; }
  @media (max-width: 600px) { .rdoc .rspots { font-size: 12px; } .rdoc { padding: 24px 14px; } .rdoc .rspots :is(td, th) { padding-left: 5px; } .rdoc .rspots tr > :first-child { padding-left: 0; overflow-wrap: anywhere; } }
  @media (max-width: 360px) { .rdoc .rspots { font-size: 10.5px; } .rdoc .rspots thead th { font-size: 10px; } .rdoc .rspots :is(td, th) { padding-left: 3px; } .rsheet { font-size: 14px; } .rdoc { padding: 24px 14px; } .rsheet th { overflow-wrap: anywhere; } }
  @media (max-width: 600px) { .toolbar.editing .esel { flex-wrap: wrap; } .toolbar.editing .esel > * { order: 2; } .toolbar.editing .esel > .ewhat { order: 0; } .toolbar.editing .esel > :is(.eclr, #rsellno) { order: 1; } .toolbar.editing .ewhat { flex: 1 0 calc(100% - 92px); } .racts { margin-left: 0; width: 100%; } .racts .bbtn, .racts .link { min-height: 44px; } .rdoc { padding: 24px 18px; } }
  @media (min-width: 601px) and (max-width: 899px) { .toolbar.editing .ewhat { flex-basis: 120px; } }
  @media (max-width: 899px) { .toolbar.editing.naming .ewhat { flex: 1 1 90px; } .toolbar.editing #rname { flex: 2 1 160px; } }
  @media (max-width: 360px) { .toolbar.editing #rname { flex-basis: 110px; } }
  /* With Return too, what's selected is on a line of its own over the actions, as on a phone. */
  @media (min-width: 601px) and (max-width: 760px) { .toolbar.editing .esel:has(#rjoin) { flex-wrap: wrap; } .esel:has(#rjoin) > * { order: 2; } .esel:has(#rjoin) > .ewhat { order: 0; flex: 1 0 calc(100% - 92px); } .esel:has(#rjoin) > .eclr { order: 1; } }
  @media print { .band, .breakbar, .rmoney, .toolbar, .summary, .prodrow, .rside, .foot, .fab, .toast { display: none !important; } body { background: #fff; } .wrap { max-width: none; padding: 0; margin: 0; } .rdoc { max-width: none; padding: 0; } }`;
  // Another window's Bundle, Split and Return change the spots' numbers. What's opened here stays with its spot, by name, or closes.
  function follow(old, now) {
    if (window.Whatnot) Whatnot.forget();
    const to = (i) => { const s = old && old.spots[i], k = s && now && now.id === old.id ? now.spots.findIndex((x) => x.name === s.name && x.state === 'open') : -1; return k < 0 ? null : k; };
    if (ui.open) for (const k of [...ui.open]) if (/^r\d+$/.test(k)) { const i = to(Number(k.slice(1))); ui.open.delete(k); if (i != null) ui.open.add('r' + i); }
    const at = GroupView.at(); if (old && at && at.kind === 'spot') { const i = to(Number(at.id)); if (String(i) !== at.id) GroupView.show(i == null ? null : { ...at, id: String(i) }); }
  }
  function mount(h) {
    host = h;
    if (!document.getElementById('run-styles')) { const s = document.createElement('style'); s.id = 'run-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    own(); saveMine();
    // Another window changed a run. When it isn't the one shown here, what's selected and typed here stays.
    const shown = () => { const r = active(); return r && JSON.stringify(clean(r)); };
    window.addEventListener('storage', (e) => {
      if (e.key !== KEY) return;
      const before = shown(), old = active(); R = keepMine(load(), mineOf(R)); saveMine();
      const same = before && shown() === before;
      if (!same) { clearSel(); follow(old, active()); }
      if (!same || BreakNav.page()) host.changed();
    });
  }
  // Those of the run shown. A finished one has none.
  function forSale() { const r = active(); if (!r || r.finished) return []; const c = costsOf(r); return openOf(r).map((i) => [r.spots[i].name, ask(c[i]), r.spots[i].players.map(([n]) => n)]); }

  window.Runs = { askDelete, closeSide, mount, ready: () => !!host, forSale, tick, ask, asks: asksAt, split, sellAt, putBack, commit, active, spot, pick, start, get, unsold, whole, all: () => own().list, list, summaryHtml, render, click, input, keydown, clearSel, importCode, exportCode: () => exportCode(active()) };
})();
