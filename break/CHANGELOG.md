# Break changelog

All changes to the Break page, newest first. **Unreleased** describes what's in `break/dev/` and not yet in a numbered version.

## Unreleased

- **Navigation in the header** (#141). The break's name opens a menu with the last three breaks opened, the Active and Finished lists, New break and Duplicate. The row under it links to the checklists its boxes come from and to every checklist by year. Where that row is too narrow, as on phones, the box names link to their checklists instead.
- **Active and Finished lists,** with each break's checklists, status and total.
- **One break, one run.** A started break is listed as its run, and finishing it moves it to Finished. Duplicate sets the same break up again. A break run more than once before this has a row for each run.
- Deleting a run that's still going brings back the break's setup. Deleting a finished break removes its setup too, unless another run used it.
- An imported break is shown at once, even when a run was open.
- Saved breaks now keep when they were last saved, and the browser keeps the last breaks opened (`bk:recent`). v1 can still read everything saved.
- **The header is drawn by the shared navigation** (`nav/`), which has versions of its own (#144). Nothing looks or works differently. A release of Break has to load `nav/latest/` in place of `nav/dev/`, so the navigation needs a release first.
- The search box no longer shows for a moment while the page loads, when what opens has none: a finished break, or no breaks.

## v1 — 2026-12-23

The first numbered version: Break as it was on that day, with a dev copy beside it (#118). Nothing about using it changes, and breaks and runs already saved still open.
