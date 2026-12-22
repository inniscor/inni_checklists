// Runs: breaks being sold (owner, Dec 21). Starting a saved break makes a run: a copy with its spots and their costs
// locked, so a 1/1 logged mid-break, or an edit to the saved break, changes nothing in it. A break can be run any
// number of times. Runs are kept in this browser (localStorage "cl:runs"), never in the doc; an export code (RN1:)
// moves one to another browser.
//
// Every spot has a cost (its share of the break price), an asking price (20% over, fixed) and a note, and is one of:
//   open    for sale
//   sold    for a price, the asking price unless changed
//   kept    removed, but counted as the owner's at its cost, as if purchased
//   spread  removed, its cost spread over the spots that were open at the time
// Spreads are kept as a list of moves replayed from the starting costs, so any of them can be undone and the costs
// still add up to the break price. A sold spot's price never moves.
//
// The money is only what's been collected and what hasn't: fees are part of the break price and aren't tracked here
// (owner, Dec 21). Left to collect = break price - collected - kept spots' costs.
//
// breakdown.html draws a run on the Break tab in place of the break:
//   Runs.mount({ doc, toast, changed })      doc(): this doc's id; changed(): redraw everything
//   Runs.active() → the run shown, or null;  Runs.pick(id|null);  Runs.start({ name, breakId, type, set, boxes, spots })
//   Runs.list() → [{ id, breakId, name, label, small, current }]
//   Runs.summaryHtml(menuButton)             the bar above (Export, Finish break; Print and Reopen once finished)
//   Runs.render({ q, byName, open })         the controls bar (#rmoney, #rsel, #rnote) and the list
//   Runs.click(e) / input(e) / keydown(e)    from the page's handlers; true when handled
//   Runs.importCode(code)
(function () {
  const KEY = 'cl:runs', MARKUP = 20;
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
  let seq = 0;
  const newId = () => 'rn' + Date.now().toString(36) + (seq++).toString(36);

  // ---------- storage: { sets: { <doc id>: { current, list: [run] } } } ----------
  const amount = (x) => { const n = Number(x); return Number.isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : 0; };
  function clean(r) {
    const text = (s, n) => String(s ?? '').slice(0, n);
    const spots = (Array.isArray(r && r.spots) ? r.spots : []).map((s) => ({
      name: text(s && s.name, 80) || 'Spot', color: /^#[0-9a-f]{6}$/i.test(s && s.color) ? s.color : '#D6D2C9', custom: !!(s && s.custom), base: Math.round(amount(s && s.base)),
      stats: Array.isArray(s && s.stats) && s.stats.length === 5 ? s.stats.map((x) => Math.round(Number(x) || 0)) : null,
      players: (Array.isArray(s && s.players) ? s.players : []).filter(Array.isArray).map((p) => [text(p[0], 80), Math.round(amount(p[1]))]),
      state: ['sold', 'kept', 'spread'].includes(s && s.state) ? s.state : 'open', price: amount(s && s.price), note: text(s && s.note, 500) }));
    const ok = (i) => Number.isInteger(i) && i >= 0 && i < spots.length;
    const moves = (Array.isArray(r && r.moves) ? r.moves : []).map((m) => ({ from: m && m.from, to: (Array.isArray(m && m.to) ? m.to : []).filter((i) => ok(i) && i !== m.from) }))
      .filter((m, i, all) => ok(m.from) && m.to.length && spots[m.from].state === 'spread' && all.findIndex((x) => x.from === m.from) === i);
    // A removed spot with nowhere recorded for its cost would lose it: it counts as kept.
    spots.forEach((s, i) => { if (s.state === 'spread' && !moves.some((m) => m.from === i)) s.state = 'kept'; });
    return { id: text(r && r.id, 40) || newId(), breakId: text(r && r.breakId, 40), name: text(r && r.name, 60) || 'Break', set: text(r && r.set, 120), boxes: text(r && r.boxes, 300),
      type: r && r.type === 'player' ? 'player' : 'team', started: Number(r && r.started) || Date.now(), finished: Number(r && r.finished) || null, spots, moves };
  }
  function load() {
    let raw; try { raw = JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch (e) { raw = {}; }
    const sets = {};
    for (const [d, s] of Object.entries(raw.sets || {})) { const list = (Array.isArray(s && s.list) ? s.list : []).map(clean).filter((r) => r.spots.length); sets[d] = { current: list.some((r) => r.id === s.current) ? s.current : null, list }; }
    return { sets };
  }
  let R = load(), host = null;
  const own = () => { const d = String(host && host.doc() || 'local'); return (R.sets[d] = R.sets[d] || { current: null, list: [] }); };
  const active = () => host ? own().list.find((r) => r.id === own().current) || null : null;
  // A run that can't be stored would be lost on a reload, so say so.
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(R)); } catch (e) { host.toast('Save error: browser storage'); } };
  function commit() { save(); host.changed(); }

  // ---------- the money ----------
  // Split a total over some weights: whole dollars, or cents when the total has them, adding up exactly.
  function split(total, weights) {
    const unit = Number.isInteger(total) ? 1 : 100, t = Math.round(total * unit), sum = weights.reduce((a, b) => a + b, 0);
    const raw = weights.map((w) => sum ? t * w / sum : t / weights.length), out = raw.map(Math.floor);
    let left = t - out.reduce((a, b) => a + b, 0);
    for (const i of raw.map((_, i) => i).sort((a, b) => (raw[b] - out[b]) - (raw[a] - out[a]) || raw[b] - raw[a])) { if (left-- <= 0) break; out[i]++; }
    return out.map((x) => x / unit);
  }
  // Each spot's cost now. A spread spot keeps showing the cost it had when it was removed.
  function costsOf(r, moves = r.moves) {
    const c = r.spots.map((s) => s.base);
    for (const m of moves) { const add = split(c[m.from], m.to.map((i) => c[i])); m.to.forEach((i, k) => { c[i] += add[k]; }); }
    return c;
  }
  const openOf = (r) => r.spots.map((_, i) => i).filter((i) => r.spots[i].state === 'open');
  function totals(r) {
    const c = costsOf(r), sum = (st, f) => r.spots.reduce((a, s, i) => a + (s.state === st ? f(s, i) : 0), 0);
    const price = r.spots.reduce((a, s) => a + s.base, 0), collected = sum('sold', (s) => s.price), kept = sum('kept', (s, i) => c[i]);
    return { price, collected, kept, left: price - collected - kept, asking: sum('open', (s, i) => ask(c[i])), sold: r.spots.filter((s) => s.state === 'sold').length, open: openOf(r).length, of: r.spots.filter((s) => s.state !== 'spread' && s.state !== 'kept').length };
  }

  // ---------- changes ----------
  function start(x) {
    const r = clean({ ...x, id: newId(), started: Date.now() }); if (!r.spots.length) return;
    own().list.push(r); own().current = r.id; clearSel(); commit();
  }
  const pick = (id) => { if (own().current === id) return; own().current = id; clearSel(); commit(); };
  function sell(r, idx, total) { const c = costsOf(r), p = split(total, idx.map((i) => ask(c[i]))); idx.forEach((i, k) => { r.spots[i].state = 'sold'; r.spots[i].price = p[k]; }); }
  // Remove spots, spreading each one's cost over the spots left open, or keeping them at cost.
  function removeSpots(r, idx, how) {
    const to = openOf(r).filter((i) => !idx.includes(i));
    for (const i of idx) { r.spots[i].state = how; if (how === 'spread') r.moves.push({ from: i, to: [...to] }); }
  }
  function putBack(r, idx) { for (const i of idx) { r.spots[i].state = 'open'; r.spots[i].price = 0; } r.moves = r.moves.filter((m) => !idx.includes(m.from)); }

  // ---------- what's selected and asked ----------
  // mode: 'price' while a sold spot's price is changed, 'remove' while a removal is chosen; how: spread or kept.
  // asking: 'finish' or 'delete', a question in the bar above.
  const ui = { sel: new Set(), mode: null, how: 'spread', asking: null, bar: '', noteFor: null };
  function clearSel() { ui.sel = new Set(); ui.mode = null; ui.asking = null; }

  const X = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 2l8 8M10 2l-8 8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  const CHEV = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.2 2.2 8 6 4.2 9.8" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  function summaryHtml(menu) {
    const r = active(), t = totals(r), type = r.type === 'player' ? 'Player break' : 'Team break';
    const small = `<small>${r.finished ? `Finished ${esc(when(r.finished))}` : `Started ${esc(when(r.started))}`} · ${type}</small>`;
    let acts;
    if (ui.asking === 'finish') acts = `<span class="bq">Finish with ${plural(t.open, 'spot')} unsold?</span><button class="bbtn" data-rno>Keep selling</button><button class="bbtn dark" id="rfinishyes">Finish</button>`;
    else if (ui.asking === 'delete') acts = '<span class="bq">Delete this run?</span><button class="bbtn" data-rno>Keep</button><button class="bbtn dark" id="rdelyes">Delete</button>';
    else acts = `<button class="link" id="rdel">Delete</button><button class="bbtn" id="rexport">Export</button>${r.finished ? '<button class="bbtn" id="rreopen">Reopen</button><button class="bbtn" id="rprint">Print</button>' : '<button class="bbtn" id="rfinish">Finish break</button>'}`;
    return `<div class="bsum1">${menu}<b id="btotal">${usd(t.price)}</b>${small}</div><div class="bchips">${r.boxes ? `<span class="bchip">${esc(r.boxes)}</span>` : ''}</div><div class="racts">${acts}</div>`;
  }
  function list() {
    const s = own();
    return [...s.list].sort((a, b) => b.started - a.started).map((r) => { const t = totals(r); return { id: r.id, breakId: r.breakId, name: r.name, label: when(r.started), small: `${r.finished ? 'Finished' : 'Running'} · ${t.sold} of ${t.of} sold`, current: r.id === s.current }; });
  }

  // ---------- the controls bar ----------
  function renderBar(r, view) {
    const t = totals(r), c = costsOf(r), cell = (l, v, cls) => `<div${cls ? ` class="${cls}"` : ''}><small>${l}</small><b>${v}</b></div>`;
    $('#rmoney').innerHTML = cell('Sold', `${t.sold} of ${t.of}`) + cell('Collected', usd(t.collected)) + (t.kept ? cell('Yours', usd(t.kept)) : '') + (t.left > 0 ? cell('Left to collect', usd(t.left)) : cell('Over break price', usd(-t.left))) + cell('Unsold, at asking', usd(t.asking), 'r');
    const idx = [...ui.sel], n = idx.length, all = (st) => n > 0 && idx.every((i) => r.spots[i].state === st);
    const cost = idx.reduce((a, i) => a + c[i], 0), asking = idx.reduce((a, i) => a + ask(c[i]), 0), one = n === 1 ? r.spots[idx[0]] : null;
    const what = (a, b) => `<span class="ewhat"><b>${esc(a)}</b><small>${esc(b)}</small></span>`, name = one ? one.name : n === 2 ? idx.map((i) => r.spots[i].name).join(', ') : `${n} spots`;
    const clear = `<button class="ex" id="rclear" aria-label="Clear selection" title="Clear selection">${X}</button>`;
    const price = (v, go) => `<label class="rpl" for="rprice">Sold for</label><input id="rprice" class="rprice" inputmode="decimal" autocomplete="off" value="${esc(usd(v))}"><button class="ego" id="rsell">${go}</button>`;
    let h = '';
    if (n && ui.mode === 'remove') {
      const rest = view.preview ? view.preview.to : [], before = rest.reduce((a, i) => a + c[i], 0);
      h = what(`Remove ${name}?`, `Cost ${usd(cost)}`)
        + (rest.length ? `<button class="ropt" data-how="spread" aria-pressed="${ui.how === 'spread'}">Spread it<small>${plural(rest.length, 'spot')} ${rest.length === 1 ? 'goes' : 'go'} up ${before ? `about ${Math.round(100 * cost / before)}%` : ''}</small></button>` : '')
        + `<button class="ropt" data-how="kept" aria-pressed="${ui.how === 'kept'}">Keep it<small>${usd(cost)} counts as yours</small></button><button class="ego" id="rremyes">Remove</button>` + clear;
    } else if (all('open')) h = what(name, `Cost ${usd(cost)} · asking ${usd(asking)}`) + price(asking, 'Sold') + '<button id="rrem">Remove</button>' + clear;
    else if (one && one.state === 'sold') h = what(name, `Sold for ${usd(one.price)} · cost ${usd(cost)}`) + (ui.mode === 'price' ? price(one.price, 'Change') : '<button id="rchange">Change price</button><button id="rback">Undo sale</button>') + clear;
    else if (all('sold')) h = what(name, `Sold for ${usd(idx.reduce((a, i) => a + r.spots[i].price, 0))}`) + '<button id="rback">Undo sales</button>' + clear;
    else if (n && idx.every((i) => r.spots[i].state === 'kept' || r.spots[i].state === 'spread')) h = what(name, one ? `${one.state === 'kept' ? 'Yours' : 'Removed'} · cost ${usd(cost)}` : 'Removed') + '<button id="rback">Put back</button>' + clear;
    else if (n) h = what(name, '') + clear;
    // Redrawn only when it changes, so a price being typed keeps its text and focus.
    if (h !== ui.bar || !$('#rsel').innerHTML) { ui.bar = h; $('#rsel').innerHTML = h; }
    const note = $('#rnote'), i = one && ui.mode !== 'remove' ? idx[0] : null, key = i == null ? null : r.id + ':' + i;
    note.hidden = i == null;
    if (key !== ui.noteFor || !note.innerHTML) { ui.noteFor = key; note.innerHTML = i == null ? '' : `<input id="rnotein" maxlength="500" autocomplete="off" aria-label="Note for ${esc(one.name)}" placeholder="Note for ${esc(one.name)}" value="${esc(one.note)}">`; }
  }

  // ---------- the list ----------
  const STATE = { sold: ['Sold', 'sold'], kept: ['Yours', 'kept'], spread: ['Removed', 'gone'] };
  const tag = (s) => s.state === 'open' ? '' : `<span class="rst ${STATE[s.state][1]}">${STATE[s.state][0]}</span>`;
  const box = (s, i) => `<input type="checkbox" class="ck" data-rpick="${i}" aria-label="Select ${esc(s.name)}"${ui.sel.has(i) ? ' checked' : ''}>`;
  // A spot's players at their share of its cost now (it changes when another spot's cost is spread).
  const share = (s, cost, p) => usd(Math.round(s.base ? p * cost / s.base : 0));
  function panel(s, cost) {
    return `<section class="tpanel" aria-label="${esc(s.name)} players"><h3>${esc(s.name)} · ${plural(s.players.length, 'player')}</h3><div class="tpl">${s.players.map(([n, p]) => `<div class="tp"><div class="tpn"><span class="pname">${esc(n)}</span></div><b>${share(s, cost, p)}</b></div>`).join('')}</div></section>`;
  }
  function renderList(r, c, view, up) {
    const q = norm(view.q), match = (s) => !q || norm(s.name).includes(q) || s.players.some(([n]) => norm(n).includes(q));
    let order = r.spots.map((_, i) => i).filter((i) => match(r.spots[i]));
    if (view.byName) order.sort((a, b) => r.spots[a].name.localeCompare(r.spots[b].name));
    $('#count').textContent = order.length === r.spots.length ? plural(order.length, 'spot') : `${order.length} of ${r.spots.length} spots`;
    if (!order.length) { $('#list').innerHTML = '<div class="empty"><p class="ebig">0</p><button class="btn ghost" data-clear-all>Clear filters</button></div>'; return; }
    if (r.type === 'player') {
      $('#list').innerHTML = `<table class="ptable rtable"><thead><tr><td class="c-ck"></td><th scope="col">Spot</th><th scope="col" class="c-team">Players</th><th scope="col" class="c-num">Cost</th><th scope="col" class="c-num">Price</th></tr></thead><tbody>${order.map((i) => {
        const s = r.spots[i], many = s.players.length !== 1, open = many && view.open.has('r' + i);
        const who = many ? `<button class="pmore" data-toggle="r${i}" aria-expanded="${open}" aria-label="${esc(s.name)}: ${plural(s.players.length, 'player')}">${plural(s.players.length, 'player')}<span class="chev">${CHEV}</span></button>` : esc(s.players[0][0]);
        const price = s.state === 'sold' ? `<b>${usd(s.price)}</b> ${tag(s)}` : s.state === 'open' ? `<b>${usd(ask(c[i]))}</b> <small${up.has(i) ? ' class="rup"' : ''}>asking</small>` : tag(s);
        return `<tr class="group${s.state === 'open' ? '' : ' rdone'}${ui.sel.has(i) ? ' sel' : ''}" data-rspot="${i}"><td class="c-ck">${box(s, i)}</td><th scope="row" class="c-name"><b class="pn">${esc(s.name)}</b>${s.note ? `<span class="rnotet">${esc(s.note)}</span>` : ''}${many ? `<span class="pt pt-m">${who}</span>` : ''}</th><td class="c-team pt">${who}</td><td class="c-num">${usd(c[i])}</td><td class="c-num rp">${price}</td></tr>${open ? `<tr class="pxrow"><td colspan="5">${panel(s, c[i])}</td></tr>` : ''}`;
      }).join('')}</tbody></table>`;
      return;
    }
    $('#list').innerHTML = `<div class="tgrid">${order.map((i) => {
      const s = r.spots[i], open = view.open.has('r' + i), on = ui.sel.has(i), big = s.state === 'sold' ? s.price : s.state === 'open' ? ask(c[i]) : c[i];
      const st = s.stats, foot = st ? `<div class="tfoot">${plural(st[0], 'card')} · ${plural(st[1], 'auto')} · ${plural(st[2], 'case hit')}<br>${st[3]} of ${st[4]} 1/1s live</div>` : '';
      const said = s.state === 'sold' ? `sold for ${usd(s.price)}` : s.state === 'open' ? `asking ${usd(big)}` : STATE[s.state][0];
      return `<article class="tcard group${open ? ' open' : ''}${on ? ' sel' : ''}${s.state === 'open' ? '' : ' rdone'}" data-rspot="${i}" aria-label="${esc(s.name)}: ${said}, cost ${usd(c[i])}">
        <span class="trule" style="background:${esc(s.color)}" aria-hidden="true"></span>
        <div class="thead"><h2>${/ - Others$/.test(s.name) ? `${esc(s.name.slice(0, -9))} <span class="rest">- Others</span>` : esc(s.name)}</h2>${box(s, i)}</div>
        <div class="tfig"><b>${usd(big)}</b>${s.state === 'open' ? `<small class="rask${up.has(i) ? ' rup' : ''}">asking</small>` : tag(s)}<span>Cost ${usd(c[i])}</span></div>
        <div class="ttop">${s.players.slice(0, 3).map(([n, p]) => `<div class="tp"><span>${esc(n)}</span><span>${share(s, c[i], p)}</span></div>`).join('')}</div>
        ${s.note ? `<div class="rnotet">${esc(s.note)}</div>` : ''}${foot}
        <button class="tmore" data-toggle="r${i}" aria-expanded="${open}"><span>${plural(s.players.length, 'player')}</span><span class="chev">${CHEV}</span></button></article>${open ? panel(s, c[i]) : ''}`;
    }).join('')}</div>`;
  }

  // ---------- the record of a finished break: printable ----------
  // Two results (owner, Dec 21): the cash, and with kept spots counted at their cost.
  function recordHtml(r) {
    const t = totals(r), c = costsOf(r), kept = r.spots.filter((s) => s.state === 'kept'), cash = t.collected - t.price;
    const row = (a, b, cls) => `<tr${cls ? ` class="${cls}"` : ''}><th scope="row">${a}</th><td>${b}</td></tr>`;
    const got = (s) => s.state === 'sold' ? usd(s.price) : s.state === 'open' ? 'Unsold' : STATE[s.state][0];
    return `<article class="rdoc"><h2 class="rh">${esc(r.name)}</h2><p>${esc([r.set, r.boxes, r.type === 'player' ? 'Player break' : 'Team break', day(r.started)].filter(Boolean).join(' · '))}</p>
      <h3>Result</h3><table>${row('Collected', usd(t.collected))}${row('Break price', usd(-t.price))}${row('Cash', usd(cash), 'rt')}${kept.length ? row(`${esc(kept.length <= 3 ? kept.map((s) => s.name).join(', ') : plural(kept.length, 'spot'))}, kept at cost`, usd(t.kept)) + row('With kept spots', usd(cash + t.kept), 'rt') : ''}</table>
      <h3>Spots</h3><table class="rspots"><thead><tr><th scope="col">Spot</th><th scope="col">Cost</th><th scope="col">Asking</th><th scope="col">Sold for</th></tr></thead><tbody>${r.spots.map((s, i) => `<tr><th scope="row">${esc(s.name)}${s.note ? `<small>${esc(s.note)}</small>` : ''}</th><td>${usd(c[i])}</td><td>${usd(ask(c[i]))}</td><td>${got(s)}</td></tr>`).join('')}</tbody></table></article>`;
  }

  // open: which spots show their players; q: the search; byName: sorted A–Z instead of by cost.
  function render(view) {
    const r = active(); if (!r) return;
    for (const i of ui.sel) if (!r.spots[i]) ui.sel.delete(i);
    if (!ui.sel.size) ui.mode = null;
    const done = !!r.finished;
    $('#toolbar').hidden = $('#summary').hidden = done;
    $('#list').classList.remove('tfocus');
    if (done) { $('#list').innerHTML = recordHtml(r); return; }
    // Choosing Spread shows the new prices before it's confirmed.
    let c = costsOf(r); const up = new Set(), v = { ...view };
    if (ui.mode === 'remove') {
      const from = [...ui.sel], to = openOf(r).filter((i) => !ui.sel.has(i));
      v.preview = { to };
      if (!to.length) ui.how = 'kept';
      if (ui.how === 'spread') { const was = c; c = costsOf(r, [...r.moves, ...from.map((f) => ({ from: f, to }))]); to.forEach((i) => { if (c[i] !== was[i]) up.add(i); }); }
    }
    renderBar(r, v); renderList(r, c, v, up);
  }

  // ---------- events ----------
  const focus = (s) => { const el = $(s); if (el) { el.focus({ preventScroll: true }); if (el.select && el.type !== 'checkbox') el.select(); } };
  // After a sale or removal the search box is ready for the next team.
  function finishChange() { clearSel(); commit(); focus('#q'); }
  function trySell() {
    const r = active(), v = parse($('#rprice').value);
    if (v == null) { host.toast('Enter a price, like $120'); focus('#rprice'); return; }
    sell(r, [...ui.sel], v); finishChange();
  }
  function click(e) {
    const r = active(); if (!r) return false;
    const t = e.target, is = (s) => t.closest(s), redraw = () => host.changed();
    if (is('#rexport')) { MyTeams.exportCopy(exportCode(r)); return true; }
    if (is('#rfinish')) { if (openOf(r).length) { ui.asking = 'finish'; redraw(); focus('#rfinishyes'); } else { clearSel(); r.finished = Date.now(); commit(); focus('#rprint'); } return true; }
    if (is('#rfinishyes')) { clearSel(); r.finished = Date.now(); commit(); focus('#rprint'); return true; }
    if (is('#rreopen')) { r.finished = null; commit(); focus('#rfinish'); return true; }
    if (is('#rprint')) { window.print(); return true; }
    if (is('#rdel')) { ui.asking = 'delete'; redraw(); focus('#rdelyes'); return true; }
    if (is('#rdelyes')) { const s = own(); s.list = s.list.filter((x) => x !== r); s.current = null; clearSel(); commit(); focus('#bmenu'); return true; }
    if (is('[data-rno]')) { const was = ui.asking; ui.asking = null; redraw(); focus(was === 'delete' ? '#rdel' : '#rfinish'); return true; }
    if (is('#rsell')) { trySell(); return true; }
    if (is('#rrem')) { ui.mode = 'remove'; ui.how = 'spread'; redraw(); focus('.ropt'); return true; }
    if (is('.ropt')) { ui.how = is('.ropt').dataset.how; redraw(); focus(`.ropt[data-how="${ui.how}"]`); return true; }
    if (is('#rremyes')) { removeSpots(r, [...ui.sel], ui.how); finishChange(); return true; }
    if (is('#rchange')) { ui.mode = 'price'; redraw(); focus('#rprice'); return true; }
    if (is('#rback')) { putBack(r, [...ui.sel]); ui.mode = null; commit(); focus('#rprice'); return true; }
    if (is('#rclear')) { clearSel(); redraw(); focus('#q'); return true; }
    const g = is('#list .group');
    if (g && !is('.tmore, .pmore')) {
      const i = Number(g.dataset.rspot);
      if (!ui.sel.delete(i)) ui.sel.add(i);
      ui.mode = null; ui.asking = null; redraw(); focus(`[data-rpick="${i}"]`);
      return true;
    }
    return !!is('#list');
  }
  // A note is saved as it's typed; its field keeps its place.
  function input(e) {
    const r = active(); if (!r || e.target.id !== 'rnotein') return;
    r.spots[[...ui.sel][0]].note = e.target.value.slice(0, 500); commit();
  }
  function keydown(e) {
    if (e.target.id === 'rprice' && e.key === 'Enter') { e.preventDefault(); trySell(); }
    else if (e.key === 'Escape' && (ui.mode || ui.sel.size) && e.target.closest('#toolbar')) { e.stopPropagation(); if (ui.mode) ui.mode = null; else clearSel(); host.changed(); if (!ui.sel.size) focus('#q'); }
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
  .toolbar.running { flex-wrap: wrap; gap: 10px; }
  .rmoney { flex: 1 0 100%; display: flex; align-items: center; flex-wrap: wrap; gap: 6px 34px; padding: 0 4px 8px; border-bottom: 1px solid #57523F; box-sizing: border-box; } .rmoney[hidden], .rnote[hidden] { display: none; }
  .rmoney div { display: flex; flex-direction: column; line-height: 1.25; } .rmoney small { font-size: 12px; color: #D8D3BC; } .rmoney b { font: 700 24px/1.15 var(--cond); font-variant-numeric: tabular-nums; } .rmoney .r { margin-left: auto; }
  .rnote { flex: 1 0 100%; order: 5; } .rnote input, .rprice { height: 44px; box-sizing: border-box; padding: 0 12px; border: 0; border-radius: 6px; background: #fff; color: var(--ink); font-size: 16px; } .rnote input { width: 100%; } .rprice { width: 100px; }
  .rpl { font-size: 13px; color: #D8D3BC; white-space: nowrap; }
  .esel .ropt { height: auto; min-height: 44px; padding: 5px 14px; display: flex; flex-direction: column; line-height: 1.3; text-align: left; } .ropt small { font-weight: 400; font-size: 13px; color: #D8D3BC; } .esel .ropt[aria-pressed="true"] { background: #fff; border-color: #fff; color: var(--ink); } .ropt[aria-pressed="true"] small { color: var(--muted); }
  .racts { margin-left: auto; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .tfig .rask { margin: 0 auto 0 8px; font-size: 13px; color: var(--muted); } .tfig .rup, .rtable .rup { color: var(--accent); font-weight: 700; }
  .rst { display: inline-block; border-radius: 4px; padding: 2px 8px; font: 600 12px/1.4 var(--body); color: #fff; } .rst.sold { background: var(--accent); } .rst.kept { background: var(--olive); } .rst.gone { background: var(--muted); }
  .tfig > .rst { align-self: center; margin: 0 auto 0 10px; font-size: 12px; color: #fff; }
  .rdone { background: #FAF9F6; } .rdone :is(h2, .tfig b, .ttop, .ttop span, .pn, td) { color: var(--muted); } .tcard.rdone .trule { opacity: .4; }
  div.rnotet { padding: 9px 14px; border-top: 1px solid #EFEDE8; font-size: 13px; line-height: 1.4; overflow-wrap: anywhere; } span.rnotet { display: block; font-weight: 400; font-size: 13px; white-space: normal; overflow-wrap: anywhere; }
  .rtable .rp { white-space: nowrap; } .rtable .rp small { color: var(--muted); } .rtable .c-num { font-variant-numeric: tabular-nums; }
  .rdoc { max-width: 816px; margin: 0 auto; padding: 44px 52px; box-sizing: border-box; background: var(--surface); border-radius: 10px; } .rdoc .rh { margin: 0 0 4px; font: 800 38px/1.1 var(--cond); text-transform: uppercase; } .rdoc p { margin: 0; color: var(--muted); }
  .rdoc h3 { margin: 28px 0 6px; font: 800 20px var(--cond); text-transform: uppercase; letter-spacing: .06em; } .rdoc table { width: 100%; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
  .rdoc :is(td, th) { padding: 7px 0 7px 12px; border-bottom: 1px solid #EFEDE8; text-align: right; font-weight: 400; vertical-align: top; } .rdoc tr > :first-child { padding-left: 0; text-align: left; } .rdoc thead th { font-size: 12px; font-weight: 600; color: var(--muted); } .rdoc .rt > * { font-weight: 700; } .rdoc th small { display: block; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
  .rdoc tr { break-inside: avoid; }
  @media (max-width: 600px) { .rmoney { gap: 6px 18px; } .rmoney b { font-size: 20px; } .rmoney .r { margin-left: 0; } .toolbar.running .esel { flex-wrap: wrap; } .toolbar.running .ewhat { flex: 1 0 calc(100% - 60px); } .racts { margin-left: 0; width: 100%; } .racts .bbtn, .racts .link { min-height: 44px; } .rdoc { padding: 24px 18px; } }
  @media print { .band, .breakbar, .toolbar, .summary, .prodrow, .foot, .fab, .toast { display: none !important; } body { background: #fff; } .wrap { max-width: none; padding: 0; margin: 0; } .rdoc { max-width: none; padding: 0; } }`;
  function mount(h) {
    host = h;
    if (!document.getElementById('run-styles')) { const s = document.createElement('style'); s.id = 'run-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    window.addEventListener('storage', (e) => { if (e.key === KEY) { R = load(); clearSel(); host.changed(); } });
  }
  window.Runs = { mount, ready: () => !!host, active, pick, start, list, summaryHtml, render, click, input, keydown, clearSel, importCode };
})();
