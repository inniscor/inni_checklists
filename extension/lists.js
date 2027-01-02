// Watchlists, as plain values: what one may hold, its icons, its export code, and how two copies of someone's lists become one.
// Used by the sidebar, by background.js, and by sync.js beside a checklist. The lists have the shape shared/watchlists.js saves.
//
//   Lists.clean(lists)        → the same lists, with only what a list may hold: { id, name, icon, color, players, on }
//   Lists.merge(a, b, base)   → one set of lists from two copies. base: what both held when they last agreed, or null
//   Lists.same(a, b)          whether two copies hold the same lists, in the same order
//   Lists.make(lists, player) a new list, with a name and an icon the others don't have
//   Lists.code(list)          → its export code ("WL1:");  Lists.read(text) → the lists in some codes, or null
//   Lists.icon(list, size, color) → its icon as markup;  Lists.norm(name) → a name without case and accents
(function () {
  const ICONS = {
    star: ['Star', '<path d="M8 1.4l2 4.3 4.7.6-3.5 3.2.9 4.7L8 11.9l-4.1 2.3.9-4.7L1.3 6.3 6 5.7z"/>'],
    heart: ['Heart', '<path d="M8 14S1.5 10 1.5 5.7A3.3 3.3 0 0 1 8 4.3a3.3 3.3 0 0 1 6.5 1.4C14.5 10 8 14 8 14z"/>'],
    bolt: ['Bolt', '<path d="M9.5 1 3 9h4.2L6.2 15 13 6.6H8.7z"/>'],
    flag: ['Flag', '<path d="M3 1.5h1.6v.9h9L11.4 5.7l2.2 3.3h-9v5.5H3z"/>'],
    crown: ['Crown', '<path d="M1.5 4l3.4 3L8 2.5 11.1 7l3.4-3-1.3 8.5H2.8z"/>'],
    flame: ['Flame', '<path d="M8.6 1c.4 2.8 4.4 4.4 4.4 8.3A5 5 0 0 1 3 9.5c0-2 1-3.3 2-4.3.2 1.3.8 2 1.5 2.2C6.3 5 7 2.5 8.6 1z"/>'],
    eye: ['Eye', '<path fill-rule="evenodd" d="M8 3C4 3 1.5 6.5.8 8c.7 1.5 3.2 5 7.2 5s6.5-3.5 7.2-5C14.5 6.5 12 3 8 3zm0 2.2a2.8 2.8 0 1 1 0 5.6 2.8 2.8 0 0 1 0-5.6z"/>'],
    moon: ['Moon', '<path d="M10.5 1.5a6.7 6.7 0 1 0 4 9.5A6 6 0 0 1 10.5 1.5z"/>'],
  };
  const COLORS = [['Orange', '#B85A22'], ['Blue', '#2B5C8F'], ['Green', '#0F7A55'], ['Red', '#C62828'], ['Purple', '#6B3FA0'], ['Black', '#161616']];
  const norm = (s) => String(s ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
  const tidy = (s, n) => String(s ?? '').replace(/\s+/g, ' ').trim().slice(0, n);
  let seq = 0;
  const newId = () => 'wl' + Date.now().toString(36) + 'x' + (seq++).toString(36);
  const unique = (names) => { const had = new Set(); return names.filter((n) => n && !had.has(norm(n)) && had.add(norm(n))); };
  const clean = (lists) => (Array.isArray(lists) ? lists : []).map((l, i) => ({
    id: tidy(l && l.id, 40) || newId(), name: tidy(l && l.name, 40), icon: l && Object.hasOwn(ICONS, l.icon) ? l.icon : 'star',
    color: /^#[0-9a-f]{6}$/i.test(l && l.color) ? l.color : COLORS[i % COLORS.length][1],
    players: unique((Array.isArray(l && l.players) ? l.players : []).map((p) => tidy(p, 80))), on: !(l && l.on === false) })).filter((l) => l.name);
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  // A list that only one copy has is new there, unless base has it: then the other copy deleted it, which counts as long as
  // the list wasn't changed since. Without base nothing is taken out, and lists with the same name become one.
  function merge(a, b, base) {
    const at = (lists) => new Map((lists || []).map((l) => [l.id, l])), A = at(a), B = at(b), O = at(base), out = [], paired = new Set();
    const mixed = (x, y, o) => {
      const pick = (k) => o && !same(x[k], o[k]) ? x[k] : y[k], has = (l, p) => l.players.some((n) => norm(n) === norm(p));
      return { id: y.id, name: pick('name'), icon: pick('icon'), color: pick('color'),
        players: unique([...y.players, ...x.players]).filter((p) => !(o && has(o, p) && !(has(x, p) && has(y, p)))), on: pick('on') };
    };
    const kept = (l) => !O.has(l.id) || !same(l, O.get(l.id));
    const both = a.filter((l) => O.has(l.id)).map((l) => l.id), moved = base && !same(both, base.filter((l) => A.has(l.id)).map((l) => l.id)), first = moved ? a : b, then = moved ? b : a;
    for (const l of [...first, ...then]) {
      if (paired.has(l.id) || out.some((x) => x.id === l.id)) continue;
      if (A.has(l.id) && B.has(l.id)) { out.push(mixed(A.get(l.id), B.get(l.id), O.get(l.id))); continue; }
      const own = A.has(l.id) ? A : B, twin = !O.has(l.id) && (own === A ? b : a).find((x) => !O.has(x.id) && !own.has(x.id) && !paired.has(x.id) && norm(x.name) === norm(l.name));
      if (twin) { const [x, y] = own === A ? [l, twin] : [twin, l]; paired.add(x.id); paired.add(y.id); out.push(mixed(x, y, null)); continue; }
      if (kept(l)) out.push(l);
    }
    return out;
  }

  function make(lists, player) {
    let n = lists.length + 1, name; do { name = 'Watchlist' + (n > 1 ? ' ' + n : ''); n++; } while (lists.some((l) => norm(l.name) === norm(name)));
    return { id: newId(), name, icon: Object.keys(ICONS).find((k) => !lists.some((l) => l.icon === k)) || 'star', color: COLORS[lists.length % COLORS.length][1], players: player ? [player] : [], on: true };
  }
  const code = (l) => 'WL1:' + btoa(unescape(encodeURIComponent(JSON.stringify({ lists: [{ n: l.name, i: l.icon, c: l.color, p: l.players }] }))));
  function read(text) {
    try {
      const found = String(text).trim().split(/\s+/).flatMap((c) => {
        if (!/^(WL|CT)1:/i.test(c)) throw new Error('code');
        const x = JSON.parse(decodeURIComponent(escape(atob(c.slice(4))))); return (x.lists || x.teams || []).map((l) => ({ name: l.n, icon: l.i, color: l.c, players: l.p }));
      });
      return clean(found).length ? clean(found) : null;
    } catch (e) { return null; }
  }
  const icon = (l, size = 13, color) => `<svg viewBox="0 0 16 16" width="${size}" height="${size}" fill="${color || l.color}" aria-hidden="true">${ICONS[l.icon][1]}</svg>`;
  globalThis.Lists = { ICONS, COLORS, norm, clean, merge, same, make, code, read, icon };
})();
