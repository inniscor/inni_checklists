# Changelog

All changes to the checklist widget, newest first. **Unreleased** describes what's in `widgets/dev/` and not yet in a numbered version.

## Unreleased

- **Product is in the filters** on the Checklist and 1/1s (#257): one choice, first in the rail, with the number of cards or 1/1s in each. On a phone it's first in the Filters sheet, and the chosen product shows as the first chip beside Filters. In Rankings its buttons sit above the search. The search is right above the list on every tab.
- **Chips on a phone** are 44px tall and follow the Filters or View button on the same row.
- **Index,** at the end of the menu under the set's name, opens the list of every set.
- **Relics** is the name for memorabilia cards everywhere: the filters, Sort by, Rankings, the icons under ? and the CSV's Types.
- **Shorter wording** from the shared files: Value in Rankings and Sort by, one list of icons under ?, player names alone in the search suggestions, and Cancel when a watchlist is about to be deleted.

## v22 — 2026-12-30

### Requires
A set without this table works as before, and keeps no history.

- **A table `Pull_History`:**

  | Column | Type |
  |---|---|
  | `Card_Key` | Reference to Cards |
  | `Parallel_Key` | Reference to Parallels |
  | `From_Status`, `To_Status` | Choice: Live, Pulled, Off market |
  | `Reported_At` | DateTime, America/Los_Angeles |
  | `Changed_At` | DateTime, America/Los_Angeles. Trigger formula `NOW()`, applied to new records |

- **An access rule on `Pull_History`,** all columns: when `user.Access != OWNER`, allow Create and deny Read, Update and Delete. Add it right after the table: until it's there, only the owner can change a 1/1's status.

### Changed
- **Export CSV is an icon beside the set's name** (#217), at every width, in place of an item in the set's menu and in the View sheet on phones. It needs the navigation v5.
- **Every change to a 1/1's status is kept** (#189) in `Pull_History`, including a pull set back to Live, with the date it was reported. The status and its history are saved together. [Restoring a 1/1](../README.md#restoring-a-11) covers putting one back.

### Fixed
- **Undo keeps the date a pull was reported** (#189).

## v21 — 2026-12-25

**No doc changes are needed.**

- **Watchlists opens a menu** (#182) over the page you're on: every list with its number of players and its switch, an arrow to its own page, and New list. It stays open while lists are switched. With no lists it opens the page, as before.

- The owner's All checklists link is the same as everyone's: it no longer marks the browser as theirs.

## v20 — 2026-12-25

**No doc changes are needed.**

### Changed
- **The row of products is at the top** (#157): Checklists, which opens the page listing every set, then Watchlists and the ? button. The owner, by the role that Grist gives, also gets Breaks and a Live / Dev switch. Dev opens the Sandbox, and Live the live set opened last. On phones the switch is in the set menu.
- The owner is recognized by a question that Grist answers only for owners. The document's own `access` is what it lets anyone do, so it never said "owners".
- **The gear button is gone.** What was behind it has a place of its own:
  - Watchlists open from the row, on the list opened last. New list and Import are beside the lists, and each list's page has its switch. The switch for all of them is gone; with it off, each list is now off.
  - The CSV is in the set's menu, as Export CSV, in place of the button above the list. Phones have it there too.
- **The set's menu** has the sets opened last in this browser, All checklists, and Export CSV. Featured and the years are on the page listing every set.
- The browser remembers the owner, so that their row doesn't change a moment after a set opens. Another role clears it.
- The Sandbox says Dev beside its name, and has Break's orange line.

## v19 — 2026-12-24

**No doc changes are needed.**

### Changed
- **The files shared with Break are a component of their own,** in `shared/` (#161). This release loads version 1.

### Fixed
- On phones, the ? panel stays open when the browser's address bar comes or goes, and swiping it doesn't scroll the page behind.

## v18 — 2026-12-24

**No doc changes are needed.**

### Changed
- **The Breakdown tab is called Rankings,** so it isn't confused with Break (#163). Only the label changes: a visitor comes back to the tab they left, and the code keeps the old name.

## v17 — 2026-12-24

**No doc changes are needed.**

### Changed
- **The header, its menus and the page's popups come from the shared navigation** (`nav/`), the one Break uses, which has versions of its own (#145). A released version loads `nav/latest/`, so a new navigation reaches it without a widget release. The header looks and works as before, except that the keyboard's focus outline in it is yellow, as on Break.
- Which set a document is, and the visitor's access to it, moved to `lib/setdoc.js`. The widget no longer reads the document's list of pages.

### Removed
- **`breakdown.html`, the old Break page inside Grist,** with the files only it used: `lib/nav.js`, `lib/breaks.js` and `lib/runs.js`. No document has had the page since v15. v16 and earlier still hold it, and Break itself uses v14's files.

## v16 — 2026-12-23

**No doc changes are needed for this release.** The template for new sets is refreshed from the Sandbox: it no longer has the Break page or the rule that hid box prices.

### Added (Dec 23)
- **An open section's heading stays in view while you scroll,** on the Checklist, the 1/1s and the pages of teams, players and watchlists, until the section has passed (#111). Closing the section from there keeps the list at it, and opening or closing one keeps the keyboard's focus on its heading.
- **Skip to cards:** the first press of Tab on the Checklist and 1/1s offers a link past the filters, to the first section (#109).

### Changed (Dec 23)
- **Case hits have one name everywhere,** "Case hit": the legend, Sort by, and the CSV's Types column, which said "Case Hit/SSP" (#110).

### Fixed (Dec 23)
- **The header shows the set's name, year and league for every visitor,** and the set menu marks the current set. Where Grist gave the document's short ID, it showed the document's full title (#103).
- **Long card numbers** ("SS-AO") stay on one line inside their box (#101).

### Removed (Dec 23)
- The old stats panel and its styles in `lib/stats.js`, and the last use of `Products.Autos_Per_Box`, a note in `breakdown.html` (#107). The columns `Autos_Per_Box` and `Numbered_Per_Box` can be deleted from the docs once this version is live; older versions that still read them only lose that note.

## v15 — 2026-12-23

**Doc change for this release:** in every doc, and only **after** v15 is live, in this order. v14 shows a Break link to everyone who can read box prices.
1. Export any saved break or run worth keeping, from the Break page. They stay in the browser, but nothing in Grist opens them once the page is gone.
2. Delete the page named Break.
3. Remove the access rule on `Products.Box_Price`, so box prices are public.

### Removed (Dec 23)
- **The Checklist widget has no Break.** Its link is gone, and Import no longer takes break and run codes. Break is moving to a page of its own outside Grist. The Breakdown tab is unchanged.
- `breakdown.html` (the Break page) stays in this version, so a doc that still has the page keeps working until it's deleted.

## v14 — 2026-12-22

**Doc change for this release:** nothing v14 can't run without; each doc works before and after these. Done in the Checklist Sandbox (Dec 22), and the template is refreshed from it.
- **The page named Breakdown becomes Break**, and so does its widget's title. In the live docs, only **after** v14 is live: v13 looks for a page named Breakdown. Rename the title by hand in Grist: the connector has to resend the widget's URL with it, and that resets the widget's access to "none".
- **`Teams.Color`'s description** no longer names the NWSL brand guidelines: "The team's official color as a hex value. Where a team has several, pick the one that keeps the tints distinct. Leave blank for no shading." In the live docs, at any time.

### Changed (Dec 22): from the second design review
- **1/1s are counted live everywhere.** The 1/1s tab and its headings say "20 of 26 live", as the Breakdown and lists do. The "1/1s pulled" sort is gone; a saved one becomes "Live 1/1s". A single 1/1's status is still Live, Pulled or Off market, and the CSV keeps its Pulled column.
- **On a phone the product is one button** beside Filters or View, which opens the choices as a sheet. It stays in reach while the page scrolls.
- **Phone controls are 44px tall** throughout, the break's box editor included.
- Fixed: the watchlist sheet's Done button is announced as part of its menu; the player table fits a 320px screen.

### Changed (Dec 22): a blue stripe opens a page
- **A blue stripe with a chevron, at the end of an open heading, opens its page.** It replaces the outlined list icon on opened sections on the Checklist and 1/1s, the players panel under an opened card on the Breakdown and Break, and the players on team and watchlist pages. In Customize each watchlist's own header has one, so any list opens directly.
- **The players panel is only a look:** its names aren't buttons. In the player table the whole row still opens her page, with a chevron at its end in place of the icon by her name.
- **A player's watchlists are one dropdown** at the right of her card (a sheet on a phone): check the lists she's on, or start a new one. It stays open while lists are picked.
- **What's beside a player follows where she was opened from:** a team's players, a watchlist's, or, without a heading, those in a filtered list of up to 30. From anywhere else it's only her. Her team is plain text.

### Added (Dec 22): a legend and a quick filter
- **The ? beside Customize names every icon** on the page: card types, parallels and 1/1 states. Only what the set has. A dropdown, or a sheet on a phone. New shared file: `lib/legend.js`.
- **A list's autos, relics, case hits and live 1/1s filter its cards.** They sit in a box of their own beside the main numbers: icon, number, label. One at a time; pressing it again shows every card. On teams, players, watchlists and a break's spots. It stays on while switching between the lists beside it, and Back brings it back.
- **The main numbers are large and only inform:** value, players and cards; a player's rank; a spot's cost, share or asking price.

### Changed (Dec 22): one product choice on every tab
- **The Checklist, 1/1s and Breakdown have the same product choice** in the same place, above the list: all products, or one. The Product filter is gone from the Checklist's filters, and Clear all leaves the product as it is.
- Products go by their full names.
- Jumping to a 1/1 keeps the product, unless that 1/1 isn't in it.
- **Break's section in Customize is only on Break's page.** Import still takes a break's code on any tab.

### Added (Dec 22): a page for each player
- **A player's list icon opens a page of her own:** her value and rank, her team, her card counts and live 1/1s, then all her cards by kind. It's beside her name in the Breakdown's player table and in an opened team, on her opened heading on the Checklist and 1/1s, and on a team's or watchlist's page. In the Breakdown the whole row opens it too.
- **Add her to a watchlist there,** or take her off, or start a new list with her on it. Everything else about a list is still edited on its own page.
- **Beside her** are her teammates, or the pinned players when she's one of several pinned, so two can be compared a click apart.
- **Her team is a link.** Going from a player to her team, or back, is a step for Back, and the back link names where it leads.

### Changed (Dec 22): from the design review
- **Sections open by themselves** when a search, pin or filter leaves 30 cards or fewer. They can still be closed.
- **The whole card opens a team or spot,** not only the strip at its foot, and its players scroll into view.
- **Each tab keeps its own Group by** (`cl:view` gains `groups`); a choice saved before is each tab's start.
- **One Clear all,** beside the chips, for pins and filters. Filters show as chips at every width. The card count is only above the list.
- **Break** sorts by Cost, not "Value %". Its cost summary is plain text. "Sold for" stays beside its price on a phone.
- The phone's Filters and View buttons match. Cards without parallels no longer show a 0.

### Added (Dec 22): the browser's Back and Forward
- **Moving to another tab, opening a list or jumping to a 1/1 is a step** Back undoes, to where the page was scrolled. Filters, sorting, opened sections and switching teams within a list aren't steps, so one press leaves a list however many teams were looked at. A list's own back link does the same as Back.
- **A 1/1 opened from a list** changes the filters; Back brings back the ones that were set.
- **Break is another page,** so going there and back starts the widget again. It takes its steps back before leaving and picks them up on return, with the list, filters and pins as they were.
- New shared file: `lib/steps.js`. What it remembers is kept in the browser tab's `sessionStorage` (`cl:trail`).

### Changed (Dec 22): the Breakdown is a tab of the checklist widget; Break has its own page
- **Checklist, 1/1s and Breakdown are one page,** with no page load between them. The search, the pinned players and the product carry across; the other filters stay with the Checklist and 1/1s. A pull logged on 1/1s shows on the Breakdown at once, and a 1/1 in an opened card there links to the 1/1s tab.
- **Break is a page of its own, at the Breakdown's old address** (`breakdown.html`), so no doc needs a change. Links find it by the page name Break, else Breakdown, so the page can be renamed. Anyone who can't see Break gets a button to the Breakdown there. `sets.json` is unchanged: `breakdown` is the Break page.
- New: `lib/breakdown.js`, the Breakdown tab.

### Changed (Dec 22): shared parts behind it
- **Four new shared files,** taken out of the two pages: `lib/page.js` (theme and helpers), `lib/setdata.js` (loading a set), `lib/search.js` (search and pinned players) and `lib/ranks.js` (team and spot cards, the player table). A running break's cards are the same cards.
- **The Checklist's search ignores accents,** as the Breakdown's did.
- Removed what was left of the old stats flip cards.

### Added (Dec 22): pages for teams and spots, shared with watchlists
- **A team opens as a page of its own:** its numbers, then each player with her value and all her cards, which open to their parallels and say how their 1/1s stand. The other teams are beside it. It follows the Product choice on the Breakdown and the Product filter on the Checklist and 1/1s.
- **One icon opens a list,** wherever there is one: on an opened team on the Breakdown, an opened team heading on the Checklist and 1/1s, an opened spot on Break, and beside the Watchlists heading in Customize, where it opens the first list in use.
- **Cards on Break** no longer show card, auto, case hit and 1/1 counts; a spot's list has them. The Breakdown's cards keep them, for comparing teams.
- **A break's spot opens too,** saved or running. A running break's spot shows its asking price and cost and has no selling controls. The spots selected to sell stay selected.
- **One component draws all three pages** (new shared file, `lib/group.js`): anything added for a watchlist applies to teams and spots. The Checklist's own list uses the same card rows.
- **A watchlist opened from the Breakdown** opens there, with no page load.
- Runs keep the products they were started with (`products`), so a spot's page counts only cards in those boxes. Runs started before this show the whole set's.

### Added (Dec 22): watchlists, in place of My teams
- **A watchlist is a list of players to follow.** It marks them with its icon after their names, and changes nothing else: every card stays with its real team, and team counts, values and ranks are the set's own. A player can be on several lists.
- **Marks** show on the Checklist, 1/1s and the Breakdown, not on Break. A Checklist or 1/1s heading counts its watched cards, so closed groups show where they are. Watchlists is the last filter there. The filters scroll with the page, and so do the teams, spots or lists beside an opened list.
- **Customize** has a glimpse of each list: a switch, its share of value, players, card counts and live 1/1s. Beside the heading, + makes a new list and the list icon opens the lists' page, on the first list in use. Its back link returns to where it was opened from, the Breakdown included.
- **A list's page,** behind the main tabs, shows a list as if it were its own team: its numbers, then each player with her value and all her cards, which open to their parallels and say how their 1/1s stand. Beside their heading, + makes a new list and the arrows put them in order. Lists are put in order and edited only here; the order is the same in Customize, the filters and the icons after a name. Editing covers name, one of eight icons, color, players, Export, Delete.
- **Custom teams become watchlists** with a star, copied once from `cl:customTeams` to `cl:watchlists`; the old key is left for docs on v13 or older. Export codes are `WL1:`; `CT1:` codes still import.
- New shared file: `lib/watchlists.js`. `lib/teams.js` keeps the Customize drawer and the grouping behind a break's custom spots.

### Added (Dec 21): running a break
- **Start break** makes a run of a saved break: a copy with its spots and costs locked, so 1/1s logged mid-break and edits to the saved break don't change it. A break can be run any number of times. Its runs are listed under it in the break's menu.
- **Selling:** each spot shows its cost and its asking price, 20% over. Select one or more and press Sold, at the asking price or another. Sold spots move to a list beside the ones for sale, the latest on top.
- **Removing** an unsold spot either spreads its cost over the spots still for sale, with the new prices shown first, or keeps it, counting it as yours at cost. Either can be put back, and costs always add up to the break price.
- **The side** is always there while a break runs and scrolls with the page: the money with a progress bar (left to collect, collected, yours, unsold at asking prices), then the Sold list. On a phone the money comes first and the list last. The controls along the top are only for selling and removing spots. Fees are part of the break price and aren't tracked in a run.
- **A row in the Sold list** opens to change the price, add a note or undo the sale. Notes are shown there and in the record.
- **Green for sold:** `--sold`, `#0F7A55`, the theme's original green.
- **Finish break** turns a run into a printable record with two results: the cash, and with kept spots counted at cost. Reopen goes back to selling.
- **Export** copies a run as an `RN1:` code; the Customize drawer's Import takes it. Runs are kept in this browser (`cl:runs`). New shared file: `lib/runs.js`.

### Added (Dec 21): breaks with their own spots
- **A spot is how players are grouped on the Break tab.** A break is by team or by player: each player's spot is her team or her own name. The break's type decides what the tab lists, so Group by is gone there.
- **Edit mode:** Edit break (or New break) opens the break's name, type and boxes, and makes cards, rows and the players in an opened spot selectable. The controls bar joins the search box at the top and stays there while the page scrolls. Save leaves edit mode; Cancel asks before dropping changes. An unfinished edit is kept as a draft and comes back on the next visit.
- **Custom spot** puts everyone selected (teams, spots, or one player) in one named spot, out of their default spots. Remove from spot sends a player back; Rename and Delete change the whole spot. In a player break, "Select the other N" picks everyone else, for an "Others" spot.
- **Custom spots are lists of players, not teams:** a player added to the set later goes to her own team. They stay when the break changes between team and player. A shared card counts half for each spot, as with custom teams. A custom spot can't take the name of a team, another spot or a player outside it.
- Cards hold their places while spots change and sort again on Save. Changing the boxes, type or sort sorts them at once.
- **Several breaks per set:** the break's name opens the list, with New break and Duplicate. A break without a name is called by its boxes.

- **Other costs and Fees are always in the break's cost form,** under the boxes. Other costs is a flat amount. Fees is a percentage of the boxes and Other costs together, added last. The form adds up in that order to the Total, which the spots split. Both are saved with the break and carried by its export code.

### Changed (Dec 21)
- Breaks are saved in `cl:breaks2`. A set's break from v13 or older is copied over once, as a team break; the old `cl:breaks` is left alone for docs still on those versions.
- Export copies the current break as a `BK2:` code. Import adds the break to its set's list instead of replacing one, and still takes `BK1:` codes.
- Clear is replaced by Delete break.
- A custom spot takes its players' team's color, or the color midway between them when they come from several teams.
- In a team break, a team with players moved to custom spots is labeled as the rest of it: "Washington Spirit - Others".
- In a player break, a Players column replaces Team: the player's name, or a custom spot's number of players.

## v13 — 2026-12-19

**Doc change for this release:** none. Two things are read when a doc has them: `Players.Rookie` marks rookies "RC" in the Breakdown's player table, and the card-type columns there come from the Subsets flags already in every doc. The pages load Barlow and Barlow Condensed from Google Fonts.

### Changed (Dec 17–18): a new look (PRs #67–#72)
- **Palette and type:** an olive header band with a mustard underline on the current tab, blue for selections and focus, a deeper orange for bars, Barlow type. The same design for every set.
- **One row of tabs:** Checklist · 1/1s | Breakdown · Break, without counts. The tabs to the other page are links. The set name is the menu for switching sets, with the year and league above it.
- **Customize is a gear button.** Custom teams carry the same gear wherever they appear.
- **Checklist:**
  - Filters sit in a side rail; on phones they're a sheet behind a Filters button that also holds Group by.
  - Type merges into Subset: one Subset filter, grouped by kind (Base, Inserts, Case hits, Autographs, Memorabilia). A subset that's both autograph and memorabilia counts as both.
  - No Sort by and no stats button: subsets run in set order, teams and players A–Z.
  - Cards sit in two columns. Each card number has a box in its team's color, blended for two teams. Each card ends with its parallel count and icon; a custom print run gets a hollow icon with an asterisk.
  - An opened card splits its section around a full-width panel of its parallels. One card opens at a time and the rest of the list fades; clicking elsewhere or Escape closes it. A parallel the card lacks shows only the subset's run, struck through.
  - A player whose cards span clubs is headed "Multiple teams". Team dots appear only in the filters. No pin icons.
- **1/1s:** one group per 1/1 parallel. A status control on each card (Live, Pulled, Off market) with an Undo message.
- **Breakdown:** teams are cards with their top 3 players and a footer of cards, autos, case hits and live 1/1s. Opening a team shows its players in a full-width panel. Product buttons pick one product's breakdown. No share bars.
- **Break:** a summary bar, and a box editor with a Quantity field (type a number; ↑ and ↓ step it), type-to-add products and × to remove a line. Removing a line, Clear and an import that replaces saved breaks all ask first. A counted box with no price counts as $0.
- **Phones:** sheets and the drawer close when dragged down by the handle. No blue flash when a card opens (#72).

### Added (Dec 18): card-type badges (PR #74)
- In an opened team on the Breakdown, each player's bold name has badges under it: autographs (pen nib, blue), memorabilia (jersey, orange), case hits (gem, mustard) and live 1/1s (olive), number first. Only the types a player has appear; an auto-relic counts as both. A tap or hover names a badge ("3 autographs").

### Changed (Dec 18–19): the player view is a sortable table (PRs #76–#78, #80)
- Columns: rank, player (RC for rookies), team, Value % (Cost on the Break tab), cards, and one column per card type with its icon as the heading. Clicking a heading sorts by it; Sort by stays and follows. Sort by gains Memorabilia and Live 1/1s.
- A card type the whole set has none of gets no column and no sort; a search, pins or a product choice never removes one.
- On phones the team shows under the name, and Team and Cards are hidden.

### Changed (Dec 18): Customize, Import and Export (PR #79)
- One Import button at the top of the drawer takes either code (teams or a break) and asks before replacing a saved break.
- Export copies one thing at a time: each custom team has its own Export link, and the Break section's Export copies this set's break. "Export code copied to clipboard"; where the browser won't copy, the code shows in the top box, selected. Older codes holding several teams or breaks still import.
- The Break section shows this set's break total, $0 when there's none.

### Fixed (Dec 18): usability and accessibility (PRs #73, #75)
- One main landmark and one header; the set name is the page's heading; section and team names are headings in order.
- The links to the other page are no longer announced as tabs. A parallel a card lacks reads as "none". The set menu's sections are menu items.
- The phone Filters sheet takes focus, keeps Tab inside and returns it on close. A card opened from the keyboard moves focus into its parallels.
- "Live" text and faded cards meet contrast. Phone controls are at least 44px to tap. The Customize close button is named what it shows.
- The Add a box list stays open; a 1/1 line jumps to its group; the toast and Back to top no longer cover a sheet's buttons; "1 auto", not "1 autos".
- The widget tests are rewritten for the redesign.

## v12 — 2026-12-17

**Doc change for this release:** none beyond what's done. `Products.Autos_Per_Box` and `Numbered_Per_Box` became Numeric in the Sandbox and every live doc on Dec 17; the template is refreshed here to match. Every live doc has complete Box_Facts, so all four switch Value % to the boxes.

### Changed (Dec 17): Value % comes from the boxes
- **Value % is each team's (or player's) share of what the set's boxes hold** (`SetStats.boxValues` in `lib/stats.js`; owner's choice, Dec 17). The model adds up one box of each product, or of each product in the Checklist's Product filter. Each card is credited with what it adds to those boxes: its kind's pulls per box, its copies, rarity, the kind's value factor and the 1/1 bonus, as on the Break tab. Box values follow their prices (the rates were set that way), so dearer boxes count for more.
- **Fallback:** Value % uses the box values only when every product counted has Box_Facts with a rate for every kind it holds. Otherwise it's card points ((Weight + 1) × Multiplier × the 1/1 bonus), as before. A doc without Box_Facts works as it did.
- **Same numbers everywhere:** the Checklist and the Breakdown's Default tab show the same Value %. The Checklist now reads Box_Facts and Value_Settings too, and `SetStats.boxInputs` reads them for both pages. Break costs are unchanged.

### Changed (Dec 17): the box list reads better
- **Small rates read as odds:** "case hits 1 in 12", "autos ≈ 1 in 4 (implied)", "1 in 2.4" for 0.42. Before, they were rounded to two decimals, so 0.005 showed as "0.01".
- **A single-version line is named by its set:** a Specific line whose versions are each their set's base version, or only version in the product, reads "Manga 1 in 50 (estimate)", not "+0.02 Base (estimate)".
- **Requires** (doc change, done Dec 17 in the Sandbox and every live doc): `Products.Autos_Per_Box` and `Numbered_Per_Box` are Numeric, not Int, so rates like 0.1 per box keep their decimals. The template is refreshed in v12.

## v11 — 2026-12-15

**Doc change for this release:** every live doc has the Box_Facts and Value_Settings tables and `Parallels.Base_Version` (added Dec 15, existing rows ticked from the name rule). Prizm Black and Donruss Optic have their Box_Facts rows; Crown Royale and CONCACAF have none yet, so they split by card-point shares as before. Value_Settings is empty everywhere, so every setting is at its default. Also on Dec 15: CONCACAF's 0 print runs and box settings were cleared to blank, and Crown Royale got an unnumbered "Base" version in Base, Coat of Arms, Monarch Memorabilia and Royalty Kits.

### Changed (Dec 15): the Break tab prices each box by what it holds
- **A product with Box_Facts is priced by its box** (`SetStats.boxModel` in `lib/stats.js`; see the Break Value Model Spec):
  - Each Box_Facts row is a line of the box listing: a kind (Autos, Relics, Hits, Numbered/Unnumbered parallels, Parallels, Inserts, Case hits) or Specific versions, with pulls per box.
  - Within a kind, a version turns up in proportion to its copies:
    - a numbered version's copies are its print run, exceptions included;
    - an unnumbered version's copies are implied from the listing where the box count can be, else the Unnumbered copies setting (default 300).
  - A pull is worth card points × Multiplier × rarity, where rarity = (150 ÷ print run)^0.7 and an unnumbered version counts as 1, times the kind's factor and the 1/1 bonus.
  - Pulled 1/1s leave their pool.
  - Base versions of Base subsets (`Parallels.Base_Version`) are commons and aren't counted.
- **Each counted line splits by its own box.** Count × box price is shared out by that product's box value, so box counts matter and a FOTL box's price follows its own contents. Other is split in the same proportions.
- **Rows on the Break tab rank by cost,** with the share of the break under each cost.
- **What each box holds is in a tooltip** on an info button beside the product's name (hover, focus or tap; a tap elsewhere or Escape closes it), e.g. "2 autos · 20 parallels · 10 inserts · case hits 0.1 (estimate)". A kind the box holds with no rate shows as "inserts —"; implied rates read "autos ≈ 0.25 (implied)". A product without Box_Facts shows the doc's autos per box there. (Dec 15: moved from a line under the name to keep the price list clean.)
- **Products without Box_Facts split by card-point shares, as before,** now one line at a time. A doc without Box_Facts or Value_Settings works as it did.
- **Requires** (done in the Checklist Sandbox on Dec 15):
  - a **Box_Facts** table: `Product` (Ref:Products), `Kind` (Choice), `Parallels` (RefList:Parallels), `Per_Box`, `Odds` (Numeric), `Basis` (Choice: Stated, Odds, Estimate), `Extra` (Bool), `Source` (Text);
  - a **Value_Settings** table: `Setting` (Choice: Rarity exponent, Reference run, Unnumbered copies and one choice per kind), `Value` (Numeric), `Source` (Text), `As_Of` (Date);
  - `Parallels.Base_Version` (Bool), with a trigger formula on new rows: `$Parallel == "Base" or $Parallel.endswith(" Base")`.

  No new access rules: the doc-wide rule makes both tables readable by everyone and editable by owners only.

## v10 — 2026-12-11

**Doc change for this release:** Cards gets `Sequence` (the old whole-number `Card_Number`, renamed) and a new text `Card_Number`. The widgets also read docs that haven't changed yet.

### Changed (Dec 11): no even-share marks
- The stats card's bars lose their middle "even share" tick and the "2.0× even" note. Each bar is now full for the leader in that number, like the rows' edge bars. No bar on either page shows an even share any more.
- The stats card's Value % row reads "0.1% of the set's value" beside its bar, like the other rows; without the even note, the phrase stood alone.

### Changed (Dec 11): card numbers as printed text
- **Cards have a Sequence and a text Card Number.**
  - `Cards.Sequence` (whole number, unique in its subset) orders the cards, and Card Key is built from it ("Base #6").
  - `Cards.Card_Number` is now text: the number as printed, like "12" or "SG-TB". It can repeat, as with a checklist's colliding #6s; blank shows the Sequence.
- The widgets order cards by Sequence, then by printed number in natural order. They show "#" plus the printed number ("#SG-TB") on rows, in the 1/1 menu and in both CSVs.
- Docs still on the old layout (a whole-number `Card_Number` and no `Sequence`) show and order as before, so the docs can move over after the release.
- Doc change: in Cards, `Card_Number` was renamed to `Sequence` (Grist carried Card Key's formula over), and a new text `Card_Number` was added with each card's Sequence copied in. Done in the Checklist Sandbox on Dec 11; the live docs follow once this is released.

### Changed (owner's picks, Dec 11)
- **One row style on all four tabs** (UX review #3, option B; `View.head`, `View.edge`, `View.figure` in `lib/view.js`). Every group header on the Checklist, 1/1s, Default and Break tabs, and every player row, shows:
  - the rank in its own narrow column at a fixed distance from the name (tabular figures, right-aligned, in the name's typeface), only when sorted by a number;
  - the name;
  - on the right, the shown number with one line under it;
  - the share as a thin bar along the bottom edge, full for the leader.

  The number is the sorted one or, sorted A–Z, Value % (Cards without weights), with its unit ("4 cards", "2 of 4 pulled"). The line under it:
  - Checklist: cards shown.
  - 1/1s: pulled.
  - Default, by Value %: cards and autos.
  - Break with a price: the spot's cost on top, with its share under it.
  - Otherwise: the share of the set.

  The Breakdown's long sublines, the even-share tick and the 1/1s tab's progress bar are gone. In Group by Player, the player's team sits under her name.
- **Phones get a View button** (UX review #6, option B; `View.sheetButton`). Group by, Sort by, Expand all and CSV fold into one "View: Team · Value %" button in the sticky toolbar. It opens a bottom sheet: picking a grouping or a sort applies at once and the sheet stays open until Done. Wider screens keep the inline controls.
- **Adding a player to a custom team is guided** (UX review #10). A full name in this set, or text that only one player in this set contains ("tri"), adds her at once. Any other name asks first, under the box: "No player named “Tri” in this set. Add anyway?" Enter (or Add) again adds it as a player from another set, and editing the text drops the question.

### Changed (UX review, owner's decisions Dec 10)
- **A break is valued on what's in its boxes.** On the Break tab, once a box is counted, only cards with a version in the counted products count, along with those products' parallels and 1/1s (`SetStats.model` takes a set of products; a card counts when its subset has a version in one). A Hobby-only break leaves out FOTL-only cards. Until a box is counted, and on the Default tab, it's the whole set. The checklist's Product filter does the same with any number of products picked (before: only with exactly one).
- **Spot costs are whole dollars that add up to the break price** (rounded to the dollar): each spot's share rounded down, and the dollars left over go one each to the biggest spots. Teams and players are each rounded this way.
- **1/1s count as pulled everywhere**, as the 1/1s tab records them: Sort by "1/1s pulled" (a saved "1/1s live" sort carries over), "2 of 4 1/1s pulled" in Breakdown sublines, the stats card's "1/1s pulled" row (with "1 off market" beside the rank when there is one), and the checklist's sorted figure. Value still counts live 1/1s (the 1/1 bonus).
- The Break tab's sublines leave out 1/1s.
- Box lines read price × count = total on phones too (the total had moved to the left). Customize's Break card lists each line's total.

### Fixed (UX review)
- **Stats on every group**: the 1/1s tab's groups and Subset groups get the stats button. A subset's stats rank it among the set's subsets.
- A player's stats on the Breakdown are headed by her own row (rank, number, team), not her team's.
- **Viewers see each 1/1's status as a label**, with no menu: the header reads the visitor's access from the doc (`Nav.access()`, from `GET /api/docs/:id`). If the access is unknown, the menus stay, and a save refused for access turns them into labels.
- Tab out of a renamed custom team's name moves on to the next field (it went to the drawer's Close). The drawer keeps focus on the same control across redraws.
- Tabs work with the arrow keys (and Home/End); only the selected tab is in the Tab order, and the list is its tab panel.

### Fixed (UX review quick wins, Dec 8)
- **A counted box without a price holds the break price at "$—"**, so spot costs never leave a box out. Its price box is outlined in red (and marked invalid for screen readers), and the summary leaves out the break until every counted box has a price. `Breaks.total()` counts every box and reports `missing`.
- **Ranks follow the list.** Sorted by a number, a row's rank is its place in that order, with equal numbers sharing a rank (1, 2, 2, 4). Sorted A–Z, rows have no rank. The Break tab offers only A–Z and Value %, so costs and ranks always agree; a saved Autos or Cards sort shows there as Value % and is still used on the Default tab and the checklist.
- A count on the Breakdown names its unit beside its share ("cards · 26.9%", "live · 31.8%").
- Text: no break price reads "$—" (the Break tab and Customize). Customize's Break card shows only once this set has a saved break, and its Share code and Copy code show only when there's a break to share (Import stays). An Off market 1/1's pill reads "Off market".
- One empty state on both pages: the count ("0 cards", "0 of 6 teams") and a **Clear all** button in the list. CSV hides when there's nothing to download.
- Screen readers: the count is the live region (`aria-live` came off the list, which re-announced everything on each keystroke).
- Focus stays on the Group by choice just made and goes back to a 1/1's status pill after marking it.
- Phones: Group by, Sort by, Expand all, CSV, Filters, the set name and Back to top are at least 40px tall; break steppers 44×40 and taller price boxes. The floating Back to top sits at the bottom middle, clear of the stats buttons. Customize has its own pencil icon (Filters keeps the sliders) and keeps its label, so both pages' headers put the set name under the view button.

### Added
- **Saved breaks**: the Break tab's box counts, typed box prices and Other are saved per set in this browser (`cl:breaks`, never in the doc), so a break comes back as it was left after a reload or a trip to the checklist. A box price that's never typed over follows `Products.Box_Price`; clearing a typed price goes back to the doc's.
- **Break section in Customize** (both pages, wherever the Break tab is available): this set's saved break (boxes, prices, Other, total), **Reset** (with a second click to confirm), and **Share/import** with a `BK1:` code holding every set's saved break, as a backup. The section follows My teams; `lib/teams.js` gained `addSection` for it.
- **Sort by** on every tab of both pages: A–Z (Set order when grouped by Subset), Value % (with player weights), Cards, Autos, Case Hit/SSP, 1/1s live, as a menu button beside Group by. It replaces the Breakdown's Rank by pill and also sorts the checklist's Subset, Team and Player groups, from the same set stats as the Breakdown (whole set, following the Product filter). Sorted by a number, each checklist group header shows it ("22.7% of value · 4 cards").
- The Breakdown's **Default tab** has **Group by** (Team, Player) like the Break tab.
- The Breakdown gets the checklist's **sticky search bar**, **Expand all / Collapse all**, **Back to top**, and the same chip row with **Clear all** for pinned players.

### Changed
- **Publishing fingerprints the shared files** (`scripts/build-site.sh`): pages ask for `lib/<name>.js?v=<content hash>`, so a browser holding the previous publish's shared files (Pages caches them 10 minutes) can't pair them with a new page. That pairing showed "This widget needs full document access" right after PR #52 published. If the shared files still don't match, the pages now say "Reload the page to finish loading".
- **Group by and Sort by are one saved choice** (`cl:view`) for every tab and both pages: grouping the 1/1s tab by Player also groups the Checklist tab and the Breakdown by Player. Where a choice isn't offered (Subset on the Breakdown, Value % without weights) the page uses Team or Cards and keeps the saved choice. Until the visitor picks, lists sort by Value % (Cards without weights). The checklist's earlier per-tab grouping (`cl:groupBy`) carries over from its Checklist tab.
- Sorted A–Z, the Breakdown lists teams by name (custom teams first) and keeps showing and ranking by Value % (Cards without weights); on the Break tab rows always show cost and rank by value, whatever the sort.
- The Breakdown remembers its tab (Default or Break).
- Both pages share their controls and page chrome from a new `lib/view.js`; the Breakdown's search reads "Search players or teams", like the checklist's.

## v9 — 2026-12-06

### Added
- **Live 1/1s in value**: a card's points are multiplied by **(1 + its subset's 1/1 Bonus × the card's live 1/1s)**, so a card whose 1/1 is still out is worth more, and it drops back once the 1/1 is logged as pulled (or off market). A 1/1 is any version with an effective print run of 1, exceptions included. Value %, the stats card (both pages) and the Break tab's costs all use it. A blank bonus means no change, so docs without the column value cards as before.
- The Breakdown checks Pulls every 20 seconds (and whenever the page is shown again) and updates when a pull is logged in the checklist, since value now depends on pulls.
- **Break price from boxes**: the Break tab's price box became a list of the doc's **Products**, each with a box price (from `Products.Box_Price`, which can be typed over here), a count (− / +) and its line total, plus **Other** for anything else in the break. The break price is the boxes plus Other, shown at the top and in the summary ("$450 break (3 boxes)"). A box with no price shows "$—" and adds nothing. A doc with no products keeps a single price box. Counts and typed prices aren't saved.
- **Break tab** on the Breakdown (was shown but disabled): a **Break price** box up top and a **Group by** pill (**Team**, **Player**) in place of Rank by. Each team or player is ranked by value and shows its **cost**: its share of the set's value × the break price (cents under $100, whole dollars above), with the share beside it. Costs update as the price is typed; without a price, the shares show. Team cards open to their players' costs; grouped by Player, every player gets a card tinted with her team, with her team in the subline and her own stats behind the chart button. Search and pinned players work in both. Break needs player weights. The price isn't saved.
- **Value**: how much each team's and player's cards are worth, from the owner's market-based player weights. Each player on a card adds **(her Weight + 1) × the subset's Multiplier** points (blank Weight = 0, blank Multiplier = 1). A player's value is her own points; a team's is the points of the players it brings to each card, so a dual card of two clubs credits each club its own player's points, and values add up to the set's. Custom teams take their players' points, including from shared cards.
- The Breakdown's **Rank by** offers **Value %** first and ranks by it by default (until the visitor picks another ranking; the other rankings still rank by their counts). Value shows as the team's or player's **share of the set's value** (points are internal and never shown), and it stays out of the sublines. The stats card (Breakdown and Checklist) leads with a **Value %** row: share, rank and how it compares with an even share.
- Value appears only when at least one player in the doc has a Weight, so docs without weights look exactly as before.

### Changed
- **The Break tab is the owner's**: the Breakdown shows it only to people who can read `Products.Box_Price`, which an access rule keeps owner-only. Everyone else sees the Default view with no tabs.
- **Site text**, trimmed to what each control needs:
  - Removed explanatory captions: the Break price caption ("Split by each spot's share…"), the Other subtitle, the no-price prompt in the Breakdown summary, and the descriptions under Live / Pulled / Off market in the 1/1 status menu.
  - Empty states show a count or a **Clear filters** button instead of a sentence ("0 cards", "0 pulled", "0 results for "x"", "0 players"). Stats-card rows the set has none of show just the 0.
  - Shorter wording without negatives or progress notes: "From another set" (custom-team players from other sets), "$—" (a box with no price), "—" (a card with no player), "Saving…", "CSV copied to clipboard", "Marking 1/1s requires the edit link", "Save error: …", "Unrecognized code", "Empty code", "This widget needs full document access (widget settings).", "Opens inside a Grist document", "Reload the page to finish loading". In Customize: "Share code" and "Import a code".
- The Breakdown shows no tabs in a doc without player weights (was: Break shown but disabled).
- The set menu lists only sets with a link (entries without a `url` were shown dimmed).

### Requires
- **Access rule on Products.Box_Price**: `user.Access != OWNER` → `-R` (memo "Box prices are for the owner's Break tab."). Without it every reader sees the Break tab. Done in the Checklist Sandbox and all four live docs.
- **Subsets.One_Of_One_Bonus** (Numeric, data, label "1/1 Bonus"): the bonus per live 1/1 as a fraction of the card's points (0.5 = a card with its 1/1 out is worth 1.5×). Done in the Checklist Sandbox: 0.5 on every subset, and the Case Hit/SSP multiplier raised from 3 to **4** (Color Blast, Manga, Stained Glass) so case hits keep their weight against cards with live 1/1s. Added to the four live docs at 0.5 on every subset (Dec 7).
- **Products.Box_Price** (Numeric, data, currency USD): the price of one box, used to price a break. Blank = typed in the Breakdown. Done in the Checklist Sandbox and all four live docs (Dec 6), with the owner-only access rule.
- **Players.Weight** (Numeric, data): the player's weight from market research (1 = a typical player; open-ended, the set's top player around 17). Replaces the empty `Players.Value` column (renamed).
- **Subsets.Multiplier** (Numeric, data): 1 base or insert, 2 relic, 3 autograph, 4 case hit, 6 autograph relic. Case hits went from 3 to 4 in the sandbox and all four live docs on Dec 6.
- Done in the Checklist Sandbox (weights and multipliers from the owner's Prizm Black sheet; team totals match the sheet's CL Points for all 16 clubs).
- Done in Prizm Black, Donruss Optic and Crown Royale (Nov 30, 2026) with one reconciled weight list (the Prizm Black sheet, the newest and a superset of the others), so a player has the same weight in every set. `Players.Weight` is readable by everyone and editable only by the owner (non-owners: -U; changed Nov 30), so visitors see Value %.

## v8 — 2026-11-27

### Changed
- Case hits are labeled **Case Hit/SSP** everywhere: the checklist's Type filter and chips (and the CSV's Type column), the stats card's row, and the Breakdown's **Rank by** pill and sublines.

## v7 — 2026-11-27

### Added
- **Breakdown** (`breakdown.html`, beside the checklist; called Dashboard while it was built): the set's teams, ranked. Tabs **Default** and **Break** (Break is shown but not available yet). A search box and a **Rank by** pill (Autos, Case hits, 1/1s live, Cards); no filters. Each team card is tinted with its color and shows its rank, its name, the other three numbers, and the ranked number with its share of the set (bar with an even-share tick in the middle).
- Clicking a team opens its players, ranked the same way, each showing her rank across the whole set and her own share bar. Players sit under their team (or their custom team).
- **Rank by** starts with **Cards**, the default; then Autos, Case hits, 1/1s live. Each team's and player's subline lists the other numbers in that order, so cards comes first whenever it isn't the ranked number.
- Chart buttons on teams and players flip the whole team card to the stats card (the same one as the checklist): the team's stats, or that player's, with her name on top. The rest of the list dims until it flips back (chart button, **Back to the list**, Escape or a click on the dimmed list). Read-only.
- Search: typing a team's name shows that team; typing a player's name shows her team, open, with only the matching players. Matching players are offered in a dropdown to pin as chips: pinned players show only their teams, open, with only them, so several players can be compared. **Clear all** removes the chips.
- The Breakdown has the same **Customize** button and drawer as the checklist, so My teams can be edited from either page; both read the same saved teams, so a change in one shows in the other.
- **Navigation** on both pages: a view button (**Checklist ▾** / **Breakdown ▾**) switches between the doc's two pages, and the set's name beside it opens the set menu (Featured and years, as before). Switching sets keeps the view: from the Breakdown, a set opens on its Breakdown when sets.json lists one (`breakdown`), else on its Checklist. The view menu finds this doc's pages by name ("Checklist" and "Breakdown"), so it works in docs that aren't in sets.json too. Its links use Grist's address for the doc (`/<urlId>/<slug>/p/<page>`, or a listed set's own link); a bare `/<doc id>/p/<page>` makes Grist drop the page.

### Changed
- Fewer explanatory lines: the stats card drops its legend ("tick = an even share…") and its footer note ("Whole set, every product. Cards shared… count half in shares."); the footer now says "<Product> only" when one product is chosen in Filters, and is otherwise just the back button. The 1/1s count reads "4 of 11 live" (was "still out there"). The My teams section drops its explanation line.
- My teams (custom teams and the Customize drawer) moved into a shared file, `lib/teams.js`, used by the checklist and the Breakdown. No change in how it works.
- The popup menus and the set switcher moved into a shared file, `lib/nav.js`, with the new view menu. The 1/1 status menu uses the same popup.

### Added
- **Stats** (Checklist tab): a chart button at the right end of every team and player group header (grouped by Team or Player) flips that group's card over to show its stats where its cards were, opening the group if it was closed. Four rows, one per top-line number: **Autos**, **Case hits**, **1/1s live** and **Cards**. Each shows the number and its rank on the left, and its share of the set on the right: a percentage, a bar whose middle tick is an even share (1 of the teams or players; full at twice that), how many times an even share it is, and the count behind it. A number the set doesn't have (e.g. no case hits) says so, with no bar or rank.
- While a card is flipped, the rest of the list is dimmed and can't be used, and the flipped group can't be collapsed. Filters still work and the numbers follow the Product filter (one product chosen → that product only; other filters don't change them). The chart button, **Back to cards**, Escape or a click on the dimmed list flips it back, showing the group's cards. One group at a time; switching tabs or grouping drops the flip. With reduced motion the card changes without the flip.
- Custom teams get stats like any team.
- The stats come from a shared file, `lib/stats.js`, beside the widget, so the dashboard can show the same component when it moves into the repo. It's copied into each release folder with `index.html`.

### Added
- **Customize**: a button in the top-right corner, across from the set title, opens a side drawer (a bottom sheet with **Done** on phones). Escape, the close button or a tap outside closes it, and focus returns to the button.
- **My teams**, the drawer's first section: visitors can make their own teams and claim players for them. A switch turns the whole feature off without deleting anything. Each team is a card with its own switch, color and name, and the player and card counts; it opens to edit the name and color, claim players from the set by name, remove them, or delete the team. Cards start closed, except a team with no players yet.
- Custom teams **override** the doc: a claimed player's cards leave her real team for the custom one in every view (grouping, Team filter, team shading, search, the 1/1s tab) and in CSV downloads. On a shared card, each player brings her own team: with one player claimed, the card lists the custom team and the other player's team (shown under both, blended tile, half credit); with every player claimed, it belongs only to the custom team. A real team that loses all its players drops out of the list. Custom teams are listed first.
- Any name can be added to a team, not only players in the current set, so one team (e.g. "Personal Collection") can be built from a single checklist. A name that matches a player here takes this set's spelling; any other is kept as typed (shown dimmed, with a notice) and claims that player in whichever set lists her under that name (case and accents ignored).
- A player is on one custom team at most; claiming her for another moves her (with a notice). A custom team can't take a real team's name.
- Custom teams are saved in the browser only (`localStorage`, key `cl:customTeams`), never in the doc. Every set's widget shares them, so a team made in one checklist appears in the others with whichever of its players are in that set (the rest are shown dimmed). Other widgets on the same site pick up changes through the `storage` event.
- **Share/import**: the teams as a `CT1:` code to copy, and a box to paste a code. Imported teams replace custom teams of the same name.
- While custom teams change the view, the **Customize** button turns dark with a green dot.
- Each custom team has its own on/off switch, beside the switch for the whole feature. A team that's off keeps its players but doesn't claim them; turning the feature back on restores each team's own setting. Share codes keep each team's switch.
- The custom team's tint uses the same calculation as the Teams table's `Tint` formula (checked against the 16 NWSL club tints).

### Requires
- Each doc that gets the Breakdown needs a page named **Breakdown** with the widget at `…/widgets/latest/breakdown.html` (full access); its Checklist page must be named **Checklist**. To keep the view when switching sets, add each set's Breakdown page link to sets.json as `breakdown`. Done for Prizm Black, Donruss Optic and Crown Royale (Breakdown is page 12 in each) before this release.

## v6 — 2026-11-25

### Changed
- The search box, the **Filters** button with its chips, and the filters panel stay pinned to the top while scrolling; the set title, tabs, count/Group by row and the list scroll away. The pinned bar gets a light shadow once it sticks, and an open filters panel scrolls on its own if it's taller than the screen. (The tabs were the pinned part before.)
- Rows reached by keyboard or "Show in the 1/1s tab" stop below the pinned bar instead of behind it.

### Added
- **Back to top**: a footer button at the end of the list (shown when the page is longer than the screen), and a floating button in the bottom-right corner after about a screen of scrolling, which hides once the footer is in view. Used from the keyboard, it also moves focus to the selected tab.

### Requires
- Nothing. No document changes.

## v5 — 2026-11-25

### Changed
- The set menu lists sets by their `order` number in `sets.json`: lowest first in each year, highest first in Featured. If more than three sets are featured, Featured shows the three with the highest numbers. Sets without a number go last.

### Requires
- `order` numbers in `sets.json` (already there). No document changes.

## v4 — 2026-11-25

### Added
- Set switcher: the set's name (e.g. **Prizm Black**, "2026 Panini · NWSL") is the page title, and clicking it lists the other checklists. A set opens in the same tab on its Checklist page, with Grist's panels hidden. On phones the list opens as a bottom sheet. The menu has a **Featured** section (up to three sets marked `featured`) that opens first, and a section for each year that opens on click; only one section is open at a time. A set listed without a link (e.g. "Coming Soon...") shows dimmed and can't be opened. The list comes from `sets.json` at the site root, grouped by year; a doc that isn't listed shows its own name as the title (read from Grist's API), or **Checklists** if the name can't be read.

### Requires
- `sets.json` on the site (in the repo root). Without it the title is just the doc's name and there's no menu. No document changes.

## v3 — 2026-11-25

### Changed
- Design cleanup: one set of drawn icons (chevrons, close, check, download, filters) replaces text glyphs; tags use 6px corners and controls are pills; card numbers are lighter with aligned digits; print runs are emphasized in parallel chips ("Prizms Blue **/149**"); **Download CSV** is a pill with an icon; **Clear all** sits beside the filter chips.
- 1/1 slots use the same row layout as the Checklist: team tile with the card number, the card name with "Parallel · team" (or subset) beneath, and a status pill on the right where the parallel count sits. Grouped by player, slots lead with the subset like card rows.
- Each 1/1 has one of three statuses: **Live**, **Pulled** or **Off market** (pulled, and the owner says it isn't for sale). Clicking the pill opens a menu of the three; on phones it opens a bottom sheet, and tapping a choice applies it. This replaces the separate Pulled and Off market toggles. Live removes the logged pull, Pulled logs one, and Off market logs one with `Off_Market` set (or flips it on a pull already logged).
- Pills read **Live**, **✓ Pulled** or **🔒 Pulled** (off market, in a deeper green). The 1/1 chips in an expanded Checklist row use the same three looks.
- The Status filter has **Off market** alongside Live and Pulled; any mix can be chosen. Docs without `Pulls.Off_Market` show only Live and Pulled.
- The card row chevron moves from the tile to just after the card name. On both tabs the card number is centered across its tile and vertically on the card's line.
- The parallel count and 1/1 status pills are a little larger.
- Cards with several teams (e.g. "Gotham FC / Kansas City Current") appear under each team when grouped by team, and match either team in the Team filter, instead of forming a combined team.
- With a team filter (grouped by team) or pinned players (grouped by player), only the chosen teams' or players' groups are shown, even when a shared card also belongs to another.
- Team shading from an optional Teams table (`Team`, `Color`, calculated `Tint`): each card row (and 1/1 slot) tints the rounded tile behind its card number with its team's color, leaving the rest of the row neutral; group headers are fully tinted when grouped by team. Cards with several teams blend from the first team to the last.
- Filters moved into a panel behind a **Filters** button, with every option visible once it's open. Active filters and pinned players show as removable chips next to the button.
- Player suggestions appear in a dropdown under the search box (arrow keys and Enter work) instead of a row of pills. Typing still filters the list.
- Groups start closed and open or close only when clicked or with Expand all. Filter changes no longer open or close them.
- Card rows show a chevron after the card name. The pill on the right shows the number of parallels with a rainbow stacked-cards icon; the subset (or team, when grouped by subset) and any custom print runs move under the player name. Click a row to list every parallel.
- When grouped by player, card rows lead with the subset and show the card name underneath.
- In an expanded card row, each 1/1 shows whether it's live (dark with a rainbow ring), pulled (green with ✓) or off market (deep green with a lock). Clicking it opens the 1/1s tab narrowed to that card, highlights the slot and focuses its status pill.

### Requires
- Optional `Teams` table (`Team`, `Color`, calculated `Tint`, `Tint_Override`) for team shading. Without it rows aren't shaded.
- `Pulls.Off_Market` for the **Off market** status. Without it the menu and Status filter offer only Live and Pulled.

## v2 — 2026-11-25

### Changed
- Pulled 1/1s show an **Off market** toggle in place of the free-text Forever Home box. The widget no longer reads or writes `Pulls.Forever_Home`.
- The 1/1 CSV export has **Off Market** and **Reported** columns in place of Forever Home.

### Requires
- `Pulls.Off_Market` (Bool) for the toggle. Without it the toggle is hidden.
- `Pulls.Reported_At` (DateTime) for the Reported column. Without it the column is left out.

## v1 — 2026-11-25

First numbered release, identical to the widget previously served from `widgets/default/`.

- Checklist view grouped by subset, team or player, with search, filter pills and a CSV export.
- 1/1 view with a progress bar per group, pull toggles and a free-text Forever Home box.
