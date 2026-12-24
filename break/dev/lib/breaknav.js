// The Break page's own navigation (owner, Dec 23): the header with the break's name, its menu, the links to checklists,
// and the Active and Finished lists.
//
// One break, one run. A saved break that hasn't been started, and every run (lib/runs.js), is one entry here:
//   Active     a break being set up, or a run still going
//   Finished   a finished run
// A break that has a run is shown as that run, not as its setup too. One that was run more than once, before this, has an
// entry for each run. An entry's key is "b:<break id>" or "r:<run id>".
//
//   BreakNav.mount({ doc, editing, chosen, reset, render, bar, start, money })   once Breaks and Runs are mounted
//     doc: where the runs are kept; editing(): in edit mode; chosen(): the product ids of the break shown
//     reset(): clear the search and what's open; render() / bar(): redraw the page / the summary bar
//     start(how): enter edit mode, how being what starts it; money(n): a total in words
//   BreakNav.settle()   makes sure something that exists is shown; true when it had to change (and redraw) the page
//   BreakNav.render()   the header, and the list when one is open
//   BreakNav.page() / setPage(p)   'active', 'finished', or null while a break is shown
//   BreakNav.go(p)      opens a list, as a step the browser's Back undoes
//   BreakNav.narrow()   the header has no room for the break's checklists, so the summary bar links to them
//
// The breaks opened last are kept in this browser: localStorage "bk:recent", a list of keys, latest first.
(function () {
  const { $, esc, icons } = Page, RECENT = 'bk:recent', KEEP = 20, SHOWN = 3;
  const PLUS = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 2v8M2 6h8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const boxesOf = (n) => `${n} box${n === 1 ? '' : 'es'}`;
  const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  // "Dec 21", with the year when it isn't this one.
  const day = (t) => { const d = new Date(t), y = d.getFullYear(); return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(y === new Date().getFullYear() ? {} : { year: 'numeric' }) }); };
  const typeName = (t) => t === 'player' ? 'Player break' : 'Team break';
  let host = null, page = null, busy = false, narrow = false, drawn = '';

  // ---------- every break ----------
  // Runs.list() gives a run's name and how many spots are sold; the rest is read from where lib/runs.js keeps its runs.
  function runEntries() {
    const kept = read('cl:runs'), raw = new Map(((kept && kept.sets && kept.sets[host.doc] || {}).list || []).map((r) => [r.id, r]));
    return Runs.list().map((r) => {
      const x = raw.get(r.id) || {}, [state, sold] = r.small.split(' · '), done = state === 'Finished';
      const boxes = [...String(x.boxes || '').matchAll(/(\d+) × /g)].reduce((n, m) => n + Number(m[1]), 0);
      const status = `${done && x.finished ? `Finished ${day(x.finished)}` : state} · ${sold}`;
      return { key: 'r:' + r.id, id: r.id, breakId: r.breakId, run: true, done, name: r.name, about: [typeName(x.type), boxes && boxesOf(boxes)].filter(Boolean).join(' · '),
        sets: String(x.set || '').split(' + ').filter(Boolean), status, note: status, price: (x.spots || []).reduce((n, s) => n + s.base, 0), time: x.finished || x.started || 0 };
    });
  }
  function entries() {
    const runs = runEntries(), started = new Set(runs.map((r) => r.breakId));
    const setups = Breaks.list().filter((b) => !started.has(b.id)).map((b) => {
      const about = `${typeName(b.type)} · ${boxesOf(b.boxes)}`;
      return { key: 'b:' + b.id, id: b.id, breakId: b.id, run: false, done: false, name: b.label, about, sets: b.sets, status: b.at ? `Set up ${day(b.at)}` : 'Set up', note: about, price: b.price, time: b.at || 0 };
    });
    return [...runs, ...setups].sort((a, b) => b.time - a.time);
  }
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
  // The run and the break are saved apart, and another tab hears of them one at a time. In this order it never sees a
  // state it would want to settle itself.
  function choose(e) {
    busy = true;
    try {
      if (e.run) { Runs.pick(e.id); if (Breaks.list().some((b) => b.id === e.breakId)) Breaks.pick(e.breakId); }
      else { Breaks.pick(e.id); Runs.pick(null); }
    } finally { busy = false; }
  }
  function settle() {
    if (busy || host.editing() || shown()) return false;
    const e = recent()[0];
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
  function begin(how) { page = null; if (GroupView.isOpen()) GroupView.show(null); host.start(how); }

  // ---------- the break's menu ----------
  function openBreaks() {
    const all = entries(), now = page ? null : shown(), source = now && all.find((e) => e.key === now), copy = source && Breaks.list().some((b) => b.id === source.breakId);
    const item = (e) => `<button class="mi si" role="menuitemradio" aria-checked="${e.key === now}" data-open="${esc(e.key)}"><span><b>${esc(e.name)}</b><small>${esc(e.note)}</small></span>${e.key === now ? `<span class="mic">${icons.check}</span>` : ''}</button>`;
    const link = (p, name) => `<button class="mi msec" role="menuitem" data-page="${p}"><b>${name}<small>${plural(all.filter((e) => e.done === (p === 'finished')).length, 'break')}</small></b><span class="chev" aria-hidden="true">${icons.chev}</span></button>`;
    const items = `<div role="group" aria-labelledby="bmrecent"><div class="mhd" id="bmrecent">Recent</div>${recent(all).slice(0, SHOWN).map(item).join('')}</div>`
      + `<div class="mpart" role="none">${link('active', 'Active')}${link('finished', 'Finished')}</div>`
      + `<div class="mpart" role="none"><button class="mi mact" role="menuitem" data-do="new">${PLUS}<span>New break</span></button>${copy ? '<button class="mi mact" role="menuitem" data-do="copy"><i></i><span>Duplicate</span></button>' : ''}</div>`;
    const box = Nav.openMenu($('#bmenu'), { label: 'Breaks', items, cls: 'breakmenu', align: 'left', under: $('#sethead .setblock') });
    if (box) box.onclick = (e) => {
      const m = e.target.closest('.mi'); if (!m) return;
      Nav.closeMenu(true);
      if (m.dataset.open) open(m.dataset.open);
      else if (m.dataset.page) go(m.dataset.page);
      else begin(m.dataset.do === 'new' ? Breaks.create : () => Breaks.duplicate(source.breakId));
    };
  }

  // ---------- the checklists, by year ----------
  function openLists() {
    const items = Sets.years().map((y, i) => `<button class="mi msec" role="menuitem" aria-expanded="${!i}" aria-controls="ysec-${i}"><b>${esc(y.year)}<small>${plural(y.sets.length, 'checklist')}</small></b><span class="chev" aria-hidden="true">${icons.chev}</span></button>`
      + `<div class="msub" id="ysec-${i}" role="group" aria-label="${esc(y.year)}"${i ? ' hidden' : ''}>${y.sets.map((s) => `<a class="mi si" role="menuitem" href="${esc(s.url)}" target="_top"><span><b>${esc(s.name)}</b>${s.sub ? `<small>${esc(s.sub)}</small>` : ''}</span></a>`).join('')}</div>`).join('');
    const box = Nav.openMenu($('#tab-lists'), { label: 'Checklists', items, cls: 'setmenu', align: 'left' });
    if (box) box.onclick = (e) => {
      const sec = e.target.closest('.msec'); if (!sec) return;
      const opening = sec.getAttribute('aria-expanded') !== 'true';
      for (const b of box.querySelectorAll('.msec')) { const on = opening && b === sec; b.setAttribute('aria-expanded', on); box.querySelector('#' + b.getAttribute('aria-controls')).hidden = !on; }
      Nav.placeMenu();
    };
  }

  // ---------- the header ----------
  function header() {
    const edit = host.editing(), run = Runs.active(), any = !!shown();
    const title = page ? 'Breaks' : edit ? Breaks.label() : run ? run.name : any ? Breaks.label() : 'Break', cls = `setbtn${title.length > 28 ? ' long' : ''}`;
    const html = `<div class="setblock">${edit || !any && !page ? `<h1 class="${cls}">${esc(title)}</h1>`
      : `<h1 class="seth1"><button class="${cls}" id="bmenu" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(title)}. Switch break"><span>${esc(title)}</span><span class="car">${icons.caret}</span></button></h1>`}<span class="devtag">Dev</span></div>`;
    if (html !== drawn) {
      const had = document.activeElement && document.activeElement.id === 'bmenu';
      drawn = html; $('#sethead').innerHTML = html;
      if ($('#bmenu')) $('#bmenu').onclick = openBreaks;
      if (had) $('#bmenu')?.focus({ preventScroll: true });
    }
    const nav = $('#bnav'); nav.hidden = false; nav.classList.toggle('atlist', !!page);
    for (const [id, on, here] of [['break', !page, !GroupView.isOpen()], ['active', page, page === 'active'], ['finished', page, page === 'finished']]) {
      const t = $('#tab-' + id); t.hidden = !on; t.setAttribute('aria-selected', !!on && here);
    }
    $('#bnew').hidden = edit;
    const docs = page ? [] : [...new Set(host.chosen().map((id) => Sets.setOf(id)).filter(Boolean).map((s) => s.doc))];
    const links = Sets.years().flatMap((y) => y.sets).filter((s) => docs.includes(s.doc)).map((s) => `<a class="tab" href="${esc(s.url)}" target="_top">${esc(s.name)}</a>`).join('');
    if ($('#blinks').innerHTML !== links) $('#blinks').innerHTML = links;
    fit();
  }
  // The break's checklists are in the header while they fit there, and in the summary bar otherwise.
  function fit() {
    const nav = $('#bnav'); if (!nav || nav.hidden) return;
    nav.classList.remove('tight');
    const now = matchMedia('(max-width: 600px)').matches || nav.scrollWidth > nav.clientWidth + 1;
    nav.classList.toggle('tight', now);
    if (now !== narrow) { narrow = now; if (!page) host.bar(); }
  }

  // ---------- the lists ----------
  function render() {
    header();
    const el = $('#blists'); el.hidden = !page;
    if (!page) { el.innerHTML = ''; if (!host.editing()) touch(); return; }
    const rows = entries().filter((e) => e.done === (page === 'finished'));
    el.innerHTML = rows.length ? `<table class="btable"><thead><tr><th scope="col">Break</th><th scope="col">Checklists</th><th scope="col">Status</th><th scope="col">Total</th></tr></thead><tbody>${rows.map((e) =>
      `<tr data-open="${esc(e.key)}"><th scope="row"><button>${esc(e.name)}</button><small>${esc(e.about)}</small></th><td>${esc(e.sets.join(', '))}</td><td>${esc(e.status)}</td><td>${host.money(e.price)}</td></tr>`).join('')}</tbody></table>`
      : '<div class="empty"><p class="ebig">0 breaks</p></div>';
  }

  const STYLES = `
  .band:has(.navtabs[hidden]) .bandin { padding-bottom: 14px; }
  #sethead .setblock { display: flex; flex-wrap: wrap; align-items: center; } #sethead h1 { min-width: 0; }
  .setbtn > span:first-child { min-width: 0; overflow-wrap: anywhere; } h1.setbtn { overflow-wrap: anywhere; } .setbtn.long { font-size: 28px; line-height: 1.1; }
  #bnav { white-space: nowrap; } #blinks { display: contents; } #bnav .tab:not([hidden]) { display: inline-flex; align-items: center; gap: 7px; } #tab-lists[aria-expanded="true"] { color: #fff; }
  #bnav .sm, #bnav.tight .lg, #bnav.tight #blinks { display: none; } #bnav.tight .sm { display: inline; }
  #bnew { flex: none; margin-left: auto; display: inline-flex; align-items: center; gap: 7px; height: 36px; padding: 0 13px; border: 1px solid #8D8872; border-radius: 6px; background: none; color: #fff; font: 600 14px var(--body); letter-spacing: 0; text-transform: none; cursor: pointer; } #bnew:hover { border-color: #fff; }
  .band :focus-visible { outline-color: var(--mustard); }
  .breakmenu .mhd { padding: 8px 10px 2px; font-size: 12.5px; font-weight: 600; color: var(--muted); } .mpart { margin-top: 4px; padding-top: 4px; border-top: 1px solid var(--line); }
  .breakmenu .mi b, .breakmenu .mi small { overflow-wrap: anywhere; } .breakmenu .mi.mact { grid-template-columns: 13px 1fr; font-weight: 600; } .mact .ico { width: 13px; height: 13px; }
  .menu.breakmenu { width: 300px; max-height: calc(100vh - 16px); }
  .btable { width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9; overflow: hidden; font-size: 14px; }
  .btable :is(th, td) { padding: 12px 8px; text-align: left; font-weight: 400; color: var(--muted); vertical-align: middle; } .btable tr > :first-child { padding-left: 18px; } .btable tr > :last-child { padding-right: 18px; text-align: right; }
  .btable thead th { padding-block: 9px; font-size: 12px; font-weight: 600; } .btable tbody tr { border-top: 1px solid #EFEDE8; cursor: pointer; } .btable tbody tr:hover { background: #FAF9F6; }
  .btable button { display: block; border: 0; background: none; padding: 0; font: 700 20px/1.25 var(--cond); color: var(--ink); text-align: left; cursor: pointer; overflow-wrap: anywhere; } .btable tr:hover button { text-decoration: underline; text-underline-offset: 3px; } .btable small { font-size: 13px; }
  .btable tbody td:last-child { font: 800 24px/1 var(--cond); color: var(--ink); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .btable thead th:nth-child(1) { width: 32%; } .btable thead th:nth-child(2) { width: 27%; }
  .bchip a { color: var(--accent); font-weight: 600; text-underline-offset: 3px; }
  @media (max-width: 600px) {
    .setbtn.long { font-size: 24px; } #bmenu { min-height: 44px; } #bnav .tab:not([hidden]) { min-height: 44px; padding: 8px 0 7px; } #bnew { height: 44px; margin-bottom: 6px; } .bchip a { display: inline-flex; align-items: center; min-height: 44px; }
    #bnav.atlist #bnew { width: 44px; padding: 0; justify-content: center; } #bnav.atlist #bnew span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .btable, .btable tbody { display: block; } .btable thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
    .btable tbody tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; padding: 10px 16px 12px; } .btable tbody tr:first-child { border-top: 0; } .btable tbody tr > :is(th, td):nth-child(n) { padding: 0; grid-column: 1; } .btable button { min-height: 44px; margin-bottom: -6px; } .btable tbody tr > td:nth-child(n):last-child { grid-column: 2; grid-row: 1; padding-top: 10px; }
  }
  @media (max-width: 360px) { #bnav { gap: 0 10px; flex-wrap: wrap; } #bnew { padding: 0 9px; } }`;
  function mount(h) {
    host = h;
    const s = document.createElement('style'); s.id = 'breaknav-styles'; s.textContent = STYLES; document.head.appendChild(s);
    $('#tab-active').onclick = () => { if (page !== 'active') go('active'); };
    $('#tab-finished').onclick = () => { if (page !== 'finished') go('finished'); };
    $('#tab-lists').onclick = openLists;
    $('#bnew').onclick = () => begin(Breaks.create);
    $('#blists').onclick = (e) => { const r = e.target.closest('[data-open]'); if (r) open(r.dataset.open); };
    window.addEventListener('resize', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  }
  window.BreakNav = { mount, settle, render, go, page: () => page, setPage: (p) => { page = p === 'active' || p === 'finished' ? p : null; }, narrow: () => narrow };
})();
