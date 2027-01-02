// The sets, for the sidebar: which there are (sets.json), and each one's cards, read from its public Grist document without a login.
//
//   await Sets.list()           → [{ year, sets: [{ doc, name, sub }] }], in the site's order
//   Sets.open(doc, got)         reads a set. got(D, fresh) is called with it in the shape of shared/setdata.js: at once with the copy
//                               kept from last time, if there is one, and again if the document has changed. Resolves to
//                               whether the document could be read
// What was read last is kept in the Cache API ("sets"), so a set opens at once, and without a connection.
(function () {
  const SITE = 'https://inniscor.github.io/inni_checklists/sets.json', API = 'https://docs.getgrist.com/api/docs/';
  const TABLES = ['Products', 'Subsets', 'Cards', 'Parallels', 'PrintRunExceptions', 'Pulls', 'Players', 'Teams', 'Box_Facts', 'Value_Settings'], OPTIONAL = ['Teams', 'Box_Facts', 'Value_Settings'];
  const keep = async (url, text) => { try { await (await caches.open('sets')).put(url, new Response(text)); } catch (e) {} };
  const kept = async (url) => { try { const r = await (await caches.open('sets')).match(url); return r ? await r.text() : null; } catch (e) { return null; } };
  const ask = (url) => fetch(url, { credentials: 'omit', cache: 'no-cache', signal: AbortSignal.timeout(60000) });

  async function list() {
    let text; try { const r = await ask(SITE); if (!r.ok) throw new Error('status ' + r.status); text = await r.text(); JSON.parse(text); keep(SITE, text); } catch (e) { text = await kept(SITE); if (!text) throw e; }
    const order = (x) => Number.isFinite(x.order) ? x.order : Infinity;
    return (JSON.parse(text).years || []).map((y) => ({ year: String(y.year ?? ''), sets: (y.sets || []).filter((s) => s && s.doc && s.name && s.url).sort((a, b) => order(a) - order(b) || 0).map((s) => ({ doc: s.doc, name: s.name, sub: s.sub || '' })) })).filter((y) => y.sets.length);
  }
  async function table(doc, t) {
    for (let tries = 0; ; tries++) {
      try {
        const r = await ask(`${API}${encodeURIComponent(doc)}/tables/${t}/data`); if (r.ok) return await r.json();
        if (OPTIONAL.includes(t) && r.status === 404) return { id: [] };
        throw new Error('status ' + r.status);
      } catch (e) { if (tries) throw e; await new Promise((f) => setTimeout(f, 800)); }
    }
  }
  const shape = async (text) => { const all = JSON.parse(text); return SetData.load(async (t) => all[t]); };
  async function open(doc, got) {
    const url = API + encodeURIComponent(doc), old = await kept(url); let shown = false;
    if (old) try { got(await shape(old), false); shown = true; } catch (e) {}
    let text; try { text = JSON.stringify(Object.fromEntries(await Promise.all(TABLES.map(async (t) => [t, await table(doc, t)])))); } catch (e) { return false; }
    if (!shown || text !== old) { got(await shape(text), true); keep(url, text); }
    return true;
  }
  window.Sets = { list, open };
})();
