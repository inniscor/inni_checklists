// The search box: typing filters the page as before, and matching players also appear in a dropdown so they can be
// pinned as chips. Case and accents are ignored.
//   const search = Search.mount({ players, pinned, label, typed, pin, enabled })   once
//     players() → every name; pinned() → the names already pinned; label(name) → the small text after a name
//     typed(text): the box changed; pin(name): one was picked; enabled() (optional): false hides the dropdown
//   search.render()   call in the page's render; search.clear() empties the box
(function () {
  const { $, esc } = Page;
  function mount({ players, pinned, label, typed, pin, enabled = () => true }) {
    const q = $('#q'), box = $('#suggest'); let found = [], at = -1;
    const pick = (name) => { clear(); pin(name); };
    function clear() { q.value = ''; at = -1; typed(''); }
    function render() {
      const n = MyTeams.norm(q.value);
      found = n.length >= 2 && document.activeElement === q && enabled() ? players().filter((p) => MyTeams.norm(p).includes(n) && !pinned().has(p)).slice(0, 8) : [];
      if (at >= found.length) at = found.length - 1;
      box.hidden = !found.length;
      q.setAttribute('aria-expanded', !!found.length); q.setAttribute('aria-activedescendant', at >= 0 ? 'sug-' + at : '');
      box.innerHTML = found.length ? '<li class="shead" role="presentation">Pin a player</li>' + found.map((p, i) => `<li role="option" id="sug-${i}" data-pin="${esc(p)}" aria-selected="${i === at}">${esc(p)}${label(p) ? `<small>${esc(label(p))}</small>` : ''}</li>`).join('') : '';
    }
    function hide() { found = []; at = -1; box.hidden = true; q.setAttribute('aria-expanded', 'false'); }
    q.oninput = () => { at = -1; typed(q.value); };
    q.onfocus = render;
    q.onkeydown = (e) => {
      if (!found.length) return;
      const n = found.length;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = e.key === 'ArrowDown' ? (at + 1) % n : (at <= 0 ? n - 1 : at - 1); render(); }
      else if (e.key === 'Enter' && at >= 0) { e.preventDefault(); pick(found[at]); }
      else if (e.key === 'Escape') hide();
    };
    box.onmousedown = (e) => e.preventDefault(); // keep focus in the search box
    box.onclick = (e) => { const li = e.target.closest('[data-pin]'); if (li) pick(li.dataset.pin); };
    document.addEventListener('click', (e) => { if (!e.target.closest('.search')) hide(); });
    return { render, clear };
  }
  window.Search = { mount };
})();
