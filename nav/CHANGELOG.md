# Navigation changelog

All changes to the shared navigation, newest first. **Unreleased** describes what's in `nav/dev/` and not yet in a numbered version.

## Unreleased

## v2 — 2026-12-24

The live checklists (v18) and live Break (v3) load it. Neither page needs a release.

- **On phones, a tab that was left no longer looks selected.** After going back with the browser's Back, the tab tapped last stayed as white as the selected one. The keyboard's focus now goes along too.

- **On phones, a sheet stays open while it's swiped.** The checklists, a break's menu, the sort choices and the other sheets closed as soon as the page behind them scrolled, or the browser's address bar came or went. Now the page behind keeps still, and a sheet longer than the screen scrolls by itself. Dropdowns on wider screens still close when the page scrolls.

## v1 — 2026-12-23

The navigation becomes a component with versions of its own (#143): the header and its menus, the row of tabs, the checklists by year, and the menus and sheets the pages open. Break uses it from v2 on (#144). The checklist widgets come next (#145).
