// The Customize drawer, shared by every widget page in this folder, and the grouping of cards by team. Each feature adds
// its own section to the drawer: Watchlists (shared/watchlists.js) and Break's own.
//
//   MyTeams.mount({ toast })   once, after the page's data has loaded
//   MyTeams.render(soft)       with the page's render; redraws the open drawer, unless the visitor is typing in it
//   MyTeams.addSection({ html, click, change })   html() → its markup ('' to hide it); click(e) and change(e) → true when
//     the event was its own. MyTeams.redraw() redraws the drawer.
//   Without a #custbtn in the header there's no Customize: the drawer then holds only a code, to import or to copy.
//   MyTeams.openImport(from)   opens it to import one; from: what gets the focus back, as selectors, the first one in view
//   MyTeams.assign(from, groups, byPlayer)   sets each card's teams, with some players claimed by named groups: a break's
//     custom spots (break/). With no groups, every card keeps the doc's teams.
// (The names are from My teams, which was here until Dec 2026; watchlists replaced it.)
// The page's header can have the Customize button (#custbtn); the drawer is added to <body> here.
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  const ICON = {
    x: '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M3.6 3.6l4.8 4.8m0-4.8-4.8 4.8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
  };

  // ---------- tint ----------
  // Same tint as the Teams table's Tint formula: keep the hue, pale it (lightness .89, saturation clamped to .45–.75),
  // neutral gray for colors with no usable hue, and lighten until text keeps 7:1 contrast with the ink #14212E.
  function tintOf(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim()); if (!m) return null;
    const [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255);
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), L = (mx + mn) / 2;
    let H = 0, S = 0;
    if (mx !== mn) {
      const d = mx - mn;
      S = L <= 0.5 ? d / (mx + mn) : d / (2 - mx - mn);
      const rc = (mx - r) / d, gc = (mx - g) / d, bc = (mx - b) / d;
      H = (r === mx ? bc - gc : g === mx ? 2 + rc - bc : 4 + gc - rc) / 6;
      H = ((H % 1) + 1) % 1;
    }
    let S2, L2;
    if (S < 0.12 || mx - mn < 0.08) { S2 = 0; L2 = 0.88; } else { S2 = Math.min(Math.max(S, 0.45), 0.75); L2 = 0.89; }
    const v = (m1, m2, h) => { h = ((h % 1) + 1) % 1; return h < 1 / 6 ? m1 + (m2 - m1) * h * 6 : h < 0.5 ? m2 : h < 2 / 3 ? m1 + (m2 - m1) * (2 / 3 - h) * 6 : m1; };
    const hls = (h, l, s) => { if (!s) return [l, l, l]; const m2 = l <= 0.5 ? l * (1 + s) : l + s - l * s, m1 = 2 * l - m2; return [v(m1, m2, h + 1 / 3), v(m1, m2, h), v(m1, m2, h - 1 / 3)]; };
    const lum = (rgb) => { const c = rgb.map((x) => x / 255).map((x) => x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
    const ink = lum([0x14, 0x21, 0x2E]);
    let rgb;
    for (;;) {
      // Python's round() rounds halves to even; match it so tints agree with the doc's to the digit.
      rgb = hls(H, L2, S2).map((x) => { const y = x * 255, f = Math.floor(y); return y - f === 0.5 ? (f % 2 ? f + 1 : f) : Math.round(y); });
      if ((lum(rgb) + 0.05) / (ink + 0.05) >= 7 || L2 >= 0.97) break;
      L2 += 0.01;
    }
    return '#' + rgb.map((x) => x.toString(16).padStart(2, '0').toUpperCase()).join('');
  }

  // ---------- grouping ----------
  // Give each card its teams, with some players claimed by named groups: { name, players } each. Sets c.teams, c.Team and
  // c.playerTeams; returns { customNames, playerTeam }. A break's custom spots use it (break/). byPlayer: an unclaimed player's group is her own name, as in a player break, not her team.
  function assign({ cards, basePlayerTeam, players }, groups, byPlayer) {
    const claims = new Map();
    for (const t of groups) for (const p of t.players) claims.set(norm(p), t.name);
    const customNames = new Set();
    // Which of a shared card's teams an unclaimed player brings: her own team when it's on the card, else the team in
    // her position (when there's one team per player), else all of the card's teams.
    const ownTeams = (c, n, i) => {
      if (byPlayer) return [n];
      if (c.baseTeams.length <= 1) return c.baseTeams;
      const known = basePlayerTeam.get(n);
      if (known && c.baseTeams.includes(known)) return [known];
      return c.baseTeams.length === c.playerNames.length ? [c.baseTeams[i]] : c.baseTeams;
    };
    for (const c of cards) {
      const claimed = c.playerNames.map((n) => claims.get(norm(n)));
      // The team(s) each player brings to the card, in player order (the stats credit each player's value to them).
      c.playerTeams = c.playerNames.map((n, i) => claimed[i] ? [claimed[i]] : ownTeams(c, n, i));
      if (!byPlayer && !claimed.some(Boolean)) { c.teams = c.baseTeams; c.Team = c.baseTeam; continue; }
      c.teams = [...new Set(c.playerTeams.flat())];
      c.Team = c.teams.join(' / ');
      claimed.forEach((t) => t && customNames.add(t));
    }
    const playerTeam = new Map();
    for (const n of players) { const t = claims.get(norm(n)) || (byPlayer ? n : basePlayerTeam.get(n)); if (t) playerTeam.set(n, t); }
    return { customNames, playerTeam };
  }
  let host = null;
  const sections = [];
  const ui = { open: false, box: null, dirty: false, from: null };
  const bare = () => !$('#custbtn');

  // ---------- drawer ----------
  // The Customize button (top right, across from the set title) opens a side drawer, or a bottom sheet on phones, with
  // each feature's section. soft: called from a general render; leaves the drawer alone while the visitor types in it.
  function render(soft) {
    if (!host) return;
    const btn = $('#custbtn'), drawer = $('#ctdrawer'), panel = $('#ctpanel');
    if (btn) btn.setAttribute('aria-expanded', ui.open);
    drawer.hidden = $('#ctscrim').hidden = !ui.open;
    if (!ui.open) return;
    if (soft && !ui.dirty && drawer.contains(document.activeElement) && panel.childElementCount) return;
    ui.dirty = false;
    // Redrawing replaces the controls; keep keyboard focus on the same one when it had it.
    const a = document.activeElement, keep = a && panel.contains(a) && a.id ? '#' + CSS.escape(a.id) : '';
    $('#ctimpbtn')?.setAttribute('aria-expanded', !!ui.box && ui.box.mode === 'import');
    $('#ctimpbtn').hidden = bare(); $('#ctdtitle').textContent = !bare() ? 'Customize' : ui.box && ui.box.mode === 'export' ? 'Export' : 'Import';
    panel.innerHTML = boxHtml() + (bare() ? '' : sections.map((x) => x.html()).join(''));
    if (keep) panel.querySelector(keep)?.focus();
    if (!drawer.contains(document.activeElement)) $('#ctclose').focus();
  }
  // One box at the top of the drawer, under Import (owner, Dec 18): it takes a code to import, of any kind (WL1: watchlists,
  // CT1: custom teams, which become watchlists, BK2: or BK1: breaks, RN1: runs), and shows an export code to copy by hand when the
  // browser won't let the page copy it.
  function boxHtml() {
    const b = ui.box; if (!b) return '';
    if (b.mode === 'export') return `<div class="ctbox" id="ctbox"><textarea id="ctboxin" readonly aria-label="${esc(b.label)}">${esc(b.code)}</textarea>
      <span class="ctboxact"><button class="ctbtn dark" id="ctboxno">Done</button></span></div>`;
    return `<div class="ctbox" id="ctbox"><textarea id="ctboxin" aria-label="Code">${esc(b.code || '')}</textarea>
      <span class="ctboxact"><button class="ctlink" id="ctboxno">Cancel</button><button class="ctbtn dark" id="ctboxgo">Import</button></span></div>`;
  }
  function imported() { if (bare()) { closeDrawer(); return; } ui.box = null; ui.dirty = true; render(); $('#ctimpbtn')?.focus(); }
  function importAny(code) {
    const v = String(code || '').trim();
    if (!v) { host.toast('Empty code'); return; }
    if (/^BK[12]:/i.test(v)) {
      if (!window.Breaks || !Breaks.ready || !Breaks.ready()) { host.toast('Unrecognized code'); return; }
      if (Breaks.importCode(v)) imported();
      return;
    }
    if (/^RN1:/i.test(v)) {
      if (!window.Runs || !Runs.ready() || !Breaks.ready()) { host.toast('Unrecognized code'); return; }
      if (Runs.importCode(v)) imported();
      return;
    }
    if (!window.Watch || !Watch.ready()) { host.toast('Unrecognized code'); return; }
    if (Watch.importCode(v)) imported();
  }
  // Export copies the code; where the browser refuses, the code shows in the top box, selected, to copy by hand.
  // For something other than a code: said, the message once it's copied, and label, the box's name.
  function exportCopy(code, from, { said = 'Export code copied to clipboard', label = 'Export code' } = {}) {
    const done = () => host.toast(said);
    const show = () => { ui.box = { mode: 'export', code, label }; if (!ui.open) openDrawer(from); render(); const t = $('#ctboxin'); if (t) { t.focus(); t.select(); } };
    try { (navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(code) : Promise.reject()).then(done, show); } catch (e) { show(); }
  }
  function openImport(from) { ui.box = { mode: 'import' }; openDrawer(from); $('#ctboxin').focus(); }
  function openDrawer(from) {
    ui.from = from || null; ui.open = true; ui.dirty = true;
    render();
    document.documentElement.style.overflow = 'hidden';
    $('#ctclose').focus();
  }
  function closeDrawer() {
    if (!ui.open) return;
    ui.open = false; ui.box = null;
    render();
    document.documentElement.style.overflow = '';
    const back = bare() ? ui.from && ui.from.split(',').flatMap((q) => [...document.querySelectorAll(q)]).find((x) => x.offsetParent) : $('#custbtn'); if (back) back.focus({ preventScroll: true });
  }

  const MARKUP = `<div class="dscrim" id="ctscrim" hidden></div>
<div class="drawer" id="ctdrawer" role="dialog" aria-modal="true" aria-labelledby="ctdtitle" hidden>
  <div class="dgrab" aria-hidden="true"></div>
  <div class="dhead"><h2 id="ctdtitle">Customize</h2><button class="ctbtn ctimpbtn" id="ctimpbtn" aria-expanded="false" aria-controls="ctpanel">Import</button><button class="dclose" id="ctclose">${ICON.x}<span class="dclab vh">Close</span><span class="done">Done</span></button></div>
  <div class="dbody ctpanel" id="ctpanel"></div>
</div>`;

  const STYLES = `
  .custbtn { flex: none; position: relative; width: 40px; height: 40px; margin: 0; display: grid; place-items: center; border: 1px solid #5A5644; background: transparent; color: #fff; border-radius: 6px; cursor: pointer; }
  .custbtn .ico { width: 20px; height: 20px; display: block; }
  .custbtn:hover, .custbtn[aria-expanded="true"] { border-color: #BDB69A; background: rgba(255, 255, 255, .06); }
  .dscrim { position: fixed; inset: 0; z-index: 30; background: rgba(20, 33, 46, .28); }
  .drawer { position: fixed; top: 0; right: 0; bottom: 0; z-index: 31; width: min(420px, 100vw); box-sizing: border-box; background: var(--surface); color: var(--ink); border-left: 1px solid var(--line); box-shadow: -12px 0 32px rgba(20, 33, 46, .14); display: flex; flex-direction: column; font-family: var(--body); }
  .drawer .ico { width: 12px; height: 12px; display: block; }
  .drawer :where(button, input, textarea) { font: inherit; color: inherit; }
  .dgrab { display: none; }
  .dhead { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px 12px; border-bottom: 1px solid var(--line); }
  .dhead h2 { margin: 0; font-family: var(--cond); font-weight: 800; font-size: 24px; text-transform: uppercase; letter-spacing: .04em; }
  .dclose { width: 36px; height: 36px; border: 0; border-radius: 8px; background: #F3F1EC; display: grid; place-items: center; cursor: pointer; }
  .dclose .done { display: none; }
  .dbody { flex: 1; overflow-y: auto; overscroll-behavior: contain; padding: 14px 20px 24px; }
  @media (max-width: 600px) {
    .custbtn { width: 44px; height: 44px; }
    .drawer { top: auto; left: 0; width: auto; max-height: 85vh; border-left: 0; border-radius: 18px 18px 0 0; box-shadow: 0 -8px 24px rgba(20, 33, 46, .18); }
    .dgrab { display: block; width: 40px; height: 4px; border-radius: 2px; background: #C9C4BA; margin: 0 auto; padding: 10px 40px 6px; background-clip: content-box; box-sizing: content-box; touch-action: none; cursor: grab; }
    .dhead { border-bottom: 0; padding: 8px 16px 4px; } .dbody { padding: 4px 16px 20px; }
    .dclose { width: auto; height: 44px; place-content: center; padding: 8px 16px; border-radius: 999px; font-weight: 600; } .dclose .ico, .dclose .dclab { display: none; } .dclose .done { display: inline; }
  }
  .ctbtn { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); background: var(--surface); border-radius: 6px; padding: 4px 12px; font-weight: 500; font-size: 14px; cursor: pointer; white-space: nowrap; }
  .ctbtn.dark { background: var(--accent, #2B5C8F); border-color: var(--accent, #2B5C8F); color: #fff; }
  .ctbtn:hover { border-color: var(--ink); } .ctbtn:disabled { opacity: .5; cursor: default; }
  .ctlink { border: 0; background: none; color: var(--ink); font-weight: 600; padding: 4px 2px; cursor: pointer; font-size: 14px; }
  .ctlabel { font-family: var(--cond); font-weight: 600; font-size: 15px; color: var(--muted); }
  .cthead { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px; }
  .ctsec { display: inline-flex; align-items: center; gap: 10px; }
  .ctsec h3 { margin: 0; font-family: var(--cond); font-weight: 700; font-size: 20px; }
  .switch { display: inline-flex; align-items: center; gap: 8px; font-weight: 600; cursor: pointer; }
  .switch input { appearance: none; width: 34px; height: 20px; border-radius: 999px; background: var(--line); position: relative; margin: 0; cursor: pointer; transition: background .15s; }
  .switch input::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%; background: #fff; transition: transform .15s; box-shadow: 0 1px 2px rgba(20,33,46,.3); }
  .switch input:checked { background: var(--accent, #2B5C8F); } .switch input:checked::after { transform: translateX(14px); }
  @media (max-width: 820px) { .switch { min-height: 44px; min-width: 44px; justify-content: center; } }
  .switch.sm input { width: 28px; height: 16px; } .switch.sm input::after { width: 12px; height: 12px; } .switch.sm input:checked::after { transform: translateX(12px); }
  .ctimpbtn { margin-left: auto; margin-right: 10px; min-height: 36px; font-weight: 600; }
  .ctbox { display: grid; gap: 8px; padding: 2px 0 16px; margin-bottom: 14px; border-bottom: 1px solid var(--line); }
  .ctbox:last-child { padding-bottom: 0; margin-bottom: 0; border-bottom: 0; }
  .ctboxact { display: flex; justify-content: flex-end; align-items: center; gap: 14px; }
  .ctexport { color: var(--accent, #2B5C8F); }
  @media (max-width: 820px) { .ctimpbtn, .ctexport, .ctboxact button { min-height: 44px; } }
  .ctbox textarea, .ctshare textarea { width: 100%; box-sizing: border-box; min-height: 56px; padding: 6px 8px; border: 1px solid var(--line); border-radius: 6px; font: 12.5px/1.4 ui-monospace, monospace; resize: vertical; }
  .ctsection + .ctsection { border-top: 1px solid var(--line); margin-top: 18px; padding-top: 14px; }`;

  function mount(h) {
    host = h;
    if (!document.getElementById('ct-styles')) {
      const s = document.createElement('style'); s.id = 'ct-styles'; s.textContent = STYLES; document.head.appendChild(s);
      document.body.insertAdjacentHTML('beforeend', MARKUP);
    }
    const panel = $('#ctpanel'), drawer = $('#ctdrawer');
    const btn = $('#custbtn'); if (btn) btn.onclick = () => ui.open ? closeDrawer() : openDrawer();
    // Phones: the drawer is a bottom sheet that closes when dragged down by its handle or title (nav/).
    if (window.Nav && Nav.dragClose) Nav.dragClose(drawer, closeDrawer, '.dgrab, .dhead');
    $('#ctclose').onclick = closeDrawer;
    $('#ctimpbtn').onclick = () => { ui.box = ui.box && ui.box.mode === 'import' ? null : { mode: 'import' }; render(); (ui.box ? $('#ctboxin') : $('#ctimpbtn'))?.focus(); };
    $('#ctscrim').onclick = closeDrawer;
    // Escape closes; Tab stays inside the drawer while it's open.
    document.addEventListener('keydown', (e) => { if (ui.open && e.key === 'Escape') { e.preventDefault(); closeDrawer(); } });
    drawer.addEventListener('keydown', (e) => {
      if (e.key !== 'Tab') return;
      const f = [...drawer.querySelectorAll('button, input, textarea, a[href]')].filter((n) => !n.disabled && n.offsetParent !== null);
      if (!f.length) return;
      const i = f.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
    });
    panel.addEventListener('click', (e) => {
      const t = e.target;
      for (const x of sections) if (x.click && x.click(e)) return;
      if (t.closest('#ctboxgo')) return importAny($('#ctboxin').value);
      if (t.closest('#ctboxno')) { if (bare()) return closeDrawer(); ui.box = null; render(); $('#ctimpbtn')?.focus(); return; }
    });
    panel.addEventListener('change', (e) => { for (const x of sections) if (x.change && x.change(e)) return; });
  }

  window.__tintOf = tintOf; // for the tests
  const addSection = (x) => { sections.push(x); ui.dirty = true; render(); };
  const exportCopyPublic = (code, from, how) => exportCopy(code, from, how);
  const redraw = () => { ui.dirty = true; render(); };
  window.MyTeams = { mount, assign, render, redraw, addSection, openImport, close: closeDrawer, isOpen: () => ui.open, tintOf, norm, exportCopy: exportCopyPublic };
})();
