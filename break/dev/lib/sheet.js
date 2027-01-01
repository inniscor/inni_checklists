// The price sheet: what a break looks like while it's set up and edited. Its spots are rows of one table, each with its share, its
// target and what it will ask, and an opened spot has its players as rows in the same columns. Beside it, or over it on a
// phone, is a panel of what the break costs, which the editor takes the place of (index.html, barHtml). Both are drawn from plain values (index.html, sheetRows and planHtml).
//
//   Sheet.draw(el, { rows, player, opens, priced, kinds, sort, link, select })   draws the table into el. What had the focus keeps it
//     rows     [{ name, label: { name, rest }, color, rank, where, custom, rookie, full, share, target, asking, size, players, other, open, forced, some }]
//              where: the line under the name. full: the card counts (shared/stats.js). share, target, asking: as text.
//              players: [{ name, full, share, target, asking }], those to list when it's open; null for a spot that doesn't open.
//              size: how many it has in all. other: the same, for what the spot has beyond its players, or null. forced: open for a search, so it can't be closed
//     player   a player break, whose rows have a column for their cards and one for each kind (kinds, { auto: true, … })
//              some: how many of its players are selected, when the spot isn't
//     opens    some of the break's spots open to their players
//     priced   false while the break has no price: the rows have their shares only
//     sort     what the rows are sorted by, 'name' or 'value';  link(name): the button that opens a spot's page, as HTML
//     select   while it's edited: what's selected, { spots, players } (Sets), for a checkbox on each row. The page ticks them; null otherwise
//   Sheet.reveal()   after opening a row: scrolls its players into view, and keeps the row
//   Sheet.plan({ target, even, small, lines, acts })   the panel, as HTML: the target and break even, then the lines, which add up
//     to the target. lines: [{ name, value, cls }], all as HTML.  Sheet.top({ target, even, small })   its top alone
(function () {
  const { esc, int, icons } = Page;
  const KINDS = [['autos', 'auto', 'Autographs', (t) => t.autos], ['mem', 'relic', 'Relics', (t) => t.mem], ['hits', 'case', 'Case hits', (t) => t.hits], ['ones', 'ones', 'Live 1/1s', (t) => t.ones.all - t.ones.pulled - t.ones.off]];
  const full = (l) => l.rest ? `${l.name} ${l.rest}` : l.name;

  function draw(el, h) {
    const cols = h.player ? KINDS.filter(([key]) => h.kinds[key]) : [];
    const sorter = (key, label) => { const on = h.sort === key; return `<button class="psort${on ? ' on' : ''}" data-psort="${key}">${label}${on ? `<span class="psar" aria-hidden="true">${key === 'name' ? '▴' : '▾'}</span>` : ''}</button>`; };
    const ck = h.select ? '<td class="c-ck"></td>' : '', box = (attr, name, label, on, some) => `<input type="checkbox" class="ck" ${attr}="${esc(name)}" aria-label="Select ${esc(label)}"${on ? ' checked' : ''}${some ? ' data-some' : ''}>`;
    const more = h.opens ? '<td class="c-more"></td>' : '';
    const th = (key, label, cls) => `<th scope="col" class="${cls}"${h.sort === key ? ` aria-sort="${key === 'name' ? 'ascending' : 'descending'}"` : ''}>${sorter(key, label)}</th>`;
    const head = `${ck}<th scope="col" class="c-rank"><span class="vh">Rank</span></th>${th('name', 'Spot', 'c-name')}`
      + (h.player ? '<th scope="col" class="c-num c-cards">Cards</th>' : '') + cols.map(([, k, name]) => `<th scope="col" class="c-k"><span class="ksq k-${k}" role="img" aria-label="${name}" title="${name}">${Ranks.icon(k)}</span></th>`).join('')
      + (h.priced ? `<th scope="col" class="c-num c-share">Share</th>${th('value', 'Target', 'c-num c-target')}<th scope="col" class="c-num c-ask">Asking</th>` : th('value', 'Share', 'c-num c-target')) + more;
    const counts = (t) => (h.player ? `<td class="c-num c-cards">${t ? int(t.cards) : ''}</td>` : '') + cols.map(([, k, , of]) => `<td class="c-k k-${k}">${t && Math.round(of(t)) || ''}</td>`).join('');
    const figures = (x) => h.priced ? `<td class="c-num c-share">${x.share}</td><td class="c-num c-target">${x.target}</td><td class="c-num c-ask">${x.asking}</td>` : `<td class="c-num c-target">${x.share}</td>`;
    const who = (p) => `<span class="pname">${esc(p.name)}</span>${!h.player && p.full ? `<span class="tbadges">${Ranks.badges(p.full)}</span>` : ''}`;
    const player = (r, p) => `<tr class="sub">${ck}<td class="c-rank"></td><th scope="row" class="c-name"><div>${h.select && p !== r.other ? `${box('data-selplayer', p.name, p.name, h.select.spots.has(r.name) || h.select.players.has(p.name))}<span class="swho">${who(p)}</span>` : who(p)}</div></th>${counts(p.full)}${figures(p)}${more}</tr>`;
    const row = (r) => {
      const name = full(r.label), opens = !!r.players, on = !!h.select && h.select.spots.has(r.name);
      return `<tr class="srow${h.select ? ' picks' : opens && !r.forced ? ' opens' : ''}${r.open ? ' open' : ''}${on ? ' sel' : ''}" data-group="${esc(r.name)}">${h.select ? `<td class="c-ck">${box('data-selspot', r.name, name, on, r.some)}</td>` : ''}<td class="c-rank">${r.rank}</td>
        <th scope="row" class="c-name"><div><i style="background:${esc(r.color)}" aria-hidden="true"></i><span class="sname"><b class="pn">${esc(r.label.name)}${r.label.rest ? ` <span class="rest">${esc(r.label.rest)}</span>` : ''}</b>${r.custom ? ' <span class="ctag">Custom</span>' : ''}${r.rookie ? '<abbr class="rc" title="Rookie">RC</abbr>' : ''}${r.where ? `<span class="swhere"><small>${esc(r.where)}${r.some ? ` · <b>${r.some} selected</b>` : ''}</small>${r.open ? h.link(r.name) : ''}</span>` : ''}</span></div></th>
        ${counts(r.full)}${figures(r)}${h.opens ? `<td class="c-more">${opens ? `<button class="smore" data-toggle="${esc(r.name)}" aria-expanded="${r.open}" aria-label="${esc(name)}: ${Ranks.plural(r.size, 'player')}${r.some ? `, ${r.some} selected` : ''}"${r.forced ? ' aria-disabled="true"' : ''}><span class="chev">${icons.chev}</span></button>` : ''}</td>` : ''}</tr>`
        + (r.open ? [...r.players, ...(r.other ? [r.other] : [])].map((p) => player(r, p)).join('') : '');
    };
    const a = el.contains(document.activeElement) ? document.activeElement : null, key = a && ['data-toggle', 'data-psort', 'data-gvopen', 'data-selspot', 'data-selplayer'].filter((k) => a.hasAttribute(k)).map((k) => `[${k}="${CSS.escape(a.getAttribute(k))}"]`)[0];
    el.classList.remove('tfocus');
    el.innerHTML = `<div class="psheet"><table class="ptable${h.player ? ' counts' : ''}"><thead><tr>${head}</tr></thead><tbody>${h.rows.map(row).join('')}</tbody></table></div>`;
    for (const x of el.querySelectorAll('[data-some]')) x.indeterminate = true;
    if (key) el.querySelector(key)?.focus({ preventScroll: true });
  }

  function reveal() {
    const row = document.querySelector('#list .srow.open'), subs = document.querySelectorAll('#list .sub'), bar = document.querySelector('#toolbar'), last = subs[subs.length - 1]; if (!row || !last) return;
    const by = Math.min(last.getBoundingClientRect().bottom - innerHeight + 12, row.getBoundingClientRect().top - bar.offsetHeight - (parseFloat(getComputedStyle(bar).top) || 0) - 8);
    if (by > 0) window.scrollBy({ top: by, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  const top = ({ target, even, small }) => `<div class="ptop"><div><b id="btotal">${target}</b><span>Target</span></div><div class="peven"><b id="bplaneven">${even}</b><span>Break even</span></div><small>${small}</small></div>`;
  const plan = ({ lines, acts, ...x }) => `${top(x)}
    <dl>${lines.map((l) => `<div${l.cls ? ` class="${l.cls}"` : ''}><dt>${l.name}</dt><dd>${l.value}</dd></div>`).join('')}</dl><div class="pacts">${acts}</div>`;

  const STYLES = `
  /* While a break is set up, the costs, or the editor, are beside the sheet from 900px, and over it on a narrower screen. */
  #rcols.setup .summary { flex-wrap: wrap; justify-content: flex-start; gap: 6px 10px; min-height: 34px; margin: 0 2px 8px; } #rcols.setup .summary :is(.right, .vsheetbtn) { margin-left: auto; }
  #rcols.setup .summary .left { flex: none; } #chips:empty { display: none; } #chips { display: inline-flex; flex-wrap: wrap; gap: 6px; }
  @media (min-width: 900px) {
    #rcols.setup { display: grid; grid-template-columns: minmax(0, 1fr) clamp(270px, 29%, 312px); column-gap: 16px; align-items: start; }
    #rcols.setup .rtop { grid-area: 1 / 2; } #rcols.setup .rlow { grid-area: 1 / 1; min-width: 0; }
  }
  @media (max-width: 600px) { #chips { order: 1; flex-basis: 100%; } #chips .chip { min-height: 44px; } }
  .bplan { padding: 16px; background: var(--surface); border-radius: 8px; box-shadow: 0 1px 0 #D6D2C9, 0 4px 12px rgba(0,0,0,.05); font-variant-numeric: tabular-nums; }
  .ptop b { font: 800 46px/1 var(--cond); } .ptop .peven { margin-top: 7px; } .ptop .peven b { font-size: 24px; } .ptop span { margin-left: 6px; font-size: 14px; font-weight: 600; color: var(--muted); } .ptop small { display: block; margin-top: 7px; font-size: 13px; color: var(--muted); }
  .bplan dl { margin: 12px 0 14px; } .bplan dl > div { position: relative; display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 8px 0; border-top: 1px solid #EFEDE8; font-size: 14px; }
  .bplan dt { min-width: 0; overflow-wrap: anywhere; } .bplan dd { flex: none; max-width: 60%; margin: 0; font-weight: 600; text-align: right; overflow-wrap: anywhere; } .bplan .lost dt { color: #B42318; font-weight: 600; }
  .bplan dt a { color: var(--accent); font-weight: 600; text-underline-offset: 3px; }
  .bplan .binfo { vertical-align: middle; margin: -8px -8px -8px -2px; } .bplan .btip { right: 0; width: auto; max-width: none; top: calc(100% - 2px); }
  .pacts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; } .pacts .dark { flex: 1; } .pacts .bq { flex: 1 0 100%; }
  @media (max-width: 600px) { .pacts .bbtn { height: 44px; } .bplan .binfo { margin: -14px -14px -14px -8px; } }

  /* The sheet's columns go by its own width, as it's narrower beside the costs. */
  .psheet { container-type: inline-size; }
  .psheet .ptable thead th { padding: 6px 8px; font-size: 12px; } .psheet .psort { min-height: 28px; padding: 4px 0; }
  .psheet .ptable :is(td, tbody th) { padding: 9px 8px; } .psheet .ptable tr > .c-rank { width: 24px; padding-left: 12px; padding-right: 4px; font-size: 15px; }
  .psheet .c-name > div { display: flex; align-items: center; gap: 10px; } .psheet .c-name i { flex: none; width: 6px; height: 34px; border-radius: 3px; box-shadow: inset 0 0 0 1px rgba(0,0,0,.08); }
  .psheet .sname { flex: 1; min-width: 0; } .swhere { display: flex; align-items: center; margin-top: 2px; } .swhere small { font-size: 13px; line-height: 1.3; color: var(--muted); } .psheet .ctag { margin: 0 0 0 2px; vertical-align: 2px; }
  .psheet .pn { font: 700 19px/1.15 var(--cond); letter-spacing: .02em; text-transform: uppercase; } .psheet .rest { white-space: nowrap; }
  .psheet td:is(.c-share, .c-ask) { font-size: 15px; color: var(--muted); } .psheet td.c-target { font: 800 23px var(--cond); white-space: nowrap; } .psheet .c-k { width: 34px; } .psheet td.c-cards { font-size: 15px; }
  .psheet .ptable tr > .c-more { width: 36px; padding: 0 6px 0 0; text-align: right; } .psheet thead .c-more { border-bottom: 2px solid var(--ink); }
  .smore { display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 0; background: none; color: var(--ink); cursor: pointer; } .smore .chev { color: inherit; transform: rotate(90deg); } .smore[aria-expanded="true"] .chev { transform: rotate(-90deg); } .smore[aria-disabled="true"] { cursor: default; }
  .psheet .opens { cursor: pointer; } @media (hover: hover) { .psheet .opens:not(.open):hover > * { background: #FAF9F6; } }
  .psheet .open > * { border-bottom: 0; }
  /* While it's edited, a row is pressed anywhere to select it, and at its end to open it. */
  .psheet .ptable tr > .c-ck { width: 34px; padding: 0 0 0 12px; } .psheet tr > .c-ck + .c-rank { padding-left: 6px; } .picks, .sub:has(.ck) { cursor: pointer; }
  @media (hover: hover) { .psheet .picks:not(.open, .sel):hover > * { background: #FAF9F6; } .psheet .picks .c-more:hover .chev { color: var(--accent); } }
  .psheet .ck:indeterminate { border-color: var(--accent); background: var(--accent) linear-gradient(#fff, #fff) center / 10px 2.2px no-repeat; } .swho { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
  @media (max-width: 600px) { .sub:has(.ck) > * { height: 44px; } } .swhere b { font-weight: 600; color: var(--accent); }
  .psheet:has(tbody:empty) { min-height: 260px; background: var(--surface); border-radius: 10px; box-shadow: 0 0 0 1px var(--line); } .ptable:has(tbody:empty) { border-radius: 10px 10px 0 0; box-shadow: none; }
  /* The button that opens a spot's page, after its number of players. It takes a tap all around it. */
  .psheet .gstripe { position: relative; align-self: center; width: 20px; height: 18px; margin-left: 4px; background: none; color: var(--accent); } .psheet .gstripe::before { content: ""; position: absolute; inset: -13px -12px; } .psheet .gstripe:hover { background: none; color: #234C76; } .psheet .gstripe svg { width: 13px; height: 13px; }
  .psheet .sub > * { padding-top: 7px; padding-bottom: 7px; background: #FAF9F6; } .psheet .sub .c-name > div { flex-wrap: wrap; gap: 4px 10px; padding-left: 16px; font-size: 15px; } .psheet .sub td.c-target { font: 600 16px var(--body); } .psheet .sub td:is(.c-share, .c-ask) { font-size: 14px; }
  @container (max-width: 660px) { .counts .c-cards { display: none; } }
  @container (max-width: 560px) { .psheet .sub:has(.ck) .c-name > div { padding-left: 0; } .psheet .c-name { width: 99%; } .psheet :is(.c-share, .c-k, .c-rank) { display: none !important; } .psheet .ptable tr > .c-name { padding-left: 12px !important; } .psheet .pn { font-size: 17px; overflow-wrap: anywhere; } .psheet .ptable tr > .c-more { width: 38px; padding: 0; } .smore { margin-left: -6px; } .smore { width: 44px; height: 44px; } .psheet .counts tr > :last-child { padding-right: 12px; } .psheet .psort { min-height: 44px; } .psheet .ptable thead th { padding-top: 0; padding-bottom: 0; } }
  @container (max-width: 320px) { .psheet .ptable tr > .c-ck { width: 30px; padding-left: 8px; } .psheet .ptable tr > .c-ck ~ .c-name { padding-left: 8px !important; padding-right: 2px; } .psheet .picks .c-name > div { gap: 6px; } .psheet .pn { font-size: 16px; } .psheet .rest { white-space: normal; } .psheet .ptable :is(th, td):is(.c-num) { padding-left: 2px; padding-right: 4px; } .psheet td.c-target { font-size: 20px; } .psheet .sub .c-name > div { padding-left: 8px; } }`;
  const s = document.createElement('style'); s.id = 'sheet-styles'; s.textContent = STYLES; document.head.appendChild(s);
  window.Sheet = { draw, reveal, plan, top };
})();
