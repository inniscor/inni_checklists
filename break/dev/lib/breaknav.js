// Where you can go on the Break page (owner, Dec 23): what its header shows (nav/ draws it), what's in the break's menu,
// and the Active and Finished lists. Also the icons by its name, which act on the break itself.
//
// One break, one run. A saved break that hasn't been started, and every run (lib/runs.js), is one entry here:
//   Active     a break being set up, or a run still going
//   Finished   a finished run
// A break that has a run is shown as that run, not as its setup too. One that was run more than once, before this, has an
// entry for each run. An entry's key is "b:<break id>" or "r:<run id>".
//
// In Active, every break has a bar of its sales, as beside a run's spots, which is empty until it starts. A run also says what's
// collected, and its Whatnot show's sales come in when Sync is pressed
// (lib/whatnot.js).
//
//   BreakNav.mount({ doc, editing, docs, failed, reset, render, back, start, remove, money, forSale })   once Breaks and Runs are mounted
//     doc: where the runs are kept; editing(): in edit mode; docs(): the documents of the sets of the break
//     shown; failed(names): says that some couldn't be read, with Try again
//     reset(): clear the search and what's open; render(): redraw the page; back(): from a spot's page to the break
//     spotCount(b): how many spots a break of Breaks.list() has, or null while that's unknown
//     start(how): enter edit mode, how being what starts it; remove(): ask whether to delete
//     the break shown; money(n): a total in words
//     forSale(): [[name, asking price, players' names]] of the spots for sale in the break shown
//   BreakNav.settle()   makes sure something that exists is shown; true when it had to change (and redraw) the page
//   BreakNav.render()   the header, and the list when one is open
//   BreakNav.page() / setPage(p)   'active', 'finished', or null while a break is shown
//   BreakNav.canDuplicate() / duplicate()   the break shown, for Duplicate in its summary
//   BreakNav.go(p)      opens a list, as a step the browser's Back undoes
//
// The breaks opened last are kept in this browser: localStorage "bk:recent", a list of keys, latest first.
(function () {
  const { $, esc } = Page, RECENT = 'bk:recent', KEEP = 20, SHOWN = 3;
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const boxesOf = (n) => `${n} box${n === 1 ? '' : 'es'}`;
  const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  // "Dec 21", with the year when it isn't this one.
  const day = (t) => { const d = new Date(t), y = d.getFullYear(); return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(y === new Date().getFullYear() ? {} : { year: 'numeric' }) }); };
  const typeName = (t) => t === 'player' ? 'Player break' : 'Team break';
  let host = null, page = null, busy = false;

  // ---------- every break ----------
  // Runs.list() gives a run's name and how many spots are sold; the rest is read from where lib/runs.js keeps its runs.
  function runEntries() {
    const kept = read('cl:runs'), raw = new Map(((kept && kept.sets && kept.sets[host.doc] || {}).list || []).map((r) => [r.id, r]));
    return Runs.list().map((r) => {
      const x = raw.get(r.id) || {}, [state, ...sold] = r.small.split(' · '), done = state === 'Finished';
      const boxes = [...String(x.boxes || '').matchAll(/(\d+) × /g)].reduce((n, m) => n + Number(m[1]), 0);
      const status = `${done && x.finished ? `Finished ${day(x.finished)}` : state} · ${sold.join(' · ')}`;
      return { key: 'r:' + r.id, id: r.id, breakId: r.breakId, run: true, done, name: r.name, about: [typeName(x.type), boxes && boxesOf(boxes)].filter(Boolean).join(' · '),
        sets: String(x.set || '').split(' + ').filter(Boolean), status, note: status, price: (x.spots || []).reduce((n, s) => n + s.base, 0), money: r.money, time: x.finished || x.started || 0 };
    });
  }
  function entries() {
    const runs = runEntries(), started = new Set(runs.map((r) => r.breakId));
    const setups = Breaks.list().filter((b) => !started.has(b.id)).map((b) => {
      const about = `${typeName(b.type)} · ${boxesOf(b.boxes)}`;
      return { key: 'b:' + b.id, id: b.id, breakId: b.id, run: false, done: false, name: b.label, about, sets: b.sets, status: 'Created', setup: b, note: about, price: b.price, money: Runs.unsold(b.price, b.even), failed: b.failed, time: b.at || 0 };
    });
    return [...runs, ...setups].sort((a, b) => b.time - a.time);
  }
  // The breaks to list. Streamer mode has those being sold and the finished ones: setting one up is all costs.
  const listed = () => entries().filter((e) => e.run || !Streamer.on());
  // What the page shows: a run, or a saved break. A break that has been run isn't shown by itself.
  function shown() {
    const r = Runs.active(); if (r) return 'r:' + r.id;
    const id = Breaks.currentId(); return id && !Runs.list().some((x) => x.breakId === id) ? 'b:' + id : null;
  }
  // The last ones opened, active or finished; breaks saved before this was kept follow, latest first.
  function recent(all = entries()) {
    const by = new Map(all.map((e) => [e.key, e])), keys = read(RECENT), last = (Array.isArray(keys) ? keys : []).map((k) => by.get(k)).filter(Boolean);
    return [...last, ...all.filter((e) => !last.includes(e))];
  }
  function touch() {
    const key = shown(), was = read(RECENT), keys = Array.isArray(was) ? was : [];
    if (!key || keys[0] === key) return;
    try { localStorage.setItem(RECENT, JSON.stringify([key, ...keys.filter((k) => k !== key)].slice(0, KEEP))); } catch (e) {}
  }

  // ---------- going places ----------
  // The run and the break are kept apart. In this order there's no state between them to settle.
  function choose(e) {
    busy = true;
    try {
      if (e.run) { Runs.pick(e.id); if (Breaks.list().some((b) => b.id === e.breakId)) Breaks.pick(e.breakId); }
      else { Breaks.pick(e.id); Runs.pick(null); }
    } finally { busy = false; }
  }
  function settle() {
    // In streamer mode a break being set up gives way to the list.
    if (Streamer.on() && !busy && !page && !host.editing() && !Runs.active()) { page = 'active'; if (GroupView.isOpen()) GroupView.show(null); else host.render(); return true; }
    if (busy || host.editing() || shown()) return false;
    // A break started in another window is shown as its run.
    const id = Breaks.currentId(), e = entries().find((x) => x.run && x.breakId === id) || recent()[0];
    if (e) choose(e); else if (Breaks.currentId()) Breaks.pick(null); else return false;
    host.render(); return true;
  }
  const redraw = () => { if (GroupView.isOpen()) GroupView.show(null); else host.render(); };
  function open(key) {
    const e = entries().find((x) => x.key === key); if (!e) return;
    Steps.go(() => { page = null; host.reset(); choose(e); redraw(); });
    window.scrollTo(0, 0); $('#bmenu')?.focus({ preventScroll: true });
  }
  function go(p) {
    Steps.go(() => { page = p; redraw(); });
    window.scrollTo(0, 0); $('#tab-' + p).focus({ preventScroll: true });
  }
  // Breaks, in the row of products. An edit is left as Cancel leaves it, which asks first when something would be lost.
  function toList() { if (host.editing()) $('#ecancel').click(); if (!host.editing()) go('active'); }
  function begin(how) { page = null; if (GroupView.isOpen()) GroupView.show(null); host.start(how); }

  // ---------- the header (nav/) ----------
  // Copy spots: a row for each, its name, asking price and players, for the custom spot sheet of Whatnot's Breaks. Its columns are Spot
  // Name, Auction Starting Price/Buy it Now Price and Description. The sheet has the headings, so the list has none.
  const MOST = 75; // the custom spots Whatnot takes in one break (its help page, Dec 2026)
  function copySpots() {
    const spots = host.forSale(), n = spots.length;
    // A spot that's one player, by her own name, needs no description.
    const about = (name, players) => players.length === 1 && players[0] === name ? '' : players.join(', ');
    MyTeams.exportCopy(spots.map(([name, price, players]) => [name, price, about(name, players)].map((x) => String(x).replace(/\s+/g, ' ')).join('\t')).join('\n'), '#bspots', { said: `${plural(n, 'spot')} copied` + (n > MOST ? ` · Whatnot limit: ${MOST}` : ''), label: 'Spots' });
  }
  function openBreaks(button) {
    const all = listed(), now = page ? null : shown(), phone = matchMedia('(max-width: 600px)').matches;
    const link = (p, label) => ({ key: p, label, note: plural(all.filter((e) => e.done === (p === 'finished')).length, 'break'), pick: () => go(p) });
    Nav.menu(button, { label: 'Breaks', cls: 'breakmenu', groups: [
      { heading: 'Recent', items: recent(all).slice(0, SHOWN).map((e) => ({ key: e.key, label: e.name, note: e.note, current: e.key === now, pick: () => open(e.key) })) },
      { line: true, items: [link('active', 'Active breaks'), link('finished', 'Finished breaks')] },
      // On wider screens New break is beside the title.
      ...(phone && !Streamer.on() ? [{ line: true, items: [{ key: 'new', label: 'New break', icon: 'plus', pick: () => begin(Breaks.create) }] }] : []),
      ...Nav.versions(),
    ] });
  }
  // Duplicate, in the summary (index.html). Streamer mode leaves it out, as it leads to costs.
  const breakId = () => { const r = Runs.active(); return r ? r.breakId : Breaks.currentId(); };
  const canDuplicate = () => !Streamer.on() && Breaks.list().some((b) => b.id === breakId());
  const duplicate = () => { const id = breakId(); begin(() => Breaks.duplicate(id)); };
  // What acts on the break shown, as icons by its name: the same ones whether it's being set up, selling or finished.
  function icons() {
    const run = Runs.active();
    return [...(host.forSale().length ? [{ id: 'bspots', label: 'Copy spots', icon: 'clip', pick: copySpots }] : []),
      { id: 'bexport', label: 'Export', icon: 'out', pick: () => MyTeams.exportCopy(run ? Runs.exportCode() : Breaks.exportCode(), '#bexport') },
      { id: 'bdelete', label: run && !run.finished ? 'Delete run' : 'Delete break', icon: 'bin', pick: host.remove }];
  }
  function header() {
    const edit = host.editing(), run = Runs.active(), any = !!shown();
    const list = (p, label) => ({ id: 'tab-' + p, label, selected: page === p, pick: () => { if (page !== p) go(p); } });
    const title = page ? 'Breaks' : edit ? Breaks.label() : run ? run.name : any ? Breaks.label() : 'Break';
    Nav.pageTitle(title, Channel.dev);
    Nav.header({
      title, badge: Channel.dev && 'Dev',
      menu: !edit && (any || page) ? { id: 'bmenu', says: 'Switch break', open: openBreaks } : null,
      icons: !edit && !page && any ? icons() : [],
      tabs: page ? [list('active', 'Active'), list('finished', 'Finished')] : [{ id: 'tab-break', label: 'Break', selected: !GroupView.isOpen(), pick: host.back }], panel: 'bpanel',
      // The owner's browser is one that has opened a page here with #owner at the end of its address.
      row: { on: 'breaks', owner: Nav.owner(), dev: Channel.dev, versions: { live: Nav.address('breaks'), dev: Nav.address('breaks', true) }, go: { breaks: toList } },
      action: edit || Streamer.on() ? null : { id: 'bnew', label: 'New break', short: !!page, pick: () => begin(Breaks.create) },
    });
  }

  // ---------- the lists ----------
  function render() {
    header(); Whatnot.listed(!!page);
    const el = $('#blists'); el.hidden = !page;
    if (!page) { el.innerHTML = ''; if (!host.editing()) touch(); return; }
    const only = Streamer.on(), rows = listed().filter((e) => e.done === (page === 'finished'));
    const failed = [...new Set(rows.flatMap((e) => e.failed || []))];
    // Whatnot's column is there while a break listed has a show.
    const synced = page === 'active' && Whatnot.has(rows.filter((e) => e.run).map((e) => e.id));
    const count = (e) => { const n = e.setup && host.spotCount(e.setup); return n ? ` · ${plural(n, 'spot')}` : ''; };
    const status = (e) => esc(e.status) + count(e) + (!e.done && !only ? `<span class="bprog" role="img" aria-label="${esc(e.money.said)}"><i class="got" style="width:${e.money.got}"></i>${e.money.pending ? `<i class="wait" style="width:${e.money.wait}"></i>` : ''}${e.money.even ? `<i class="bmark" style="left:${e.money.even}"></i>` : ''}${e.money.goal ? `<i class="bmark goal" style="left:${e.money.goal}"></i>` : ''}</span>${e.run ? `<small aria-hidden="true">${e.money.collected}</small>` : ''}` : '');
    const html = `<div class="bltools">${synced ? Whatnot.toolsHtml() : ''}${only ? '' : '<button class="btn" id="bimport">Import</button>'}</div>` + (rows.length ? `<table class="btable${synced ? ' synced' : ''}${only ? ' only' : ''}"><thead><tr><th scope="col">Break</th><th scope="col">Checklists</th><th scope="col">Status</th>${synced ? '<th scope="col">Whatnot</th>' : ''}${only ? '' : '<th scope="col">Total</th>'}</tr></thead><tbody>${rows.map((e) =>
      `<tr data-open="${esc(e.key)}"><th scope="row"><button>${esc(e.name)}</button><small>${esc(e.about)}</small></th><td>${esc(e.sets.join(', '))}</td><td>${status(e)}</td>${synced ? `<td class="bsync">${e.run ? Whatnot.rowHtml(e.id, e.name) : ''}</td>` : ''}${only ? '' : `<td>${host.money(e.price)}</td>`}</tr>`).join('')}</tbody></table>${failed.length ? host.failed(failed) : ''}`
      : '<div class="empty"><p class="ebig">0 breaks</p></div>');
    // Redrawn only when it changes, and the row in focus stays in focus: checklists and totals arrive after the breaks.
    if (html === el.drawn && el.innerHTML) return;
    const was = el.contains(document.activeElement) ? document.activeElement : null, row = was && was.closest('[data-open]');
    el.innerHTML = el.drawn = html;
    if (row) { const now = el.querySelector(`[data-open="${CSS.escape(row.dataset.open)}"]`); (now && was.matches('[data-sync]') && now.querySelector('[data-sync]') || now && now.querySelector('button'))?.focus({ preventScroll: true }); }
    else if (was) ((was.id && $('#' + was.id)) || $('#bimport'))?.focus({ preventScroll: true });
  }

  const STYLES = `
  .bltools { display: flex; justify-content: flex-end; margin-bottom: 12px; }
  .btable { width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9; overflow: hidden; font-size: 14px; }
  .btable :is(th, td) { padding: 12px 8px; text-align: left; font-weight: 400; color: var(--muted); vertical-align: middle; } .btable tr > :first-child { padding-left: 18px; } .btable tr > :last-child { padding-right: 18px; text-align: right; }
  .btable thead th { padding-block: 9px; font-size: 12px; font-weight: 600; } .btable tbody tr { border-top: 1px solid #EFEDE8; cursor: pointer; } .btable tbody tr:hover { background: #FAF9F6; }
  .btable th button { display: block; border: 0; background: none; padding: 0; font: 700 20px/1.25 var(--cond); color: var(--ink); text-align: left; cursor: pointer; overflow-wrap: anywhere; } .btable tr:hover th button { text-decoration: underline; text-underline-offset: 3px; } .btable small { font-size: 13px; }
  .btable:not(.only) tbody td:last-child { font: 800 24px/1 var(--cond); color: var(--ink); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .btable.only tr > :last-child { text-align: left; }
  .btable thead th:nth-child(1) { width: 32%; } .btable thead th:nth-child(2) { width: 27%; }
  .btable.synced thead th:nth-child(1) { width: 26%; } .btable.synced thead th:nth-child(2) { width: 19%; } .btable.synced thead th:nth-child(4) { width: 19%; }
  /* A break's sales, on the bar that's beside a run's spots (lib/runs.js), without the labels of its two lines. */
  .bprog { position: relative; display: flex; height: 10px; max-width: 240px; margin: 9px 0 7px; border-radius: 3px; background: var(--line); } .bprog :is(.got, .wait) { height: 100%; border-radius: 3px; }
  .bmark { position: absolute; top: -3px; width: 3px; height: 16px; margin-left: -1.5px; background: var(--ink); } .bmark.goal { background: var(--accent); }
  .bsync .btn { font-size: 14px; color: var(--ink); } .bsync .btn:hover { color: #fff; } .bsync small { display: block; margin-top: 5px; } .bsync .wbad, .bltools .wbad { margin-top: 5px; }
  .bltools { flex-wrap: wrap; align-items: center; gap: 10px; } .bltools .wbad { margin: 0 auto 0 0; } .btn[aria-disabled="true"], .btn[aria-disabled="true"]:hover { border-color: var(--line); background: var(--surface); color: var(--muted); cursor: default; }
  .bchip a { color: var(--accent); font-weight: 600; text-underline-offset: 3px; }
  @media (max-width: 600px) {
    .bchip a { display: inline-flex; align-items: center; min-height: 44px; }
    .btable, .btable tbody { display: block; } .btable thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .btable tbody tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; padding: 10px 16px 12px; } .btable tbody tr:first-child { border-top: 0; } .btable tbody tr > :is(th, td):nth-child(n) { padding: 0; grid-column: 1; } .btable th button { min-height: 44px; margin-bottom: -6px; } .bprog { max-width: none; } .btable tbody tr > .bsync:nth-child(n):not(:empty) { grid-column: 1 / -1; display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; padding-top: 10px; } .bsync :is(small, .wbad) { margin: 0; } .btable:not(.only) tbody tr > td:nth-child(n):last-child { grid-column: 2; grid-row: 1; padding-top: 10px; }
  }`;
  function mount(h) {
    host = h;
    const s = document.createElement('style'); s.id = 'breaknav-styles'; s.textContent = STYLES; document.head.appendChild(s);
    $('#blists').onclick = (e) => { if (Whatnot.listClick(e)) return; if (e.target.closest('#bimport')) return MyTeams.openImport('#bimport, #bmenu'); const r = e.target.closest('[data-open]'); if (r) open(r.dataset.open); };
  }
  window.BreakNav = { mount, settle, render, canDuplicate, duplicate, go, page: () => page, setPage: (p) => { page = p === 'active' || p === 'finished' ? p : null; } };
})();
