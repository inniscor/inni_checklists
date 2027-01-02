// Runs beside the Break page and carries its questions to background.js, and the answers back. The page posts
// { brt: 'ask', id, what, args }, and gets { brt: 'answer', id, ok, value | error, detail }.
window.addEventListener('message', (e) => {
  const m = e.data;
  if (e.source !== window || e.origin !== location.origin || !m || m.brt !== 'ask') return;
  const answer = (x) => window.postMessage({ brt: 'answer', id: m.id, ...x }, location.origin);
  // After the extension is updated or removed, a page that was already open has to be reloaded.
  try { chrome.runtime.sendMessage({ what: m.what, args: m.args }).then((x) => answer(x || { ok: false, error: 'net' }), () => answer({ ok: false, error: 'gone' })); } catch (err) { answer({ ok: false, error: 'gone' }); }
});
// The owner's mark is a browser's, made by opening the page with #owner (nav/). The settings have the Whatnot token there.
const opened = location.hash === '#owner';
addEventListener('DOMContentLoaded', () => { let owner = opened; try { owner = owner || localStorage.getItem('cl:owner') === 'true'; } catch (e) {} if (owner) chrome.runtime.sendMessage({ what: 'owner' }).catch(() => {}); });
