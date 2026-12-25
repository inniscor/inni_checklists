// The navigation shared by the checklists and Break: the header, its row of tabs, the menu of checklists, and the menus and
// sheets that open over a page. It has versions of its own, so it can change without releasing the pages (README, "Navigation").
//
// Pages load one file:
//   nav/latest/nav.js   numbered pages that aren't live
//   nav/v3/nav.js       one version: the live pages, each the one versions.json gives it
//   nav/dev/nav.js      work in progress: the Sandbox and Break's dev page
//
// THE RULE: released pages can't be changed, and they're given new versions. So nothing below may be removed, renamed or
// made to mean something else; a version only adds. tests/nav_test.py holds what pages rely on.
//
// The page tells it what to show, and it does the drawing:
//   Nav.mount(el, { tools, fitted })   once: makes el, an empty <header>, the page's header
//     tools: buttons at the right, [{ id, label, icon: 'gear', controls }]; controls is the id of the dialog it opens
//     fitted(tight): called when the row of tabs runs out of room, or has it again, but not for the first header drawn
//   Nav.header(state)   draws the header, as often as needed: only what changed is redrawn, and the focus stays. A part
//                       that's left out isn't shown.
//     title, sub        the name, and a small line above it
//     badge             a word after the title ("Dev")
//     menu              { id, says, open } makes the title a button. says: what it does, for screen readers ("Switch break");
//                       open(button): opens the menu, with Nav.menu
//     tabs              [{ id, label, selected, pick }]; panel: the id of what they show
//     links             [{ label, href }] after the tabs, while they fit; when they don't, Nav.tight() is true and the
//                       page should offer them somewhere else
//     lists             true: "All checklists", which opens the sets by year (needs Nav.sets)
//     action            { id, label, pick, short } a button at the end of the row; short: only its + on phones
//   Nav.tight()         whether the links are left out for lack of room
//
//   Nav.menu(button, { label, groups, cls, align, under })   a menu under a button; a bottom sheet on phones
//     groups: [{ items, heading, line, fold, note, open, key }]   heading: a small title. line: a line above.
//       fold: a title that opens and closes the group, with its note beside it; one is open at a time
//     items: [{ label, note, current, href, pick, more, icon, key }]   current: marked as the one shown (true or false: the
//       items are a choice of one). href or pick(): what it does. more: it leads to a page, with its note beside it.
//       icon: 'plus', or '' to line up with one that has it. key: a name for it in the page (data-key)
//   Nav.sets(data) / Nav.loadSets()   the checklists: from sets.json's contents, or by reading the site's own
//     Both give { years: [{ title, sets }], featured, all }, in the order they're listed
//   Nav.setGroups({ featured, current })   the groups for Nav.menu that list the sets. featured: with a Featured group
//     first. current: the doc id of the set shown
//
//   Nav.openMenu / closeMenu / placeMenu / menuOpen / dragClose / injectStyles   the menus and sheets by themselves, which
//     the pages' shared files use
//
// The page has the colors and fonts, as shared/page.js sets them: --surface --bg --ink --muted --line --focus --olive
// --mustard --cond --body. Links open in the whole window (target="_top"), because the checklists sit in Grist's page.
(function () {
  // The site's address, from where this file is: nav/<version>/nav.js.
  const ROOT = document.currentScript ? new URL('../../', document.currentScript.src).href : new URL('../../', location.href).href;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const line = (d, w) => `<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const ICON = {
    chev: line('M4.5 2.5 8 6l-3.5 3.5', 1.8), check: line('M2.4 6.3 4.9 8.7 9.7 3.5', 1.9), caret: line('M3 4.6 6 7.6l3-3', 1.7), plus: line('M6 2v8M2 6h8', 1.8),
    gear: '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M18.55 9.53 L21.31 10.11 L21.31 13.89 L18.55 14.47 L18.38 14.89 L19.92 17.25 L17.25 19.92 L14.89 18.38 L14.47 18.55 L13.89 21.31 L10.11 21.31 L9.53 18.55 L9.11 18.38 L6.75 19.92 L4.08 17.25 L5.62 14.89 L5.45 14.47 L2.69 13.89 L2.69 10.11 L5.45 9.53 L5.62 9.11 L4.08 6.75 L6.75 4.08 L9.11 5.62 L9.53 5.45 L10.11 2.69 L13.89 2.69 L14.47 5.45 L14.89 5.62 L17.25 4.08 L19.92 6.75 L18.38 9.11 Z"/><circle cx="12" cy="12" r="3"/></svg>',
  };

  // ---------- popup ----------
  // A dropdown under its button on wider screens, a bottom sheet on phones (tapping a choice applies it). Items are .mi
  // elements; arrow keys move between them, Escape closes.
  let menuEl = null;
  function closeMenu(refocus) {
    if (!menuEl) return;
    const { anchor, nodes } = menuEl; menuEl = null;
    nodes.forEach((n) => n.remove());
    document.removeEventListener('keydown', onMenuKey, true);
    document.removeEventListener('pointerdown', onMenuOutside, true);
    window.removeEventListener('scroll', onMenuScroll, true);
    window.removeEventListener('resize', onMenuScroll);
    if (anchor.isConnected) { anchor.setAttribute('aria-expanded', 'false'); if (refocus) anchor.focus(); }
  }
  // Opens a menu for `anchor` (or closes it if it's already open). `align`: 'right' (under the anchor's right edge) or
  // 'left'. `under`: the element the dropdown sits below (default: the anchor). Returns the menu box, or null.
  function openMenu(anchor, { label, items, sheetHead = '', align = 'right', cls = '', under = null }) {
    injectStyles();
    const reopen = menuEl && menuEl.anchor === anchor;
    closeMenu();
    if (reopen) return null;
    const nodes = [];
    if (matchMedia('(max-width: 600px)').matches) {
      const scrim = document.createElement('div'); scrim.className = 'scrim'; scrim.onclick = () => closeMenu(true);
      const sheet = document.createElement('div'); sheet.className = `sheet ${cls}`; sheet.setAttribute('role', 'menu'); sheet.setAttribute('aria-label', label);
      sheet.innerHTML = `<div class="grab"></div>${sheetHead}${items}`;
      nodes.push(scrim, sheet);
    } else {
      const m = document.createElement('div'); m.className = `menu ${cls}`; m.setAttribute('role', 'menu'); m.setAttribute('aria-label', label); m.innerHTML = items;
      nodes.push(m);
    }
    nodes.forEach((n) => (document.querySelector('main') || document.body).appendChild(n));
    const phone = nodes[0].className === 'scrim';
    if (phone) { dragClose(nodes[1], () => closeMenu(true)); holdPage(nodes); }
    const box = nodes[nodes.length - 1];
    menuEl = { anchor, nodes, box, align, under, phone };
    placeMenu();
    anchor.setAttribute('aria-expanded', 'true');
    document.addEventListener('keydown', onMenuKey, true);
    document.addEventListener('pointerdown', onMenuOutside, true);
    window.addEventListener('scroll', onMenuScroll, true);
    window.addEventListener('resize', onMenuScroll);
    (visibleItems(box).find((n) => n.matches('[aria-checked="true"], [aria-current="page"]')) || visibleItems(box)[0]).focus();
    return box;
  }
  const visibleItems = (box) => [...box.querySelectorAll('.mi')].filter((n) => n.offsetParent !== null);
  // Puts the dropdown under its button (or above, if there's no room below). Called again when its contents change size.
  function placeMenu() {
    if (!menuEl || !menuEl.box.classList.contains('menu')) return;
    const { anchor, box, align, under } = menuEl, r = anchor.getBoundingClientRect(), u = (under || anchor).getBoundingClientRect();
    const h = box.offsetHeight, w = box.offsetWidth;
    const below = u.bottom + 6 + h <= window.innerHeight || r.top - 6 - h < 0;
    box.style.top = Math.max(8, below ? u.bottom + 6 : r.top - 6 - h) + 'px';
    box.style.left = Math.max(8, Math.min(align === 'left' ? r.left : r.right - w, window.innerWidth - w - 8)) + 'px';
  }
  function onMenuKey(e) {
    if (!menuEl) return;
    const items = visibleItems(menuEl.box), i = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeMenu(true); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus(); }
    else if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); items[e.key === 'Home' ? 0 : items.length - 1].focus(); }
    else if (e.key === 'Tab') closeMenu();
  }
  // A tap outside closes the menu; a tap on its own button is left to that button's click handler (which closes it).
  // On phones the scrim catches the tap (and closes the sheet on click) so it doesn't fall through to the row beneath.
  function onMenuOutside(e) { if (menuEl && !menuEl.box.contains(e.target) && !menuEl.anchor.contains(e.target) && !e.target.closest('.scrim')) closeMenu(); }
  // A dropdown closes when the page moves under it. A sheet covers the page, so it stays: on phones, scrolling also hides
  // the browser's address bar, which counts as a resize. It closes only when the screen is no longer a phone's.
  function onMenuScroll(e) { if (menuEl && menuEl.phone && (!e || e.type !== 'resize' || matchMedia('(max-width: 600px)').matches)) return; if (menuEl && !(e && e.target && e.target.nodeType === 1 && menuEl.box.contains(e.target))) closeMenu(); }

  // The page behind a sheet keeps still: a swipe on the scrim, or on a sheet that fits the screen, would scroll it. A longer
  // sheet scrolls by itself, and stops at its ends (overscroll-behavior).
  function holdPage([scrim, sheet]) {
    const hold = (e) => { if (e.cancelable && !(sheet.contains(e.target) && sheet.scrollHeight > sheet.clientHeight)) e.preventDefault(); };
    for (const n of [scrim, sheet]) n.addEventListener('touchmove', hold, { passive: false });
  }

  // ---------- drag to close (phones) ----------
  // A bottom sheet with a grab handle closes when it's dragged down past a short distance or flicked; otherwise it
  // springs back. handles: where a drag may start (the handle and the sheet's title row), inside el.
  function dragClose(el, close, handles = '.grab, .dgrab, .sh, .fsh, .dhead') {
    if (!el || el.dataset.drag) return; el.dataset.drag = '1';
    let y0 = 0, t0 = 0, dy = 0, on = false;
    el.addEventListener('pointerdown', (e) => {
      if (!matchMedia('(max-width: 820px)').matches || !e.target.closest(handles) || e.target.closest('button:not(.grab), input, a')) return;
      on = true; y0 = e.clientY; t0 = e.timeStamp; dy = 0; el.style.transition = 'none'; el.setPointerCapture(e.pointerId);
    });
    el.addEventListener('pointermove', (e) => { if (!on) return; dy = Math.max(0, e.clientY - y0); el.style.transform = `translateY(${dy}px)`; });
    const end = (e) => {
      if (!on) return; on = false;
      const fast = dy > 30 && dy / Math.max(1, e.timeStamp - t0) > 0.5;
      el.style.transition = 'transform .18s ease-out';
      if (dy > 90 || fast) { el.style.transform = 'translateY(100%)'; setTimeout(() => { el.style.transform = ''; el.style.transition = ''; close(); }, 170); }
      else { el.style.transform = ''; setTimeout(() => { el.style.transition = ''; }, 200); }
    };
    el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end);
  }

  // ---------- a menu from what's in it ----------
  function menu(button, { label, groups, cls = '', align = 'left', under = null }) {
    const picks = [], phone = matchMedia('(max-width: 600px)').matches;
    const item = (x) => {
      const n = `${picks.push(x) - 1}"${x.key ? ` data-key="${esc(x.key)}` : ''}`, small = x.note ? `<small>${esc(x.note)}</small>` : '', name = `<b>${esc(x.label)}</b>`;
      const look = x.more ? ['msec', `<b>${esc(x.label)}${small}</b><span class="chev" aria-hidden="true">${ICON.chev}</span>`]
        : x.icon != null ? ['mact', `${ICON[x.icon] || '<i></i>'}<span>${esc(x.label)}</span>`]
        : ['si', `<span>${name}${small}</span>${x.current ? `<span class="mic">${ICON.check}</span>` : ''}`];
      const role = x.current == null || x.href ? 'role="menuitem"' : `role="menuitemradio" aria-checked="${!!x.current}"`;
      return x.href ? `<a class="mi ${look[0]}" ${role} data-n="${n}" href="${esc(x.href)}" target="_top"${x.current ? ' aria-current="page"' : ''}>${look[1]}</a>`
        : `<button class="mi ${look[0]}" ${role} data-n="${n}">${look[1]}</button>`;
    };
    const items = groups.map((g, i) => {
      const inner = g.items.map(item).join(''), id = `msec-${i}`;
      if (g.fold) return `<button class="mi msec" role="menuitem" data-sec="${esc(g.key ?? i)}" aria-expanded="${!!g.open}" aria-controls="${id}"><b>${esc(g.fold)}${g.note ? `<small>${esc(g.note)}</small>` : ''}</b><span class="chev" aria-hidden="true">${ICON.chev}</span></button>`
        + `<div class="msub" id="${id}" role="group" aria-label="${esc(g.fold)}"${g.open ? '' : ' hidden'}>${inner}</div>`;
      const body = g.heading ? `<div role="group" aria-labelledby="mhd-${i}"><div class="mhd" id="mhd-${i}">${esc(g.heading)}</div>${inner}</div>` : inner;
      return g.line ? `<div class="mpart" role="none">${body}</div>` : body;
    }).join('');
    const box = openMenu(button, { label, items, align, cls: `navmenu ${cls}`, under: under || button.closest('.setblock') });
    if (!box) return null;
    box.addEventListener('click', (e) => {
      const b = e.target.closest('.mi'); if (!b) return;
      if (b.dataset.sec != null) {
        const opening = b.getAttribute('aria-expanded') !== 'true';
        for (const s of box.querySelectorAll('[data-sec]')) { const on = opening && s === b; s.setAttribute('aria-expanded', on); box.querySelector('#' + s.getAttribute('aria-controls')).hidden = !on; }
        if (!phone) placeMenu();
        return;
      }
      const x = picks[Number(b.dataset.n)];
      // Picking the page that's shown just closes the menu.
      if (x.href) { if (x.current) { e.preventDefault(); closeMenu(true); } return; }
      closeMenu(true);
      if (x.pick) x.pick();
    });
    return box;
  }

  // ---------- the checklists ----------
  const FEATURED_MAX = 3;
  // Sets are listed by their `order` number: lowest first in each year, highest first in Featured (which also keeps the
  // three highest). Sets without a number always come after numbered ones, in file order.
  const byOrder = (list, desc = false) => list.map((x, i) => [x, i]).sort(([a, i], [b, j]) => {
    const na = Number.isFinite(a.order), nb = Number.isFinite(b.order);
    if (na !== nb) return na ? -1 : 1;
    return (na ? (desc ? b.order - a.order : a.order - b.order) : 0) || i - j;
  }).map(([x]) => x);
  let known = { years: [], featured: [], all: [] };
  function sets(data) {
    const years = (data && Array.isArray(data.years) ? data.years : [])
      .map((y) => ({ title: String(y.year ?? ''), sets: byOrder((y.sets || []).filter((x) => x && x.name && x.url)) })).filter((y) => y.title && y.sets.length);
    const all = years.flatMap((y) => y.sets);
    known = { years, all, featured: byOrder(all.filter((x) => x.featured === true), true).slice(0, FEATURED_MAX) };
    if (drawn) header(drawn);
    return known;
  }
  async function loadSets() {
    let data = null;
    try { const r = await fetch(new URL('sets.json', ROOT)); if (r.ok) data = await r.json(); } catch (e) {}
    return sets(data);
  }
  function setGroups({ featured = false, current = null } = {}) {
    const group = (key, title, list, open) => ({ key, fold: title, note: plural(list.length, 'checklist'), open, items: list.map((x) => ({ label: x.name, note: x.sub, href: x.url, current: !!current && x.doc === current })) });
    return [...(featured && known.featured.length ? [group('featured', 'Featured', known.featured, true)] : []), ...known.years.map((y, i) => group('y:' + y.title, y.title, y.sets, !featured && !i))];
  }

  // ---------- the header ----------
  let el = null, opts = {}, drawn = null, titled = '', linked = '', narrow = null;
  const part = (q) => el.querySelector(q);
  function mount(header, o = {}) {
    injectStyles(); el = header; opts = o;
    el.classList.add('band');
    el.innerHTML = `<div class="bandin"><div class="bandrow"><div class="sethead" id="sethead"></div>${(o.tools || []).map((t) => `<button class="custbtn" id="${esc(t.id)}" aria-haspopup="dialog" aria-expanded="false" aria-controls="${esc(t.controls)}" aria-label="${esc(t.label)}" title="${esc(t.label)}">${ICON[t.icon] || ''}</button>`).join('')}</div>
      <div class="tabs navtabs" hidden><div class="tgroup" role="tablist" aria-label="Views"></div><span class="tsep" aria-hidden="true"></span><nav class="tgroup" aria-label="Checklists"><span class="nlinks"></span><button class="tab" id="tab-lists" aria-haspopup="menu" aria-expanded="false"><span class="lg">All checklists</span><span class="sm">Checklists</span>${ICON.caret}</button></nav><button class="nact">${ICON.plus}<span></span></button></div></div>`;
    part('#tab-lists').onclick = (e) => menu(e.currentTarget, { label: 'Checklists', cls: 'setmenu', groups: setGroups() });
    part('.nact').onclick = () => drawn.action.pick();
    part('[role="tablist"]').addEventListener('keydown', arrows);
    window.addEventListener('resize', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  }
  function header(s) {
    if (!el) return;
    drawn = s;
    title(s); tabs(s);
    const links = (s.links || []).map((x) => `<a class="tab" href="${esc(x.href)}" target="_top">${esc(x.label)}</a>`).join('');
    if (links !== linked) { linked = links; part('.nlinks').innerHTML = links; }
    const lists = !!s.lists && known.years.length > 0, act = part('.nact');
    part('#tab-lists').hidden = !lists;
    act.hidden = !s.action;
    if (s.action) { act.id = s.action.id; act.querySelector('span').textContent = s.action.label; act.classList.toggle('short', !!s.action.short); }
    const row = part('.navtabs'), more = lists || !!links;
    part('.tsep').hidden = part('nav').hidden = !more;
    row.classList.toggle('more', more || !!s.action);
    row.hidden = !(more || s.action || (s.tabs || []).length);
    fit();
  }
  function title(s) {
    const cls = `setbtn${String(s.title || '').length > 28 ? ' long' : ''}`, m = s.menu;
    const html = `${s.sub ? `<div class="setsub">${esc(s.sub)}</div>` : ''}<div class="setblock">${!s.title ? '' : m
      ? `<h1 class="seth1"><button class="${cls}" id="${esc(m.id)}" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(s.title)}. ${esc(m.says)}"><span>${esc(s.title)}</span><span class="car">${ICON.caret}</span></button></h1>`
      : `<h1 class="${cls}">${esc(s.title)}</h1>`}${s.badge ? `<span class="devtag">${esc(s.badge)}</span>` : ''}</div>`;
    if (html === titled) return;
    const box = part('#sethead'), had = box.contains(document.activeElement);
    titled = html; box.innerHTML = html;
    const b = box.querySelector('button'); if (!b) return;
    b.onclick = () => drawn.menu.open(b);
    if (had) b.focus({ preventScroll: true });
  }
  // One tab takes the keyboard, the selected one; the arrow keys, Home and End go between them.
  function tabs(s) {
    const list = part('[role="tablist"]'), want = s.tabs || [], panel = s.panel && document.getElementById(s.panel);
    for (const t of [...list.children]) if (!want.some((x) => x.id === t.id)) t.remove();
    want.forEach((x, i) => {
      let t = [...list.children].find((y) => y.id === x.id);
      if (!t) { t = document.createElement('button'); t.className = 'tab'; t.id = x.id; t.setAttribute('role', 'tab'); }
      if (list.children[i] !== t) list.insertBefore(t, list.children[i] || null);
      if (t.textContent !== x.label) t.textContent = x.label;
      t.onclick = () => x.pick && x.pick();
      t.setAttribute('aria-selected', !!x.selected);
      if (s.panel) t.setAttribute('aria-controls', s.panel);
      t.tabIndex = x.selected || (!i && !want.some((y) => y.selected)) ? 0 : -1;
    });
    // The browser's Back changes the tab without a click: the focus goes along, rather than staying on the one that was left.
    const now = list.querySelector('[aria-selected="true"]'), had = document.activeElement;
    if (now && had !== now && list.contains(had)) now.focus({ preventScroll: true });
    if (panel) {
      const on = want.find((x) => x.selected);
      panel.setAttribute('role', 'tabpanel');
      on ? panel.setAttribute('aria-labelledby', on.id) : panel.removeAttribute('aria-labelledby');
    }
  }
  function arrows(e) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    const all = [...part('[role="tablist"]').children], i = all.indexOf(document.activeElement), n = all.length; if (i < 0) return;
    e.preventDefault();
    const to = all[e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + n) % n];
    to.click(); (document.getElementById(to.id) || to).focus();
  }
  function fit() {
    if (!drawn) return;
    const row = part('.navtabs'), was = narrow;
    row.classList.remove('tight');
    narrow = matchMedia('(max-width: 600px)').matches || (!row.hidden && row.scrollWidth > row.clientWidth + 1);
    row.classList.toggle('tight', narrow);
    if (was !== null && was !== narrow && opts.fitted) opts.fitted(narrow);
  }

  const STYLES = `
  .menu { position: fixed; z-index: 20; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 8px 24px rgba(20,33,46,.16); padding: 4px; width: 230px; max-height: calc(100vh - 16px); overflow-y: auto; }
  .scrim { position: fixed; inset: 0; background: rgba(20,33,46,.35); z-index: 19; }
  .sheet { position: fixed; left: 0; right: 0; bottom: 0; z-index: 20; background: var(--surface); border-radius: 16px 16px 0 0; padding: 8px 14px 18px; box-shadow: 0 -8px 24px rgba(20,33,46,.18); max-height: 85vh; overflow-y: auto; overscroll-behavior: contain; }
  .grab { width: 40px; height: 4px; border-radius: 2px; background: #C9C4BA; margin: 2px auto 10px; box-sizing: content-box; padding: 8px 40px; background-clip: content-box; touch-action: none; cursor: grab; }
  .sh { padding: 2px 4px 10px; } .sh strong { display: block; font-size: 16px; } .sh small { color: var(--muted); font-size: 13px; }
  .mi { width: 100%; box-sizing: border-box; border: 0; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; display: grid; grid-template-columns: 24px 1fr auto; gap: 10px; align-items: center; border-radius: 8px; padding: 7px 8px; font-size: 14px; text-decoration: none; }
  .sheet .mi { padding: 12px 10px; font-size: 16px; }
  .mi b { font-weight: 600; }
  .mi small { display: block; color: var(--muted); font-size: 12px; }
  .mi[aria-current="page"], .mi[aria-checked="true"] { background: var(--bg); }
  .mi:focus-visible { background: var(--bg); outline: 2px solid var(--focus); outline-offset: -2px; }
  .mic { display: grid; place-items: center; color: var(--ink); } .mic .ico { width: 14px; height: 14px; display: block; }
  /* The header: an olive band with the set's subtitle and name (the set menu), the Customize gear, and one row of tabs. */
  .band { background: var(--olive, #33301F); color: #fff; }
  .bandin { max-width: 1100px; margin: 0 auto; padding: 16px 12px 0; }
  .bandrow { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
  .sethead { min-width: 0; padding: 0; } .seth1 { margin: 0; font: inherit; }
  .navtabs .tgroup { display: flex; align-items: center; gap: inherit; }
  .setsub { font-size: 12px; font-weight: 600; letter-spacing: .14em; text-transform: uppercase; color: #BDB69A; }
  .setblock { min-width: 0; }
  .setbtn { display: inline-flex; align-items: center; gap: 8px; margin: 2px 0 0 -4px; border: 0; background: none; padding: 0 4px; border-radius: 6px; font-family: var(--cond); font-weight: 800; font-size: 40px; line-height: 1.05; text-transform: uppercase; color: #fff; text-align: left; }
  button.setbtn { cursor: pointer; }
  .setbtn .car { display: inline-grid; color: #A9A28A; } .setbtn .car .ico { width: 18px; height: 18px; display: block; }
  .navtabs { display: flex; align-items: center; gap: 28px; margin-top: 8px; font-family: var(--cond); font-weight: 700; font-size: 17px; letter-spacing: .08em; text-transform: uppercase; }
  .navtabs .tab { border: 0; background: none; color: #BDB69A; padding: 10px 0 12px; border-bottom: 3px solid transparent; font: inherit; letter-spacing: inherit; text-transform: inherit; cursor: pointer; text-decoration: none; white-space: nowrap; }
  .navtabs .tab[aria-selected="true"] { color: #fff; border-bottom-color: var(--mustard, #E9B824); }
  .navtabs .tsep { width: 1px; height: 18px; background: #5A5644; }
  @media (max-width: 600px) { .bandin { padding: 12px 16px 0; } .setbtn { font-size: 30px; } .navtabs { gap: 14px; font-size: 14px; letter-spacing: .06em; } }
  .menu.navmenu { width: 300px; } .navmenu .mi b, .navmenu .mi small { overflow-wrap: anywhere; }
  .mi.msec { grid-template-columns: 1fr auto; padding: 9px 10px; }
  .mi.msec b { font-family: var(--cond); font-weight: 700; font-size: 18px; }
  .mi.msec small { display: inline; margin-left: 8px; font-family: var(--body); font-weight: 400; font-size: 12.5px; color: var(--muted); }
  .mi.msec .chev { transition: transform .15s; display: block; } .mi.msec .chev .ico { width: 12px; height: 12px; display: block; } .mi.msec[aria-expanded="true"] .chev { transform: rotate(90deg); }
  .msub { margin: 0 0 4px 12px; padding-left: 6px; border-left: 2px solid var(--line); }
  .mi.si { grid-template-columns: 1fr auto; padding: 9px 10px; }
  .mi.si b { font-family: var(--cond); font-weight: 700; font-size: 18px; } .mi.si small { font-size: 12.5px; }
  .mhd { padding: 8px 10px 2px; font-size: 12.5px; font-weight: 600; color: var(--muted); } .mpart { margin-top: 4px; padding-top: 4px; border-top: 1px solid var(--line); }
  .mi.mact { grid-template-columns: 13px 1fr; font-weight: 600; } .mact .ico { width: 13px; height: 13px; }
  .band :focus-visible { outline-color: var(--mustard, #E9B824); } .band [hidden] { display: none !important; }
  .band:has(.navtabs[hidden]) .bandin { padding-bottom: 14px; }
  .sethead .setblock { display: flex; flex-wrap: wrap; align-items: center; } .sethead h1 { min-width: 0; }
  .setbtn > span:first-child { min-width: 0; overflow-wrap: anywhere; } h1.setbtn { overflow-wrap: anywhere; } .setbtn.long { font-size: 28px; line-height: 1.1; }
  .devtag { display: inline-block; margin-left: 4px; padding: 3px 9px; border-radius: 5px; background: var(--orange, #B85A22); color: #fff; font: 700 15px var(--cond); letter-spacing: .06em; text-transform: uppercase; }
  .band .custbtn { flex: none; position: relative; width: 40px; height: 40px; margin: 0; padding: 0; display: grid; place-items: center; border: 1px solid #5A5644; background: transparent; color: #fff; border-radius: 6px; cursor: pointer; } .band .custbtn .ico { width: 20px; height: 20px; display: block; }
  .band .custbtn[aria-expanded="true"] { border-color: #BDB69A; background: rgba(255, 255, 255, .06); }
  /* A row with more than tabs: links, All checklists and a button. Links are left out when they don't fit (.tight). */
  .navtabs.more { white-space: nowrap; } .nlinks { display: contents; } .navtabs.more .tab { display: inline-flex; align-items: center; gap: 7px; } #tab-lists[aria-expanded="true"] { color: #fff; }
  .navtabs .sm, .navtabs.tight .lg, .navtabs.tight .nlinks { display: none; } .navtabs.tight .sm { display: inline; }
  .nact { flex: none; margin-left: auto; display: inline-flex; align-items: center; gap: 7px; height: 36px; padding: 0 13px; border: 1px solid #8D8872; border-radius: 6px; background: none; color: #fff; font: 600 14px var(--body); letter-spacing: 0; text-transform: none; cursor: pointer; }
  @media (max-width: 600px) {
    .band .custbtn { width: 44px; height: 44px; } .setbtn.long { font-size: 24px; } button.setbtn { min-height: 44px; } .navtabs.more .tab { min-height: 44px; padding: 8px 0 7px; } .nact { height: 44px; margin-bottom: 6px; }
    .nact.short { width: 44px; padding: 0; justify-content: center; } .nact.short span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  }
  /* Only where there's a mouse: a touch screen keeps :hover on what was tapped last, so a tab that was left still looked
     selected. */
  @media (hover: hover) {
    .mi:hover { background: var(--bg); outline: 2px solid var(--focus); outline-offset: -2px; } button.setbtn:hover { background: rgba(255, 255, 255, .08); }
    .navtabs .tab:hover { color: #fff; } .nact:hover { border-color: #fff; } .band .custbtn:hover { border-color: #BDB69A; background: rgba(255, 255, 255, .06); }
  }
  @media (max-width: 360px) { .navtabs.more { gap: 0 10px; flex-wrap: wrap; } .nact:not(.short) { padding: 0 9px; } }
`;
  function injectStyles() {
    if (document.getElementById('nav-styles')) return;
    const s = document.createElement('style'); s.id = 'nav-styles'; s.textContent = STYLES; document.head.appendChild(s);
  }

  window.Nav = { mount, header, tight: () => !!narrow, menu, sets, loadSets, setGroups, openMenu, closeMenu, placeMenu, menuOpen: () => !!menuEl, dragClose, injectStyles };
})();
