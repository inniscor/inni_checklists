// Every set the site lists (sets.json), read from its public Grist document. The sets of the break shown are joined into
// one, so that a break can mix products from several and the shared files (shared/setdata.js, shared/stats.js, shared/group.js)
// work on it unchanged.
//
// Nothing waits for everything (#150). First the list, then every set's Products (for the names and prices of boxes), and
// the rest of the sets the break shown needs. The other sets follow one at a time. Only the needed ones are joined, so
// what a break costs never depends on which others have arrived.
//
//   Sets.start(changed)        begins reading. changed(what), what being 'list', 'products' or 'set', when one has arrived or
//                              failed, and 'retry'
//   Sets.need(docs)            reads these before the rest, and again when they've failed before
//   Sets.state(docs)           'ok' | 'wait' | 'bad': whether all of them can be joined; before the list has arrived, its state
//   Sets.productsState()       the same, for every set's Products
//   Sets.failed(docs)          the names of those that couldn't be read (none given: of those whose Products couldn't be)
//   Sets.docs()                every set's document
//   Sets.products()            the products that have arrived, a row each, as fetchTable has them
//   Sets.retry()               reads what failed again
//   Sets.join(docs)            the sets that fetchTable gives, all of them 'ok'
//   Sets.fetchTable(t)         a joined table, in Grist's shape (a list per column), for SetData.load. Products has every
//                              set's that has arrived
//   Sets.tablesOf(docs)        the same for other sets, all of them 'ok', leaving the joined ones as they are
//   await Sets.refreshPulls(docs)   re-reads the pulled 1/1s of some sets; true when they changed
//   Sets.settingsOf(productId) the value settings (Value_Settings) of that product's own set
//   Sets.setOf(productId)      { doc, name }
//   Sets.keyOf(doc, product)   what a saved break calls a product: its set and its name there
//   Sets.nameOf(key)           that name in words, for a product that's gone: "Crown Royale Hobby Box"
//   Sets.docOf(key)            its set's document, or null
//   Sets.keyState(key)         whether its set's Products have arrived: 'ok' | 'wait' | 'bad' | 'gone' (no such set)
//   Sets.named(keys)           the names of the sets those products are from, in the site's order
//   Sets.names()               { teams, players } of every set that has arrived, as they're written there
//   Sets.years()               [{ year, sets: [{ doc, name, sub, url }] }], as sets.json has them: the checklists to link to
//   Sets.localize(doc, id)     a row id in one set's document → its id here
//
// Reading is without a login, so only what's public arrives. Nothing is ever written to Grist.
//
// Joining: row ids repeat between documents, so each set's ids are moved up by a number made from its document id. It
// doesn't depend on the order of sets.json, because a saved run remembers its products by id. Teams and players are
// matched by name, as everywhere else in the app.
(function () {
  const API = 'https://docs.getgrist.com/api/docs/', STEP = 1e6, WAIT = 60000;
  const TABLES = ['Products', 'Subsets', 'Cards', 'Parallels', 'PrintRunExceptions', 'Pulls', 'Players', 'Teams', 'Box_Facts', 'Value_Settings'];
  const OPTIONAL = new Set(['Teams', 'Box_Facts', 'Value_Settings']);
  // The columns that point at rows of other tables, besides every table's own id.
  const REF = { Cards: ['Subset'], Parallels: ['Subset'], PrintRunExceptions: ['Card_Key', 'Parallel_Key'], Pulls: ['Card_Key', 'Parallel_Key'], Box_Facts: ['Product'] };
  const REFS = { Cards: ['Players', 'One_of_Ones'], Parallels: ['ParallelProducts_Product'], Box_Facts: ['Parallels'] };
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
  // A code exported inside Grist may name its set by the document's short id, the start of the full one.
  const setBy = (doc) => sets.find((x) => x.doc === doc) || (String(doc).length >= 12 && sets.find((x) => x.doc.startsWith(doc))) || null;
  const keyOf = (doc, product) => norm((setBy(doc) || { doc }).doc + ':' + String(product ?? '').trim());
  function nameOf(key) {
    const at = key.indexOf(':'), s = sets.find((x) => norm(x.doc) === key.slice(0, at));
    const p = key.slice(at + 1).replace(/(^|\s)\S/g, (c) => c.toUpperCase());
    return s ? label(s, p) : p;
  }
  const named = (keys) => sets.filter((s) => keys.some((k) => k.startsWith(norm(s.doc) + ':'))).map((s) => s.name);
  const list = (v) => Array.isArray(v) ? (v[0] === 'L' ? v.slice(1) : v) : (typeof v === 'string' && v.startsWith('[') ? JSON.parse(v) : []);
  function baseOf(doc) { let h = 2166136261; for (const c of String(doc)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return ((h >>> 0) % 1e6 + 1) * STEP; }

  // Each set: { doc, name, base, products, tables, settings, pstate, state }; the states are 'wait', 'ok' or 'bad'.
  let sets = [], years = [], listState = 'wait', changed = () => {}, needed = [], joined = [];
  async function read(doc, table) {
    for (let tries = 0; ; tries++) {
      try {
        const r = await fetch(`${API}${encodeURIComponent(doc)}/tables/${table}/data`, { credentials: 'omit', cache: 'no-store', signal: AbortSignal.timeout(WAIT) });
        if (r.ok) return await r.json();
        if (OPTIONAL.has(table) && r.status === 404) return { id: [] };
        throw new Error('status ' + r.status);
      } catch (e) { if (tries) throw e; await new Promise((f) => setTimeout(f, 800)); }
    }
  }
  async function readList() {
    listState = 'wait';
    try {
      const r = await fetch(new URL('sets.json', Channel.root), { cache: 'no-cache', signal: AbortSignal.timeout(WAIT) });
      if (!r.ok) throw new Error('status ' + r.status);
      const file = (await r.json()).years || [], listed = file.flatMap((y) => y.sets || []).filter((x) => x && x.doc && x.name);
      const next = listed.map((x) => ({ doc: x.doc, name: String(x.name).replace(/\s*\([^)]*\)\s*$/, ''), base: baseOf(x.doc), pstate: 'wait', state: 'wait' }));
      if (new Set(next.map((s) => s.base)).size < next.length) throw new Error('Two sets share an id');
      const n = (x) => Number.isFinite(x.order) ? x.order : Infinity;
      years = file.map((y) => ({ year: String(y.year ?? ''), sets: (y.sets || []).filter((x) => x && x.name && x.url).map((x, i) => [x, i]).sort(([a, i], [b, j]) => n(a) === n(b) ? i - j : n(a) - n(b)).map(([x]) => ({ doc: x.doc, name: String(x.name), sub: String(x.sub || ''), url: x.url })) })).filter((y) => y.year && y.sets.length);
      sets = next; listState = 'ok';
    } catch (e) { listState = 'bad'; }
    changed('list');
    if (listState === 'ok') { for (const s of sets) readProducts(s); more(); }
  }
  function readProducts(s) {
    return s.reading = s.reading || (async () => {
      s.pstate = 'wait';
      try { s.products = await read(s.doc, 'Products'); s.pstate = 'ok'; } catch (e) { s.pstate = 'bad'; }
      s.reading = null; changed('products'); more();
    })();
  }
  async function readSet(s) {
    s.busy = true;
    try {
      const [tables] = await Promise.all([Promise.all(TABLES.filter((t) => t !== 'Products').map(async (t) => [t, await read(s.doc, t)])), s.pstate === 'ok' ? null : readProducts(s)]);
      if (s.pstate !== 'ok') throw new Error('Products');
      s.tables = { ...Object.fromEntries(tables), Products: s.products };
      s.settings = SetStats.boxInputs([], rows(s.tables.Value_Settings)).settings; s.state = 'ok';
    } catch (e) { s.state = 'bad'; }
    s.busy = false; changed('set'); more();
  }
  // The needed sets at once; then, when nothing else is being read, the others one by one.
  function more() {
    const left = sets.filter((s) => s.state === 'wait' && !s.busy), first = left.filter((s) => needed.includes(s.doc));
    if (first.length) { first.forEach(readSet); return; }
    if (left.length && !sets.some((s) => s.busy || s.reading)) readSet(left[0]);
  }
  function need(docs) {
    if (docs.join() === needed.join()) return;
    for (const s of sets) if (s.state === 'bad' && docs.includes(s.doc) && !needed.includes(s.doc)) s.state = 'wait';
    needed = [...docs]; more();
  }
  const worst = (l) => l.includes('bad') ? 'bad' : l.includes('wait') ? 'wait' : 'ok';
  const state = (docs) => listState !== 'ok' ? listState : worst(sets.filter((s) => docs.includes(s.doc)).map((s) => s.state));
  const productsState = () => listState !== 'ok' ? listState : worst(sets.map((s) => s.pstate));
  const failed = (docs) => listState === 'bad' ? ['Checklists'] : sets.filter((s) => docs ? docs.includes(s.doc) && s.state === 'bad' : s.pstate === 'bad').map((s) => s.name);
  function retry() {
    if (listState === 'bad') readList();
    for (const s of sets) { if (s.state === 'bad') s.state = 'wait'; if (s.pstate === 'bad') readProducts(s); }
    more(); changed('retry');
  }
  function start(f) {
    changed = f; readList();
    // The connection is back.
    window.addEventListener('online', retry);
  }
  const rows = (cols) => (cols.id || []).map((id, i) => { const o = { id }; for (const k in cols) o[k] = cols[k][i]; return o; });

  // A product by its name in the set, with the set's name in front unless it already says it ("Prizm Black Hobby", but
  // "Crown Royale Hobby Box").
  function label(s, product) {
    const p = String(product ?? '').trim(), first = norm(p).split(/\s+/)[0];
    return !p || norm(s.name).split(/\s+/).includes(first) ? p : `${s.name} ${p}`;
  }
  function moved(s, table) {
    const t = { ...(table === 'Products' ? s.products : s.tables[table]) }, up = (v) => v ? v + s.base : v;
    t.id = t.id.map(up);
    for (const k of REF[table] || []) if (t[k]) t[k] = t[k].map(up);
    for (const k of REFS[table] || []) if (t[k]) t[k] = t[k].map((v) => ['L', ...list(v).map(up)]);
    if (table === 'Products') { t.Key = t.Product.map((p) => keyOf(s.doc, p)); t.Product = t.Product.map((p) => label(s, p)); }
    if (table === 'Subsets') t.Subset = t.Subset.map((x) => `${s.name} · ${x}`);
    return t;
  }
  const tablesOf = (docs) => async (table) => table === 'Value_Settings' ? { id: [] } : together(table, docs);
  const fetchTable = (table) => tablesOf(joined)(table);
  // Each set has its own settings (settingsOf), so there's no joined table of them.
  function together(table, docs = joined) {
    const from = table === 'Products' ? sets.filter((s) => s.pstate === 'ok') : sets.filter((s) => docs.includes(s.doc));
    const parts = from.map((s) => moved(s, table)), cols = new Set(parts.flatMap(Object.keys)), out = { id: [] };
    for (const k of cols) out[k] = parts.flatMap((p) => p[k] || p.id.map(() => null));
    return out;
  }
  async function refreshPulls(docs) {
    let changed = false;
    await Promise.all(sets.filter((s) => docs.has(s.doc) && s.tables).map(async (s) => {
      const now = await read(s.doc, 'Pulls');
      if (SetData.pullSig(now) !== SetData.pullSig(s.tables.Pulls)) { s.tables.Pulls = now; changed = true; }
    }));
    return changed;
  }
  const setOf = (id) => sets.find((s) => id > s.base && id < s.base + STEP) || null;
  const docOf = (key) => (sets.find((s) => key.startsWith(norm(s.doc) + ':')) || {}).doc || null;
  const keyState = (key) => { const doc = docOf(key); return listState !== 'ok' ? listState : doc ? sets.find((s) => s.doc === doc).pstate : 'gone'; };
  function names() {
    const has = sets.filter((s) => s.tables), text = (x) => String(x ?? '').trim();
    return { teams: new Set(has.flatMap((s) => s.tables.Cards.Team || []).flatMap((t) => text(t).split(' / ').map(text)).filter(Boolean)), players: new Set(has.flatMap((s) => s.tables.Players.Player_Name || []).map(text).filter(Boolean)) };
  }
  window.Sets = { start, need, state, productsState, failed, docs: () => sets.map((s) => s.doc), products: () => rows(together('Products')), retry, join: (docs) => { joined = docs; }, fetchTable, tablesOf, refreshPulls, setOf, keyOf, nameOf, docOf, keyState, named, names, years: () => years,
    settingsOf: (id) => (setOf(id) || {}).settings || {}, localize: (doc, id) => { const s = setBy(doc); return s ? id + s.base : null; } };
})();
