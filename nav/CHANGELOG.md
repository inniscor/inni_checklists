# Navigation changelog

All changes to the shared navigation, newest first. **Unreleased** describes what's in `nav/dev/` and not yet in a numbered version.

## Unreleased

## v6 — 2027-01-01

- A clipboard icon, `clip`, for `icons` in `Nav.header`.

## v5 — 2026-12-30

- **Icons by the title** (#217), for what acts on the thing it names. A page asks for them with `icons` in `Nav.header`: Break has Duplicate, Export and Delete, and a checklist has Export CSV. Each shows its name on hover and keyboard focus. On phones, several are on a row under the title.

## v4 — 2026-12-25

- `watchlists.pick` is given its button, and `watchlists.menu` says that it opens a menu (#182).

- **No link carries the owner's mark any more.** Opening Break or the page listing every set once with `#owner` at the end of the address marks the browser, so an address that's copied and sent never does.

- **BRT's mark comes first in the row of products** (#162). "Trading card toolbox" is beside it where there's room, and never on phones. Pages with the row get it without a release.
- The browser tab of a page outside Grist has BRT's icon. `Nav.pageTitle()` names the tab after what's open.

## v3 — 2026-12-25

- **A row of products at the top** (#155): Checklists and Breaks, then Watchlists and the ? button. A page asks for it with `row` in `Nav.header`; without it, the header is as it was. Checklists v20, Break v5 and the page listing every set ask for it.
  - Breaks is unlisted: it's left out unless the page says that the visitor is the owner, or it's the page they're on. The owner also gets a Live / Dev switch.
  - Under the row, the title's menu is always recent ones, all of them, then actions. A page's main action is beside the title, and a single tab isn't drawn.
  - On phones the action and the switch are in the title's menu. At 320px Watchlists shows its icon alone.
  - An owner's links to other products end in `#owner`. `Nav.owner()` takes that as the mark that a browser is theirs, for the pages outside Grist, and remembers it.
  - `Nav.versions()` gives a page's own title menu the switch on phones.
- `Nav.address()` gives a product's address.
- A tool can show a character (`text`) in place of an icon.

## v2 — 2026-12-24

The live checklists (v18) and live Break (v3) load it. Neither page needs a release.

- **On phones, a tab that was left no longer looks selected.** After going back with the browser's Back, the tab tapped last stayed as white as the selected one. The keyboard's focus now goes along too.

- **On phones, a sheet stays open while it's swiped.** The checklists, a break's menu, the sort choices and the other sheets closed as soon as the page behind them scrolled, or the browser's address bar came or went. Now the page behind keeps still, and a sheet longer than the screen scrolls by itself. Dropdowns on wider screens still close when the page scrolls.

## v1 — 2026-12-23

The navigation becomes a component with versions of its own (#143): the header and its menus, the row of tabs, the checklists by year, and the menus and sheets the pages open. Break uses it from v2 on (#144). The checklist widgets come next (#145).
