// The Breakdown: a set's teams or players ranked, by value or by card type. A tab of the checklist widget (owner, Dec 22);
// the drawing is lib/ranks.js, which Break uses too.
//   Breakdown.mount({ data, state, changed, toast, clear })   once
//     data() → lib/setdata.js's D; state: { players: the pinned players, products: the product filter } (Sets), and q()
//   Breakdown.render(el) → { n, text } how many are shown ("3 of 16 teams")
//   Breakdown.products(row)   the product choice, the same on every tab: all products, or one (owner, Dec 22)
//   Breakdown.click(e)     a click in the list; Breakdown.close() closes an opened team, true if one was open
//   Breakdown.GROUPS, Breakdown.sorts()   what View offers here
(function () {
  const { $, esc, int, pct } = Page, GROUPS = ['team', 'player'];
  let host = null, open = new Set();
  const name = (p) => String(p.Product ?? '').trim(), by = () => View.group(GROUPS);
  // A card type the set has none of isn't offered (owner, Dec 18).
  const sorts = () => { const D = host.data(); return View.SORTS.map(([k]) => k).filter((k) => (k !== 'value' || D.hasValue) && (!(k in D.kinds) || D.kinds[k]) && (k !== 'pulled' || D.kinds.ones)); };
  const sort = () => View.sort(sorts());
  // The number each row shows and ranks by; sorted A–Z, the rows keep showing Value % (Cards without weights).
  const metric = () => sort() !== 'name' ? sort() : host.data().hasValue ? 'value' : 'cards';
  function rows(model, kind) {
    const list = SetStats.rankRows(model, kind, metric());
    return sort() === 'name' ? list.map((r) => ({ ...r, rank: '' })).sort((a, b) => a.name.localeCompare(b.name)) : Ranks.ranked(list);
  }
  // All products, or one; grouped by brand when names share a first word.
  function productRow(row) {
    const ps = host.data().products.filter(name), on = host.state.products, first = (p) => name(p).split(/\s+/)[0], brands = new Map();
    for (const p of ps) brands.set(first(p), (brands.get(first(p)) || 0) + 1);
    const byBrand = ps.length > 1 && ps.every((p) => brands.get(first(p)) > 1 && name(p).includes(' '));
    let last = null, h = `<button class="ppill" data-prodpick="" aria-pressed="${!on.size}">All products</button>`;
    for (const p of ps) {
      if (byBrand && first(p) !== last) { last = first(p); h += `<span class="pbrand">${esc(last)}</span>`; }
      h += `<button class="ppill" data-prodpick="${p.id}" aria-pressed="${on.has(String(p.id))}">${esc(byBrand ? name(p).slice(first(p).length + 1) : name(p))}</button>`;
    }
    row.hidden = ps.length < 2; row.classList.toggle('one', brands.size === 1); row.innerHTML = h;
    row.onclick = (e) => {
      const b = e.target.closest('[data-prodpick]'); if (!b) return;
      on.clear(); if (b.dataset.prodpick) on.add(b.dataset.prodpick);
      host.changed(); row.querySelector(`[data-prodpick="${b.dataset.prodpick}"]`)?.focus();
    };
  }
  function render(el) {
    const D = host.data(), model = SetData.model(D, host.state.products), kind = by(), m = metric(), label = View.SORTS.find(([k]) => k === m)[1];
    const h = { teams: rows(model, 'team'), players: rows(model, 'player'), home: GroupView.homeOf, q: host.state.q(), pins: host.state.players, open, what: 'teams',
      big: (r) => View.figure(m, r), side: (r) => m === 'value' ? '' : pct(r.share), fig: (r) => kind === 'player' || m === 'value' ? pct(r.share) : int(r.value), said: (r) => `${label} ${m === 'value' ? pct(r.share) : int(r.value)}`,
      color: (t) => D.baseColor.get(t) || D.baseTint.get(t) || '#D6D2C9', label: (n) => ({ name: n }), mark: (n) => Watch.marks(n), tag: () => '', player: Ranks.playerButton, link: (n) => GroupView.openButton(`team:${n}`, n), counts: true, select: null,
      sort: sort(), sorts: sorts(), kinds: D.kinds, rookies: D.rookies, spots: null };
    const n = Ranks[kind === 'player' ? 'players' : 'teams'](el, h), all = h[kind === 'player' ? 'players' : 'teams'].length, what = kind === 'player' ? 'players' : 'teams';
    return { n, text: n === all ? `${all} ${what}` : `${n} of ${all} ${what}` };
  }
  const focusOn = (n) => [...document.querySelectorAll(`[data-toggle="${CSS.escape(n)}"]`)].find((x) => x.offsetParent)?.focus({ preventScroll: true });
  function close() { const n = [...open][0]; if (!n) return false; open = new Set(); host.changed(); focusOn(n); return true; }
  function toggle(n) { open = open.has(n) ? new Set() : new Set([n]); host.changed(); focusOn(n); Ranks.reveal(); }
  function click(e) {
    const is = (s) => e.target.closest(s);
    if (is('[data-psort]')) { const k = is('[data-psort]').dataset.psort; View.set({ sortBy: k }); host.changed(); $(`#list [data-psort="${k}"]`)?.focus(); return; }
    // A badge says what it counts when tapped: phones have no hover title.
    if (is('.tbadge')) { host.toast(is('.tbadge').title); return; }
    const t = is('[data-toggle]');
    if (t && t.getAttribute('aria-disabled') !== 'true') { const n = t.dataset.toggle; toggle(n); return; }
    // The whole of a player's row or tile opens her page, and the whole of a team's card opens its players.
    const p = is('.prow2') || is('.tpanel .tp'), who = p && p.querySelector('.pgo'); if (who) { who.click(); return; }
    if (is('.tcard') && !is('.tcard.open')) { const c = is('.tcard').querySelector('.tmore'); if (open.size) open = new Set(); if (c.getAttribute('aria-disabled') !== 'true') toggle(is('.tcard').dataset.group); return; }
    // One team is open at a time and the rest fades; a click anywhere else in the list closes it.
    if (open.size && !is('.tcard.open, .tpanel')) close();
  }
  const STYLES = `
  .prodrow { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 4px 0 2px; }
  .ppill { height: 32px; padding: 0 12px; border-radius: 16px; border: 1px solid #D6D2C9; background: var(--surface); font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  /* A phone keeps them on one line, which scrolls when there are more; the brand shows only when there are several. */
  @media (max-width: 760px) { .prodrow { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; margin: 4px -10px 2px; padding: 0 10px; } .prodrow > * { flex: none; } .ppill { height: 40px; border-radius: 20px; } .prodrow.one .pbrand { display: none; } }
  .ppill[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
  .pbrand { margin-left: 10px; font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }`;
  function mount(h) { host = h; const s = document.createElement('style'); s.id = 'breakdown-styles'; s.textContent = STYLES; document.head.prepend(s); }
  window.Breakdown = { products: productRow, mount, render, click, close, reset: () => { open = new Set(); }, GROUPS, sorts };
})();
