# BRT
Trading card toolbox: checklists and tools for women's soccer trading cards, with the card data in Grist.

## User guide

BRT's checklists help you understand a trading card set and decide what to buy from it. You don't need an account. Open a set to start, or see [all of them by year](https://inniscor.github.io/inni_checklists/checklists/):

- [Donruss Optic](https://docs.getgrist.com/sYMudGfTRcz9/2026-Panini-Donruss-Optic-NWSL/p/10?style=singlePage) (2026 Panini, NWSL)
- [Crown Royale](https://docs.getgrist.com/pP9URx4nq9TW/2026-Panini-Crown-Royale-NWSL/p/10?style=singlePage) (2026 Panini, NWSL)
- [Prizm Black](https://docs.getgrist.com/pCMKPajFwTiu/2026-Panini-Prizm-Black-NWSL/p/10?style=singlePage) (2026 Panini, NWSL)
- [CONCACAF Collection](https://docs.getgrist.com/aM1DBKgpoTGw/2026-Parkside-CONCACAF-Collection/p/10?style=singlePage) (2026 Parkside, CONCACAF)
- [USWNT Thermal](https://docs.getgrist.com/utQsUmQ8gky5/2026-Parkside-USWNT-Thermal/p/10?style=singlePage) (2026 Parkside, USWNT)

Each set has three views, along the top of the page:

| View | What it tells you |
|---|---|
| Checklist | Which cards exist, and in which parallels |
| 1/1s | Which one-of-ones are still out there |
| Rankings | How teams and players compare |

Your search, pinned players and product stay with you as you move between views. The set's name at the top opens a menu with the sets you opened last and **All checklists**. In the row above it, **Checklists** also lists every set, **Watchlists** opens your lists, and **?** names every icon. On a phone, filters and grouping are behind the Filters and View buttons. With a keyboard, the first press of Tab on the Checklist or 1/1s offers **Skip to cards**.

### Checklist

Group the cards by subset, team or player, and narrow them with the filters. Click a card to see its parallels and print runs. A crossed-out number means the card has a different print run from the rest of its subset, or doesn't come in that parallel. **Export CSV**, in the menu under the set's name, downloads the cards you're looking at.

![The Checklist, with one card opened to its parallels](docs/user-guide/checklist.png)

### 1/1s

Every card with only one copy is Live, Pulled or Off market. Live means nobody has reported pulling it, so "20 of 26 live" is what's still unreported. If a status has a small arrow beside it, click it to change the status. You can undo a change for a few seconds.

![1/1s for Gotham FC, with the status menu open](docs/user-guide/ones.png)

### Rankings

Rank teams or players by Value %, or by a count such as autographs or live 1/1s. Click a team for a quick look at its players, or group by Player for a sortable table.

![Rankings, with Washington Spirit opened to its players](docs/user-guide/breakdown.png)

**Value %** is a team's or player's share of what the set's boxes hold. It's an estimate for comparing cards within one set. It isn't a price, and it can't be compared between sets.

### Team pages, player pages and watchlists

A blue stripe with an arrow opens a page with all of a team's or player's cards. In the player table, click anywhere on a row.

![A player's page](docs/user-guide/player.png)

A watchlist marks the players you follow with an icon wherever they appear, without changing the counts or values of their team. Add someone from her page, and manage your lists in **Watchlists**, at the top. Its menu has a switch for each list that turns its icons on or off, and an arrow that opens the list's page. Watchlists are saved in your browser and work across every set. To move one to another device, export it while editing the list, then press **Import** on the Watchlists page there.

## Which components each page loads
`versions.json` sets it for the live and dev pages, in one place:

```json
"live": {
  "checklists": { "nav": "v4", "shared": "v3" },
  "widgets": { "nav": "v4", "shared": "v3" },
  "break": { "nav": "v4", "shared": "v3" }
}
```

| Name | Means |
|---|---|
| `widgets` | The checklists |
| `break` | Break |
| `checklists` | The page listing every set |
| `nav` | The navigation the page loads, from `nav/` |
| `shared` | The shared files the page loads, from `shared/` |

- **To give a page another version of a component,** or to go back to an older one, change its value in a pull request. Merging publishes it. The page itself needs no release.
- **It overrides the pages.** A page's script tags also name a version of each component, and the build replaces it with the one given here.
- **Live takes only numbered versions.** Dev takes those or `dev`, which is the work in progress.
- **Mistakes stop the build:** a version that doesn't exist, a misspelled name, or a component that's left out.
- **The pull request's tests run the live pages it affects,** with the components it gives them (`scripts/test-live.py`).
- **The pages aren't in it.** Grist links to the checklists' pages by address, so those stay as they are, and the live version of each page is the one in `widgets/LATEST`, `break/LATEST` or `checklists/LATEST`. A numbered page opened by its own address, such as `widgets/v17/`, gets the navigation of the live checklists, and the shared files its own script tags name.

## Widget channels

The site is published by the **Publish site** GitHub Actions workflow on every push to `main` (repo setting: Settings → Pages → Source → GitHub Actions). Each Grist doc points its custom widget at one of these folders:

| Folder | Who points here | Rule |
|---|---|---|
| `widgets/dev/` | Sandbox doc only | Work happens here. May break. |
| `widgets/latest/` | Live set docs (default) | Not in the repo. Generated at publish time from the version named in `widgets/LATEST`. |
| `widgets/v1/`, `v2/`, … | Any doc that needs a fixed version | Frozen once released. Never edit a released folder. |

A widget folder can hold more than `index.html`: it also has `lib/`, the components only the checklists use: `lib/breakdown.js` (the Rankings tab, called Breakdown up to v17) and `lib/setdoc.js` (which set the document is, and the visitor's access to it). Up to v18, `lib/` also holds that version's own copy of the [shared files](#shared-files). The header and the popups are the shared navigation's (see [Navigation](#navigation)). Folders up to v16 also have `breakdown.html`, which was Break inside Grist up to v14, with files of its own in `lib/`.

`break/` is the standalone Break page, a prototype served at `/break/`: an ordinary web page rather than a Grist widget, so a break can mix products from several sets. It reads every set listed in `sets.json` from its public Grist document (first the products of every set and the sets the open break uses, then the rest), keeps breaks and runs only in the browser, and shares its cards, values and lists with the checklists (see [Shared files](#shared-files)). It has its own dev folder and releases: see [Break](#break).

`checklists/` is the page listing every set by year, from `sets.json` (#156). Like Break it's an ordinary web page, so it goes by the owner's mark in the browser (see [Navigation](#navigation)). It's served at [`/checklists/`](https://inniscor.github.io/inni_checklists/checklists/), made from the version in `checklists/LATEST`, and its dev version at [`/checklists/dev/`](https://inniscor.github.io/inni_checklists/checklists/dev/) also lists the Sandbox. It's released and rolled back as Break is; its test is `python3 tests/checklists_page_test.py checklists/v1` (its folder).

### Shared files
`shared/` is what the checklists and Break both use, with versions of its own, like the navigation. Work happens in `shared/dev/`, which only the two dev pages load. The numbered folders are frozen once released. Checklists up to v18 carry their own copies in `lib/`, and Break up to v3 takes v14's.

| File | What it does |
|---|---|
| `page.js` | The theme and small helpers. Load it first |
| `setdata.js` | Reads a set's tables once, shaped the same for every page |
| `stats.js` | Team and player stats, and what a box's cards are worth. Break's costs come from it |
| `ranks.js` | Teams, players and spots as ranked cards or a table |
| `group.js` | The page of a team, a watchlist or a break's spot, and the card rows |
| `view.js` | Group by, Sort by, the sticky toolbar and Back to top |
| `search.js` | The search box and pinned players |
| `teams.js` | The Customize drawer, or only its box for codes on a page without the button |
| `watchlists.js` | Watchlists: their marks, their part of the drawer and their editor |
| `legend.js` | The ? panel |
| `steps.js` | The browser's Back and Forward |

A change there reaches both dev pages, so both pages' tests run on it. Note it under **Unreleased** in `shared/CHANGELOG.md`.

**To release,** copy `shared/dev/` to the next numbered folder, name it in `versions.json` for each live page that should have it, and turn **Unreleased** into that version and date. When the pages only need the new files, they need no release of their own. When a page changed along with them, release it in the same PR (see [Releasing](#releasing)).

**To roll back,** change `shared` back in `versions.json`.

Each set in `sets.json` has `url` (its Checklist page), which the set menu opens. `breakdown` pointed to its Break page, which has been deleted; only widgets up to v16 read it. Releases copy the whole folder, so each version keeps the components it was tested with.

Widget URL pattern: `https://inniscor.github.io/inni_checklists/widgets/<folder>/`

### Making a change
1. Work on a branch and open a pull request. The **Widget tests** workflow runs `tests/widget_test.py` on every PR that touches the widget, `sets.json` or the tests; run it locally with `python3 tests/widget_test.py` (see [Tests](#tests)). When a PR changes `widgets/LATEST` or `versions.json`, it tests what that makes live too.
2. Note the change under **Unreleased** in `widgets/CHANGELOG.md`. If it needs something new in the docs (a table, a column, an access rule), make that change in the sandbox doc and list it under a **Requires** heading in the changelog. The live docs and the template catch up at release.
3. Merge to `main`. The site republishes `widgets/dev/`, so only the sandbox doc sees the change. GitHub Pages caches pages for about 10 minutes, so wait and reload the widget before testing in the sandbox.

### Releasing
1. **Bring the live docs up to date first.** Check the **Requires** notes under Unreleased and make each change in every live set doc, so the new version finds what it needs the moment it goes live.
2. **Open one release PR** that:
   - copies `widgets/dev/` to the next numbered folder (e.g. `widgets/v4/`), and in the copy's `index.html` changes `nav/dev/` to `nav/latest/` and `shared/dev/` to the numbered version it goes live with, its only edits,
   - releases the [shared files](#shared-files) in the same PR if they changed since their last version,
   - renames **Unreleased** in `widgets/CHANGELOG.md` to the version and date (e.g. `## v4 — 2026-12-01`) and adds a fresh **Unreleased** section above it,
   - changes `widgets/LATEST` to the new version,
   - if the release has **Requires** notes, refreshes the template from the sandbox doc, which already has the changes (see [Updating the template](#updating-the-template)).

   Run `python3 tests/widget_test.py widgets/v4` against the new folder before merging.
3. **Merge it.** Every doc on `latest/` picks up the new version; pinned docs don't change.
4. **Check each live doc** about 10 minutes later: reload it and confirm the new version loaded and reads its data.

Never change a live doc's custom widget URL as part of a release. Grist resets the widget's access to "none" when its URL changes, and the widget stops loading until access is set back to **Full document access**. Docs on `latest/` don't need a URL change.

`widgets/CHANGELOG.md` is one continuous log for every version; it isn't copied into version folders.

### Pinning a doc
Set the doc's custom widget URL to a numbered folder instead of `latest/`.

### Rolling back
Change `widgets/LATEST` back to the previous version and push, or pin the affected doc to the previous version.

Going back to v18 or earlier also needs `shared` taken out of the live `widgets` line in `versions.json`: those versions have their own copies. The site doesn't build until it is.

Before going back to v14 or earlier, hide `Products.Box_Price` from everyone but the owner again, with an access rule. Those versions show a Break link to anyone who can read it, and the Break pages are gone.

Break and the navigation have their own versions: see [Break](#break) and [Navigation](#navigation).

### Break
Break is released apart from the widgets, in the same way:

| Folder | Address | Rule |
|---|---|---|
| `break/dev/` | [`/break/dev/`](https://inniscor.github.io/inni_checklists/break/dev/) | Work happens here. Changes with every merge. May break. |
| Not in the repo | [`/break/`](https://inniscor.github.io/inni_checklists/break/) | Live. Generated at publish time from the version named in `break/LATEST`. |
| `break/v1/`, … | `/break/v1/`, … | Frozen once released. Never edit a released folder. |

- **Dev and live don't share breaks.** They're on one web address, so dev puts `dev:` before every name it saves in the browser (`lib/channel.js`), except the owner's mark, which is one for both. To try a real break in dev, export it from live and import its code there. Dev says so in its header, and has an orange line along the top.
- **All numbered versions share live's saved data.** A new version has to open what the last one saved, and shouldn't save it in a way that the last one can't read, or rolling back would lose breaks.
- **`sets.json` and Grist are shared.** A change there reaches dev and live alike.

**To change Break,** edit `break/dev/`, run `python3 tests/break_page_test.py`, and note the change under **Unreleased** in `break/CHANGELOG.md`.

**To release,** open one PR that copies `break/dev/` to the next numbered folder, names it in `break/LATEST`, and turns **Unreleased** in `break/CHANGELOG.md` into that version and date, with a fresh **Unreleased** above it. In the copy's `index.html`, change `nav/dev/` to `nav/latest/` and `shared/dev/` to the numbered version it goes live with; those are its only edits. Run `python3 tests/break_page_test.py break/v3` (its folder) first.

**To roll back,** change `break/LATEST` to the previous version. For v3 or earlier, also change `"shared": "v3"` to `"widgets": "v14"` in the live `break` line of `versions.json`: those versions take the shared files from there.

### Navigation
`nav/` is the header, its row of tabs, and the menus and sheets that open over a page. It has versions of its own, so it can change without releasing the pages that use it.

| Folder | Who loads it | Rule |
|---|---|---|
| `nav/dev/` | The Sandbox (`widgets/dev/`), `break/dev/` and `checklists/dev/` | Work happens here. Changes with every merge. |
| `nav/latest/` | Numbered pages that aren't live | Not in the repo. Generated at publish time: the navigation of the live checklists. |
| `nav/v1/`, … | The live pages, as `versions.json` says | Frozen once released. Never edit a released folder. |

- **A new version only adds.** Released pages can't be changed, and they get every new version at once. So nothing a page can call or pass in may be removed, renamed or made to mean something else. The top of `nav.js` lists it all, and `tests/nav_test.py` checks it. A change that can't keep to this needs a new address, which pages move to when they're next released.
- **A released page never loads `nav/dev/`.** When you copy a dev folder to a numbered one, change its `nav/dev/` to `nav/latest/`. The site doesn't build until you do.
- Widgets up to v16 and Break v1 have a navigation of their own (`lib/nav.js`), which this doesn't reach.

**The row of products** is at the top of the header when a page asks for it, with `row` in `Nav.header`; the top of `nav.js` describes it. Checklists do from v20 on, Break from v5 on, and the page listing every set.
- **The products are listed in one place,** `PRODUCTS` in `nav.js`, with their addresses and whether they're listed. Checklists is, and Breaks isn't.
- **An unlisted product** is in the row only when the page says that the visitor is the owner, or when it's the page they're on. The owner also gets the Live / Dev switch. When a page doesn't know who the visitor is, they get the visitor's row. A checklist knows, from the role that Grist gives. Break and the page listing every set go by a mark in the browser (`Nav.owner()`), left by opening either of them once with `#owner` at the end of the address. That's once for each browser, and again if its saved data is cleared.
- **BRT's mark** is at its start (`nav/dev/`, #162). `brand/` has the other forms: the full mark, the tab icon and the picture for shared links. It isn't versioned, so a change there goes live when it's merged.
- **This hides things and doesn't protect them.** The repository and the site are public, and an unlisted page opens by its address.

**To change it,** edit `nav/dev/`, run `python3 tests/nav_test.py` and the tests of the pages that use it, and note the change under **Unreleased** in `nav/CHANGELOG.md`.

**To release,** open one PR that copies `nav/dev/` to the next numbered folder, names it in `versions.json` for each live page that should have it, and turns **Unreleased** into that version and date, with a fresh **Unreleased** above it. The PR's tests also run the live widgets and Break with it, and the release before each (`scripts/test-live.py`).

**To roll back,** change `nav` back in `versions.json`. To hold back one page, change it for the other only.

### Building locally
`bash scripts/build-site.sh` writes the site to `_site/`. It fails if `versions.json` or a `LATEST` has a mistake, if a released page loads `nav/dev/`, or if `widgets/latest/`, `nav/latest/` or a file it makes in `break/` or `checklists/` was committed.

## Set list

`sets.json` (at the site root) lists the checklists that the widget's set switcher and Break link to, grouped by year (`"years": [{ "year": "2026", "sets": [...] }]`). Each set has an `order` number, a `name`, an optional `sub` line, the Grist `doc` ID (used to mark the set you're in) and a `url`. Each year lists its sets by `order`, lowest first. Featured lists them highest first. Number sets in steps of 10 (10, 20, 30…) so a new set can slot in between without renumbering the rest. Sets without an `order` go last. Keep the file in ascending order too, since widgets before v5 list sets in file order (Featured included). Leave out `url` (and `doc`) for a set that isn't ready yet, such as a "Coming Soon..." entry: it's listed dimmed and can't be clicked. Add the link once the doc is ready. Add `"featured": true` to show a set in the **Featured** section at the top of the menu as well as under its year; if more than three are marked, the three with the highest `order` are shown. The menu opens with Featured expanded and the years collapsed, and only one section is open at a time. Point `url` at the doc's Checklist page with `?style=singlePage` so it opens without Grist's side panel and header. Adding a set is a one-line change here; no doc or widget change is needed. Break reads the same list and offers every set in it that has a `doc`. Widgets from v1 to v3 don't read it.

`sets.json` isn't versioned: a change to it reaches every doc on v4 or later as soon as the site republishes, without a widget release.

### Adding a new set
1. Import `schema/checklist-template.grist` in Grist (Add New → Import Document) and fill in the checklist data.
2. Fill in **Teams**: one row per team exactly as written in `Cards.Team`, with its hex `Color`.
3. Open the Checklist page and check that the custom widget has **Full document access** and loads.
4. Share it the same way as the other set docs, and take its Checklist page link with `?style=singlePage` added.
5. Fill in `Products.Box_Price` and **Box_Facts**, which Break uses to price the set's boxes.
6. Add the set to `sets.json` under its year (order, name, sub line, doc ID, that link). Mark it `"featured": true` to show it at the top; of the featured sets, only the three with the highest `order` appear there.

## Schema

`schema/` holds the document structure every set doc is built from:

- `checklist-template.grist`: an empty Grist document with every table, formula, page, access rule and the checklist widget (pointed at `widgets/latest/`). To start a new set, import it in Grist (Add New → Import Document) and fill in the data. Fill in **Teams** too (each team exactly as written in `Cards.Team`, with its hex `Color`); the widget shades rows from the calculated `Tint` and skips teams without one.
- `schema.json`: a readable copy of the same structure, generated from the template. The template is binary, so review changes here.

### Changing the schema
A schema change (a table, column, formula, page or access rule) moves through the docs in this order:

1. **Sandbox, while developing.** Make the change in the sandbox doc and list it under **Requires** in `widgets/CHANGELOG.md` (see [Making a change](#making-a-change)).
2. **Live docs, at release.** Make the same change in every live set doc before the release PR is merged ([Releasing](#releasing), step 1). The template only shapes new docs; existing docs keep their structure until they're changed by hand.
3. **Template, in the release PR.** Refresh the template from the sandbox, as below.

### Updating the template
1. Download the sandbox doc as a template (no data) and run:
   `python3 scripts/grist_schema.py import <downloaded>.grist`
   This refuses files that contain rows, replaces any email addresses Grist stored in the document's history, points the widget at `latest/`, and regenerates `schema.json`.
2. Review the `schema.json` diff: it should show only the changes listed under **Requires**. Anything else means the sandbox has drifted; fix the sandbox and download again.
3. Commit both files in the release PR. The **Schema check** workflow fails if they don't match or if the template contains an email address.

`python3 scripts/grist_schema.py dump <file>.grist` prints the schema of any `.grist` file, which is handy for comparing a live doc's download against the template.

## Tests

`tests/widget_test.py` loads a widget folder in a headless browser with sample data (`tests/fixtures/demo.json`) and checks layout, team shading and multi-team cards, the 1/1 status menu and the Pulls changes it makes, the Status filter, watchlists and the set switcher, at desktop and phone widths. It also runs the widget inside a frame with a stand-in Grist API.

```
pip install playwright
python3 -m playwright install chromium
python3 tests/widget_test.py              # widgets/dev
python3 tests/widget_test.py widgets/v4   # a release folder
```

`python3 tests/break_page_test.py` does the same for Break, with two stand-in sets: `break/dev` unless you name another folder. It also builds the site and checks that dev and live keep their saved breaks apart.

`python3 tests/nav_test.py` tests the shared navigation by itself: `nav/dev` unless you name another folder.

`python3 tests/versions_test.py` tests `versions.json`, the `LATEST` files and what the site makes of them. `python3 scripts/test-live.py --all` tests everything that's live, with the parts it loads there.

Set `CHROME_PATH` to use an installed Chrome instead. The scripts exit non-zero if a check fails or the page throws an error. `tests/` isn't published to the site.
