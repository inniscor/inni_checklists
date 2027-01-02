// Runs in a checklist's page, wherever it's shown, and keeps its watchlists and the sidebar's the same. The page saves its lists in
// localStorage "cl:watchlists". After each change there, and each one in the sidebar, both copies go to background.js, which
// answers with the two made into one (Lists.merge).
//
// What both held when they last agreed is kept beside the page's own, in "cl:wlsync": { uid, lists }. uid is that of the sidebar's
// copy: with another one, as after the extension is installed again, nothing counts as deleted.
(function () {
  const KEY = 'cl:watchlists', OLD = 'cl:customTeams', BASE = 'cl:wlsync';
  const read = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } };
  let seen, busy = false, again = false, timer = 0;
  // The page hears of a change only once its watchlists are mounted. Until then it would save over what's written here.
  const ready = () => !!document.getElementById('wl-styles');
  async function go() {
    if (!ready()) return; if (busy) { again = true; return; }
    busy = true; again = false;
    try {
      const raw = localStorage.getItem(KEY), old = raw ? null : read(OLD), held = read(KEY) || {}, mine = Lists.clean(held.lists || (old && old.teams));
      const got = await chrome.runtime.sendMessage({ what: 'lists', args: { mine, base: read(BASE) } }), to = got && got.ok && got.value;
      if (localStorage.getItem(KEY) !== raw) again = true;
      else if (to) {
        if (!Lists.same(mine, to.lists)) {
          const next = JSON.stringify({ ...held, on: held.on !== false, lists: to.lists }); localStorage.setItem(KEY, next);
          window.dispatchEvent(new StorageEvent('storage', { key: KEY, oldValue: raw, newValue: next }));
        }
        localStorage.setItem(BASE, JSON.stringify(to)); seen = localStorage.getItem(KEY);
      } else if (got && got.ok) seen = raw;
    } catch (e) { if (!chrome.runtime || !chrome.runtime.id) clearInterval(timer); } // the extension was updated or removed
    busy = false; if (again) go();
  }
  timer = setInterval(() => { if (!document.hidden && ready() && localStorage.getItem(KEY) !== seen) go(); }, 1000);
  chrome.runtime.onMessage.addListener((m) => { if (m && m.what === 'lists') go(); });
})();
