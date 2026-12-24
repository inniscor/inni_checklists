// Every set the site lists (sets.json), read from its public Grist document and joined into one, so that a break can mix
// products from several sets and the shared files (lib/setdata.js, lib/stats.js, lib/group.js) work on it unchanged.
//
//   await Sets.load()          reads the sets' tables. Throws, naming the set, if one can't be read: a break that quietly
//                              left a set out would be priced too low
//   Sets.fetchTable(t)         a joined table, in Grist's shape (a list per column), for SetData.load
//   await Sets.refreshPulls(docs)   re-reads the pulled 1/1s of some sets; true when they changed
//   Sets.settingsOf(productId) the value settings (Value_Settings) of that product's own set
//   Sets.setOf(productId)      { doc, name }
//   Sets.keyOf(doc, product)   what a saved break calls a product: its set and its name there
//   Sets.nameOf(key)          that name in words, for a product that's gone: "Crown Royale Hobby Box"
//   Sets.named(keys)          the names of the sets those products are from, in the site's order
//   Sets.years()               [{ year, sets: [{ doc, name, sub, url }] }], as sets.json has them: the checklists to link to
//   Sets.localize(doc, id)     a row id in one set's document → its id here
//
// Reading is without a login, so only what's public arrives. Nothing is ever written to Grist.
//
// Joining: row ids repeat between documents, so each set's ids are moved up by a number made from its document id. It
// doesn't depend on the order of sets.json, because a saved run remembers its products by id. Teams and players are
// matched by name, as everywhere else in the app.
(function () {
  const API = 'https://docs.getgrist.com/api/docs/', STEP = 1e6;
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

  let sets = [], years = [];
  async function read(doc, table) {
    for (let tries = 0; ; tries++) {
      try {
        const r = await fetch(`${API}${encodeURIComponent(doc)}/tables/${table}/data`, { credentials: 'omit', cache: 'no-store' });
        if (r.ok) return await r.json();
        if (OPTIONAL.has(table) && r.status === 404) return { id: [] };
        throw new Error('status ' + r.status);
      } catch (e) { if (tries) throw e; await new Promise((f) => setTimeout(f, 800)); }
    }
  }
  async function load() {
    const r = await fetch(new URL('sets.json', Channel.root), { cache: 'no-cache' });
    if (!r.ok) throw new Error('The list of sets');
    const file = (await r.json()).years || [], listed = file.flatMap((y) => y.sets || []).filter((x) => x && x.doc && x.name);
    const next = listed.map((x) => ({ doc: x.doc, name: String(x.name).replace(/\s*\([^)]*\)\s*$/, ''), base: baseOf(x.doc) }));
    if (new Set(next.map((s) => s.base)).size < next.length) throw new Error('Two sets share an id');
    await Promise.all(next.map(async (s) => {
      try { s.tables = Object.fromEntries(await Promise.all(TABLES.map(async (t) => [t, await read(s.doc, t)]))); }
      catch (e) { throw new Error(s.name); }
      s.settings = SetStats.boxInputs([], rows(s.tables.Value_Settings)).settings;
    }));
    sets = next;
    const n = (x) => Number.isFinite(x.order) ? x.order : Infinity;
    years = file.map((y) => ({ year: String(y.year ?? ''), sets: (y.sets || []).filter((x) => x && x.name && x.url).map((x, i) => [x, i]).sort(([a, i], [b, j]) => n(a) === n(b) ? i - j : n(a) - n(b)).map(([x]) => ({ doc: x.doc, name: String(x.name), sub: String(x.sub || ''), url: x.url })) })).filter((y) => y.year && y.sets.length);
  }
  const rows = (cols) => (cols.id || []).map((id, i) => { const o = { id }; for (const k in cols) o[k] = cols[k][i]; return o; });

  // A product by its name in the set, with the set's name in front unless it already says it ("Prizm Black Hobby", but
  // "Crown Royale Hobby Box").
  function label(s, product) {
    const p = String(product ?? '').trim(), first = norm(p).split(/\s+/)[0];
    return !p || norm(s.name).split(/\s+/).includes(first) ? p : `${s.name} ${p}`;
  }
  function moved(s, table) {
    const t = { ...s.tables[table] }, up = (v) => v ? v + s.base : v;
    t.id = t.id.map(up);
    for (const k of REF[table] || []) if (t[k]) t[k] = t[k].map(up);
    for (const k of REFS[table] || []) if (t[k]) t[k] = t[k].map((v) => ['L', ...list(v).map(up)]);
    if (table === 'Products') { t.Key = t.Product.map((p) => keyOf(s.doc, p)); t.Product = t.Product.map((p) => label(s, p)); }
    if (table === 'Subsets') t.Subset = t.Subset.map((x) => `${s.name} · ${x}`);
    return t;
  }
  async function fetchTable(table) {
    // Each set has its own settings (settingsOf), so there's no joined table of them.
    if (table === 'Value_Settings') return { id: [] };
    const parts = sets.map((s) => moved(s, table)), cols = new Set(parts.flatMap(Object.keys)), out = {};
    for (const k of cols) out[k] = parts.flatMap((p) => p[k] || p.id.map(() => null));
    return out;
  }
  async function refreshPulls(docs) {
    let changed = false;
    await Promise.all(sets.filter((s) => docs.has(s.doc)).map(async (s) => {
      const now = await read(s.doc, 'Pulls');
      if (SetData.pullSig(now) !== SetData.pullSig(s.tables.Pulls)) { s.tables.Pulls = now; changed = true; }
    }));
    return changed;
  }
  const setOf = (id) => sets.find((s) => id > s.base && id < s.base + STEP) || null;
  window.Sets = { load, fetchTable, refreshPulls, setOf, keyOf, nameOf, named, years: () => years, settingsOf: (id) => (setOf(id) || {}).settings || {}, localize: (doc, id) => { const s = setBy(doc); return s ? id + s.base : null; } };
})();
