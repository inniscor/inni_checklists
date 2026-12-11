// View: how every list on the widget pages is grouped and ordered, plus the page chrome both pages share (the sticky
// toolbar and Back to top). Shared so the Checklist, 1/1s, Default and Break tabs all work the same way.
//
//   Group by: Subset, Team, Player. Each page offers what applies (the Breakdown has no Subset).
//   Sort by:  A–Z (Set order when grouped by Subset), Value %, Cards, Autos, Case Hit/SSP, 1/1s pulled. The numbers are
//             the set's stats (lib/stats.js), so a team sorts the same on every tab and page.
//
// It's one choice for every tab and page, saved in this browser (localStorage "cl:view"), so switching tabs, pages or
// sets keeps the same grouping and order. Where the saved choice isn't offered, the page uses its fallback (Team for
// Subset on the Breakdown; Cards for Value % in a doc without player weights) and the saved choice stays for the
// places that offer it. Until the visitor picks, lists sort by Value % (Cards without weights).
//
//   View.group(offered)            the grouping to use, from the page's offered list, e.g. ['team', 'player']
//   View.sort(offered)             the sort to use, from the offered sort keys
//   View.set({ groupBy, sortBy })  save a choice
//   View.controls({ groups, sorts })  → HTML for the Group by pill and the Sort by button (put it in #viewbar)
//   View.bind(el, changed)         clicks in that element: picks a grouping, or opens the sort menu; then changed()
//   View.onChange(fn)              another page (or set) in this browser changed the view
//   View.mountScroll({ toolbar, foot, fab, top })   sticky toolbar shadow and Back to top; returns update()
(function () {
  const KEY = 'cl:view';
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const GROUPS = [['subset', 'Subset'], ['team', 'Team'], ['player', 'Player']];
  const SORTS = [['name', 'A–Z'], ['value', 'Value %'], ['cards', 'Cards'], ['autos', 'Autos'], ['hits', 'Case Hit/SSP'], ['pulled', '1/1s pulled']];
  const ICON = {
    caret: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.6 6 7.6l3-3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    check: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.4 6.3 4.9 8.7 9.7 3.5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };

  // ---------- the saved choice ----------
  function load() {
    let v = null;
    try { v = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) {}
    if (!v || typeof v !== 'object') {
      // Before cl:view the checklist kept a grouping per tab (cl:groupBy); its Checklist tab's grouping carries over.
      v = {};
      try { const old = JSON.parse(localStorage.getItem('cl:groupBy') || 'null'); if (old && old.checklist) v.groupBy = old.checklist; } catch (e) {}
    }
    if (v.sortBy === 'live') v.sortBy = 'pulled';  // 1/1s were counted live before Dec 10
    return {
      groupBy: GROUPS.some(([k]) => k === v.groupBy) ? v.groupBy : null,
      sortBy: SORTS.some(([k]) => k === v.sortBy) ? v.sortBy : null,
    };
  }
  let V = load();
  function set(patch) {
    V = { ...V, ...patch };
    try { localStorage.setItem(KEY, JSON.stringify(V)); } catch (e) {}
  }
  const group = (offered) => offered.includes(V.groupBy) ? V.groupBy : offered.includes('team') ? 'team' : offered[0];
  function sort(offered) {
    if (offered.includes(V.sortBy)) return V.sortBy;
    return offered.includes('value') ? 'value' : offered.includes('cards') ? 'cards' : offered[0];
  }
  const sortLabel = (k, by) => k === 'name' && by === 'subset' ? 'Set order' : SORTS.find(([x]) => x === k)[1];
  const listeners = [];
  window.addEventListener('storage', (e) => { if (e.key === KEY) { V = load(); listeners.forEach((f) => f()); } });

  // ---------- controls ----------
  // groups / sorts: the keys this page (and tab) offers, in display order.
  let offer = { groups: [], sorts: [] };
  function controls({ groups, sorts }) {
    offer = { groups, sorts };
    const by = group(groups), s = sort(sorts);
    const g = groups.length > 1 ? `<span class="vgroup"><span class="seglabel">Group by</span><span class="seg" role="group" aria-label="Group by" id="groupby">` +
      GROUPS.filter(([k]) => groups.includes(k)).map(([k, l]) => `<button data-group="${k}" aria-pressed="${by === k}">${l}</button>`).join('') + '</span></span>' : '';
    const label = sortLabel(s, by);
    return g + `<span class="vsort"><span class="seglabel">Sort by</span><button class="sortbtn" id="sortbtn" data-sort-current="${s}" aria-haspopup="menu" aria-expanded="false" aria-label="Sort by ${esc(label)}">` +
      `<span>${esc(label)}</span><span class="car">${ICON.caret}</span></button></span>`;
  }
  function bind(el, changed) {
    el.addEventListener('click', (e) => {
      const g = e.target.closest('[data-group]');
      // The pill is redrawn, so focus goes back to the choice just made.
      if (g) { if (g.getAttribute('aria-pressed') !== 'true') { set({ groupBy: g.dataset.group }); changed(); document.querySelector(`#groupby [data-group="${g.dataset.group}"]`)?.focus(); } return; }
      const btn = e.target.closest('#sortbtn');
      if (!btn || !window.Nav) return;
      const by = group(offer.groups), cur = sort(offer.sorts);
      const items = offer.sorts.map((k) => `<button class="mi" role="menuitemradio" aria-checked="${k === cur}" data-sort="${k}"><span class="mic"></span><span><b>${esc(sortLabel(k, by))}</b></span>${k === cur ? `<span class="mic">${ICON.check}</span>` : '<span></span>'}</button>`).join('');
      const box = Nav.openMenu(btn, { label: 'Sort by', items, cls: 'sortmenu', sheetHead: '<div class="sh"><strong>Sort by</strong></div>' });
      if (box) box.onclick = (ev) => {
        const it = ev.target.closest('[data-sort]'); if (!it) return;
        Nav.closeMenu(true);
        if (it.dataset.sort !== cur) { set({ sortBy: it.dataset.sort }); changed(); document.querySelector('#sortbtn')?.focus(); }
      };
    });
  }

  // ---------- tabs ----------
  // Keyboard tabs: Left/Right (and Home/End) move between the visible tabs and select them; only the selected tab is
  // in the Tab order, and the list (the tab panel) is labelled by it.
  function tabs(list, panel) {
    const sync = () => {
      const all = [...list.querySelectorAll('[role="tab"]')];
      for (const t of all) { t.tabIndex = t.getAttribute('aria-selected') === 'true' ? 0 : -1; t.setAttribute('aria-controls', panel.id); }
      const cur = all.find((t) => t.getAttribute('aria-selected') === 'true');
      if (cur && cur.id) panel.setAttribute('aria-labelledby', cur.id);
    };
    panel.setAttribute('role', 'tabpanel');
    new MutationObserver(sync).observe(list, { attributes: true, subtree: true, attributeFilter: ['aria-selected', 'hidden'] });
    sync();
    list.addEventListener('keydown', (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
      const all = [...list.querySelectorAll('[role="tab"]')].filter((t) => !t.hidden && t.offsetParent);
      const i = all.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault();
      const n = all.length, j = e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + n) % n;
      all[j].click(); all[j].focus();
    });
  }

  // ---------- sticky toolbar and back to top ----------
  // The toolbar (search, chips) sticks to the top and gets a shadow once stuck. The footer's Back to top shows when the
  // page is taller than the screen; the floating button shows after about a screen of scrolling, until the footer shows.
  function mountScroll({ toolbar, foot, fab, top }) {
    const update = () => {
      const y = window.scrollY, vh = window.innerHeight;
      toolbar.classList.toggle('stuck', y > 0 && toolbar.getBoundingClientRect().top <= 0);
      foot.hidden = document.documentElement.scrollHeight - (foot.hidden ? 0 : foot.offsetHeight) <= vh + 4;
      const footInView = !foot.hidden && foot.getBoundingClientRect().top < vh;
      fab.classList.toggle('show', y > vh * 0.75 && !footInView);
    };
    const toTop = (e) => {
      const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: 0, behavior: smooth ? 'smooth' : 'auto' });
      // Keyboard users land at the top of the page too.
      if (e && e.detail === 0) (typeof top === 'function' ? top() : null)?.focus({ preventScroll: true });
    };
    [foot.querySelector('button'), fab].forEach((b) => b && (b.onclick = toTop));
    let ticking = false;
    const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(() => { ticking = false; update(); }); } };
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    // Rows reached with Tab (or scrolled into view) stop below the sticky toolbar instead of behind it.
    if (window.ResizeObserver) new ResizeObserver(() => document.documentElement.style.setProperty('--stick-h', toolbar.offsetHeight + 8 + 'px')).observe(toolbar);
    return update;
  }

  const STYLES = `
  .toolbar { position: sticky; top: 0; z-index: 5; background: var(--bg); margin: 0 -12px; padding: 6px 12px 8px; transition: box-shadow .15s; }
  .toolbar.stuck { box-shadow: 0 8px 12px -10px rgba(20, 33, 46, .35); }
  .foot { display: flex; justify-content: center; padding: 20px 0 4px; }
  .fab { position: fixed; right: 16px; bottom: 16px; z-index: 8; display: inline-flex; align-items: center; gap: 6px; border: 0; border-radius: 999px; background: var(--ink); color: #fff; padding: 9px 14px 9px 12px; font-size: 14px; font-weight: 500; cursor: pointer; box-shadow: 0 6px 18px rgba(20, 33, 46, .25); opacity: 0; visibility: hidden; transform: translateY(8px); transition: opacity .15s, transform .15s, visibility .15s; }
  .fab.show { opacity: 1; visibility: visible; transform: none; }
  .fab .ico, .foot .ico { width: 15px; height: 15px; }
  @media (max-width: 600px) { .fab { padding: 11px; } .fab span { display: none; } }
  .summary { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin: 14px 2px 6px; color: var(--muted); font-size: 14px; }
  .summary .left { display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .summary .right { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; justify-content: flex-end; margin-left: auto; }
  #viewbar { display: inline-flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; }
  .vgroup, .vsort { display: inline-flex; align-items: center; }
  .seglabel { font-family: var(--cond); font-weight: 600; font-size: 15px; color: var(--muted); margin-right: 6px; }
  .seg { display: inline-flex; background: var(--surface); border: 1px solid var(--line); border-radius: 999px; padding: 2px; }
  .seg button { border: 0; background: none; border-radius: 999px; padding: 4px 12px; font-size: 14px; cursor: pointer; color: var(--muted); }
  .seg button[aria-pressed="true"] { background: var(--ink); color: #fff; }
  .sortbtn { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 999px; padding: 5px 10px 5px 12px; font-size: 14px; font-weight: 500; cursor: pointer; white-space: nowrap; }
  .sortbtn:hover, .sortbtn[aria-expanded="true"] { border-color: var(--ink); }
  .sortbtn .car { display: inline-grid; color: var(--muted); } .sortbtn .car .ico { width: 12px; height: 12px; display: block; }
  .menu.sortmenu { width: 200px; }
  @media (max-width: 600px) { .summary .left { flex-basis: 100%; } .summary .right { margin-left: 0; justify-content: flex-start; } }
  /* Phones: controls are at least 40px tall, and the floating Back to top sits at the bottom middle, clear of the
     stats buttons along the right edge. */
  @media (max-width: 600px) {
    .seg button, .sortbtn, .summary .link, .btn.ghost, .fbtn, .setbtn { min-height: 40px; }
    .seg button { padding: 4px 14px; }
    .fab { right: auto; left: 50%; transform: translate(-50%, 8px); } .fab.show { transform: translate(-50%, 0); }
  }`;
  function injectStyles() {
    if (document.getElementById('view-styles')) return;
    const s = document.createElement('style'); s.id = 'view-styles'; s.textContent = STYLES; document.head.appendChild(s);
  }
  injectStyles();

  window.View = { tabs, group, sort, set, get: () => ({ ...V }), sortLabel, controls, bind, onChange: (f) => listeners.push(f), mountScroll, injectStyles, SORTS };
})();
