// Where you can go on the Break page (owner, Dec 23): what its header shows (nav/ draws it), what's in the break's menu,
// and the index of every break (owner, Jan 2, 2027; #234, #235). Also the icons by its name, which act on the break itself.
//
// One break, one run. A saved break that hasn't been started, and every run (lib/runs.js), is one entry here. The index has them by
// what they are:
//   Selling    a run still going: its sales on the bar that's beside its spots, how many spots are for sale, sold and pending, and
//              its Whatnot show's sales, which come in when Sync is pressed (lib/whatnot.js)
//   Set up     a break being set up
//   Finished   a finished run: its sales, fees and profit as in its record, with a total of them all. Past a few, a button lists the rest
//   Start with a box    every box of every set, each opening a new break with one of it
// A break that has a run is shown as that run, not as its setup too. One that was run more than once, before this, has an
// entry for each run. An entry's key is "b:<break id>" or "r:<run id>".
//
// Opening the page shows the index. A reload stays on the break that was shown, so that a sale goes on: which of the two it was is kept
// for the window, in sessionStorage "bk:page". An edit that was left open comes first either way (lib/breaks.js).
//
//   BreakNav.mount({ doc, editing, docs, failed, reset, render, back, start, remove, money, forSale, boxes, boxesState })   once Breaks and Runs are mounted
//     doc: where the runs are kept; editing(): in edit mode; docs(): the documents of the sets of the break
//     shown; failed(names): says that some couldn't be read, with Try again
//     reset(): clear the search and what's open; render(): redraw the page; back(): from a spot's page to the break
//     spotCount(b): how many spots a break of Breaks.list() has, or null while that's unknown
//     start(how): enter edit mode, how being what starts it; remove(): ask whether to delete
//     the break shown; money(n): a total in words
//     boxes(): [{ name, sub, boxes: [{ id, name, price }] }], the sets and their boxes that have arrived; boxesState(): 'ok', 'wait' or 'bad'
//     forSale(): [[name, asking price, players' names]] of the spots for sale in the break shown
//   BreakNav.settle()   makes sure something that exists is shown; true when it had to change (and redraw) the page
//   BreakNav.render()   the header, and the index when it's open
//   BreakNav.page() / setPage(p)   'active' for the index, or null while a break is shown
//   BreakNav.canDuplicate() / duplicate()   the break shown, for Duplicate in its summary
//   BreakNav.go()       opens the index, as a step the browser's Back undoes
//
// The breaks opened last are kept in this browser: localStorage "bk:recent", a list of keys, latest first.
(function () {
  const { $, esc } = Page, RECENT = 'bk:recent', KEEP = 20, SHOWN = 3, PAGE = 'bk:page', LATEST = 5;
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const boxesOf = (n) => `${n} box${n === 1 ? '' : 'es'}`;
  const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  // "Dec 21", with the year when it isn't this one.
  const day = (t) => { const d = new Date(t), y = d.getFullYear(); return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(y === new Date().getFullYear() ? {} : { year: 'numeric' }) }); };
  const typeName = (t) => t === 'player' ? 'Player break' : 'Team break';
  let host = null, page = null, busy = false;
  // all: every finished break is listed. trial: a new break begun from the index, until it's saved or left.
  let all = false, trial = null;

  // ---------- every break ----------
  // Runs.list() gives a run's name and how many spots are sold; the rest is read from where lib/runs.js keeps its runs.
  function runEntries() {
    const kept = read('cl:runs'), raw = new Map(((kept && kept.sets && kept.sets[host.doc] || {}).list || []).map((r) => [r.id, r]));
    return Runs.list().map((r) => {
      const x = raw.get(r.id) || {}, [state, ...sold] = r.small.split(' · '), done = state === 'Finished';
      const boxes = [...String(x.boxes || '').matchAll(/(\d+) × /g)].reduce((n, m) => n + Number(m[1]), 0);
      const status = `${done && x.finished ? `Finished ${day(x.finished)}` : state} · ${sold.join(' · ')}`;
      return { key: 'r:' + r.id, id: r.id, breakId: r.breakId, run: true, done, name: r.name, about: [typeName(x.type), boxes && boxesOf(boxes)].filter(Boolean).join(' · '), type: typeName(x.type), boxes: String(x.boxes || ''), day: x.finished ? day(x.finished) : '', sum: r.sum,
        sets: String(x.set || '').split(' + ').filter(Boolean), status, note: status, price: (x.spots || []).reduce((n, s) => n + (s.state === 'part' ? 0 : s.base), 0), money: r.money, time: x.finished || x.started || 0 };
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
    // A new break begun from the index and left without saving goes back to it.
    if (trial && !host.editing()) { const id = trial; trial = null; if (!Breaks.list().some((b) => b.id === id)) page = 'active'; }
    // In streamer mode a break being set up gives way to the list.
    if (Streamer.on() && !busy && !page && !host.editing() && !Runs.active()) { page = 'active'; if (GroupView.isOpen()) GroupView.show(null); else host.render(); return true; }
    if (busy || host.editing() || shown()) return false;
    // A break started in another window is shown as its run.
    const id = Breaks.currentId(), e = entries().find((x) => x.run && x.breakId === id) || recent()[0];
    if (e) choose(e); else if (Breaks.currentId()) Breaks.pick(null); else if (page) return false;
    // With nothing to show, there's the index.
    if (!e && !page) { page = 'active'; if (GroupView.isOpen()) { GroupView.show(null); return true; } }
    host.render(); return true;
  }
  const redraw = () => { if (GroupView.isOpen()) GroupView.show(null); else host.render(); };
  function open(key) {
    const e = entries().find((x) => x.key === key); if (!e) return;
    Steps.go(() => { page = null; host.reset(); choose(e); redraw(); });
    window.scrollTo(0, 0); $('#bmenu')?.focus({ preventScroll: true });
  }
  function go() {
    Steps.go(() => { page = 'active'; redraw(); });
    window.scrollTo(0, 0); $('#blists').focus({ preventScroll: true });
  }
  // Breaks, in the row of products. An edit is left as Cancel leaves it, which asks first when something would be lost.
  function toList() { if (host.editing()) $('#ecancel').click(); if (!host.editing() && !page) go(); }
  function begin(how) { const was = page; page = null; if (GroupView.isOpen()) GroupView.show(null); host.start(how); trial = was && host.editing() ? Breaks.id() : null; }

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
    Nav.menu(button, { label: 'Breaks', cls: 'breakmenu', groups: [
      { heading: 'Recent', items: recent(all).slice(0, SHOWN).map((e) => ({ key: e.key, label: e.name, note: e.note, current: e.key === now, pick: () => open(e.key) })) },
      { line: true, items: [{ key: 'active', label: 'Index', pick: go }] },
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
      { id: 'bdelete', label: 'Delete', icon: 'bin', pick: host.remove }];
  }
  function header() {
    const edit = host.editing(), run = Runs.active(), any = !!shown();
    const title = page ? 'Breaks' : edit ? Breaks.label() : run ? run.name : any ? Breaks.label() : 'Breaks';
    Nav.pageTitle(title, Channel.dev);
    Nav.header({
      title, badge: Channel.dev && 'Dev',
      menu: !edit && !page && any ? { id: 'bmenu', says: 'Switch break', open: openBreaks } : null,
      icons: !edit && !page && any ? icons() : [],
      tabs: page ? [] : [{ id: 'tab-break', label: 'Break', selected: !GroupView.isOpen(), pick: host.back }], panel: 'bpanel',
      // The owner's browser is one that has opened a page here with #owner at the end of its address.
      row: { on: 'breaks', owner: Nav.owner(), dev: Channel.dev, versions: { live: Nav.address('breaks'), dev: Nav.address('breaks', true) }, go: { breaks: toList } },
      action: edit || Streamer.on() ? null : { id: 'bnew', label: 'New break', pick: () => begin(Breaks.create) },
    });
  }

  // ---------- the index ----------
  const money = (x) => host.money(x);
  const bar = (m) => `<span class="bprog" role="img" aria-label="${esc(m.said)}"><i class="got" style="width:${m.got}"></i>${m.pending ? `<i class="wait" style="width:${m.wait}"></i>` : ''}${m.even ? `<i class="bmark" style="left:${m.even}"></i>` : ''}${m.goal ? `<i class="bmark goal" style="left:${m.goal}"></i>` : ''}</span>`;
  const head = (id, title, n, more = '') => `<div class="bihead"><h2 id="${id}">${title}${n ? ` <small>${n}</small>` : ''}</h2>${more}</div>`;
  const nameOf = (e) => `<button class="bname">${esc(e.name)}</button>`;
  const soldOf = (e) => `${e.sum.sold + e.sum.waiting} of ${e.sum.of} sold`;
  // Streamer mode has only the breaks' names and how many of their spots are sold.
  function sellingHtml(list, only) {
    const some = Whatnot.has(list.map((e) => e.id));
    const card = (e) => {
      const m = e.money, t = e.sum, count = (n, label, cls = '') => `<span class="${cls}"><b>${n}</b> ${label}</span>`;
      const sync = some ? Whatnot.rowHtml(e.id, e.name) : '', about = `<small>${esc([e.type, e.boxes || e.sets.join(', ')].filter(Boolean).join(' · '))}</small>`;
      return `<article class="bicard" data-open="${esc(e.key)}"><div class="bitop"><h3>${nameOf(e)}${about}</h3>${only ? '' : `<div class="bisales"><b>${m.sales}</b><small>${t.gap}</small></div>`}</div>
        ${only ? `<div class="bicount"><span>${soldOf(e)}</span></div>` : `${bar(m)}<div class="bilines" aria-hidden="true">${t.even ? `<span><i></i>Break even <b>${t.even}</b></span>` : ''}<span><i class="goal"></i>${t.aim} <b>${t.target}</b></span></div>
        <div class="bicount">${count(t.open, 'for sale')}${count(t.sold, 'sold', 'sold')}${t.waiting ? count(t.waiting, `pending · ${m.pending}`, 'pend') : ''}</div>`}${sync ? `<div class="bsync">${sync}</div>` : ''}</article>`;
    };
    return `<section aria-labelledby="bi-sell">${head('bi-sell', 'Selling', list.length, some ? `<span class="bltools">${Whatnot.toolsHtml()}</span>` : '')}<div class="bicards">${list.map(card).join('')}</div></section>`;
  }
  function setupHtml(list) {
    const failed = [...new Set(list.flatMap((e) => e.failed || []))];
    const row = (e) => { const n = host.spotCount(e.setup); return `<li data-open="${esc(e.key)}"><div>${nameOf(e)}<small>${esc([e.about, ...e.sets].join(' · '))}${n ? ` · ${plural(n, 'spot')}` : ''}</small></div><div class="binum"><b>${money(e.price)}</b><small>target</small></div></li>`; };
    return `<section aria-labelledby="bi-set">${head('bi-set', 'Set up', list.length)}<ul class="birows">${list.map(row).join('')}</ul>${failed.length ? host.failed(failed) : ''}</section>`;
  }
  function finishedHtml(list, only) {
    const shown = all ? list : list.slice(0, LATEST), sum = (k) => list.reduce((n, e) => n + e.sum[k], 0), cell = (x, label = '') => `<td>${x ? Runs.whole(x) : '$—'}${label && `<small class="biphone">${label}</small>`}</td>`;
    const row = (e) => `<tr data-open="${esc(e.key)}"><th scope="row">${nameOf(e)}<small>${esc([e.day, ...e.sets, soldOf(e)].filter(Boolean).join(' · '))}${only ? '' : `<span class="biphone"> · ${e.money.sales} sales</span>`}</small></th>${only ? '' : cell(e.sum.sales) + cell(e.sum.fees) + cell(e.sum.profit, 'profit')}</tr>`;
    const more = list.length > LATEST ? `<button class="link" id="biall" aria-expanded="${all}">${all ? `Latest ${LATEST}` : `All ${list.length}`}</button>` : '';
    return `<section aria-labelledby="bi-done">${head('bi-done', 'Finished', list.length, more)}<table class="btable${only ? ' only' : ''}"><thead><tr><th scope="col">Break</th>${only ? '' : '<th scope="col">Sales</th><th scope="col">Fees</th><th scope="col">Profit</th>'}</tr></thead><tbody>${shown.map(row).join('')}</tbody>${only || list.length < 2 ? '' : `<tfoot><tr><th scope="row">Total</th>${cell(sum('sales'))}${cell(sum('fees'))}${cell(sum('profit'), 'profit')}</tr></tfoot>`}</table></section>`;
  }
  function boxesHtml() {
    const sets = host.boxes(), state = host.boxesState(), box = (b) => `<button data-box="${b.id}"><span>${esc(b.name)}</span><b>${money(b.price)}</b></button>`;
    return `<section class="bistart" aria-labelledby="bi-box">${head('bi-box', 'Start with a box', 0, '<button class="btn" id="bimport">Import</button>')}<div class="bisets">${sets.map((s) => `<div class="biset"><h3>${esc(s.name)}</h3>${s.sub ? `<small>${esc(s.sub)}</small>` : ''}${s.boxes.map(box).join('')}</div>`).join('')}</div>${state === 'bad' ? host.failed(Sets.failed()) : state === 'wait' && !sets.length ? '<div class="empty">Loading…</div>' : ''}</section>`;
  }
  function render() {
    header(); Whatnot.listed(!!page);
    try { sessionStorage.setItem(PAGE, page ? 'index' : 'break'); } catch (e) {}
    const el = $('#blists'); el.hidden = !page;
    if (!page) { el.innerHTML = ''; if (!host.editing()) touch(); return; }
    const only = Streamer.on(), list = listed(), selling = list.filter((e) => e.run && !e.done), setup = list.filter((e) => !e.run), done = list.filter((e) => e.done);
    const main = (setup.length ? setupHtml(setup) : '') + (done.length ? finishedHtml(done, only) : ''), start = only ? '' : boxesHtml();
    const html = (selling.length ? sellingHtml(selling, only) : '') + (main || start ? `<div class="bilow${main && start ? '' : ' one'}">${main ? `<div>${main}</div>` : ''}${start}</div>` : '') || '<div class="empty"><p class="ebig">0 breaks</p></div>';
    // Redrawn only when it changes, and what's in focus stays in focus: checklists and totals arrive after the breaks.
    if (html === el.drawn && el.innerHTML) return;
    const was = el.contains(document.activeElement) ? document.activeElement : null, row = was && was.closest('[data-open]');
    el.innerHTML = el.drawn = html;
    if (row) { const now = el.querySelector(`[data-open="${CSS.escape(row.dataset.open)}"]`); (now && was.matches('[data-sync]') && now.querySelector('[data-sync]') || now && now.querySelector('.bname'))?.focus({ preventScroll: true }); }
    else if (was && was !== el) ((was.id && $('#' + was.id)) || (was.dataset.box && el.querySelector(`[data-box="${was.dataset.box}"]`)) || el).focus({ preventScroll: true });
  }

  const STYLES = `
  #blists { outline: none; } .bihead { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 40px; margin: 0 2px 8px; } .bihead h2 { margin: 0; font: 700 22px/1.2 var(--cond); } #blists .bihead h2 small { font-size: inherit; } #blists section { margin-bottom: 22px; }
  #blists .bname { display: block; border: 0; background: none; padding: 0; font: 700 20px/1.25 var(--cond); color: var(--ink); text-align: left; cursor: pointer; overflow-wrap: anywhere; } #blists [data-open] { cursor: pointer; } #blists small { font-size: 13px; color: var(--muted); }
  .bicards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 16px; }
  .bicard { display: flex; flex-direction: column; min-width: 0; padding: 14px 18px 12px; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; }
  .bitop { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; } .bitop h3 { min-width: 0; margin: 0; font: inherit; line-height: 1.35; } #blists .bitop .bname { font-size: 24px; line-height: 1.15; }
  .bisales { flex: none; text-align: right; } .bisales b { display: block; font: 800 30px/1 var(--cond); font-variant-numeric: tabular-nums; }
  /* A break's sales, on the bar that's beside a run's spots (lib/runs.js). */
  .bprog { position: relative; display: flex; height: 12px; margin: 15px 0 12px; border-radius: 3px; background: var(--line); } .bprog :is(.got, .wait) { height: 100%; border-radius: 3px; } .bprog .got { background: #0F7A55; } .bprog .wait { background: #B85A22; }
  .bmark { position: absolute; top: -4px; width: 3px; height: 20px; margin-left: -1.5px; background: var(--ink); } .bmark.goal { background: var(--accent); }
  .bilines { display: flex; flex-wrap: wrap; gap: 2px 18px; font-size: 13px; color: var(--muted); } .bilines span { display: inline-flex; align-items: center; gap: 6px; } .bilines i { width: 3px; height: 13px; background: var(--ink); } .bilines .goal { background: var(--accent); } .bilines b { font-weight: 600; color: var(--ink); }
  .bicount { display: flex; flex-wrap: wrap; gap: 4px 20px; margin-top: 12px; font-size: 13px; color: var(--muted); } .bicount b { font: 800 22px/1 var(--cond); color: var(--ink); } .bicount .sold b { color: #0F7A55; } .bicount .pend b { color: #B85A22; }
  #blists .bsync { display: flex; flex-flow: row-reverse wrap; align-items: center; justify-content: space-between; gap: 4px 12px; margin: auto -6px -4px 0; cursor: default; } .bicount + .bsync { border-top: 1px solid #EFEDE8; margin-top: auto; padding-top: 8px; } .bicount:has(+ .bsync) { margin-bottom: 12px; } .bsync .btn { font-size: 14px; } .bsync small { margin-right: auto; } .bodd { font-weight: 600; color: #B85A22; }
  .bltools { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 10px; } .btn[aria-disabled="true"], .btn[aria-disabled="true"]:hover { border-color: var(--line); background: var(--surface); color: var(--muted); cursor: default; }
  .bilow { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 0 24px; align-items: start; } .bilow.one { grid-template-columns: minmax(0, 1fr); }
  .birows { margin: 0; padding: 0; list-style: none; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; } .birows li { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 12px 18px; } .birows li + li { border-top: 1px solid #EFEDE8; } .birows li > div:first-child { min-width: 0; }
  .binum { flex: none; text-align: right; } .binum b { display: block; font: 800 22px/1.1 var(--cond); font-variant-numeric: tabular-nums; }
  .btable { width: 100%; border-collapse: collapse; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; } .btable :is(th, td) { padding: 11px 8px; text-align: right; font-weight: 400; font-variant-numeric: tabular-nums; } .btable tr > :first-child { padding-left: 18px; text-align: left; } .btable tr > :last-child { padding-right: 18px; }
  .btable thead th { padding-block: 9px; font-size: 12px; font-weight: 600; color: var(--muted); } .btable tbody tr { border-top: 1px solid #EFEDE8; } .btable td:nth-child(3) { color: var(--muted); } .btable td:last-child { font: 800 20px/1 var(--cond); } .btable tfoot tr { border-top: 2px solid var(--ink); } .btable tfoot :is(th, td:not(:last-child)) { font-weight: 600; color: var(--ink); } .biphone { display: none; }
  #blists #biall { min-height: 40px; color: var(--accent); font-weight: 600; text-decoration: none; }
  .bisets { display: grid; gap: 18px; padding: 14px 16px 16px; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; } .bisets:empty { display: none; } .biset h3 { margin: 0 0 6px; font: 700 18px/1.25 var(--cond); } .biset > small { display: none; }
  .biset button { width: 100%; min-height: 38px; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 4px 12px; border: 0; border-radius: 6px; background: var(--bg); color: var(--accent); font: 600 14px var(--body); text-align: left; cursor: pointer; } .biset button + button { margin-top: 6px; } .biset button b { font-weight: 600; color: var(--ink); }
  /* With nothing beside them the boxes have the page's width, a card for each set. */
  .bilow.one .bisets { display: block; columns: 3 290px; column-gap: 16px; padding: 0; background: none; box-shadow: none; } .bilow.one .biset { break-inside: avoid; margin-bottom: 16px; padding: 14px 16px 16px; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; } .bilow.one .biset h3 { margin: 0; font-size: 20px; } .bilow.one .biset h3 + button { margin-top: 8px; } .bilow.one .biset > small { display: block; margin-bottom: 10px; }
  .bchip a { color: var(--accent); font-weight: 600; text-underline-offset: 3px; }
  @media (hover: hover) { #blists [data-open]:hover .bname { text-decoration: underline; text-underline-offset: 3px; } .birows li:hover, .btable tbody tr:hover { background: #FAF9F6; } .biset button:hover { background: #EAE7E0; } }
  @media (max-width: 820px) { .bilow { grid-template-columns: minmax(0, 1fr); } }
  @media (max-width: 600px) {
    .bchip a { display: inline-flex; align-items: center; min-height: 44px; }
    .biset button, #blists #biall, #blists .btn { min-height: 44px; } #blists .bname { padding: 10px 0 4px; min-height: 44px; } .bicard { padding: 4px 16px 12px; } .bitop { flex-wrap: wrap; gap: 0 12px; } .bitop h3 { flex: 1 1 190px; } #blists .bitop .bname { font-size: 21px; } .bitop .bisales { margin-left: auto; padding-top: 10px; } .birows li { padding: 2px 16px 12px; }
    .btable, .btable :is(tbody, tfoot) { display: block; } .btable thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); } .btable :is(tbody, tfoot) tr { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 2px 16px 12px; } .btable tfoot tr { padding-top: 12px; } .btable tr > :is(th, td):nth-child(n) { padding: 0; } .btable td:not(:last-child) { display: none; } .biphone { display: inline; } #blists td .biphone { display: block; font: 400 12px/1.3 var(--body); }
  }`;
  function mount(h) {
    host = h;
    const s = document.createElement('style'); s.id = 'breaknav-styles'; s.textContent = STYLES; document.head.appendChild(s);
    // A browser brings back a tab it had put away as it reloads one.
    let was = null; try { was = sessionStorage.getItem(PAGE); } catch (e) {}
    const nav = performance.getEntriesByType('navigation')[0];
    page = was === 'break' && (nav && nav.type === 'reload' || document.wasDiscarded) ? null : 'active';
    $('#blists').tabIndex = -1;
    $('#blists').onclick = (e) => {
      const box = e.target.closest('[data-box]'); if (box) return begin(() => { Breaks.create(); Breaks.setQty(Number(box.dataset.box), 1); });
      if (e.target.closest('#biall')) { all = !all; render(); return; }
      if (e.target.closest('.bsync') && !e.target.closest('button')) return;
      if (Whatnot.listClick(e)) return; if (e.target.closest('#bimport')) return MyTeams.openImport('#bimport, #bmenu'); const r = e.target.closest('[data-open]'); if (r) open(r.dataset.open);
    };
  }
  window.BreakNav = { mount, settle, render, canDuplicate, duplicate, go, page: () => page, setPage: (p) => { page = p && p !== 'break' ? 'active' : null; } };
})();
