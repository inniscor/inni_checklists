// A group of players as a page of its own, shared by every widget page in this folder (owner, Dec 22): a watchlist, a
// team, or a break's spot. It shows the group's numbers, then each of its players with all her cards. Anything added
// here applies to all three. The checklist's own list is drawn with the same card rows.
//
//   GroupView.mount({ main, cards, pulls, parsBySubset, excByKey, tint, color, homes, stats, kinds, back, changed, openOne })
//     once, after the page's data has loaded:
//     main       the element the page takes the place of
//     tint(team) a team's number-box color; homes() → Map of player → team; stats() → { model, product, name }, the
//                numbers in use for a team, with the products they're limited to (a Set of ids, or null) and their name
//     color(team) its own color, for the dot by its name
//     kinds      what else can be opened, e.g. { spot }: a function (id) → a spec (below), or null when it's gone.
//                'team', 'player' and 'list' (the watchlist chosen in shared/watchlists.js) are built in.
//     beside()   (optional) the players in the filtered list a player's page is opened from, or null when nothing
//                narrows it
//     back(kind) the back link's text, when it leads to a tab; changed() redraws the page; openOne(key) shows a 1/1 (left out: not a link)
//   GroupView.open(kind, id), leave() (without redrawing), at() and show(at) (shared/steps.js), and render(), called in the page's own render: it draws the
//     page and returns true while one is open. openButton("team:Name", name) is the stripe that opens one.
//   GroupView.prepare(card, parById) fills in the fields the rows need: name, num, seq, ones.
//
// A spec: { label, items: [{ id, name, mark(size, on), figure, off, attr, live }], id, name, mark, nums,
//   players: [{ name, figure }], count, cards, product, plain, except, team, action, head }
//   nums: the main numbers, [["8.7%", "of value"], …], shown large; its players and cards follow them. Its autos, case
//   hits and the like are in a box beside them that filters the cards (FIGS)
//   label, items: what's on the left (or above, on a phone); tools: its buttons, beside the label; sorting: what
//   replaces the items while they're put in order; team: true leaves out
//   each player's team; plain: true leaves out watchlist icons; head replaces the box at the top (a list's editor).
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const CHEV = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const SLASH = { pulled: '<svg class="slash" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.5" fill="none" stroke="#C62828" stroke-width="2"/><path d="M3.4 12.6 12.6 3.4" stroke="#C62828" stroke-width="2"/></svg>',
    off: '<svg class="slash" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="#C62828"/><path d="M3.9 12.1 12.1 3.9" stroke="#fff" stroke-width="2"/></svg>' };
  const PGLYPH = '<svg class="pglyph" viewBox="0 0 16 16" aria-hidden="true"><rect x="5" y="1.5" width="9" height="12" rx="1.6" fill="none" stroke="url(#rainbow)" stroke-width="1.4"/><rect x="2" y="3.5" width="9" height="11" rx="1.6" fill="url(#rainbow)"/></svg>';
  // Custom print runs (decided Dec 18): the front card turns hollow with a dark asterisk inside it.
  const PGLYPH_CUSTOM = '<svg class="pglyph" viewBox="0 0 16 16" aria-hidden="true"><rect x="5" y="1.5" width="9" height="12" rx="1.6" fill="none" stroke="url(#rainbow)" stroke-width="1.4"/><rect x="2.7" y="4.2" width="7.6" height="9.6" rx="1.3" fill="#fff" stroke="url(#rainbow)" stroke-width="1.4"/><path d="M6.50 11.50L6.50 6.50M4.33 10.25L8.67 7.75M4.33 7.75L8.67 10.25" stroke="#161616" stroke-width="1.5" stroke-linecap="round"/></svg>';
  let host = null;

  // ---------- cards ----------
  const refs = (v) => Array.isArray(v) ? (v[0] === 'L' ? v.slice(1) : v) : (typeof v === 'string' && v.startsWith('[') ? JSON.parse(v) : []);
  function prepare(c, parById) {
    c.ones = refs(c.One_of_Ones).map((pid) => parById.get(pid)).filter(Boolean);
    // Card_Name is the display name; if it's blank, fall back to the card's player names.
    c.name = (typeof c.Card_Name === 'string' && c.Card_Name.trim()) || c.playerNames.join(' / ') || '—';
    // Order and number: Sequence places the card in its subset; Card_Number is its number as printed, text like "12"
    // or "SG-TB" (blank: the sequence). Docs from before Dec 11, 2026 have a whole-number Card_Number and no Sequence.
    const seq = Number(c.Sequence ?? c.Card_Number), printed = c.Card_Number == null ? '' : String(c.Card_Number).trim();
    c.seq = c.Sequence == null && !/^\d+$/.test(printed) ? Infinity : Number.isFinite(seq) ? seq : Infinity;
    c.num = printed || (c.Sequence != null ? String(c.Sequence) : '');
    return c;
  }
  // Cards: by subset, then Sequence, then printed number (natural order, so "SG-2" comes before "SG-10").
  const cardOrder = (a, b) => (a.Subset - b.Subset) || (a.seq - b.seq) || a.num.localeCompare(b.num, undefined, { numeric: true });
  const TAGS = [['Autograph', 'AUTO'], ['Memorabilia', 'RELIC'], ['SSP', 'CASE HIT']];
  const tagsOf = (sub) => TAGS.filter(([f]) => sub && sub[f]).map(([, t]) => `<span class="ktag">${t}</span>`).join('');
  // A 1/1 is live (no pull logged), pulled, or off market (pulled, and the owner says it isn't for sale).
  const slotState = (c, p) => { const pl = host.pulls().get(c.id + ':' + p.id); return !pl ? 'live' : pl.Off_Market ? 'off' : 'pulled'; };
  const STATES = { live: ['Live'], pulled: ['Pulled'], off: ['Off market'] };
  const inside = (product) => (p) => !product || !product.size || [...product].some((x) => p.products.has(+x));
  // Exactly what exists for a card, in some products (a Set of ids, or null for all).
  function parallels(c, product) {
    return (host.parsBySubset().get(c.Subset) || []).filter(inside(product)).map((p) => {
      const e = host.excByKey().get(c.id + ':' + p.id);
      if (e) return { p, label: e.Label || p.Parallel, run: e.Not_Available ? null : e.Print_Run, na: !!e.Not_Available, exc: true };
      return { p, label: p.Parallel + (p.Print_Run ? ' /' + p.Print_Run : ''), run: p.Print_Run, na: false, exc: false };
    });
  }
  // The number box takes the card's team color: a blend for a card with two teams.
  const numFill = (c) => { const t = [...new Set(c.baseTeams)].map((x) => host.tint(x)).filter(Boolean); if (!t.length) return ''; const a = t[0], b = t[t.length - 1]; return `background:${a === b ? a : `linear-gradient(90deg, ${a}, ${b})`}`; };
  // The number box. A number of four characters or more ("SS-AO") gets a wider box, and one of six or more narrower
  // letters too. again: a card's second line, which keeps the box's room and leaves it empty.
  const numBox = (c, again) => `<span class="num${c.num.length > 3 ? ' wide' : ''}${c.num.length > 5 ? ' long' : ''}" style="${again ? '' : numFill(c)}">${again ? '' : esc(c.num)}</span>`;
  // A card's name, each watched player in it followed by her lists' icons (shared/watchlists.js).
  function markedName(c) {
    let h = esc(c.name), rest = '';
    for (const n of c.playerNames) { const m = Watch.marks(n); if (!m) continue; const at = h.indexOf(esc(n)); if (at < 0) rest += m; else h = h.slice(0, at) + esc(n) + m + h.slice(at + esc(n).length); }
    return `<span>${h}${rest}</span>`;
  }
  // How a card's 1/1s stand.
  function onesNote(c, product) {
    const ones = c.ones.filter(inside(product)); if (!ones.length) return '';
    if (ones.length > 1) return `${ones.filter((p) => slotState(c, p) === 'live').length} of ${ones.length} 1/1s live`;
    const st = slotState(c, ones[0]);
    return st === 'live' ? '1/1 live' : `<span class="gone">${SLASH[st]}1/1 ${STATES[st][0].toLowerCase()}</span>`;
  }
  // A card shared by two players of a group is listed under each; v.at limits the opened one to the section it's in.
  const opened = (c, g, v) => v.open.has(c.id) && (v.at == null || v.at === g.key);
  // A card: number, name (or the subset, grouped by player), and what the group doesn't say. v: { by, open (the opened
  // cards' ids), at, product, ones (say how its 1/1s stand) }. Clicking it lists its parallels.
  function cardRow(c, g, v) {
    const open = opened(c, g, v), pars = parallels(c, v.product), excs = pars.filter((x) => x.exc).length;
    const npar = pars.filter((x) => !x.na && !/^base$/i.test(x.p.Parallel)).length; // the unnumbered Base entry isn't a parallel
    const others = v.by === 'player' ? c.playerNames.filter((n) => n !== (v.self || g.name)) : [];
    const title = v.by === 'player' ? esc(c.sub.Subset) + tagsOf(c.sub) : markedName(c);
    const detail = v.by === 'subset' ? c.baseTeams.map(esc).join(' · ')
      : v.by === 'team' ? esc(c.sub.Subset) + tagsOf(c.sub) : [others.length ? `with ${others.map((n) => esc(n) + (v.plain ? '' : Watch.marks(n))).join(' / ')}` : '', v.ones ? onesNote(c, v.product) : ''].filter(Boolean).join(' · ');
    return `<div class="card${open ? ' open' : ''}"><button class="crow" data-card="${c.id}" aria-expanded="${open}"${open ? ` aria-controls="cpanel-${c.id}"` : ''}>
      ${numBox(c)}<span class="who"><strong>${title}</strong>${detail ? `<small>${detail}</small>` : ''}</span>
      ${npar ? `<span class="pbadge" role="img" aria-label="${npar} parallel${npar === 1 ? '' : 's'}${excs ? ', custom print runs' : ''}"><b>${npar}</b>${excs ? PGLYPH_CUSTOM : PGLYPH}</span>` : ''}</button></div>`;
  }
  // An opened card's parallels: a custom run shows beside the subset's, struck through; a 1/1 that's gone gets the red
  // slash, left of its run.
  function cardPanel(c, v) {
    return `<div class="cpanel" id="cpanel-${c.id}" tabindex="-1" role="region" aria-label="${esc(c.num)} ${esc(c.name)} parallels"><div class="cph"><b>${esc(c.num)}</b> ${esc(c.name)}<span> · ${esc(c.sub.Subset)}</span></div><div class="cpars">${parallels(c, v.product).map((x) => {
      const st = x.run === 1 && !x.na ? slotState(c, x.p) : null, gone = st && st !== 'live';
      const base = x.exc && x.p.Print_Run && x.p.Print_Run !== x.run ? `<s aria-hidden="true">/${x.p.Print_Run}</s>` : '';
      const run = x.na ? '—' : x.run ? `/${x.run}` : '—';
      const name = esc(!x.na && x.exc && x.label && !/\/\d+$/.test(x.label) ? x.label : x.p.Parallel);
      // A parallel this card lacks shows only the subset's run, struck through (a dash when the parallel is unnumbered).
      const runHtml = x.na ? (x.p.Print_Run ? `<s aria-hidden="true">/${x.p.Print_Run}</s><span class="vh">none</span>` : '<b aria-hidden="true">—</b><span class="vh">none</span>') : `${base}<b>${run}</b>`;
      const inner = `<span>${name}</span><span class="crun">${gone ? `${SLASH[st]}<span class="vh">${STATES[st][0]}</span>` : ''}${runHtml}</span>`;
      return st && host.openOne ? `<button class="cpar${x.na ? ' na' : ''}" data-one="${c.id}:${x.p.id}" title="Show in the 1/1s tab">${inner}</button>` : `<div class="cpar${x.na ? ' na' : ''}">${inner}</div>`;
    }).join('')}</div></div>`;
  }
  // An opened card splits its section (decided Dec 18): the rows down to its row end there, its parallels stand in their
  // own outlined box the full width of the list, and the section picks up again below. The heading is the section's own
  // first part, so that it can stay in view beside every part (the styles below make it sticky).
  const narrow = matchMedia('(max-width: 820px)'), perRow = () => narrow.matches ? 1 : 2;
  function section(g, open, head, v) {
    if (!open) return `<section class="group" data-group="${esc(g.key)}">${head}</section>`;
    const n = perRow(), parts = [], panels = [];
    let rows = [];
    for (let i = 0; i < g.cards.length; i += n) {
      const row = g.cards.slice(i, i + n), here = row.filter((c) => opened(c, g, v));
      rows.push(...row);
      if (here.length) { parts.push(rows); panels.push(here); rows = []; }
    }
    if (rows.length) { parts.push(rows); panels.push([]); }
    const html = parts.map((list, i) => `<div class="gpart${i ? '' : ' first'}"><div class="cards">${list.map((c) => cardRow(c, g, v)).join('')}</div></div>` + panels[i].map((c) => cardPanel(c, v)).join('')).join('');
    return `<section class="group gsplit" data-group="${esc(g.key)}">${head}${html}</section>`;
  }
  const heading = (key, open, inside, extra = '') => `<div class="ghwrap"><button class="ghead" data-gkey="${esc(key)}" aria-expanded="${open}"><span class="chev">${CHEV}</span>${inside}</button>${extra}</div>`;
  // What opens a page, wherever there's one: a blue stripe with a chevron at the end of an open heading (owner, Dec 22).
  const GO = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M4.2 2 8.2 6l-4 4" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const openButton = (to, name) => `<button class="gstripe" data-gvopen="${esc(to)}" aria-label="Open ${esc(name)}" title="Open">${GO}</button>`;

  // ---------- a group's numbers ----------
  const pct = (x) => x === 0 ? '0%' : x < 0.001 ? '<0.1%' : (x * 100).toFixed(1) + '%';
  function tally(cards, product) {
    const t = { cards: cards.length, autos: 0, mem: 0, hits: 0, ones: 0, live: 0 };
    for (const c of cards) { if (c.sub.Autograph) t.autos++; if (c.sub.Memorabilia) t.mem++; if (c.sub.SSP) t.hits++; for (const p of c.ones.filter(inside(product))) { t.ones++; if (slotState(c, p) === 'live') t.live++; } }
    return t;
  }
  // A group's counts that also filter its cards, one at a time: key, icon, count, [number, words], which cards.
  const FIGS = [['autos', 'auto', (t) => t.autos, (t) => [t.autos, t.autos === 1 ? 'auto' : 'autos'], (c) => c.sub.Autograph], ['mem', 'relic', (t) => t.mem, (t) => [t.mem, t.mem === 1 ? 'relic' : 'relics'], (c) => c.sub.Memorabilia],
    ['hits', 'case', (t) => t.hits, (t) => [t.hits, t.hits === 1 ? 'case hit' : 'case hits'], (c) => c.sub.SSP],
    ['ones', 'ones', (t) => t.live, (t) => [t.live, `<i class="wlg">of ${t.ones} 1/1s live</i><i class="wsm">live 1/1${t.live === 1 ? '' : 's'}</i>`], (c, product) => c.ones.filter(inside(product)).some((p) => slotState(c, p) === 'live')]];
  const cardLine = (t) => [plural(t.cards, 'card'), t.autos && plural(t.autos, 'auto'), t.hits && plural(t.hits, 'case hit')].filter(Boolean).join(' · ');
  const onesLine = (t) => t.ones ? `${t.live} of ${t.ones} 1/1s live` : '';
  const dot = (color) => (size) => `<i class="gdotc" style="width:${size}px;height:${size}px;background:${esc(color)}" aria-hidden="true"></i>`;
  // The cards in some products, and in one of a list of groups.
  const cardsIn = (test, product) => host.cards().filter((c) => test(c) && (!product || !product.size || (host.parsBySubset().get(c.Subset) || []).some(inside(product))));

  // A team: its rank order is the Breakdown's, and so are its numbers and its players'.
  const rows = (kind) => { const s = host.stats(); return SetStats.rankRows(s.model, kind, s.model.hasValue ? 'value' : 'cards'); };
  // A player's team: her own, or for one seen only on shared cards, the first of her first card's.
  function homeOf(name) { const t = host.homes().get(name); if (t) return t; const c = host.cards().find((x) => x.playerNames.includes(name)); return (c && c.baseTeams[0]) || ''; }
  function teamSpec(id) {
    const s = host.stats(), teams = rows('team'), me = teams.find((r) => r.name === id); if (!me) return null;
    const fig = (r) => s.model.hasValue ? pct(r.share) : String(Math.round(r.value));
    return { label: 'Teams', items: teams.map((r) => ({ id: r.name, name: r.name, mark: dot(host.color(r.name)), figure: fig(r) })), id, name: id, mark: dot(host.color(id)),
      nums: s.model.hasValue ? [[fig(me), `of value${s.name ? ` in ${s.name}` : ''}`]] : [], players: rows('player').filter((r) => homeOf(r.name) === id).map((r) => ({ name: r.name, figure: s.model.hasValue ? fig(r) : '' })),
      cards: cardsIn((c) => c.baseTeams.includes(id), s.product), product: s.product, team: true };
  }

  // The chosen watchlist, as if it were its own team. Its numbers are the whole set's.
  function listSpec() {
    const l = Watch.current(); if (!l) { const none = Watch.noneHtml(); return none ? { none } : null; }
    const s = Watch.summary(l), mark = (x) => (size, on) => Watch.icon(x, size, on ? '#fff' : '');
    const players = s.here.map((n) => ({ name: n, v: Watch.share(n), n: s.cards.filter((c) => c.playerNames.includes(n)).length })).sort((a, b) => b.v - a.v || b.n - a.n || a.name.localeCompare(b.name));
    return { label: 'Lists', items: Watch.lists().map((x) => { const y = Watch.summary(x); return { id: x.id, name: x.name, mark: mark(x), figure: y.figure || y.cards.length, off: !Watch.live().includes(x), attr: `data-wlpick="${esc(x.id)}"`, live: true }; }), tools: Watch.tools(), sorting: Watch.sorting() ? Watch.sortHtml() : '',
      id: l.id, name: l.name, mark: mark(l), live: true, nums: s.figure ? [[s.figure, 'of value']] : [], count: Watch.who(l, s), players: players.map((p) => ({ name: p.name, figure: p.v == null ? '' : pct(p.v) })), cards: s.cards, except: l.id,
      action: `<span class="wact">${Watch.switchHtml(l)}<button class="btn" id="wledit">Edit list</button></span>`, head: Watch.editing() ? Watch.editorHtml(l) : '' };
  }

  // A player: her value and rank, then her cards by kind. Beside her is what she was opened from (owner, Dec 22): a team's
  // players, a watchlist's, or a filtered list's without a heading. From anywhere else, only her.
  function source(all, id) {
    const f = P.at.src || {}, l = f.kind === 'list' && Watch.lists().find((x) => x.id === f.id), here = new Set(l ? Watch.summary(l).here : f.names || []);
    return { label: f.kind === 'team' ? f.id : l ? l.name : '', items: all.filter((r) => r.name === id || (f.kind === 'team' ? homeOf(r.name) === f.id : here.has(r.name))) };
  }
  const KINDS = [['Autograph', 'Autographs'], ['Memorabilia', 'Memorabilia'], ['SSP', 'Case hits'], ['Insert', 'Inserts']], ORDER = ['Base', 'Inserts', 'Case hits', 'Autographs', 'Memorabilia'];
  const kindOf = (c) => (KINDS.find(([f]) => c.sub[f]) || [0, 'Base'])[1];
  function playerSpec(id) {
    const s = host.stats(), all = Ranks.ranked(rows('player')), me = all.find((r) => r.name === id); if (!me) return null;
    const value = s.model.hasValue, fig = (r) => value ? pct(r.share) : String(Math.round(r.value)), team = homeOf(id), src = source(all, id), color = (n) => dot(host.color(homeOf(n)));
    const cards = cardsIn((c) => c.playerNames.includes(id), s.product), by = new Map(ORDER.map((k) => [k, []])); for (const c of cards) by.get(kindOf(c)).push(c);
    return { label: src.label, items: src.items.map((r) => ({ id: r.name, name: r.name, mark: color(r.name), figure: fig(r) })), id, name: id, mark: color(id),
      nums: [value && [fig(me), `of value${s.name ? ` in ${s.name}` : ''}`], ['#' + me.rank, `of ${plural(all.length, 'player')}`]].filter(Boolean), count: '', sub: team, players: [], cards, product: s.product, self: id,
      groups: ORDER.filter((k) => by.get(k).length).map((k) => ({ key: 'k' + k, name: k, figure: '', cards: by.get(k).sort(cardOrder) })), action: Watch.pickHtml(id) };
  }

  // ---------- the page ----------
  const P = { fig: null, at: null, card: new Set(), in: null, closed: new Set() };
  const spec = () => { const f = P.at && ({ team: teamSpec, list: listSpec, player: playerSpec }[P.at.kind] || (host.kinds || {})[P.at.kind]); return f ? f(P.at.id) : null; };
  function open(kind, id) {
    if (window.MyTeams && MyTeams.isOpen()) MyTeams.close();
    const deeper = !P.at || P.at.kind !== kind;
    // What a player is opened from: the page she's on, else the filtered list.
    const names = !P.at && kind === 'player' && host.beside ? host.beside() : null, src = kind !== 'player' ? null : !deeper ? P.at.src : P.at ? { kind: P.at.kind, id: P.at.kind === 'list' ? Watch.current().id : P.at.id } : names ? { names } : null;
    const move = () => { P.at = { kind, id, src, from: deeper ? { kind, id } : P.at.from }; if (deeper) P.fig = null; P.card.clear(); P.closed.clear();
    host.changed(); window.scrollTo(0, 0); $('#gvback')?.focus({ preventScroll: true }); };
    // Opening one is a step the browser's Back undoes (shared/steps.js), and so is a player from her team's page. Going from
    // one team to another isn't.
    deeper ? Steps.go(move) : move();
  }
  const leave = () => { P.at = null; P.fig = null; P.card.clear(); P.closed.clear(); };
  // What's open, as plain values, and going to one of those (or to none), for shared/steps.js.
  const at = () => { if (!P.at) return null; const l = P.at.kind === 'list' && Watch.current(); return { kind: P.at.kind, id: l ? l.id : P.at.id, src: P.at.src, from: P.at.from, fig: P.fig, card: [...P.card][0] || null, in: P.in }; };
  function show(to) {
    const f = P.at && P.at.from; leave();
    if (to) { if (to.kind === 'list') Watch.choose(to.id); P.at = { kind: to.kind, id: to.id, src: to.src, from: to.from }; P.fig = to.fig || null; if (to.card) { P.card.add(to.card); P.in = to.in; } }
    host.changed();
    const by = f && [...document.querySelectorAll(`[data-gvopen="${CSS.escape(`${f.kind}:${f.id}`)}"]`)].find((x) => x.offsetParent);
    if (f || P.at) (by || $('#gvback') || document.querySelector('.tab[aria-selected="true"]'))?.focus({ preventScroll: true });
  }
  function playerTeam(name, cards) {
    const clubs = new Set(cards.filter((c) => c.baseTeams.length === 1).map((c) => c.baseTeams[0]));
    return clubs.size > 1 ? 'Multiple teams' : clubs.size ? [...clubs][0] : homeOf(name);
  }
  // Where the back link goes: the page this one was opened from, else the tab.
  function backName() {
    const b = Steps.before(), l = b && b.list;
    return !l ? host.back(P.at.kind) : l.kind === 'list' ? (Watch.lists().find((x) => x.id === l.id) || { name: 'Lists' }).name : l.kind === 'spot' ? host.back('spot') : l.id;
  }
  const backHtml = () => `<button class="back" id="gvback"><svg viewBox="0 0 9 14" aria-hidden="true"><path d="M7.5 1 1.5 7l6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg><span>${esc(backName())}</span></button>`;
  function render() {
    const el = $('#gv'), s = P.at ? spec() : null;
    if (P.at && !s) leave();
    el.hidden = !s; host.main.hidden = !!s;
    if (!s) { el.innerHTML = ''; return false; }
    if (s.none) { el.innerHTML = `${backHtml()}${s.none}`; return true; }
    const t = tally(s.cards, s.product), known = new Set(s.players.map((p) => p.name));
    const groups = s.players.map((p) => ({ key: 'p' + p.name, name: p.name, figure: p.figure, cards: s.cards.filter((c) => c.playerNames.includes(p.name)).sort(cardOrder) })).filter((g) => g.cards.length);
    // Cards with none of the group's players on them (a team card).
    const rest = s.cards.filter((c) => !c.playerNames.some((n) => known.has(n))).sort(cardOrder);
    if (!FIGS.some(([k, , n]) => k === P.fig && n(t))) P.fig = null;
    if (s.groups) groups.splice(0, groups.length, ...s.groups); else if (rest.length) groups.push({ key: 'p—', name: '—', figure: '', cards: rest });
    if (P.fig) { const ok = FIGS.find(([k]) => k === P.fig)[4]; for (const g of groups) g.cards = g.cards.filter((c) => ok(c, s.product)); groups.splice(0, groups.length, ...groups.filter((g) => g.cards.length)); }
    const isOpen = (g) => !P.closed.has(g.key);
    for (const id of P.card) if (!groups.some((g) => g.key === P.in && isOpen(g) && g.cards.some((c) => c.id === id))) P.card.delete(id);
    const v = { by: 'player', open: P.card, at: P.in, product: s.product, ones: true, plain: s.plain, self: s.self };
    const attr = (x) => x.attr || `data-gvpick="${esc(x.id)}"`, name = (x) => `<span${x.live ? ` data-wlname="${esc(x.id)}"` : ''}>${esc(x.name)}</span>`;
    const side = s.items.map((x) => `<button class="wpickl${x.off ? ' off' : ''}" ${attr(x)} aria-pressed="${x.id === s.id}">${x.mark(x.live ? 14 : 10)}${name(x)}<b>${x.figure}</b></button>`).join('');
    const tabs = s.items.map((x) => `<button ${attr(x)} aria-pressed="${x.id === s.id}">${x.mark(x.live ? 14 : 10, x.id === s.id)}${name(x)}</button>`).join('');
    const count = s.count ?? plural(s.players.length, 'player'), me = { id: s.id, name: s.name, live: s.live };
    // The numbers that only inform, large: value, rank, players, cards.
    const split = (x) => { const m = String(x).match(/^(\S+) (.*)$/); return m ? [m[1], m[2]] : [x, '']; };
    const stats = [...s.nums || [], count && split(count), split(plural(t.cards, 'card'))].filter(Boolean);
    const head = s.head || `<section class="wbox wtop" aria-label="${esc(s.name)}"><div><h2>${s.mark(s.live ? 20 : 15)}${name(me)}</h2>${s.sub ? `<div class="wsub">${esc(s.sub)}</div>` : ''}<div class="wstats">${stats.map(([n, w]) => `<div><b>${n}</b><span>${esc(w)}</span></div>`).join('')}</div></div>${s.action || ''}</section>`;
    const figs = s.head ? [] : FIGS.filter(([k, , n]) => n(t) || (k === 'ones' && t.ones)), quick = figs.length ? `<section class="wbox wquick" aria-label="Filter"><h2>Filter</h2>${figs.map(([k, i, has, w]) => { const [n, l] = w(t), inner = `<span class="wfi k-${i}">${Ranks.icon(i)}</span><b>${n}</b><span>${l}</span>`; return has(t) ? `<button class="wf1" data-gvfig="${k}" aria-pressed="${P.fig === k}">${inner}</button>` : `<div class="wf1">${inner}</div>`; }).join('')}</section>` : '';
    const wasTabs = el.querySelector('.wtabs')?.scrollLeft || 0, fresh = P.at.drawn !== s.id;
    el.innerHTML = `${backHtml()}
      <div class="gvcols"><aside class="gvrail" aria-label="${esc(s.label || 'Players')}">${s.label ? `<h2>${esc(s.label)}${s.tools || ''}</h2>` : ''}${s.sorting || side}</aside>
      <div class="gvmain${P.card.size ? ' cfocus' : ''}"><div class="wtabrow"><div class="wtabs" role="group" aria-label="${esc(s.label || 'Players')}"${s.sorting || (s.self && s.items.length < 2) ? ' hidden' : ''}>${tabs}</div>${s.tools || ''}</div>${s.sorting ? `<div class="wsort">${s.sorting}</div>` : ''}<div class="whead">${head}${quick}</div>
      ${groups.map((g) => { const n = plural(g.cards.length, 'card'), where = s.team || s.groups ? '' : playerTeam(g.name, g.cards), go = !s.groups && !s.plain && isOpen(g) && g.name !== '—';
        return section(g, isOpen(g), heading(g.key, isOpen(g), `<span class="gname"><span class="gt">${esc(g.name)}${s.plain || s.groups ? '' : Watch.marks(g.name, s.except)}</span><small>${esc(where)}${where ? ' · ' : ''}${n}</small></span>${g.figure ? `<span class="gfig">${g.figure}</span>` : ''}`, go ? openButton(`player:${g.name}`, g.name) : ''), v); }).join('')}</div></div>`;
    // On a phone, the chosen one's button is brought into view when it changes; otherwise the row stays where it was.
    const bar = el.querySelector('.wtabs'), on = bar.querySelector('[aria-pressed="true"]');
    if (fresh && on) bar.scrollLeft = on.offsetLeft - bar.offsetLeft - 12; else bar.scrollLeft = wasTabs;
    P.at.drawn = s.id;
    return true;
  }
  const cardAt = (id) => $(`#gv .group[data-group="${CSS.escape(P.in)}"] [data-card="${id}"]`);
  function closeCard() { const id = [...P.card][0]; P.card.clear(); host.changed(); cardAt(id)?.focus({ preventScroll: true }); }
  function click(e) {
    const t = e.target, is = (q) => t.closest(q);
    if (is('#gvback')) { if (!Steps.back()) show(null); return; }
    if (P.at.kind === 'list' && Watch.click(e)) return;
    // One card is open at a time and the rest fades; a click anywhere else on the page closes it first.
    if (P.card.size && is('.gvmain') && !is('.card.open, .cpanel, .wquick')) { closeCard(); return; }
    if (is('[data-gvpick]')) { const id = is('[data-gvpick]').dataset.gvpick, at = is('.gvrail') ? '.gvrail' : '.wtabs'; P.at.id = id; P.card.clear(); P.closed.clear(); host.changed(); if (window.scrollY > 300) window.scrollTo(0, 0); $(`${at} [data-gvpick="${CSS.escape(id)}"]`)?.focus({ preventScroll: true }); return; }
    if (is('[data-gkey]')) { 
      // Closed from its heading while that was held at the top: the page stays at that section.
      const b = is('[data-gkey]'), k = b.dataset.gkey, above = b.getAttribute('aria-expanded') === 'true' && b.closest('.group').getBoundingClientRect().top < 0;
      if (!P.closed.delete(k)) P.closed.add(k);
      host.changed();
      const now = $(`#gv [data-gkey="${CSS.escape(k)}"]`);
      if (above) now?.closest('.group').scrollIntoView({ block: 'start' });
      now?.focus({ preventScroll: true }); return;
    }
    if (is('[data-gvfig]')) { const k = is('[data-gvfig]').dataset.gvfig; P.fig = P.fig === k ? null : k; P.card.clear(); host.changed(); $(`#gv [data-gvfig="${k}"]`)?.focus({ preventScroll: true }); return; }
    if (is('#wlpick')) { Watch.openPick(P.at.id); return; }
    if (is('[data-one]')) { leave(); host.openOne(is('[data-one]').dataset.one); return; }
    if (is('[data-card]')) { const id = +is('[data-card]').dataset.card, opening = !P.card.has(id); P.card.clear(); P.in = is('.group').dataset.group; if (opening) P.card.add(id); host.changed(); (opening && e.detail === 0 && $('#gv .cpanel') || cardAt(id))?.focus({ preventScroll: true }); }
  }

  const STYLES = `
  /* A card row: number, name and detail, parallels. */
  .card { position: relative; break-inside: avoid; }
  .crow { position: relative; z-index: 1; width: 100%; min-height: 48px; display: grid; grid-template-columns: minmax(61px, max-content) 1fr auto; gap: 15px; align-items: center; padding: 9px 12px; border: 0; background: none; text-align: left; cursor: pointer; }
  .crow .num, .slot .num, .slabel .num { flex: none; width: 34px; height: 26px; display: grid; place-items: center; border-radius: 4px; background: #EFEDE8; color: var(--muted); font: 500 14px var(--body); font-variant-numeric: tabular-nums; } .crow .num { justify-self: center; } .slot .num:empty { background: none; }
  :is(.crow, .slot, .slabel) .num.wide { width: auto; min-width: 57px; padding: 0 5px; white-space: nowrap; } :is(.crow, .slot, .slabel) .num.long { font: 600 15px var(--cond); }
  .crow .who, .slot .who { flex: 1; min-width: 0; }
  .who strong { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-weight: 600; font-size: 15px; line-height: 1.25; }
  .who small { display: block; color: var(--muted); font-size: 13px; } .who small .gone { white-space: nowrap; } .who small .gone .slash { display: inline-block; width: 12px; height: 12px; margin-right: 4px; vertical-align: -1.5px; }
  .ktag { font: 800 11px var(--cond); letter-spacing: .08em; background: #EFEDE8; color: var(--ink); padding: 2px 6px; border-radius: 3px; } small .ktag { margin-left: 6px; }
  .pbadge { flex: none; display: inline-flex; align-items: center; gap: 5px; margin-left: auto; font: 600 14px var(--body); font-variant-numeric: tabular-nums; color: var(--ink); } .pbadge b { min-width: 2ch; text-align: right; font-weight: 600; } .pglyph { width: 17px; height: 17px; display: block; }
  .slash { width: 14px; height: 14px; flex: none; display: block; }
  .cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-auto-flow: dense; column-gap: 32px; padding: 0 20px 8px; border-top: 2px solid var(--ink); }
  /* A section: its heading, and its split around an opened card. */
  .ghwrap { position: relative; display: flex; align-items: center; gap: 8px; padding: 0 16px 0 0; } .ghwrap:has(> .gstripe) { align-items: stretch; gap: 14px; padding-right: 0; }
  .gstripe { flex: none; align-self: stretch; width: 44px; display: grid; place-items: center; padding: 0; border: 0; background: var(--accent); color: #fff; cursor: pointer; } .gstripe:hover { background: #234C76; } .gstripe svg { width: 17px; height: 17px; display: block; } .gstripe:focus-visible { outline: 2px solid #fff; outline-offset: -5px; } .ghwrap .gstripe { border-top-right-radius: 8px; }
  .ghead { flex: 1; min-width: 0; width: 100%; display: flex; align-items: center; gap: 10px; padding: 14px 6px 12px 16px; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .ghead .chev { flex: none; display: inline-grid; place-items: center; font-size: 11px; color: var(--muted); transition: transform .15s; } .ghead[aria-expanded="true"] .chev { transform: rotate(90deg); }
  .gname { min-width: 0; display: flex; flex-direction: column; } .gname small { font-size: 13px; color: var(--muted); display: flex; align-items: center; }
  .gt { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font: 800 22px/1.1 var(--cond); letter-spacing: .04em; text-transform: uppercase; color: var(--ink); } .gt .wmark .wi { width: 15px; height: 15px; }
  .gfig { flex: none; margin-left: auto; font-weight: 700; font-size: 16px; font-variant-numeric: tabular-nums; }
  /* The list button: outlined, filled on hover. Its outline is drawn inside it, so on a phone it can be 44px to tap without looking it. */
  .gopen { position: relative; flex: none; width: 32px; height: 30px; display: grid; place-items: center; padding: 0; border: 0; background: none; cursor: pointer; } button.gopen { color: var(--accent); }
  .gopen::before { content: ""; position: absolute; inset: 0; border: 1.5px solid var(--accent); border-radius: 6px; background: var(--surface); } .gopen svg { position: relative; width: 17px; height: 17px; }
  .gopen:hover { color: #fff; } .gopen:hover::before { background: var(--accent); }
  #gv .group { margin-top: 12px; border: 0; border-radius: 8px; background: var(--surface); box-shadow: 0 1px 0 #D6D2C9; overflow: visible; }
  .group.gsplit, #gv .group.gsplit { background: none; box-shadow: none; }
  .gpart { background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9; } .gpart:not(.first) { padding-top: 6px; } .gsplit .cards { border-top: 0; } .gsplit > * + * { margin-top: 10px; }
  .gsplit > .ghwrap { border-bottom: 2px solid var(--ink); border-radius: 8px 8px 0 0; background: var(--surface); } .gsplit > .gpart.first { margin-top: 0; border-radius: 0 0 8px 8px; }
  /* The opened card is tinted (decided Dec 18); only its parallels box is outlined. */
  .card.open { border-radius: 6px; background: #E6EDF5; }
  .cpanel { position: relative; padding: 14px 18px 16px; background: var(--surface); border-radius: 8px; box-shadow: 0 0 0 2px var(--accent); } .cph { font-weight: 600; margin-bottom: 6px; } .cph span { font-weight: 400; color: var(--muted); }
  .cpars { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); column-gap: 24px; font-size: 13px; color: var(--muted); }
  .cpar { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 4px 0; border: 0; border-bottom: 1px dashed #E4E0D8; background: none; font: inherit; color: inherit; text-align: left; } button.cpar { cursor: pointer; } button.cpar:hover { color: var(--ink); } .cpar.na > span:first-child { text-decoration: line-through; }
  .crun { display: inline-flex; align-items: center; gap: 6px; } .crun b { color: var(--ink); font-weight: 600; } .crun s { color: #6F6A61; }
  .cfocus .group:not(.gsplit), .cfocus .gsplit > .ghwrap > *, .cfocus .card:not(.open) { opacity: .85; filter: grayscale(1); transition: opacity .15s; }
  .cfocus { cursor: pointer; } .cfocus .card.open, .cfocus .cpanel { cursor: auto; } .cfocus .card:not(.open) .crow { color: var(--muted); } .cfocus .card:not(.open) .num { color: var(--ink); }
  /* The page. */
  .back { display: inline-flex; align-items: center; gap: 8px; margin: 12px 0 -8px; padding: 4px 6px 4px 0; border: 0; background: none; color: var(--accent); font: 600 15px var(--body); cursor: pointer; } .back:hover span { text-decoration: underline; } .back svg { width: 9px; height: 14px; }
  .gvcols { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 28px; align-items: start; padding-top: 18px; }
  .gvrail { padding: 12px 0; } .gvrail h2 { margin: 0 0 4px; font: 800 15px var(--cond); letter-spacing: .08em; text-transform: uppercase; } .gvrail > .btn { margin-top: 10px; }
  .wpickl { width: 100%; display: flex; align-items: center; gap: 9px; margin: 2px 0; padding: 8px 10px; border: 0; border-radius: 6px; background: none; color: var(--ink); font-size: 15px; text-align: left; cursor: pointer; } .wpickl span { flex: 1; min-width: 0; overflow-wrap: anywhere; } .wpickl b { font-weight: 400; font-size: 14px; color: var(--muted); font-variant-numeric: tabular-nums; } .wpickl:hover { background: rgba(255,255,255,.6); } .wpickl[aria-pressed="true"] { background: var(--surface); font-weight: 700; box-shadow: 0 1px 0 #D6D2C9; } .wpickl.off .wi { opacity: .45; }
  .gdotc { flex: none; display: inline-block; border-radius: 50%; box-shadow: inset 0 0 0 1px rgba(0,0,0,.18); }
  .gvrail h2:has(.gopen) { display: flex; align-items: center; justify-content: space-between; } .gvrail h2:has(.gopen) { margin-bottom: 8px; } .gvrail h2 .wgo { margin: -8px 0 0; }
  .wtabrow, .wsort { display: none; }
  .wbox { background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9; margin-bottom: 14px; } .wtop { display: flex; align-items: flex-end; gap: 12px 36px; padding: 18px 20px; } .wtop h2 { display: flex; align-items: center; gap: 9px; margin: 0; font: 800 26px/1.1 var(--cond); text-transform: uppercase; letter-spacing: .04em; overflow-wrap: anywhere; }
  .wsub { margin-top: 4px; font-size: 15px; color: var(--muted); }
  .whead { display: flex; gap: 14px; align-items: stretch; margin-bottom: 14px; } .whead > .wbox { margin: 0; } .whead > .wbox:first-child { flex: 1; min-width: 0; }
  .wstats { display: flex; flex-wrap: wrap; gap: 8px 36px; margin-top: 12px; } .wstats b { display: block; font: 800 42px/1 var(--cond); white-space: nowrap; font-variant-numeric: tabular-nums; } .wstats span { display: block; margin-top: 4px; font-size: 14px; color: var(--muted); } .whead .wtop { align-items: flex-start; } .whead .wtop .btn { align-self: flex-end; } .wf1 i { font-style: normal; } .wsm { display: none; }
  .wquick { flex: none; width: 236px; padding: 14px 10px 10px; } .wquick h2 { margin: 0 8px 4px; font: 800 15px var(--cond); letter-spacing: .08em; text-transform: uppercase; }
  .wf1 { width: 100%; min-height: 40px; display: grid; grid-template-columns: 26px 26px 1fr; align-items: center; gap: 8px; padding: 4px 8px; border: 0; border-radius: 6px; background: none; color: var(--ink); font-size: 15px; text-align: left; } button.wf1 { cursor: pointer; } .wf1 b { font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; } .wf1 > span:last-child { color: var(--muted); } button.wf1:hover { background: #F3F1EC; }
  .wfi { --kb: var(--surface); display: grid; place-items: center; width: 26px; height: 26px; border-radius: 5px; border: 1.5px solid #8A857A; background: var(--kb); color: var(--muted); } .wfi svg { width: 17px; height: 17px; } .wfi .cut { fill: none; stroke: var(--kb); }
  .wf1[aria-pressed="true"] { background: #EAF0F7; } .wf1[aria-pressed="true"] :is(b, span:last-child) { color: var(--accent); font-weight: 600; } .wf1[aria-pressed="true"] .wfi { --kb: var(--accent); border-color: var(--accent); color: #fff; }
  @media (max-width: 820px) { .whead { display: block; } .wstats { gap: 8px 28px; } .wstats b { font-size: 38px; } .wstats:has(> :nth-child(4)) { gap: 8px 20px; } .wstats:has(> :nth-child(4)) b { font-size: 30px; } .whead > .wbox + .wbox { margin-top: 10px; } .wquick { width: auto; display: flex; flex-wrap: wrap; padding: 6px; } .wquick h2 { display: none; } .wf1 { flex: 1 0 30%; width: auto; min-height: 56px; align-content: center; grid-template-columns: 26px 1fr; gap: 0 8px; padding: 6px 8px; } .wf1 .wfi { grid-row: 1 / 3; } .wf1 b { text-align: left; line-height: 1.2; } .wf1 > span:last-child { font-size: 13px; line-height: 1.2; white-space: nowrap; } .wlg { display: none; } .wsm { display: inline; } }
  .wlnone { display: inline-flex; gap: 10px; } .wtop .btn { margin-left: auto; white-space: nowrap; } .wact { display: flex; align-items: center; gap: 16px; margin-left: auto; } .wact .btn { margin-left: 0; }
  #gv .btn:not(.ghost):not(.dark):not(.wred) { border-color: var(--ink); }
  @media (max-width: 1000px) { .cpars { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 820px) {
    .cards { grid-template-columns: 1fr; padding: 0 14px 6px; } .cpars { grid-template-columns: 1fr 1fr; } button.cpar { min-height: 44px; } .ghwrap { padding-right: 8px; } .gopen { width: 44px; height: 44px; } .gopen::before { inset: 5px 3px; } .gstripe { width: 48px; }
    .back { min-height: 44px; margin: 4px 0 -6px; } .gvcols { display: block; padding-top: 12px; } .gvrail { display: none; }
    .wsort { display: block; margin-bottom: 12px; padding: 6px 12px 12px; background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9; } .wsort .btn { min-height: 44px; margin-top: 8px; }
    .wtabrow .wgo { flex: none; gap: 0; } .wtabrow { display: flex; align-items: center; gap: 4px; margin-bottom: 12px; } .wtabrow:has(> [hidden]) { display: none; } .wtabs { flex: 1; min-width: 0; display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none; } .wtabs button:not(.gopen) { flex: none; display: inline-flex; align-items: center; gap: 7px; height: 44px; min-width: 44px; justify-content: center; padding: 0 14px; border: 1px solid #D6D2C9; border-radius: 22px; background: var(--surface); color: var(--ink); font-size: 14px; font-weight: 600; cursor: pointer; } .wtabs button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
    .wtop { flex-wrap: wrap; padding: 16px; } .wtop > div { flex: 1 0 100%; } .wtop .btn { min-height: 44px; }
  }
  @media (max-width: 600px) { .crow { grid-template-columns: minmax(54px, max-content) 1fr auto; gap: 14px; } }
  /* An open section's heading stays under the toolbar while any of the section is on screen, or at the top of a team's,
     player's or watchlist's page, which has no toolbar. --stick-h is the toolbar (0 while it's hidden) and 8px more. The page's color fills its corners, so that rows passing behind don't show there. */
  :is(#list, #gv) .group:has(> .slots, > .gpart) > .ghwrap { position: sticky; top: calc(var(--stick-h, 8px) - 8px); z-index: 3; border-bottom: 2px solid var(--ink); background: var(--bg); }
  :is(#list, #gv) .group:has(> .slots, > .gpart) > .ghwrap::before { content: ""; position: absolute; inset: 0; z-index: -1; border-radius: 8px 8px 0 0; background: var(--surface); }
  /* What's reached with Tab stops below that heading too. */
  :is(#list, #gv) :is(.card, .slot, .cpanel), :is(#list, #gv) :is(.card, .slot, .cpanel) button { scroll-margin-top: calc(var(--stick-h, 0px) + 76px); }
  #gv[hidden], #gv + [hidden] { display: none !important; }`;
  function injectStyles() { if (document.getElementById('gv-styles')) return; const s = document.createElement('style'); s.id = 'gv-styles'; s.textContent = STYLES; document.head.appendChild(s); }

  function mount(h) {
    host = h; injectStyles();
    if (!$('#rainbow')) document.body.insertAdjacentHTML('afterbegin', '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><linearGradient id="rainbow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FF5E7E"/><stop offset=".25" stop-color="#FFB547"/><stop offset=".5" stop-color="#5EE6A8"/><stop offset=".75" stop-color="#5AB8FF"/><stop offset="1" stop-color="#B07CFF"/></linearGradient></defs></svg>');
    if ($('#gv')) return;
    const el = document.createElement('div'); el.id = 'gv'; el.hidden = true; host.main.before(el);
    el.addEventListener('click', click);
    for (const k of ['input', 'change', 'keydown']) el.addEventListener(k, (e) => { if (P.at && P.at.kind === 'list') Watch[k](e); });
    // A link to a page is handled before the list it sits in, where a click may select or open something.
    document.addEventListener('click', (e) => {
      const b = e.target.closest && e.target.closest('[data-gvopen]');
      // While an opened card fades the rest of its list, a click there closes it first.
      if (b && b.closest('.cfocus')) return;
      if (b) { e.preventDefault(); e.stopPropagation(); const [, kind, id] = b.dataset.gvopen.match(/^(\w+):(.*)$/s); kind === 'list' ? Watch.open(id) : open(kind, id); return; }
    }, true);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && P.at && P.card.size && !MyTeams.isOpen() && !Nav.menuOpen()) closeCard(); });
    narrow.addEventListener('change', () => { if (P.at && P.card.size) host.changed(); });
  }
  injectStyles();
  window.GroupView = { mount, open, leave, at, show, render, isOpen: () => !!P.at, prepare, cardOrder, tagsOf, slotState, STATES, SLASH, inside, parallels, numBox, markedName, section, heading, openButton, tally, cardLine, onesLine, cardsIn, dot, pct, homeOf, GO, PGLYPH, PGLYPH_CUSTOM };
})();
