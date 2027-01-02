// Whatnot: brings the sales of a Whatnot show into the break being sold. The BRT extension (extension/) asks Whatnot, and
// this page asks the extension, every 30 seconds. Without the extension, nothing of this shows.
//
// An order's title ends with its spot, as in "NWSL Mixer - Gotham FC". What's before it is the listing. An order for a spot
// that's still for sale, in one of this break's listings, sells that spot at the order's price. When several name the same spot,
// in one listing or in two, the earliest gets it. Every other order is listed under Orders, to be given its spot, or several, which
// it sells as a bundle, or ignored. The ignored ones are listed with the removed spots (lib/runs.js), where Return brings them back.
//
// What came in is kept with the run, as run.sync (lib/runs.js reads and saves it):
//   { on, show: { id, title, created }, listings, listing, top, items: [{ id, order, title, price, at, spots, hand, off, wait, late }] }
//     listings: this break's, none until they're known or chosen. '' is one: that of an order whose title is only the spot's name
//     listing: the first of them, or null. Versions up to v10 know one listing, and read and save only this
//     top: the newest order there was, for the next question
//     spots: the numbers of the spots it sold, none while it's unmatched;  hand: given by hand;  off: ignored, and never with wait
//     wait: it names a spot of this break, but in a listing that isn't chosen, so choosing that listing sells it
//     late: the spot it names was sold or taken off the sale, or it waited when it was ignored. It waits again when clearing a
//       listing puts that spot back, or its own listing is cleared
//   Each order is matched once, as it arrives or when its listing is chosen: a spot already sold stays sold, even when an earlier
//   order comes for it then. One whose sale is undone by hand stays unmatched.
//
// In the list of breaks nothing is asked until Sync is pressed, for one run or for all of them. They're asked about one at a
// time. When each was last answered is kept in this browser: localStorage "bk:synced", { <run id>: time }.
//
//   For that list (lib/breaknav.js):
//   Whatnot.listed(on)   whether it's open;  has(ids)   whether any of those runs has a show to sync
//   Whatnot.toolsHtml()   Sync all;  rowHtml(id, name)   a run's Sync, and when it was synced;  listClick(e)   true when handled
//
//   Whatnot.mount({ toast, changed })   once Runs is mounted;  Whatnot.render()   draws #rsync, beside the sold list
//   Whatnot.match(run, title) → { spot, listing } or null
//   Whatnot.ignored(run) → { count, html }   its ignored orders, for the removed section. Pressing Return there is handled here
(function () {
  const { $, esc } = Page, EVERY = 30000, SYNCED = 'bk:synced';
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[’‘]/g, "'").replace(/[–—]/g, '-').replace(/\s+/g, ' ').trim().toLowerCase();
  const clock = (t) => new Date(t).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  const when = (t) => new Date(t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const usd = (n) => '$' + n.toLocaleString('en-US', Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  let host = null;
  // here: the extension answered;  token: it has one;  shows: null until they've loaded
  // busy: a question is out;  at: when the last one was answered;  bad: what went wrong with the last one
  // run: whose they are;  loading: the shows are asked for;  wrong: what went wrong last with each run, by its id
  // list: the list of breaks is open;  queue: the runs to sync from there, by id, the one being asked about first
  // row: the unmatched order that's open, by id;  pick: the spots ticked in it, or null while they're the ones it names
  const st = { here: false, token: false, shows: null, busy: false, at: 0, bad: null, row: null, pick: null, run: null, loading: false, wrong: new Map(), list: false, queue: [] };

  // ---------- the extension ----------
  let seq = 0; const waiting = new Map();
  function ask(what, args, most = 280000) {
    return new Promise((done, fail) => {
      const id = 'q' + (++seq), t = setTimeout(() => { waiting.delete(id); fail({ error: 'gone' }); }, most);
      waiting.set(id, (m) => { clearTimeout(t); waiting.delete(id); if (m.ok) done(m.value); else fail(m); });
      window.postMessage({ brt: 'ask', id, what, args }, location.origin);
    });
  }
  window.addEventListener('message', (e) => { if (e.source === window && e.origin === location.origin && e.data && e.data.brt === 'answer') waiting.get(e.data.id)?.(e.data); });
  async function hello() {
    let got = null; try { got = await ask('hello', null, 3000); } catch (e) {}
    const first = got && !st.here; if (got) { st.here = true; if (got.token && !st.token) st.bad = null; st.token = !!got.token; } else if (st.here) st.bad = { error: 'gone' };
    // The removed section has the ignored orders only once the extension is there.
    if (first && ignored(Runs.active()).count) host.changed();
    draw(); return !!got && st.token;
  }
  async function loadShows() { if (st.loading) return; st.loading = true; try { st.shows = await ask('shows'); st.bad = null; } catch (e) { st.bad = e; if (e.error === 'token') st.token = false; } st.loading = false; render(); }

  // ---------- matching ----------
  // The spot is what follows a dash, with the longest name first: "Mixer - Washington Spirit - Others" is that team's Others.
  // The spots in a bundle can't be sold by themselves, so an order that names one is unmatched.
  function match(r, title) {
    const names = new Map(r.spots.map((s, i) => [norm(s.name), i, s.state]).filter(([, , state]) => state !== 'part')), t = String(title);
    if (names.has(norm(t))) return { spot: names.get(norm(t)), listing: '' };
    for (const m of t.matchAll(/\s[-–—]\s/g)) { const i = names.get(norm(t.slice(m.index + m[0].length))); if (i != null) return { spot: i, listing: t.slice(0, m.index).trim() }; }
    return null;
  }
  // The listings that have orders for this break's spots, with how many each has.
  function listings(r) { const n = new Map(); for (const x of r.sync.items) { const m = match(r, x.title); if (m) n.set(m.listing, (n.get(m.listing) || 0) + 1); } return n; }
  const keep = (s, names) => { s.listings = names; s.listing = names[0] ?? null; };
  // Sells what's waiting in this break's listings, the earliest order first. Returns the names and prices of the spots sold.
  function settle(r) {
    const s = r.sync, names = listings(r), sold = [];
    if (!s.listings.length && names.size === 1) keep(s, [...names.keys()]);
    for (const x of s.items.filter((y) => y.wait).sort((a, b) => a.at - b.at)) {
      const m = match(r, x.title); if (!m) { delete x.wait; continue; } if (!s.listings.includes(m.listing)) continue;
      delete x.wait; if (r.spots[m.spot].state !== 'open') { x.late = true; continue; }
      Runs.sellAt(r, [m.spot], x.price, x.at); x.spots = [m.spot]; sold.push([r.spots[m.spot].name, x.price]);
    }
    return sold;
  }
  function take(r, got) {
    const s = r.sync, had = new Set(s.items.map((x) => x.id)); let fresh = 0;
    for (const o of got.orders || []) for (const x of o.items || []) if (!had.has(x.id)) { had.add(x.id); fresh++; s.items.push({ id: x.id, order: o.id, title: x.title, price: x.price, at: o.at, spots: [], wait: true }); }
    if (got.top) s.top = got.top;
    if (!fresh) return [];
    const sold = settle(r); Runs.commit(r); return sold;
  }
  const tell = (sold) => host.toast(sold.length === 1 ? `${sold[0][0]} · ${usd(sold[0][1])}` : `${sold.length} spots sold`);
  // A listing is this break's, or no longer is. Then the sales that came from it are undone and its orders wait, as do those of
  // other listings that were late for the spots it had.
  function choose(r, name, on) {
    const s = r.sync, back = new Set(); keep(s, [...s.listings.filter((n) => n !== name), ...(on ? [name] : [])]);
    if (!on) {
      for (const x of s.items) { const m = x.spots.length && !x.hand && match(r, x.title); if (m && m.listing === name) { for (const i of x.spots) back.add(i); Runs.putBack(r, x.spots); x.wait = true; } }
      for (const x of s.items) { const m = x.late && !x.off && match(r, x.title); if (m && (m.listing === name || back.has(m.spot))) { delete x.late; x.wait = true; } }
    }
    settle(r); Runs.commit();
  }
  // An ignored order is no longer waiting, so nothing sells it. late remembers that it was.
  function ignore(x) { x.off = true; if (x.wait) x.late = true; delete x.wait; }
  // Back to Orders. Where its listing isn't this break's now, it waits for that as it did. Where it is, or is about to be as
  // the only one, its turn has passed: it's given its spot by hand.
  function unignore(r, id) {
    const s = r && r.sync, x = s && s.items.find((y) => y.id === id && y.off); if (!x) return false;
    const m = match(r, x.title), names = listings(r), ours = m && (s.listings.includes(m.listing) || !s.listings.length && names.size === 1);
    delete x.off; if (x.late && m && !ours) { delete x.late; x.wait = true; }
    Runs.commit(r); return true;
  }

  // ---------- asking: one window for each break, and one question at a time ----------
  const on = (r) => r && !r.finished && r.sync && r.sync.on ? r : null, syncing = () => on(Runs.active());
  // When each run was last synced. Those of runs that are gone go too.
  const times = () => { try { return JSON.parse(localStorage.getItem(SYNCED) || 'null') || {}; } catch (e) { return {}; } };
  function stamp(id) { const now = Object.fromEntries(Object.entries(times()).filter(([k]) => Runs.get(k))); now[id] = Date.now(); try { localStorage.setItem(SYNCED, JSON.stringify(now)); } catch (e) {} }
  // Brings in one run's sales. Returns what sold. While another window asks about the same run, this one leaves it to that, or with
  // hand, waits. While one asks about a different run, it waits.
  async function bring(id, hand) {
    let sold = [];
    const one = async (lock) => {
      const r = lock && on(Runs.get(id)); if (!r) return;
      const s = r.sync, show = s.show.id;
      try {
        const got = await ask('sales', { show, since: s.show.created, to: s.top, known: [...new Set(s.items.map((x) => x.order))] });
        st.bad = null; st.wrong.delete(id); if (st.run === id) st.at = Date.now();
        // The run may have been finished, stopped or read again meanwhile.
        const now = on(Runs.get(id)); if (now && now.sync.show.id === show) { stamp(id); sold = take(now, got); }
      } catch (e) { st.bad = e && e.error ? e : { error: 'net' }; st.wrong.set(id, st.bad); if (st.bad.error === 'token') st.token = false; }
    };
    const name = 'brt:whatnot' + (Channel.dev ? ':dev' : '');
    if (navigator.locks) await navigator.locks.request(`${name}:${id}`, hand ? {} : { ifAvailable: true }, (lock) => lock && navigator.locks.request(name, one)); else await one(true);
    return sold;
  }
  // The break shown, every 30 seconds.
  async function poll() {
    const r = syncing(); if (!r || st.list || st.busy || !st.here || !st.token) return;
    st.busy = true; renderHead();
    try { const sold = await bring(r.id); if (sold.length) tell(sold); } finally { st.busy = false; draw(); }
  }
  // From the list, by hand. What's pressed meanwhile joins the queue.
  async function sync(ids) {
    const idle = !st.queue.length, sold = []; let bad = false;
    st.queue.push(...ids.filter((id) => !st.queue.includes(id))); draw(); if (!idle) return;
    while (st.queue.length) {
      const id = st.queue[0]; sold.push(...await bring(id, true)); bad = bad || st.wrong.has(id); st.queue.shift();
      // Without a token, or the extension, the others can't be asked about either.
      if (!st.token || (st.bad && st.bad.error === 'gone')) st.queue = [];
      draw();
    }
    if (sold.length) tell(sold); else if (!bad) host.toast('Synced');
    poll();
  }
  // Leaving the list for a break, its own syncing goes on at once. For one that isn't sold yet, the shows to pick from are read.
  function listed(is) { const left = st.list && !is; st.list = is; if (left && host) next(); }
  function next() { if (syncing()) poll(); else if (st.here && st.token && !st.shows) loadShows(); }

  // ---------- on the page ----------
  const SAID = { token: () => 'Token refused', scope: (e) => `Missing permission: ${e.detail || 'read:orders, read:shows'}`, busy: () => 'Whatnot is busy', net: () => 'Whatnot unreachable', gone: () => 'Extension updated' };
  const says = (b) => (SAID[b.error] || SAID.net)(b);
  const drawn = {};
  // A part is redrawn only when it changes, so a menu that's open stays open.
  function put(id, h) { const el = $(id); if (drawn[id] === h && el.innerHTML) return; const f = document.activeElement, back = f && el.contains(f) && f.id; drawn[id] = h; el.innerHTML = h; if (back) $('#' + back)?.focus({ preventScroll: true }); }
  function renderHead() {
    const el = $('#rsync'), r = Runs.active(); if (!el) return;
    el.hidden = !st.here || !r || !!r.finished; if (el.hidden) return;
    if (st.run !== r.id) { st.run = r.id; st.at = 0; }
    const s = r.sync, on = !!(s && s.on), bad = st.bad && `<span class="wbad" role="status">${esc(says(st.bad))}</span>`;
    const act = st.bad && st.bad.error === 'gone' ? '<button class="bbtn" id="wreload">Reload page</button>' : !st.token ? '<button class="bbtn" id="wtoken">Add token</button>' : '';
    let h = '';
    if (!on) {
      const groups = [['Live', ['live']], ['Scheduled', ['scheduled']], ['Ended', ['stopped', 'ended']]].map(([l, k]) => [l, (st.shows || []).filter((x) => k.includes(x.status))]).filter(([, l]) => l.length);
      h = act ? `<div class="wrow"><span class="wname"><b>Whatnot</b>${bad || ''}</span>${act}</div>`
        : `<label class="wl" for="wshow">Whatnot show</label><select id="wshow"${st.shows ? '' : ' disabled'}><option value="">${st.shows ? 'Choose' : st.bad ? '—' : 'Loading…'}</option>${groups.map(([l, list]) => `<optgroup label="${l}">${list.map((x) => `<option value="${esc(x.id)}">${esc(x.title || 'Untitled')} · ${esc(when(x.at))}</option>`).join('')}</optgroup>`).join('')}</select>${bad || ''}`;
    } else {
      const names = listings(r);
      h = `<div class="wrow"><span class="wname"><b>${esc(s.show.title || 'Whatnot')}</b>${bad || `<small>${st.at ? `Synced ${clock(st.at)}` : 'Syncing…'}</small>`}</span>${act || '<button class="link" id="wstop">Stop sync</button>'}</div>`
        + (names.size > 1 ? `<span class="wl" id="wlistl">Listings</span><div class="wlists" role="group" aria-labelledby="wlistl">${[...names].map(([n, k], i) => `<label><input type="checkbox" class="ck" id="wlist${i}" data-wlist="${i}"${s.listings.includes(n) ? ' checked' : ''}><span>${esc(n || 'Untitled')} · ${k}</span></label>`).join('')}</div>` : '');
    }
    put('#wnhead', h);
  }
  // The orders under Orders: those that sold nothing, and aren't ignored.
  const unmatched = (r) => r.sync.items.filter((x) => !x.spots.length && !x.off);
  // The ticked spots that are still unsold. Until one is ticked, that's the spot the order names.
  const ticked = (m, free) => (st.pick || (m ? [m.spot] : [])).filter((i) => free.some(([, k]) => k === i));
  // Those that are ignored, while Orders would list the others.
  function ignored(r) {
    const list = st.here && on(r) ? r.sync.items.filter((x) => x.off).sort((a, b) => b.at - a.at) : [];
    return { count: list.length, html: list.length ? `<h3>Ignored</h3><ul class="wign">${list.map((x) => { const t = esc(x.title || 'Untitled'); return `<li><span><b>${t}</b><small>${usd(x.price)}</small></span><button class="bbtn" data-wback="${esc(x.id)}" aria-label="Return ${t}">Return</button></li>`; }).join('')}</ul>` : '' };
  }
  // Return, in the removed section. The next one gets the focus, then the line that opens the section, then the order.
  function back(e) {
    const b = e.target.closest('[data-wback]'); if (!b) return;
    const id = b.dataset.wback, k = [...document.querySelectorAll('[data-wback]')].indexOf(b); if (!unignore(Runs.active(), id)) return;
    host.toast('Returned to Orders'); (near('[data-wback]', k) || $('#rmore') || orderRow(id))?.focus({ preventScroll: true });
  }
  const near = (s, k) => { const all = document.querySelectorAll(s); return all[Math.min(k, all.length - 1)]; };
  const orderRow = (id) => $(`[data-wrow="${CSS.escape(id)}"]`) || $('#q');
  function renderList() {
    const el = $('#wnlist'), r = Runs.active(); if (!el) return;
    const list = r && !r.finished && st.here && r.sync && r.sync.on ? unmatched(r).sort((a, b) => b.at - a.at) : [];
    if (!list.some((x) => x.id === st.row)) { st.row = null; st.pick = null; }
    if (!list.length) { put('#wnlist', ''); return; }
    const free = r.spots.map((s, i) => [s.name, i, s.state]).filter(([, , k]) => k === 'open' || k === 'kept').sort((a, b) => a[0].localeCompare(b[0]));
    put('#wnlist', `<h2>Orders <small>${list.length}</small></h2><ul>${list.map((x, k) => {
      const open = st.row === x.id, m = open && match(r, x.title), chosen = open ? ticked(m, free) : [];
      return `<li${open ? ' class="on"' : ''}><button class="rrow" id="wrow${k}" data-wrow="${esc(x.id)}" aria-expanded="${open}"><span><b>${esc(x.title || 'Untitled')}</b><small>${esc(when(x.at))}</small></span><b class="rv">${usd(x.price)}</b></button>${open ? `<div class="redit wedit"><span class="wl" id="wspotl">Spots</span><div class="wspots" id="wspots" role="group" aria-labelledby="wspotl">${free.map(([n, i]) => `<label><input type="checkbox" class="ck" id="wspot${i}" data-wspot="${i}"${chosen.includes(i) ? ' checked' : ''}>${esc(n)}</label>`).join('')}</div>
        <div><button class="bbtn" id="woff">Ignore</button><button class="bbtn dark" id="wsold"${chosen.length ? '' : ' disabled'}>Sold</button></div></div>` : ''}</li>`;
    }).join('')}</ul>`);
  }
  function render() { if (!host) return; renderHead(); renderList(); }
  function draw() { render(); if (st.list) BreakNav.render(); }

  // ---------- in the list of breaks ----------
  const has = (ids) => st.here && ids.some((id) => on(Runs.get(id)));
  const syncBtn = (attrs, label, busy) => `<button class="btn" ${attrs}${busy ? ' aria-disabled="true"' : ''}>${label}</button>`;
  const gone = () => !!st.bad && st.bad.error === 'gone';
  function toolsHtml() {
    const bad = st.bad && (gone() || !st.token) ? `<span class="wbad" role="status">${esc(says(st.bad))}</span>` : '';
    return bad + (gone() ? syncBtn('id="blreload"', 'Reload page') : !st.token ? syncBtn('id="bltoken"', 'Add token') : syncBtn('id="blsync"', 'Sync all', st.queue.length > 0));
  }
  function rowHtml(id, name) {
    const r = on(Runs.get(id)); if (!r) return '';
    const waits = st.queue.includes(id), bad = st.wrong.get(id), t = times()[id], n = unmatched(r).length, able = st.token && !gone();
    const today = t && new Date(t).toDateString() === new Date().toDateString();
    const small = [waits ? 'Syncing…' : t ? `Synced ${today ? clock(t) : when(t)}` : ''].filter(Boolean).join(' · '), orders = n ? `<b class="bodd">${n}\u00a0order${n === 1 ? '' : 's'}</b>` : '';
    return (able ? syncBtn(`data-sync="${esc(id)}" aria-label="Sync ${esc(name)}"`, 'Sync', waits) : '') + (bad && able && !waits ? `<span class="wbad" role="status">${esc(says(bad))}</span>` : '') + (small || orders ? `<small>${[orders, esc(small)].filter(Boolean).join(' · ')}</small>` : '');
  }
  function listClick(e) {
    const is = (s) => e.target.closest(s), b = is('[data-sync], #blsync, #bltoken, #blreload'); if (!b) return false;
    if (b.getAttribute('aria-disabled')) return true;
    if (b.id === 'blreload') location.reload();
    else if (b.id === 'bltoken') ask('token').catch(() => {});
    else sync(b.id === 'blsync' ? Runs.all().filter(on).map((r) => r.id) : [b.dataset.sync]);
    return true;
  }

  function click(e) {
    const r = Runs.active(), is = (s) => e.target.closest(s); if (!r) return;
    if (is('#wtoken')) ask('token').catch(() => {});
    else if (is('#wreload')) location.reload();
    else if (is('#wstop')) { r.sync.on = false; st.at = 0; st.bad = null; Runs.commit(); $('#wshow')?.focus({ preventScroll: true }); loadShows(); }
    else if (is('[data-wrow]')) { const id = is('[data-wrow]').dataset.wrow; st.row = st.row === id ? null : id; st.pick = null; renderList(); if (st.row) { const c = $('#wspots :checked') || $('#wspots input'); if (c) { c.focus({ preventScroll: true }); $('#wspots').scrollTop = c.closest('label').offsetTop; } } }
    else if (is('#woff') || is('#wsold')) {
      const x = r.sync.items.find((y) => y.id === st.row), to = boxes(), k = [...document.querySelectorAll('[data-wrow]')].findIndex((b) => b.dataset.wrow === st.row); if (!x) return;
      if (is('#woff')) { ignore(x); Runs.commit(); host.toast('Ignored', () => { unignore(Runs.get(r.id), x.id); orderRow(x.id)?.focus({ preventScroll: true }); }); }
      else { if (!to.length) return; delete x.wait; delete x.late; x.hand = true; x.spots = to; Runs.sellAt(r, to, x.price, x.at); Runs.commit(); }
      (near('[data-wrow]', k) || $('#q'))?.focus({ preventScroll: true });
    }
  }
  const boxes = () => [...document.querySelectorAll('#wspots :checked')].map((c) => Number(c.dataset.wspot));
  function change(e) {
    const r = Runs.active(), v = e.target.value; if (!r) return;
    if (e.target.dataset.wspot) { st.pick = boxes(); $('#wsold').disabled = !st.pick.length; }
    else if (e.target.dataset.wlist) choose(r, [...listings(r).keys()][Number(e.target.dataset.wlist)], e.target.checked);
    else if (e.target.id === 'wshow') {
      const x = (st.shows || []).find((y) => y.id === v); if (!x) return;
      const old = r.sync, same = old && old.show.id === x.id;
      // The orders of another show go, apart from those that sold a spot.
      r.sync = same ? { ...old, on: true } : { on: true, show: { id: x.id, title: x.title, created: x.created }, listings: [], listing: null, top: null, items: old ? old.items.filter((y) => y.spots.length) : [] };
      st.at = 0; Runs.commit(); $('#wstop')?.focus({ preventScroll: true }); poll();
    }
  }
  // Nothing typed here is for the sold list's own keys.
  function keydown(e) { e.stopPropagation(); if (e.key === 'Escape' && st.row && e.target.closest('.wedit')) { const id = st.row; st.row = null; renderList(); $(`[data-wrow="${CSS.escape(id)}"]`)?.focus({ preventScroll: true }); } }

  const STYLES = `
  .rsync { background: var(--surface); } #wnhead { padding: 10px 16px 12px; }
  .wrow { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 40px; } .wname { min-width: 0; line-height: 1.3; font-size: 14px; } .wname b { display: block; font-weight: 600; overflow-wrap: anywhere; } .wname small { color: var(--muted); font-size: 13px; }
  .wrow > button { flex: none; } .wbad { display: block; margin-top: 2px; font-size: 13px; font-weight: 600; color: #C62828; } .wl { display: block; margin: 2px 0 4px; font-size: 13px; color: var(--muted); }
  .rsync select { width: 100%; box-sizing: border-box; min-height: 40px; padding: 0 8px; border: 1px solid #8A857A; border-radius: 6px; background: #fff; color: var(--ink); font: 400 15px var(--body); text-overflow: ellipsis; }
  #wnlist h2 { display: flex; align-items: baseline; gap: 8px; margin: 0; padding: 9px 16px; background: var(--olive); color: #fff; font: 800 22px var(--cond); text-transform: uppercase; letter-spacing: .04em; } #wnlist h2 small { font: 500 14px var(--body); letter-spacing: 0; }
  #wnlist ul { margin: 0; padding: 0; list-style: none; } #wnlist li + li { border-top: 1px solid #EFEDE8; } #wnlist li.on { background: #FAF9F6; } .wedit { padding-left: 16px !important; }
  /* About six spots, and a part of the next, to show there are more. */
  .redit > .wspots { position: relative; display: block; max-height: 232px; margin: 0; overflow-y: auto; border: 1px solid #8A857A; border-radius: 6px; background: #fff; } :is(.wspots, .wlists) label { display: flex; align-items: center; gap: 10px; min-height: 36px; margin: 0; padding: 0 10px; color: var(--ink); font-size: 15px; line-height: 1.2; cursor: pointer; } :is(.wspots, .wlists) label + label { border-top: 1px solid #EFEDE8; } :is(.wspots, .wlists) label:has(:checked) { background: #E8EFF6; } :is(.redit .wspots, .wlists) input { flex: none; width: 20px; height: 20px; min-height: 0; padding: 0; } #wsold:disabled { opacity: .45; cursor: default; }
  .wlists { overflow: hidden; border: 1px solid #8A857A; border-radius: 6px; background: #fff; } .wlists label { padding: 6px 10px; } .wlists span { min-width: 0; overflow-wrap: anywhere; } .wlists input:focus-visible { outline-offset: 1px; }
  .wign li { display: flex; align-items: center; gap: 12px; padding: 6px 16px 6px 32px; } .wign span { flex: 1; min-width: 0; font-size: 15px; line-height: 1.3; overflow-wrap: anywhere; } .wign b { font-weight: 600; } .wign small { display: block; font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; } .wign .bbtn { flex: none; }
  @media (max-width: 899px) { .wign .bbtn { min-height: 44px; } #rcols.running .rsync { margin-bottom: 10px; border-radius: 8px; } .rsync select, .rsync button, :is(.wspots, .wlists) label { min-height: 44px; } .rsync select { font-size: 16px; } }`;
  function mount(h) {
    host = h;
    const s = document.createElement('style'); s.textContent = STYLES; document.head.appendChild(s);
    const el = $('#rsync'); el.addEventListener('click', click); el.addEventListener('change', change); el.addEventListener('keydown', keydown); $('#rsold').addEventListener('click', back);
    const wake = async () => { if (await hello() && !st.list) { if (!syncing()) loadShows(); else poll(); } };
    wake(); setInterval(() => { if (!st.list) next(); }, EVERY);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) wake(); });
    // Another tab synced.
    window.addEventListener('storage', (e) => { if (e.key === SYNCED && st.list) draw(); });
    window.addEventListener('focus', () => { if (st.here && !st.token) wake(); });
  }
  // The spots ticked are kept by number, which a run changes when a spot goes back into another.
  const forget = () => { st.pick = null; };
  window.Whatnot = { mount, render, match, poll, forget, ignored, listed, has, toolsHtml, rowHtml, listClick };
})();
