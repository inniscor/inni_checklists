// What every page starts from: the theme (colors, type, buttons, chips, search box, toast) and the small helpers.
// Load it first; a page's own styles come after it and can override it.
//   Page.$ / esc / int / pct / store / icons      helpers; store keeps a value in this browser under "cl:<key>"
//   Page.demo, Page.inGrist, Page.fetchTable(t)   where the data comes from: Grist, or the tests' window.DEMO_DATA
//   Page.toast(message, undo)                     a short message; undo(), when given, adds an Undo button
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const int = (n) => Math.round(n).toLocaleString('en-US');
  const pct = (x) => x === 0 ? '0%' : x < 0.001 ? '<0.1%' : (x * 100).toFixed(1) + '%';
  const store = {
    get(k, d) { try { const v = localStorage.getItem('cl:' + k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('cl:' + k, JSON.stringify(v)); } catch (e) {} },
  };
  const svg = (d) => `<svg class="ico" viewBox="0 0 12 12" aria-hidden="true">${d}</svg>`, line = (d, w, more = ' stroke-linejoin="round"') => svg(`<path d="${d}" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round"${more}/>`);
  const icons = { chev: line('M4.5 2.5 8 6l-3.5 3.5', 1.8), caret: line('M3 4.6 6 7.6l3-3', 1.7), check: line('M2.4 6.3 4.9 8.7 9.7 3.5', 1.9), x: line('M3.6 3.6l4.8 4.8m0-4.8-4.8 4.8', 1.6, '') };

  const demo = window.DEMO_DATA || null;
  const inGrist = !demo && !!window.grist && window.self !== window.top;
  const fetchTable = async (t) => demo ? demo[t] : grist.docApi.fetchTable(t);

  let timer;
  function toast(msg, undo) {
    const t = $('#toast');
    t.innerHTML = `<span>${esc(msg)}</span>` + (undo ? '<button class="tundo">Undo</button>' : '');
    t.classList.toggle('act', !!undo); t.classList.add('show');
    if (undo) t.querySelector('.tundo').onclick = () => { t.classList.remove('show'); undo(); };
    clearTimeout(timer); timer = setTimeout(() => t.classList.remove('show'), undo ? 6000 : 2600);
  }

  const STYLES = `
  :root {
    --bg: #F5F3EF; --surface: #FFFFFF; --ink: #161616; --muted: #5E5A52; --line: #E3DFD7;
    --pitch: #B85A22; --pitch-soft: #F6E7DC; --slab: #33301F; --focus: #2B5C8F;
    --accent: #2B5C8F; --olive: #33301F; --mustard: #E9B824; --red: #C62828; --sold: #0F7A55;
    --radius-s: 6px; --radius-m: 8px;
    --cond: "Barlow Condensed", "Arial Narrow", sans-serif; --body: "Barlow", system-ui, sans-serif;
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  html, body { margin: 0; background: var(--bg); color: var(--ink); font: 15px/1.45 var(--body); }
  button, input { font: inherit; color: inherit; }
  :focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 0 12px 48px; }
  .ico { width: 12px; height: 12px; display: block; flex: none; }
  .chev { display: inline-grid; place-items: center; }
  .vh { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); clip-path: inset(50%); white-space: nowrap; }
  /* The toolbar: the search box with its suggestions, and a row of chips. shared/view.js makes it stick. */
  .search { position: relative; }
  @media (max-width: 600px) { #q { min-height: 44px; } .btn, .bbtn { min-height: 44px; } }
  #q { width: 100%; height: 42px; padding: 9px 11px; border: 1px solid #D6D2C9; border-radius: 6px; background: var(--surface); font-size: 16px; }
  .suggest { position: absolute; z-index: 6; left: 0; right: 0; top: calc(100% + 4px); margin: 0; padding: 4px; list-style: none; background: var(--surface); border: 1px solid var(--line); border-radius: 6px; box-shadow: 0 6px 18px rgba(20, 33, 46, .12); }
  .suggest .shead { padding: 4px 8px 2px; font-size: 12px; color: var(--muted); }
  .suggest li[role="option"] { padding: 7px 8px; border-radius: 4px; cursor: pointer; font-size: 15px; }
  .suggest li[role="option"] small { color: var(--muted); margin-left: 6px; }
  .suggest li[aria-selected="true"], .suggest li[role="option"]:hover { background: var(--bg); }
  .row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; background: var(--surface); color: var(--ink); border: 1px solid var(--ink); border-radius: 999px; padding: 4px 6px 4px 11px; font-size: 14px; cursor: pointer; }
  .chip span { display: inline-grid; place-items: center; width: 14px; height: 14px; } .chip .ico { width: 12px; height: 12px; }
  .link { border: 0; background: none; color: var(--focus); padding: 4px 2px; cursor: pointer; font-size: 14px; }
  a.btn { display: inline-block; color: inherit; text-decoration: none; }
  .btn { border: 1px solid var(--ink); background: var(--surface); border-radius: 6px; padding: 6px 12px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  .btn:hover { background: var(--ink); color: #fff; }
  .btn.dark { background: var(--accent); border-color: var(--accent); color: #fff; }
  .btn.ghost { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 999px; padding: 4px 12px; font-weight: 500; font-size: 14px; } .btn.ghost .ico { width: 15px; height: 15px; }
  .btn.ghost:hover { background: var(--surface); color: var(--ink); border-color: var(--ink); }
  .empty { text-align: center; color: var(--muted); padding: 32px 12px; } .empty .ebig { font: 800 34px var(--cond); color: var(--ink); margin: 0 0 10px; }
  .toast { position: fixed; left: 50%; bottom: 16px; transform: translateX(-50%); z-index: 40; background: var(--olive); color: #fff; padding: 10px 14px; border-radius: 6px; font-size: 14px; max-width: 92vw; opacity: 0; pointer-events: none; transition: opacity .2s; }
  .toast.show { opacity: 1; } .toast.act { pointer-events: auto; display: flex; align-items: center; gap: 16px; }
  .tundo { border: 0; background: none; color: var(--mustard); font-weight: 700; cursor: pointer; padding: 2px 4px; }
  @media (prefers-reduced-motion: reduce) { *, .chev { transition: none !important; } }`;
  const s = document.createElement('style'); s.id = 'page-styles'; s.textContent = STYLES; document.head.appendChild(s);
  window.Page = { $, esc, int, pct, store, icons, demo, inGrist, fetchTable, toast };
})();
