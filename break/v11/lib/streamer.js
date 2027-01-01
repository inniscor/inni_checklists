// Streamer mode, for a window that's on a stream: a break being sold shows asking and sold prices, and leaves out what it
// costs, what it has to bring in and what's written in notes. It belongs to one window (sessionStorage "bk:streamer"),
// so another window on the same break keeps every number, and a reload keeps the mode.
//
//   Streamer.on()            whether this window is in streamer mode
//   Streamer.mount({ changed })   the button in the page's footer (#stream)
//   Streamer.render(show)    draws it; show: whether this page has the mode
(function () {
  const KEY = 'bk:streamer', { $ } = Page;
  // Kept in memory too, for a browser that can't store it.
  let on = false, host = null;
  try { on = sessionStorage.getItem(KEY) === '1'; } catch (e) {}
  // A group of people under a signal, which is faint while the mode is off.
  const ICON = `<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="14" cy="15.4" r="2.7"/><path d="M8.6 26v-.6a4.2 4.2 0 0 1 4.2-4.2h2.4a4.2 4.2 0 0 1 4.2 4.2v.6"/><circle cx="5.6" cy="16.8" r="2"/><circle cx="22.4" cy="16.8" r="2"/><path d="M1.6 25.4v-.3a3.5 3.5 0 0 1 3.5-3.5h.7M26.4 25.4v-.3a3.5 3.5 0 0 0-3.5-3.5h-.7"/><path class="signal" d="M9.6 9.2a6.2 6.2 0 0 1 8.8 0M6 5.2a11.3 11.3 0 0 1 16 0"/></svg>`;
  const STYLES = `
  /* The footer keeps its height whether or not it has Back to top, so showing that never changes the page's length. */
  .pfoot { position: relative; min-height: 68px; }
  .stream { position: absolute; right: 0; top: 13px; display: grid; place-items: center; width: 44px; height: 44px; padding: 0; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); color: var(--ink); cursor: pointer; } .stream[hidden] { display: none; }
  .stream svg { width: 28px; height: 28px; } .stream .signal { opacity: .3; } .stream:hover { border-color: var(--ink); }
  .stream[aria-pressed="true"] { border-color: var(--accent); background: var(--accent); color: #fff; } .stream[aria-pressed="true"] .signal { opacity: 1; stroke: var(--mustard); }
  @media print { .pfoot { display: none; } }`;
  function render(show) { const b = $('#stream'); b.hidden = !show; b.setAttribute('aria-pressed', String(on)); }
  function mount(h) {
    host = h;
    const s = document.createElement('style'); s.id = 'streamer-styles'; s.textContent = STYLES; document.head.appendChild(s);
    const b = $('#stream'); b.innerHTML = ICON;
    b.onclick = () => { on = !on; try { sessionStorage.setItem(KEY, on ? '1' : '0'); } catch (e) {} host.changed(); b.focus({ preventScroll: true }); };
  }
  window.Streamer = { on: () => on, mount, render };
})();
