// The sidebar: the sets, a set's checklist, a player, the watchlists and the settings. One screen shows at a time (S.at).
//
// The watchlists are in chrome.storage.local, as watch { uid, lists }. Every change is made to what's stored there (change), because a
// checklist open in a tab may have changed it too (background.js, sync.js). Which set was open, and the version, stay in localStorage.
(function () {
  const $ = (s) => document.querySelector(s), { esc, toast } = Page, { norm } = Lists, main = $('#main');
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`, ask = (what, args) => chrome.runtime.sendMessage({ what, args }), WHATNOT = { origins: ['https://api.whatnot.com/*'] };
  const svg = (d, c = '', box = 12) => `<svg class="i ${c}" viewBox="0 0 ${box} ${box}" aria-hidden="true">${d}</svg>`;
  const RIGHT = svg('<path d="M4.5 2.5 8 6l-3.5 3.5"/>'), DOWN = svg('<path d="M3 4.6 6 7.6l3-3"/>'), LEFT = svg('<path d="M7.5 2.5 4 6l3.5 3.5"/>'), X = svg('<path d="M3 3l6 6M9 3l-6 6"/>'), PLUS = svg('<path d="M6 2v8M2 6h8"/>'), flag = (on) => `<svg class="i${on ? ' on' : ''}" viewBox="0 0 14 18" aria-hidden="true"><path d="M2 2h10v14l-5-3.6L2 16z"/></svg>`;
  const LOGO = '<svg role="img" aria-label="BRT" viewBox="80 90 1140 695"><path fill-rule="evenodd" fill="#fff" d="M95 104H340Q350 104 360 113L418 168Q429 178 429 194V356Q429 370 420 380L375 431L424 480Q434 490 434 506V662Q434 676 425 686L355 759Q346 769 332 769H95ZM192 192V388H290Q335 388 335 345V240Q335 192 290 192ZM192 477V682H290Q339 682 339 635V525Q339 477 290 477ZM484 104H1208V192H1018V769H921V192H524Q520 140 484 104Z"/><path fill="#FBBC10" d="M524 284H715Q816 284 816 385V440Q816 530 745 570L822 769H724L668 577H604V769H524Z"/><ellipse cx="665" cy="430" rx="85" ry="67" fill="#1B2540"/><ellipse cx="665" cy="430" rx="71" ry="53" fill="#FF5E23"/></svg>';
  const TYPES = [['Base', 'Base'], ['Insert', 'Insert'], ['SSP', 'Case hit'], ['Autograph', 'Autograph'], ['Memorabilia', 'Relic']], FEW = 30, FRESH = 300000;
  const fresh = () => ({ q: '', list: '', product: '', type: new Set(), team: new Set(), card: 0, open: new Map() });
  // at: 'sets' | 'set' | 'player' | 'lists' | 'settings';  years: the sets, null until they've loaded;  set: the one that's open;  D: its data
  // bad: it couldn't be read;  F: the checklist's search, filters and opened sections;  who: the player;  from: where she was opened from
  const S = { at: 'sets', years: null, wrong: false, find: '', set: null, D: null, bad: false, read: 0, F: fresh(), filters: false, who: '', from: 'set', menu: false, scroll: {},
    lists: [], list: null, edit: null, del: false, sync: true, synced: 0, seller: false, token: false, allowed: false, said: '', codes: null };

  // ---------- watchlists ----------
  function change(f) {
    return navigator.locks.request('lists', async () => {
      const { watch } = await chrome.storage.local.get('watch'), had = watch || { uid: crypto.randomUUID(), lists: [] }, lists = structuredClone(had.lists), got = f(lists);
      const next = Lists.clean(lists); S.lists = next; if (!Lists.same(next, had.lists)) await chrome.storage.local.set({ watch: { uid: had.uid, lists: next } });
      return got;
    });
  }
  const live = () => S.lists.filter((l) => l.on), holds = (l, name) => l.players.some((p) => norm(p) === norm(name)), on = (l, c) => c.playerNames.some((n) => holds(l, n));
  const marks = (name) => live().filter((l) => holds(l, name)).map((l) => `<span class="mk" title="${esc(l.name)}">${Lists.icon(l)}<span class="vh">, ${esc(l.name)}</span></span>`).join('');

  // ---------- a set ----------
  function take(D) {
    D.home = (n) => D.basePlayerTeam.get(n) || (D.cards.find((c) => c.playerNames.includes(n)) || { baseTeams: [] }).baseTeams[0] || '';
    for (const c of D.cards) { c.teams = c.baseTeams; c.find = norm([c.name, ...c.playerNames, c.baseTeam].join(' ')); }
    const rows = SetStats.rankRows(SetData.model(D), 'player', D.hasValue ? 'value' : 'cards'); let last = null;
    D.rank = new Map(rows.map((r, i) => { const tied = last && Math.abs(last.share - r.share) < 1e-9 && last.value === r.value; last = { ...r, rank: tied ? last.rank : i + 1 }; return [r.name, last.rank]; }));
    S.D = D;
  }
  async function openSet(set, stay) {
    const other = !S.set || S.set.doc !== set.doc; S.set = set; S.bad = false; S.read = Date.now();
    if (other) { S.D = null; S.F = fresh(); S.filters = false; S.scroll.set = 0; } Page.store.set('set', set.doc); if (!stay) go('set'); else draw();
    const ok = await Sets.open(set.doc, (D) => { if (S.set === set) { take(D); draw(); } }).catch(() => false);
    if (!ok && S.set === set && !S.D) { S.bad = true; draw(); }
  }
  const PAR = (c, product) => (S.D.parsBySubset.get(c.Subset) || []).filter((p) => !product || p.products.has(Number(product))).map((p) => {
    const e = S.D.excByKey.get(c.id + ':' + p.id), run = e ? (e.Not_Available ? null : e.Print_Run) : p.Print_Run, pull = S.D.pulls.get(c.id + ':' + p.id);
    return { name: e && !e.Not_Available && e.Label && !/\/\d+$/.test(e.Label) ? e.Label : p.Parallel, run, na: !!(e && e.Not_Available), exc: !!e, was: p.Print_Run, base: /^base$/i.test(p.Parallel), one: run === 1, state: !pull ? 'live' : pull.Off_Market ? 'off' : 'pulled' };
  });
  const num = (c) => { const t = c.baseTeams.map((x) => S.D.baseTint.get(x)).filter(Boolean); return `<span class="num"${t.length ? ` style="background:${esc(t[0] === t.at(-1) ? t[0] : `linear-gradient(90deg, ${t[0]}, ${t.at(-1)})`)}"` : ''}>${esc(c.num)}</span>`; };
  function ones(c) {
    const l = PAR(c, S.F.product).filter((p) => p.one && !p.na); if (!l.length) return ''; if (l.length > 1) return `${l.filter((p) => p.state === 'live').length} of ${l.length} 1/1s live`;
    return l[0].state === 'live' ? '1/1 live' : `${GroupView.SLASH[l[0].state]}1/1 ${GroupView.STATES[l[0].state][0].toLowerCase()}`;
  }
  // A card's row, and when it's open its parallels. she: on a player's page, which says the subset in place of her name.
  function cardHtml(c, she) {
    const open = S.F.card === c.id, pars = PAR(c, S.F.product), n = pars.filter((p) => !p.na && !p.base).length, custom = pars.some((p) => p.exc), others = c.playerNames.filter((p) => p !== she);
    const title = she ? esc(c.sub.Subset) + GroupView.tagsOf(c.sub) : c.playerNames.length && c.name === c.playerNames.join(' / ') ? c.playerNames.map((p) => esc(p) + marks(p)).join(' / ') : esc(c.name) + c.playerNames.map(marks).join('');
    const sub = she ? [others.length ? 'with ' + others.map((p) => esc(p) + marks(p)).join(' / ') : '', ones(c)].filter(Boolean).join(' · ') : c.baseTeams.map(esc).join(' · ');
    return `<li><button class="cardrow" data-k="card:${c.id}" data-card="${c.id}" aria-expanded="${open}">${num(c)}<span class="who"><b>${title}</b>${sub ? `<small>${sub}</small>` : ''}</span>${n ? `<span class="pc">${n}<span class="vh"> ${n === 1 ? 'parallel' : 'parallels'}${custom ? ', custom print runs' : ''}</span>${custom ? GroupView.PGLYPH_CUSTOM : GroupView.PGLYPH}</span>` : ''}</button>
      ${open ? `<div class="pars"><ul>${pars.map((p) => `<li><span>${esc(p.name)}</span><span>${p.one && !p.na && p.state !== 'live' ? GroupView.SLASH[p.state] + `<span class="vh">${GroupView.STATES[p.state][0]} </span>` : ''}${p.na ? (p.was ? `<s>/${p.was}</s>` : '—') : (p.exc && p.was && p.was !== p.run ? `<s>/${p.was}</s> ` : '') + (p.run ? '/' + p.run : '—')}</span></li>`).join('')}</ul>${she ? '' : c.playerNames.map((p) => `<button class="go2" data-k="who:${c.id}:${esc(p)}" data-who="${esc(p)}">${esc(p)}${RIGHT}</button>`).join('')}</div>` : ''}</li>`;
  }

  // ---------- the checklist ----------
  const picked = () => live().find((l) => l.id === S.F.list);
  function shown(list = picked()) {
    const F = S.F, q = norm(F.q);
    return S.D.cards.filter((c) => (!q || c.find.includes(q)) && (!list || on(list, c)) && (!F.type.size || [...F.type].some((t) => c.sub[t])) && (!F.team.size || c.baseTeams.some((t) => F.team.has(t))) && (!F.product || (S.D.subsetProducts.get(c.Subset) || new Set()).has(Number(F.product))));
  }
  const narrowed = () => !!(S.F.q.trim() || picked() || S.F.type.size || S.F.team.size), filters = () => S.F.type.size + S.F.team.size + (S.F.product ? 1 : 0);
  function chipsHtml() {
    const all = shown(null), chip = (id, name, n, l) => `<button class="chip" data-k="chip:${esc(id)}" data-chip="${esc(id)}" aria-pressed="${(picked() ? S.F.list : '') === id}">${l ? Lists.icon(l, 14, S.F.list === id ? '#fff' : '') : ''}${esc(name)} <span>${n}</span></button>`;
    return live().length ? chip('', 'All', all.length) + live().map((l) => chip(l.id, l.name, all.filter((c) => on(l, c)).length, l)).join('') : '';
  }
  function setHtml() {
    if (S.bad) return '<div class="none"><p>Checklist unreachable</p><button class="b" data-k="retry" id="retry">Try again</button></div>';
    if (!S.D) return '<p class="none">Loading…</p>';
    const list = shown(), by = new Map(); for (const c of list) { if (!by.has(c.Subset)) by.set(c.Subset, []); by.get(c.Subset).push(c); }
    if (!list.length) return `<div class="none"><p>0 cards</p><button class="b" data-k="clear" id="clear">Clear filters</button></div>`;
    const wide = narrowed() && list.length <= FEW;
    return [...by].map(([id, cards]) => { const open = S.F.open.has(id) ? S.F.open.get(id) : wide, ws = live().map((l) => [l, cards.filter((c) => on(l, c)).length]).filter(([, n]) => n);
      return `<section class="box"><button class="sec" data-k="sec:${id}" data-sec="${id}" aria-expanded="${open}">${open ? DOWN : RIGHT}<b>${esc(cards[0].sub.Subset)}${GroupView.tagsOf(cards[0].sub)}</b><small>${plural(cards.length, 'card')}</small>${ws.length ? `<span class="ws">${ws.map(([l, n]) => `<span title="${esc(l.name)}">${Lists.icon(l)}${n}<span class="vh"> on ${esc(l.name)}</span></span>`).join('')}</span>` : ''}</button>${open ? `<ul>${cards.map((c) => cardHtml(c)).join('')}</ul>` : ''}</section>`; }).join('');
  }
  function filtersHtml() {
    const D = S.D, F = S.F, box = (k, v, label, is, type = 'checkbox') => `<label><input type="${type}" name="f-${k}" data-k="f:${k}:${esc(v)}" data-f="${k}" value="${esc(v)}"${is ? ' checked' : ''}><span>${esc(label)}</span></label>`;
    return `<div class="box sheet" role="group" aria-label="Filters">${D.products.length > 1 ? `<h2>Product</h2>${box('product', '', 'All', !F.product, 'radio')}${D.products.map((p) => box('product', String(p.id), p.Product, F.product === String(p.id), 'radio')).join('')}` : ''}
      <h2>Type</h2>${TYPES.filter(([t]) => D.cards.some((c) => c.sub[t])).map(([t, l]) => box('type', t, l, F.type.has(t))).join('')}<h2>Team</h2>${[...D.baseTeamNames].sort().map((t) => box('team', t, t, F.team.has(t))).join('')}
      <div class="pad row"><button class="b" data-k="fclear" id="fclear">Clear</button><button class="b go" data-k="fdone" id="fdone">Done</button></div></div>`;
  }

  // ---------- a player ----------
  function playerHtml() {
    const D = S.D, back = `<button class="back" data-k="back" id="back">${LEFT}${S.from === 'lists' ? 'Watchlists' : esc(S.set ? S.set.name : 'Checklists')}</button>`; if (!D) return back + (S.bad ? '' : '<p class="none">Loading…</p>');
    const cards = D.cards.filter((c) => c.playerNames.includes(S.who) && (!S.F.product || (D.subsetProducts.get(c.Subset) || new Set()).has(Number(S.F.product)))), hers = S.lists.filter((l) => holds(l, S.who)), rank = D.rank.get(S.who);
    const clubs = new Set(cards.filter((c) => c.baseTeams.length === 1).map((c) => c.baseTeams[0])), alive = cards.flatMap((c) => PAR(c, S.F.product)).filter((p) => p.one && !p.na && p.state === 'live').length;
    return `${back}<section class="box pad"><div class="her"><div><h1>${esc(S.who)}</h1><small>${esc(clubs.size > 1 ? 'Multiple teams' : D.home(S.who))}</small></div><button class="pill" data-k="watch" id="watch" aria-expanded="${S.menu}">${flag(hers.length)}${hers.length ? 'Watching' : 'Watch'}${hers.slice(0, 4).map((l) => Lists.icon(l, 14)).join('')}${hers.length > 4 ? `<small>+${hers.length - 4}</small>` : ''}</button></div>
      ${S.menu ? `<div class="menu" role="group" aria-label="Watchlists">${S.lists.map((l) => `<label><input type="checkbox" data-k="on:${esc(l.id)}" data-put="${esc(l.id)}"${holds(l, S.who) ? ' checked' : ''}>${Lists.icon(l, 15)}${esc(l.name)}</label>`).join('')}<button data-k="newher" id="newher">${PLUS}New list</button></div>` : ''}
      <div class="nums">${rank ? `<div><b>#${rank}</b><small>of ${plural(D.rank.size, 'player')}</small></div>` : ''}<div><b>${cards.length}</b><small>${cards.length === 1 ? 'card' : 'cards'}</small></div>${D.kinds.ones ? `<div><b>${alive}</b><small>live ${alive === 1 ? '1/1' : '1/1s'}</small></div>` : ''}</div></section>
      <section class="box"><ul>${cards.map((c) => cardHtml(c, S.who)).join('')}</ul></section>`;
  }

  // ---------- the watchlists ----------
  function listHtml(l) {
    const open = S.list === l.id, edit = open && S.edit === l.id, known = new Map(S.D ? S.D.players.map((p) => [norm(p), p]) : []);
    const person = (p) => { const here = known.get(norm(p)), team = here && S.D.home(here), info = `<span class="tint"${here && S.D.baseTint.get(team) ? ` style="background:${esc(S.D.baseTint.get(team))}"` : ''}></span><span class="who"><b>${esc(here || p)}</b><small>${esc(here ? team : S.D ? 'From another set' : '')}</small></span>`;
      return `<li>${here && !edit ? `<button class="person" data-k="p:${esc(p)}" data-who="${esc(here)}">${info}${RIGHT}</button>` : `<div class="person">${info}</div>`}${edit ? `<button class="out" data-k="out:${esc(p)}" data-out="${esc(p)}" aria-label="Remove ${esc(p)}">${X}</button>` : ''}</li>`; };
    return `<section class="box"><div class="list"><button class="opens" data-k="list:${esc(l.id)}" data-list="${esc(l.id)}" aria-expanded="${open}"><span style="flex:none">${Lists.icon(l, 20)}</span><span><b>${esc(l.name)}</b><small>${plural(l.players.length, 'player')}</small></span></button><input type="checkbox" role="switch" data-k="show:${esc(l.id)}" data-show="${esc(l.id)}" aria-label="Show ${esc(l.name)}"${l.on ? ' checked' : ''}></div>
      ${edit ? `<div class="edit"><div><label for="lname">Name</label><input type="text" id="lname" data-k="lname" maxlength="40" value="${esc(l.name)}" autocomplete="off"></div>
        <div class="picks" role="group" aria-label="Icon">${Object.entries(Lists.ICONS).map(([k, [n]]) => `<button data-k="icon:${k}" data-icon="${k}" aria-label="${n}" title="${n}" aria-pressed="${l.icon === k}">${Lists.icon({ ...l, icon: k }, 18)}</button>`).join('')}</div>
        <div class="picks" role="group" aria-label="Color">${Lists.COLORS.map(([n, c]) => `<button data-k="color:${c}" data-color="${c}" aria-label="${n}" title="${n}" aria-pressed="${l.color.toUpperCase() === c}"><i style="background:${c}"></i></button>`).join('')}</div>
        <form id="padd"><label for="pname">Player</label><div class="row"><input type="text" id="pname" data-k="pname" list="everyone" maxlength="80" autocomplete="off"><button class="b" data-k="padd">Add</button></div><datalist id="everyone">${[...known.values()].filter((p) => !holds(l, p)).map((p) => `<option value="${esc(p)}"></option>`).join('')}</datalist></form></div>` : ''}
      ${open ? `<ul class="ppl">${l.players.map(person).join('')}</ul><div class="pad row">${S.del ? '<button class="b" data-k="keep" id="keep">Cancel</button><button class="b red" data-k="del2" id="del2">Delete</button>' : edit ? '<button class="b" data-k="del" id="del">Delete</button><button class="b go" data-k="done" id="done">Done</button>' : '<button class="b" data-k="edit" id="edit">Edit</button>'}</div>` : ''}</section>`;
  }
  const listsHtml = () => `<div class="top"><h1>Watchlists</h1><button class="b go" data-k="new" id="new">New list</button></div>${S.lists.map(listHtml).join('') || '<p class="none">0 lists</p>'}`;

  // ---------- the settings ----------
  const SAID = { token: () => 'Token refused', scope: (d) => `Missing permission: ${d || 'read:orders, read:shows'}`, busy: () => 'Whatnot is busy', net: () => 'Whatnot unreachable', access: () => 'Access to Whatnot is off' };
  function settingsHtml() {
    const at = S.synced ? new Date(S.synced).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : '', bad = S.said ? `<p class="bad" role="alert">${esc(S.said)}</p>` : '';
    return `<h1 style="padding-left:4px">Settings</h1><h2 class="cap">Watchlists</h2><div class="box pad stack"><label class="line"><span><b>Sync with checklist pages</b><small>${plural(S.lists.length, 'list')}${S.sync && at ? ` · Synced ${at}` : ''}</small></span><input type="checkbox" role="switch" id="sync" data-k="sync"${S.sync ? ' checked' : ''}></label>
      <div class="row"><button class="b" data-k="import" id="import" aria-expanded="${S.codes != null}">Import</button><button class="b" data-k="export" id="export"${S.lists.length ? '' : ' disabled'}>Export</button></div>${S.codes != null ? `<form id="codes" class="stack"><label for="code">Watchlist codes</label><textarea id="code" data-k="code" spellcheck="false">${esc(S.codes)}</textarea><button class="b go" data-k="bring">Import codes</button></form>` : ''}</div>
      ${S.seller ? `<h2 class="cap">For sellers</h2><div class="box pad">${S.token ? `<div class="line"><span><b>Whatnot</b><small class="${S.allowed ? 'ok' : 'bad'}">${S.allowed ? 'Connected' : SAID.access()}</small></span><button class="b" data-k="untoken" id="untoken">Remove token</button></div>${S.allowed ? '' : '<button class="b go" data-k="allow" id="allow" style="margin-top:10px">Allow access</button>'}${bad}`
        : `<form id="tform" class="stack"><label for="token"><b>Whatnot token</b></label><div class="row"><input id="token" data-k="token" type="password" autocomplete="off" spellcheck="false"><button class="b go" data-k="save" id="save" style="flex:none">Save</button></div>${bad}<p class="m"><a href="https://www.whatnot.com/dashboard/developer?tab=tokens" target="_blank" rel="noreferrer">Create a Whatnot token</a> with the permissions read:orders and read:shows, then paste it here.</p></form>`}</div>` : ''}
      <h2 class="cap">About</h2><div class="box pad line"><span>Version</span><small>${esc(chrome.runtime.getManifest().version)}</small></div>`;
  }

  // ---------- drawing ----------
  function setsHtml() {
    const q = norm(S.find), years = (S.years || []).map((y) => ({ ...y, sets: y.sets.filter((s) => norm(`${s.name} ${s.sub}`).includes(q)) })).filter((y) => y.sets.length);
    return S.wrong ? '<div class="none"><p>Checklists unreachable</p><button class="b" data-k="again" id="again">Try again</button></div>' : !S.years ? '<p class="none">Loading…</p>' : !years.length ? '<p class="none">0 sets</p>'
      : years.map((y) => `<h2 class="cap">${esc(y.year)}</h2>${y.sets.map((s) => `<button class="box opens sets" data-k="set:${s.doc}" data-set="${esc(s.doc)}"><span><b>${esc(s.name)}</b><small>${esc(s.sub)}</small></span>${RIGHT}</button>`).join('')}`).join('');
  }
  const SCREEN = { sets: () => `<h1 style="padding-left:4px">Checklists</h1><input type="search" id="find" data-k="find" aria-label="Search sets" placeholder="Search sets" value="${esc(S.find)}"><div id="found" class="stack">${setsHtml()}</div>`, set: setHtml, player: playerHtml, lists: listsHtml, settings: settingsHtml };
  // What had the focus keeps it, and so does what's being typed.
  const drawn = new WeakMap();
  function put(el, html) {
    if (drawn.get(el) === html) return; drawn.set(el, html); const f = document.activeElement, k = f && el.contains(f) && f.dataset.k, typed = k && 'value' in f && f.matches('input:not([type="checkbox"], [type="radio"]), textarea') ? [f.value, f.selectionStart, f.selectionEnd] : null;
    el.innerHTML = html; const now = k && el.querySelector(`[data-k="${CSS.escape(k)}"]`); if (!now) return;
    now.focus({ preventScroll: true }); if (typed) { now.value = typed[0]; try { now.setSelectionRange(typed[1], typed[2]); } catch (e) {} }
  }
  function draw() {
    const tab = { set: 'sets', player: 'sets' }[S.at] || S.at, b = (id, at, inner, label) => `<button id="${id}" data-k="${id}" data-go="${at}"${label ? ` aria-label="${label}" title="${label}"` : ''}${tab === at ? ' aria-current="page"' : ''}>${inner}</button>`;
    put($('#nav'), LOGO + b('nsets', 'sets', svg('<path d="M1.5 5l1.6 1.6L6 3.5M1.5 12.5l1.6 1.6L6 11M9.5 5H16M9.5 13H16"/>', '', 18) + 'Checklists') + b('nlists', 'lists', flag() + 'Watchlists') + b('gear', 'settings', svg('<circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-2.8 1.17V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-2.9-1.08l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 3.1 14H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.18-2.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 10 3.1V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 2.82 1.18l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 20.9 10H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>', '', 24), 'Settings'));
    const set = S.at === 'set'; $('#head').hidden = !set; $('#tools').hidden = !set || !S.D;
    if (set) put($('#head'), `<button class="set" data-k="title" data-go="sets"><h1>${esc(S.set.name)}</h1>${DOWN}<small>${esc(S.set.sub)}</small></button>`);
    if (set && S.D) put($('#tools'), `<div class="find"><input type="search" id="q" data-k="q" aria-label="Search players or teams" placeholder="Search players or teams" autocomplete="off" value="${esc(S.F.q)}"><button class="sq${filters() ? ' on' : ''}" data-k="filters" id="filters" aria-label="Filters${filters() ? `, ${filters()} on` : ''}" title="Filters" aria-expanded="${S.filters}">${svg('<path d="M1.5 5.5h7M13.5 5.5h3M1.5 12.5h3M9.5 12.5h7"/><circle cx="11" cy="5.5" r="2.2"/><circle cx="7" cy="12.5" r="2.2"/>', '', 18)}</button></div>${S.filters ? filtersHtml() : `<div class="chips" id="chips" role="group" aria-label="Watchlists"${live().length ? '' : ' hidden'}>${chipsHtml()}</div>`}`);
    const y = main.scrollTop; put(main, SCREEN[S.at]()); main.scrollTop = y;
  }
  function go(at) {
    S.scroll[S.at] = main.scrollTop; S.at = at; S.menu = false; S.del = false; S.said = ''; if (at !== 'settings') S.codes = null; if (at !== 'lists') S.edit = null;
    draw(); main.scrollTop = at === 'set' || at === 'lists' ? S.scroll[at] || 0 : 0;
  }
  function openWho(name) { S.from = S.at === 'lists' ? 'lists' : 'set'; S.who = name; S.was = S.F.card; S.F.card = 0; go('player'); main.focus({ preventScroll: true }); }
  async function loadYears() {
    S.wrong = false; if (S.at === 'sets') draw();
    try { S.years = await Sets.list(); } catch (e) { S.wrong = true; draw(); return; }
    const all = S.years.flatMap((y) => y.sets), last = !S.set && all.find((s) => s.doc === Page.store.get('set', '')); draw();
    if (last) openSet(last, S.at !== 'sets' || !!S.find);
  }

  // ---------- what's pressed ----------
  const editing = (f) => change((lists) => { const l = lists.find((x) => x.id === S.edit); if (l) f(l); }).then(draw);
  async function newList(who) { const l = await change((lists) => { const n = Lists.make(lists, who); lists.push(n); return n; }); go('lists'); S.list = S.edit = l.id; draw(); const f = $('#lname'); f.focus(); f.select(); }
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button'); if (!b) return; const d = b.dataset, F = S.F;
    if (d.go) go(d.go);
    else if (d.set) openSet(S.years.flatMap((y) => y.sets).find((s) => s.doc === d.set));
    else if (b.id === 'again') loadYears(); else if (b.id === 'retry') openSet(S.set);
    else if (d.chip != null) { F.list = F.list === d.chip ? '' : d.chip; F.card = 0; F.open.clear(); draw(); main.scrollTop = 0; }
    else if (d.sec) { F.open.set(Number(d.sec), b.getAttribute('aria-expanded') !== 'true'); draw(); }
    else if (d.card) { F.card = F.card === Number(d.card) ? 0 : Number(d.card); draw(); }
    else if (d.who) openWho(d.who);
    else if (b.id === 'filters' || b.id === 'fdone') { S.filters = !S.filters; draw(); if (b.id === 'fdone') $('#filters').focus(); }
    else if (b.id === 'fclear') { F.type.clear(); F.team.clear(); F.product = ''; draw(); }
    else if (b.id === 'clear') { S.F = fresh(); $('#q').value = ''; draw(); $('#q').focus(); }
    else if (b.id === 'back') { const k = S.who, to = S.from; if (to === 'set') F.card = S.was || 0; go(to === 'set' && !S.set ? 'sets' : to); [...document.querySelectorAll('[data-who]')].find((x) => x.dataset.who === k)?.focus({ preventScroll: true }); }
    else if (b.id === 'watch') { S.menu = !S.menu; draw(); }
    else if (b.id === 'newher') newList(S.who); else if (b.id === 'new') newList();
    else if (d.list) { S.list = S.list === d.list ? null : d.list; S.edit = null; S.del = false; draw(); }
    else if (b.id === 'edit') { S.edit = S.list; draw(); $('#lname').focus(); } else if (b.id === 'done') { S.edit = null; draw(); $('#edit')?.focus(); }
    else if (d.icon) editing((l) => { l.icon = d.icon; }); else if (d.color) editing((l) => { l.color = d.color; });
    else if (d.out) editing((l) => { l.players = l.players.filter((p) => p !== d.out); });
    else if (b.id === 'del') { S.del = true; draw(); $('#keep').focus(); } else if (b.id === 'keep') { S.del = false; draw(); $('#del').focus(); }
    else if (b.id === 'del2') { const id = S.list; await change((lists) => { lists.splice(lists.findIndex((l) => l.id === id), 1); }); S.list = S.edit = null; S.del = false; draw(); $('#new').focus(); }
    else if (b.id === 'import') { S.codes = S.codes == null ? '' : null; draw(); $('#code')?.focus(); }
    else if (b.id === 'export') { const text = S.lists.map(Lists.code).join('\n'); try { await navigator.clipboard.writeText(text); toast('Codes copied to clipboard'); } catch (x) { S.codes = text; draw(); $('#code').select(); } }
    else if (b.id === 'untoken') { await ask('remove'); await chrome.permissions.remove(WHATNOT).catch(() => {}); state(); }
    else if (b.id === 'allow') { try { await chrome.permissions.request(WHATNOT); } catch (x) {} state(); }
  });
  document.addEventListener('input', (e) => {
    const t = e.target;
    if (t.id === 'find') { S.find = t.value; put($('#found'), setsHtml()); }
    else if (t.id === 'q') { S.F.q = t.value; S.F.card = 0; S.F.open.clear(); put($('#chips'), chipsHtml()); put(main, setHtml()); main.scrollTop = 0; }
    else if (t.id === 'code') S.codes = t.value;
  });
  document.addEventListener('change', async (e) => {
    const t = e.target, d = t.dataset, F = S.F;
    if (d.f) { if (d.f === 'product') F.product = t.value; else F[d.f][t.checked ? 'add' : 'delete'](t.value); F.card = 0; F.open.clear(); draw(); }
    else if (d.put) { await change((lists) => { const l = lists.find((x) => x.id === d.put); if (l) l.players = [...l.players.filter((p) => norm(p) !== norm(S.who)), ...(t.checked ? [S.who] : [])]; }); draw(); }
    else if (d.show) { await change((lists) => { const l = lists.find((x) => x.id === d.show); if (l) l.on = t.checked; }); draw(); }
    else if (t.id === 'lname') { const name = t.value.replace(/\s+/g, ' ').trim(), taken = S.lists.some((l) => l.id !== S.edit && norm(l.name) === norm(name)); if (!name || taken) { if (taken) toast('Name in use'); t.value = (S.lists.find((l) => l.id === S.edit) || {}).name || ''; } else editing((l) => { l.name = name; }); }
    else if (t.id === 'sync') { S.sync = t.checked; await chrome.storage.local.set({ sync: t.checked }); draw(); }
  });
  document.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (e.target.id === 'padd') { const i = $('#pname'), typed = i.value.replace(/\s+/g, ' ').trim(); if (!typed) return; const name = (S.D && S.D.players.find((p) => norm(p) === norm(typed))) || typed; i.value = ''; await editing((l) => { if (!holds(l, name)) l.players.push(name); }); $('#pname')?.focus(); }
    else if (e.target.id === 'codes') {
      const got = Lists.read(S.codes); if (!got) { toast('Unrecognized code'); return; }
      await change((lists) => { const next = Lists.merge(got, lists, null); lists.splice(0, lists.length, ...next); }); S.codes = null; draw(); toast(`${plural(got.length, 'list')} imported`);
    } else if (e.target.id === 'tform') {
      const token = $('#token').value; S.said = ''; let ok = false; try { ok = await chrome.permissions.request(WHATNOT); } catch (x) {} // has to come first: Chrome asks only right after a press
      if (!ok) { S.said = SAID.access(); draw(); return; }
      $('#save').disabled = true; const got = await ask('save', { token }); $('#save').disabled = false; if (!got.ok) S.said = (SAID[got.error] || SAID.net)(got.detail); await state(); if (!got.ok) { $('#token').value = token; $('#token').focus(); }
    }
  });
  document.addEventListener('keydown', (e) => { if (e.key !== 'Escape') return; if (S.filters) { S.filters = false; draw(); $('#filters').focus(); } else if (S.menu) { S.menu = false; draw(); $('#watch').focus(); } });

  // ---------- starting ----------
  async function state() {
    const x = await chrome.storage.local.get(['watch', 'sync', 'synced', 'seller']); S.lists = x.watch ? x.watch.lists : []; S.sync = x.sync !== false; S.synced = x.synced || 0;
    S.token = (await ask('has')).value === true; S.seller = !!x.seller || S.token; S.allowed = await chrome.permissions.contains(WHATNOT); draw();
  }
  chrome.storage.onChanged.addListener((c, area) => { if (area === 'local' && (c.watch || c.sync || c.synced || c.seller || c.token) && !(c.watch && Lists.same(c.watch.newValue && c.watch.newValue.lists, S.lists) && Object.keys(c).length === 1)) state(); });
  // A set left open is read again when the sidebar is looked at after a while, for the 1/1s that were pulled meanwhile.
  document.addEventListener('visibilitychange', () => { if (!document.hidden && S.set && Date.now() - S.read > FRESH) openSet(S.set, true); });
  addEventListener('online', () => { if (S.wrong) loadYears(); else if (S.bad) openSet(S.set, true); });
  if (location.hash === '#settings') S.at = 'settings';
  state().then(loadYears);
})();
