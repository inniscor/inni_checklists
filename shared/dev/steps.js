// The browser's Back and Forward inside a widget (owner, Dec 22). Moving to another tab or opening a list is a step;
// filters, sorting, opened sections and switching teams within a list aren't, they only update the step they're on.
//
//   Steps.mount({ page, sig, view, show, snap })   once, after the first render
//     view() → { tab, list, … }, plain values that say what's shown; show(view) goes there and redraws
//     page, sig: this page's name, and something only this set has, so that a return is matched to the right set
//     snap() (optional) → plain values that a move may change besides the view (the filters); show gets them back as view.snap
//   Steps.go(move, keep)   runs move(), which changes and redraws the page, as a new step. keep: Back also brings back snap()
//   Steps.back()           the page's own back link: the same as the browser's Back. False when there's nowhere to go
//   Steps.sync()           at the end of every render
//   Steps.before()         the view one step back (during a move, the one being left), or null
//
// A widget sits in Grist's page, in a frame. Leaving for another page (Break, another set) ends the frame, and its steps
// would stay behind as presses of Back that do nothing. So before following a link out, the steps are taken back first and
// kept in this tab's sessionStorage; coming back with Back shows the same view, and the steps return with the visitor's
// first click or key (a browser skips steps a page adds by itself).
(function () {
  const same = (a, b) => JSON.stringify([a.tab, a.list && [a.list.kind, a.list.id]]) === JSON.stringify([b.tab, b.list && [b.list.kind, b.list.id]]);
  const session = { get(k) { try { return JSON.parse(sessionStorage.getItem(k) || 'null'); } catch (e) { return null; } }, set(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  let host = null, all = [], at = 0, moving = false, going = false;
  // loose: the browser doesn't hold these steps yet (or any more). wait: what to do once a Back asked for here arrives.
  let loose = false, wait = null, queue = [];

  const later = (f) => { if (wait) queue.push(f); else f(); };
  const settle = () => { const f = wait; wait = null; f && f(); while (queue.length && !wait) queue.shift()(); };
  const put = (how, i) => { try { history[how]({ cl: i }, ''); } catch (e) {} };
  // Go back in the browser without redrawing: the page already shows it.
  function rewind(n, then) { wait = then || (() => {}); try { history.go(-n); } catch (e) { settle(); return; } const mine = wait; setTimeout(() => { if (wait === mine) settle(); }, 500); }
  function hold() { if (!loose) return; loose = false; put('replaceState', 0); for (let i = 1; i <= at; i++) put('pushState', i); }
  function show(i) { at = i; moving = true; try { host.show(all[i]); } finally { moving = false; } window.scrollTo(0, all[i].y || 0); all[i] = { ...host.view(), y: all[i].y }; }

  function go(move, keep) {
    if (!host || moving) { move(); return; }
    hold(); all[at].y = window.scrollY; if (keep && host.snap) all[at].snap = host.snap();
    moving = going = true; try { move(); } finally { moving = going = false; }
    const next = host.view(); if (same(next, all[at])) { all[at] = { ...all[at], ...next }; return; }
    all = [...all.slice(0, at + 1), next]; at++; const i = at; later(() => put('pushState', i));
  }
  function back() { if (!host || !at) return false; hold(); show(at - 1); later(() => rewind(1)); return true; }
  function sync() {
    if (!host || moving) return;
    const now = host.view(), was = all[at];
    // A list that's gone (deleted) takes its step with it.
    if (was.list && !now.list && at > 0) { hold(); all = all.slice(0, at); at--; all[at] = { ...all[at], ...now }; later(() => rewind(1)); return; }
    all[at] = { ...now, y: was.y, snap: was.snap };
  }
  function onPop(e) {
    if (wait) { settle(); return; }
    const i = e.state && Number.isInteger(e.state.cl) ? e.state.cl : 0;
    if (!all[i] || i === at) return;
    all[at].y = window.scrollY; show(i);
  }
  // The pages visited in this browser tab, each with its steps: { pos, list: [{ page, sig, all, snap }] }.
  const TRAIL = 'cl:trail', mine = (r) => !!r && r.page === host.page && r.sig === host.sig;
  let trail = null;
  function keep() { trail.list[trail.pos] = { page: host.page, sig: host.sig, all: all.slice(0, at + 1), snap: host.snap ? host.snap() : null }; session.set(TRAIL, trail); }
  function onLeave(e) {
    const a = e.target.closest && e.target.closest('a[target="_top"][href]');
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (!loose) all[at].y = window.scrollY;
    keep(); session.set('cl:arrive', 1);
    if (!at || loose) return;
    e.preventDefault();
    later(() => rewind(at, () => { loose = true; a.click(); }));
  }
  function mount(h) {
    host = h; all = [h.view()]; at = 0; put('replaceState', 0);
    try { history.scrollRestoration = 'manual'; } catch (e) {}
    window.addEventListener('popstate', onPop); document.addEventListener('click', onLeave);
    for (const k of ['pointerdown', 'keydown']) document.addEventListener(k, hold, true);
    window.addEventListener('pagehide', keep);
    // Arriving by a link starts afresh, and so does a reload. Coming back by the browser's Back picks up where the visitor
    // left; when the page before and the one after are both this one, it's taken for Back rather than Forward.
    trail = session.get(TRAIL); if (!trail || !Array.isArray(trail.list) || !(trail.pos >= 0)) trail = { pos: -1, list: [] };
    const linked = session.get('cl:arrive'), n = trail.pos; session.set('cl:arrive', null);
    if (linked) { trail.pos = n + 1; trail.list.length = Math.min(trail.list.length, n + 1); }
    else if (!mine(trail.list[n])) {
      trail.pos = [n - 1, n + 1].find((k) => mine(trail.list[k])) ?? -1;
      const was = trail.list[trail.pos];
      if (was && Array.isArray(was.all) && was.all.length) { all = was.all; all[all.length - 1].snap = was.snap; loose = all.length > 1; show(all.length - 1); }
      else trail = { pos: 0, list: [] };
    }
    keep();
  }
  window.Steps = { mount, go, back, sync, before: () => going ? all[at] : at ? all[at - 1] : null };
})();
