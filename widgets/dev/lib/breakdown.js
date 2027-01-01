// The Breakdown: a set's teams or players ranked, by value or by card type. A tab of the checklist widget (owner, Dec 22),
// labeled Rankings since v18 so it isn't confused with Break (#163). The code and the visitor's saved tab keep the old name;
// the drawing is shared/ranks.js, which Break uses too.
//   Breakdown.mount({ data, state, changed, toast, clear })   once
//     data() → shared/setdata.js's D; state: { players: the pinned players, products: the product filter } (Sets), and q()
//   Breakdown.render(el) → { n, text } how many are shown ("3 of 16 teams")
//   Breakdown.products(row, btn)   the product choice, the same on every tab: all products, or one (owner, Dec 22). On
//     Rankings it's a row of buttons above the search; on a phone one button beside View, which opens them as a sheet
//   Breakdown.productSection(count)   the same choice as the first section of the Checklist's and 1/1s' filters: radio
//     buttons, '' with fewer than two products. count(product or null) → the number beside each
//   Breakdown.productPick(e, box)   a click or an arrow key in that section, drawn in box; true if it was one
//   Breakdown.product()   the chosen product's name, '' for all
//   Breakdown.click(e)     a click in the list; Breakdown.close() closes an opened team, true if one was open
//   Breakdown.GROUPS, Breakdown.sorts()   what View offers here
(function () {
  const { $, esc, int, pct } = Page, GROUPS = ['team', 'player'];
  let host = null, open = new Set();
  const name = (p) => String(p.Product ?? '').trim(), by = () => View.group(GROUPS);
  // A card type the set has none of isn't offered (owner, Dec 18).
  const sorts = () => { const D = host.data(); return View.SORTS.map(([k]) => k).filter((k) => (k !== 'value' || D.hasValue) && (!(k in D.kinds) || D.kinds[k])); };
  const sort = () => View.sort(sorts());
  // The number each row shows and ranks by; sorted A–Z, the rows keep showing Value % (Cards without weights).
  const metric = () => sort() !== 'name' ? sort() : host.data().hasValue ? 'value' : 'cards';
  function rows(model, kind) {
    const list = SetStats.rankRows(model, kind, metric());
    return sort() === 'name' ? list.map((r) => ({ ...r, rank: '' })).sort((a, b) => a.name.localeCompare(b.name)) : Ranks.ranked(list);
  }
  // All products, or one, by their full names (owner, Dec 22).
  const named = () => host.data().products.filter(name), pick = (id) => { const on = host.state.products; on.clear(); if (id) on.add(id); host.changed(); };
  const product = () => { const p = named().find((x) => host.state.products.has(String(x.id))); return p ? name(p) : ''; };
  function productSection(count) {
    const ps = named(), on = host.state.products; if (ps.length < 2) return '';
    const radio = (id, label, chosen, n) => `<button class="ropt" role="radio" data-prodpick="${id}" aria-checked="${chosen}" tabindex="${chosen ? 0 : -1}"><span class="rbox" aria-hidden="true"></span><span class="rl">${esc(label)}</span><span class="rn">${int(n)}</span></button>`;
    return `<div class="rsec"><h2 class="rh" id="rh-product">Product</h2><div role="radiogroup" aria-labelledby="rh-product">${radio('', 'All products', !on.size, count(null))}${ps.map((p) => radio(p.id, name(p), on.has(String(p.id)), count(p))).join('')}</div></div>`;
  }
  function productPick(e, box) {
    let b = e.target.closest('[role="radio"][data-prodpick]'); if (!b) return false;
    if (e.type === 'keydown') {
      const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key]; if (!step || e.altKey || e.ctrlKey || e.metaKey) return false;
      const all = [...box.querySelectorAll('[role="radio"]')]; e.preventDefault(); b = all[(all.indexOf(b) + step + all.length) % all.length];
    }
    const id = b.dataset.prodpick; pick(id); box.querySelector(`[role="radio"][data-prodpick="${id}"]`)?.focus(); return true;
  }
  function productRow(row, btn) {
    const ps = named(), on = host.state.products, pill = (id, label, chosen) => `<button class="ppill" data-prodpick="${id}" aria-pressed="${chosen}">${esc(label)}</button>`;
    row.hidden = ps.length < 2; row.innerHTML = pill('', 'All products', !on.size) + ps.map((p) => pill(p.id, name(p), on.has(String(p.id)))).join('');
    row.onclick = (e) => { const b = e.target.closest('[data-prodpick]'); if (!b) return; const id = b.dataset.prodpick; pick(id); row.querySelector(`[data-prodpick="${id}"]`)?.focus(); };
    const now = ps.find((p) => on.has(String(p.id)));
    btn.hidden = ps.length < 2; btn.innerHTML = `<span>${esc(now ? name(now) : 'All products')}</span>${Page.icons.caret}`; btn.setAttribute('aria-label', `Product: ${now ? name(now) : 'All products'}`);
    btn.onclick = () => {
      const item = (id, label, chosen) => `<button class="mi" role="menuitemradio" aria-checked="${chosen}" data-prodpick="${id}"><span class="mic"></span><span><b>${esc(label)}</b></span><span class="mic">${chosen ? Page.icons.check : ''}</span></button>`;
      const box = Nav.openMenu(btn, { label: 'Product', cls: 'prodmenu', align: 'left', sheetHead: '<div class="sh"><strong>Product</strong></div>', items: item('', 'All products', !on.size) + ps.map((p) => item(p.id, name(p), on.has(String(p.id)))).join('') });
      if (box) box.onclick = (e) => { const b = e.target.closest('[data-prodpick]'); if (!b) return; Nav.closeMenu(); pick(b.dataset.prodpick); btn.focus({ preventScroll: true }); };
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
    // The whole of a player's row opens her page, and the whole of a team's card opens its players.
    const p = is('.prow2'), who = p && p.querySelector('.pgo'); if (who) { who.click(); return; }
    if (is('.tcard') && !is('.tcard.open')) { const c = is('.tcard').querySelector('.tmore'); if (open.size) open = new Set(); if (c.getAttribute('aria-disabled') !== 'true') toggle(is('.tcard').dataset.group); return; }
    // One team is open at a time and the rest fades; a click anywhere else in the list closes it.
    if (open.size && !is('.tcard.open, .tpanel')) close();
  }
  const STYLES = `
  .prodrow { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 0 0 8px; }
  .ppill { height: 32px; padding: 0 12px; border-radius: 16px; border: 1px solid #D6D2C9; background: var(--surface); font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  @media (max-width: 760px) { .prodrow { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; margin: 0 -10px 8px; padding: 0 10px; } .prodrow > * { flex: none; } .ppill { height: 44px; border-radius: 22px; } }
  /* On a phone the choice is a button beside View. */
  @media (max-width: 600px) { .prodrow { display: none; } } #prodbtn .ico { width: 12px; height: 12px; flex: none; } #prodbtn span { overflow: hidden; text-overflow: ellipsis; }
  .ppill[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }`;
  function mount(h) { host = h; const s = document.createElement('style'); s.id = 'breakdown-styles'; s.textContent = STYLES; document.head.prepend(s); }
  window.Breakdown = { products: productRow, productSection, productPick, product, mount, render, click, close, reset: () => { open = new Set(); }, GROUPS, sorts };
})();
