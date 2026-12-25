// Which set this document is, for the header (nav/ draws it): its name, and the visitor's access to it.
//
//   await SetDoc.load({ sets, demo, inGrist })   once; sets: what Nav.sets or Nav.loadSets gives
//   SetDoc.shown()    { id, title, sub, others }: the document's id, the set's name (sets.json's, else the document's
//                     title) and its small line, and whether there are other sets to go to. Blank until load has finished
//   SetDoc.access()   'owners', 'editors', 'viewers', or null when unknown
//   SetDoc.owner()    whether they own it. Until Grist has answered, whether this browser's last visitor did, so that the
//                     header doesn't change a moment after it's drawn
//   SetDoc.recent()   the live sets opened last in this browser, latest first; SetDoc.count(): how many sets there are
//   SetDoc.dev        whether this is the dev widget, which only the Sandbox uses
//   SetDoc.versions() { live, dev }: where the owner's Live / Dev switch goes. dev is the Sandbox; live is the live set
//                     opened last in this browser, or the first featured one. Null until the sets are known
(function () {
  const SANDBOX = 'https://docs.getgrist.com/9Abbfx43q1qk/Checklist-Sandbox/p/10?style=singlePage', LAST = 'cl:lastsets', OWNER = 'cl:owner', KEEP = 4;
  const store = { get(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }, set(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const dev = !!window.DEMO_DEV || /\/widgets\/dev\//.test(location.pathname);
  let live = null, known = false, recent = [], count = 0;
  let doc = { id: '', title: '', sub: '', others: false }, access = null;
  // A document, by its address in Grist's API and a token for it.
  async function ask(readOnly) {
    const t = await grist.docApi.getAccessToken({ readOnly }), r = await fetch(`${t.baseUrl}?auth=${encodeURIComponent(t.token)}`);
    return { at: (/\/docs\/([^/?#]+)/.exec(t.baseUrl || '') || [])[1] || '', about: r.ok ? await r.json() : null };
  }
  async function owns() {
    try { const t = await grist.docApi.getAccessToken({ readOnly: false }); return (await fetch(`${t.baseUrl}/timing?auth=${encodeURIComponent(t.token)}`, { credentials: 'omit' })).ok; } catch (e) { return false; }
  }
  async function load({ sets, demo, inGrist }) {
    let id = '', name = ''; access = null;
    if (demo) { access = window.DEMO_ACCESS || null; id = window.DEMO_DOC_ID || ''; name = window.DEMO_DOC_NAME || ''; }
    else if (inGrist) {
      // getDocName() returns the document's id rather than its title, so the title comes from the REST API
      // (GET /api/docs/:id). If that fails the title falls back to a generic one, never the id.
      try {
        const { at, about } = await ask(true); id = at;
        if (about) { const n = String(about.name || '').trim(); if (n && n !== id) name = n; id = String(about.id || id); }
      } catch (e) {}
      // The visitor's access. The lookup above is answered as if nobody were signed in, even with their token, so it gives
      // what the document lets anyone do. Pages hide editing from viewers. Whether they own it takes a question that Grist
      // answers only for owners, and as them: whether formula timing is on. Grist's API limits count only calls made with an API key, so not this one.
      const [open, owner] = await Promise.all([ask(false).catch(() => null), owns()]);
      if (owner) access = 'owners'; else if (open && open.about && ['editors', 'viewers'].includes(open.about.access)) access = open.about.access;
      if (!id) try { id = await grist.docApi.getDocName(); } catch (e) {}
    }
    // The Sandbox isn't public, so its name can't be looked up.
    if (!name && id.startsWith(SANDBOX.split('/')[3])) name = 'Checklist Sandbox';
    // Grist's address for a document may hold its short id, the start of the full one that sets.json lists. The full id
    // comes from the lookup above; if that failed, a set whose id starts with the short one is this document.
    const all = sets.all, set = all.find((x) => id && x.doc === id) || (id.length >= 12 && all.find((x) => String(x.doc || '').startsWith(id))) || null;
    doc = { id: set ? set.doc : id, title: set ? set.name : name || (all.length ? 'Checklists' : ''), sub: set && set.sub || '', others: all.some((x) => x !== set) };
    const was = store.get(LAST), ids = (Array.isArray(was) ? was : []).filter((x) => !set || x !== set.doc);
    if (!dev && set) { ids.unshift(set.doc); store.set(LAST, ids.slice(0, KEEP)); }
    recent = ids.map((x) => all.find((y) => y.doc === x)).filter(Boolean); count = all.length;
    known = true; if (access === 'owners') store.set(OWNER, true); else if (access) store.set(OWNER, null);
    const at = recent[0] || sets.featured[0] || all[0]; live = at ? at.url : null;
  }
  window.SetDoc = { load, shown: () => doc, access: () => access, owner: () => known ? access === 'owners' : store.get(OWNER) === true, recent: () => recent, count: () => count, dev, versions: () => live && { live, dev: SANDBOX } };
})();
