// Navigation shared by every widget page in this folder: the page header's two menus, and the popup they (and the
// checklist's 1/1 status menu) open in.
//
//   Nav.mount({ view, demo, inGrist })   once; view is 'checklist' or 'breakdown'. Fills <header id="sethead">.
//   Nav.openMenu / closeMenu / placeMenu / menuOpen   the popup, for other menus on the page
//   Nav.docId() / Nav.title()   this doc's id and the set's name, once mount()'s promise has resolved
//   Nav.access()   the visitor's access to the doc: 'owners', 'editors', 'viewers', or null when unknown
//
// The header: a view button (Checklist ▾ / Breakdown ▾) that switches between this doc's two pages, then the set's
// name, which opens the set menu. Switching sets keeps the view: from Breakdown you land on the other set's Breakdown.
//
// Where the links go:
//   This doc's pages: from its page list (the pages named "Checklist" and "Breakdown"), on Grist's address for the
//   doc, /<urlId>/<slug>/p/<page id> (e.g. /9Abbfx43q1qk/Checklist-Sandbox/p/12). Grist reads a bare /<id>/p/12 as a
//   slug of "p" and drops the page, so the slug matters.
//   Other sets: sets.json (two folders up, at the site root). Each set has `url` (its Checklist page) and may have
//   `breakdown` (its Breakdown page); without `breakdown`, a set opens on its Checklist. A set without `url` isn't
//   listed. Sets are grouped by year; up to three marked "featured" also appear in a
//   Featured section, which opens first. Links open in the same tab with Grist's panels hidden (style=singlePage).
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const ICON = {
    chev: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    check: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.4 6.3 4.9 8.7 9.7 3.5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    caret: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.6 6 7.6l3-3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    checklist: '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4h10M3 8h10M3 12h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    breakdown: '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 13.5h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M4.5 11V8M8 11V4.5M11.5 11V6.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
  };
  const VIEWS = [['checklist', 'Checklist'], ['breakdown', 'Breakdown']];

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
    if (nodes[0].className === 'scrim') dragClose(nodes[1], () => closeMenu(true));
    const box = nodes[nodes.length - 1];
    menuEl = { anchor, nodes, box, align, under };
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
  function onMenuScroll(e) { if (menuEl && !(e && e.target && e.target.nodeType === 1 && menuEl.box.contains(e.target))) closeMenu(); }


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

  // ---------- sets and views ----------
  const FEATURED_MAX = 3;
  // Sets are listed by their `order` number: lowest first in each year, highest first in Featured (which also keeps the
  // three highest). Sets without a number always come after numbered ones, in file order.
  const byOrder = (list, desc = false) => list.map((x, i) => [x, i]).sort(([a, i], [b, j]) => {
    const na = Number.isFinite(a.order), nb = Number.isFinite(b.order);
    if (na !== nb) return na ? -1 : 1;
    return (na ? (desc ? b.order - a.order : a.order - b.order) : 0) || i - j;
  }).map(([x]) => x);
  const N = { view: 'checklist', sections: [], all: [], current: null, docName: '', viewUrls: {} };

  async function mount({ view, demo, inGrist }) {
    N.view = view === 'breakdown' ? 'breakdown' : 'checklist';
    injectStyles();
    let data = null, docId = '', docName = '', origin = '', pages = [], urlId = '';
    try {
      if (demo) data = window.DEMO_SETS || null;
      else { const r = await fetch(new URL('../../sets.json', location.href)); if (r.ok) data = await r.json(); }
    } catch (e) {}
    if (demo) { N.access = window.DEMO_ACCESS || null; docId = window.DEMO_DOC_ID || ''; docName = window.DEMO_DOC_NAME || ''; origin = 'https://docs.getgrist.com'; pages = window.DEMO_PAGES || []; urlId = window.DEMO_URL_ID || ''; }
    else if (inGrist) {
      // getDocName() returns the doc's ID rather than its title, so the title comes from the REST API (GET /api/docs/:id)
      // using the widget's read-only access token. If that fails the title falls back to a generic one, never the ID.
      try {
        const t = await grist.docApi.getAccessToken({ readOnly: true });
        docId = (/\/docs\/([^/?#]+)/.exec(t.baseUrl || '') || [])[1] || '';
        origin = new URL(t.baseUrl).origin;
        const r = await fetch(`${t.baseUrl}?auth=${encodeURIComponent(t.token)}`);
        if (r.ok) { const j = await r.json(), n = String(j.name || '').trim(); if (n && n !== docId) docName = n; urlId = String(j.urlId || ''); }
      } catch (e) {}
      // The visitor's access to the doc (owners, editors or viewers), from the same lookup with a token that isn't
      // limited to reading, so it shows the visitor's own access. Pages hide editing from viewers; null if unknown.
      try {
        const t = await grist.docApi.getAccessToken({ readOnly: false });
        const r = await fetch(`${t.baseUrl}?auth=${encodeURIComponent(t.token)}`);
        if (r.ok) { const a = (await r.json()).access; if (['owners', 'editors', 'viewers'].includes(a)) N.access = a; }
      } catch (e) {}
      if (!docId) try { docId = await grist.docApi.getDocName(); } catch (e) {}
      // This doc's pages, to link Checklist and Breakdown by name (full access lets a widget read the page list).
      try {
        const v = await grist.docApi.fetchTable('_grist_Views'), p = await grist.docApi.fetchTable('_grist_Pages');
        const onPage = new Set(p.viewRef);
        pages = v.id.map((id, i) => ({ id, name: String(v.name[i] || '').trim() })).filter((x) => onPage.has(x.id));
      } catch (e) {}
    }
    const years = (data && Array.isArray(data.years) ? data.years : [])
      .map((y) => ({ key: 'y:' + y.year, title: String(y.year ?? ''), sets: byOrder((y.sets || []).filter((x) => x && x.name && x.url)) }))
      .filter((y) => y.title && y.sets.length);
    N.all = years.flatMap((y) => y.sets);
    const featured = byOrder(N.all.filter((x) => x.featured === true), true).slice(0, FEATURED_MAX);
    N.sections = (featured.length ? [{ key: 'featured', title: 'Featured', sets: featured }] : []).concat(years);
    N.current = N.all.find((x) => docId && x.doc === docId) || null;
    N.docName = docName; N.docId = docId;
    // This doc's two pages: found by name in its page list; else the current set's sets.json links.
    // The doc's address: a listed set's own link (exact), else Grist's urlId and a slug of the doc's name.
    const base = N.current && N.current.url ? N.current.url.replace(/\/p\/\d+.*$/, '')
      : origin && docId ? `${origin}/${urlId || docId}/${slugOf(docName) || 'doc'}` : '';
    const byName = (n) => pages.find((x) => x.name.toLowerCase() === n);
    N.viewUrls = {};
    for (const [k] of VIEWS) {
      const pg = byName(k);
      if (pg && base) N.viewUrls[k] = `${base}/p/${pg.id}?style=singlePage`;
      else if (N.current) N.viewUrls[k] = k === 'checklist' ? N.current.url : N.current.breakdown;
    }
    render();
  }
  // Grist's slug for a doc name: runs of anything but letters and digits become '-'.
  const slugOf = (name) => String(name || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  // Where a set opens from this page: the same view when the set has it, else its Checklist.
  const setUrl = (x) => (N.view === 'breakdown' && x.breakdown) || x.url;

  function render() {
    const head = $('#sethead'); if (!head) return;
    const cur = N.current;
    const title = cur ? cur.name : N.docName || (N.all.length ? 'Checklists' : '');
    const others = N.all.filter((x) => x !== cur).length;
    const sub = cur ? cur.sub || '' : '';
    head.hidden = false;
    // The set's subtitle, then its name (the set menu when there are other sets).
    head.innerHTML = `${sub ? `<div class="setsub">${esc(sub)}</div>` : ''}<div class="setblock">${title ? (others
        ? `<h1 class="seth1"><button class="setbtn" id="setbtn" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(title)}. Switch checklist">${esc(title)}<span class="car">${ICON.caret}</span></button></h1>`
        : `<h1 class="setbtn">${esc(title)}</h1>`) : ''}</div>`;
    if (title && others) $('#setbtn').onclick = (e) => openSetMenu(e.currentTarget);
    links();
  }
  // The header's tabs that open the other page (Breakdown and Break from the checklist; Checklist and 1/1s from the
  // Breakdown): each links to that page and saves which tab it opens on. A tab whose page this doc lacks stays hidden;
  // Break also needs the page's say-so (the owner, in a doc with player weights).
  const TAB_KEYS = { checklist: 'cl:tab', breakdown: 'cl:breakdownTab' };
  let linkOpts = { break: false };
  // Opens this doc's other page on one of its tabs, for a button that isn't one of the tabs.
  function go(page, tab) {
    const url = N.viewUrls[page]; if (!url) return false;
    try { localStorage.setItem(TAB_KEYS[page], JSON.stringify(tab)); } catch (e) {}
    const a = document.createElement('a'); a.href = url; a.target = '_top'; a.hidden = true; document.body.appendChild(a); a.click(); a.remove();
    return true;
  }
  function links(opts) {
    if (opts) linkOpts = { ...linkOpts, ...opts };
    for (const a of document.querySelectorAll('a.xtab[data-go]')) {
      const url = N.viewUrls[a.dataset.go];
      a.hidden = !url || (a.dataset.gotab === 'break' && !linkOpts.break);
      if (url) a.href = url;
      a.onclick = () => { try { localStorage.setItem(TAB_KEYS[a.dataset.go], JSON.stringify(a.dataset.gotab)); } catch (e) {} };
    }
  }

  // Each section is a header button and its sets. Featured starts open, years start closed; opening one section closes
  // the others, and clicking the open one closes it.
  function openSetMenu(btn) {
    const cur = N.current, start = N.sections[0] && N.sections[0].key === 'featured' ? 'featured' : '';
    const setText = (x) => `<span><b>${esc(x.name)}</b>${x.sub ? `<small>${esc(x.sub)}</small>` : ''}</span>`;
    const setLink = (x) => !x.url
      ? `<div class="mi si soon" role="menuitem" aria-disabled="true" tabindex="-1">${setText(x)}</div>`
      : `<a class="mi si" role="menuitem" href="${esc(setUrl(x))}" target="_top"${x === cur ? ' aria-current="page"' : ''}>${setText(x)}${x === cur ? `<span class="mic">${ICON.check}</span>` : ''}</a>`;
    const items = N.sections.map((g, i) => {
      const open = g.key === start, id = `msec-${i}`;
      return `<button class="mi msec" role="menuitem" data-sec="${esc(g.key)}" aria-expanded="${open}" aria-controls="${id}"><b>${esc(g.title)}<small>${g.sets.length} checklist${g.sets.length === 1 ? '' : 's'}</small></b><span class="chev" aria-hidden="true">${ICON.chev}</span></button>` +
        `<div class="msub" id="${id}" role="group" aria-label="${esc(g.title)}"${open ? '' : ' hidden'}>${g.sets.map(setLink).join('')}</div>`;
    }).join('');
    const box = openMenu(btn, { label: 'Checklists', items, align: 'left', cls: 'setmenu', under: btn.closest('.setblock') });
    if (!box) return;
    box.onclick = (e) => {
      const sec = e.target.closest('.msec');
      if (sec) {
        const opening = sec.getAttribute('aria-expanded') !== 'true';
        box.querySelectorAll('.msec').forEach((b) => { const on = opening && b === sec; b.setAttribute('aria-expanded', on); box.querySelector('#' + b.getAttribute('aria-controls')).hidden = !on; });
        placeMenu();
        return;
      }
      // Picking the current set just closes the menu.
      const a = e.target.closest('a.mi'); if (a && a.hasAttribute('aria-current')) { e.preventDefault(); closeMenu(true); }
    };
  }

  const STYLES = `
  .menu { position: fixed; z-index: 20; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 8px 24px rgba(20,33,46,.16); padding: 4px; width: 230px; max-height: calc(100vh - 16px); overflow-y: auto; }
  .scrim { position: fixed; inset: 0; background: rgba(20,33,46,.35); z-index: 19; }
  .sheet { position: fixed; left: 0; right: 0; bottom: 0; z-index: 20; background: var(--surface); border-radius: 16px 16px 0 0; padding: 8px 14px 18px; box-shadow: 0 -8px 24px rgba(20,33,46,.18); max-height: 85vh; overflow-y: auto; }
  .grab { width: 40px; height: 4px; border-radius: 2px; background: #C9C4BA; margin: 2px auto 10px; box-sizing: content-box; padding: 8px 40px; background-clip: content-box; touch-action: none; cursor: grab; }
  .sh { padding: 2px 4px 10px; } .sh strong { display: block; font-size: 16px; } .sh small { color: var(--muted); font-size: 13px; }
  .mi { width: 100%; box-sizing: border-box; border: 0; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; display: grid; grid-template-columns: 24px 1fr auto; gap: 10px; align-items: center; border-radius: 8px; padding: 7px 8px; font-size: 14px; text-decoration: none; }
  .sheet .mi { padding: 12px 10px; font-size: 16px; }
  .mi b { font-weight: 600; }
  .mi small { display: block; color: var(--muted); font-size: 12px; }
  .mi[aria-current="page"], .mi[aria-checked="true"] { background: var(--bg); }
  .mi:hover, .mi:focus-visible { background: var(--bg); outline: 2px solid var(--focus); outline-offset: -2px; }
  .mi.soon { cursor: default; color: var(--muted); } .mi.soon:hover { background: none; outline: 0; }
  .mic { display: grid; place-items: center; color: var(--ink); } .mic .ico { width: 14px; height: 14px; display: block; }
  .mic.vic { color: var(--ink); } .mic.vic .ico { width: 16px; height: 16px; }
  .mi.vi b { font-size: 15px; } .sheet .mi.vi b { font-size: 17px; }
  .menu.viewmenu { width: 220px; }
  /* The header: an olive band with the set's subtitle and name (the set menu), the Customize gear, and one row of tabs. */
  .band { background: var(--olive, #33301F); color: #fff; }
  .bandin { max-width: 1100px; margin: 0 auto; padding: 16px 12px 0; }
  .bandrow { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
  .sethead { min-width: 0; padding: 0; } .seth1 { margin: 0; font: inherit; }
  .navtabs .tgroup { display: flex; align-items: center; gap: inherit; }
  .setsub { font-size: 12px; font-weight: 600; letter-spacing: .14em; text-transform: uppercase; color: #BDB69A; }
  .setblock { min-width: 0; }
  .setbtn { display: inline-flex; align-items: center; gap: 8px; margin: 2px 0 0 -4px; border: 0; background: none; padding: 0 4px; border-radius: 6px; font-family: var(--cond); font-weight: 800; font-size: 40px; line-height: 1.05; text-transform: uppercase; color: #fff; text-align: left; }
  button.setbtn { cursor: pointer; } button.setbtn:hover { background: rgba(255, 255, 255, .08); }
  .setbtn .car { display: inline-grid; color: #A9A28A; } .setbtn .car .ico { width: 18px; height: 18px; display: block; }
  .navtabs { display: flex; align-items: center; gap: 28px; margin-top: 8px; font-family: var(--cond); font-weight: 700; font-size: 17px; letter-spacing: .08em; text-transform: uppercase; }
  .navtabs .tab { border: 0; background: none; color: #BDB69A; padding: 10px 0 12px; border-bottom: 3px solid transparent; font: inherit; letter-spacing: inherit; text-transform: inherit; cursor: pointer; text-decoration: none; white-space: nowrap; }
  .navtabs .tab:hover { color: #fff; }
  .navtabs .tab[aria-selected="true"] { color: #fff; border-bottom-color: var(--mustard, #E9B824); }
  .navtabs .tsep { width: 1px; height: 18px; background: #5A5644; }
  .navtabs .tsep:first-child, .navtabs .tsep:last-child { display: none; }
  @media (max-width: 600px) { .bandin { padding: 12px 16px 0; } .setbtn { font-size: 30px; } .navtabs { gap: 14px; font-size: 14px; letter-spacing: .06em; } }
  .menu.setmenu { width: 300px; }
  .mi.msec { grid-template-columns: 1fr auto; padding: 9px 10px; }
  .mi.msec b { font-family: var(--cond); font-weight: 700; font-size: 18px; }
  .mi.msec small { display: inline; margin-left: 8px; font-family: var(--body); font-weight: 400; font-size: 12.5px; color: var(--muted); }
  .mi.msec .chev { transition: transform .15s; display: block; } .mi.msec .chev .ico { width: 12px; height: 12px; display: block; } .mi.msec[aria-expanded="true"] .chev { transform: rotate(90deg); }
  .msub { margin: 0 0 4px 12px; padding-left: 6px; border-left: 2px solid var(--line); }
  .mi.si { grid-template-columns: 1fr auto; padding: 9px 10px; }
  .mi.si b { font-family: var(--cond); font-weight: 700; font-size: 18px; } .mi.si small { font-size: 12.5px; }
  .mi.soon b { font-weight: 600; }
`;
  function injectStyles() {
    if (document.getElementById('nav-styles')) return;
    const s = document.createElement('style'); s.id = 'nav-styles'; s.textContent = STYLES; document.head.appendChild(s);
  }

  // This doc's id and the set's name (sets.json's, else the doc's title), once mount() has finished.
  const docId = () => N.docId || '', title = () => (N.current && N.current.name) || N.docName || '', access = () => N.access || null;
  window.Nav = { dragClose, links, go, has: (page) => !!N.viewUrls[page], mount, openMenu, closeMenu, placeMenu, menuOpen: () => !!menuEl, injectStyles, docId, title, access };
})();
