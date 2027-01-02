# Break changelog

All changes to the Break page, newest first. **Unreleased** describes what's in `break/dev/` and not yet in a numbered version.

## Unreleased

- **Break opens on an index of every break,** called Breaks (#234, #235). It takes the place of the Active and Finished lists, and of the page that said 0 breaks.
  - **Selling:** each running break's sales, how far they are from break even or the target, its bar with both lines named, and how many spots are for sale, sold and pending. Orders that match no spot are in orange, beside Sync.
  - **Set up:** each break that hasn't started, with its spots and target.
  - **Finished:** each break's sales, fees and profit, as in its record, and a total of them all. The last five are listed, and All has the rest.
  - **Start with a box:** every set's boxes, with their prices. Pressing one opens a new break with one of it.
  - Reloading stays on the break that's open, and an edit that was left open still comes first. Closing or deleting a new break that was begun from the index goes back to it.
  - In streamer mode it has the names of the breaks being sold and finished, and how many of their spots are sold.
- **The menu under a break's name ends with Index,** in place of Active breaks and Finished breaks.

## v11 — 2027-01-01

- **A break that's set up is a price sheet** (#248): a list of its spots, each with its Share, its Target and what it will be Asking once the break starts. A break that's selling has cards, so the two look different.
  - A spot opens to its players, in the same columns. What they ask adds up to the spot's. Cards of a spot with none of its players are in a row called Other cards.
  - What the break costs is in a panel beside the sheet, or over it on a phone: each box with its (i) and a link to its checklist, Miscellaneous, Profit and Fees. Over them is the Target they add up to, with Break even under it. Duplicate, Edit and Start are there too.
  - Search is right over the sheet. How many spots, the pinned players and Sort by are over Search.
  - Sort by has A–Z and Price, here and while a break is edited or sells (#265). The Target heading sorts by price too.
  - Player breaks have the same sheet, with each spot's cards by kind where there's room.
  - **Edit keeps the sheet,** with a checkbox on each spot and on each player of an opened one. A press anywhere on a row selects it, and the arrow at its end opens it. A spot with some of its players selected says how many, and its checkbox has a dash.
  - The editor is where the costs were, with the Target and Break even at the top and each product's total beside its name. Its amounts are rounded as they are once the break is saved. What's in view stays where it is on the screen as the editor opens and closes.
  - While a break is edited, one bar across the page has Search and the actions for what's selected, as while it sells.
  - A new break starts with the editor and an empty sheet.
  - A player's target, here and in a sale, is her part of her spot's.
- **The spots for sale have a heading** (#236), while a break sells: For sale, how many, and Sort by, which phones have too. It's level with Pending and Sold.
  - **One bar across the page** has Search and the actions for what's selected. It stays in view while the page scrolls. The spots stay where they are on the screen as they're selected.
  - Search filters the spots for sale, and the heading says how many it found ("2 of 6 spots"). Pending, Sold and the removed spots stay whole.
  - With a keyboard, Enter on a selected spot goes to its actions.
  - The money is beside the break's summary, over the bar. With the Whatnot extension, its panel is over the Sold list.
- **Sell asks for the price** (#237). With spots selected, the bar has Sell, Bundle, Return and Remove. Sell shows Sold for, with the asking price, and Fees. Sell again, or Enter, makes the sale. Cancel, or Escape, goes back to the actions with the same spots selected.
- **Shorter wording.** The editor has Products, Miscellaneous and Profit, with Save and Delete. A break that's set up has Duplicate, Edit and Start, and one that's selling has Finish. A spot has a Target, before the break starts and while it sells. Every question can be answered with Cancel.
- **Bundle, Split and Return.** Bundle puts two or more spots or players in one spot, and Split gives a player a spot of her own, while editing (#249) and while selling. A bundle made while selling (#238) is named like one made in the editor. Its target and break even are those of its spots together, and it asks 20% over the target.
  - **Split** gives a player a spot of her own, under her own name and with her own target, and what she left keeps the rest (#264). A bundle left with one spot ends, and that spot is for sale by itself. The only player of a team in a bundle takes the team's spot out, with the team's own cards.
  - **Return** sends a player to the spot she started the sale in, and a bundle's spots back to where they were before it. A player whose team is in a bundle goes back to her team there. A bundle and a player who was split from it are sold, removed and returned separately.
  - A bundle put in another becomes part of it. Selecting a bundle and a player and pressing Bundle puts her in it, with the bundle's name suggested. Each spot's note goes with it.
  - A bundle made in the editor is one of the spots the sale starts with: players can be split from it, and go back to it with Return.
  - In the editor of a team break, Split gives one player or several their own spots in one step, each under her own name. Rename gives a spot another.
  - In the editor, a player break says Split for taking a player out of a bundle, and a bundle left with one player ends in both kinds of break.
  - Breaks already being sold in which a player was split from a bundle keep their names, targets and sales. That bundle is then a spot like one made in the editor.
  - While a spot is being named, Cancel, or Escape, goes back to the actions with the same spots or players selected (#266). A sale that was already entered as a bundle stays one entry, and so does a Whatnot order for several spots. Bundle under… puts low-priced players in their teams' Others. Return also brings back a removed spot or a sale. Clear is beside the names of what's selected (#263).
- **A bundle says what it holds** (#267), in a line under its name: for sale, in Pending and Sold, among the unsold spots, on the finished record and in streamer mode. Whole teams go by their names, and players picked from a team by theirs. A spot made in the editor has its players. Past six names the line ends with how many more, as in "+4", and an opened card or sale has them all, as the record does.
  - It has what's in the bundle now: a team that a player was split from is "Gotham FC - Others" there, and whole again once she's returned to it.
- **The finished record's profit is Sales less Costs and Fees** (#242). What the unsold spots cost is under it, on its own, with how many there are. The list of spots has a total for the sold ones and one for the unsold, whose Profit is $—. Breaks that are already finished show it this way too.
- **Duplicate is a button beside what the break costs,** and Copy spots is the clipboard icon by the break's name, while there are spots for sale.
- **A box's (i) lists what its listing guarantees.**
- **While selling,** the bar's lines reach towards their labels, a sale lists its price, and notes and Fees are in the opened sale. The line under the Sold list counts the spots taken off the sale and those removed while editing (#240). It opens to list the first under Unsold, with their costs, and the second under Removed, by name. Ignored Whatnot orders are counted apart, as in "2 removed · 1 ignored" (#241).
- **The Active list** gives each running break's total sales as an amount, pending sales included (#247), as on the break's page.
- **The menu under the name** ends with Active breaks and Finished breaks, by name alone (#250).
- **The Whatnot extension (0.1.1)** links to where a token is made, and says which permissions it needs. An order that matches no spot can be ignored (#241). Ignored orders are listed under Ignored, after the removed spots, where Return brings them back to Orders. The Active list leaves them out of its count.
- **Streamer mode,** for a window that's on a stream: the icon at the right of the page's footer, with people under a signal. The signal lights up while it's on. A break being sold then shows what's asked for each spot and each of its players, and one Sold list with the prices, pending sales included. Targets, break even, over and under, totals, notes and unsold spots are left out, and selling works as before.
  - It belongs to the window it's turned on in, and is kept through a reload. Another window on the same break has every number.
  - A finished break lists its sold spots and their prices.
  - Active and Finished list the breaks being sold and finished, by name and how many spots are sold. Breaks being set up, Import, New break and Duplicate are back when it's off.
- **The Active list shows how each break is selling.** One that's running has a bar that fills with its sales, with the same lines for break even and the target as beside its spots, and its total sales. One that's being set up is Created, with how many spots it has and the same bar, empty.
- **A sale can be pending,** when its payment is still to come. Open the spot in the Sold list and tick Pending, beside Fees (#239). It moves to a Pending list above Sold, under an orange heading, and its part of the bar is orange too. Clearing the box moves it back. A bundle is pending as one. The Active and Finished lists say how many are pending, and the finished record marks them, with their amount in Sales.
- **The Sold and Pending headings are alike:** how many spots, and their total. The number at the top is both together, with how far they are over or under their targets beside it.
- **Sync, for one break or all of them,** in the Active list. With the BRT extension, each running break that has a Whatnot show has a Sync button, when it was last synced, and how many of its orders match no spot. Sync all is at the top. While the list of breaks is open, orders are read only when one of these is pressed. An open break reads its own every 30 seconds.
- **Two breaks can be open side by side,** each in its own window or tab. Opening, editing or selling a break in one leaves the other on its own break, with what's selected and typed there. Two windows on the same break still show the same thing.
- **Each window has its own unfinished edit.** It comes back when that window reloads, or in the next new window if that one was closed.
- **Two breaks can bring in Whatnot sales at the same time,** one in each window.
- **A break can have several Whatnot listings** (#243). When a show's orders come from more than one, Listings has a checkbox for each. Ticking one brings in its orders, and clearing it undoes the sales that came from it. When two orders name the same spot, the earliest gets it and the other goes to Orders. A spot that's already sold stays sold when another listing is ticked.

## v10 — 2026-12-30

- **Players can get spots of their own while a break sells** (#224). Open a spot, tick the players, and press Own spot, or Spot for each. The spot's target is split between them and the rest, and every other price stays the same. The rest is "Washington Spirit - Others", or the name of the one player left. The new spots are left selected, to sell. **Put back,** with one selected, returns her to the spot she came from while both are for sale.

## v9 — 2026-12-30

- **Put back keeps the page where it is** (#219) while a break is edited, with the next Put back in the same place, so several can be pressed in a row. A message names the spot that's back.
- **What acts on a break is by its name, as icons** (#215, #217): Duplicate, Export and Delete, while it's set up, while it sells and once it's finished, and on a spot's page. The menu under the name has the recent breaks, Active and Finished, and New break on phones.
- **Copy spots** is a button in the break's summary, while there are spots for sale.
- **Delete break** is one of the icons, no longer in the editor. Deleting asks first, and Enter keeps the break.
- **Requires** the navigation v5 and shared files v5.
- **Add to spot** moves the players selected in edit mode to a custom spot that's already in the break, chosen from a list (#210). With one custom spot selected too, the button has its name, as in "Add to Stars". The spot keeps its name and place. It's there in team and player breaks.
- **A spot name is refused only when something in the break has it** (#214). A name ending in "- Others" can be typed, as when a spot that Group low costs made was renamed or deleted. A custom spot that's hidden because its boxes aren't in the break gives up its name, and becomes "Stars (2)". For a removed spot's name, the message says it's in Removed.
- **While a break is edited, saving or leaving it has a bar of its own** (#211), at the top of the page, with the break's name. The bar with Search has only the actions for the selected spots. Both stay in view while the page scrolls.
- **Cancel says what it does:** Discard changes, Delete break for one that was never saved, or Close when nothing changed. The first two ask first, and Enter keeps editing.

## v8 — 2026-12-26

- **Copy spots,** in the menu under a break's name, copies the name, asking price and players of each spot, to paste into the custom spot sheet of Whatnot's Breaks (#197). While a break sells, it has the spots still for sale. Over 75 spots, the message has Whatnot's limit.
- **Sales come in from a Whatnot show** (#198), with the BRT extension (`extension/`) and a break being sold. Choose the show, and its orders are read every 30 seconds. One whose title ends with the name of a spot still for sale sells it, at the order's price. The others are listed under Orders, to give a spot or dismiss. One can go to several spots, as a bundle (#204). When two breaks share a show, Listing says which orders are this one's. Without the extension, nothing of it shows.
- **Bundles** (#207). Spots sold together for one price are one entry in the Sold list, with one figure for how far over or under they are. Opened, it has each spot's part of the price, and one price, Fees box, note and Undo sale for all of them. **Bundle,** beside Sold when several spots are selected, sells them that way. A Whatnot order for several spots is one too.
- **Requires** shared files v4.

## v7 — 2026-12-26

- **Target profit has a field of its own,** beside Other costs. The setup shows two totals: Break even, which covers the boxes, Other costs and the fees, and Target, which adds the profit. The spots split the Target.
- **Fees are a percentage of what the spots sell for,** in place of a percentage added to the costs. The same number gives a slightly higher total.
- **While a break sells, a bar fills with what's collected,** with one line at break even and one at the target. It replaces Left to collect and Unsold, at asking.
- **The Sold list says how far each spot sold over or under its target,** and its heading adds them up. Unsold spots taken off the sale are on a line under it, which opens to list them.
- **A sale has a Fees box,** ticked unless you clear it, when it's entered or later from the Sold list. A sale with no fees is measured against the target without them, and none are taken from it in the record.
- A spot's Cost is called its Target. While a break sells, a card has the spot's target and break-even prices in place of its players, who are listed when it's opened.
- **A spot can be removed from a break in edit mode.** The spots that stay split the whole target, so their prices go up. Removed spots are listed under the others, with Put back.
- **While a break sells, Remove takes a spot off the sale as unsold,** in one press. Put back returns it. Its cost stays its own: spreading it over the other spots, and keeping it at cost, are gone.
- **The finished record is a balance sheet:** sales, less the sold spots' costs, the fees and what the unsold spots cost, and the profit, beside the target profit. Each spot has its cost, the price it sold for, its fees and its profit, and the columns add up to the totals. Unsold spots have a heading of their own, and spots removed in edit mode are listed under Removed.
- Selecting three or more spots in edit mode shows how many, with a list of them, and the buttons for them.
- Breaks saved before this open with their Other costs as the target profit. A break already selling, or finished, keeps its prices. Its bar has the target line only, and its record has the break price as its cost. Costs already spread stay spread, and a spot that was kept is unsold.

## v6 — 2026-12-25

- **One mark for the owner covers dev, live and the page listing every set.** The Live / Dev switch no longer passes it on. A browser marked only on dev needs `#owner` once more.

- The browser tab says which break is open, as in "Friday night mix · BRT". A shared link shows a title, a description and BRT's picture (#162).

## v5 — 2026-12-25

- **The row of products is at the top** (#158): Checklists, which opens the page listing every set, and Breaks, which opens the list of breaks. While a break is edited, Breaks leaves it as Cancel does, and asks first if something would be lost.
- **A break has no row of tabs.** Its boxes' names in the summary link to their checklists at every width, as they did on phones. All checklists is gone, as Checklists replaces it.
- **The gear button is gone.** Export is in the break's menu, for a break or a run, and Import is on the list of breaks.
- **The owner gets the Live / Dev switch,** in the row, or in the break's menu on phones. Following Breaks from a checklist where Grist knows the owner marks the browser as theirs; it's asked nothing after that. The switch hands the mark on, as dev and live keep what they save apart.
- New break is beside the title. On phones it's in the break's menu, or beside the title when there are no breaks.

## v4 — 2026-12-24

- **The files shared with the checklists are a component of their own,** in `shared/` (#161), in place of the copies in widget v14. Every spot's cost is the same. Break gets what the checklists changed since v14:
  - On a spot's page, the heading of an open section stays in view while its cards scroll. Closing it from there keeps the place.
  - A long card number ("SS-AO") fits its box.
  - "Case Hit/SSP" is called "Case hits".
- On phones, the ? panel stays open when the browser's address bar comes or goes, and swiping it doesn't scroll the page behind.

## v3 — 2026-12-24

- **The page opens without waiting for every set** (#150). The header, the break's name and its boxes show at once. Running and finished breaks need nothing from Grist: spots can be sold, and the break finished and exported, when Grist can't be reached. A break being set up opens once its own sets have loaded, and the others follow in the background.
- **A set that can't be read stops only the breaks that use it.** The message names the set, with Try again; it also tries again by itself when the connection returns. Until all of a break's sets are there, it shows no total and no spot's cost, and a box whose set is missing is never called renamed or removed.
- What's typed, selected, opened and scrolled to stays as the rest arrives.
- Only the sets a break uses are joined, so its costs don't depend on what else has loaded. The RC badge follows those sets too: a player who's a rookie in one set only has it in breaks of that set. So does the color of a custom spot.

## v2 — 2026-12-23

- **Navigation in the header** (#141). The break's name opens a menu with the last three breaks opened, the Active and Finished lists, New break and Duplicate. The row under it links to the checklists its boxes come from and to every checklist by year. Where that row is too narrow, as on phones, the box names link to their checklists instead.
- **Active and Finished lists,** with each break's checklists, status and total.
- **One break, one run.** A started break is listed as its run, and finishing it moves it to Finished. Duplicate sets the same break up again. A break run more than once before this has a row for each run.
- Deleting a run that's still going brings back the break's setup. Deleting a finished break removes its setup too, unless another run used it.
- An imported break is shown at once, even when a run was open.
- Saved breaks now keep when they were last saved, and the browser keeps the last breaks opened (`bk:recent`). v1 can still read everything saved.
- **The header is drawn by the shared navigation** (`nav/`), which has versions of its own (#144). This version loads `nav/latest/`, so a new navigation reaches it without a release of Break.
- The search box no longer shows for a moment while the page loads, when what opens has none: a finished break, or no breaks.

## v1 — 2026-12-23

The first numbered version: Break as it was on that day, with a dev copy beside it (#118). Nothing about using it changes, and breaks and runs already saved still open.
