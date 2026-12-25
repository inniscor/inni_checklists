// Which Break this is. The page loads this file first.
//
//   /break/dev/   work in progress, changed by every merge
//   /break/       live: a copy of the version named in break/LATEST (scripts/build-site.sh); /break/v1/ and later are the
//                 numbered versions themselves
//
//   Channel.dev    whether this is dev
//   Channel.root   the site's address, whichever folder this page is in: sets.json is there
//
// Both are on one web address, so they would share the browser's saved breaks, runs and choices. On dev, localStorage and
// sessionStorage are replaced by stand-ins that put "dev:" before every name ("dev:bk:breaks"), so nothing done there can
// reach a real break, whichever shared file saves it. Every numbered version uses the plain names, so they all open the
// same breaks. The same file serves dev and the versions: a release copies break/dev/ and changes nothing.
(function () {
  // The owner's mark (Nav.owner) is one for the whole site.
  const PRE = 'dev:', SHARED = ['cl:owner'], named = (k) => SHARED.includes(k) ? k : PRE + k, dev = /\/break\/dev\//.test(location.pathname);
  if (dev) {
    for (const name of ['localStorage', 'sessionStorage']) {
      // The browser's own, read at each use: where storage is blocked that throws, which every caller expects.
      const get = (Object.getOwnPropertyDescriptor(window, name) || Object.getOwnPropertyDescriptor(Window.prototype, name)).get, at = () => get.call(window);
      Object.defineProperty(window, name, { configurable: true, value: {
        getItem: (k) => at().getItem(named(k)), setItem: (k, v) => at().setItem(named(k), v), removeItem: (k) => at().removeItem(named(k)),
      } });
    }
    // Another tab saved something: dev hears only of dev's, by its plain name.
    window.addEventListener('storage', (e) => {
      if (!e.isTrusted) return;
      e.stopImmediatePropagation();
      if (e.key && e.key.startsWith(PRE)) window.dispatchEvent(new StorageEvent('storage', { key: e.key.slice(PRE.length), oldValue: e.oldValue, newValue: e.newValue }));
    });
    document.documentElement.classList.add('isdev');
  }
  window.Channel = { dev, root: new URL(location.pathname.replace(/break\/.*$/, ''), location.origin).href };
})();
