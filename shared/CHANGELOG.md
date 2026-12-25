# Shared files changelog

All changes to the files the checklists and Break share, newest first. **Unreleased** describes what's in `shared/dev/` and not yet in a numbered version.

## Unreleased

## v3 — 2026-12-25

- `Watch.openMenu(button)`: the watchlists in a menu, each with its switch (#182).

## v2 — 2026-12-25

- **A page can do without the Customize button** (#157, #158). Its drawer is then only the box for a code to import or to copy, and the ? is one of the header's own tools.
- **Watchlists have a page of their own there** (`Watch.show()`), also when there are none: New list, Import, and a switch on each list. With the button, everything is as it was.

## v1 — 2026-12-24

- On phones, the ? panel stays open when the browser's address bar comes or goes, and swiping it doesn't scroll the page behind.

- The files both pages use become a component with versions of its own (#161). They're those of widget v18. What makes a section's heading stay in view moves here from the checklist's page, so Break has it too.
