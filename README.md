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

Your search, pinned players and product stay with you as you move between views. The set's name at the top opens a menu with the sets you opened last and **Index**, which lists every set. In the row above it, **Checklists** also lists every set, **Watchlists** opens your lists, and **?** names every icon. On a phone, filters and grouping are behind the Filters and View buttons. With a keyboard, the first press of Tab on the Checklist or 1/1s offers **Skip to cards**.

### Checklist

Group the cards by subset, team or player, and narrow them with the filters. Click a card to see its parallels and print runs. A crossed-out number means the card has a different print run from the rest of its subset, or doesn't come in that parallel. **Export CSV**, the arrow beside the set's name, downloads the cards you're looking at.

![The Checklist, with one card opened to its parallels](docs/user-guide/checklist.png)

### 1/1s

Every card with only one copy is Live, Pulled or Off market. Live means nobody has reported pulling it, so "20 of 26 live" is what's still unreported. If a status has a small arrow beside it, click it to change the status. You can undo a change for a few seconds.

![1/1s for Gotham FC, with the status menu open](docs/user-guide/ones.png)

### Rankings

Rank teams or players by Value, or by a count such as autographs or live 1/1s. Click a team for a quick look at its players, or group by Player for a sortable table.

![Rankings, with Washington Spirit opened to its players](docs/user-guide/breakdown.png)

**Value** is a team's or player's share of what the set's boxes hold. It's an estimate for comparing cards within one set. It isn't a price, and it can't be compared between sets.

### Team pages, player pages and watchlists

A blue stripe with an arrow opens a page with all of a team's or player's cards. In the player table, click anywhere on a row.

![A player's page](docs/user-guide/player.png)

A watchlist marks the players you follow with an icon wherever they appear, without changing the counts or values of their team. Add someone with **Watch** on her page, and manage your lists in **Watchlists**, at the top. Its menu has a switch for each list that turns its icons on or off, and an arrow that opens the list's page. Watchlists are saved in your browser and work across every set. To move one to another device, export it while editing the list, then press **Import** on the Watchlists page there.

## Which components each page loads
`versions.json` sets which version of the navigation and the shared files each page loads:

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

- **To change a component's version,** edit its value in a pull request. Merging publishes it.
- **The build writes these versions into each page's script tags.**
- **Live takes numbered versions.** Dev takes numbered versions or `dev`, the work in progress.
- **The build stops on a mistake:** an unknown version, a misspelled name or a missing component.
- **The pull request's tests run the live pages it affects,** with the components it gives them (`scripts/test-live.py`).
- **The live version of each page** is set in `widgets/LATEST`, `break/LATEST` and `checklists/LATEST`. Older numbered pages (widgets from v17, Break from v2, the page listing every set from v1) load the live checklists' navigation and the shared files they were released with.

## Widget channels

The site is published by the **Publish site** GitHub Actions workflow on every push to `main` (repo setting: Settings → Pages → Source → GitHub Actions). Each Grist doc points its custom widget at one of these folders:

| Folder | Who points here | Rule |
|---|---|---|
| `widgets/dev/` | Sandbox doc only | Work happens here. May break. |
| `widgets/latest/` | Live set docs (default) | Generated at publish time from the version named in `widgets/LATEST`. |
| `widgets/v1/`, `v2/`, … | Any doc that needs a fixed version | Frozen once released. Never edit a released folder. |

A widget folder holds `index.html` and `lib/`, the components only the checklists use: `lib/breakdown.js` (the Rankings tab) and `lib/setdoc.js` (which set the document is, and the visitor's access to it). The header and the popups come from the [navigation](#navigation), and the rest from the [shared files](#shared-files).

`break/` is the standalone Break page, a prototype served at `/break/`. A break can combine products from any set in `sets.json`. The page reads each set from its public Grist document (first the products of every set and the sets the open break uses, then the rest), saves breaks and runs in the browser, and uses the [shared files](#shared-files). It has its own dev folder and releases: see [Break](#break). The menu under a break's name goes to other breaks. **Active** lists the breaks being set up or sold, each with a bar of its sales, and **Sync** and **Sync all** for those with a Whatnot show (see [Whatnot extension](#browser-extension)). The icons by the name act on that break: Copy spots, Export and Delete. **Duplicate,** in its summary, starts a new break from it. **Pending,** a checkbox on a sold spot opened in the Sold list, marks a sale whose payment is still to come. **Copy spots** copies each spot's name, asking price and players as tab-separated rows, for the custom spot sheet of Whatnot's Breaks feature. **Streamer mode,** the icon at the right of the page's footer, is for a window that's on a stream: it shows asking and sold prices, and hides targets, totals, notes and unsold spots, in that window only (`lib/streamer.js`).

`checklists/` is the page listing every set by year, from `sets.json`. It's served at [`/checklists/`](https://inniscor.github.io/inni_checklists/checklists/), made from the version in `checklists/LATEST`. Its dev version, at [`/checklists/dev/`](https://inniscor.github.io/inni_checklists/checklists/dev/), also lists the Sandbox. Release it and roll it back the same way as [Break](#break); its changelog is `checklists/CHANGELOG.md` and its test is `python3 tests/checklists_page_test.py`.

### Shared files
`shared/` holds the files the checklists and Break both use. The page listing every set uses `page.js`. The folder has its own versions. Work happens in `shared/dev/`, which the dev pages load. The numbered folders are frozen once released.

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

A change there reaches every dev page, so the tests of all three run on it. Note it under **Unreleased** in `shared/CHANGELOG.md`.

**To release,** copy `shared/dev/` to the next numbered folder, name it in `versions.json` for each live page that should have it, and turn **Unreleased** into that version and date. If a page changed too, release it in the same PR (see [Releasing](#releasing)).

**To roll back,** change `shared` back in `versions.json`.

Widget URL pattern: `https://inniscor.github.io/inni_checklists/widgets/<folder>/`

### Making a change
1. Work on a branch and open a pull request. The **Widget tests** workflow tests the widgets, Break, the page listing every set, the navigation and `versions.json` on every PR that touches `widgets/`, `break/`, `checklists/`, `nav/`, `shared/`, `scripts/`, `tests/`, `sets.json` or `versions.json`. It also tests what the PR makes live: a release that matches its dev folder only for what depends on its address, as dev's tests cover the rest. After a merge the tests run again when `main` has something the PR's tests didn't. To run the tests locally, see [Tests](#tests).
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

Never change a live doc's custom widget URL as part of a release. Grist resets the widget's access to "none" when its URL changes, and the widget stops loading until access is set back to **Full document access**.

`widgets/CHANGELOG.md` covers every version.

### Pinning a doc
Set the doc's custom widget URL to a numbered folder instead of `latest/`.

### Rolling back
Change `widgets/LATEST` back to the previous version and push, or pin the affected doc to the previous version. Going back to v18 or earlier takes more steps: see [Older versions](#older-versions).

Break, the page listing every set and the navigation have their own versions: see [Break](#break) and [Navigation](#navigation).

### Break
Break is released apart from the widgets, in the same way:

| Folder | Address | Rule |
|---|---|---|
| `break/dev/` | [`/break/dev/`](https://inniscor.github.io/inni_checklists/break/dev/) | Work happens here. Changes with every merge. May break. |
| Generated | [`/break/`](https://inniscor.github.io/inni_checklists/break/) | Live. Made at publish time from the version named in `break/LATEST`. |
| `break/v1/`, … | `/break/v1/`, … | Frozen once released. Never edit a released folder. |

- **Dev and live keep separate breaks.** Dev saves under names starting with `dev:` (`lib/channel.js`). The owner's mark is the exception: one covers both (see [Navigation](#navigation)). To try a real break in dev, export it from live and import its code. Dev is labeled in its header and has an orange line along the top.
- **Numbered versions share live's saved breaks.** Each must open what the last one saved, and save in a form the last one can read. Otherwise a rollback loses breaks.
- **`sets.json` and Grist are shared.** A change there reaches dev and live alike.

**To change Break,** edit `break/dev/`, run `python3 tests/break_page_test.py`, and note the change under **Unreleased** in `break/CHANGELOG.md`.

**To release,** open one PR that copies `break/dev/` to the next numbered folder, names it in `break/LATEST`, and turns **Unreleased** in `break/CHANGELOG.md` into that version and date, with a fresh **Unreleased** above it. In the copy's `index.html`, change `nav/dev/` to `nav/latest/` and `shared/dev/` to the numbered version it goes live with; those are its only edits. Run `python3 tests/break_page_test.py break/v3` (its folder) first.

**To roll back,** change `break/LATEST` to the previous version. Going back to v3 or earlier takes another step: see [Older versions](#older-versions).

### Browser extension
`extension/` is a Chrome extension with two parts: the checklists in the browser's sidebar, and for sellers, the sales of a Whatnot show in Break.

**To install it,** open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick the `extension` folder. The extension's button in Chrome's toolbar opens the sidebar.

**To change it,** edit `extension/`, raise `version` in `manifest.json`, and run `python3 tests/sidebar_test.py` and `python3 tests/extension_test.py`. Whoever has it installed replaces the folder and presses its reload button in `chrome://extensions`.

#### Checklist sidebar
The sidebar lists the sets in `sets.json` and opens one at a time, from its public Grist document. It opens with the set that was open last. What was read last is kept, so a set opens at once and without a connection.

- **A checklist** has a search, filters by product, type and team, and a button for each watchlist, with how many of the cards it has. An opened card lists its parallels and leads to its players.
- **A player** has her rank, her cards, her live 1/1s, and **Watch**, which puts her on watchlists.
- **Watchlists** can be made, edited, switched on and off, and deleted.
- **Settings** has **Sync with checklist pages,** Import and Export for watchlist codes, and the Whatnot token in a browser marked as the owner's, or one where Break has asked for it.

| File | What it does |
|---|---|
| `sidebar.html`, `sidebar.css`, `sidebar.js` | The sidebar |
| `data.js` | Reads the sets and keeps what was read |
| `lists.js` | What a watchlist holds, its icons and its code, and how two copies of someone's watchlists become one |
| `sync.js` | Runs in every checklist's page, inside Grist too, and keeps its watchlists and the sidebar's the same |
| `background.js` | Holds the sidebar's watchlists and joins them with a checklist's. The messages it answers are listed at its top |
| `shared/` | Copies of some of the files in `shared/v6/`. An extension can't run scripts from a website. To use a newer version, copy all of them from it |

**How watchlists sync.** Both copies are compared with what they held when they last agreed. What was added or changed in either is kept. A list deleted in one goes from the other, unless it was changed there since. The first time, and after the extension is installed again, nothing is deleted, and two lists with the same name become one.

#### Whatnot sync
This part brings the sales of a Whatnot show into a break being sold on the Break page. It runs on every page under `/break/`, dev and live.

| File | What it does |
|---|---|
| `background.js` | Holds the seller's token and asks Whatnot's Seller API for shows and orders. It only reads |
| `bridge.js` | Carries messages between the Break page and `background.js`, and says when the browser is marked as the owner's |
| `break/dev/lib/whatnot.js` | Break's side: the show, which of its listings are the break's, the matching and the Orders list, which has those that match no spot. **Ignore,** on an opened order, moves it to Ignored, in the removed section under the Sold list, and **Return** brings it back. What came in is saved with the run, as `sync`. An open break is synced every 30 seconds, and those in the Active list when Sync is pressed |

**To enter the token,** press **Add token** in Break, or open Settings in the sidebar. Chrome then asks whether the extension may reach `api.whatnot.com`. The token is a personal access token from Whatnot's developer dashboard, with read access to orders and shows. Never pass the token or a buyer's details to the page: scripts on the page can read what it gets.

### Navigation
`nav/` is the header, its row of tabs, and the menus and sheets that open over a page. It has its own versions.

| Folder | Who loads it | Rule |
|---|---|---|
| `nav/dev/` | The Sandbox (`widgets/dev/`), `break/dev/` and `checklists/dev/` | Work happens here. Changes with every merge. |
| `nav/latest/` | Older numbered pages | Generated at publish time from the live checklists' navigation. |
| `nav/v1/`, … | The live pages, as `versions.json` says | Frozen once released. Never edit a released folder. |

- **New versions keep everything a page can call or pass in,** with the same names and meanings. The top of `nav.js` lists it, and `tests/nav_test.py` checks it. A breaking change needs a new address, which pages move to when they're next released.
- **Released pages load `nav/latest/`.** When you copy a dev folder to a numbered one, change its `nav/dev/` to `nav/latest/`. The build fails if a released page loads `nav/dev/`.

**The row of products** is at the top of the header on checklists from v20, Break from v5 and the page listing every set. A page asks for it with `row` in `Nav.header`; the top of `nav.js` describes it.
- **`PRODUCTS` in `nav.js` lists the products,** with their addresses and whether they're listed. Checklists is listed; Breaks is unlisted.
- **Visitors see the listed products,** and the one whose page they're on. The owner also sees the unlisted ones and the Live / Dev switch.
- **A checklist recognizes the owner** by the role Grist gives. Break and the page listing every set go by a mark in the browser (`Nav.owner()`). To leave it, open either page once with `#owner` at the end of the address. Do that once in each browser, and again after clearing its saved data.
- **BRT's mark** starts the row. `brand/` has its other forms: the full mark, the tab icon and the picture for shared links. A change to `brand/` goes live when it's merged.
- **Anyone can open an unlisted page by its address.** The site and the repository are public, so keep anything private out of both.

**To change it,** edit `nav/dev/`, run `python3 tests/nav_test.py` and the tests of the pages that use it, and note the change under **Unreleased** in `nav/CHANGELOG.md`.

**To release,** open one PR that copies `nav/dev/` to the next numbered folder, names it in `versions.json` for each live page that should have it, and turns **Unreleased** into that version and date, with a fresh **Unreleased** above it. The PR's tests also run the live widgets and Break with it, and the release before each (`scripts/test-live.py`).

**To roll back,** change `nav` back in `versions.json`. To hold back one page, change it for the other only.

### Building locally
`bash scripts/build-site.sh` writes the site to `_site/`. It fails if `versions.json` or a `LATEST` has a mistake, if a released page loads `nav/dev/` or `shared/dev/`, or if a generated file was committed (`widgets/latest/`, `nav/latest/`, `break/index.html`, `break/lib/` or `checklists/index.html`).

### Older versions
| Version | What's different | To go back to it |
|---|---|---|
| Widgets up to v18 | Has its own copy of the shared files | Remove `shared` from the live `widgets` line in `versions.json`. The build fails until you do |
| Widgets up to v16 | Has its own navigation. From v7, also has `breakdown.html`, the old Breakdown and Break page inside Grist, which `breakdown` in `sets.json` points to | Also remove `nav` from that line |
| Widgets up to v14 | Shows a Break link to anyone who can read `Products.Box_Price` | First hide `Products.Box_Price` from everyone but the owner with an access rule. The link leads to a deleted page |
| Widgets v4 | Lists sets in file order | Keep `sets.json` in ascending `order` |
| Widgets up to v3 | Has no set menu | |
| Break up to v3 | Takes the shared files from `widgets/v14/lib/` | In the live `break` line of `versions.json`, replace `shared` and its version with `"widgets": "v14"` |
| Break v1 | Takes its navigation from `widgets/v14/lib/` too | Also remove `nav` from that line |

## Set list

`sets.json` (at the site root) lists the sets, grouped by year (`"years": [{ "year": "2026", "sets": [...] }]`). The set menu on the checklists, the page listing every set and Break read it. Break offers the products of every set in it that has a `doc`.

| Field | Holds |
|---|---|
| `order` | The set's place: lowest first in its year, highest first in Featured. Number sets in steps of 10 to leave room between them. Sets without a number go last |
| `name` | The set's name |
| `sub` | Optional. The line under the name |
| `doc` | The Grist document's ID. It marks the set you're in |
| `url` | The set's Checklist page, with `?style=singlePage` to hide Grist's side panel and header. The menu and the page listing every set show a set once it has a `url` |
| `featured` | Optional. `true` also lists the set under **Featured**, which shows the three with the highest `order` |

Keep the file in ascending `order`. The checklists' set menu opens with Featured expanded and the years collapsed, and one section is open at a time.

A change to `sets.json` reaches every doc on v4 or later when the site republishes.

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
- `schema.json`: a readable copy of the template's structure. Review schema changes here.

### Changing the schema
A schema change (a table, column, formula, page or access rule) moves through the docs in this order:

1. **Sandbox, while developing.** Make the change in the sandbox doc and list it under **Requires** in `widgets/CHANGELOG.md` (see [Making a change](#making-a-change)).
2. **Live docs, at release.** Make the same change in every live set doc before the release PR is merged ([Releasing](#releasing), step 1). The template applies to new docs; change existing docs by hand.
3. **Template, in the release PR.** Refresh the template from the sandbox, as below.

### Updating the template
1. Download the sandbox doc as a template (no data) and run:
   `python3 scripts/grist_schema.py import <downloaded>.grist`
   This refuses files that contain rows, replaces any email addresses Grist stored in the document's history, points the widget at `latest/`, and regenerates `schema.json`.
2. Review the `schema.json` diff: it should show only the changes listed under **Requires**. Anything else means the sandbox has drifted; fix the sandbox and download again.
3. Commit both files in the release PR. The **Schema check** workflow fails if they don't match or if the template contains an email address.

`python3 scripts/grist_schema.py dump <file>.grist` prints the schema of any `.grist` file. Use it to compare a live doc's download against the template.

### Restoring a 1/1
`Pull_History` has a row for each change to a 1/1's status: the card, the parallel, the status before and after, the date the pull was reported, and when it changed. Only the owner can read it. It covers changes made in the widget; a row added to or deleted from `Pulls` by hand isn't in it.

To put back a pull that was set to Live:

1. In `Pull_History`, find the row where `To_Status` is Live, and note its card, parallel, `From_Status` and `Reported_At`.
2. In `Pulls`, add a row with that card and parallel. Check `Off_Market` if `From_Status` is Off market.
3. Set its `Reported_At` to the one from the history.

## Tests

`tests/widget_test.py` loads a widget folder in a headless browser with sample data (`tests/fixtures/demo.json`) and checks layout, team shading and multi-team cards, the 1/1 status menu and the Pulls changes it makes, the Status filter, watchlists and the set switcher, at desktop and phone widths. It also runs the widget inside a frame with a stand-in Grist API. It runs one group of checks per processor at a time; set `JOBS` to another number, such as `JOBS=1` to run them one by one.

```
pip install playwright
python3 -m playwright install chromium
python3 tests/widget_test.py              # widgets/dev
python3 tests/widget_test.py widgets/v4   # a release folder
```

`python3 tests/break_page_test.py` does the same for Break, with two stand-in sets: `break/dev` unless you name another folder. It also builds the site and checks that dev and live keep their saved breaks apart.

`python3 tests/checklists_page_test.py` tests the page listing every set: `checklists/dev` unless you name another folder.

`python3 tests/nav_test.py` tests the shared navigation by itself: `nav/dev` unless you name another folder.

`python3 tests/versions_test.py` tests `versions.json`, the `LATEST` files and what the site makes of them. `python3 scripts/test-live.py --all` tests everything that's live, with the parts it loads there.

Set `CHROME_PATH` to use an installed Chrome instead. The scripts exit non-zero if a check fails or the page throws an error. `tests/` isn't published to the site.
