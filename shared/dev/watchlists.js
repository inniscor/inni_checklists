// Watchlists: a visitor's lists of players to follow, shared by every widget page in this folder (owner, Dec 22). They
// replace My teams. A list only marks its players, with its icon after their names; every card stays with its real team,
// and the set's numbers don't change. A player can be on several lists.
//
// Lists are kept only in this browser (localStorage "cl:watchlists"), never in the doc, and follow the visitor across
// sets. Players are matched by name (case and accents ignored). Custom teams from v13 or older ("cl:customTeams") are
// copied over once, with a star; the old key is left alone for docs still on those versions.
//
// The Customize drawer has a glimpse of each list (its switch, value, counts), a + for a new one and the icon that
// opens their page. Everything else is on the list's own page,
// behind the main tabs, which shared/group.js draws; this file draws its editor and handles it.
//   Watch.mount({ players, cards, share, toast, changed })   once, after the page's data has loaded
//     share(name) → the player's share of the set's value, or null without values
//   Watch.show()   opens the Watchlists page: the list opened last, or an empty page when there are none. A page whose header
//     has no Customize uses it. The list's page then has its switch, and Import beside New list
//   Watch.openMenu(button)   the lists in a menu under it: each one's switch, a way to its page, and New list. It stays open
//     while lists are switched, so the page's render must leave it alone
//   Watch.open(id) chooses a list (then Watch.current()) and opens its page
//   Watch.marks(name, exceptId) → the icons after a player's name; Watch.counts(cards) → a closed group's counts
//   Watch.editorHtml(list), and Watch.click / input / change / keydown for what's in it
(function () {
  const KEY = 'cl:watchlists', OLD = 'cl:customTeams';
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const norm = MyTeams.norm, plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`, tidy = (s, n) => String(s ?? '').replace(/\s+/g, ' ').trim().slice(0, n);
  // None of these repeats an icon already in use (autographs, memorabilia, case hits, 1/1s, custom print runs).
  const ICONS = {
    star: ['Star', '<path d="M8 1.4l2 4.3 4.7.6-3.5 3.2.9 4.7L8 11.9l-4.1 2.3.9-4.7L1.3 6.3 6 5.7z"/>'],
    heart: ['Heart', '<path d="M8 14S1.5 10 1.5 5.7A3.3 3.3 0 0 1 8 4.3a3.3 3.3 0 0 1 6.5 1.4C14.5 10 8 14 8 14z"/>'],
    bolt: ['Bolt', '<path d="M9.5 1 3 9h4.2L6.2 15 13 6.6H8.7z"/>'],
    flag: ['Flag', '<path d="M3 1.5h1.6v.9h9L11.4 5.7l2.2 3.3h-9v5.5H3z"/>'],
    crown: ['Crown', '<path d="M1.5 4l3.4 3L8 2.5 11.1 7l3.4-3-1.3 8.5H2.8z"/>'],
    flame: ['Flame', '<path d="M8.6 1c.4 2.8 4.4 4.4 4.4 8.3A5 5 0 0 1 3 9.5c0-2 1-3.3 2-4.3.2 1.3.8 2 1.5 2.2C6.3 5 7 2.5 8.6 1z"/>'],
    eye: ['Eye', '<path fill-rule="evenodd" d="M8 3C4 3 1.5 6.5.8 8c.7 1.5 3.2 5 7.2 5s6.5-3.5 7.2-5C14.5 6.5 12 3 8 3zm0 2.2a2.8 2.8 0 1 1 0 5.6 2.8 2.8 0 0 1 0-5.6z"/>'],
    moon: ['Moon', '<path d="M10.5 1.5a6.7 6.7 0 1 0 4 9.5A6 6 0 0 1 10.5 1.5z"/>'],
  };
  const COLORS = [['Orange', '#B85A22'], ['Blue', '#2B5C8F'], ['Green', '#0F7A55'], ['Red', '#C62828'], ['Purple', '#6B3FA0'], ['Black', '#161616']];
  const XI = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M3.6 3.6l4.8 4.8m0-4.8-4.8 4.8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
  // A color carried over from a custom team is darkened until its icon shows on white (3:1).
  function legible(hex) {
    let c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    const lum = () => { const [r, g, b] = c.map((x) => x / 255).map((x) => x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
    while (1.05 / (lum() + 0.05) < 3) c = c.map((x) => Math.floor(x * 0.94));
    return '#' + c.map((x) => x.toString(16).padStart(2, '0')).join('').toUpperCase();
  }

  // ---------- storage ----------
  let seq = 0;
  const newId = () => 'wl' + Date.now().toString(36) + (seq++).toString(36);
  const clean = (l, i) => ({
    id: tidy(l && l.id, 40) || newId(), name: tidy(l && l.name, 40),
    icon: ICONS[l && l.icon] ? l.icon : 'star', color: /^#[0-9a-f]{6}$/i.test(l && l.color) ? legible(l.color) : COLORS[i % COLORS.length][1],
    players: [...new Set((Array.isArray(l && l.players) ? l.players : []).map((p) => tidy(p, 80)).filter(Boolean))], on: !(l && l.on === false) });
  function load() {
    const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
    let raw = read(KEY), old = null;
    if (!raw || typeof raw !== 'object') { old = read(OLD); raw = old && Array.isArray(old.teams) ? { on: old.on, lists: old.teams } : {}; }
    const lists = (Array.isArray(raw.lists) ? raw.lists : []).map(clean).filter((l) => l.name);
    return { on: raw.on !== false, lists, current: lists.some((l) => l.id === raw.current) ? raw.current : null, edit: lists.some((l) => l.id === raw.edit) ? raw.edit : null };
  }
  let W = load(), byName = null;
  function save() { byName = null; try { localStorage.setItem(KEY, JSON.stringify(W)); } catch (e) { if (host) host.toast('Save error: browser storage'); } }
  const live = () => W.on ? W.lists.filter((l) => l.on) : [];
  const listsOf = (name) => {
    if (!byName) { byName = new Map(); for (const l of live()) for (const p of l.players) { const k = norm(p); if (!byName.has(k)) byName.set(k, []); byName.get(k).push(l); } }
    return byName.get(norm(name)) || [];
  };

  // ---------- marks ----------
  const icon = (l, size = 13, color) => `<svg class="wi" viewBox="0 0 16 16" width="${size}" height="${size}" fill="${color || esc(l.color)}" aria-hidden="true">${ICONS[l.icon][1]}</svg>`;
  const marks = (name, except) => listsOf(name).filter((l) => l.id !== except).map((l) => `<span class="wmark" title="${esc(l.name)}">${icon(l)}<span class="vh">, ${esc(l.name)}</span></span>`).join('');
  const has = (l, card) => { const s = new Set(l.players.map(norm)); return card.playerNames.some((n) => s.has(norm(n))); };
  const counts = (cards) => live().map((l) => [l, cards.filter((c) => has(l, c)).length]).filter(([, n]) => n)
    .map(([l, n]) => `<span class="wcount" title="${esc(l.name)}">${icon(l, 12)}<span aria-hidden="true">${n}</span><span class="vh">${n} on ${esc(l.name)}</span></span>`).join('');

  // ---------- a list as its own team ----------
  let host = null;
  function summary(l) {
    const inSet = new Map(host.players().map((p) => [norm(p), p])), here = [...new Set(l.players.map((p) => inSet.get(norm(p))).filter(Boolean))];
    const cards = host.cards().filter((c) => has(l, c)), shares = here.map((p) => host.share(p)), value = shares.some((x) => x == null) ? null : shares.reduce((a, b) => a + b, 0);
    return { here, away: l.players.length - here.length, cards, value, figure: value == null ? '' : GroupView.pct(value), t: GroupView.tally(cards) };
  }
  const who = (l, s) => s.away ? `${s.here.length} of ${plural(l.players.length, 'player')} in this set` : plural(l.players.length, 'player');

  // ---------- Customize: a glimpse of each list ----------
  const PLUS = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  const newButton = (attr = '') => `<button class="gopen" ${attr} data-wlnew aria-label="New list" title="New list">${PLUS}</button>`;
  function sectionHtml() {
    // Beside the heading: a new list. Each list's own header opens it (owner, Dec 22).
    const card = (l) => {
      const s = summary(l), names = l.players.slice(0, 5).join(', ') + (l.players.length > 5 ? ` +${l.players.length - 5}` : '');
      return `<div class="wg${l.on && W.on ? '' : ' off'}" data-wl="${esc(l.id)}"><div class="wgt"><label class="switch sm"><input type="checkbox" id="wlon-${esc(l.id)}" data-wlon ${l.on ? 'checked' : ''} aria-label="Use ${esc(l.name)}"></label>${icon(l, 16)}<b>${esc(l.name)}</b><strong>${s.figure}</strong>${GroupView.openButton(`list:${l.id}`, l.name)}</div>
        <p>${esc(names) || '0 players'}</p><p class="m">${s.away ? who(l, s) + '<br>' : ''}${[GroupView.cardLine(s.t), GroupView.onesLine(s.t)].filter(Boolean).join('<br>')}</p>
        </div>`;
    };
    return `<section class="ctsection" id="wlsec" aria-labelledby="wlsech"><div class="cthead"><span class="ctsec">${W.lists.length ? `<label class="switch"><input type="checkbox" id="wlall" ${W.on ? 'checked' : ''} aria-labelledby="wlsech"></label>` : ''}<h3 id="wlsech">Watchlists</h3></span><span class="wgo">${newButton('id="wlnew"')}</span></div>
      ${W.lists.map(card).join('')}</section>`;
  }
  function open(id) { W.current = id; W.edit = null; ui.sort = false; ui.ask = null; ui.del = false; save(); GroupView.open('list', id); }
  function show() { const l = current(); if (l) open(l.id); else GroupView.open('list', ''); }
  // The page with no lists.
  const noneHtml = () => '<div class="empty wnolists"><p class="ebig">0 lists</p><span class="wlnone"><button class="btn dark" data-wlnew>New list</button><button class="btn" data-wlimport>Import</button></span></div>';
  // A list's switch: whether it marks its players, and is among the filters.
  const switchHtml = (l) => bare() ? `<label class="switch"><input type="checkbox" id="wlshow"${l.on ? ' checked' : ''} aria-label="Show ${esc(l.name)}"><span aria-hidden="true">Show</span></label>` : '';
  const choose = (id) => { if (W.lists.some((l) => l.id === id)) { W.current = id; W.edit = null; save(); } };
  function sectionClick(e) {
    const t = e.target;
    if (t.closest('#wlnew')) { create(); return true; }
    return false;
  }
  function sectionChange(e) {
    const t = e.target;
    if (t.id === 'wlall') W.on = t.checked;
    else if (t.matches('[data-wlon]')) W.lists.find((l) => l.id === t.closest('[data-wl]').dataset.wl).on = t.checked;
    else return false;
    commit(); return true;
  }

  // ---------- changes ----------
  const ui = { ask: null, del: false, sort: false };  // sort: the lists are being put in order
  function commit(focus) { save(); MyTeams.redraw(); host.changed(); if (focus) $(focus)?.focus({ preventScroll: true }); }
  const current = () => W.lists.find((l) => l.id === W.current) || W.lists[0] || null;
  const editing = () => { const l = current(); return !!l && W.edit === l.id; };
  const taken = (name, except) => W.lists.some((l) => l.id !== except && norm(l.name) === norm(name));
  function create(player) {
    let n = W.lists.length + 1, name; do { name = 'Watchlist' + (n > 1 ? ' ' + n : ''); n++; } while (taken(name));
    const free = Object.keys(ICONS).find((k) => !W.lists.some((l) => l.icon === k)) || 'star';
    const l = { id: newId(), name, icon: free, color: COLORS[W.lists.length % COLORS.length][1], players: player ? [player] : [], on: true };
    W.lists.push(l); W.on = true; W.current = W.edit = l.id; ui.sort = false; ui.ask = null; ui.del = false; save(); MyTeams.redraw(); GroupView.open('list', l.id);
    const f = $('#wlname'); if (f) { f.focus(); f.select(); }
  }
  // A player's page: Watch, which opens her lists. Once she's on one it's Watching, with their icons. Each list in the menu
  // has a checkbox, and New list starts one with her on it. On a phone it's a sheet. It stays open while lists are picked.
  // The rest of a list is edited on its own page.
  const onList = (l, name) => l.players.some((p) => norm(p) === norm(name));
  const SHOWN = 4;  // icons on the button; the rest are a number
  function pickHtml(name) {
    const on = W.lists.filter((l) => onList(l, name)), more = on.length - SHOWN;
    return `<div class="wdd"><button class="wddb" id="wlpick" aria-haspopup="menu" aria-expanded="false"><svg class="wbm" viewBox="0 0 20 20" aria-hidden="true"><path d="M5.5 3H14.5V17L10 13.4 5.5 17Z" fill="${on.length ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg><span>${on.length ? 'Watching' : 'Watch'}</span>${on.length ? `<span class="wlon" aria-hidden="true">${on.slice(0, SHOWN).map((l) => icon(l, 14)).join('')}${more > 0 ? `+${more}` : ''}</span><span class="vh">: ${esc(on.map((l) => l.name).join(', '))}</span>` : ''}${Page.icons.caret}</button></div>`;
  }
  function openPick(name, focus) {
    const items = W.lists.map((l) => `<button class="mi" role="menuitemcheckbox" aria-checked="${onList(l, name)}" data-wlpickto="${esc(l.id)}"><i class="wlbox" aria-hidden="true">${Page.icons.check}</i>${icon(l, 16)}<span>${esc(l.name)}</span></button>`).join('') + `${W.lists.length ? '<div class="wlsep"></div>' : ''}<button class="mi wlnew" role="menuitem" data-wlpickto="">${PLUS}<span>New list</span></button>`;
    const box = Nav.openMenu($('#wlpick'), { label: `Watchlists for ${name}`, items, cls: 'wlmenu wlpicks', sheetHead: `<div class="sh wlsh"><b>${esc(name)}</b><button class="mi" role="menuitem" data-wldone>Done</button></div>` }); if (!box) return;
    (focus ? box.querySelector(`[data-wlpickto="${CSS.escape(focus)}"]`) : box.querySelector('[aria-checked="true"]') || box.querySelector('[data-wlpickto]'))?.focus();
    box.onclick = (e) => {
      if (e.target.closest('[data-wldone]')) { Nav.closeMenu(true); return; }
      const b = e.target.closest('[data-wlpickto]'); if (!b) return;
      const l = W.lists.find((x) => x.id === b.dataset.wlpickto); Nav.closeMenu(); if (!l) { create(name); return; }
      if (onList(l, name)) l.players = l.players.filter((p) => norm(p) !== norm(name)); else l.players.push(name);
      commit(); openPick(name, l.id);
    };
  }
  // The row's Watchlists button: every list with its switch, over the page it changes, and the way to each one's own page.
  function openMenu(button) {
    const items = W.lists.map((l) => `<div class="wlrow" role="none"><button class="mi" role="menuitemcheckbox" aria-checked="${l.on}" data-wlsw="${esc(l.id)}">${icon(l, 16)}<span>${esc(l.name)} <small>${plural(l.players.length, 'player')}</small></span><i class="wlsw" aria-hidden="true"></i></button><button class="mi wlgo" role="menuitem" data-wlgo="${esc(l.id)}" aria-label="Open ${esc(l.name)}" title="Open">${Page.icons.chev}</button></div>`).join('') + `<div class="wlsep"></div><button class="mi wlnew" role="menuitem" data-wladdnew>${PLUS}<span>New list</span></button>`;
    const box = Nav.openMenu(button, { label: 'Watchlists', items, cls: 'wlmenu wllists', sheetHead: '<div class="sh wlsh"><b>Watchlists</b><button class="mi" role="menuitem" data-wldone>Done</button></div>' }); if (!box) return;
    box.querySelector('[data-wlsw]').focus();
    box.onclick = (e) => {
      const is = (q) => e.target.closest(q), sw = is('[data-wlsw]'), go = is('[data-wlgo]');
      if (is('[data-wldone]')) Nav.closeMenu(true);
      else if (is('[data-wladdnew]')) { Nav.closeMenu(); create(); }
      else if (go) { Nav.closeMenu(); open(go.dataset.wlgo); }
      else if (sw) { const l = W.lists.find((x) => x.id === sw.dataset.wlsw); if (!l) return Nav.closeMenu(true); l.on = !l.on; sw.setAttribute('aria-checked', l.on); commit(); sw.focus({ preventScroll: true }); }
    };
  }
  // A typed name: a player in this set by her full name, or the only one whose name contains the text, is added at once.
  // Anything else asks first, under the box; adding again takes it as typed, for a player from another set.
  function add(l, input) {
    const typed = tidy(input, 80), k = norm(typed); if (!k) return;
    const players = host.players(), full = players.find((p) => norm(p) === k), hits = full ? [full] : players.filter((p) => norm(p).includes(k));
    const known = l.players.find((p) => norm(p) === k), name = known || (hits.length === 1 ? hits[0] : null);
    if (!name && ui.ask !== k) { ui.ask = k; host.changed(); const f = $('#wladd'); if (f) { f.value = typed; f.focus(); } return; }
    ui.ask = null;
    const n = name || typed;
    if (l.players.some((p) => norm(p) === norm(n))) { host.toast(`${n} is already on ${l.name}`); host.changed(); $('#wladd')?.focus(); return; }
    l.players.push(n); commit('#wladd'); host.toast(`${n} added to ${l.name}`);
  }

  // ---------- the lists' order, on their page ----------
  // The order is the same everywhere: here, in Customize, in the filters and in the icons after a name.
  const ARROW = (d) => `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const UP = ARROW('M8 13V3.5M4 7.2 8 3.2l4 4'), DOWN = ARROW('M8 3v9.5M4 8.8l4 4 4-4');
  // The lists' buttons on their page, beside the heading: a new list, Import, and Reorder once there are two.
  const bare = () => !$('#custbtn');
  const importButton = () => bare() ? `<button class="gopen" data-wlimport aria-label="Import a list" title="Import">${ARROW('M8 2.5v7.5M5 7l3 3 3-3M3 12.8h10')}</button>` : '';
  const tools = () => sorting() ? '' : `<span class="wgo">${newButton()}${importButton()}${W.lists.length > 1 ? `<button class="gopen" data-wlsort aria-label="Reorder lists" title="Reorder">${ARROW('M4.8 13V3.2M2.2 5.8l2.6-2.6 2.6 2.6M11.2 3v9.8M8.6 10.2l2.6 2.6 2.6-2.6')}</button>` : ''}</span>`;
  const sorting = () => ui.sort && W.lists.length > 1;
  const sortHtml = () => W.lists.map((l, i) => `<div class="wsrow">${icon(l, 14)}<span>${esc(l.name)}</span>${[[-1, 'up', UP, i === 0], [1, 'down', DOWN, i === W.lists.length - 1]].map(([d, w, svg, end]) => `<button class="gopen" data-wlmove="${d}" data-wlid="${esc(l.id)}" aria-label="Move ${esc(l.name)} ${w}" title="Move ${w}"${end ? ' disabled' : ''}>${svg}</button>`).join('')}</div>`).join('') + '<button class="btn dark" data-wlsorted>Done</button>';
  const focusShown = (q) => [...document.querySelectorAll(q)].find((x) => x.offsetParent && !x.disabled)?.focus({ preventScroll: true });
  function move(id, by) {
    const i = W.lists.findIndex((l) => l.id === id), j = i + by; if (i < 0 || !W.lists[j]) return;
    [W.lists[i], W.lists[j]] = [W.lists[j], W.lists[i]]; commit();
    // At the end of the row, focus goes to the arrow that still works.
    const q = `[data-wlid="${CSS.escape(id)}"]`; focusShown(`${q}[data-wlmove="${by}"]:not(:disabled), ${q}:not(:disabled)`); if (W.lists[j + by]) focusShown(`${q}[data-wlmove="${by}"]`);
  }

  // ---------- the page's editor ----------
  function editorHtml(l) {
    const inSet = new Set(host.players().map(norm)), colors = COLORS.some(([, c]) => c.toLowerCase() === l.color.toLowerCase()) ? COLORS : [...COLORS, ['Current', l.color]];
    const chip = (p) => { const away = !inSet.has(norm(p)); return `<button class="wchip${away ? ' away' : ''}" data-wlrm="${esc(p)}" aria-label="Remove ${esc(p)}"${away ? ' title="From another set"' : ''}>${esc(p)}${XI}</button>`; };
    return `<section class="wbox wed" aria-label="Edit ${esc(l.name)}"><div class="wgrid">
      <div class="wf"><label for="wlname">Name</label><input id="wlname" value="${esc(l.name)}" maxlength="40" autocomplete="off"></div>
      <div class="wf"><label for="wladd">Add a player</label><span class="wadd"><input id="wladd" list="wlplayers" autocomplete="off"${ui.ask ? ' aria-describedby="wlask"' : ''}><button class="btn" id="wladdgo">Add</button></span>${ui.ask ? '<p class="wask" id="wlask" role="status">0 players by that name in this set. Add anyway?</p>' : ''}<datalist id="wlplayers">${host.players().map((p) => `<option value="${esc(p)}">`).join('')}</datalist></div>
      <div class="wf"><span id="wlil">Icon</span><div class="wpick" role="group" aria-labelledby="wlil">${Object.keys(ICONS).map((k) => `<button data-wlicon="${k}" aria-label="${ICONS[k][0]}" aria-pressed="${k === l.icon}">${icon({ icon: k, color: l.color }, 19)}</button>`).join('')}</div></div>
      <div class="wf"><span id="wlcl">Color</span><div class="wpick" role="group" aria-labelledby="wlcl">${colors.map(([n, c]) => `<button data-wlcolor="${esc(c)}" aria-label="${n}" aria-pressed="${c.toLowerCase() === l.color.toLowerCase()}"><i style="background:${esc(c)}"></i></button>`).join('')}</div></div></div>
      <div class="wf"><span>Players</span><div class="wchips">${l.players.map(chip).join('') || '<span class="wnone">0</span>'}</div></div>
      <div class="wend"><span>${ui.del ? '<b>Delete list?</b><button class="btn" id="wlkeep">Cancel</button><button class="btn wred" id="wldelyes">Delete</button>' : '<button class="btn ghost" id="wldel">Delete list</button><button class="btn ghost" id="wlexport">Export</button>'}</span><button class="btn dark" id="wldone">Done</button></div></section>`;
  }
  // Returns true when the click was on something of a list's.
  function click(e) {
    const t = e.target, is = (s) => t.closest(s), l = current();
    if (is('[data-wlpick]')) { W.current = is('[data-wlpick]').dataset.wlpick; W.edit = null; ui.ask = null; ui.del = false; const at = is('.gvrail') ? '.gvrail ' : ''; save(); host.changed(); $(`${at}[data-wlpick="${CSS.escape(W.current)}"]`)?.focus({ preventScroll: true }); return true; }
    if (is('[data-wlnew]')) { create(); return true; }
    if (is('[data-wlimport]')) { MyTeams.openImport('#gv [data-wlimport]'); return true; }
    if (is('[data-wlsort]')) { ui.sort = true; W.edit = null; save(); host.changed(); focusShown('[data-wlmove]'); return true; }
    if (is('[data-wlmove]')) { const b = is('[data-wlmove]'); move(b.dataset.wlid, Number(b.dataset.wlmove)); return true; }
    if (is('[data-wlsorted]')) { ui.sort = false; host.changed(); focusShown('[data-wlsort]'); return true; }
    if (!l) return false;
    if (is('#wledit')) { W.edit = l.id; ui.ask = null; ui.del = false; save(); host.changed(); $('#wlname')?.focus({ preventScroll: true }); return true; }
    if (is('#wldone')) { W.edit = null; ui.ask = null; ui.del = false; save(); host.changed(); $('#wledit')?.focus({ preventScroll: true }); return true; }
    if (is('#wladdgo')) { add(l, $('#wladd').value); return true; }
    if (is('[data-wlrm]')) { const p = is('[data-wlrm]').dataset.wlrm; l.players = l.players.filter((x) => x !== p); commit('#wladd'); return true; }
    if (is('[data-wlicon]')) { l.icon = is('[data-wlicon]').dataset.wlicon; commit(`[data-wlicon="${l.icon}"]`); return true; }
    if (is('[data-wlcolor]')) { l.color = is('[data-wlcolor]').dataset.wlcolor; commit(`[data-wlcolor="${l.color}"]`); return true; }
    if (is('#wlexport')) { MyTeams.exportCopy(exportCode(l), '#wlexport'); return true; }
    if (is('#wldel')) { ui.del = true; host.changed(); $('#wlkeep')?.focus({ preventScroll: true }); return true; }
    if (is('#wlkeep')) { ui.del = false; host.changed(); $('#wldel')?.focus({ preventScroll: true }); return true; }
    if (is('#wldelyes')) { W.lists = W.lists.filter((x) => x !== l); W.edit = null; W.current = null; ui.del = false; commit(bare() && !W.lists.length ? '#gv [data-wlnew]' : '#gvback, .tab[aria-selected="true"]'); host.toast(`Deleted ${l.name}`); return true; }
    return false;
  }
  // The name is saved as it's typed. A blank or repeated one goes back to the last good one on leaving the box.
  function input(e) {
    const l = current(), t = e.target; if (!l) return;
    if (t.id === 'wlname') { const n = tidy(t.value, 40); if (n && !taken(n, l.id)) { l.name = n; save(); MyTeams.redraw(); document.querySelectorAll('[data-wlname]').forEach((x) => { if (x.dataset.wlname === l.id) x.textContent = n; }); } }
    if (t.id === 'wladd' && ui.ask && norm(t.value) !== ui.ask) { ui.ask = null; t.removeAttribute('aria-describedby'); $('#wlask')?.remove(); }
  }
  function change(e) {
    const l = current(), t = e.target; if (!l) return;
    if (t.id === 'wlshow') { l.on = t.checked; commit('#wlshow'); return; }
    if (t.id === 'wlname') { const n = tidy(t.value, 40); if (n !== l.name) { if (n) host.toast(`“${n}” is already a list`); } t.value = l.name; }
  }
  function keydown(e) {
    if (e.key !== 'Enter') return;
    if (e.target.id === 'wladd') { e.preventDefault(); add(current(), e.target.value); }
    else if (e.target.id === 'wlname') { e.preventDefault(); $('#wladd').focus(); }
  }

  // ---------- export and import: "WL1:" + base64 JSON, one list; "CT1:" codes from custom teams still import ----------
  const exportCode = (l) => 'WL1:' + btoa(unescape(encodeURIComponent(JSON.stringify({ lists: [{ n: l.name, i: l.icon, c: l.color, p: l.players }] }))));
  function importCode(code) {
    let data; try { data = JSON.parse(decodeURIComponent(escape(atob(String(code).trim().replace(/^(WL|CT)1:/i, ''))))); } catch (e) { host.toast('Unrecognized code'); return false; }
    const from = data && (Array.isArray(data.lists) ? data.lists : data.teams), lists = (Array.isArray(from) ? from : []).map((x, i) => clean({ name: x && x.n, icon: x && x.i, color: x && x.c, players: x && x.p, on: !(x && x.o === false) }, i)).filter((l) => l.name);
    if (!lists.length) { host.toast('Empty code'); return false; }
    // A list of the same name is replaced.
    for (const l of lists) { const i = W.lists.findIndex((x) => norm(x.name) === norm(l.name)); if (i < 0) W.lists.push(l); else W.lists[i] = { ...l, id: W.lists[i].id }; }
    W.on = true; W.edit = null; W.current = W.lists.find((x) => norm(x.name) === norm(lists[0].name)).id;
    commit(); host.toast(`Imported ${plural(lists.length, 'list')}`); return true;
  }

  const STYLES = `
  .wmark { display: inline-flex; margin-left: 5px; vertical-align: -1px; } .wi { flex: none; display: block; }
  .wcount { display: inline-flex; align-items: center; gap: 4px; flex: none; font: 600 13px var(--body); color: var(--muted); }
  .wg { border: 1px solid var(--line); border-radius: 8px; margin-top: 10px; overflow: hidden; } .wg.off :is(.wi, b, strong, p) { opacity: .6; }
  .wgt { display: flex; align-items: center; gap: 9px; min-height: 48px; padding-left: 14px; background: #F7F5F0; border-bottom: 1px solid var(--line); } .wgt button.gstripe { margin-left: 4px; color: #fff; } .wgt b { min-width: 0; padding: 7px 0; font: 700 20px/1.2 var(--cond); overflow-wrap: anywhere; } .wgt strong { margin-left: auto; font: 800 26px/1 var(--cond); }
  .wg p { margin: 0; padding: 10px 14px 0; font-size: 14px; line-height: 1.45; } .wg p.m { padding: 2px 14px 12px; color: var(--muted); }
  /* A player's lists. */
  .wdd { flex: none; margin-left: auto; } .wddb { display: inline-flex; align-items: center; gap: 8px; min-height: 40px; max-width: 260px; padding: 0 14px; border: 1px solid #D6D2C9; border-radius: 20px; background: var(--surface); color: var(--ink); font-size: 14px; font-weight: 600; cursor: pointer; } .wddb span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .wddb:hover, .wddb[aria-expanded="true"] { border-color: var(--ink); } .wddb .ico { flex: none; width: 12px; height: 12px; color: var(--muted); } .wddb .wbm { flex: none; width: 17px; height: 17px; margin: 0 -2px 0 -3px; } .wddb .wlon { display: inline-flex; align-items: center; gap: 5px; }
  .menu.wlmenu { width: 250px; } .wlmenu .mi { min-height: 42px; } .wlmenu .mi span { overflow-wrap: anywhere; } .wlmenu .mi .ico { width: 14px; height: 14px; color: var(--accent); } .wlmenu .wlnew { margin-top: 4px; color: var(--accent); font-weight: 600; } .wlmenu .wlnew svg { width: 16px; height: 16px; } .wlmenu .wlsep { height: 1px; margin: 4px 6px 0; background: var(--line); }
  .wlmenu .wlsh { display: flex; align-items: center; justify-content: space-between; } .wlsh b { font: 800 22px var(--cond); letter-spacing: .04em; text-transform: uppercase; } .wlmenu .wlsh .mi { width: auto; display: inline-flex; min-height: 44px; padding: 0 18px; border: 0; border-radius: 22px; background: #EFEDE8; font-weight: 600; cursor: pointer; }
  .wlpicks .mi[role="menuitemcheckbox"] { grid-template-columns: 18px 16px 1fr; } .wlpicks .mi[aria-checked="true"]:not(:hover, :focus-visible) { background: none; }
  .wlbox { width: 18px; height: 18px; box-sizing: border-box; display: grid; place-items: center; border: 1.5px solid #8A857A; border-radius: 4px; } .wlmenu .mi .wlbox .ico { width: 12px; height: 12px; color: #fff; visibility: hidden; } [aria-checked="true"] > .wlbox { background: var(--accent); border-color: var(--accent); } .wlmenu .mi[aria-checked="true"] > .wlbox .ico { visibility: visible; }
  .menu.wllists { width: 290px; } .wllists .mi[aria-checked="true"]:not(:hover) { background: none; } .wlrow { display: flex; } .wlrow .mi:first-child { flex: 1; min-width: 0; } .wlrow .mi.wlgo { flex: none; width: 44px; padding: 0; display: grid; grid-template-columns: 1fr; place-items: center; }
  .wlsw { position: relative; width: 34px; height: 20px; border-radius: 999px; background: #8A857A; } .wlsw::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%; background: #fff; } [aria-checked="true"] > .wlsw { background: var(--accent); } [aria-checked="true"] > .wlsw::after { left: 16px; }
  .sheet.wllists .mi { min-height: 48px; }
  .wgo { display: inline-flex; gap: 8px; } .cthead:has(.wgo) { flex-wrap: nowrap; }
  .wsrow { display: flex; align-items: center; gap: 6px; min-height: 40px; padding-left: 10px; font-size: 15px; } .wsrow span { flex: 1; min-width: 0; margin-left: 3px; overflow-wrap: anywhere; } .wsrow .gopen:disabled { opacity: .3; pointer-events: none; }
  /* The page's editor. */
  .wed { padding: 8px 20px 18px; } .wgrid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 0 32px; } .wf { margin-top: 12px; } .wf > label, .wf > span:first-child { display: block; margin-bottom: 6px; font-size: 13px; font-weight: 600; color: var(--muted); }
  .wf input { width: 100%; box-sizing: border-box; height: 42px; padding: 0 12px; border: 1px solid #8A857A; border-radius: 6px; background: var(--surface); color: var(--ink); font: 400 16px var(--body); } .wadd { display: flex; gap: 8px; } .wask { margin: 6px 0 0; font-size: 14px; }
  .wpick { display: flex; flex-wrap: wrap; gap: 6px; } .wpick button { width: 38px; height: 38px; display: grid; place-items: center; padding: 0; border: 1px solid #D6D2C9; border-radius: 6px; background: var(--surface); cursor: pointer; } .wpick button:hover { border-color: var(--ink); } .wpick button[aria-pressed="true"] { border-color: var(--ink); box-shadow: inset 0 0 0 1px var(--ink); } .wpick i { width: 22px; height: 22px; border-radius: 50%; }
  .wchips { display: flex; flex-wrap: wrap; gap: 8px; } .wchip { display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 12px; border: 1px solid #D6D2C9; border-radius: 18px; background: var(--surface); color: var(--ink); font-size: 14px; cursor: pointer; } .wchip:hover { border-color: var(--ink); } .wchip.away { border-style: dashed; color: var(--muted); } .wchip .ico { width: 12px; height: 12px; } .wnone { color: var(--muted); }
  .wend { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; margin-top: 18px; } .wend span { display: flex; align-items: center; gap: 8px; } .wred { background: var(--red); border-color: var(--red); color: #fff; }
  @media (max-width: 820px) { .wed { padding: 4px 16px 16px; } .wgrid { grid-template-columns: minmax(0, 1fr); } .wpick button, .wadd .btn, .wend .btn, .wchip { min-height: 44px; } .wpick button { width: 44px; } .wchip { border-radius: 22px; } .wdd { flex: 1 0 100%; margin: 0; } .wddb { min-height: 44px; border-radius: 22px; max-width: 100%; } }`;

  function mount(h) {
    host = h;
    if (!document.getElementById('wl-styles')) { const s = document.createElement('style'); s.id = 'wl-styles'; s.textContent = STYLES; document.head.appendChild(s); }
    // The switch for all lists was in Customize. Where that's gone, having it off is the same as each list being off.
    if (bare() && !W.on) { for (const l of W.lists) l.on = false; W.on = true; save(); }
    MyTeams.addSection({ html: sectionHtml, click: sectionClick, change: sectionChange });
    // Another page or tab changed the lists.
    window.addEventListener('storage', (e) => { if (e.key === KEY) { W = load(); byName = null; MyTeams.redraw(); host.changed(); } });
  }
  window.Watch = { mount, open, show, noneHtml: () => bare() ? noneHtml() : '', switchHtml, choose, pickHtml, openPick, openMenu, ready: () => !!host, any: () => W.lists.length > 0, live, lists: () => W.lists, current, editing, sorting, sortHtml, tools, marks, counts, has, summary, who, share: (name) => host.share(name), icon, editorHtml, click, input, change, keydown, importCode };
})();
