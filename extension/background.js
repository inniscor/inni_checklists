// What the sidebar (sidebar.js), the checklists (sync.js) and the Break page (bridge.js) ask the extension for.
//
// It answers messages { what, args } with { ok: true, value } or { ok: false, error, detail }:
//   from a checklist, through sync.js
//     lists   args { mine, base } → { uid, lists }: the page's watchlists and the sidebar's made into one, or null while syncing
//             is off. When the sidebar's change, { what: 'lists' } is sent to every tab
//   from the Break page, through bridge.js. Whatnot's Seller API refuses a web page, so this asks it for a seller's shows and orders
//   (break/dev/lib/whatnot.js). It only reads. The token is kept here and goes to api.whatnot.com and nowhere else: never give it to a page.
//     hello   { version, token: whether there is one that can be used }
//     shows   [{ id, title, status, at, created }]   live ones first, then by date, latest first
//     sales   args { show, since, to, known } → { top, orders: [{ id, at, items: [{ id, title, price }] }] }
//             The show's orders that aren't in known. since: when the show was created, which no order of it is older than. to:
//             the top of the last answer, the newest order there was. It's read again from a page past that one. Cancelled and
//             failed orders, and giveaways, are left out, and so is who bought.
//     token   opens the settings, where the token is entered
//     owner   this browser is marked as the owner's
//   from the extension's own pages
//     has, save (args { token }), remove
// error is token (none, or refused), scope (detail: the permissions it needs), busy (too many requests), or net.
//
// chrome.storage.local: token; watch { uid, lists }, the sidebar's watchlists; sync, false when it's off; synced, when a checklist
// last answered; seller, whether the settings have the Whatnot token.
importScripts('lists.js');
const API = 'https://api.whatnot.com/seller-api/rest/v2';
const SITE = 'https://inniscor.github.io/inni_checklists/break/', WIDGETS = 'https://inniscor.github.io/inni_checklists/widgets/';
const WHATNOT = { origins: ['https://api.whatnot.com/*'] }; // asked for when a token is saved
const GAP = 125;        // ms between requests: Whatnot allows 10 a second
const PAGES = 100;      // of 50 orders, at most, in one answer
const AT_ONCE = 4;      // orders whose items are asked for together

// Only the extension's own pages and worker can read what's stored, not bridge.js and sync.js, which run beside a web page.
chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });

const fail = (error, detail) => Object.assign(new Error(error), { error, detail });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let next = 0;
async function turn() { const now = Date.now(), at = Math.max(now, next); next = at + GAP; if (at > now) await wait(at - now); }

const allowed = () => chrome.permissions.contains(WHATNOT);
const kept = async () => (await chrome.storage.local.get('token')).token || '';
async function ask(path, params = {}, token = null) {
  const key = token || await kept(); if (!key || !await allowed()) throw fail('token');
  for (let n = 1; ; n++) {
    await turn();
    let r;
    try { r = await fetch(`${API}${path}?${new URLSearchParams(params)}`, { headers: { Authorization: `Bearer ${key}`, Accept: 'application/json' }, credentials: 'omit', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(20000) }); } catch (e) { throw fail('net'); }
    if (r.ok) { try { return await r.json(); } catch (e) { throw fail('net'); } }
    if (r.status === 401) throw fail('token');
    if (r.status === 403) { const x = await r.json().catch(() => ({})); throw fail('scope', [].concat(x.required_scopes || []).map(String).join(', ')); }
    if (n >= 3 || (r.status !== 429 && r.status < 500)) throw fail(r.status === 429 ? 'busy' : 'net');
    await wait(Math.min(10, Number(r.headers.get('Retry-After')) || 2 * n) * 1000);
  }
}
const text = (x, n) => String(x ?? '').slice(0, n);
const time = (x) => Date.parse(x) || 0;

async function shows() {
  const lists = await Promise.all(['live', 'scheduled', 'stopped', 'ended'].map((status) => ask('/shows', { status, limit: 15 })));
  const all = lists.flatMap((x) => x.data || []).map((s) => ({ id: text(s.id, 80), title: text(s.title, 200), status: text(s.status, 20), at: time(s.scheduled_start_at) || time(s.created_at), created: time(s.created_at) }));
  return all.sort((a, b) => (b.status === 'live') - (a.status === 'live') || b.at - a.at);
}

async function itemsOf(order) {
  const out = []; let cursor = null;
  do {
    const got = await ask(`/orders/${encodeURIComponent(order.id)}/items`, { limit: 50, ...(cursor ? { cursor } : {}) });
    for (const x of got.data || []) out.push({ id: text(x.id, 80), title: text(x.purchased_item && x.purchased_item.title, 300), price: Math.round((Number(x.unit_price && x.unit_price.amount) || 0) * (Number(x.quantity) || 1) * 100) / 100 });
    cursor = got.next_cursor;
  } while (cursor);
  return { id: text(order.id, 80), at: time(order.created_at) || Date.now(), items: out };
}

async function sales({ show, since = 0, to = null, known = [] }) {
  const had = new Set(known), found = []; let cursor = null, top = null;
  for (let n = 0; n < PAGES; n++) {
    const got = await ask('/orders', { limit: 50, ...(cursor ? { cursor } : {}) }), list = got.data || [];
    if (n === 0) top = list.length ? text(list[0].id, 80) : null;
    for (const o of list) if (o.show_id === show && !had.has(o.id) && !['cancelled', 'failed'].includes(o.status) && o.transaction_type !== 'giveaway') { had.add(o.id); found.push(o); }
    cursor = got.next_cursor;
    if (!cursor || (to && list.some((o) => o.id === to)) || list.some((o) => time(o.created_at) && time(o.created_at) < since)) break;
  }
  const orders = [];
  for (let i = 0; i < found.length; i += AT_ONCE) orders.push(...await Promise.all(found.slice(i, i + AT_ONCE).map(itemsOf)));
  return { top, orders };
}

// A token is kept once Whatnot takes it for both of the things it's for.
async function save({ token }) {
  const t = String(token || '').trim(); if (!/^wn_[\w.\-]+$/.test(t)) throw fail('token');
  await ask('/shows', { limit: 1 }, t); await ask('/orders', { limit: 1 }, t);
  await chrome.storage.local.set({ token: t });
}

// ---------- watchlists ----------
// One change at a time, the sidebar's included (sidebar.js takes the same lock).
function lists({ mine, base }) {
  return navigator.locks.request('lists', async () => {
    const { watch, sync } = await chrome.storage.local.get(['watch', 'sync']); if (sync === false) return null;
    const had = watch || { uid: crypto.randomUUID(), lists: [] };
    const now = Lists.merge(Lists.clean(mine), had.lists, base && base.uid === had.uid ? Lists.clean(base.lists) : null);
    await chrome.storage.local.set({ synced: Date.now(), ...(watch && Lists.same(now, had.lists) ? {} : { watch: { uid: had.uid, lists: now } }) });
    return { uid: had.uid, lists: now };
  });
}
chrome.storage.onChanged.addListener(async (c, area) => {
  if (area !== 'local' || !(c.watch || (c.sync && c.sync.newValue !== false))) return;
  for (const t of await chrome.tabs.query({})) chrome.tabs.sendMessage(t.id, { what: 'lists' }).catch(() => {}); // most tabs have nobody listening
});
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

const PAGE = {
  hello: async () => ({ version: chrome.runtime.getManifest().version, token: !!await kept() && await allowed() }),
  shows, sales, token: async () => { await chrome.storage.local.set({ seller: true }); await chrome.tabs.create({ url: chrome.runtime.getURL('sidebar.html#settings') }); },
  owner: () => chrome.storage.local.set({ seller: true }),
};
const OWN = { has: async () => !!await kept(), save, remove: () => chrome.storage.local.remove('token') };

chrome.runtime.onMessage.addListener((m, sender, answer) => {
  const url = sender.url || '', does = sender.id !== chrome.runtime.id ? null : url.startsWith(chrome.runtime.getURL('')) ? OWN : url.startsWith(SITE) && sender.frameId === 0 ? PAGE : url.startsWith(WIDGETS) ? { lists } : null;
  const what = m && String(m.what); if (!does || !Object.hasOwn(does, what)) return false;
  Promise.resolve().then(() => does[what](m.args || {})).then((value) => answer({ ok: true, value: value ?? null }), (e) => answer({ ok: false, error: e.error || 'net', detail: e.detail || '' }));
  return true;
});
