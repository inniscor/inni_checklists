// A set's data, read from the doc's tables once and shaped the same way for every page.
//   SetData.load(fetchTable) → D: { subsets, products, cards, parallels, parById, parsBySubset, excByKey, subsetProducts,
//     pulls, players, teams' baseTint / baseColor / baseTeamNames / basePlayerTeam, rookies, kinds, facts, settings,
//     canBreak, hasValue }. Each card has sub, playerNames, weights, baseTeam(s), and lib/group.js's name, num, seq, ones.
//   SetData.setPulls(D, table)   after a pull is logged or removed; SetData.pullSig(table) → a string that changes with them
//   SetData.touch(D)             after anything the stats count changes (the cards' teams)
//   SetData.model(D, products, cards)   the stats model (lib/stats.js) for some products (ids; none: every product), kept
//     until the next touch. cards: true splits value by the cards alone, leaving the box listings out.
(function () {
  const refs = (v) => Array.isArray(v) ? (v[0] === 'L' ? v.slice(1) : v) : (typeof v === 'string' && v.startsWith('[') ? JSON.parse(v) : []);
  const rows = (cols) => cols.id.map((id, i) => { const o = { id }; for (const k in cols) o[k] = cols[k][i]; return o; });
  const text = (x) => String(x ?? '').trim();

  async function load(fetchTable) {
    const D = {};
    const [sub, prod, cards, pars, exc, pulls, plyr] = await Promise.all(['Subsets', 'Products', 'Cards', 'Parallels', 'PrintRunExceptions', 'Pulls', 'Players'].map(fetchTable));
    // Teams is optional: a doc without it (or a team without a Tint) just shows no team shading. So are the box listings
    // (Box_Facts) and the value settings (Value_Settings): with them, Value % comes from what each card adds to the
    // boxes (lib/stats.js boxValues), else from card points.
    const optional = async (t) => { try { const x = await fetchTable(t); return x && x.id ? rows(x) : []; } catch (e) { return []; } };
    const [teams, facts, settings] = await Promise.all(['Teams', 'Box_Facts', 'Value_Settings'].map(optional));
    // Break is the owner's: it shows only to someone who can read the Break_Access table, which an access rule keeps
    // owner-only. The table holds nothing; a doc without it has no Break. Grist also hides a page from anyone who can't
    // read one of its tables, so the Break page shows this table too.
    const canBreak = await (async () => { try { const x = await fetchTable('Break_Access'); return !!(x && x.id); } catch (e) { return false; } })();
    D.baseTint = new Map(); D.baseColor = new Map();
    for (const t of teams) { if (t.Team && t.Tint) D.baseTint.set(text(t.Team), text(t.Tint)); if (t.Team && t.Color) D.baseColor.set(text(t.Team), text(t.Color)); }
    Object.assign(D, SetStats.boxInputs(facts, settings));

    const people = rows(plyr), nameOf = new Map(people.map((p) => [p.id, text(p.Player_Name)])), weightOf = new Map(people.map((p) => [p.id, p.Weight]));
    D.rookies = new Set(people.filter((p) => p.Rookie === true || p.Rookie === 1).map((p) => text(p.Player_Name)));
    D.subsets = rows(sub); D.products = rows(prod); D.parallels = rows(pars); D.cards = rows(cards);
    D.canBreak = canBreak;
    const subById = new Map(D.subsets.map((s) => [s.id, s]));
    D.parById = new Map(); D.parsBySubset = new Map(); D.subsetProducts = new Map();
    for (const p of D.parallels) {
      p.products = new Set(refs(p.ParallelProducts_Product)); D.parById.set(p.id, p);
      if (!D.parsBySubset.has(p.Subset)) { D.parsBySubset.set(p.Subset, []); D.subsetProducts.set(p.Subset, new Set()); }
      D.parsBySubset.get(p.Subset).push(p); for (const x of p.products) D.subsetProducts.get(p.Subset).add(x);
    }
    D.excByKey = new Map(rows(exc).map((e) => [e.Card_Key + ':' + e.Parallel_Key, e]));
    for (const c of D.cards) {
      c.sub = subById.get(c.Subset) || { Subset: '' };
      const pids = refs(c.Players).filter((id) => nameOf.get(id));
      c.playerNames = pids.map((id) => nameOf.get(id)); c.weights = pids.map((id) => weightOf.get(id));
      // A card can list several teams ("A / B"); each one is a team in its own right for grouping and filters.
      // baseTeam(s) is what the doc says; c.Team and c.teams are what the views use.
      c.baseTeam = String(c.Team || ''); c.baseTeams = [...new Set(c.baseTeam.split(' / ').map((t) => t.trim()).filter(Boolean))];
      GroupView.prepare(c, D.parById);
    }
    D.cards.sort(GroupView.cardOrder);
    D.hasValue = D.cards.some((c) => c.weights.some((w) => Number(w) > 0));
    D.players = [...new Set(D.cards.flatMap((c) => c.playerNames))].sort();
    // Which card types the set has at all (not what a filter or product leaves): a type it has none of gets no
    // column in the player table and no Sort by option (owner, Dec 18).
    D.kinds = { autos: D.cards.some((c) => c.sub.Autograph), mem: D.cards.some((c) => c.sub.Memorabilia), hits: D.cards.some((c) => c.sub.SSP), ones: D.cards.some((c) => refs(c.One_of_Ones).length > 0) };
    D.baseTeamNames = new Set(D.cards.flatMap((c) => c.baseTeams));
    // A player's own team, from her single-team cards; used to place each player on a shared card.
    D.basePlayerTeam = new Map();
    for (const c of D.cards) for (const n of c.playerNames) if (!D.basePlayerTeam.has(n) && c.baseTeams.length === 1) D.basePlayerTeam.set(n, c.baseTeams[0]);
    setPulls(D, pulls);
    return D;
  }
  // Off_Market and Reported_At were added to Pulls later; docs without them just don't offer Off market or dates.
  function setPulls(D, pulls) {
    D.hasOffMarket = 'Off_Market' in pulls; D.hasReported = 'Reported_At' in pulls;
    D.pulls = new Map(rows(pulls).map((p) => [p.Card_Key + ':' + p.Parallel_Key, p])); D.pullSig = pullSig(pulls);
    touch(D);
  }
  const pullSig = (cols) => JSON.stringify(rows(cols).map((p) => [p.Card_Key, p.Parallel_Key, !!p.Off_Market]).sort());

  const touch = (D) => { D.models = new Map(); };
  function model(D, products, cards = false) {
    const ids = [...products || []].map(Number).sort((a, b) => a - b), key = ids.join(',') + (cards ? ':cards' : '');
    if (!D.models.has(key)) D.models.set(key, SetStats.model({ ...inputs(D), product: ids.length ? new Set(ids) : null, ...(cards ? {} : { facts: D.facts, settings: D.settings }) }));
    return D.models.get(key);
  }
  const inputs = (D) => ({ cards: D.cards, parsBySubset: D.parsBySubset, excByKey: D.excByKey, pulls: D.pulls, products: D.products });
  window.SetData = { load, setPulls, pullSig, touch, model, inputs };
})();
