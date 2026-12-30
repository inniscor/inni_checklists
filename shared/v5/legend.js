// The legend: a ? beside Customize opens every icon in use with its name (owner, Dec 22). A dropdown on wider screens, a
// sheet on phones. It lists only what this set has.
//
// A page uses it like this:
//   Legend.mount({ data })   data() → shared/setdata.js's D. Uses the header's ? (#lgbtn), or adds one before
//     Customize. Load after
//     shared/ranks.js and shared/group.js.
(() => {
  const $ = (s) => document.querySelector(s), esc = Page.esc;
  let host = null, open = false; const phone = matchMedia('(max-width: 600px)');
  const X = '<svg class="ico" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 3l6 6M9 3l-6 6" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
  const sq = (k) => `<span class="ksq k-${k}">${Ranks.icon(k)}</span>`;
  // [[heading, [[icon, name]]]]
  function groups() {
    const D = host.data(), { PGLYPH, PGLYPH_CUSTOM, SLASH, STATES } = GroupView, k = D.kinds;
    return [
      ['Cards', [k.autos && [sq('auto'), 'Autograph'], k.mem && [sq('relic'), 'Memorabilia'], k.hits && [sq('case'), 'Case hit'], [PGLYPH, 'Parallels'], D.excByKey.size && [PGLYPH_CUSTOM, 'Custom print run'], D.rookies.size && ['<b class="rc">RC</b>', 'Rookie']]],
      ['1/1s', k.ones ? [[sq('ones'), 'Live'], [SLASH.pulled, STATES.pulled[0]], D.hasOffMarket && [SLASH.off, STATES.off[0]]] : []],
    ].map(([h, l]) => [h, l.filter(Boolean)]).filter(([, l]) => l.length);
  }
  function show(on) {
    open = on; const b = $('#lgbtn'), p = $('#legend'); b.setAttribute('aria-expanded', on); p.hidden = $('#lgscrim').hidden = !on;
    if (!on) return;
    p.innerHTML = `<div class="grab"></div><div class="lgh"><h2>Icons</h2><button class="lgx" aria-label="Close">${X}</button></div>` + groups().map(([h, l]) => `<h3>${esc(h)}</h3><ul>${l.map(([i, n]) => `<li><span class="lgi">${i}</span>${esc(n)}</li>`).join('')}</ul>`).join('');
    const r = b.getBoundingClientRect(); p.style.top = `${r.bottom + 8}px`; p.style.right = `${document.documentElement.clientWidth - ($('#custbtn') || b).getBoundingClientRect().right}px`;
    p.querySelector('.lgx').focus({ preventScroll: true });
  }
  const close = (focus) => { if (!open) return; show(false); if (focus) $('#lgbtn').focus({ preventScroll: true }); };
  const STYLES = `
  .bandrow .lgbtn { margin-left: auto; } .lgbtn b { font: 700 19px/1 var(--body); }
  .legend { position: fixed; z-index: 30; width: 300px; max-height: calc(100vh - 90px); overflow-y: auto; overscroll-behavior: contain; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 8px 24px rgba(20,33,46,.16); padding: 14px 18px 16px; }
  .lgh { display: flex; align-items: center; justify-content: space-between; } .lgh h2 { margin: 0; font: 800 20px var(--cond); letter-spacing: .04em; text-transform: uppercase; } .lgx { width: 32px; height: 32px; margin-right: -8px; display: grid; place-items: center; border: 0; background: none; cursor: pointer; } .lgx .ico { width: 16px; height: 16px; }
  .legend h3 { margin: 12px 0 4px; font: 700 12px var(--body); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); } .legend ul { list-style: none; margin: 0; padding: 0; } .legend li { display: flex; align-items: center; gap: 12px; min-height: 34px; font-size: 15px; }
  .lgi { flex: none; width: 28px; display: grid; place-items: center; } .lgi .pglyph { width: 20px; height: 20px; } .lgi .slash { width: 16px; height: 16px; } .lgi .rc { font-size: 12px; font-weight: 700; color: var(--accent); }
  .legend .grab { display: none; } .lgscrim { position: fixed; inset: 0; z-index: 29; }
  @media (max-width: 600px) { .legend .grab { display: block; } .legend { top: auto !important; left: 0; right: 0 !important; bottom: 0; width: auto; max-height: 88vh; border: 0; border-radius: 16px 16px 0 0; } .lgscrim { background: rgba(0,0,0,.4); touch-action: none; } .lgx { width: 44px; height: 44px; } }`;
  function mount(h) {
    host = h; const s = document.createElement('style'); s.textContent = STYLES; document.head.appendChild(s);
    if (!$('#lgbtn')) $('#custbtn').insertAdjacentHTML('beforebegin', '<button class="custbtn lgbtn" id="lgbtn" aria-haspopup="dialog" aria-expanded="false" aria-controls="legend" aria-label="Icons" title="Icons"><b aria-hidden="true">?</b></button>');
    document.body.insertAdjacentHTML('beforeend', '<div class="lgscrim" id="lgscrim" hidden></div><div class="legend" id="legend" role="dialog" aria-modal="true" aria-label="Icons" hidden></div>');
    $('#lgbtn').onclick = () => open ? close(true) : show(true); $('#lgscrim').onclick = () => close(false);
    $('#legend').onclick = (e) => { if (e.target.closest('.lgx')) close(true); };
    document.addEventListener('keydown', (e) => { if (!open) return; if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); } else if (e.key === 'Tab') { e.preventDefault(); $('#legend .lgx').focus(); } }, true); // Close is all there is to tab to
    window.addEventListener('scroll', () => { if (!phone.matches) close(false); }, { passive: true }); 
    // On phones the browser's address bar comes and goes as things scroll, which is a resize too: only a new width closes it there.
    let w = innerWidth; window.addEventListener('resize', () => { if (!phone.matches || innerWidth !== w) close(false); w = innerWidth; });
    // A swipe on a panel that fits the screen would scroll the page behind it.
    $('#legend').addEventListener('touchmove', (e) => { const l = $('#legend'); if (e.cancelable && phone.matches && l.scrollHeight <= l.clientHeight) e.preventDefault(); }, { passive: false });
    Nav.dragClose($('#legend'), () => close(true), '.grab, .lgh');
  }
  window.Legend = { mount };
})();
