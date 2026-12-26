// Runs: breaks being sold (owner, Dec 21). Starting a saved break makes a run: a copy with its spots and their costs
// locked, so a 1/1 logged mid-break, or an edit to the saved break, changes nothing in it. A break can be run any
// number of times. Runs are kept in this browser (localStorage "cl:runs"), never in the doc; an export code (RN1:)
// moves one to another browser.
//
// Every spot has a target price (its share of the break's total, which covers the costs, the target profit and the fees), an
// asking price (20% over, fixed) and a note, and is one of:
//   open    for sale
//   sold    for a price, the asking price unless changed; free: a sale with no fees, such as one made by hand
//   kept    removed, but counted as the owner's at what it cost
//   spread  removed, its target spread over the spots that were open at the time
// Spreads are kept as a list of moves replayed from the starting targets, so any of them can be undone and the targets
// still add up to the break's. A sold spot's price never moves.
//
// While it sells, a run shows the sales against two lines, break even and the target, and each sold spot against its own
// target. The fees are only in those prices: they're listed, with the costs and the profit, in the finished record.
//
// plan: what the break costs, its target profit and its fees, as they were at the start. A run from before v7 has none: it
// shows the target line only, its kept spots count at their targets, and its record is the one it had.
//
// breakdown.html draws a run on the Break tab in place of the break:
//   Runs.mount({ doc, toast, changed })      doc(): this doc's id; changed(): redraw everything
//   Runs.active() → the run shown, or null;  Runs.pick(id|null);  Runs.start({ name, breakId, type, set, boxes, products, spots, plan })
//   Runs.list() → [{ id, breakId, name, label, small, current }]
//   Runs.summaryHtml(menuButton)             the bar above (Export, Finish break; Print and Reopen once finished)
//   Runs.render({ q, byName, open })         the controls bar (#rmoney, #rsel, #rnote) and the list
//   Runs.click(e) / input(e) / keydown(e)    from the page's handlers; true when handled
//   Runs.spot(i)                             a spot for sale, for its page (shared/group.js), or null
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
      players: (Array.isArray(s && s.players) ? s.players : []).filter(Array.isArray).map((p) => [text(p[0], 80), Math.round(amount(p[1]))]),
      state: ['sold', 'kept', 'spread'].includes(s && s.state) ? s.state : 'open', price: amount(s && s.price), at: Number(s && s.at) || 0, note: text(s && s.note, 500), ...(s && s.free && s.state === 'sold' ? { free: true } : {}) }));
    const ok = (i) => Number.isInteger(i) && i >= 0 && i < spots.length;
    const moves = (Array.isArray(r && r.moves) ? r.moves : []).map((m) => ({ from: m && m.from, to: (Array.isArray(m && m.to) ? m.to : []).filter((i) => ok(i) && i !== m.from) }))
      .filter((m, i, all) => ok(m.from) && m.to.length && spots[m.from].state === 'spread' && all.findIndex((x) => x.from === m.from) === i);
    // A removed spot with nowhere recorded for its cost would lose it: it counts as kept.
    spots.forEach((s, i) => { if (s.state === 'spread' && !moves.some((m) => m.from === i)) s.state = 'kept'; });
    const p = r && r.plan, plan = p && amount(p.boxes) + amount(p.other) > 0 ? { boxes: amount(p.boxes), other: amount(p.other), goal: amount(p.goal), fee: Math.min(90, amount(p.fee)) } : null;
    return { id: text(r && r.id, 40) || newId(), breakId: text(r && r.breakId, 40), name: text(r && r.name, 60) || 'Break', set: text(r && r.set, 120), boxes: text(r && r.boxes, 300),
      products: Array.isArray(r && r.products) ? r.products.map(Number).filter(Number.isInteger) : null,
      type: r && r.type === 'player' ? 'player' : 'team', started: Number(r && r.started) || Date.now(), finished: Number(r && r.finished) || null, ...(plan ? { plan } : {}), spots, moves };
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
  // Each spot's target now. A spread spot keeps showing the target it had when it was removed.
  function costsOf(r, moves = r.moves) {
    const c = r.spots.map((s) => s.base);
    for (const m of moves) { const add = split(c[m.from], m.to.map((i) => c[i])); m.to.forEach((i, k) => { c[i] += add[k]; }); }
    return c;
  }
  const openOf = (r) => r.spots.map((_, i) => i).filter((i) => r.spots[i].state === 'open');
  // Break even: what the spots have to sell for to pay the costs and the fees.
  const spentOf = (p) => p.boxes + p.other, evenOf = (p) => spentOf(p) / (1 - p.fee / 100);
  // What a part of the target cost, and what it breaks even at.
  const part = (r, target, f) => r.plan ? target * f(r.plan) / (evenOf(r.plan) + r.plan.goal / (1 - r.plan.fee / 100)) : target;
  // What each spot cost: the break's costs split by the targets, adding up to them. A spread spot's went to the others.
  function paidOf(r, c = costsOf(r)) { return split(r.plan ? spentOf(r.plan) : r.spots.reduce((a, s) => a + s.base, 0), r.spots.map((s, i) => s.state === 'spread' ? 0 : c[i])); }
  const feeOf = (r, s) => r.plan && !s.free ? Math.round(s.price * r.plan.fee) / 100 : 0;
  // What a sold spot had to bring in: its target, or that without the fees for a sale with none. Whole dollars.
  const goalOf = (r, s, target) => s.free && r.plan ? Math.round(target * (1 - r.plan.fee / 100)) : target;
  // over: how far the sold spots' prices are from that. taxed: the sales the fees apply to. fill: the sales as a part of the
  // bar, whose lines have the fees in them, so a sale with no fees goes further. kept: at what they cost; own: that, on the bar.
  function totals(r) {
    const c = costsOf(r), paid = paidOf(r, c), sum = (st, f) => r.spots.reduce((a, s, i) => a + (s.state === st ? f(s, i) : 0), 0);
    const price = r.spots.reduce((a, s) => a + s.base, 0), collected = sum('sold', (s) => s.price), taxed = sum('sold', (s) => s.free ? 0 : s.price);
    return { price, even: r.plan && r.plan.goal ? evenOf(r.plan) : null, collected, taxed, fill: taxed + (collected - taxed) / (r.plan ? 1 - r.plan.fee / 100 : 1), over: collected - sum('sold', (s, i) => goalOf(r, s, c[i])), fees: sum('sold', (s) => feeOf(r, s)), kept: sum('kept', (s, i) => paid[i]), own: sum('kept', (s, i) => part(r, c[i], evenOf)),
      sold: r.spots.filter((s) => s.state === 'sold').length, open: openOf(r).length, of: r.spots.filter((s) => s.state !== 'spread' && s.state !== 'kept').length };
  }
  // "$43 under", "$4 over" or "On target".
  const gap = (x) => Math.abs(x) < 0.005 ? 'On target' : `${usd(Math.abs(x))} ${x < 0 ? 'under' : 'over'}`;

  // ---------- changes ----------
  function start(x) {
    const r = clean({ ...x, id: newId(), started: Date.now() }); if (!r.spots.length) return;
    own().list.push(r); own().current = r.id; clearSel(); commit();
  }
  const pick = (id) => { if (own().current === id) return; own().current = id; clearSel(); commit(); };
  function sell(r, idx, total, free) { const c = costsOf(r), p = split(total, idx.map((i) => ask(c[i]))); const at = Date.now(); idx.forEach((i, k) => { Object.assign(r.spots[i], { state: 'sold', price: p[k], at }); if (free) r.spots[i].free = true; }); }
  // Remove spots, spreading each one's cost over the spots left open, or keeping them at cost.
  function removeSpots(r, idx, how) {
    const to = openOf(r).filter((i) => !idx.includes(i));
    for (const i of idx) { r.spots[i].state = how; if (how === 'spread') r.moves.push({ from: i, to: [...to] }); }
  }
  function putBack(r, idx) { for (const i of idx) { r.spots[i].state = 'open'; r.spots[i].price = 0; delete r.spots[i].free; } r.moves = r.moves.filter((m) => !idx.includes(m.from)); }

  // ---------- what's selected and asked ----------
  // mode: 'remove' while a removal is chosen; how: spread or kept. row: the sold or removed spot opened in the side list.
  // asking: 'finish' or 'delete', a question in the bar above. more: the kept and removed spots are listed.
  // free: the sale being entered has no fees. of: the spots its price was typed for.
  const ui = { sel: new Set(), mode: null, how: 'spread', asking: null, bar: '', row: null, more: false, free: false, of: '' };
  function clearSel() { ui.sel = new Set(); ui.mode = null; ui.asking = null; ui.row = null; ui.more = false; ui.free = false; }

  const X = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 2l8 8M10 2l-8 8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  const CHEV = Page.icons.chev;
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

  // ---------- the controls bar: selling and removing spots, nothing else (owner, Dec 21) ----------
  const feeBox = (id, r, free) => r.plan && r.plan.fee ? `<label class="rfee"><input type="checkbox" class="ck" id="${id}"${free ? '' : ' checked'}>Fees</label>` : '';
  function renderBar(r, view) {
    const c = costsOf(r), idx = [...ui.sel], n = idx.length;
    const paid = paidOf(r, c), cost = idx.reduce((a, i) => a + c[i], 0), asking = idx.reduce((a, i) => a + ask(c[i]), 0);
    const what = (a, b, more = '') => `<span class="ewhat"><b>${esc(a)}</b><small>${esc(b)}${more}</small></span>`, name = n <= 2 ? idx.map((i) => r.spots[i].name).join(', ') : `${n} spots`;
    const clear = `<button class="ex" id="rclear" aria-label="Clear selection" title="Clear selection">${X}</button>`;
    let h = '';
    if (n && ui.mode === 'remove') {
      const rest = view.preview ? view.preview.to : [], before = rest.reduce((a, i) => a + c[i], 0);
      h = what(`Remove ${name}?`, `Target ${usd(cost)}`)
        + (rest.length ? `<button class="ropt" data-how="spread" aria-pressed="${ui.how === 'spread'}">Spread it<small>${plural(rest.length, 'spot')} ${rest.length === 1 ? 'goes' : 'go'} up ${before ? `about ${Math.round(100 * cost / before)}%` : ''}</small></button>` : '')
        + `<button class="ropt" data-how="kept" aria-pressed="${ui.how === 'kept'}">Keep it<small>${usd(idx.reduce((a, i) => a + paid[i], 0))} counts as yours</small></button><button class="ego" id="rremyes">Remove</button>` + clear;
    } else if (n) h = what(name, `Target ${usd(ui.free ? idx.reduce((a, i) => a + goalOf(r, { free: true }, c[i]), 0) : cost)}`, r.plan && r.plan.goal && r.type === 'player' ? `<span class="rphone"> · Break even ${usd(Math.ceil(part(r, cost, ui.free ? spentOf : evenOf)))}</span>` : '')
      + `<span class="rfor"><label class="rpl" for="rprice">Sold for</label><input id="rprice" class="rprice" inputmode="decimal" autocomplete="off" value="${esc(usd(asking))}"></span>${feeBox('rfee', r, ui.free)}<button class="ego" id="rsell">Sold</button><button id="rrem">Remove</button>` + clear;
    $('#toolbar').classList.toggle('removing', ui.mode === 'remove');
    // Redrawn only when it changes, so a price being typed keeps its text and focus.
    if (h !== ui.bar || !$('#rsel').innerHTML) {
      const typed = $('#rprice') && ui.of === idx.join() ? $('#rprice').value : null;
      ui.bar = h; $('#rsel').innerHTML = h; ui.of = idx.join();
      if (typed != null && $('#rprice')) $('#rprice').value = typed;
    }
  }

  // ---------- the side: the money, and the spots that are sold, kept or removed ----------
  const matcher = (q) => { const x = norm(q); return (s) => !x || norm(s.name).includes(x) || s.players.some(([n]) => norm(n).includes(x)); };
  // The bar runs from $0 to a little past the target. Its lines don't move, unless the sales go past its end.
  function moneyHtml(r, t) {
    const full = Math.max(t.price / 0.94, t.fill + t.own) || 1, at = (x) => (100 * x / full).toFixed(2) + '%';
    const mark = (k, l, x) => `<i class="rline ${k}" style="left:${at(x)}"></i><span class="rlab ${k}${x < full / 2 ? ' start' : ''}" style="left:${at(x)}">${l} ${usd(Math.round(x))}</span>`;
    return `<div class="rbig"><small>Collected</small><b>${usd(t.collected)}</b></div>
      <div class="rprog"><div class="rfill"><i class="got" style="width:${at(t.fill)}"></i><i class="own" style="width:${at(t.own)}"></i></div>${t.even != null ? mark('even', 'Break even', t.even) : ''}${mark('goal', r.plan && !r.plan.goal ? 'Break even' : 'Target', t.price)}</div>`;
  }
  function renderSide(r, c, view) {
    const t = totals(r), paid = paidOf(r, c);
    $('#rmoney').innerHTML = moneyHtml(r, t);
    const match = matcher(view.q), inState = (st) => r.spots.map((_, i) => i).filter((i) => r.spots[i].state === st && match(r.spots[i]));
    const row = (i) => {
      const s = r.spots[i], open = ui.row === i, sold = s.state === 'sold';
      const small = [sold ? usd(s.price) : '', s.free ? 'No fees' : '', s.note ? esc(s.note) : ''].filter(Boolean).join(' · '), v = sold ? gap(s.price - goalOf(r, s, c[i])) : usd(s.state === 'kept' ? paid[i] : c[i]);
      return `<li${open ? ' class="on"' : ''}><button class="rrow" data-rrow="${i}" aria-expanded="${open}"><i style="background:${esc(s.color)}" aria-hidden="true"></i><span><b>${esc(s.name)}</b>${small ? `<small${s.note ? ' class="rnotet"' : ''}>${small}</small>` : ''}</span><b class="rv">${v}</b></button>${open ? `<div class="redit">
        ${sold ? `<label for="rsoldfor">Sold for</label><input id="rsoldfor" inputmode="decimal" autocomplete="off" value="${esc(usd(s.price))}">${feeBox('rsoldfee', r, s.free)}` : ''}<label for="rnotein">Note</label><textarea id="rnotein" rows="2" maxlength="500">${esc(s.note)}</textarea>
        <div><button class="bbtn" id="rback">${sold ? 'Undo sale' : 'Put back'}</button><button class="bbtn dark" id="rdone">Done</button></div></div>` : ''}</li>`;
    };
    const sold = inState('sold').sort((a, b) => r.spots[b].at - r.spots[a].at || a - b), group = (l, idx) => idx.length ? `<h3>${l}</h3><ul>${idx.map(row).join('')}</ul>` : '';
    // The field being typed in keeps its text, focus and cursor when the list is redrawn.
    const el = document.activeElement, at = el && el.closest('.redit') && el.id && /^(INPUT|TEXTAREA)$/.test(el.tagName) && el.type !== 'checkbox' ? [el.id, el.value, el.selectionStart, el.selectionEnd] : null;
    // The kept and removed spots are a line under the sold ones, which opens to list them.
    const kept = inState('kept'), gone = inState('spread'), more = ui.more || (view.q && kept.length + gone.length > 0), said = [kept.length ? `${kept.length} yours` : '', gone.length ? `${gone.length} removed` : ''].filter(Boolean).join(' · ');
    $('#rsold').innerHTML = `<h2>Sold <small>${t.sold} of ${t.of}</small>${t.sold ? `<b>${gap(t.over)}</b>` : ''}</h2>${sold.length ? `<ul>${sold.map(row).join('')}</ul>` : ''}${said ? `<button class="rmore" id="rmore" aria-expanded="${!!more}"><span>${said}</span><span class="chev">${CHEV}</span></button>${more ? group('Yours', kept) + group('Removed', gone) : ''}` : ''}`;
    const back = at && ui.row != null && $('#' + at[0]);
    if (back) { back.value = at[1]; back.focus({ preventScroll: true }); back.setSelectionRange(at[2], at[3]); }
  }

  // ---------- the list ----------
  const STATE = { sold: 'Sold', kept: 'Yours', spread: 'Removed' };
  const box = (s, i) => `<input type="checkbox" class="ck" data-rpick="${i}" aria-label="Select ${esc(s.name)}"${ui.sel.has(i) ? ' checked' : ''}>`;
  // A spot's players at their share of its target now (it changes when another spot's is spread).
  const share = (s, cost, p) => usd(Math.round(s.base ? p * cost / s.base : 0));
  function panel(s, cost, i) {
    return Ranks.panel({ name: s.name, link: GroupView.openButton(`spot:${i}`, s.name), players: s.players.map(([n, p]) => ({ name: n, figure: share(s, cost, p) })) });
  }
  function renderList(r, c, view, up) {
    const match = matcher(view.q), all = openOf(r), order = all.filter((i) => match(r.spots[i]));
    if (view.byName) order.sort((a, b) => r.spots[a].name.localeCompare(r.spots[b].name));
    $('#count').textContent = order.length === all.length ? `${all.length} for sale` : `${order.length} of ${all.length} for sale`;
    if (!all.length) { $('#list').innerHTML = ''; return; }
    if (!order.length) { $('#list').innerHTML = '<div class="empty"><p class="ebig">0</p><button class="btn ghost" data-clear-all>Clear filters</button></div>'; return; }
    const even = (i) => r.plan && r.plan.goal ? usd(Math.ceil(part(r, c[i], evenOf))) : '';
    if (r.type === 'player') {
      $('#list').innerHTML = `<table class="ptable rtable"><thead><tr><td class="c-ck"></td><th scope="col">Spot</th><th scope="col" class="c-team">Players</th>${r.plan && r.plan.goal ? '<th scope="col" class="c-num c-even">Break even</th>' : ''}<th scope="col" class="c-num">Target</th><th scope="col" class="c-num">Asking</th></tr></thead><tbody>${order.map((i) => {
        const s = r.spots[i], many = s.players.length !== 1, open = many && view.open.has('r' + i);
        const who = many ? `<button class="pmore" data-toggle="r${i}" aria-expanded="${open}" aria-label="${esc(s.name)}: ${plural(s.players.length, 'player')}">${plural(s.players.length, 'player')}<span class="chev">${CHEV}</span></button>` : esc(s.players[0][0]);
        const price = `<b>${usd(ask(c[i]))}</b> <small${up.has(i) ? ' class="rup"' : ''}>asking</small>`;
        return `<tr class="group${ui.sel.has(i) ? ' sel' : ''}" data-rspot="${i}"><td class="c-ck">${box(s, i)}</td><th scope="row" class="c-name"><b class="pn">${esc(s.name)}</b>${s.note ? `<span class="rnotet">${esc(s.note)}</span>` : ''}${many ? `<span class="pt pt-m">${who}</span>` : ''}</th><td class="c-team pt">${who}</td>${even(i) ? `<td class="c-num c-even">${even(i)}</td>` : ''}<td class="c-num">${usd(c[i])}</td><td class="c-num rp">${price}</td></tr>${open ? `<tr class="pxrow"><td colspan="${even(i) ? 6 : 5}">${panel(s, c[i], i)}</td></tr>` : ''}`;
      }).join('')}</tbody></table>`;
      return;
    }
    $('#list').innerHTML = `<div class="tgrid">${order.map((i) => {
      const s = r.spots[i], open = view.open.has('r' + i), rest = / - Others$/.test(s.name);
      return Ranks.card({ attrs: `data-rspot="${i}"`, said: `${s.name}: asking ${usd(ask(c[i]))}, target ${usd(c[i])}`, color: s.color, name: rest ? { name: s.name.slice(0, -9), rest: '- Others' } : { name: s.name }, check: box(s, i),
        figure: `<b>${usd(ask(c[i]))}</b><small class="rask${up.has(i) ? ' rup' : ''}">asking</small>`, top: [['Target', usd(c[i])], ...(even(i) ? [['Break even', even(i)]] : [])],
        note: s.note ? `<div class="rnotet">${esc(s.note)}</div>` : '', key: 'r' + i, players: s.players.length, open, on: ui.sel.has(i) }) + (open ? panel(s, c[i], i) : '');
    }).join('')}</div>`;
  }

  // A spot for sale and the others beside it, biggest first, for its page.
  function spot(i) {
    const r = active(), s = r && !r.finished && r.spots[i]; if (!s || s.state !== 'open') return null;
    const c = costsOf(r), dot = (x) => GroupView.dot(x.color);
    return { label: 'For sale', items: openOf(r).map((k) => ({ id: String(k), name: r.spots[k].name, mark: dot(r.spots[k]), figure: usd(ask(c[k])) })), id: String(i), name: s.name, mark: dot(s), nums: [[usd(ask(c[i])), 'asking'], [usd(c[i]), 'target']],
      players: s.players.map(([n, p]) => ({ name: n, figure: share(s, c[i], p) })), team: s.name.replace(/ - Others$/, ''), custom: s.custom, products: r.products };
  }

  // ---------- the record of a finished break: a balance sheet, printable ----------
  // Sales, less costs (the boxes, Other costs and the fees), is the profit. A break with kept spots has two results (owner,
  // Dec 21): the cash, and the profit with them counted at cost. Then every spot, whose costs, sales, fees and profits add up
  // to those. A run from before v7 has one cost, the break price, with its fees in it.
  function recordHtml(r) {
    const t = totals(r), paid = paidOf(r), p = r.plan, kept = r.spots.filter((s) => s.state === 'kept'), sold = r.spots.filter((s) => s.state === 'sold'), bare = sold.filter((s) => s.free);
    const cents = (x) => { const n = Math.round(Math.abs(x) * 100) / 100; return (n && x < 0 ? '−$' : '$') + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
    const line = (a, b, cls) => `<tr${cls ? ` class="${cls}"` : ''}><th scope="row">${a}</th><td>${cents(b)}</td></tr>`, head = (x) => `<tr class="rhead"><th scope="colgroup" colspan="2">${x}</th></tr>`;
    const costs = p ? spentOf(p) : t.price, cash = t.collected - costs - t.fees, name = kept.length <= 3 ? kept.map((s) => s.name).join(', ') : plural(kept.length, 'spot');
    const gain = (s, i) => s.state === 'sold' ? s.price - feeOf(r, s) - paid[i] : s.state === 'open' ? -paid[i] : null;
    const spotRow = (s, i) => { const g = gain(s, i), fee = s.state === 'sold' && p && p.fee; return `<tr><th scope="row">${esc(s.name)}${s.free ? '<small class="rnofee">No fees</small>' : ''}${s.note ? `<small>${esc(s.note)}</small>` : ''}</th><td>${s.state === 'spread' ? '' : cents(paid[i])}</td><td>${s.state === 'sold' ? cents(s.price) : s.state === 'open' ? 'Unsold' : STATE[s.state]}</td>${p && p.fee ? `<td class="c-fee">${fee ? s.free ? 'No fees' : cents(feeOf(r, s)) : ''}</td>` : ''}<td>${g == null ? '' : cents(g)}</td></tr>`; };
    return `<article class="rdoc"><h2 class="rh">${esc(r.name)}</h2><p>${esc([r.set, r.type === 'player' ? 'Player break' : 'Team break', day(r.started)].filter(Boolean).join(' · '))}</p>
      <table class="rsheet"><tbody>${head('Sales')}${bare.length ? `${sold.length > bare.length ? line(plural(sold.length - bare.length, 'spot'), t.taxed) : ''}${line(`${plural(bare.length, 'spot')}, no fees`, t.collected - t.taxed)}` : line(plural(sold.length, 'spot'), t.collected)}${line('Total sales', t.collected, 'rsum')}</tbody>
      <tbody>${head('Costs')}${p ? `${p.boxes ? line(esc(r.boxes) || 'Boxes', p.boxes) : ''}${p.other ? line('Other costs', p.other) : ''}${p.fee ? line(`Fees, ${p.fee}%`, t.fees) : ''}` : line('Break price', t.price)}${line('Total costs', costs + t.fees, 'rsum')}</tbody>
      <tbody class="rresult">${kept.length ? line('Cash', cash) + line(`${esc(name)}, kept at cost`, t.kept) : ''}${line('Profit', cash + t.kept, 'rtotal')}${p && p.goal ? line('Target profit', p.goal, 'rgoal') : ''}</tbody></table>
      <table class="rspots"><thead><tr><th scope="col">Spot</th><th scope="col">Cost</th><th scope="col">Sold for</th>${p && p.fee ? '<th scope="col" class="c-fee">Fees</th>' : ''}<th scope="col">Profit</th></tr></thead><tbody>${r.spots.map(spotRow).join('')}</tbody>
      <tfoot><tr class="rsum"><th scope="row">Total</th><td>${cents(costs)}</td><td>${cents(t.collected)}</td>${p && p.fee ? `<td class="c-fee">${cents(t.fees)}</td>` : ''}<td>${cents(cash + t.kept)}</td></tr></tfoot></table></article>`;
  }

  // open: which spots show their players; q: the search; byName: sorted A–Z instead of by cost.
  function render(view) {
    const r = active(); if (!r) return;
    for (const i of ui.sel) if (!r.spots[i] || r.spots[i].state !== 'open') ui.sel.delete(i);
    if (ui.row != null && (!r.spots[ui.row] || r.spots[ui.row].state === 'open')) ui.row = null;
    if (!ui.sel.size) ui.mode = null;
    const done = !!r.finished;
    $('#toolbar').hidden = $('#summary').hidden = $('#rside').hidden = done;
    $('#rcols').classList.toggle('running', !done);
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
    renderBar(r, v); renderList(r, c, v, up); renderSide(r, costsOf(r), v);
  }

  // ---------- events ----------
  const focus = (s) => { const el = $(s); if (el) { el.focus({ preventScroll: true }); if (el.select && el.type !== 'checkbox') el.select(); } };
  // After a sale or removal the search box is ready for the next team.
  function finishChange() { clearSel(); commit(); focus('#q'); }
  function trySell() {
    const r = active(), v = parse($('#rprice').value);
    if (v == null) { host.toast('Enter a price, like $120'); focus('#rprice'); return; }
    sell(r, [...ui.sel], v, ui.free); finishChange();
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
    if (is('#rfee')) { ui.free = !ui.free; redraw(); focus('#rfee'); return true; }
    if (is('#rsoldfee')) { const x = r.spots[ui.row]; if (x.free) delete x.free; else x.free = true; commit(); focus('#rsoldfee'); return true; }
    if (is('#rsell')) { trySell(); return true; }
    if (is('#rrem')) { ui.mode = 'remove'; ui.how = 'spread'; redraw(); focus('.ropt'); return true; }
    if (is('.ropt')) { ui.how = is('.ropt').dataset.how; redraw(); focus(`.ropt[data-how="${ui.how}"]`); return true; }
    if (is('#rremyes')) { removeSpots(r, [...ui.sel], ui.how); finishChange(); return true; }
    if (is('[data-rrow]')) { const i = Number(is('[data-rrow]').dataset.rrow); ui.row = ui.row === i ? null : i; redraw(); if (ui.row == null) focus(`[data-rrow="${i}"]`); else { const n = $('#rnotein'); n.focus({ preventScroll: true }); n.setSelectionRange(n.value.length, n.value.length); } return true; }
    if (is('#rback')) { putBack(r, [ui.row]); ui.row = null; commit(); focus('#q'); return true; }
    if (is('#rdone')) { closeRow(); return true; }
    if (is('#rmore')) { ui.more = !ui.more; if (!ui.more && r.spots[ui.row] && r.spots[ui.row].state !== 'sold') ui.row = null; redraw(); focus('#rmore'); return true; }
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
  function closeRow() {
    const i = ui.row, p = $('#rsoldfor');
    if (p && parse(p.value) == null) { host.toast('Enter a price, like $120'); focus('#rsoldfor'); return; }
    ui.row = null; host.changed(); focus(`[data-rrow="${i}"]`);
  }
  // A sold spot's price and a spot's note are saved as they're typed.
  function input(e) {
    const r = active(), s = r && r.spots[ui.row]; if (!s) return;
    if (e.target.id === 'rnotein') s.note = e.target.value.slice(0, 500);
    else if (e.target.id === 'rsoldfor') { const v = parse(e.target.value); if (v == null) return; s.price = v; } else return;
    commit();
  }
  function keydown(e) {
    if (e.target.id === 'rprice' && e.key === 'Enter') { e.preventDefault(); trySell(); }
    else if (e.key === 'Enter' && !e.shiftKey && e.target.closest('.redit') && e.target.tagName !== 'BUTTON') { e.preventDefault(); closeRow(); }
    else if (e.key === 'Escape' && ui.row != null && e.target.closest('#rside')) { e.stopPropagation(); closeRow(); }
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
  .rprice { width: 88px; height: 44px; box-sizing: border-box; padding: 0 12px; border: 0; border-radius: 6px; background: #fff; color: var(--ink); font-size: 16px; }
  .racts { flex: none; } .bchip { white-space: nowrap; } .toolbar.running .ewhat { flex: 1 1 auto; } .toolbar.running .ewhat small { line-height: 1.25; }
  .rfor { display: inline-flex; align-items: center; gap: 8px; flex: none; }
  .rfee { display: inline-flex; align-items: center; gap: 7px; flex: none; min-height: 44px; font-size: 14px; font-weight: 600; white-space: nowrap; cursor: pointer; } .redit .rfee { margin: 4px 0 0; color: var(--ink); display: flex; } .redit .rfee input { width: 22px; min-height: 0; height: 22px; padding: 0; }
  /* The name of what's being sold in full, on two lines if it needs them. */
  .toolbar.running .ewhat b { white-space: normal; line-height: 1.2; } @media (min-width: 1001px) { .toolbar.running:has(#rprice) .search { width: 104px; } }
  @media (max-width: 600px) { .toolbar.running .rpl { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); } #rcols.running .ttop .tp { display: flex; } }
  .rphone { display: none; } @media (max-width: 600px) { .rphone { display: inline; } .rtable .c-even { display: none; } }
  .rpl { font-size: 13px; color: #D8D3BC; white-space: nowrap; }
  .esel .ropt { height: auto; min-height: 44px; padding: 3px 14px; display: flex; flex-direction: column; line-height: 1.25; text-align: left; } .ropt small { font-weight: 400; font-size: 13px; color: #D8D3BC; } .esel .ropt[aria-pressed="true"] { background: #fff; border-color: #fff; color: var(--ink); } .ropt[aria-pressed="true"] small { color: var(--muted); }
  .racts { margin-left: auto; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .tfig .rask { margin: 0 auto 0 8px; font-size: 13px; color: var(--muted); } .tfig .rup, .rtable .rup { color: var(--accent); font-weight: 700; }
  /* The money and the sold list. Beside the spots on a wide screen; on a narrow one the money comes first and the list last. */
  .rmoney, .rsold { background: var(--surface); } .rmoney { padding: 16px 16px 12px; border-radius: 8px 8px 0 0; } .rsold { border-radius: 0 0 8px 8px; overflow: hidden; }
  .rbig small { display: block; font-size: 13px; color: var(--muted); } .rbig b { font: 800 46px/1 var(--cond); font-variant-numeric: tabular-nums; }
  .rprog { position: relative; height: 58px; margin-top: 10px; } .rfill { position: absolute; left: 0; right: 0; top: 22px; display: flex; height: 14px; border-radius: 3px; overflow: hidden; background: var(--line); } .got { background: var(--sold); } .own { background: var(--olive); }
  /* Two lines on the bar. Break even is labeled above it and the target below, so the labels never meet. */
  .rline { position: absolute; top: 18px; width: 3px; height: 22px; margin-left: -1.5px; background: var(--ink); } .rline.goal { background: var(--accent); }
  .rlab { position: absolute; top: 0; transform: translateX(-100%); padding-left: 0; font-size: 13px; line-height: 17px; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; } .rlab.start { transform: none; } .rlab.goal { top: 41px; color: var(--accent); }
  .rmore { width: 100%; display: flex; align-items: center; justify-content: space-between; min-height: 40px; padding: 0 16px; border: 0; border-top: 1px solid #EFEDE8; background: none; font-size: 13px; font-weight: 600; color: var(--muted); cursor: pointer; } .rmore .chev { transform: rotate(90deg); } .rmore[aria-expanded="true"] .chev { transform: rotate(-90deg); }
  .rsold h2 { display: flex; align-items: baseline; gap: 8px; margin: 0; padding: 9px 16px; background: var(--sold); color: #fff; font: 800 22px var(--cond); text-transform: uppercase; letter-spacing: .04em; } .rsold h2 small { font: 500 14px var(--body); text-transform: none; letter-spacing: 0; } .rsold h2 b { margin-left: auto; font: inherit; letter-spacing: 0; }
  .rsold h3 { margin: 0; padding: 14px 16px 4px; font-size: 13px; font-weight: 700; color: var(--muted); } .rsold ul { margin: 0; padding: 0; list-style: none; } .rsold li + li { border-top: 1px solid #EFEDE8; }
  .rrow { width: 100%; display: flex; align-items: center; gap: 10px; padding: 8px 16px; border: 0; background: none; text-align: left; font-size: 15px; color: var(--ink); cursor: pointer; } .rrow:hover { background: #FAF9F6; } .rrow > i { flex: none; width: 6px; height: 26px; border-radius: 3px; } .rrow > span { flex: 1; min-width: 0; line-height: 1.3; overflow-wrap: anywhere; } .rrow span b { font-weight: 600; } .rrow small { display: block; font-size: 13px; color: var(--muted); } .rrow small.rnotet { color: var(--ink); } .rv { font-variant-numeric: tabular-nums; }
  .rsold li.on { background: #FAF9F6; } .redit { padding: 2px 16px 14px 32px; } .redit label { display: block; margin: 6px 0 3px; font-size: 13px; color: var(--muted); } .redit :is(input, textarea) { width: 100%; box-sizing: border-box; min-height: 40px; padding: 8px 10px; border: 1px solid #8A857A; border-radius: 6px; background: #fff; color: var(--ink); font: 400 16px/1.35 var(--body); resize: vertical; } .redit > div { display: flex; justify-content: space-between; margin-top: 10px; }
  @media (min-width: 900px) {
    #rcols.running { display: grid; grid-template-columns: minmax(0, 1fr) clamp(270px, 29%, 316px); gap: 16px; align-items: start; }
    #rcols.running .tgrid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .rside { border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9, 0 4px 12px rgba(0,0,0,.05); }
    .toolbar.editing.running.stuck { border-radius: 0 0 8px 8px; box-shadow: 0 8px 12px -10px rgba(20, 33, 46, .35); }
  }
  @media (min-width: 1001px) { .toolbar.running .search { width: 150px; } .toolbar.running.removing .search { display: none; } }
  @media (max-width: 899px) {
    #rcols.running { display: flex; flex-direction: column; } #rcols.running .rmain, #rcols.running .rside { display: contents; }
    #rcols.running #breakbar { order: 1; } #rcols.running .rmoney { order: 2; margin-bottom: 10px; border-radius: 8px; } #rcols.running #toolbar { order: 3; } #rcols.running #summary { order: 4; } #rcols.running #list { order: 5; min-width: 0; } #rcols.running .rsold { order: 6; margin-top: 18px; border-radius: 8px; }
    .redit .bbtn, .rmore { min-height: 44px; }
  }
  div.rnotet { padding: 9px 14px; border-top: 1px solid #EFEDE8; font-size: 13px; line-height: 1.4; overflow-wrap: anywhere; } span.rnotet { display: block; font-weight: 400; font-size: 13px; white-space: normal; overflow-wrap: anywhere; }
  .rtable .rp { white-space: nowrap; } .rtable .rp small { color: var(--muted); } .rtable .c-num { font-variant-numeric: tabular-nums; }
  .rdoc { max-width: 816px; margin: 0 auto; padding: 44px 52px; box-sizing: border-box; background: var(--surface); border-radius: 10px; } .rdoc .rh { margin: 0 0 4px; font: 800 38px/1.1 var(--cond); text-transform: uppercase; } .rdoc p { margin: 0; color: var(--muted); }
  .rdoc h3 { margin: 28px 0 6px; font: 800 20px var(--cond); text-transform: uppercase; letter-spacing: .06em; } .rdoc table { width: 100%; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
  .rdoc :is(td, th) { padding: 7px 0 7px 12px; border-bottom: 1px solid #EFEDE8; text-align: right; font-weight: 400; vertical-align: top; } .rdoc tr > :first-child { padding-left: 0; text-align: left; } .rdoc thead th { font-size: 12px; font-weight: 600; color: var(--muted); } .rdoc .rt > * { font-weight: 700; } .rdoc th small { display: block; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
  .rdoc tr { break-inside: avoid; } .rdoc td { white-space: nowrap; }
  /* The balance sheet: headed sections, a line over each total and a double one under the profit. */
  .rdoc .rsheet { margin-top: 22px; } .rsheet :is(td, th) { border: 0; padding-top: 5px; padding-bottom: 5px; } .rsheet tr:not(.rhead, .rsum, .rtotal, .rgoal) th { padding-left: 16px; }
  .rsheet .rhead th { padding: 16px 0 4px; border-bottom: 2px solid var(--ink); font: 800 20px var(--cond); text-transform: uppercase; letter-spacing: .06em; }
  .rdoc .rsum > * { border-top: 1px solid var(--ink); border-bottom: 0; font-weight: 700; } .rsheet .rresult tr:first-child > * { padding-top: 22px; }
  .rsheet .rtotal > * { border-top: 1px solid var(--ink); border-bottom: 4px double var(--ink); font: 800 26px var(--cond); font-variant-numeric: tabular-nums; } .rsheet .rgoal > * { padding-top: 8px; color: var(--muted); font-size: 14px; }
  .rdoc .rspots { margin-top: 36px; } .rdoc .rspots thead th { border-bottom: 2px solid var(--ink); } .rdoc .rnofee { display: none; }
  @media (max-width: 600px) { .rdoc .rspots { font-size: 13.5px; } .rdoc .rspots .c-fee { display: none; } .rdoc .rnofee { display: block; } .rdoc .rspots :is(td, th) { padding-left: 6px; } .rdoc .rspots tr > :first-child { padding-left: 0; overflow-wrap: anywhere; } }
  @media (max-width: 360px) { .rdoc .rspots { font-size: 12px; } .rdoc .rspots thead th { font-size: 11px; } .rsheet { font-size: 14px; } .rdoc { padding: 24px 14px; } .rsheet th { overflow-wrap: anywhere; } }
  @media (max-width: 600px) { .toolbar.running .esel { flex-wrap: wrap; } .toolbar.running .esel > * { order: 2; } .toolbar.running .esel > .ewhat { order: 0; } .toolbar.running .esel > .ex { order: 1; } .toolbar.running .ewhat { flex: 1 0 calc(100% - 60px); } .racts { margin-left: 0; width: 100%; } .racts .bbtn, .racts .link { min-height: 44px; } .rdoc { padding: 24px 18px; } }
  @media print { .band, .breakbar, .toolbar, .summary, .prodrow, .rside, .foot, .fab, .toast { display: none !important; } body { background: #fff; } .wrap { max-width: none; padding: 0; margin: 0; } .rdoc { max-width: none; padding: 0; } }`;
  function mount(h) {
    host = h;
    if (!document.getElementById('run-styles')) { const s = document.createElement('style'); s.id = 'run-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    window.addEventListener('storage', (e) => { if (e.key === KEY) { R = load(); clearSel(); host.changed(); } });
  }
  window.Runs = { mount, ready: () => !!host, active, spot, pick, start, list, summaryHtml, render, click, input, keydown, clearSel, importCode, exportCode: () => exportCode(active()) };
})();
