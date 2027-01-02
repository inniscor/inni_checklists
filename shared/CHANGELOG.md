# Shared files changelog

All changes to the files the checklists and Break share, newest first. **Unreleased** describes what's in `shared/dev/` and not yet in a numbered version.

## Unreleased

- **Watch, on a player's page** (#233), in place of Add to a watchlist. Once she's on a list it's Watching, with the icons of up to four lists, then how many more. Each list in its menu has a checkbox. On a phone the sheet is headed with her name. The button shows each change, without a message.

## v6 — 2027-01-01

- `Ranks.badges(full)`: a player's card-type badges. `h.value`, for `Ranks.players`: the heading of the value column, in place of Price or Value (#248).
- `SetStats.boxNote` gives only the counts that a box's listing states. It's '' when it states none.
- Memorabilia cards are called relics everywhere they're named. The column in Grist is still `Memorabilia`.
- Wording: Value (Sort by, and the player table), Price (the player table of a break), one list of icons in the legend, search suggestions as names alone, Cancel when deleting a watchlist, and one message for a player added to a watchlist, whichever set she's from.

## v5 — 2026-12-30

- An opened spot or team stays in view below the toolbar when the toolbar sticks under another bar (#211).

## v4 — 2026-12-26

- `MyTeams.exportCopy(text, from, { said, label })`: a page can copy something other than an export code, with its own message, and its own name for the box that shows when the browser won't copy it (#197).

## v3 — 2026-12-25

- `Watch.openMenu(button)`: the watchlists in a menu, each with its switch (#182).

## v2 — 2026-12-25

- **A page can do without the Customize button** (#157, #158). Its drawer is then only the box for a code to import or to copy, and the ? is one of the header's own tools.
- **Watchlists have a page of their own there** (`Watch.show()`), also when there are none: New list, Import, and a switch on each list. With the button, everything is as it was.

## v1 — 2026-12-24

- On phones, the ? panel stays open when the browser's address bar comes or goes, and swiping it doesn't scroll the page behind.

- The files both pages use become a component with versions of its own (#161). They're those of widget v18. What makes a section's heading stay in view moves here from the checklist's page, so Break has it too.
