// Teams, players and spots ranked: a grid of cards, each opening to its players, or a sortable table of players. The
// Breakdown ranks by value, Break by cost, and a running break sells from the same cards; what differs is passed in.
//
//   Ranks.teams(el, h) / Ranks.players(el, h)   draw a list into el; each returns how many are shown (0: draws nothing)
//     h.teams, h.players   stats rows in display order (shared/stats.js rankRows, plus rank); h.home(player) → her team
//     h.q, h.pins, h.open  the search text, the pinned players, and the names opened (a Set, pruned to what's shown)
//     h.what               what a card is called: 'teams' or 'spots'
//     h.big(r, kind), h.side(r, kind), h.fig(r, kind), h.said(r, kind)   the main number, the small one beside it, the one
//                          beside a player, and how a screen reader hears it; kind is 'team' or 'player'
//     h.color(name), h.label(name) → { name, rest }, h.mark(player), h.tag(name)   color, shown name, icons, "Custom"
//     h.player(name)       (optional) the button at the end of a player's row that opens her page; the whole row does too
//     h.link(name)         the button that opens its list; h.counts: true for the cards' counts line
//     h.select             { spots, players } (Sets) while spots are being selected, else null
//     for the table: h.sort, h.sorts, h.kinds, h.rookies, and h.spots when its rows are a break's: { custom(name) → is
//     it a custom spot, team(name) }; h.cost: true when the numbers are costs; h.value: (optional) that column's heading
//   Ranks.playerButton(name) → for h.player; Ranks.reveal() after opening a card: scrolls its players into view
//   Ranks.card({ … }), Ranks.panel({ … })       one card, and one opened list of players, from plain values
//   Ranks.badges(full) → a player's card-type badges, as HTML
(function () {
  const { esc, int, pct, icons } = Page;
  const plural = (n, w) => `${int(n)} ${w}${Math.round(n) === 1 ? '' : 's'}`;
  const live = (t) => t.ones.all - t.ones.pulled - t.ones.off;

  // Card-type badges (decided Dec 18): autographs (pen nib), relics (kit), case hits (gem), live 1/1s (a card marked 1).
  // An auto-relic counts as both. Each badge reads "3 autographs" to screen readers and on hover.
  const BADGE_ICONS = {
    auto: '<path fill="currentColor" d="M12 2.5 6.5 9l1.8 8.5h7.4L17.5 9z"/><path class="cut" stroke-width="1.6" stroke-linecap="round" d="M12 12v5.5"/><circle cx="12" cy="10.2" r="1.5" style="fill:var(--kb)"/><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M8.5 21h7"/>',
    relic: '<path fill="currentColor" d="M8.6 3.5 4 6l1.8 3.7 2-1V20.5h8.4V8.7l2 1L20 6l-4.6-2.5c-.6 1.4-1.9 2.2-3.4 2.2s-2.8-.8-3.4-2.2z"/>',
    case: '<path fill="currentColor" d="M7 4h10l4 5-9 11L3 9z"/><path class="cut" stroke-width="1.4" stroke-linejoin="round" d="M3 9h18M10 4 8.6 9 12 20l3.4-11L14 4"/>',
    ones: '<rect fill="currentColor" x="5" y="3" width="14" height="18" rx="2.5"/><path class="cut" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="M10 9.2 12.6 7.5v9.5M10.2 17h4.8"/>',
  };
  const BADGE_NAMES = { auto: ['autograph', 'autographs'], relic: ['relic', 'relics'], case: ['case hit', 'case hits'], ones: ['live 1/1', 'live 1/1s'] };
  function badges(t) {
    const n = { auto: Math.round(t.autos), relic: Math.round(t.mem), case: Math.round(t.hits), ones: Math.round(live(t)) };
    return Object.keys(BADGE_ICONS).filter((k) => n[k] > 0).map((k) => {
      const said = `${n[k]} ${BADGE_NAMES[k][n[k] === 1 ? 0 : 1]}`;
      return `<span class="tbadge k-${k}" title="${said}"><span aria-hidden="true">${n[k]}</span><svg viewBox="0 0 24 24" aria-hidden="true">${BADGE_ICONS[k]}</svg><span class="vh">${said}</span></span>`;
    }).join('');
  }
  const counts = (t) => `${plural(t.cards, 'card')} · ${plural(t.autos, 'auto')} · ${plural(t.hits, 'case hit')}<br>${int(live(t))} of ${int(t.ones.all)} 1/1s live`;
  const check = (attr, name, label, on) => `<input type="checkbox" class="ck" ${attr}="${esc(name)}" aria-label="Select ${esc(label)}"${on ? ' checked' : ''}>`;

  // A card: a color rule, rank and name, the number, its top 3 players, a counts line, and "N players", which opens them
  // in a full-width panel under its row. name: { name, rest }; figure: the number's row, as HTML; top: [[name, figure]], as
  // HTML; key: what the players button carries; attrs: the card's own data attribute.
  function card(c) {
    return `<article class="tcard group${c.open ? ' open' : ''}${c.on ? ' sel' : ''}${c.some ? ' some' : ''}" ${c.attrs} aria-label="${esc(c.said)}">
        <span class="trule" style="background:${esc(c.color)}" aria-hidden="true"></span>
        <div class="thead">${c.rank != null && c.rank !== '' ? `<span class="trank">${c.rank}</span>` : ''}<h2>${esc(c.name.name)}${c.name.rest ? ` <span class="rest">${esc(c.name.rest)}</span>` : ''}</h2>${c.check || ''}</div>
        <div class="tfig">${c.figure}</div>
        <div class="ttop">${c.top.slice(0, 3).map(([n, f]) => `<div class="tp"><span>${n}</span><span>${f}</span></div>`).join('')}</div>
        ${c.note || ''}${c.counts ? `<div class="tfoot">${c.counts}</div>` : ''}
        <button class="tmore" data-toggle="${esc(c.key)}" aria-expanded="${!!c.open}"${c.forced ? ' aria-disabled="true"' : ''}><span>${plural(c.players, 'player')}${c.some ? ` · <b class="tsome">${c.some} selected</b>` : ''}</span><span class="chev">${icons.chev}</span></button></article>`;
  }
  // The players in an opened card or row: [{ name, mark, badges, figure, check }], all but the name as HTML.
  function panel({ name, players, link = '' }) {
    return `<section class="tpanel" aria-label="${esc(name)} players"><h3><span>${esc(name)} · ${plural(players.length, 'player')}</span>${link}</h3><div class="tpl">${players.map((p) => `<div class="tp">${p.check || ''}<div class="tpn"><span class="pname">${esc(p.name)}${p.mark || ''}</span>${p.badges ? `<span class="tbadges">${p.badges}</span>` : ''}</div><b>${p.figure}</b></div>`).join('') || '<div class="tp"><span>0 players</span></div>'}</div></section>`;
  }
  const full = (l) => l.rest ? `${l.name} ${l.rest}` : l.name;
  const panelOf = (h, name, list) => panel({ name: full(h.label(name)), link: h.select ? '' : h.link(name),
    players: list.map((p) => ({ name: p.name, mark: h.mark(p.name), badges: badges(p.full), figure: h.fig(p, 'player'), check: h.select ? check('data-selplayer', p.name, p.name, h.select.players.has(p.name) || h.select.spots.has(name)) : '' })) });
  const byHome = (h) => { const m = new Map(); for (const p of h.players) { const t = h.home(p.name); if (!m.has(t)) m.set(t, []); m.get(t).push(p); } return m; };

  // Grouped by team: a grid of cards (decided Dec 17). A search or a pin leaves only the cards it matches, opened to the
  // players it matches.
  function teams(el, h) {
    const members = byHome(h), q = MyTeams.norm(h.q), shown = [];
    for (const t of h.teams) {
      const all = members.get(t.name) || [];
      let list = all, forced = false;
      if (h.pins.size) { list = all.filter((p) => h.pins.has(p.name)); if (!list.length) continue; forced = true; }
      else if (q && !MyTeams.norm(t.name).includes(q)) { list = all.filter((p) => MyTeams.norm(p.name).includes(q)); if (!list.length) continue; forced = true; }
      shown.push({ t, all, list, forced, open: forced || h.open.has(t.name) });
    }
    for (const n of h.open) if (!shown.some((x) => x.t.name === n)) h.open.delete(n);
    el.classList.toggle('tfocus', h.open.size > 0 && !h.pins.size && !h.q);
    if (shown.length) el.innerHTML = `<div class="tgrid">${shown.map(({ t, all, list, open, forced }) => {
      const on = !!h.select && h.select.spots.has(t.name), some = h.select && !on ? all.filter((p) => h.select.players.has(p.name)).length : 0, name = h.label(t.name), side = h.side(t, 'team');
      return card({ attrs: `data-group="${esc(t.name)}"`, said: `${full(name)}: ${h.said(t, 'team')}${t.rank === '' ? '' : `, rank ${t.rank} of ${h.teams.length} ${h.what}`}`, color: h.color(t.name), rank: t.rank, name,
        check: h.select ? check('data-selspot', t.name, full(name), on) : '', figure: `<b>${h.big(t, 'team')}</b>${h.tag(t.name)}${side ? `<span>${side}</span>` : ''}`,
        top: (forced ? list : all).map((p) => [esc(p.name) + h.mark(p.name), h.fig(p, 'player')]), counts: h.counts ? counts(t.full) : '', key: t.name, players: all.length, open, forced, on, some })
        + (open ? panelOf(h, t.name, list) : '');
    }).join('')}</div>`;
    return shown.length;
  }

  // Grouped by player: a sortable table (design B, owner, Dec 18). One column per number, the card-type icons as column
  // heads; clicking a head sorts by it, as Sort by does (both stay in step). Ranks follow the sort. In a player break the
  // rows are its spots: a player each, and the custom spots, which open to their players. There the Players column names
  // the one player, or counts a custom spot's, in place of Team (owner, Dec 21).
  function players(el, h) {
    const kind = h.spots ? 'team' : 'player', list = h.spots ? h.teams : h.players, members = h.spots ? byHome(h) : new Map();
    const q = MyTeams.norm(h.q), has = (x) => MyTeams.norm(x).includes(q), inside = (p) => h.spots && h.spots.custom(p.name) ? (members.get(p.name) || []).map((x) => x.name) : [];
    const shown = list.filter((p) => h.pins.size ? h.pins.has(p.name) || inside(p).some((n) => h.pins.has(n)) : !q || has(p.name) || has(h.spots ? h.spots.team(p.name) : h.home(p.name)) || inside(p).some(has));
    el.classList.remove('tfocus');
    for (const n of h.open) if (h.spots && !shown.some((p) => p.name === n && h.spots.custom(n))) h.open.delete(n);
    if (!shown.length) return 0;
    const cols = [['autos', 'auto', 'Autographs', (t) => t.autos], ['mem', 'relic', 'Relics', (t) => t.mem], ['hits', 'case', 'Case hits', (t) => t.hits], ['ones', 'ones', 'Live 1/1s', live]].filter(([key]) => !h.kinds || h.kinds[key]);
    const th = (key, label, cls, aria) => {
      const on = h.sort === key, sort = on ? ` aria-sort="${key === 'name' ? 'ascending' : 'descending'}"` : '';
      const inner = h.sorts.includes(key) ? `<button class="psort${on ? ' on' : ''}" data-psort="${key}"${aria ? ` aria-label="${aria}" title="${aria}"` : ''}>${label}${on ? `<span class="psar" aria-hidden="true">${key === 'name' ? '▴' : '▾'}</span>` : ''}</button>`
        : aria ? `<span title="${aria}" aria-label="${aria}" role="img">${label}</span>` : label;
      return `<th scope="col" class="${cls}"${sort}>${inner}</th>`;
    };
    const head = (h.select ? '<td class="c-ck"></td>' : '') + '<th scope="col" class="c-rank"><span aria-hidden="true">#</span><span class="vh">Rank</span></th>' + th('name', h.spots ? 'Spot' : 'Player', 'c-name') + th('', h.spots ? 'Players' : 'Team', 'c-team')
      + th('value', h.value || (h.cost ? 'Price' : 'Value'), 'c-num c-val') + th('cards', 'Cards', 'c-num c-cards')
      + cols.map(([key, k, name]) => th(key, `<span class="ksq k-${k}"><svg viewBox="0 0 24 24" aria-hidden="true">${BADGE_ICONS[k]}</svg></span>`, `c-k k-${k}`, name)).join('') + (h.player ? '<td class="c-go"></td>' : '');
    el.innerHTML = `<table class="ptable"><thead><tr>${head}</tr></thead><tbody>${shown.map((p) => {
      const custom = !!h.spots && h.spots.custom(p.name), names = inside(p), n = names.length, open = custom && h.open.has(p.name), on = !!h.select && h.select.spots.has(p.name);
      const where = custom ? `<button class="pmore" data-toggle="${esc(p.name)}" aria-expanded="${open}" aria-label="${esc(p.name)}: ${plural(n, 'player')}">${n === 1 ? esc(names[0]) : `${n} players`}<span class="chev">${icons.chev}</span></button>` : esc(h.spots ? p.name : h.home(p.name));
      return `<tr class="prow2 group${on ? ' sel' : ''}" data-group="${esc(p.name)}">
        ${h.select ? `<td class="c-ck">${check('data-selspot', p.name, full(h.label(p.name)), on)}</td>` : ''}<td class="c-rank trank">${p.rank}</td>
        <th scope="row" class="c-name"><b class="pn">${esc(p.name)}</b>${h.mark(p.name)}${h.tag(p.name)}${!custom && h.rookies && h.rookies.has(p.name) ? '<abbr class="rc" title="Rookie">RC</abbr>' : ''}${custom || !h.spots ? `<span class="pt pt-m">${where}</span>` : ''}</th>
        <td class="c-team pt">${where}</td>
        <td class="c-num c-val pf">${h.cost ? `${h.fig(p, kind)} <small>${pct(p.share)}</small>` : pct(p.share)}</td>
        <td class="c-num c-cards">${int(p.full.cards)}</td>
        ${cols.map(([, k, , of]) => `<td class="c-k k-${k}">${Math.round(of(p.full)) || ''}</td>`).join('')}${h.player ? `<td class="c-go">${h.player(p.name)}</td>` : ''}</tr>${open ? `<tr class="pxrow"><td colspan="${5 + cols.length + (h.select ? 1 : 0)}">${panelOf(h, p.name, members.get(p.name) || [])}</td></tr>` : ''}`;
    }).join('')}</tbody></table>`;
    return shown.length;
  }

  // Opens a player's page, at the end of her row.
  const playerButton = (name) => `<button class="pgo" data-gvopen="player:${esc(name)}" aria-label="Open ${esc(name)}" title="Open">${GroupView.GO}</button>`;
  // After a card opens: scroll just enough to see its players, without losing the card.
  function reveal() {
    const p = document.querySelector('#list .tpanel, #list .pxrow'), c = p && document.querySelector('#list .tcard.open, #list tr:has(+ .pxrow)'); if (!p || !c) return;
    const bar = document.querySelector('#toolbar'), top = (bar && bar.offsetParent ? bar.offsetHeight + (parseFloat(getComputedStyle(bar).top) || 0) : 0) + 8;
    const by = Math.min(p.getBoundingClientRect().bottom - innerHeight + 12, c.getBoundingClientRect().top - top);
    if (by > 0) window.scrollBy({ top: by, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  // Rows from shared/stats.js, ranked: equal numbers share a rank (1, 2, 2, 4).
  function ranked(list) {
    let prev = null;
    return list.map((r, i) => { const same = prev && Math.abs(prev.share - r.share) < 1e-9 && prev.value === r.value; prev = { ...r, rank: same ? prev.rank : i + 1 }; return prev; });
  }

  const STYLES = `
  .tgrid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; grid-auto-flow: dense; margin-top: 6px; }
  .tcard { position: relative; display: flex; flex-direction: column; background: var(--surface); border-radius: 8px; overflow: hidden; box-shadow: 0 1px 0 #D6D2C9, 0 4px 12px rgba(0,0,0,.05); }
  .tcard.open { box-shadow: 0 0 0 2px var(--accent); }
  .trule { height: 5px; box-shadow: inset 0 -1px 0 rgba(0,0,0,.08); }
  .thead { display: flex; align-items: baseline; gap: 8px; padding: 12px 14px 0; min-width: 0; }
  .thead h2 { margin: 0; min-width: 0; font: 700 18px var(--cond); text-transform: uppercase; letter-spacing: .02em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  /* "Washington Spirit - Others" wraps, so neither part is cut off. */
  .thead h2:has(.rest) { white-space: normal; line-height: 1.15; } .thead .rest { white-space: nowrap; } .thead:has(.rest) .ck { align-self: flex-start; }
  .trank { font: 700 15px var(--cond); color: var(--muted); }
  .tfig { display: flex; align-items: baseline; justify-content: space-between; padding: 6px 14px 0; }
  .tfig b { font: 800 34px/1 var(--cond); font-variant-numeric: tabular-nums; } .tfig b small { font: 500 14px var(--body); color: var(--muted); }
  .tfig > span { font-size: 14px; color: var(--muted); }
  .ttop { padding: 10px 14px 10px; }
  .tp { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; line-height: 1.5; } .tp > span:first-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .ttop .tp > span:last-child { color: var(--muted); }
  /* A break's cards leave the counts to the spot's list (owner, Dec 22). */
  .ttop + .tmore, .rnotet + .tmore { margin-top: auto; }
  .tfoot { margin-top: auto; padding: 9px 14px 11px; border-top: 1px solid #EFEDE8; font-size: 12px; color: var(--muted); line-height: 1.5; }
  .tmore { display: flex; align-items: center; justify-content: space-between; height: 38px; padding: 0 14px; border: 0; border-top: 1px solid #EFEDE8; background: none; font-size: 13px; font-weight: 600; cursor: pointer; }
  .tmore .chev { transform: rotate(90deg); transition: transform .15s; } .tmore[aria-expanded="true"] .chev { transform: rotate(-90deg); }
  .tmore[aria-expanded="true"] { background: var(--accent); color: #fff; }
  #list.tfocus .tcard:not(.open) { opacity: .85; filter: grayscale(1); transition: opacity .15s; } #list.tfocus { cursor: pointer; } #list.tfocus .tcard.open, #list.tfocus .tpanel { cursor: auto; }
  .tpanel { grid-column: 1 / -1; background: var(--surface); border-radius: 8px; box-shadow: 0 0 0 2px var(--accent); overflow: hidden; } .tpanel .tpl { padding: 8px 18px 14px; }
  .tpanel h3 { display: flex; align-items: stretch; gap: 12px; min-height: 46px; margin: 0; padding-left: 18px; border-bottom: 1px solid var(--line); font: 800 18px var(--cond); text-transform: uppercase; letter-spacing: .04em; }
  .tpl { columns: 4; column-gap: 28px; } .tpl .tp { padding: 6px 0; border-bottom: 1px solid #EFEDE8; break-inside: avoid; } .tpl .tp b { font-weight: 600; }
  /* Card-type badges under each player's name (decided Dec 18): number first, then a solid icon, in the type's color. */
  .tpl .tp { align-items: center; } .tpn { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
  .tpl .tp > .tpn > .pname { font-weight: 700; font-size: 14px; white-space: normal; overflow: visible; }
  .tbadges { display: flex; flex-wrap: wrap; gap: 5px; } .tbadges:empty { display: none; }
  .tbadge { --kb: var(--accent); display: inline-flex; align-items: center; gap: 5px; height: 22px; box-sizing: border-box; padding: 0 5px 0 7px; border-radius: 4px; background: var(--kb); color: #fff; font-size: 13px; font-weight: 700; line-height: 1; }
  .tbadge svg { width: 15px; height: 15px; flex: none; } .tbadge .cut { fill: none; stroke: var(--kb); }
  .tbadge.k-relic { --kb: var(--pitch); } .tbadge.k-case { --kb: var(--mustard); color: var(--olive); } .tbadge.k-ones { --kb: var(--olive); }
  /* An opened team or spot has the icon that opens its list (shared/group.js). */
  .tpanel h3 > span { flex: 1; align-self: center; padding: 8px 12px 8px 0; }
  .prow2 .pn { font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .prow2 .pt { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--muted); white-space: nowrap; overflow: hidden; }
  .prow2 .pf { text-align: right; font-weight: 700; } .prow2 .pf small, .prow2 .ps { font-size: 12px; color: var(--muted); font-weight: 400; } .prow2 .ps { text-align: right; }
  .tbadge { cursor: default; }
  /* Player table (design B, Dec 18) */
  .ptable { width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 10px; overflow: hidden; box-shadow: 0 0 0 1px var(--line); font-variant-numeric: tabular-nums; }
  .ptable thead th { background: var(--surface); border-bottom: 2px solid var(--ink); padding: 8px 10px; font-size: 12px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); text-align: left; white-space: nowrap; }
  .ptable td, .ptable tbody th { padding: 10px; border-bottom: 1px solid #EFEDE8; text-align: left; font-weight: 400; vertical-align: middle; }
  .ptable .c-rank { width: 40px; text-align: right; color: var(--muted); } .ptable .c-num { text-align: right; } .ptable .c-k { width: 52px; text-align: center; font-weight: 700; }
  .ptable .c-val { font-weight: 700; font-size: 16px; white-space: nowrap; } .ptable .c-val small { font-weight: 400; font-size: 12px; color: var(--muted); }
  .ptable .c-cards { color: var(--muted); } .ptable td.c-team { font-size: 14px; color: var(--muted); }
  .ptable td.k-auto { color: var(--accent); } .ptable td.k-relic { color: var(--pitch); } .ptable td.k-case { color: #7A5C00; } .ptable td.k-ones { color: var(--olive); }
  .ptable thead .c-num, .ptable thead .c-rank { text-align: right; } .ptable thead .c-k { text-align: center; }
  .psort { border: 0; background: none; padding: 6px 2px; min-height: 32px; font: inherit; letter-spacing: inherit; text-transform: inherit; color: inherit; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; }
  .psort:hover, .psort.on { color: var(--accent); } .psort.on .ksq { box-shadow: 0 0 0 2px var(--surface), 0 0 0 4px var(--accent); }
  .ksq { --kb: var(--accent); display: inline-grid; place-items: center; width: 24px; height: 24px; border-radius: 4px; background: var(--kb); color: #fff; }
  .ksq svg { width: 16px; height: 16px; } .ksq .cut { fill: none; stroke: var(--kb); }
  .ksq.k-relic { --kb: var(--pitch); } .ksq.k-case { --kb: var(--mustard); color: var(--olive); } .ksq.k-ones { --kb: var(--olive); }
  .ptable .rc { margin-left: 6px; font-size: 11px; font-weight: 700; color: var(--accent); text-decoration: none; letter-spacing: .04em; }
  .ptable td.pt { display: table-cell; } .ptable td.trank { display: table-cell; } .ptable .pn { white-space: normal; }
  .ptable .pt-m { display: none; }
  @media (max-width: 760px) {
    .ptable th.c-team, .ptable td.c-team, .ptable th.c-cards, .ptable td.c-cards { display: none; } .ptable .pt-m { display: block; font-size: 12px; color: var(--muted); font-weight: 400; white-space: normal; overflow: visible; }
    .ptable td, .ptable tbody th, .ptable thead th { padding: 8px 4px; } .ptable .c-rank { width: 24px; } .ptable .c-k { width: 30px; } .ksq { width: 20px; height: 20px; } .ksq svg { width: 13px; height: 13px; }
    .psort { min-height: 44px; min-width: 30px; justify-content: center; } .ptable thead th { letter-spacing: .02em; } .ptable .lg { display: none; }
    .ptable thead th.c-k, .ptable td.c-k { width: 30px; padding-left: 2px; padding-right: 2px; } .ptable .c-rank { width: 20px; padding-left: 2px; }
  }
  #list.tfocus .tcard:not(.open), #list.tfocus .tcard:not(.open) :is(h2, b, span) { color: var(--muted); }
  /* Selecting: checkboxes on cards, rows and the players in an opened spot. */
  .ck { appearance: none; flex: none; width: 22px; height: 22px; margin: 0; border: 1.5px solid #8A857A; border-radius: 4px; background: var(--surface); cursor: pointer; }
  .ck:checked { border-color: var(--accent); background: var(--accent) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M3.5 8.5l3 3 6-7' fill='none' stroke='white' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center / 15px no-repeat; }
  .thead .ck { margin-left: auto; align-self: center; }
  .tcard.sel { box-shadow: 0 0 0 2px var(--accent); }
  #list.tfocus .tcard:is(.sel, .some):not(.open) { opacity: 1; filter: none; }
  .tsome, #list.tfocus .tcard:not(.open) .tsome { color: var(--accent); } .tcard.open .tsome { color: #fff; }
  .tcard:has(.ck), .ptable tr:has(.ck), .tp:has(.ck) { cursor: pointer; }
  .tpl .tp:has(.ck) { justify-content: flex-start; gap: 10px; } .tpl .tp:has(.ck) > b { margin-left: auto; }
  .ctag { flex: none; align-self: center; border: 1px solid var(--accent); border-radius: 4px; padding: 1px 6px; font: 600 11px/1.4 var(--body); color: var(--accent); }
  .tfig .ctag { margin: 0 auto 0 10px; } .tfig > .ctag { font-size: 11px; color: var(--accent); } .ptable .ctag { margin-left: 8px; }
  .ptable .c-ck { width: 42px; padding-right: 0; } .ptable thead .c-ck { border-bottom: 2px solid var(--ink); } .ptable .c-ck .ck { display: block; }
  .ptable tr.sel > * { background: #EAF0F7; }
  .pmore { display: inline-flex; align-items: center; gap: 6px; border: 0; background: none; padding: 2px 0; font-size: 14px; font-weight: 600; color: var(--ink); cursor: pointer; }
  .pmore .chev { transform: rotate(90deg); } .pmore[aria-expanded="true"] .chev { transform: rotate(-90deg); }
  .ptable .pxrow > td { padding: 8px; background: var(--bg); } .pxrow .tpl { columns: 3; }
  @media (max-width: 760px) { .pxrow .tpl { columns: 1; } .pmore { min-height: 32px; } }
  @media (max-width: 1000px) { .tgrid { grid-template-columns: repeat(3, minmax(0, 1fr)); } .tpl { columns: 3; } }
  @media (max-width: 760px) { .tgrid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .tpl { columns: 2; } }
  @media (max-width: 600px) { .tgrid { grid-template-columns: 1fr; gap: 8px; } .ttop .tp:nth-child(n+2), .tfoot { display: none; } .tfig b { font-size: 28px; } .tpl { columns: 1; } }
  .ptable .c-go { width: 44px; padding: 0 6px 0 0; text-align: right; } .ptable thead .c-go { border-bottom: 2px solid var(--ink); } .pgo { display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 0; background: none; color: var(--accent); cursor: pointer; vertical-align: middle; } .pgo svg { width: 14px; height: 14px; }
  @media (max-width: 600px) { .tmore { height: 44px; } }
  @media (max-width: 374px) { .ptable td, .ptable tbody th, .ptable thead th { padding-left: 2px; padding-right: 2px; } .ptable thead .c-val { font-size: 12px; } .ptable .c-val { font-size: 15px; } .ptable .c-rank { width: 16px; } .ptable:has(.c-go) .c-k { width: 22px; } .psort { min-width: 24px; padding-left: 0; padding-right: 0; } }
  tr:has(.pgo), .tcard.group { cursor: pointer; } @media (hover: hover) { .prow2:has(.pgo):hover > * { background: #EAF0F7; } }
  @media (max-width: 760px) { .ptable .c-go { width: 22px; padding: 0; } .pgo { position: relative; width: 44px; height: 44px; margin: -4px 0 -4px -22px; justify-items: end; padding-right: 7px; } .pgo svg { width: 12px; height: 12px; } .ptable:has(.c-go) .c-k { width: 26px; } }
  /* A card and a row are also a .group, which the pages style for their own lists. */
  .tmore .chev, .pmore .chev { color: inherit; } .tcard.group:not(.open, .sel) { box-shadow: 0 1px 0 #D6D2C9, 0 4px 12px rgba(0,0,0,.05); }
  .tcard.group { margin-top: 0; border: 0; border-radius: 8px; overflow: hidden; } .ptable tr.prow2.group { margin: 0; border: 0; border-radius: 0; background: none; box-shadow: none; overflow: visible; }`;
  const s = document.createElement('style'); s.id = 'rank-styles'; s.textContent = STYLES; document.head.appendChild(s);
  window.Ranks = { icon: (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${BADGE_ICONS[k]}</svg>`, teams, players, card, panel, badges, ranked, counts, plural, playerButton, reveal };
})();
