// Which set this document is, for the header (nav/ draws it): its name, and the visitor's access to it.
//
//   await SetDoc.load({ sets, demo, inGrist })   once; sets: what Nav.sets or Nav.loadSets gives
//   SetDoc.shown()    { id, title, sub, others }: the document's id, the set's name (sets.json's, else the document's
//                     title) and its small line, and whether there are other sets to go to. Blank until load has finished
//   SetDoc.access()   'owners', 'editors', 'viewers', or null when unknown
//   SetDoc.dev        whether this is the dev widget, which only the Sandbox uses
//   SetDoc.versions() { live, dev }: where the owner's Live / Dev switch goes. dev is the Sandbox; live is the live set
//                     opened last in this browser, or the first featured one. Null until the sets are known
(function () {
  const SANDBOX = 'https://docs.getgrist.com/9Abbfx43q1qk/Checklist-Sandbox/p/10?style=singlePage', LAST = 'cl:lastset';
  const dev = !!window.DEMO_DEV || /\/widgets\/dev\//.test(location.pathname);
  let live = null;
  let doc = { id: '', title: '', sub: '', others: false }, access = null;
  // A document, by its address in Grist's API and a token for it.
  async function ask(readOnly) {
    const t = await grist.docApi.getAccessToken({ readOnly }), r = await fetch(`${t.baseUrl}?auth=${encodeURIComponent(t.token)}`);
    return { at: (/\/docs\/([^/?#]+)/.exec(t.baseUrl || '') || [])[1] || '', about: r.ok ? await r.json() : null };
  }
  async function load({ sets, demo, inGrist }) {
    let id = '', name = '';
    if (demo) { access = window.DEMO_ACCESS || null; id = window.DEMO_DOC_ID || ''; name = window.DEMO_DOC_NAME || ''; }
    else if (inGrist) {
      // getDocName() returns the document's id rather than its title, so the title comes from the REST API
      // (GET /api/docs/:id). If that fails the title falls back to a generic one, never the id.
      try {
        const { at, about } = await ask(true); id = at;
        if (about) { const n = String(about.name || '').trim(); if (n && n !== id) name = n; id = String(about.id || id); }
      } catch (e) {}
      // The visitor's access, from the same lookup with a token that isn't limited to reading, so it shows their own.
      // Pages hide editing from viewers.
      try { const { about } = await ask(false); if (about && ['owners', 'editors', 'viewers'].includes(about.access)) access = about.access; } catch (e) {}
      if (!id) try { id = await grist.docApi.getDocName(); } catch (e) {}
    }
    // Grist's address for a document may hold its short id, the start of the full one that sets.json lists. The full id
    // comes from the lookup above; if that failed, a set whose id starts with the short one is this document.
    const all = sets.all, set = all.find((x) => id && x.doc === id) || (id.length >= 12 && all.find((x) => String(x.doc || '').startsWith(id))) || null;
    doc = { id: set ? set.doc : id, title: set ? set.name : name || (all.length ? 'Checklists' : ''), sub: set && set.sub || '', others: all.some((x) => x !== set) };
    if (!dev && set) try { localStorage.setItem(LAST, set.doc); } catch (e) {}
    let last = null; try { last = localStorage.getItem(LAST); } catch (e) {}
    const at = (!dev && set) || all.find((x) => x.doc === last) || sets.featured[0] || all[0]; live = at ? at.url : null;
  }
  window.SetDoc = { load, shown: () => doc, access: () => access, dev, versions: () => live && { live, dev: SANDBOX } };
})();
