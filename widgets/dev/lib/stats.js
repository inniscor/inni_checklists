// Team and player stats: one component shared by every widget page in this folder (the checklist now, the dashboard
// next). It holds no data of its own: the page reads the doc through Grist, sets each card's teams, and hands over the
// cards. So a team (real or custom) gets the same numbers on every page, and each release folder carries the version
// of this file its pages were tested with.
//
// SetStats.model(input) → a model for SetStats.panel(model, kind, name). input:
//   cards:         [{ id, Subset, sub: { Base, Autograph, SSP, Memorabilia, Multiplier }, teams: [..], playerNames: [..],
//                    weights: [..] (each player's Weight, in player order), playerTeams: [[..], ..] (each player's teams) }]
//   parsBySubset:  Map subset id → [{ id, Print_Run, products: Set(product id) }]
//   excByKey:      Map "cardId:parallelId" → { Print_Run, Not_Available }
//   pulls:         Map "cardId:parallelId" → { Off_Market }
//   products:      [{ id, Product, Autos_Per_Box, Numbered_Per_Box, Boxes_Per_Case }]
//   product:       a product id (or a list or Set of ids) to count only the cards, parallels and 1/1s in those products
//                  (a card counts when its subset has a version in one of them); null for every product
//
// Math (see the Dashboard Prototype note): numbered copies add up effective print runs (a card's exception, else the
// parallel's run; Not_Available skipped; unnumbered versions add nothing). A card with two teams (or players) counts
// in full in each one's counts and lists, but half in shares, ranks and per-box estimates, so shares add up to 100%.
// With products picked (the Break tab's boxes, the checklist's Product filter), only cards with a version in them count.
// Per-box estimates are left out until the stats mature (the products' box configuration is still passed in).
//
// Value (the owner's market-based weighting): each player on a card adds (her Weight + 1) × the subset's Multiplier
// points (blank Weight = 0, blank Multiplier = 1; a card with no player is worth 1 × Multiplier). A player's value is
// her own points; a team's is the points of the players it brings to each card (split evenly when a player brings
// several teams). So a dual card of two clubs credits each club its own player's points, and team (or player) values
// add up to the set's. Value is shown only when at least one player has a Weight.
//
// Live 1/1s: a card's points are multiplied by (1 + its subset's One_Of_One_Bonus × the card's live 1/1s), so a card
// whose 1/1 is still out is worth more, and drops back once the 1/1 is logged in Pulls (pulled or off market). A 1/1
// is any version with an effective print run of 1 (exceptions included). Blank bonus = 0.
(function () {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const int = (n) => Math.round(n).toLocaleString('en-US');
  const pct = (x) => x === 0 ? '0%' : x < 0.001 ? '<0.1%' : (x * 100).toFixed(x < 0.1 ? 1 : 0) + '%';
  const plural = (n, one, many) => `${int(n)} ${Math.round(n) === 1 ? one : (many || one + 's')}`;
  const share = (part, whole) => whole ? part / whole : 0;

  // product: null, or a Set of product ids.
  const inProducts = (p, product) => product == null || [...p.products].some((x) => product.has(x));
  function versions(I, c, product) {
    return (I.parsBySubset.get(c.Subset) || []).filter((p) => inProducts(p, product)).map((p) => {
      const e = I.excByKey.get(c.id + ':' + p.id);
      if (e) return { p, run: e.Not_Available ? null : e.Print_Run, na: !!e.Not_Available };
      return { p, run: p.Print_Run, na: false };
    });
  }
  // A card's points, one per player (in player order), or one for a card with no player.
  const mult = (c) => { const m = Number(c.sub.Multiplier); return Number.isFinite(m) && m > 0 ? m : 1; };
  const wt = (x) => { const w = Number(x); return Number.isFinite(w) && w > 0 ? w : 0; };
  const bonus = (c) => { const b = Number(c.sub.One_Of_One_Bonus); return Number.isFinite(b) && b > 0 ? 1 + b * (c.liveOnes || 0) : 1; };
  const points = (c) => { const m = mult(c) * bonus(c); return c.playerNames && c.playerNames.length ? c.playerNames.map((_, i) => (wt((c.weights || [])[i]) + 1) * m) : [m]; };
  // Live 1/1s on a card (for the bonus): versions with an effective run of 1 and no pull.
  const liveOnes = (I, c, product) => versions(I, c, product).filter((v) => !v.na && v.run === 1 && !I.pulls.has(c.id + ':' + v.p.id)).length;
  const cardValue = (c) => points(c).reduce((a, b) => a + b, 0);
  // The points a card gives to a team: those of the players who bring that team; without that mapping, an even split.
  function teamValue(c, team) {
    const pts = points(c);
    if (c.playerTeams && c.playerTeams.length === pts.length) return pts.reduce((sum, p, i) => { const ts = c.playerTeams[i] || []; return ts.includes(team) ? sum + p / ts.length : sum; }, 0);
    return c.teams.includes(team) ? cardValue(c) / c.teams.length : 0;
  }
  const playerValue = (c, name) => points(c).reduce((sum, p, i) => c.playerNames[i] === name ? sum + p : sum, 0);
  const blank = () => ({ value: 0, cards: 0, autos: 0, hits: 0, mem: 0, num: { auto: 0, insert: 0, base: 0, all: 0 }, ones: { all: 0, live: 0, pulled: 0, off: 0 } });
  // val(c): the card's points for this tally (default: all of them).
  function tally(I, cards, w, product, val) {
    const t = blank();
    for (const c of cards) {
      t.value += val ? val(c) : cardValue(c);
      const k = w ? w(c) : 1; if (!k) continue;
      t.cards += k;
      if (c.sub.Autograph) t.autos += k;
      if (c.sub.SSP) t.hits += k;
      if (c.sub.Memorabilia) t.mem += k;
      const tier = c.sub.Autograph ? 'auto' : c.sub.Base ? 'base' : 'insert';
      for (const v of versions(I, c, product)) {
        if (v.na || !v.run) continue;
        t.num[tier] += v.run * k; t.num.all += v.run * k;
        if (v.run === 1) { const pl = I.pulls.get(c.id + ':' + v.p.id); t.ones.all += k; t.ones[!pl ? 'live' : pl.Off_Market ? 'off' : 'pulled'] += k; }
      }
    }
    return t;
  }

  const productSet = (x) => {
    if (x == null) return null;
    const s = new Set(x instanceof Set || Array.isArray(x) ? [...x] : [x]);
    return s.size ? s : null;
  };
  function model(I) {
    const product = productSet(I.product);
    // With products picked, a card counts only when its subset has a version in one of them (a subset with no
    // parallels listed counts, so incomplete data doesn't hide cards).
    const avail = (c) => { if (!product) return true; const ps = I.parsBySubset.get(c.Subset) || []; return !ps.length || versions(I, c, product).some((v) => !v.na); };
    for (const c of I.cards) c.liveOnes = liveOnes(I, c, product);
    const cards = I.cards.filter(avail);
    // Value: what each card adds to one box of each product counted (boxValues), when the doc's Box_Facts cover them;
    // otherwise card points ((Weight + 1) × Multiplier × the 1/1 bonus), as before.
    const bv = boxValues(I, product);
    const cv = bv ? (c) => { const e = bv.card.get(c); return e ? e.total : 0; } : cardValue;
    const tv = bv ? (c, t) => { const e = bv.card.get(c); return e ? e.teams.get(t) || 0 : 0; } : teamValue;
    const pv = bv ? (c, n) => { const e = bv.card.get(c); return e ? (c.playerNames || []).reduce((sum, x, i) => x === n ? sum + (e.players[i] || 0) : sum, 0) : 0; } : playerValue;
    const total = tally(I, cards, null, product, cv);
    // Groups: teams and players (a shared card counts half in shares), and subsets (one per card).
    const build = (keys, val) => {
      const names = [...new Set(cards.flatMap(keys))];
      return new Map(names.map((n) => {
        const mine = cards.filter((c) => keys(c).includes(n));
        const w = (c) => keys(c).includes(n) ? 1 / keys(c).length : 0;
        const v = val ? (c) => val(c, n) : null;
        return [n, { name: n, cards: mine, w, full: tally(I, mine, null, product, v), fair: tally(I, mine, (c) => 1 / keys(c).length, product, v) }];
      }));
    };
    const hasValue = I.cards.some((c) => (c.weights || []).some((x) => wt(x) > 0));
    return { I, product, avail, cards, total, hasValue, val: cv, valueFrom: bv ? 'boxes' : 'points', valueProducts: bv ? bv.products : null,
      team: build((c) => c.teams, tv), player: build((c) => c.playerNames, pv), subset: build((c) => [c.sub.Subset], (c) => cv(c)) };
  }

  // 1/1s count as pulled (logged in Pulls, pulled or off market): the checklist's 1/1s tab records pulls.
  const METRICS = { value: (t) => t.value, autos: (t) => t.autos, mem: (t) => t.mem, hits: (t) => t.hits, ones: (t) => t.ones.all - t.ones.pulled - t.ones.off, pulled: (t) => t.ones.pulled + t.ones.off, cards: (t) => t.cards };
  const mapOf = (M, kind) => kind === 'team' ? M.team : kind === 'subset' ? M.subset : M.player;
  // Teams (or players) in rank order for a metric: by share (half credit for shared cards), then numbered copies, then name.
  function ranked(map, metric) {
    const get = METRICS[metric];
    return [...map.values()].sort((a, b) => (get(b.fair) - get(a.fair)) || (b.full.num.all - a.full.num.all) || a.name.localeCompare(b.name));
  }
  const rankOf = (map, metric, name) => ranked(map, metric).findIndex((x) => x.name === name) + 1;
  // One row of a ranked list: the count and its share of the set.
  function rankRows(M, kind, metric) {
    const map = mapOf(M, kind), get = METRICS[metric], tot = get(M.total);
    return ranked(map, metric).map((x, i) => ({ name: x.name, rank: i + 1, value: get(x.full), share: share(get(x.fair), tot), full: x.full }));
  }
  // The same rows for groups that don't share cards (e.g. subsets): groups = [{ name, cards }], each card counted in full.
  // Ties keep the groups' own order.
  function rankGroups(M, groups, metric) {
    const get = METRICS[metric], tot = get(M.total);
    return groups.map((g, i) => ({ g, i, full: tally(M.I, g.cards.filter(M.avail), null, M.product, M.val) }))
      .sort((a, b) => (get(b.full) - get(a.full)) || (b.full.num.all - a.full.num.all) || a.i - b.i)
      .map((x, i) => ({ name: x.g.name, rank: i + 1, value: get(x.full), share: share(get(x.full), tot), full: x.full }));
  }

  // The panel: one row per top-line number. Left: the number and its rank. Right: its share of the set and a bar, full
  // for the leader in that number (as the rows' edge bars are). Shares use half credit for shared cards; the numbers
  // count them in full.
  const ROWS = [
    { key: 'value', label: 'Value %', get: (t) => t.value, of: "of the set's value", unit: 'points', needs: 'hasValue' },
    { key: 'autos', label: 'Autos', get: (t) => t.autos, of: "of the set's autos", unit: 'auto cards' },
    { key: 'hits', label: 'Case Hit/SSP', get: (t) => t.hits, of: "of the set's Case Hit/SSP cards", unit: 'cards' },
    { key: 'pulled', label: '<span class="ss-nocase">1/1s</span> pulled', get: (t) => t.ones.pulled + t.ones.off, of: 'of the pulled 1/1s', unit: 'pulled' },
    { key: 'cards', label: 'Cards', get: (t) => t.cards, of: 'of the checklist', unit: 'cards' },
  ];
  const pct1 = (x) => x === 0 ? '0%' : x < 0.001 ? '<0.1%' : (x * 100).toFixed(1) + '%';

  // opts.footer: HTML for the right end of the panel's footer (the page's Back to cards button).
  function panel(M, kind, name, opts = {}) {
    const map = mapOf(M, kind);
    const x = map.get(name);
    if (!x) return `<div class="ss-panel"><p class="ss-note">0 cards for ${esc(name)}</p></div>`;
    const T = M.total, n = map.size, who = { team: 'teams', subset: 'subsets' }[kind] || 'players';
    const rows = ROWS.filter((r) => !r.needs || M[r.needs]).map((r) => {
      const v = r.get(x.full), tot = r.get(T), s = share(r.get(x.fair), tot);
      const lead = Math.max(0, ...[...map.values()].map((y) => share(r.get(y.fair), tot)));
      const bar = `<span class="ss-meter" aria-hidden="true"><i style="width:${lead ? Math.min(100, 100 * s / lead) : 0}%"></i></span>`;
      // No rank when the set has none of it (every team would tie).
      const rank = tot ? `#${rankOf(map, r.key, name)} of ${n} ${who}` : '';
      const off = x.full.ones.off;
      // Value shows only as a share: points mean nothing to a visitor.
      if (r.key === 'value') {
        const l = `<b class="ss-big">${pct1(s)}</b><small class="ss-rank">${rank}</small>`;
        const rt = !tot ? '' :
          `<span class="ss-share"><b>${pct1(s)} ${r.of}</b></span>` + bar;
        return `<div class="ss-row" data-metric="${r.key}"><div class="ss-left"><span class="ss-lab">${r.label}</span>${l}</div><div class="ss-right">${rt}</div></div>`;
      }
      const left = r.key === 'pulled'
        ? `<b class="ss-big">${int(v)}<em> of ${int(x.full.ones.all)}</em></b><small class="ss-rank">${[off ? `${int(off)} off market` : '', rank].filter(Boolean).join(' · ')}</small>`
        : `<b class="ss-big">${int(v)}</b><small class="ss-rank">${rank}</small>`;
      const right = !tot ? '' :
        `<span class="ss-share"><b>${pct1(s)} ${r.of}</b></span>` + bar +
        `<small class="ss-count">${int(v)} of ${int(tot)} ${r.unit}</small>`;
      return `<div class="ss-row" data-metric="${r.key}"><div class="ss-left"><span class="ss-lab">${r.label}</span>${left}</div><div class="ss-right">${right}</div></div>`;
    }).join('');
    // Only a product filter changes what the numbers mean, so only then does the footer say so.
    const scope = M.product == null ? '' : `${[...M.product].map((id) => esc((M.I.products.find((p) => p.id === id) || {}).Product || '')).filter(Boolean).join(' + ') || 'One product'} only`;
    return `<div class="ss-panel"><div class="ss-head"><h4>Share of the set</h4></div>${rows}
      <div class="ss-foot"><span class="ss-note">${scope}</span>${opts.footer || ''}</div></div>`;
  }

  // Styles, added once. The variables fall back to the checklist's palette.
  const STYLES = `
  .ss-panel { background: var(--surface, #fff); }
  .ss-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; padding: 10px 16px 8px; }
  .ss-head h4 { margin: 0; font-family: var(--cond, sans-serif); font-weight: 700; font-size: 17px; }
  .ss-head small { color: var(--muted, #5E6B78); font-size: 12.5px; text-align: right; }
  .ss-row { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 24px; align-items: center; padding: 14px 16px; border-top: 1px solid var(--line, #D3DAE1); }
  .ss-left { display: flex; flex-direction: column; }
  .ss-lab { font-family: var(--cond, sans-serif); font-weight: 600; font-size: 14px; letter-spacing: .04em; text-transform: uppercase; color: var(--muted, #5E6B78); }
  .ss-nocase { text-transform: none; }
  .ss-big { font-family: var(--cond, sans-serif); font-weight: 700; font-size: 34px; line-height: 1.05; font-variant-numeric: tabular-nums; }
  .ss-big em { font-style: normal; font-size: 18px; font-weight: 600; color: var(--muted, #5E6B78); }
  .ss-rank, .ss-count { color: var(--muted, #5E6B78); font-size: 12.5px; line-height: 1.3; }
  .ss-share { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 14px; }
  .ss-share b { font-weight: 600; }
  .ss-meter { position: relative; display: block; height: 8px; margin: 6px 0 5px; background: var(--bg, #E9EDF1); border-radius: 4px; }
  .ss-meter i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 4px; background: var(--pitch, #0F7A55); }
  .ss-foot { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 12px 16px 14px; border-top: 1px solid var(--line, #D3DAE1); }
  .ss-note { color: var(--muted, #5E6B78); font-size: 12.5px; }
  .ss-note:empty { display: none; }
  .ss-foot > :not(.ss-note) { flex: none; margin-left: auto; }
  @media (max-width: 600px) {
    .ss-head { display: block; padding: 10px 12px 8px; } .ss-head small { display: block; text-align: left; }
    .ss-row { grid-template-columns: 96px minmax(0, 1fr); gap: 14px; padding: 12px; }
    .ss-big { font-size: 30px; } .ss-lab { font-size: 13px; }
    .ss-foot { flex-direction: column; text-align: center; gap: 10px; padding: 10px 12px 14px; } .ss-foot > :not(.ss-note) { margin: 0 auto; }
  }`;
  function injectStyles() {
    if (document.getElementById('ss-styles')) return;
    const s = document.createElement('style'); s.id = 'ss-styles'; s.textContent = STYLES; document.head.appendChild(s);
  }

  // ---------- box value (the Break tab) ----------
  // SetStats.boxModel(input, productId, facts, settings) → what one box of a product is worth to each team and player,
  // from the doc's Box_Facts (see the Break Value Model Spec). input: { cards, parsBySubset, excByKey, pulls, products }
  // as for model(); parallels may carry Base_Version. facts: that product's Box_Facts rows ({ Kind, Parallels: [ids],
  // Per_Box, Odds, Basis, Extra }). settings: { alpha, refRun, unnum, factor: { kind: n } } (blank = the defaults).
  // Returns { team: Map, player: Map, total, lines: [{ label, n, basis }], gaps: [kind] } or null when the product has
  // no usable facts (the page then falls back to the card-point shares).
  //
  // A pull of one version is worth card points × Multiplier × rarity × the kind's factor × (1 + 1/1 bonus × the card's
  // live 1/1s), with rarity = (reference run ÷ print run)^alpha (unnumbered versions: 1). Within a kind, a version's
  // chance is its copies over the kind's copies: a numbered version's copies are its print run (exceptions included);
  // an unnumbered version's are implied from the listing where the box count can be (implied boxes = numbered base
  // parallel copies ÷ the stated numbered count), else the Unnumbered copies setting. Pulled 1/1s leave the pool.
  const KINDS = ['Autos', 'Relics', 'Case hits', 'Inserts', 'Numbered parallels', 'Unnumbered parallels'];
  const PARENTS = { Hits: ['Autos', 'Relics'], Parallels: ['Numbered parallels', 'Unnumbered parallels'] };
  const PARENT_OF = { Autos: 'Hits', Relics: 'Hits', 'Numbered parallels': 'Parallels', 'Unnumbered parallels': 'Parallels' };
  const isBaseVersion = (p) => typeof p.Base_Version === 'boolean' ? p.Base_Version : (p.Parallel === 'Base' || / Base$/.test(String(p.Parallel || '')));
  function baseKind(c, p, run) {
    const s = c.sub || {};
    if (s.Autograph) return 'Autos';
    if (s.Memorabilia) return 'Relics';
    if (s.SSP) return 'Case hits';
    if (s.Insert) return 'Inserts';
    if (s.Base) return isBaseVersion(p) ? null : run ? 'Numbered parallels' : 'Unnumbered parallels';
    return null;
  }
  function boxModel(I, productId, facts, settings = {}) {
    if (!facts || !facts.length) return null;
    const num = (x, d) => { const n = Number(x); return Number.isFinite(n) && n > 0 ? n : d; };
    const alpha = num(settings.alpha, 0.7), R0 = num(settings.refRun, 150), Udef = num(settings.unnum, 300), F = settings.factor || {};
    const prod = (I.products || []).find((p) => p.id === productId) || {};
    const packs = num(prod.Packs_Per_Box, null);
    const rateOf = (f) => num(f.Per_Box, null) != null ? { n: Number(f.Per_Box), basis: f.Basis || 'Stated' }
      : num(f.Odds, null) != null && packs ? { n: packs / Number(f.Odds), basis: 'Odds' } : null;
    const specific = facts.filter((f) => f.Kind === 'Specific' && (f.Parallels || []).length && rateOf(f));
    const specOf = new Map(); specific.forEach((f, i) => f.Parallels.forEach((id) => specOf.set(id, i)));

    // The product's versions, by pool: a base kind, or one Specific row ('S0', 'S1', …).
    const pools = new Map(), live = new Map(), specKind = [];
    for (const c of I.cards) {
      for (const p of I.parsBySubset.get(c.Subset) || []) {
        if (!p.products.has(productId)) continue;
        const e = I.excByKey.get(c.id + ':' + p.id);
        if (e && e.Not_Available) continue;
        const r = Number(e ? e.Print_Run : p.Print_Run), run = Number.isFinite(r) && r > 0 ? r : null;
        if (I.pulls.has(c.id + ':' + p.id)) continue;
        if (run === 1) live.set(c, (live.get(c) || 0) + 1);
        const s = specOf.get(p.id), key = s != null ? 'S' + s : baseKind(c, p, run);
        if (s != null && !specKind[s]) specKind[s] = baseKind(c, p, run);
        if (!key) continue;
        if (!pools.has(key)) pools.set(key, []);
        pools.get(key).push({ c, p, run });
      }
    }

    // Pulls per box, by group of pools. Stated kinds first; a parent (Hits, Parallels) covers its unstated children.
    const stated = {};
    for (const f of facts) { const r = f.Kind !== 'Specific' && rateOf(f); if (r) stated[f.Kind] = { n: (stated[f.Kind] ? stated[f.Kind].n : 0) + r.n, basis: r.basis }; }
    const groups = [], covered = new Set();
    for (const [par, kids] of Object.entries(PARENTS)) {
      if (!stated[par]) continue;
      let left = stated[par].n;
      for (const k of kids) if (stated[k]) { groups.push({ label: k, kinds: [k], ...stated[k] }); left -= stated[k].n; covered.add(k); }
      const rest = kids.filter((k) => !stated[k]);
      if (rest.length && left > 0) groups.push({ label: rest.length === kids.length ? par : rest[0], kinds: rest, n: left, basis: stated[par].basis });
      rest.forEach((k) => covered.add(k));
    }
    for (const k of KINDS) if (stated[k] && !covered.has(k)) { groups.push({ label: k, kinds: [k], ...stated[k] }); covered.add(k); }
    specific.forEach((f, i) => {
      const r = rateOf(f), g = { label: 'S' + i, kinds: ['S' + i], n: r.n, basis: r.basis, specific: f, base: specKind[i] };
      groups.push(g);
      // One of the listing's other pulls (Extra off): it comes out of its kind's count.
      if (!f.Extra && g.base) { const from = groups.find((x) => !x.specific && x.kinds.includes(g.base)); if (from) from.n = Math.max(0, from.n - r.n); }
    });

    const vs = (kinds) => kinds.flatMap((k) => pools.get(k) || []);
    const copiesOf = (kinds) => vs(kinds).reduce((a, v) => a + (v.run || 0), 0);
    const allNumbered = (kinds) => vs(kinds).length > 0 && vs(kinds).every((v) => v.run);
    const numG = groups.find((g) => g.kinds.length === 1 && g.kinds[0] === 'Numbered parallels');
    const boxes = numG && numG.n > 0 && allNumbered(numG.kinds) ? copiesOf(numG.kinds) / numG.n : null;
    const gaps = [];
    for (const k of KINDS) {
      if (covered.has(k) || !(pools.get(k) || []).length) continue;
      if (boxes && allNumbered([k])) groups.push({ label: k, kinds: [k], n: copiesOf([k]) / boxes, basis: 'Implied' });
      else gaps.push(k);
    }

    const factorOf = (g) => {
      const tryK = (k) => k && Number.isFinite(Number(F[k])) && Number(F[k]) > 0 ? Number(F[k]) : null;
      if (g.specific) return tryK('Specific') ?? tryK(g.base) ?? tryK(PARENT_OF[g.base]) ?? 1;
      return tryK(g.label) ?? tryK(PARENT_OF[g.label]) ?? 1;
    };
    const team = new Map(), player = new Map(), card = new Map();
    // What each card adds to the box, for Value % (model()): its total, each player's part and each team's part.
    const cardOf = (c) => { let e = card.get(c); if (!e) card.set(c, e = { total: 0, players: [], teams: new Map() }); return e; };
    const add = (m, k, v) => m.set(k, (m.get(k) || 0) + v);
    let total = 0;
    for (const g of groups) {
      const list = vs(g.kinds);
      if (!list.length || !(g.n > 0)) continue;
      const unnum = list.filter((v) => !v.run).length, numbered = copiesOf(g.kinds);
      let U = boxes && unnum ? (g.n * boxes - numbered) / unnum : null;
      if (!(U > 0)) U = Udef;
      const pool = numbered + U * unnum, f = factorOf(g);
      for (const v of list) {
        const c = v.c, b = Number(c.sub.One_Of_One_Bonus), bonus = Number.isFinite(b) && b > 0 ? 1 + b * (live.get(c) || 0) : 1;
        const w = (v.run || U) / pool * g.n * f * (v.run ? Math.pow(R0 / v.run, alpha) : 1) * bonus * mult(c);
        const names = c.playerNames || [], ws = c.weights || [];
        if (!names.length) { const ts = c.teams || [], e = cardOf(c); for (const t of ts) { add(team, t, w / ts.length); add(e.teams, t, w / ts.length); } total += w; e.total += w; continue; }
        names.forEach((n, i) => {
          const x = w * (wt(ws[i]) + 1);
          add(player, n, x); total += x;
          const e = cardOf(c); e.total += x; e.players[i] = (e.players[i] || 0) + x;
          const ts = c.playerTeams && c.playerTeams.length === names.length ? (c.playerTeams[i] || []) : c.teams || [];
          for (const t of ts) { add(team, t, x / ts.length); add(e.teams, t, x / ts.length); }
        });
      }
    }
    if (!(total > 0)) return null;
    // In the listing's order (the first Box_Facts row behind each line); implied rates last.
    const at = (g) => { const i = g.specific ? facts.indexOf(g.specific) : facts.findIndex((f) => f.Kind === g.label || g.kinds.includes(f.Kind) || PARENT_OF[g.kinds[0]] === f.Kind); return i < 0 ? Infinity : i; };
    // A Specific line is named by its versions ("Prizms Lotus Flower FOTL"), or by its subsets when each version is its
    // subset's base version or only version in this product (Manga's "Base", Crown Jewels' "Base SP").
    const onlyIn = (v) => (I.parsBySubset.get(v.c.Subset) || []).filter((p) => p.products.has(productId)).length === 1;
    const specLabel = (g) => { const list = vs(g.kinds), bySub = list.every((v) => isBaseVersion(v.p) || onlyIn(v)); return [...new Set(list.map((v) => bySub ? String(v.c.sub.Subset || v.p.Parallel) : v.p.Parallel))].join(' / '); };
    const lines = groups.filter((g) => g.n > 0 && vs(g.kinds).length).sort((a, b) => (at(a) - at(b)) || 0).map((g) => ({
      label: g.specific ? specLabel(g) : g.label, n: g.n, basis: g.basis, specific: !!g.specific, extra: !!(g.specific && g.specific.Extra) }));
    return { team, player, total, lines, gaps, boxes, card };
  }
  // Value % from the boxes (owner, Dec 17): one box of each product (or of each product in the Product filter), each card
  // credited with what it adds to those boxes. A box's value already follows its price (the rates were set that way), so
  // dearer boxes count for more. Used only when every product counted has Box_Facts with a rate for every kind it holds;
  // otherwise null, and Value % falls back to card points.
  function boxValues(I, product) {
    if (!(I.facts instanceof Map) || !I.facts.size) return null;
    const ids = product ? [...product] : (I.products || []).map((p) => p.id);
    if (!ids.length) return null;
    const card = new Map();
    for (const id of ids) {
      const bm = boxModel(I, id, I.facts.get(id), I.settings || {});
      if (!bm || bm.gaps.length) return null;
      for (const [c, e] of bm.card) {
        let t = card.get(c); if (!t) card.set(c, t = { total: 0, players: [], teams: new Map() });
        t.total += e.total;
        e.players.forEach((x, i) => { t.players[i] = (t.players[i] || 0) + (x || 0); });
        for (const [k, v] of e.teams) t.teams.set(k, (t.teams.get(k) || 0) + v);
      }
    }
    return { card, products: ids };
  }
  // The doc's Box_Facts and Value_Settings rows (as plain row objects) → boxModel's inputs: facts as a Map of product id
  // → rows (Parallels as a list of ids), settings as { alpha, refRun, unnum, factor: { kind: n } }.
  function boxInputs(factRows, settingRows) {
    const ids = (v) => Array.isArray(v) ? (v[0] === 'L' ? v.slice(1) : v) : (typeof v === 'string' && v.startsWith('[') ? JSON.parse(v) : []);
    const facts = new Map();
    for (const f of factRows || []) { if (f.Product == null) continue; const r = { ...f, Parallels: ids(f.Parallels) }; if (!facts.has(r.Product)) facts.set(r.Product, []); facts.get(r.Product).push(r); }
    const KEYS = { 'Rarity exponent': 'alpha', 'Reference run': 'refRun', 'Unnumbered copies': 'unnum' };
    const settings = { factor: {} };
    for (const r of settingRows || []) { const k = String(r.Setting || ''), v = Number(r.Value); if (!k || r.Value == null || r.Value === '' || !Number.isFinite(v)) continue; if (KEYS[k]) settings[KEYS[k]] = v; else settings.factor[k] = v; }
    return { facts, settings };
  }

  // A product's box, for the price list: "2 autos · 20 parallels · case hits 1 in 10 (estimate) · autos ≈ 1 in 4 (implied)";
  // a kind the box holds with no rate at all shows as "inserts —" (Site Text Guidelines: no negatives). Rates under one
  // in two read as odds ("1 in 12", "1 in 2.4"), so small rates aren't rounded away; others to two decimals.
  function boxNote(bm) {
    if (!bm) return '';
    const n = (x) => { if (x > 0 && x < 0.5) { const k = 1 / x; return '1 in ' + String(k >= 10 ? Math.round(k) : Math.round(k * 10) / 10); } return String(Math.round(x * 100) / 100); };
    const lower = (s) => s.charAt(0).toLowerCase() + s.slice(1);
    const parts = bm.lines.map((l) => {
      const kind = l.n === 1 ? lower(l.label).replace(/s$/, '') : lower(l.label);
      const what = l.specific ? (l.n < 0.5 ? l.label + ' ' + n(l.n) : (l.extra ? '+' : '') + n(l.n) + ' ' + l.label) : l.n >= 1 && l.basis !== 'Implied' ? n(l.n) + ' ' + kind : lower(l.label) + (l.basis === 'Implied' ? ' ≈ ' : ' ') + n(l.n);
      return what + (l.basis === 'Estimate' ? ' (estimate)' : l.basis === 'Implied' ? ' (implied)' : l.basis === 'Odds' ? ' (odds)' : '');
    });
    return parts.concat(bm.gaps.map((k) => lower(k) + ' —')).join(' · ');
  }

  window.SetStats = { model, panel, injectStyles, tally, rankOf, rankRows, rankGroups, cardValue, points, boxModel, boxNote, boxValues, boxInputs };
})();
