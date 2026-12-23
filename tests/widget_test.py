"""Headless browser tests for the checklist widget.

Usage:
    python3 tests/widget_test.py [widget folder]     # default: widgets/dev

Loads the widget with sample data (tests/fixtures/demo.json) in demo mode, plus once inside an iframe with a
stand-in for the Grist plugin API, and checks layout, the status menu (including the Pulls changes it makes), the
Status filter, the set switcher and its fallbacks, at desktop and phone widths.

Needs Playwright for Python (pip install playwright, then: python3 -m playwright install chromium).
Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
Exits non-zero if any check fails or the page throws an error.
"""
import base64
import copy
import csv
import functools
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WIDGET = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "widgets/dev") / "index.html"
DEMO = json.loads((ROOT / "tests/fixtures/demo.json").read_text())
SETS = json.loads((ROOT / "sets.json").read_text())
PLUGIN_TAG = '<script src="https://docs.getgrist.com/grist-plugin-api.js"></script>'
TMP = Path(tempfile.mkdtemp(prefix="widget-test-"))

results, page_errors = [], []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


# The doc's pages, as the widget reads them from Grist (to link Checklist and Breakdown).
PAGES = [{"id": 10, "name": "Checklist"}, {"id": 12, "name": "Breakdown"}]


def demo_page(browser, tab="checklist", by="subset", w=760, h=900, demo=None, sets=SETS, sort="name",
              doc="pCMKPajFwTiuzyVLySNiMT", name="2026 Panini Prizm Black NWSL", custom=None, pages=PAGES, url_id="", storage=None, access=None):
    """The widget in demo mode: data, set list and doc identity come from window globals instead of Grist."""
    js = ("localStorage.clear();"
          f"localStorage.setItem('cl:tab',{json.dumps(json.dumps(tab))});"
          f"localStorage.setItem('cl:view',{json.dumps(json.dumps({'groupBy': by, 'sortBy': sort}))});"
          f"window.DEMO_DATA={json.dumps(demo or DEMO)};window.DEMO_SETS={json.dumps(sets)};"
          f"window.DEMO_DOC_ID={json.dumps(doc)};window.DEMO_DOC_NAME={json.dumps(name)};window.DEMO_PAGES={json.dumps(pages)};window.DEMO_URL_ID={json.dumps(url_id)};window.DEMO_ACCESS={json.dumps(access)};")
    if custom is not None:
        js += f"localStorage.setItem('cl:customTeams',{json.dumps(json.dumps(custom))});"
    for k, v in (storage or {}).items():
        js += f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});"
    f = TMP / f"demo_{tab}_{w}.html"
    # The page is written to a temp folder, so files beside the widget (lib/) are loaded from the widget folder itself.
    f.write_text(WIDGET.read_text().replace(PLUGIN_TAG, f"<script>{js}</script>").replace('src="lib/', f'src="{(WIDGET.parent / "lib").as_uri()}/'))
    pg = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
    pg.set_default_timeout(5000)
    pg.on("pageerror", lambda e: page_errors.append(str(e)))
    pg.goto(f.as_uri())
    pg.wait_for_timeout(250)
    return pg


DASH = WIDGET.parent / "breakdown.html"


def dash_page(browser, w=760, h=900, demo=None, custom=None, doc="pCMKPajFwTiuzyVLySNiMT", sets=SETS, pages=PAGES, storage=None, brk=False):
    """The Breakdown (a tab of the widget), or with brk the Break page (breakdown.html beside it), in demo mode, like demo_page."""
    js = ("localStorage.clear();localStorage.setItem('cl:tab','\"breakdown\"');"
          f"window.DEMO_DATA={json.dumps(demo or DEMO)};window.DEMO_SETS={json.dumps(sets)};"
          f"window.DEMO_DOC_ID={json.dumps(doc)};window.DEMO_DOC_NAME='Checklist Sandbox';window.DEMO_PAGES={json.dumps(pages)};")
    if custom is not None:
        js += f"localStorage.setItem('cl:customTeams',{json.dumps(json.dumps(custom))});"
    for k, v in (storage or {}).items():
        js += f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});"
    f = TMP / f"dash_{w}{'_break' if brk else ''}.html"
    f.write_text((DASH if brk else WIDGET).read_text().replace(PLUGIN_TAG, f"<script>{js}</script>").replace('src="lib/', f'src="{(WIDGET.parent / "lib").as_uri()}/'))
    pg = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
    pg.set_default_timeout(5000)
    pg.on("pageerror", lambda e: page_errors.append(str(e)))
    pg.goto(f.as_uri())
    pg.wait_for_selector("#list .group, #gobreakdown")
    return pg


def dash_rows(pg):
    """Breakdown rows: team cards (grouped by team) or ranked player rows (grouped by player)."""
    return pg.evaluate("""() => [...document.querySelectorAll('#list .group')].map((g) => g.classList.contains('tcard') ? ({
        name: g.querySelector('.thead h2').textContent, rank: g.querySelector('.trank')?.textContent || '',
        value: g.querySelector('.tfig b').firstChild.textContent.trim(), small: g.querySelector('.tfig > span')?.textContent || '',
        open: g.querySelector('.tmore').getAttribute('aria-expanded') === 'true' }) : ({
        name: g.querySelector('.pn').textContent, rank: g.querySelector('.trank')?.textContent || '',
        value: g.querySelector('.pf').firstChild.textContent.trim(), small: g.querySelector('.pf small')?.textContent || '', open: false }))""")


def dash_players(pg, team):
    """The players in a team's open panel (name and shown number), in order."""
    return pg.evaluate("(t) => { const c = document.querySelector(`#list .tcard[data-group=\"${CSS.escape(t)}\"]`); const p = c && c.nextElementSibling && c.nextElementSibling.classList.contains('tpanel') ? c.nextElementSibling : null; return p ? [...p.querySelectorAll('.tp')].map((r) => ({ name: r.querySelector('span').textContent, value: r.querySelector('b')?.textContent || '' })) : []; }", team)


def dash_open(pg, team):
    """Open (or close) a team card's player panel."""
    pg.click(f'#list .tmore[data-toggle="{team}"]')


def sort_by(pg, key):
    """Pick a Sort by option from the sort menu (shared by both pages, lib/view.js)."""
    pg.click("#sortbtn")
    pg.click(f'.menu [data-sort="{key}"], .sheet [data-sort="{key}"]')
    pg.wait_for_function("(k) => document.querySelector('#sortbtn')?.dataset.sortCurrent === k", arg=key)


def view_pick(pg, group=None, sort=None, done=True):
    """Phones: the checklist's Group by is in the Filters sheet; the Breakdown's Group by and Sort by are in its View sheet."""
    if pg.is_visible("#fbtn"):
        if not pg.is_visible("#filters"):
            pg.click("#fbtn")
        pg.click(f'#filters [data-group="{group}"]')
        if done:
            pg.click("#filters [data-fdone]")
        return
    if pg.get_attribute("#viewsheet", "aria-expanded") != "true":
        pg.click("#viewsheet")
    pg.click(f'.sheet [data-group="{group}"]' if group else f'.sheet [data-sort="{sort}"]')
    if done:
        pg.click(".sheet [data-done]")


def expand_all(pg):
    """Expand all / Collapse all: the summary link, or on phones the View sheet's action."""
    if pg.is_visible("#allgroups"):
        pg.click("#allgroups")
    else:
        pg.click("#viewsheet")
        pg.click('.sheet [data-act="all"]')


def sort_options(pg):
    pg.click("#sortbtn")
    pg.wait_for_selector(".menu [data-sort], .sheet [data-sort]")
    out = pg.evaluate("() => [...document.querySelectorAll('.menu [data-sort], .sheet [data-sort]')].map((b) => b.innerText.trim())")
    pg.keyboard.press("Escape")
    return out


def test_dashboard(browser):
    if not DASH.exists():
        return
    pg = dash_page(browser)
    check("breakdown: set name from sets.json; the header's Breakdown tab is selected",
          pg.inner_text("#setbtn").strip().upper() == "PRIZM BLACK" and pg.get_attribute("#tab-breakdown", "aria-selected") == "true")
    check("dashboard: no filters; search, Group by (Team, Player) and Sort by, like the checklist",
          pg.is_hidden("#fbtn") and pg.is_hidden("#filters") and pg.is_hidden("#rail") and pg.is_hidden("#download") and pg.is_visible("#q") and pg.is_visible("#sortbtn")
          and pg.evaluate("() => [...document.querySelectorAll('#groupby button')].map((b) => b.textContent)") == ["Team", "Player"]
          and pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true")
    check("dashboard: Sort by offers A–Z and the stats the set has (no memorabilia or case hits here); without weights it sorts by Cards",
          sort_options(pg) == ["A–Z", "Cards", "Autos", "Live 1/1s"] and pg.get_attribute("#sortbtn", "data-sort-current") == "cards")
    check("dashboard: by default teams are ranked by cards (shared cards count half; ties by numbered copies, then name)",
          [r["name"] for r in dash_rows(pg)] == ["Gotham FC", "Kansas City Current", "Angel City FC", "Washington Spirit", "Houston Dash", "Portland Thorns FC"])
    sort_by(pg, "autos")
    rows = dash_rows(pg)
    check("dashboard: Sort by Autos reorders (ties broken by numbered copies, then name)",
          [r["name"] for r in rows] == ["Kansas City Current", "Angel City FC", "Washington Spirit", "Gotham FC", "Houston Dash", "Portland Thorns FC"])
    check("dashboard: each team shows its rank and the ranked number, closed", rows[0]["rank"] == "1" and rows[0]["value"] == "1" and not any(r["open"] for r in rows))
    check("dashboard: each team card has its color as a rule along the top", "#D5F1F1" in (pg.get_attribute('.tcard[data-group="Kansas City Current"] .trule', "style") or "").upper())
    check("dashboard: team cards have no share bar (decided Dec 18)", pg.query_selector("#list .tcard .tbar") is None)
    pg.click('#groupby [data-group="player"]') if pg.is_visible('#groupby') else view_pick(pg, group="player")
    check("dashboard: the player list has no share bar either (owner, Dec 18)", pg.query_selector("#list .prow2") is not None and pg.query_selector("#list .tbar") is None)
    pg.click('#groupby [data-group="team"]') if pg.is_visible('#groupby') else view_pick(pg, group="team")
    check("dashboard: each card lists its top players and a stats footer",
          pg.evaluate("() => [...document.querySelectorAll('.tcard[data-group=\"Kansas City Current\"] .ttop .tp > span:first-child')].map((x) => x.textContent)") == ["Temwa Chawinga", "Croix Bethune"]
          and "1/1s live" in pg.inner_text('.tcard[data-group="Kansas City Current"] .tfoot'))
    check("dashboard: no stats buttons", pg.query_selector(".gstats") is None)
    dash_open(pg, "Kansas City Current")
    kc = dash_players(pg, "Kansas City Current")
    check("dashboard: a team's players button opens a full-width panel of its players, ranked the same way", [p["name"] for p in kc] == ["Temwa Chawinga", "Croix Bethune"])
    check("dashboard: the rest of the list fades while a team is open", pg.evaluate("() => document.querySelector('#list').classList.contains('tfocus')"))
    dash_open(pg, "Gotham FC")
    check("dashboard: one team open at a time", dash_players(pg, "Kansas City Current") == [] and len(dash_players(pg, "Gotham FC")) == 3)
    pg.click("#count")
    a, z = (pg.query_selector(f".tcard >> nth={i}").bounding_box() for i in (0, 1)); pg.mouse.click((a["x"] + a["width"] + z["x"]) / 2, a["y"] + 20)
    check("dashboard: a click between the cards closes it", pg.query_selector(".tpanel") is None and not pg.evaluate("() => document.querySelector('#list').classList.contains('tfocus')"))
    dash_open(pg, "Kansas City Current")
    pg.keyboard.press("Escape")
    check("dashboard: Escape closes it too", pg.query_selector(".tpanel") is None)
    check("dashboard: no Expand all for team cards", pg.is_hidden("#allgroups"))

    pg.fill("#q", "rodman")
    check("dashboard: typing a player's name shows her team, open, with only her",
          [r["name"] for r in dash_rows(pg)] == ["Washington Spirit"] and [p["name"] for p in dash_players(pg, "Washington Spirit")] == ["Trinity Rodman"])
    pg.fill("#q", "gotham")
    check("dashboard: typing a team's name shows the team as it is", [r["name"] for r in dash_rows(pg)] == ["Gotham FC"] and not dash_rows(pg)[0]["open"])
    pg.fill("#q", "zzz")
    check("dashboard: no match shows 0 in the count and Clear all in the list, like the checklist",
          pg.inner_text("#count").startswith("0 of 6 teams") and "Clear filters" in pg.inner_text("#list"))
    pg.fill("#q", "esth")
    check("dashboard: typing offers players to pin", pg.query_selector('#suggest [data-pin="Esther Gonzalez"]') is not None)
    pg.click('#suggest [data-pin="Esther Gonzalez"]')
    check("dashboard: a pinned player shows as a chip and clears the search", pg.query_selector('#chips [data-player="Esther Gonzalez"]') is not None and pg.input_value("#q") == "")
    check("dashboard: pinned: only her team, open, with only her",
          [r["name"] for r in dash_rows(pg)] == ["Gotham FC"] and [p["name"] for p in dash_players(pg, "Gotham FC")] == ["Esther Gonzalez"])
    pg.fill("#q", "temwa")
    pg.press("#q", "ArrowDown")
    pg.press("#q", "Enter")
    check("dashboard: pin a second player from the keyboard; both teams show",
          [r["name"] for r in dash_rows(pg)] == ["Kansas City Current", "Gotham FC"] and [p["name"] for p in dash_players(pg, "Kansas City Current")] == ["Temwa Chawinga"])
    pg.click("#clear")
    check("dashboard: Clear all brings every team back", len(dash_rows(pg)) == 6 and pg.is_hidden("#activebar"))
    pg.close()

    pg = dash_page(browser, w=1280, demo=fotl_demo())
    check("products: one pill per product, All products chosen",
          pg.evaluate("() => [...document.querySelectorAll('#prodrow [data-prodpick]')].map((x) => [x.textContent, x.getAttribute('aria-pressed')])")
          == [["All products", "true"], ["Hobby", "false"], ["Hobby FOTL", "false"]])
    pg.click('#prodrow [data-prodpick="2"]')
    names = sorted(r["name"] for r in dash_rows(pg))
    check(f"products: picking Hobby FOTL shows that product's breakdown ({names})",
          pg.get_attribute('#prodrow [data-prodpick="2"]', "aria-pressed") == "true" and names == ["Angel City FC", "Kansas City Current", "Washington Spirit"])
    # What carries across the tabs, with no page load: the product, the search and the pinned players. Team doesn't.
    pg.fill("#q", "temwa"); pg.press("#q", "ArrowDown"); pg.press("#q", "Enter"); pg.evaluate("() => { window.__same = 1; }")
    pg.click("#tab-checklist")
    check("tabs: the product and the pinned player carry to the Checklist", pg.is_visible('#chips [data-player="Temwa Chawinga"]') and pg.get_attribute('#prodrow [data-prodpick="2"]', "aria-pressed") == "true" and pg.is_visible("#prodrow") and pg.query_selector('#rail [data-f="product"]') is None)
    pg.click("#tab-ones"); live, all_ = (int(x) for x in re.match(r"(\d+) of (\d+) live", pg.inner_text("#count")).groups())
    check(f"tabs: 1/1s are counted live, there and in the headings ({live} of {all_})", 0 < live <= all_ and all(x.endswith(" live") for x in pg.evaluate("() => [...document.querySelectorAll('#list .gcount')].map((x) => x.textContent)")))
    check("tabs: one product at a time, and the 1/1s tab has the same choice", (pg.click("#tab-ones"), pg.click('#prodrow [data-prodpick="1"]'))[1] is None and pg.evaluate("() => [...document.querySelectorAll('#prodrow [aria-pressed=\"true\"]')].map((b) => b.dataset.prodpick)") == ["1"])
    pg.click('#prodrow [data-prodpick="2"]')
    pg.click("#tab-ones"); pg.click("#tab-breakdown")
    check("tabs: and back, on the same page", pg.evaluate("() => window.__same") == 1 and [r["name"] for r in dash_rows(pg)] == ["Kansas City Current"] and pg.get_attribute('#prodrow [data-prodpick="2"]', "aria-pressed") == "true")
    pg.click("#clear"); check("tabs: Clear all on the Breakdown leaves the product", len(dash_rows(pg)) == 3)
    pg.click('#prodrow [data-prodpick=""]'); pg.click("#tab-checklist"); team_filter = pg.query_selector('#rail [data-f="team"][data-v="Gotham FC"]'); team_filter.click(); pg.click("#tab-breakdown")
    check("tabs: a team filter stays on the Checklist; the Breakdown compares every team", len(dash_rows(pg)) == 6)
    pg.click("#tab-checklist"); check("tabs: the filter is still there", pg.get_attribute('#rail [data-f="team"][data-v="Gotham FC"]', "aria-checked") == "true")
    check("tabs: the tab is remembered", (pg.click("#tab-breakdown"), pg.evaluate("() => JSON.parse(localStorage.getItem('cl:tab'))"))[1] == "breakdown")
    pg.close()

    pg = dash_page(browser, w=390)
    dash_open(pg, "Gotham FC")
    check("dashboard: team cards and the player panel fit on a phone",
          pg.evaluate("() => [...document.querySelectorAll('.group, .tpanel')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
    pg.screenshot(path=str(TMP / "dashboard_390.png"), full_page=True)
    pg.close()


# Player weights and subset multipliers for the value tests (a card's points: (Weight + 1) × Multiplier per player).
WEIGHTS = {"Rose Lavelle": 5, "Esther Gonzalez": 2, "Trinity Rodman": 10, "Temwa Chawinga": 3, "Gisele Thompson": 4,
           "Sophia Wilson": 7, "Kiki Van Zanten": 2, "Jaedyn Shaw": 5, "Croix Bethune": 4}


def valued_demo():
    d = copy.deepcopy(DEMO)
    d["Players"]["Weight"] = [WEIGHTS[n] for n in d["Players"]["Player_Name"]]
    d["Subsets"]["Multiplier"] = [3 if a else 1 for a in d["Subsets"]["Autograph"]]
    d["Products"]["Box_Price"] = [None] * len(d["Products"]["id"])  # readable Box_Price = the owner
    return d


def test_accessibility(browser):
    """Usability and accessibility review fixes (Dec 18)."""
    pg = demo_page(browser, "checklist", by="subset", w=1280)
    check("a11y: one main landmark holds the list, and the set name is the page's h1",
          pg.evaluate("() => document.querySelectorAll('main').length === 1 && !!document.querySelector('main #list') && document.querySelector('h1')?.textContent.includes('Prizm Black') && document.querySelectorAll('header').length === 1"))
    check("a11y: the header's tabs are the in-page views", pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab')].every((t) => t.matches('[role=tablist] [role=tab]'))"))
    pg.click('.ghead:has-text("Base")')
    pg.focus('button[data-card="1"]'); pg.keyboard.press("Enter"); pg.wait_for_timeout(100)
    check("a11y: a card opened from the keyboard moves focus into its parallels, which the card points to",
          pg.evaluate("() => document.activeElement.classList.contains('cpanel') && document.querySelector('button[data-card=\"1\"]').getAttribute('aria-controls') === document.activeElement.id"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    check("a11y: Escape returns focus to the card", pg.evaluate("() => document.activeElement.dataset.card") == "1")
    pg.close()
    for tab in ("checklist", "ones"):
        for w in (1280, 390):
            pg = demo_page(browser, tab, by="subset", w=w, h=600)
            hidden = pg.evaluate("() => getComputedStyle(document.querySelector('#skip')).clipPath !== 'none'")
            pg.keyboard.press("Tab"); shown = pg.evaluate("() => { const s = document.querySelector('#skip'), r = s.getBoundingClientRect(); return document.activeElement === s && getComputedStyle(s).clipPath === 'none' && r.top >= 0 && document.elementFromPoint(r.left + 20, r.top + 10) === s; }")
            pg.keyboard.press("Enter"); at = pg.evaluate("() => { const e = document.activeElement, r = e.getBoundingClientRect(); return [e === document.querySelector('#list .ghead'), r.top >= document.querySelector('#toolbar').getBoundingClientRect().bottom && r.bottom <= innerHeight, getComputedStyle(e).outlineStyle !== 'none']; }")
            pg.keyboard.press("Enter")
            check(f"a11y: Skip to cards is the first Tab stop on {tab} at {w}px, and lands on the first section, in view and outlined ({at})", hidden and shown and all(at) and pg.get_attribute("#list .ghead", "aria-expanded") == "true")
            pg.close()
    pg = demo_page(browser, "checklist", by="subset", w=1280); pg.fill("#q", "zzz"); pg.focus("#skip"); pg.keyboard.press("Enter")
    check("a11y: with 0 cards it lands on Clear filters", pg.evaluate("() => document.activeElement.hasAttribute('data-clear-filters')"))
    pg.keyboard.press("Enter"); pg.click("#tab-breakdown"); check("a11y: the Breakdown, which has no filters before its list, has no Skip to cards", pg.is_hidden("#skip")); pg.close()

    d = copy.deepcopy(DEMO); x = d["PrintRunExceptions"]
    for k, v in (("id", 5), ("Card_Key", 1), ("Parallel_Key", 7), ("Print_Run", None), ("Not_Available", True), ("Label", "No Prizms Gold")): x[k].append(v)
    pg = demo_page(browser, "checklist", by="subset", w=1280, demo=d)
    pg.click('.ghead:has-text("Base")'); pg.click('button[data-card="1"]')
    line = pg.evaluate("() => { const r = [...document.querySelectorAll('#list .cpanel .cpar')].find((e) => e.textContent.includes('Prizms Gold') && !e.textContent.includes('Vinyl') && !e.textContent.includes('Black')); return r && [r.querySelector('s')?.getAttribute('aria-hidden'), r.querySelector('.vh')?.textContent]; }")
    check(f"a11y: a parallel the card lacks reads as none, not its struck run ({line})", line == ["true", "none"])
    pg.close()

    pg = demo_page(browser, "ones", by="subset", w=1280)
    pg.click('.ghead:has-text("Base")')
    check("a11y: Live status text is the muted grey (4.5:1 or better)",
          pg.evaluate("() => getComputedStyle(document.querySelector('#list .stat.live')).color") == "rgb(94, 90, 82)")
    pg.close()

    pg = demo_page(browser, "checklist", by="subset", w=390, h=800)
    pg.click("#fbtn")
    check("a11y: opening Filters moves focus into the sheet", pg.evaluate("() => !!document.activeElement.closest('#filters')"))
    inside = []
    for _ in range(25):
        pg.keyboard.press("Tab"); inside.append(pg.evaluate("() => !!document.activeElement.closest('#filters')"))
    check("a11y: Tab stays inside the Filters sheet", all(inside))
    pg.keyboard.press("Escape")
    check("a11y: Escape closes Filters and returns focus to the button", pg.is_hidden("#filters") and pg.evaluate("() => document.activeElement.id") == "fbtn")
    pg.click("#custbtn")
    check("a11y: the Customize close button is named what it shows (Done on phones)", pg.evaluate("() => { const b = document.querySelector('#ctclose'); return !b.hasAttribute('aria-label') && b.innerText.trim() === 'Done'; }"))
    pg.keyboard.press("Escape")
    pg.click('.ghead:has-text("Base")'); pg.click('button[data-card="1"]')
    small = pg.evaluate("() => [...document.querySelectorAll('#list button.cpar')].filter((b) => b.getBoundingClientRect().height < 44).length")
    check(f"a11y: 1/1 lines in an opened card are 44px tall on phones ({small} short)", small == 0)
    pg.close()

    pg = dash_page(browser, w=1280)
    check("a11y: team names are level-2 headings under the page's h1", pg.query_selector("#list .tcard .thead h2") is not None)
    dash_open(pg, "Gotham FC")
    fade = pg.evaluate("() => { const c = document.querySelector('#list .tcard:not(.open)'); const s = getComputedStyle(c); return [+s.opacity, s.color]; }")
    check(f"a11y: faded teams stay legible (grey, mostly opaque) ({fade})", fade[0] >= 0.8 and fade[1] == "rgb(94, 90, 82)")
    pg.close()


def test_player_table(browser):
    """Breakdown grouped by player: a sortable table (design B, Dec 18)."""
    d = copy.deepcopy(DEMO); S = d["Subsets"]; n = len(S["id"])
    S["Autograph"] = [False, True, False][:n] + [False] * (n - 3)
    S["Memorabilia"] = [False, True, False][:n] + [False] * (n - 3)
    S["SSP"] = [False, False, True][:n] + [False] * (n - 3)
    d["Players"]["Rookie"] = [i == 0 for i in range(len(d["Players"]["id"]))]
    pg = dash_page(browser, demo=d, w=1280, storage={"cl:view": {"groupBy": "player", "sortBy": "cards"}})
    heads = pg.evaluate("() => [...document.querySelectorAll('#list .ptable thead th')].map((t) => (t.querySelector('[aria-label]')?.getAttribute('aria-label') || t.textContent).trim())")
    check(f"player table: columns rank, player, team, value, cards and the four card types ({heads})",
          heads[1:3] == ["Player", "Team"] and heads[5:] == ["Autographs", "Memorabilia", "Case hits", "Live 1/1s"])
    pg.fill("#q", "Croix")
    kept = pg.evaluate("() => [...document.querySelectorAll('#list thead th.c-k')].length")
    check(f"player table: searching keeps every column the set has ({kept})", kept == 4)
    pg.fill("#q", "")
    check("player table: rows are table rows with a row header, and no share bar or Sort by menu",
          pg.query_selector("#list tbody tr.prow2 th[scope=row] .pn") is not None and pg.query_selector("#list .tbar") is None)
    gx = lambda: pg.evaluate("() => Math.round(document.querySelector('#groupby').getBoundingClientRect().left)")
    at_player = gx(); pg.click('#groupby [data-group="team"]'); at_team = gx(); pg.click('#groupby [data-group="player"]')
    check(f"player table: Sort by stays, so Group by sits in the same place in both views ({at_player}, {at_team})",
          pg.is_visible("#sortbtn") and at_player == at_team)
    pg.click('#list [data-psort="mem"]')
    st = pg.evaluate("() => [document.querySelector('#list th[aria-sort]')?.className, document.querySelector('#list th[aria-sort]')?.getAttribute('aria-sort'), document.activeElement.dataset.psort]")
    check(f"player table: clicking a column head sorts by it, marks it and keeps focus there ({st})", st == ["c-k k-relic", "descending", "mem"]
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "mem" and pg.inner_text("#sortbtn").strip() == "Memorabilia")
    pg.click('#list [data-psort="name"]')
    names = [r["name"] for r in dash_rows(pg)]
    check("player table: Player sorts A–Z", names == sorted(names) and pg.get_attribute('#list th.c-name', "aria-sort") == "ascending")
    first = pg.evaluate("() => { const r = document.querySelector('#list tbody tr'); return [r.querySelector('.pn').textContent, !!r.querySelector('.rc'), r.querySelector('.k-relic').textContent]; }")
    rookie = d["Players"]["Player_Name"][0]
    check(f"player table: rookies carry RC; zero counts stay blank ({first})", pg.query_selector(f'#list tr[data-group="{rookie}"] .rc') is not None)
    pg.close()

    plain = copy.deepcopy(DEMO)
    pg = dash_page(browser, demo=plain, w=1280, storage={"cl:view": {"groupBy": "player", "sortBy": "hits"}})
    cols = pg.evaluate("() => [...document.querySelectorAll('#list thead th.c-k')].map((t) => t.className.split(' ')[1])")
    check(f"player table: a set with no memorabilia or case hits has no such columns or sorts ({cols})",
          cols == ["k-auto", "k-ones"] and pg.get_attribute("#sortbtn", "data-sort-current") != "hits")
    pg.close()

    pg = dash_page(browser, demo=d, w=390, storage={"cl:view": {"groupBy": "player", "sortBy": "cards"}})
    fit = pg.evaluate("() => [document.querySelector('#list .ptable').getBoundingClientRect().width <= document.querySelector('#list').clientWidth + 1, getComputedStyle(document.querySelector('#list td.c-team')).display, getComputedStyle(document.querySelector('#list .pt-m')).display]")
    check(f"player table: on a phone it fits, with the team under the name ({fit})", fit == [True, "none", "block"])
    pg.close()


def test_type_badges(browser):
    """Card-type badges under each player's name in an opened team (Dec 18): number first, then the icon; only kinds the player has."""
    d = copy.deepcopy(DEMO); S = d["Subsets"]; n = len(S["id"])
    S["Autograph"] = [False, True, False][:n] + [False] * (n - 3)
    S["Memorabilia"] = [False, True, False][:n] + [False] * (n - 3)
    S["SSP"] = [False, False, True][:n] + [False] * (n - 3)
    pg = dash_page(browser, demo=d)
    dash_open(pg, "Gotham FC")
    rows = pg.evaluate("""() => [...document.querySelectorAll('#list .tpanel .tp')].map((r) => ({
        name: r.querySelector('.pname').textContent, weight: getComputedStyle(r.querySelector('.pname')).fontWeight,
        badges: [...r.querySelectorAll('.tbadge')].map((b) => [b.className.replace('tbadge ', ''), b.firstElementChild.textContent, b.querySelector('.vh').textContent, b.title,
                 b.firstElementChild.compareDocumentPosition(b.querySelector('svg')) & 4 ? 'number first' : 'icon first']) }))""")
    esther = next(r for r in rows if r["name"] == "Esther Gonzalez")
    check(f"badges: an auto-relic counts as an autograph and a memorabilia card, with live 1/1s ({esther['badges']})",
          [b[0] for b in esther["badges"]] == ["k-auto", "k-relic", "k-ones"] and all(b[4] == "number first" for b in esther["badges"]))
    check("badges: each says what it counts, to screen readers and on hover",
          esther["badges"][0][2] == esther["badges"][0][3] == "1 autograph" and esther["badges"][2][2] == "1 live 1/1")
    check("badges: names are bold", all(int(r["weight"]) >= 700 for r in rows))
    check("badges: the panel's player list still reads name and number", dash_players(pg, "Gotham FC")[0]["name"] == "Esther Gonzalez")
    pg.close()

    pg = dash_page(browser, demo=d, w=390)
    dash_open(pg, "Gotham FC")
    pos = pg.evaluate("() => { const r = document.querySelector('#list .tpanel .tp'); const n = r.querySelector('.pname').getBoundingClientRect(), b = r.querySelector('.tbadges').getBoundingClientRect(); return [n.bottom <= b.top + 1, b.left - n.left]; }")
    check(f"badges: on a phone they sit under the name ({pos})", pos[0] and abs(pos[1]) < 1)
    pg.close()


def test_value(browser):
    if not DASH.exists():
        return
    # Without weights: no Value option, no Value row.
    pg = dash_page(browser)
    check("value: no player weights, no Value % in Sort by", "Value %" not in sort_options(pg))
    pg.close()

    pg = dash_page(browser, demo=valued_demo())
    check("value: with weights, Value % follows A–Z in Sort by and is the default",
          sort_options(pg) == ["A–Z", "Value %", "Cards", "Autos", "Live 1/1s"] and pg.get_attribute("#sortbtn", "data-sort-current") == "value")
    rows = dash_rows(pg)
    # Washington: Rodman base 11 + auto 33. KC: Temwa 4 + 12 (auto) + her half of Bethune/Temwa (4) + her part of the
    # Gotham/KC dual (4), Bethune 5. Gotham: Rose 6, Esther 3, Rose/Shaw 12, Esther's part of the dual 3.
    # Shown as shares of the set's 128 points (Washington 44 = 34.4%); the points themselves never show.
    check("value: teams ranked by share of value, a dual card credits each club its own player's points",
          [(r["name"], r["value"]) for r in rows] == [("Washington Spirit", "34.4%"), ("Kansas City Current", "22.7%"), ("Gotham FC", "18.8%"),
                                                      ("Angel City FC", "15.6%"), ("Portland Thorns FC", "6.3%"), ("Houston Dash", "2.3%")])
    check("value: sorted by Value %, the card shows the share alone; cards and autos are in its footer, no points",
          rows[0]["small"] == "" and "card" in pg.inner_text("#list .tcard .tfoot") and "auto" in pg.inner_text("#list .tcard .tfoot")
          and "pts" not in pg.inner_text("#list") and "points" not in pg.inner_text("#list"))
    dash_open(pg, "Kansas City Current")
    check("value: a team's players are ranked by their own value",
          dash_players(pg, "Kansas City Current") == [{"name": "Temwa Chawinga", "value": "18.8%"}, {"name": "Croix Bethune", "value": "3.9%"}])
    pg.keyboard.press("Escape")
    sort_by(pg, "cards")
    check("value: picking Cards sorts by card count and is saved",
          pg.inner_text("#sortbtn").strip() == "Cards" and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "cards")
    check("value: sorted by Cards, the number names its unit and its share sits beside it, no points",
          dash_rows(pg)[0]["small"].endswith("%") and pg.inner_text("#list .tcard .tfig b").endswith("cards") and "points" not in pg.inner_text("#list"))
    pg.close()

    pg = demo_page(browser, "checklist", by="team", demo=valued_demo())
    check("value: the checklist has no stats button and no Sort by (decided Dec 17)", pg.query_selector(".gstats") is None and pg.is_hidden("#sortbtn"))
    pg.close()


def break_edit(pg):
    """Enter edit mode (Edit break, or New break when the set has none), if it isn't on already."""
    if pg.query_selector("#beditor") is None:
        pg.click("#bedit, #bnew")


def break_type(pg, kind):
    """Edit mode's Type: 'team' or 'player'."""
    break_edit(pg)
    pg.click(f'[data-btype="{kind}"]')


def break_add(pg, text):
    """The box editor's "Add a box": type, then Enter adds the first match."""
    break_edit(pg)
    pg.fill("#badd", text)
    pg.press("#badd", "Enter")


def export_code(pg, link):
    """Click an Export link with the clipboard stubbed; returns the copied code."""
    pg.evaluate("() => { window.__clip = null; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t) => { window.__clip = t; return Promise.resolve(); } } }); }")
    pg.click(link); pg.wait_for_timeout(50)
    return pg.evaluate("() => window.__clip")


def import_code(pg, code):
    """Paste a code into the Customize drawer's Import box and import it."""
    if pg.get_attribute("#ctimpbtn", "aria-expanded") != "true": pg.click("#ctimpbtn")
    pg.fill("#ctboxin", code); pg.click("#ctboxgo")


def set_boxes(pg, pid, n):
    """Break editor: give a product n boxes (0 removes its line), adding the line from Add a box if needed."""
    break_edit(pg)
    sel = f'#breakbar .bline[data-prod="{pid}"]'
    if n == 0:
        if pg.query_selector(sel): pg.click(sel + " [data-rm]"); pg.click("[data-rmyes]")
        return
    if pg.query_selector(sel) is None:
        pg.focus("#badd"); pg.click(f'#baddlist li[data-add="{pid}"]')
    pg.fill(sel + " .bqty", str(n)); pg.press(sel + " .bqty", "Tab")


def set_other(pg, value):
    """Other costs: a flat amount, always in edit mode's cost form."""
    break_edit(pg)
    pg.fill("#price", value)


def test_break(browser):
    """The Break tab: a break price split over teams (or players) by their share of the set's value."""
    if not DASH.exists():
        return
    vals = lambda: [(r["name"], r["value"]) for r in dash_rows(pg)]
    pg = dash_page(browser, demo=valued_demo())
    check("break: the Checklist widget has no link to Break, though box prices are readable", pg.query_selector("#tab-go-break") is None and pg.query_selector("#breakbar") is None)
    pg.close()
    v = valued_demo(); del v["Products"]["Box_Price"]
    pv = dash_page(browser, brk=True, demo=v)
    pv.evaluate("() => document.querySelector('#gobreakdown').addEventListener('click', (e) => e.preventDefault())")
    check("break: an old link to the Breakdown gives them a button to it, and nothing of Break", pv.is_visible("#gobreakdown") and "/p/10" in pv.get_attribute("#gobreakdown", "href") and pv.is_hidden("#tab-break") and pv.is_hidden("#breakbar") and pv.is_hidden("#q") and pv.is_hidden(".tsep"))
    pv.click("#gobreakdown"); check("break: the button opens the Breakdown tab", pv.evaluate("() => JSON.parse(localStorage.getItem('cl:tab'))") == "breakdown")
    pv.close()
    pg = dash_page(browser, brk=True, demo=valued_demo())
    check("break: tab selected; the summary bar and Sort by show, with no Group by (the break's type decides) and no Product choice",
          pg.get_attribute("#tab-break", "aria-selected") == "true" and pg.is_visible("#bsummary") and pg.is_visible("#sortbtn")
          and pg.query_selector("#groupby, #prodrow") is None and pg.inner_text("#bnew") == "New break")
    check("break: without a price, teams show their share of the value; the summary just counts spots",
          vals()[0] == ("Washington Spirit", "34.4%") and pg.inner_text("#count").strip() == "6 spots" and pg.inner_text("#btotal") == "$0")
    set_other(pg, "1,000")
    rows = vals()
    check("break: a price turns each team's share into its cost, ranked by value",
          rows[:3] == [("Washington Spirit", "$344"), ("Kansas City Current", "$227"), ("Gotham FC", "$188")] and dash_rows(pg)[0]["small"] == "34.4%")
    check("break: team costs are whole dollars that add up exactly to the break price",
          all("." not in v for _, v in rows) and sum(int(v.replace("$", "").replace(",", "")) for _, v in rows) == 1000)
    check("break: the summary names the price", "$1,000 break" in pg.inner_text("#count") and pg.inner_text("#btotal2") == "$1,000")
    check("break: the price box keeps focus while typing", pg.evaluate("() => document.activeElement.id") == "price")
    pg.fill("#price", "$80")
    rows = vals()
    check(f"break: a small break still prices spots in whole dollars that add up ({rows})",
          all("." not in v for _, v in rows) and sum(int(v[1:]) for _, v in rows) == 80)
    dash_open(pg, "Kansas City Current")
    costs = [p["value"] for p in dash_players(pg, "Kansas City Current")]
    check(f"break: a team opens to its players' costs, in whole dollars ({costs})", len(costs) == 2 and all(c.startswith("$") and "." not in c for c in costs))
    pg.keyboard.press("Escape")
    break_type(pg, "player")
    rows = vals()
    check("break: a player break lists every player as a spot, ranked by value, with her cost",
          len(rows) == 9 and rows[0][0] == "Trinity Rodman" and rows[1][0] == "Temwa Chawinga" and sum(int(v[1:]) for _, v in rows) == 80
          and pg.inner_text("#count").startswith("9 spots"))
    check("break: a player's row names her again under Players", pg.inner_text("#list .prow2 td.pt").strip() == "Trinity Rodman")
    pg.fill("#q", "gotham")
    check("break: searching a team name shows its players", {n for n, _ in vals()} == {"Rose Lavelle", "Esther Gonzalez", "Jaedyn Shaw"})
    pg.fill("#q", "")
    pg.fill("#price", "abc")
    check("break: a price that isn't a number counts as none", vals()[0] == ("Trinity Rodman", "34.4%"))
    pg.close()
    pg = dash_page(browser, demo=valued_demo(), storage={"cl:view": {"groupBy": "team", "sortBy": "value"}})
    check("break: the Breakdown's values are shares", vals()[0] == ("Washington Spirit", "34.4%"))
    pg.close()

    # Boxes from the doc's Products: added from "Add a box", each with a box price (Box_Price prefilled) and a Quantity.
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, None], "Autos_Per_Box": [2, 3]}
    pg = dash_page(browser, brk=True, demo=d)
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    break_edit(pg)
    check("boxes: the editor starts with no lines; Add a box offers the products",
          pg.query_selector("#breakbar .bline[data-prod]") is None and (pg.focus("#badd") or True)
          and pg.evaluate("() => [...document.querySelectorAll('#baddlist li')].map((x) => x.textContent)") == ["Hobby", "Hobby FOTL"])
    check("boxes: Other costs and Fees are always there, with nothing to add or remove",
          pg.is_visible("#price") and pg.is_visible("#fee") and pg.query_selector(".bcost .brm") is None and pg.inner_text("#btotal2") == "$0")
    break_add(pg, "hob")
    check("boxes: Enter adds the first match with 1 box, its doc price, and moves to its Quantity",
          pg.input_value(line(1) + " .bprice") == "150" and pg.input_value(line(1) + " .bqty") == "1"
          and pg.evaluate("() => document.activeElement.classList.contains('bqty')")
          and pg.text_content(line(1) + " .btip") == "2 autos per box" and pg.is_hidden(line(1) + " .btip"))
    pg.keyboard.type("2")
    check("boxes: typing a quantity prices the break", pg.inner_text(line(1) + " .bsum") == "$300" and pg.inner_text("#btotal2") == "$300"
          and vals()[0] == ("Washington Spirit", "$104") and sum(int(v[1:]) for _, v in vals()) == 300 and "$300 break" in pg.inner_text("#count"))
    set_other(pg, "50")
    check("boxes: Other costs adds to the boxes", pg.inner_text("#btotal2") == "$350" and pg.inner_text("#bboxsum") == "$300" and pg.inner_text("#pricesum") == "$50.00")
    pg.fill("#fee", "10%")
    rows = [int(v[1:].replace(",", "")) for _, v in vals()]
    check(f"boxes: Fees is a percentage of the boxes and Other costs together, and the spots split the total ({sum(rows)})",
          pg.inner_text("#feesum") == "$35.00" and pg.inner_text("#btotal2") == "$385" and sum(rows) == 385)
    pg.fill("#fee", "250"); pg.click("#q")
    check("boxes: Fees stops at 100%", pg.input_value("#fee") == "100" and pg.inner_text("#btotal2") == "$700")
    pg.fill("#fee", ""); pg.click("#q")
    check("boxes: clearing Fees takes them off", pg.inner_text("#btotal2") == "$350" and pg.inner_text("#feesum") == "$0")
    break_add(pg, "fotl")
    check("boxes: a counted box with no price counts as $0", pg.inner_text(line(2) + " .bsum") == "$0.00" and pg.inner_text("#btotal2") == "$350")
    pg.fill(line(2) + " .bprice", "200")
    check("boxes: typing a box price adds the box", pg.inner_text(line(2) + " .bsum") == "$200" and pg.inner_text("#btotal2") == "$550"
          and pg.evaluate("() => document.activeElement.classList.contains('bprice')"))
    pg.fill(line(1) + " .bprice", "175")
    check("boxes: a doc's box price can be typed over", pg.inner_text("#btotal2") == "$600")
    pg.focus(line(1) + " .bqty"); pg.keyboard.press("ArrowDown")
    check("boxes: ArrowDown takes a box away", pg.input_value(line(1) + " .bqty") == "1" and pg.inner_text("#btotal2") == "$425")
    pg.click(line(2) + " [data-rm]")
    check("boxes: × asks first", "Remove Hobby FOTL?" in pg.inner_text(line(2)) and pg.inner_text("#btotal2") == "$425")
    pg.click(line(2) + " [data-rmyes]")
    check("boxes: Remove drops the line", pg.query_selector(line(2)) is None and pg.inner_text("#btotal2") == "$225")
    pg.click("#esave")
    check("boxes: Save leaves edit mode, summed up in the bar", pg.query_selector("#beditor") is None and pg.inner_text("#btotal") == "$225")
    pg.close()

    pg = dash_page(browser, brk=True, w=390, demo=d)
    break_add(pg, "hob"); set_other(pg, "2350")
    check("break: the editor and costs fit on a phone",
          pg.evaluate("() => [...document.querySelectorAll('#breakbar, #breakbar .bline > *, .group')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
    break_type(pg, "player")
    check("break: player rows fit on a phone", pg.evaluate("() => [...document.querySelectorAll('.group')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
    pg.screenshot(path=str(TMP / "break_390.png"), full_page=True)
    pg.close()


def boxes_demo():
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, None], "Autos_Per_Box": [2, 3]}
    return d


DOC = "pCMKPajFwTiuzyVLySNiMT"


def code_data(code):
    import base64
    return json.loads(base64.b64decode(code.split(":", 1)[1]).decode())


def test_saved_break(browser):
    """Breaks are saved per set in this browser, several per set, changed only in edit mode, with a share code."""
    if not DASH.exists():
        return
    import base64
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    stored = lambda pg, key="cl:breaks2": pg.evaluate("(k) => JSON.parse(localStorage.getItem(k) || 'null')", key)
    mine = lambda pg: (stored(pg) or {}).get("sets", {}).get(DOC, {})
    pg = dash_page(browser, brk=True, demo=boxes_demo())
    break_add(pg, "hobby"); pg.keyboard.type("2"); break_add(pg, "fotl")
    pg.fill(line(2) + " .bprice", "200"); set_other(pg, "50")
    m = mine(pg)
    check("saved break: an unfinished break is kept as a draft, not in the list",
          m.get("list") == [] and (m.get("draft") or {}).get("boxes") == {"hobby": {"qty": 2}, "hobby fotl": {"qty": 1, "price": 200}} and m["draft"].get("other") == 50)
    draft = stored(pg)
    pg.close()
    pg = dash_page(browser, brk=True, demo=boxes_demo(), storage={"cl:breaks2": draft})
    check("saved break: the draft comes back in edit mode on the next visit",
          pg.input_value(line(1) + " .bqty") == "2" and pg.input_value("#price") == "50" and pg.is_visible("#esave") and pg.query_selector("#bdelete") is None)
    check("saved break: without a name, the break is called by its boxes", pg.get_attribute("#bnamein", "placeholder") == "2 Hobby + 1 Hobby FOTL")
    pg.click("#esave")
    m = mine(pg); b = (m.get("list") or [{}])[0]
    check("saved break: Save keeps it under this doc, with the set's name, as a team break",
          m.get("draft") is None and len(m["list"]) == 1 and b["type"] == "team" and b["boxes"] == {"hobby": {"qty": 2}, "hobby fotl": {"qty": 1, "price": 200}} and b["other"] == 50 and m["name"] == "Prizm Black" and m["current"] == b["id"])
    saved = stored(pg)
    pg.close()

    pg = dash_page(browser, brk=True, demo=boxes_demo(), storage={"cl:breaks2": saved})
    check("saved break: on the next visit the Break tab opens with the break as it was saved, summed up in the bar",
          pg.get_attribute("#tab-break", "aria-selected") == "true" and pg.inner_text("#btotal") == "$550" and "Team break · 3 boxes" in pg.inner_text("#bsummary")
          and "2 × Hobby" in pg.inner_text("#bsummary") and "Other" in pg.inner_text("#bsummary") and "$550 break" in pg.inner_text("#count"))
    pg.click("#bedit")
    pg.fill(line(1) + " .bprice", "175")
    pg.fill(line(1) + " .bprice", "")
    pg.click("#q")
    check("saved break: clearing a typed box price goes back to the doc's",
          pg.input_value(line(1) + " .bprice") == "150" and "price" not in mine(pg)["draft"]["boxes"]["hobby"])
    pg.click("#ecancel")
    check("saved break: Cancel with nothing changed leaves at once", pg.query_selector("#beditor") is None and mine(pg)["draft"] is None)
    pg.click("#bedit"); set_other(pg, "150"); pg.click("#ecancel")
    check("saved break: Cancel asks before dropping changes", "Discard changes?" in pg.inner_text("#esel") and pg.query_selector("#beditor") is not None)
    pg.click("[data-ekeep]")
    check("saved break: Keep editing keeps them", pg.input_value("#price") == "150")
    pg.click("#ecancel"); pg.click("#ediscard")
    check("saved break: Discard goes back to the saved break", pg.inner_text("#btotal") == "$550" and mine(pg)["draft"] is None)

    # Several breaks per set: the break's name opens the list.
    pg.click("#bedit"); pg.fill("#fee", "8.25"); pg.click("#esave")
    check(f"saved break: Fees are saved and shown in the bar ({pg.inner_text('#bsummary')!r})",
          mine(pg)["list"][0]["fee"] == 8.25 and pg.inner_text("#btotal") == "$595" and "Fees 8.25% · $45.38" in pg.inner_text("#bsummary"))
    pg.click("#custbtn"); fee = code_data(export_code(pg, "#bkexport"))[0]["b"][0]; pg.keyboard.press("Escape")
    check("saved break: an export code carries Other costs and Fees", fee["o"] == 50 and fee["f"] == 8.25)
    pg.click("#bedit"); pg.fill("#fee", ""); pg.click("#esave")
    pg.click("#bmenu"); pg.click('[data-bact="copy"]')
    check("breaks: Duplicate opens a copy to edit", pg.input_value("#bnamein") == "2 Hobby + 1 Hobby FOTL copy")
    pg.fill("#bnamein", "By player"); pg.click('[data-btype="player"]'); set_boxes(pg, 2, 0); pg.click("#esave")
    check("breaks: the copy is saved beside the first and shown",
          len(mine(pg)["list"]) == 2 and pg.inner_text("#bmenu") == "By player" and pg.inner_text("#btotal") == "$350" and "Player break · 2 boxes" in pg.inner_text("#bsummary"))
    pg.click("#bmenu")
    check("breaks: the menu lists this set's breaks with their type and boxes",
          pg.evaluate("() => [...document.querySelectorAll('.breakmenu [data-bpick]')].map((x) => [x.querySelector('b').textContent, x.querySelector('small').textContent, x.getAttribute('aria-checked')])")
          == [["2 Hobby + 1 Hobby FOTL", "Team break · 3 boxes", "false"], ["By player", "Player break · 2 boxes", "true"]])
    pg.click(".breakmenu [data-bpick] >> nth=0")
    check("breaks: picking another shows it", pg.inner_text("#btotal") == "$550" and len(dash_rows(pg)) == 6)
    pg.click("#bmenu"); pg.click('[data-bact="new"]')
    check("breaks: New break starts empty", pg.query_selector("#breakbar .bline[data-prod]") is None and pg.input_value("#bnamein") == "")
    pg.click("#ecancel")
    pg.click("#bmenu"); pg.click(".breakmenu [data-bpick] >> nth=1"); pg.click("#bedit"); pg.click("#bdelete")
    check("breaks: Delete break asks first", "Delete break?" in pg.inner_text("#beditor") and len(mine(pg)["list"]) == 2)
    pg.click("[data-delyes]")
    check("breaks: Delete removes it and shows one that's left", len(mine(pg)["list"]) == 1 and pg.inner_text("#btotal") == "$550" and pg.query_selector("#beditor") is None)

    pg.click("#custbtn")
    sec = pg.inner_text("#bksec")
    check(f"saved break: the Customize drawer has a Break section after Watchlists, with this set's total and Export ({sec!r})",
          pg.evaluate("() => [...document.querySelectorAll('#ctpanel > .ctsection')].map((x) => x.id)") == ["wlsec", "bksec"]
          and pg.inner_text("#bktotal") == "$550" and pg.inner_text("#bkexport") == "Export" and pg.query_selector("#bksec textarea") is None)
    code = export_code(pg, "#bkexport") or "BK2:W10="
    check("saved break: Export copies a BK2 code for this set's current break alone and says so", code.startswith("BK2:") and [x["d"] for x in code_data(code)] == [DOC] and len(code_data(code)[0]["b"]) == 1
          and pg.inner_text("#toast") == "Export code copied to clipboard" and pg.query_selector("#ctboxin") is None)
    import_code(pg, code)
    check("saved break: an imported break joins the list and is shown", len(mine(pg)["list"]) == 2 and mine(pg)["current"] == mine(pg)["list"][1]["id"] and pg.inner_text("#btotal") == "$550" and pg.query_selector("#ctboxin") is None)
    old = "BK1:" + base64.b64encode(json.dumps([{"d": DOC, "n": "Prizm Black", "b": [["hobby", 1, None]], "o": 25}]).encode()).decode()
    import_code(pg, old)
    check("saved break: a code from before (BK1) still imports, as a team break", pg.inner_text("#btotal") == "$175" and len(mine(pg)["list"]) == 3 and mine(pg)["list"][2]["type"] == "team")
    import_code(pg, "BK2:abc")
    check("saved break: a broken code is refused", "Unrecognized code" in pg.inner_text("#toast") and len(mine(pg)["list"]) == 3)
    pg.click("#ctboxno")
    pg.evaluate("() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: () => Promise.reject(new Error('denied')) } })")
    pg.click("#bkexport"); pg.wait_for_timeout(50)
    check("saved break: where the browser won't copy, the code shows in the top box, selected",
          pg.input_value("#ctboxin").startswith("BK2:") and pg.evaluate("() => document.activeElement.id === 'ctboxin' && document.activeElement.selectionEnd > 10"))
    pg.close()

    # The one break per set saved by v13 and older.
    v13 = {"sets": {DOC: {"name": "Prizm Black", "boxes": {"hobby": {"qty": 3}}, "other": 50}}}
    pg = dash_page(browser, brk=True, demo=boxes_demo(), storage={"cl:breaks": v13})
    check("saved break: a break from v13 carries over as a team break", pg.inner_text("#btotal") == "$500" and "Team break · 3 boxes" in pg.inner_text("#bsummary"))
    pg.click("#bedit"); set_other(pg, "0"); pg.click("#esave")
    check("saved break: v13's own copy stays as it was", stored(pg, "cl:breaks") == v13 and pg.inner_text("#btotal") == "$450")
    gone = stored(pg)
    pg.click("#bedit"); pg.click("#bdelete"); pg.click("[data-delyes]")
    gone = stored(pg)
    pg.close()
    pg = dash_page(browser, brk=True, demo=boxes_demo(), storage={"cl:breaks": v13, "cl:breaks2": gone})
    check("saved break: once deleted, it doesn't come back from v13's copy", pg.inner_text("#btotal") == "$0" and pg.inner_text("#bnew") == "New break")
    pg.close()

    pg = dash_page(browser, brk=True, demo=boxes_demo(), doc="9Abbfx43q1qk", storage={"cl:breaks2": saved})
    check("saved break: each set keeps its own breaks; another set starts empty", pg.inner_text("#btotal") == "$0")
    pg.click("#custbtn")
    check("saved break: another set with no break of its own has nothing to export", pg.query_selector("#bkexport") is None and pg.inner_text("#bktotal") == "$0")
    pg.close()

    v = boxes_demo(); del v["Products"]["Box_Price"]
    pg = dash_page(browser, demo=v, storage={"cl:breaks2": saved})
    pg.click("#custbtn")
    check("saved break: no Break section for anyone who can't read box prices", pg.query_selector("#bksec") is None)
    pg.close()

    pg = demo_page(browser, "checklist", by="team", demo=boxes_demo(), storage={"cl:breaks2": saved})
    pg.click("#custbtn")
    check("saved break: the checklist's Customize drawer has no Break section; that's on Break",
          pg.query_selector("#bksec") is None and pg.query_selector("#wlsec") is not None)
    pg.close()


def test_runs(browser):
    """Running a break (owner, Dec 21): locked costs, selling, removing by spreading or keeping, notes, the record."""
    if not DASH.exists():
        return
    money = lambda pg: pg.evaluate("""() => { const o = { [document.querySelector('.rbig small').textContent]: document.querySelector('.rbig b').textContent, Sold: document.querySelector('.rsold h2 small').textContent };
      document.querySelectorAll('#rmoney dl div').forEach((d) => { o[d.querySelector('dt').textContent] = d.querySelector('dd').textContent; }); return o; }""")
    run = lambda pg: pg.evaluate("() => { const s = Object.values(JSON.parse(localStorage.getItem('cl:runs')).sets)[0]; return s.list.find((r) => r.id === s.current); }")
    runs = lambda pg: pg.evaluate("() => Object.values(JSON.parse(localStorage.getItem('cl:runs')).sets)[0].list")
    # {name: (its section in the side list or '' while it's for sale, its big number, its cost)}
    def spots(pg):
        r = run(pg); costs = {n: c for n, c in pg.evaluate("() => [...document.querySelectorAll('#list .tcard')].map((c) => [c.querySelector('h2').textContent, c.querySelector('.tfig > span:last-child').textContent.replace(/[^0-9]/g, '')])")}
        out = {n: ("", int(b), int(costs[n])) for n, b in pg.evaluate("() => [...document.querySelectorAll('#list .tcard')].map((c) => [c.querySelector('h2').textContent, c.querySelector('.tfig b').textContent.replace(/[$,]/g, '')])")}
        for n, st, b in pg.evaluate("""() => [...document.querySelectorAll('.rrow')].map((x) => [x.querySelector('span b').textContent, x.closest('ul').previousElementSibling.firstChild.textContent.trim(), x.querySelector('.rv').textContent.replace(/[$,]/g, '')])"""):
            out[n] = (st, int(b), None if st == "Sold" else int(b))
        return {x["name"]: out[x["name"]] for x in r["spots"] if x["name"] in out}
    row = lambda pg, n: pg.click(f'.rrow:has(b:text-is("{n}"))')
    def live(pg):   # what every spot still in the break costs, together
        r = {x["name"]: x for x in run(pg)["spots"]}
        return sum(r[n]["base"] if st == "Sold" else c for n, (st, _, c) in spots(pg).items() if st != "Removed")
    pick = lambda pg, n: pg.click(f'#list .tcard:has(h2:text-is("{n}")) .ck')
    pg = dash_page(browser, w=1280, demo=boxes_demo(), brk=True)
    check("runs: nothing to start without a break", pg.query_selector("#bstart") is None)
    set_boxes(pg, 1, 4); pg.fill("#fee", "10"); pg.fill("#bnamein", "Friday"); pg.click("#esave")
    before = {r["name"]: int(r["value"][1:]) for r in dash_rows(pg)}
    pg.click("#bstart")
    s = spots(pg)
    check(f"runs: Start break lists the spots at their costs, asking 20% more ({s})",
          {n: c for n, (_, _, c) in s.items()} == before and all(b == int(c * 1.2 + 0.5) for _, b, c in s.values()))
    check(f"runs: the bar shows what's collected and what's left of the break price, with no fees ({money(pg)})",
          money(pg) == {"Sold": "0 of 6", "Collected": "$0", "Left to collect": "$660", "Unsold, at asking": f"${sum(b for _, b, _ in s.values())}"} and pg.is_hidden("#esave"))
    names = list(s)
    a, b, c, d = names[:4]
    pick(pg, a)
    check("runs: selecting a spot fills in its asking price", pg.input_value("#rprice") == f"${s[a][1]}")
    top = "() => document.querySelector('.tgrid').getBoundingClientRect().top"
    y = pg.evaluate(top); pg.click("#rclear"); y0 = pg.evaluate(top); pick(pg, a); pg.click("#rrem"); y2 = pg.evaluate(top); pg.keyboard.press("Escape")
    check(f"runs: selecting or removing a spot doesn't move the page ({y0}, {y}, {y2})", y0 == y == y2)
    pg.fill("#rprice", "abc"); pg.focus("#rprice"); pg.keyboard.press("Enter")
    check("runs: a price that isn't one is refused", "Enter a price" in pg.inner_text("#toast") and run(pg)["spots"][0]["state"] == "open")
    pg.fill("#rprice", "200"); pg.keyboard.press("Enter")
    check("runs: Enter sells it at the typed price, and the search is ready for the next",
          spots(pg)[a][:2] == ("Sold", 200) and money(pg)["Collected"] == "$200" and money(pg)["Left to collect"] == "$460" and pg.evaluate("() => document.activeElement.id") == "q")
    check("runs: a sold spot leaves the cards for the Sold list", a not in pg.inner_text("#list") and pg.inner_text("#count") == "5 for sale")
    row(pg, a); pg.keyboard.type("Ship Monday")
    check("runs: Add note opens on the note, saved as it's typed", run(pg)["spots"][0]["note"] == "Ship Monday" and pg.input_value("#rnotein") == "Ship Monday" and pg.evaluate("() => document.activeElement.id") == "rnotein")
    pg.fill("#rsoldfor", "abc"); pg.click("#rdone")
    check("runs: a sold price that isn't one is refused", "Enter a price" in pg.inner_text("#toast") and pg.is_visible("#rsoldfor") and spots(pg)[a][1] == 200)
    pg.fill("#rsoldfor", "$180"); pg.keyboard.press("Enter")
    check("runs: a sold spot's price can be changed", spots(pg)[a][1] == 180 and money(pg)["Collected"] == "$180" and pg.query_selector(".redit") is None)
    check("runs: the note shows in the Sold list", pg.inner_text(".rsold .rnotet") == "Ship Monday")
    row(pg, a); pg.click("#rback")
    check("runs: a sale can be undone, and the note stays", spots(pg)[a][0] == "" and money(pg)["Collected"] == "$0" and run(pg)["spots"][0]["note"] == "Ship Monday")
    pick(pg, a)
    pg.fill("#rprice", "180"); pg.click("#rsell")
    pick(pg, b); pick(pg, c); pg.fill("#rprice", "101"); pg.click("#rsell")
    s = spots(pg)
    check(f"runs: several spots sell together, the price shared out between them ({s[b]}, {s[c]})", s[b][0] == s[c][0] == "Sold" and s[b][1] + s[c][1] == 101 and money(pg)["Collected"] == "$281")
    check("runs: the latest sale is on top", pg.inner_text(".rrow >> nth=2").startswith(a))

    # Removing: spread, keep, and back again.
    pick(pg, d); pg.click("#rrem")
    p = spots(pg)
    check("runs: choosing Spread it shows the new prices first, only on unsold spots", all(p[n][2] > s[n][2] for n in names[4:]) and all(p[n] == s[n] for n in (a, b, c)) and run(pg)["spots"][3]["state"] == "open")
    pg.click("#rremyes")
    check(f"runs: its cost moves to the unsold spots and the costs still add up ({spots(pg)})", spots(pg)[d][0] == "Removed" and live(pg) == 660 and money(pg)["Left to collect"] == "$379" and money(pg)["Sold"] == "3 of 5")
    pick(pg, names[4]); pg.click("#rrem"); pg.click("#rremyes")
    check("runs: a second spread carries the first along", live(pg) == 660)
    pick(pg, names[5]); pg.click("#rrem")
    check("runs: with nothing left to spread over, only Keep is offered", pg.query_selector('[data-how="spread"]') is None and pg.get_attribute('[data-how="kept"]', "aria-pressed") == "true")
    pg.click("#rclear")
    row(pg, d); pg.click("#rback")
    check("runs: putting the first one back undoes only its spread", live(pg) == 660 and spots(pg)[d] == s[d])
    row(pg, names[4]); pg.click("#rback")
    check("runs: with both back, every cost is as it started", {n: x[2] for n, x in spots(pg).items() if not x[0]} == {n: before[n] for n in names[3:]})
    pick(pg, d); pg.click("#rrem"); pg.click('[data-how="kept"]'); pg.click("#rremyes")
    k = spots(pg)
    check("runs: Keep it counts the spot as yours at cost and moves no other price", k[d][0] == "Yours" and k[d][1] == before[d] and money(pg)["Yours"] == f"${before[d]}" and money(pg)["Left to collect"] == f"${660 - 281 - before[d]}" and all(k[n] == s[n] for n in names if n != d))
    pg.fill("#q", "rodman")
    check("runs: search finds a player's spot", list(spots(pg)) == ["Washington Spirit"])
    pg.fill("#q", "")

    # Locked: editing the saved break doesn't change a run, and the same break runs again.
    held = spots(pg)
    pg.click("#bmenu"); pg.click("[data-bpick]")
    check("runs: the menu goes back to the saved break", pg.is_visible("#bstart") and pg.is_hidden("#rside") and pg.evaluate("() => getComputedStyle(document.querySelector('#rcols')).display") == "block")
    set_boxes(pg, 1, 9); pg.click("#esave")
    pg.click("#bstart")
    check("runs: a break can be run more than once", len(runs(pg)) == 2 and money(pg)["Collected"] == "$0")
    pg.click("#bmenu")
    items = pg.evaluate("() => [...document.querySelectorAll('.breakmenu [data-rrun] small')].map((x) => x.textContent)")
    check(f"runs: runs are listed under their break, newest first ({items})", items == ["Running · 0 of 6 sold", "Running · 3 of 5 sold"])
    pg.click(".breakmenu [data-rrun] >> nth=1")
    check("runs: editing the saved break leaves its runs as they were", spots(pg) == held)

    # Finish, and the record.
    pg.click("#rfinish")
    check("runs: Finish asks when spots are unsold", "Finish with 2 spots unsold?" in pg.inner_text("#bsummary") and pg.query_selector(".rdoc") is None)
    pg.click("#rfinishyes")
    rec = pg.evaluate("() => Object.fromEntries([...document.querySelector('.rdoc table').rows].map((r) => [r.cells[0].textContent, r.cells[1].textContent]))")
    check(f"runs: the record gives the cash, and the result with kept spots ({rec})",
          rec["Collected"] == "$281" and rec["Break price"] == "−$660" and rec["Cash"] == "−$379" and rec["With kept spots"] == f"−${379 - before[d]}" and "Fees" not in pg.inner_text(".rdoc"))
    check("runs: it lists every spot with its note", len(pg.query_selector_all(".rspots tbody tr")) == 6 and "Ship Monday" in pg.inner_text(".rspots") and pg.is_hidden("#toolbar") and pg.is_hidden("#rside"))
    pg.emulate_media(media="print")
    check("runs: only the record prints", pg.is_visible(".rdoc") and pg.is_hidden("#band") and pg.is_hidden("#breakbar"))
    pg.emulate_media(media="screen")
    code = export_code(pg, "#rexport") or ""
    check("runs: Export copies an RN1 code", code.startswith("RN1:") and code_data(code)["r"]["name"] == "Friday")
    pg.click("#rreopen")
    check("runs: Reopen goes back to selling", spots(pg) == held and pg.is_visible("#rmoney"))
    keep = pg.evaluate("() => JSON.parse(localStorage.getItem('cl:runs'))")
    pg.click("#rdel"); check("runs: Delete asks first", "Delete this run?" in pg.inner_text("#bsummary") and len(runs(pg)) == 2)
    pg.click("#rdelyes"); check("runs: Delete removes it and shows the saved break", len(runs(pg)) == 1 and pg.is_visible("#bstart"))
    pg.close()

    pg = dash_page(browser, w=1280, demo=boxes_demo(), brk=True)
    pg.click("#custbtn"); import_code(pg, code)
    check("runs: an imported run comes back finished, in a browser without its break", pg.is_visible(".rdoc") and "Friday" in pg.inner_text("#bmenu"))
    import_code(pg, "RN1:abc")
    check("runs: a broken code is refused", "Unrecognized code" in pg.inner_text("#toast") and len(runs(pg)) == 1)
    pg.close()

    pg = dash_page(browser, brk=True, w=390, demo=boxes_demo(), storage={"cl:runs": keep})
    check("runs: a run is still there on the next visit", spots(pg) == held)
    pick(pg, names[4])
    at = lambda q: pg.evaluate("(q) => document.querySelector(q).getBoundingClientRect().top", q)
    check("runs: on a phone the money comes first and the Sold list last", pg.evaluate("() => document.documentElement.scrollWidth") == 390 and at("#rmoney") < at("#toolbar") < at("#list") < at("#rsold"))
    pg.close()

    pg = dash_page(browser, w=1280, demo=boxes_demo(), brk=True)
    set_boxes(pg, 1, 2); break_type(pg, "player"); pg.click("#esave"); pg.click("#bstart")
    pg.click("#list .ck >> nth=0"); pg.fill("#rprice", "0"); pg.click("#rsell")
    check("runs: a player break runs as a table, and a spot can go for $0", money(pg)["Sold"] == "1 of 9" and len(pg.query_selector_all(".rtable tbody tr")) == 8 and pg.inner_text(".rrow .rv") == "$0")
    pg.close()


def test_spots(browser):
    """Custom spots (owner, Dec 21): made and undone in edit mode, lists of players, kept when the type changes."""
    if not DASH.exists():
        return
    costs = lambda pg: {r["name"]: int(r["value"].replace("$", "").replace(",", "")) for r in dash_rows(pg)}
    names = lambda pg: [r["name"] for r in dash_rows(pg)]
    bar = lambda pg: " ".join(pg.inner_text("#esel").split())
    spots = lambda pg: {x["name"]: x["players"] for x in pg.evaluate("() => { const s = Object.values(JSON.parse(localStorage.getItem('cl:breaks2')).sets)[0]; return (s.draft || s.list.find((b) => b.id === s.current)).spots; }")}
    pg = dash_page(browser, w=1280, h=480, demo=boxes_demo(), brk=True)
    check("spots: outside edit mode nothing is selectable", pg.query_selector("#list .ck") is None and pg.is_hidden("#esave"))
    set_boxes(pg, 1, 4)
    start = names(pg); before = costs(pg)
    check("spots: in edit mode every card has a checkbox; the bar counts the spots", len(pg.query_selector_all("#list .tcard .ck")) == 6 and bar(pg) == "6 spots $600")
    pg.evaluate("() => window.scrollTo(0, 9999)"); pg.wait_for_timeout(100)
    check("spots: the controls stay at the top when the break's details scroll away",
          pg.evaluate("() => { const t = document.querySelector('#toolbar').getBoundingClientRect(); return t.top === 0 && document.querySelector('#beditor').getBoundingClientRect().bottom < t.bottom; }"))

    rgb = lambda n: [int(x) for x in re.findall(r"\d+", pg.evaluate("(n) => getComputedStyle(document.querySelector(`.tcard[data-group='${n}'] .trule`)).backgroundColor", n))[:3]]
    spirit = rgb("Washington Spirit")

    # One player on her own.
    dash_open(pg, "Washington Spirit"); pg.click('[data-selplayer="Trinity Rodman"]')
    check(f"spots: a selected player is named in the bar, with her spot and cost ({bar(pg)})", bar(pg).startswith("Trinity Rodman Washington Spirit · $") and pg.is_visible("#eadd"))
    pg.click("#eadd")
    check("spots: Custom spot asks for a name, starting from hers", pg.input_value("#ename") == "Trinity Rodman" and pg.evaluate("() => document.activeElement.id") == "ename")
    pg.fill("#ename", "gotham fc"); pg.keyboard.press("Enter")
    check("spots: a team's name is refused", "already in use" in pg.inner_text("#toast") and pg.is_visible("#ename") and spots(pg) == {})
    pg.fill("#ename", "Rodman"); pg.keyboard.press("Enter")
    after = costs(pg)
    check(f"spots: she leaves her team for the new spot, and costs still add up ({after})",
          spots(pg) == {"Rodman": ["Trinity Rodman"]} and "Rodman" in after and sum(after.values()) == 600 and after.get("Washington Spirit", 0) < before["Washington Spirit"])
    check("spots: a spot of one team's players has the team's color", rgb("Rodman") == spirit)
    parts = [rgb("Gotham FC"), rgb("Angel City FC")]
    check("spots: custom spots are tagged", pg.inner_text('.tcard[data-group="Rodman"] .ctag') == "Custom")

    # Two whole teams; cards hold their places until Save.
    pg.click('.tcard[data-group="Gotham FC"] h2'); pg.click('[data-selspot="Angel City FC"]')
    check(f"spots: clicking a card selects it too ({bar(pg)})", bar(pg).startswith("Gotham FC, Angel City FC 2 spots · $"))
    pg.click("#eadd")
    check("spots: a spot of teams starts from the teams' names", pg.input_value("#ename") == "Gotham + Angel City")
    held = names(pg)
    pg.fill("#ename", "Coasts"); pg.click("#ecreate")
    at = min(held.index("Gotham FC"), held.index("Angel City FC"))
    want = [n for n in held if n not in ("Gotham FC", "Angel City FC")]; want.insert(at, "Coasts")
    check(f"spots: the new spot takes the first one's place and the rest stay put ({names(pg)})", names(pg) == want)
    mix = rgb("Coasts")
    check(f"spots: a spot from two teams has a color between theirs ({parts} → {mix})", mix not in parts and all(min(a, b) - 25 <= m <= max(a, b) + 25 for a, b, m in zip(*parts, mix)))
    check("spots: it holds every player on both teams", set(spots(pg)["Coasts"]) >= {"Rose Lavelle", "Esther Gonzalez", "Jaedyn Shaw"} and "Trinity Rodman" not in spots(pg)["Coasts"])

    # The type changes, the custom spots don't.
    pg.click('[data-btype="player"]')
    c = costs(pg)
    check(f"spots: custom spots survive a change to a player break ({c})", {"Rodman", "Coasts"} <= set(c) and "Rose Lavelle" not in c and "Temwa Chawinga" in c and sum(c.values()) == 600)
    cell = lambda n: pg.inner_text(f'.ptable tr[data-group="{n}"] td.c-team').strip()
    check("spots: a player break has a Players column: a name, or how many",
          pg.inner_text(".ptable th.c-team").strip().lower() == "players" and cell("Temwa Chawinga") == "Temwa Chawinga" and cell("Rodman") == "Trinity Rodman" and cell("Coasts").endswith(" players"))
    pg.click('.ptable .pmore[data-toggle="Coasts"] >> visible=true')
    pg.click('[data-selplayer="Rose Lavelle"]')
    check(f"spots: a player in a custom spot can be removed from it ({bar(pg)})", "Rose Lavelle Coasts · $" in bar(pg) and pg.is_visible("#eremove"))
    pg.click("#eremove")
    check("spots: she goes back to her own spot, beside the one she left", "Rose Lavelle" not in spots(pg)["Coasts"] and names(pg).index("Rose Lavelle") == names(pg).index("Coasts") + 1)
    pg.click('[data-selspot="Rose Lavelle"]')
    check("spots: one player already has her own spot in a player break, so there's no Custom spot for her", pg.query_selector("#eadd") is None)
    pg.click("#eothers")
    rest = [n for n in names(pg) if n not in ("Rose Lavelle", "Rodman", "Coasts")]
    check(f"spots: Select the other N takes every other player's spot, not the custom ones ({bar(pg)})",
          pg.evaluate("() => [...document.querySelectorAll('#list [data-selspot]:checked')].map((x) => x.dataset.selspot)") == rest)
    if len(rest) > 2:
        pg.click("#enames")
        check("spots: with several selected, the count opens their names", len(pg.query_selector_all("#enamelist li")) == len(rest))
        pg.keyboard.press("Escape")
        check("spots: Escape closes the names", pg.query_selector("#enamelist") is None)
    pg.click("#eadd")
    check("spots: the rest is named Others", pg.input_value("#ename") == "Others")
    pg.keyboard.press("Enter")
    check("spots: one player plus others", set(names(pg)) == {"Rose Lavelle", "Rodman", "Coasts", "Others"} and sum(costs(pg).values()) == 600)

    # Delete sends everyone back; Rename; Save sorts again.
    pg.click('[data-selspot="Others"]'); pg.click("#edel")
    check("spots: Delete asks first", "Delete Others?" in bar(pg) and "Others" in spots(pg))
    pg.click("#edelyes")
    check("spots: Delete sends its players back to their own spots", "Others" not in spots(pg) and set(rest) <= set(names(pg)))
    pg.click('[data-btype="team"]')
    pg.click('[data-selspot="Coasts"]'); pg.click("#erename"); pg.fill("#ename", "Both coasts"); pg.keyboard.press("Enter")
    check("spots: a custom spot can be renamed", "Both coasts" in spots(pg) and "Both coasts" in names(pg))
    label = lambda n: pg.inner_text(f'.tcard[data-group="{n}"] h2').lower()
    check("spots: a team with players in custom spots is labeled as its others, and a whole team isn't",
          label("Gotham FC") == "gotham fc - others" and label("Kansas City Current") == "kansas city current")
    pg.click("#esave")
    c = costs(pg)
    check(f"spots: Save sorts by cost and leaves edit mode ({c})", list(c.values()) == sorted(c.values(), reverse=True) and pg.query_selector("#list .ck") is None and "Both coasts" in c)
    keep = pg.evaluate("() => JSON.parse(localStorage.getItem('cl:breaks2'))")
    pg.click("#custbtn")
    code = export_code(pg, "#bkexport")
    check("spots: an exported break carries its type and custom spots", code_data(code)[0]["b"][0]["t"] == "team" and {x[0] for x in code_data(code)[0]["b"][0]["s"]} == {"Rodman", "Both coasts"})
    pg.close()

    # Players, not teams: a player added to the set later goes to her own team.
    d = boxes_demo()
    pid = max(d["Players"]["id"]) + 1; d["Players"]["id"].append(pid)
    for k in d["Players"]:
        if k != "id": d["Players"][k].append("New Gotham" if k == "Player_Name" else 5 if k == "Weight" else None)
    cid = max(d["Cards"]["id"]) + 1
    src = d["Cards"]["Team"].index("Gotham FC")
    for k in d["Cards"]: d["Cards"][k].append({"id": cid, "Players": ["L", pid], "Card_Name": "New Gotham", "Card_Number": 99}.get(k, d["Cards"][k][src]))
    pg = dash_page(browser, brk=True, demo=d, storage={"cl:breaks2": keep})
    dash_open(pg, "Gotham FC")
    ps = [p["name"] for p in dash_players(pg, "Gotham FC")]
    check(f"spots: a player added later joins her own team, not the custom spot ({ps})", "New Gotham" in ps and "Esther Gonzalez" not in ps)
    pg.close()

    # Phones and labels.
    pg = dash_page(browser, brk=True, w=390, demo=boxes_demo(), storage={"cl:breaks2": keep})
    break_type(pg, "player")
    pg.click("#list [data-selspot] >> nth=1"); pg.click("#list [data-selspot] >> nth=2"); pg.click("#list [data-selspot] >> nth=3")
    fit = pg.evaluate("() => [...document.querySelectorAll('#esel > *, #ecancel, #esave, #q')].map((e) => { const r = e.getBoundingClientRect(); return [e.id || e.className, r.width > 0 && r.left >= 0 && r.right <= innerWidth]; }).filter((x) => !x[1])")
    check(f"spots: the controls fit on a phone ({fit})", fit == [] and pg.evaluate("() => document.documentElement.scrollWidth") == 390)
    short = pg.evaluate("() => [...document.querySelectorAll('#esel > button, .ebtn, #q')].filter((b) => b.getBoundingClientRect().height < 44).length")
    check("spots: the controls are 44px tall on a phone", short == 0)
    check("spots: every checkbox is labelled", pg.evaluate("() => [...document.querySelectorAll('.ck')].every((c) => /^Select ./.test(c.getAttribute('aria-label')))"))
    pg.close()


def group_names(pg):
    return pg.evaluate("() => [...document.querySelectorAll('#list .ghead .gt')].map((g) => g.firstChild.textContent.trim())")


def test_shared_view(browser):
    """Group by: one saved choice across tabs and pages; Sort by lives on the Breakdown only."""
    pg = demo_page(browser, "checklist", by="team", sort="name")
    check("view: the checklist has Group by (Subset, Team, Player) and no Sort by",
          pg.evaluate("() => [...document.querySelectorAll('#groupby [data-group]')].map((b) => b.textContent)") == ["Subset", "Team", "Player"]
          and not pg.is_visible("#sortbtn"))
    pg.click('#tab-ones')
    check("view: the 1/1s tab keeps the grouping", pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true")
    pg.click('#groupby [data-group="player"]')
    view = pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view'))")
    check("view: the choice is saved for that tab", (view or {}).get("groups", {}).get("ones") == "player")
    pg.click('#tab-checklist')
    check("view: the Checklist keeps its own, by Team", pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true")
    pg.close()

    pg = dash_page(browser, storage={"cl:view": {"groupBy": "player", "sortBy": "autos"}})
    check("view: the Breakdown opens with the saved choice (by Player, sorted by Autos)",
          pg.get_attribute('#groupby [data-group="player"]', "aria-pressed") == "true" and pg.inner_text("#sortbtn").strip() == "Autos"
          and pg.inner_text("#count").startswith("9 players"))
    pg.close()

    pg = dash_page(browser, storage={"cl:view": {"groupBy": "subset", "sortBy": "name"}})
    names = [r["name"] for r in dash_rows(pg)]
    check("view: Subset isn't on the Breakdown, so it groups by Team and keeps the saved choice",
          pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true"
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).groupBy") == "subset")
    check("view: sorted A–Z, the Breakdown lists teams by name with no ranks",
          names == sorted(names) and all(r["rank"] == "" for r in dash_rows(pg)))
    check("view: the Breakdown's search bar sticks to the top like the checklist's",
          pg.evaluate("() => getComputedStyle(document.querySelector('#toolbar')).position") == "sticky" and pg.query_selector("#fab") is not None)
    pg.close()

    js_old = {"cl:groupBy": {"checklist": "player", "ones": "team"}}
    pg = dash_page(browser, storage=js_old)
    check("view: a grouping saved before cl:view (the Checklist tab's) carries over", pg.get_attribute('#groupby [data-group="player"]', "aria-pressed") == "true")
    pg.close()


def test_quick_wins(browser):
    """UX review quick wins (Dec 8): ranks follow the sort, units, focus, live region, phone tap sizes."""
    pg = dash_page(browser)
    sort_by(pg, "ones")
    rows = dash_rows(pg)
    live = {r["name"]: r["rank"] for r in rows}
    check("ranks: sorted by live 1/1s, equal numbers share a rank and ranks follow the order",
          [int(r["rank"]) for r in rows] == sorted(int(r["rank"]) for r in rows) and live["Angel City FC"] == live["Washington Spirit"])
    sort_by(pg, "cards")
    check("units: a count names its unit, with its share beside it",
          pg.inner_text("#list .tcard .tfig b").endswith("cards") and pg.inner_text("#list .tcard .tfig span").endswith("%"))
    check("aria: the count is the live region, not the list",
          pg.get_attribute("#count", "aria-live") == "polite" and pg.get_attribute("#list", "aria-live") is None)
    pg.focus('#groupby [data-group="player"]'); pg.keyboard.press("Enter")
    check("focus: choosing a grouping with the keyboard keeps focus on it",
          pg.evaluate("() => document.activeElement.matches('#groupby [data-group=\"player\"]')"))
    pg.close()

    pg = dash_page(browser, brk=True, demo=boxes_demo(), storage={"cl:view": {"groupBy": "team", "sortBy": "autos"}})
    check("break: Sort by offers A–Z and Cost only, so a saved Autos sort shows as Cost (and stays saved)",
          sort_options(pg) == ["A–Z", "Cost"] and pg.get_attribute("#sortbtn", "data-sort-current") == "value"
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "autos")
    pg.close()
    pg = dash_page(browser, demo=boxes_demo(), storage={"cl:view": {"groupBy": "team", "sortBy": "autos"}})
    check("break: on the Breakdown, the saved Autos sort is used", pg.get_attribute("#sortbtn", "data-sort-current") == "autos")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), w=390, brk=True)
    break_add(pg, "hobby")
    small = pg.evaluate("""() => [...document.querySelectorAll('#viewbtn, #sortbtn, #ecancel, #esave, #bnamein, [data-btype], #badd, .bline .step, .bline [data-rm]')]
        .filter((b) => b.offsetParent).map((b) => [b.id || b.className, b.getBoundingClientRect().height]).filter((x) => x[1] < 40)""")
    check(f"phone: the view controls and the break editor are at least 40px tall ({small})", small == [])
    pg.close()

    pg = demo_page(browser, "ones", by="subset")
    pg.click("#list .ghead >> nth=0") if pg.query_selector("#list button.stat") is None else None
    pg.click("#list button.stat >> nth=0")
    pg.click('.statmenu [data-set="pulled"]')
    pg.wait_for_timeout(300)
    check("focus: after marking a 1/1, focus is back on its status control", pg.evaluate("() => document.activeElement.matches('button.stat')"))
    pg.close()


def fotl_demo():
    """boxes_demo, with the Signatures (autograph) parallels only in Hobby FOTL."""
    d = boxes_demo()
    P = d["Parallels"]
    P["ParallelProducts_Product"] = [["L", 2] if sub == 3 else ["L", 1] for sub in P["Subset"]]
    d["Products"]["Box_Price"] = [150, 350]
    return d


def box_demo(facts=None, settings=None, extra_pulls=()):
    """valued_demo with two products (Hobby $150, Hobby FOTL $350), a FOTL-only Lotus Flower /2 auto parallel and
    Box_Facts: Hobby 1 auto, 6 parallels, 3 inserts; FOTL the same with its one auto a Lotus Flower."""
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, 350]}
    P = d["Parallels"]
    P["ParallelProducts_Product"] = [["L", 1, 2] for _ in P["id"]]
    for k, v in {"id": 22, "Subset": 3, "Parallel": "Prizms Lotus Flower FOTL", "Print_Run": 2, "ParallelProducts_Product": ["L", 2]}.items():
        P[k].append(v)
    rows = facts if facts is not None else [
        (1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False), (1, "Inserts", None, 3, "Estimate", False),
        (2, "Autos", None, 1, "Stated", False), (2, "Parallels", None, 6, "Stated", False), (2, "Inserts", None, 3, "Estimate", False),
        (2, "Specific", ["L", 22], 1, "Stated", False)]
    d["Box_Facts"] = {"id": list(range(1, len(rows) + 1)), "Product": [r[0] for r in rows], "Kind": [r[1] for r in rows], "Parallels": [r[2] for r in rows],
                      "Per_Box": [r[3] for r in rows], "Basis": [r[4] for r in rows], "Extra": [r[5] for r in rows]}
    s = settings or {}
    d["Value_Settings"] = {"id": list(range(1, len(s) + 1)), "Setting": list(s), "Value": list(s.values())}
    for card, par in extra_pulls:
        Pu = d["Pulls"]; Pu["id"].append(max(Pu["id"]) + 1); Pu["Card_Key"].append(card); Pu["Parallel_Key"].append(par); Pu["Off_Market"].append(False); Pu["Reported_At"].append(None)
    return d


def hobby_box_shares(d, factors=None):
    """The spec's box value, worked out here independently for the Hobby box of box_demo (1 auto, 6 parallels,
    3 inserts; unnumbered copies 300, rarity (150 / run)^0.7, no 1/1 bonus in the fixture): team → share."""
    factors = factors or {}
    name = dict(zip(d["Players"]["id"], d["Players"]["Player_Name"]))
    weight = dict(zip(d["Players"]["Player_Name"], d["Players"]["Weight"]))
    sub = {i: {k: d["Subsets"][k][n] for k in d["Subsets"]} for n, i in enumerate(d["Subsets"]["id"])}
    pars = [{k: d["Parallels"][k][n] for k in d["Parallels"]} for n in range(len(d["Parallels"]["id"]))]
    exc = {(c, p): r for c, p, r in zip(d["PrintRunExceptions"]["Card_Key"], d["PrintRunExceptions"]["Parallel_Key"], d["PrintRunExceptions"]["Print_Run"])}
    pulled = set(zip(d["Pulls"]["Card_Key"], d["Pulls"]["Parallel_Key"]))
    home = {"Esther Gonzalez": "Gotham FC", "Temwa Chawinga": "Kansas City Current"}  # the dual card's players
    C = d["Cards"]
    pools = {"Autos": [], "Parallels": [], "Inserts": []}
    for n, cid in enumerate(C["id"]):
        s = sub[C["Subset"][n]]
        kind = "Autos" if s["Autograph"] else "Inserts" if s["Insert"] else "Parallels"
        for p in pars:
            if p["Subset"] != C["Subset"][n] or 1 not in p["ParallelProducts_Product"][1:] or (cid, p["id"]) in pulled:
                continue
            if kind == "Parallels" and p["Parallel"] == "Base":
                continue
            run = exc.get((cid, p["id"]), p["Print_Run"])
            pools[kind].append((n, run))
    per_box = {"Autos": 1, "Parallels": 6, "Inserts": 3}
    team = {}
    for kind, vs in pools.items():
        tot = sum(r or 300 for _, r in vs)
        for n, run in vs:
            s = sub[C["Subset"][n]]
            w = (run or 300) / tot * per_box[kind] * factors.get(kind, 1) * ((150 / run) ** 0.7 if run else 1) * (3 if s["Autograph"] else 1)
            players = [name[i] for i in C["Players"][n][1:]]
            for pl in players:
                teams = [t.strip() for t in C["Team"][n].split(" / ")]
                t = home.get(pl, teams[0]) if len(teams) > 1 else teams[0]
                team[t] = team.get(t, 0) + w * (weight[pl] + 1)
    total = sum(team.values())
    return {t: v / total for t, v in team.items()}


def test_box_facts(browser):
    """Box_Facts: each counted box splits its price by what it holds (kinds, copies, rarity), Other follows."""
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    costs = lambda pg: {r["name"]: int(r["value"].replace("$", "").replace(",", "")) for r in dash_rows(pg)}
    d = box_demo()
    pg = dash_page(browser, demo=d, brk=True)
    set_boxes(pg, 1, 1); set_boxes(pg, 2, 1)
    check("box facts: each product line says what its box holds, estimates marked",
          pg.text_content(line(1) + " .btip") == "1 auto · 6 parallels · 3 inserts (estimate)"
          and pg.text_content(line(2) + " .btip") == "6 parallels · 3 inserts (estimate) · 1 Prizms Lotus Flower FOTL")
    check("box facts: the box list is a tooltip, hidden until its info button is tapped, hovered or focused",
          pg.is_hidden(line(1) + " .btip") and pg.get_attribute(line(1) + " .binfo", "aria-describedby") == "btip-1")
    pg.click(line(1) + " .binfo")
    check("box facts: tapping the info button shows the box list", pg.is_visible(line(1) + " .btip") and pg.get_attribute(line(1) + " .binfo", "aria-expanded") == "true")
    pg.click(line(2) + " .binfo")
    check("box facts: opening another box's list closes the first", pg.is_hidden(line(1) + " .btip") and pg.is_visible(line(2) + " .btip"))
    pg.keyboard.press("Escape")
    check("box facts: Escape closes it", pg.is_hidden(line(2) + " .btip"))
    set_boxes(pg, 2, 0); set_boxes(pg, 1, 2)
    got, want = costs(pg), {t: 300 * s for t, s in hobby_box_shares(d).items()}
    check(f"box facts: two Hobby boxes split $300 by the box's value, as the spec works it out ({got})",
          sum(got.values()) == 300 and all(abs(got.get(t, 0) - v) <= 1 for t, v in want.items()))
    rows = dash_rows(pg)
    check("box facts: rows rank by cost, with the share of the break under each cost",
          [r["name"] for r in rows] == sorted(got, key=lambda t: -got[t]) and abs(float(rows[0]["small"].rstrip("%")) - 100 * got[rows[0]["name"]] / 300) < 0.4)
    hobby = got
    set_boxes(pg, 2, 1)
    one = costs(pg)
    set_boxes(pg, 2, 3)
    three = costs(pg)
    share = lambda c, t: c.get(t, 0) / sum(c.values())
    check(f"box facts: box counts matter: more FOTL boxes shift the shares toward the FOTL autos' teams ({one} → {three})",
          sum(one.values()) == 650 and sum(three.values()) == 1350 and share(three, "Washington Spirit") > share(one, "Washington Spirit") > share(hobby, "Washington Spirit"))
    set_other(pg, "100")
    other = costs(pg)
    check("box facts: Other is split in the same proportions as the boxes",
          sum(other.values()) == 1450 and all(abs(other[t] - three[t] * 1450 / 1350) <= 1 for t in three))
    pg.close()

    # A pulled 1/1 lowers that card's team: the copy leaves its pool (and its 1/1 bonus, where the doc has one, ends).
    pulled = box_demo(extra_pulls=[(3, 9)])  # Rodman's base Gold Vinyl
    for dd, lab in [(d, "before"), (pulled, "after")]:
        pg = dash_page(browser, demo=dd, brk=True)
        set_boxes(pg, 1, 1); set_other(pg, "850")
        if lab == "before":
            before = costs(pg)
        else:
            after = costs(pg)
        pg.close()
    check(f"box facts: a pulled 1/1 lowers its team's cost ({before['Washington Spirit']} → {after['Washington Spirit']})",
          after["Washington Spirit"] < before["Washington Spirit"] and sum(after.values()) == 1000)

    # Value_Settings: a factor on a kind scales its pulls; the model follows the doc's settings.
    f = box_demo(settings={"Autos": 3})
    pg = dash_page(browser, demo=f, brk=True)
    set_boxes(pg, 1, 1)
    got, want = costs(pg), {t: 150 * s for t, s in hobby_box_shares(f, {"Autos": 3}).items()}
    check(f"box facts: an Autos factor of 3 weighs autos three times as much ({got})", all(abs(got.get(t, 0) - v) <= 1 for t, v in want.items())
          and got["Washington Spirit"] > hobby["Washington Spirit"] / 2)
    pg.close()

    # A kind the listing leaves out is named as a gap; a product without facts falls back to card-point shares.
    g = box_demo(facts=[(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False)])
    pg = dash_page(browser, demo=g, brk=True)
    set_boxes(pg, 1, 1); set_boxes(pg, 2, 1)
    check("box facts: a kind with no rate is named", pg.text_content(line(1) + " .btip") == "1 auto · 6 parallels · inserts —")
    check("box facts: a product without facts or autos per box has no info button", pg.query_selector(line(2) + " .binfo") is None)
    set_boxes(pg, 1, 0)
    plain = costs(pg)
    pg.close()
    v = box_demo(facts=[])
    pg = dash_page(browser, demo=v, brk=True)
    set_boxes(pg, 2, 1)
    check("box facts: without facts, a box splits by card-point shares as before", costs(pg) == plain)
    pg.close()


def hobby_only_demo(facts=None):
    """box_demo with only the Hobby product, so Value % from the boxes is the Hobby box's shares (hobby_box_shares)."""
    d = box_demo(facts=facts if facts is not None else [
        (1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False), (1, "Inserts", None, 3, "Estimate", False)])
    d["Products"] = {"id": [1], "Product": ["Hobby"], "Box_Price": [150]}
    return d


def test_value_from_boxes(browser):
    """Value % from the boxes (owner, Dec 17), with card points as the fallback; box list odds and set names."""
    pct = lambda s: float(s.rstrip("%"))
    d = hobby_only_demo()
    want = {t: 100 * s for t, s in hobby_box_shares(d).items()}

    pg = dash_page(browser, demo=d)
    rows = {r["name"]: pct(r["value"]) for r in dash_rows(pg)}
    check(f"value from boxes: the Breakdown's Value % is each team's share of the box, as the spec works it out ({rows})",
          all(abs(rows[t] - want[t]) < 0.06 for t in want))
    pg.close()

    # Not enough facts (a kind the box holds has no rate), or none: Value % is card points, as before.
    shares = {}
    for lab, facts in [("gap", [(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False)]), ("none", [])]:
        pg = dash_page(browser, demo=hobby_only_demo(facts))
        shares[lab] = {r["name"]: r["value"] for r in dash_rows(pg)}
        pg.close()
    check(f"value from boxes: with a gap in the box facts, Value % falls back to card points ({shares['gap']})",
          shares["gap"] == shares["none"] and any(abs(pct(shares["none"][t]) - want[t]) > 0.5 for t in want))

    # The box list: rates under one in two read as odds, and a single-version line is named by its set.
    o = hobby_only_demo([(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False),
                         (1, "Inserts", None, 0.25, "Estimate", False), (1, "Specific", ["L", 10], 0.1, "Estimate", True)])
    pg = dash_page(browser, demo=o, brk=True)
    set_boxes(pg, 1, 1)
    note = pg.text_content('#breakbar .bline[data-prod="1"] .btip')
    check(f"box list: small rates read as odds and a base-version line is named by its set ({note})",
          note == "1 auto · 6 parallels · inserts 1 in 4 (estimate) · Connections 1 in 10 (estimate)")
    pg.close()


def test_remaining(browser):
    """UX review, Dec 10: break by product, viewers, focus, keyboard tabs, phone box lines."""
    pg = dash_page(browser, demo=fotl_demo(), brk=True)
    check("break by product: with no boxes counted, the Break tab lists every team", len(dash_rows(pg)) == 6)
    set_boxes(pg, 1, 1)
    names = [r["name"] for r in dash_rows(pg)]
    check("break by product: a Hobby-only break lists the teams with Hobby cards", len(names) == 6)
    set_boxes(pg, 1, 0); set_boxes(pg, 2, 1)
    names = sorted(r["name"] for r in dash_rows(pg))
    check(f"break by product: a FOTL-only break counts only the teams with FOTL cards ({names})",
          names == ["Angel City FC", "Kansas City Current", "Washington Spirit"])
    rows = dash_rows(pg)
    check(f"break: cards show the spot's cost with its share beside it ({rows[0]})", rows[0]["value"].startswith("$") and rows[0]["small"].endswith("%"))
    pg.close()
    pg = dash_page(browser, demo=fotl_demo())
    pg.focus("#tab-breakdown"); pg.keyboard.press("ArrowLeft")
    check("tabs: the left arrow selects the tab before and keeps focus on it",
          pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.evaluate("() => document.activeElement.id") == "tab-ones"
          and pg.get_attribute("#tab-breakdown", "tabindex") == "-1" and pg.get_attribute("#list", "role") == "tabpanel")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), w=390, brk=True)
    set_boxes(pg, 1, 1)
    box = pg.evaluate("""() => { const l = document.querySelector('#breakbar .bline[data-prod="1"]');
        return ['.bname', '.money', '.step'].map((s) => { const r = l.querySelector(s).getBoundingClientRect(); return [r.left, r.top]; }); }""")
    check(f"phone: a box line has its name on top, then price and quantity side by side ({box})",
          box[0][1] < box[1][1] and abs(box[1][1] - box[2][1]) < 2 and box[1][0] < box[2][0])
    pg.close()

    pg = demo_page(browser, "ones", by="subset", access="viewers")
    pg.click("#list .ghead >> nth=0")
    check("viewers: each 1/1's status is a label, with no menu",
          pg.query_selector("#list .stat") is not None and pg.query_selector("#list button.stat") is None and pg.query_selector("#list .stat .car") is None)
    pg.close()
    pg = demo_page(browser, "ones", by="subset", access="editors")
    pg.click("#list .ghead >> nth=0")
    check("editors: the status menus stay", pg.query_selector("#list button.stat .car") is not None)
    pg.close()


def test_row_and_sheet(browser):
    """Phones: the checklist's Filters sheet holds Group by; the Breakdown's View sheet holds Group by and Sort by."""
    pg = demo_page(browser, "checklist", by="team", w=1100)
    check("sheet: no Filters or View button on wider screens; the filters sit in a rail",
          not pg.is_visible("#fbtn") and not pg.is_visible("#viewsheet") and pg.is_visible("#rail"))
    pg.close()

    pg = demo_page(browser, "checklist", by="team", w=390)
    check("sheet: on a phone, one Filters button replaces the rail and Group by",
          pg.is_visible("#fbtn") and not pg.is_visible("#rail") and not pg.is_visible("#groupby") and not pg.is_visible("#sortbtn"))
    pg.click("#fbtn")
    check("sheet: the Filters sheet opens with Group by and Show N", pg.is_visible("#filters")
          and len(pg.query_selector_all('#filters .fseg [data-group]')) == 3 and pg.inner_text("#filters [data-fdone]").startswith("Show"))
    view_pick(pg, group="player", done=False)
    check("sheet: picking a grouping applies at once and keeps the sheet open",
          pg.is_visible("#filters") and pg.get_attribute('#filters [data-group="player"]', "aria-pressed") == "true"
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).groups.checklist") == "player")
    pg.click("#filters [data-fdone]")
    check("sheet: Show N closes it", not pg.is_visible("#filters"))
    pg.close()

    pg = dash_page(browser, w=390)
    check("sheet: the Breakdown has a View button on phones", pg.is_visible("#viewsheet") and not pg.is_visible("#groupby"))
    view_pick(pg, group="player")
    check("sheet: picking Player there lists players", pg.inner_text("#count").startswith("9 players"))
    pg.close()


def sequence_demo():
    """The Dec 11 Cards layout: Sequence (whole number, unique, the order) and Card_Number as printed text, which can
    repeat. Signatures get coded numbers; two Base cards are both printed #6."""
    d = json.loads((ROOT / "tests" / "fixtures" / "demo.json").read_text())
    c = d["Cards"]
    c["Sequence"] = list(c["Card_Number"])
    codes = {7: "SG-TR", 8: "SG-TC", 15: "SG-GT"}
    c["Card_Number"] = [codes.get(n, "6" if n in (1, 9) else str(n)) if sub == 3 or n in (1, 9) else str(n)
                        for sub, n in zip(c["Subset"], c["Sequence"])]
    return d


def test_sequence(browser):
    """Card numbers as printed text (Card_Number), ordered by Sequence; the old whole-number layout still works."""
    nums = lambda pg, sub: pg.evaluate("(s) => [...document.querySelectorAll(`#list .group[data-group=\"s${s}\"] .card .num`)].map((n) => n.textContent)", sub)
    pg = demo_page(browser, "checklist", by="subset", demo=sequence_demo())
    expand_all(pg)
    check(f"sequence: coded numbers show as printed in the number box ({nums(pg, 3)})", nums(pg, 3) == ["SG-TR", "SG-TC", "SG-GT"])
    check(f"sequence: cards keep the Sequence order, and a repeated printed number shows twice ({nums(pg, 1)[:3]})", nums(pg, 1)[:3] == ["6", "6", "55"])
    # A long number stays on one line, inside its box, wherever the box is drawn (#101).
    held = """() => { const all = [...document.querySelectorAll('.num')].filter((n) => n.offsetParent && n.textContent); return [all.filter((n) => n.textContent.length > 3).length,
        all.every((n) => { const r = document.createRange(); r.selectNodeContents(n); const t = r.getBoundingClientRect(), b = n.getBoundingClientRect(), next = n.nextElementSibling.getBoundingClientRect();
          return r.getClientRects().length === 1 && t.left >= b.left && t.right <= b.right && b.right <= next.left; }), document.documentElement.scrollWidth <= innerWidth]; }"""
    long = sequence_demo(); long["Cards"]["Card_Number"] = [n + "-1998" if n.startswith("SG") else n for n in long["Cards"]["Card_Number"]]
    for what, demo in (("5 characters", sequence_demo()), ("10 characters", long)):
        got = []
        for tab, by, w in [(t, b, w) for t in ("checklist", "ones") for b in ("subset", "team", "player") for w in (1280, 320)]:
            p2 = demo_page(browser, tab, by=by, w=w, demo=demo); expand_all(p2); got.append(p2.evaluate(held)); p2.close()
        check(f"long numbers, {what}: on one line inside the box, on both tabs, every grouping, at 1280 and 320px ({got})", all(ok and fits for _, ok, fits in got) and all(n for n, _, _ in got[:6]))
    rows = [r for r in csv_rows(pg) if r.get("Subset") == "Signatures"]
    check(f"sequence: CSV has the printed number ({[r.get('Number') or r.get('Card Number') for r in rows]})",
          [r.get("Number") or r.get("Card Number") for r in rows] == ["SG-TR", "SG-TC", "SG-GT"])
    pg.close()
    pg = demo_page(browser, "checklist", by="subset")
    expand_all(pg)
    check(f"sequence: a doc with the old whole-number Card_Number shows and orders as before ({nums(pg, 1)[:3]})", nums(pg, 1)[:3] == ["1", "9", "55"])
    pg.close()


def test_one_of_one_bonus(browser):
    """Live 1/1s: a card's points × (1 + One_Of_One_Bonus × its live 1/1s); a pulled 1/1 takes its bonus away."""
    if not DASH.exists():
        return
    d = valued_demo()
    d["Subsets"]["One_Of_One_Bonus"] = [0.5] * len(d["Subsets"]["id"])
    pg = dash_page(browser, w=1280, h=1800, demo=d)
    vals = lambda: {r["name"]: r["value"] for r in dash_rows(pg)}
    # Every card has a 1/1; Rose's and Esther's base 1/1s are pulled. Washington 66 of 187.5 points, KC 43.5,
    # Gotham 31.5 (its two pulled base cards keep their plain points), Angel City 30, Portland 12, Houston 4.5.
    v = vals()
    check("1/1 bonus: live 1/1s add half a card's points; pulled ones don't",
          (v["Washington Spirit"], v["Kansas City Current"], v["Gotham FC"], v["Angel City FC"], v["Portland Thorns FC"], v["Houston Dash"])
          == ("35.2%", "23.2%", "16.8%", "16.0%", "6.4%", "2.4%"))
    # A pull logged on the 1/1s tab shows on the Breakdown at once; so does taking one back.
    first = pg.evaluate("() => { const p = window.DEMO_DATA.Pulls; return p.Card_Key[0] + ':' + p.Parallel_Key[0]; }")
    def mark(key, to):
        pg.click("#tab-ones")
        if pg.is_visible("#allgroups") and pg.get_attribute("#allgroups", "data-action") == "expand": pg.click("#allgroups")
        pg.click(f'[data-status="{key}"]'); pg.click(f'[data-set="{to}"]'); pg.wait_for_timeout(100); pg.click("#tab-breakdown")
    mark("3:9", "pulled")
    check("1/1 bonus: pulling Rodman's base 1/1 lowers Washington (60.5 of 182 points)", vals()["Washington Spirit"] == "33.2%")
    mark(first, "live")
    check("1/1 bonus: un-pulling Rose's base 1/1 gives Gotham its bonus back (34.5 of 185 points)", vals()["Gotham FC"] == "18.6%")
    pg.close()
    # Break is another page: it notices a pull logged elsewhere when it's shown again (in Grist, also every 20 seconds).
    pg = dash_page(browser, brk=True, demo=d)
    pg.evaluate("() => { const p = window.DEMO_DATA.Pulls; p.id.push(3); p.Card_Key.push(3); p.Parallel_Key.push(9); p.Off_Market.push(false); p.Reported_At.push(null); document.dispatchEvent(new Event('visibilitychange')); }")
    pg.wait_for_function("() => document.querySelector('#list .tcard[data-group=\"Washington Spirit\"] .tfig b').textContent === '33.2%'")
    check("1/1 bonus: on Break, pulling Rodman's base 1/1 lowers Washington (60.5 of 182 points)", vals()["Washington Spirit"] == "33.2%")
    pg.evaluate("() => { const p = window.DEMO_DATA.Pulls; for (const k in p) p[k].shift(); document.dispatchEvent(new Event('visibilitychange')); }")
    pg.wait_for_function("() => document.querySelector('#list .tcard[data-group=\"Gotham FC\"] .tfig b').textContent === '18.6%'")
    check("1/1 bonus: on Break, un-pulling Rose's base 1/1 gives Gotham its bonus back (34.5 of 185 points)", vals()["Gotham FC"] == "18.6%")
    pg.close()


def test_text(browser):
    """Empty states offer Clear filters; the 1/1 status menu shows only the status names."""
    pg = demo_page(browser, "checklist", by="subset")
    pg.fill("#q", "zzzz")
    pg.wait_for_selector("#list [data-clear-filters]")
    check("text: no matching cards → 0 cards and a Clear filters button, no sentence; no CSV",
          pg.inner_text("#list .ebig") == "0 cards" and pg.inner_text("#list [data-clear-filters]").strip() == "Clear filters"
          and [x for x in pg.inner_text("#list .empty").splitlines() if x.strip()] == ["0 cards", "“zzzz”", "Clear filters"] and pg.is_hidden("#download"))
    pg.click("#list [data-clear-filters]")
    check("text: Clear filters brings the cards back", pg.inner_text("#count") != "0 cards" and pg.input_value("#q") == "")
    pg.close()
    pg = demo_page(browser, "ones")
    pg.click('.ghead:has-text("Base")')
    pg.click('[data-status="3:9"]')
    pg.wait_for_selector(".menu .mi")
    check("text: the status menu lists Live / Pulled / Off market with no descriptions",
          pg.evaluate("() => [...document.querySelectorAll('.menu .mi')].map((m) => m.innerText.trim())") == ["Live", "Pulled", "Off market"]
          and pg.query_selector(".menu .mi small") is None)
    pg.close()


def pulls(pg):
    return pg.evaluate("() => JSON.parse(JSON.stringify(window.DEMO_DATA.Pulls))")


def pull_rows(pg, card, par):
    P = pulls(pg)
    return [i for i, k in enumerate(zip(P["Card_Key"], P["Parallel_Key"])) if k == (card, par)], P


def tile_offsets(pg, sel):
    """How far each row's card number sits from the middle of its team tile (dx) and of its card line (dy)."""
    return pg.evaluate("""(sel) => [...document.querySelectorAll(sel)].slice(0, 4).map((card) => {
      const cs = getComputedStyle(card, '::before'), r = card.getBoundingClientRect(), n = card.querySelector('.num').getBoundingClientRect();
      const left = r.left + parseFloat(cs.left), width = parseFloat(cs.width);
      const line = (card.querySelector(':scope > button') || card.querySelector('.slotrow')).getBoundingClientRect();
      return { dx: n.left + n.width / 2 - (left + width / 2), dy: n.top + n.height / 2 - (line.top + line.height / 2) };
    })""", sel)


def test_checklist_and_ones(browser, w):
    pg = demo_page(browser, "checklist", w=w)
    pg.click('.ghead:has-text("Base")')
    pg.click('button[data-card="1"]')
    check(f"[{w}] opening a card shows its parallels in a full-width panel under its row",
          pg.get_attribute('button[data-card="1"]', "aria-expanded") == "true" and pg.query_selector("#list .cpanel") is not None
          and pg.evaluate("() => { const p = document.querySelector('#list .cpanel').getBoundingClientRect(), s = document.querySelector('#list .gsplit').getBoundingClientRect(); return p.width > s.width * 0.9; }"))
    check(f"[{w}] the rest of the list fades while a card is open", pg.evaluate("() => document.querySelector('#list').classList.contains('cfocus')"))
    pg.click('button[data-card="2"]')
    check(f"[{w}] one card open at a time",
          pg.get_attribute('button[data-card="1"]', "aria-expanded") != "true" and len(pg.query_selector_all("#list .cpanel")) <= 1)
    if pg.query_selector("#list .cpanel") is None: pg.click('button[data-card="2"]')
    pg.keyboard.press("Escape")
    check(f"[{w}] Escape closes the card", pg.query_selector("#list .cpanel") is None)
    pg.click('button[data-card="1"]')
    dy = pg.evaluate("() => { const b = document.querySelector('button[data-card=\"1\"]'), n = b.querySelector('.num').getBoundingClientRect(), r = b.getBoundingClientRect(); return Math.abs(n.top + n.height / 2 - (r.top + r.height / 2)); }")
    check(f"[{w}] the number box sits centered on its card ({dy})", dy < 1.5)
    check(f"[{w}] every card ends in its parallel count and icon", all(c.query_selector(".pbadge .pglyph") for c in pg.query_selector_all("#list .card")))
    pg.click('.cpar[data-one="1:9"]')
    pg.wait_for_timeout(100)
    check(f"[{w}] a 1/1 line opens the 1/1s tab focused on its status",
          pg.evaluate("() => document.activeElement && document.activeElement.dataset.status") == "1:9")
    pg.close()

    pg = demo_page(browser, "ones", w=w)
    pg.click('.ghead:has-text("Base")')
    labels = [x.inner_text().strip() for x in pg.query_selector_all("#list .stat")][:3]
    check(f"[{w}] statuses read {labels}", labels == ["Off market", "Pulled", "Live"])

    pg.click('[data-status="3:9"]')
    if w > 600:
        check("[desktop] status dropdown has 3 choices with Live checked",
              len(pg.query_selector_all(".menu .mi")) == 3 and pg.get_attribute('.menu [data-set="live"]', "aria-checked") == "true")
        pg.keyboard.press("ArrowDown")
        pg.keyboard.press("ArrowDown")
        check("[desktop] arrow keys move through the choices", pg.evaluate("() => document.activeElement.dataset.set") == "off")
        pg.keyboard.press("Escape")
        check("[desktop] Escape closes and returns focus to the status",
              not pg.query_selector(".menu") and pg.evaluate("() => document.activeElement.dataset.status") == "3:9")
        pg.click('[data-status="3:9"]')
        pg.mouse.click(5, 5)
        check("[desktop] clicking outside closes the menu", not pg.query_selector(".menu"))
    else:
        check("[phone] status opens as a bottom sheet", pg.query_selector(".sheet") and pg.query_selector(".scrim"))
        pg.mouse.click(195, 60)
        check("[phone] tapping the scrim closes it without changes", not pg.query_selector(".sheet") and len(pulls(pg)["id"]) == 2)
    pg.click('[data-status="3:9"]')
    pg.click('.mi[data-set="off"]')
    pg.wait_for_timeout(120)
    rows, P = pull_rows(pg, 3, 9)
    check(f"[{w}] Live -> Off market adds a pull with Off_Market", rows and P["Off_Market"][rows[0]] is True)
    pg.click('[data-status="3:9"]')
    pg.click('.mi[data-set="pulled"]')
    pg.wait_for_timeout(120)
    rows, P = pull_rows(pg, 3, 9)
    check(f"[{w}] Off market -> Pulled updates the same pull", len(rows) == 1 and P["Off_Market"][rows[0]] is False)
    pg.click('[data-status="3:9"]')
    pg.click('.mi[data-set="live"]')
    pg.wait_for_timeout(120)
    check(f"[{w}] Pulled -> Live removes the pull", not pull_rows(pg, 3, 9)[0])

    pg.click("#fbtn")
    states = [x.inner_text().split("\n")[0].strip() for x in pg.query_selector_all('#filters [data-f="status"]')]
    check(f"[{w}] Status filter offers three states ({states})", states == ["Live", "Pulled", "Off market"])
    pg.click('#filters [data-f="status"][data-v="off"]')
    pg.click("#filters [data-fdone]")
    check(f"[{w}] Off market filter shows only off-market 1/1s",
          [x.get_attribute("data-slotrow") for x in pg.query_selector_all("[data-slotrow]")] == ["1:9"])
    pg.close()


def test_without_off_market(browser):
    d = copy.deepcopy(DEMO)
    del d["Pulls"]["Off_Market"]
    pg = demo_page(browser, "ones", demo=d)
    pg.click('.ghead:has-text("Base")')
    pg.click("#fbtn")
    states = [x.inner_text().split("\n")[0].strip() for x in pg.query_selector_all('#filters [data-f="status"]')]
    pg.click("#filters [data-fdone]")
    pg.click('[data-status="3:9"]')
    check(f"doc without Off_Market: two states in filter and menu ({states})",
          states == ["Live", "Pulled"] and len(pg.query_selector_all(".mi[data-set]")) == 2)
    pg.close()


def group_names(pg):
    return pg.evaluate("() => [...document.querySelectorAll('#list .ghead .gt')].map((g) => g.firstChild.textContent.trim())")


def cards_in_group(pg, name, within="#list"):
    """Opens the group (if closed) and returns the card IDs listed under it."""
    sel = f'{within} .ghead:has(.gt:text-is("{name}"))'
    head = pg.query_selector(sel)
    if head.get_attribute("aria-expanded") != "true":
        head.click()
        head = pg.query_selector(sel)
    section = head.evaluate_handle("h => h.closest('section')")
    return [int(b.get_attribute("data-card")) for b in section.query_selector_all("button[data-card]")]


def row_style(pg, card_id):
    return pg.eval_on_selector(f'button[data-card="{card_id}"] .num', "n => n.getAttribute('style') || ''")


def test_teams(browser):
    tint = dict(zip(DEMO["Teams"]["Team"], DEMO["Teams"]["Tint"]))
    multi = next(i for i, t in zip(DEMO["Cards"]["id"], DEMO["Cards"]["Team"]) if " / " in t)
    a, b = [x.strip() for x in DEMO["Cards"]["Team"][DEMO["Cards"]["id"].index(multi)].split(" / ")]
    pg = demo_page(browser, "checklist", by="team")
    names = group_names(pg)
    check(f"grouped by team: no combined group for #{multi}", not any(" / " in n for n in names) and a in names and b in names)
    check(f"multi-team card #{multi} is listed under {a} and under {b}", multi in cards_in_group(pg, a) and multi in cards_in_group(pg, b))
    check("team headers have no dots or tint", pg.query_selector("#list .ghead .dot, #list .ghead [style]") is None)
    single = next(i for i, t in zip(DEMO["Cards"]["id"], DEMO["Cards"]["Team"]) if t == a)
    check(f"a single-team card's number box takes {a}'s color", tint[a].lower() in row_style(pg, single).lower())
    st = row_style(pg, multi).lower()
    check(f"a multi-team card's number box blends {a} to {b} ({st})", "gradient" in st and st.index(tint[a].lower()) < st.index(tint[b].lower()))
    pg.click("#fbtn")
    pg.click(f'#filters [data-f="team"][data-v="{a}"]')
    pg.click("#filters [data-fdone]")
    check(f"team filter on {a}: only the {a} group shows, with the shared card", group_names(pg) == [a] and multi in cards_in_group(pg, a))
    pg.close()

    pg = demo_page(browser, "checklist", by="subset")
    check("grouped by subset: headers aren't tinted", not any(h.get_attribute("style") for h in pg.query_selector_all("#list .ghead")))
    pg.close()

    pg = demo_page(browser, "checklist", by="player")
    pg.fill("#q", "González")
    check("search: accents don't matter", pg.is_visible('#suggest [data-pin="Esther Gonzalez"]') and multi in [c for n in group_names(pg) for c in cards_in_group(pg, n)])
    pg.fill("#q", "Esther")
    pg.click('#suggest [data-pin="Esther Gonzalez"]')
    pg.fill("#q", "")
    pg.dispatch_event("#q", "input")
    check("pinned player, grouped by player: only that player's group shows", group_names(pg) == ["Esther Gonzalez"] and multi in cards_in_group(pg, "Esther Gonzalez"))
    pg.close()

    d = copy.deepcopy(DEMO)
    del d["Teams"]
    pg = demo_page(browser, "checklist", by="team", demo=d)
    cards_in_group(pg, a)
    st = row_style(pg, multi).lower()
    check(f"no Teams table: number boxes don't use the doc's tints ({st})", not any(t.lower() in st for t in tint.values()))
    pg.close()


def national_demo():
    """The sample data as a national-team set, like CONCACAF: accents in a team's and in players' names, a card shared by
    two countries, and teams with nearly the same tint (Canada's and Costa Rica's reds give the same one)."""
    d = copy.deepcopy(DEMO)
    teams = {"Gotham FC": ("Canada", "#D80621", "#F8CED3"), "Washington Spirit": ("Costa Rica", "#CE1126", "#F8CED3"), "Kansas City Current": ("Curaçao", "#002B7F", "#CEDCF8"),
             "Angel City FC": ("Barbados", "#00267F", "#CEDBF8"), "Portland Thorns FC": ("Mexico", "#006847", "#CEF8EB"), "Houston Dash": ("El Salvador", "#0F47AF", "#CEDDF8")}
    players = {"Rose Lavelle": "Cloé Lacasse", "Esther Gonzalez": "Kédie Johnson", "Trinity Rodman": "Inés Navarrete", "Temwa Chawinga": "Nérilia Mondésir", "Sophia Wilson": "Diana Ordóñez", "Kiki Van Zanten": "Ivonne Gutiérrez"}
    swap = lambda text, names: " / ".join(names.get(x, x) for x in text.split(" / "))
    t = d["Teams"]; new = [teams[x] for x in t["Team"]]
    t["Team"], t["Color"], t["Tint"] = ([x[i] for x in new] for i in range(3))
    d["Cards"]["Team"] = [swap(x, {k: v[0] for k, v in teams.items()}) for x in d["Cards"]["Team"]]
    d["Cards"]["Card_Name"] = [swap(x, players) for x in d["Cards"]["Card_Name"]]
    d["Players"]["Player_Name"] = [players.get(x, x) for x in d["Players"]["Player_Name"]]
    return d


def test_national_teams(browser):
    """A national-team set: accented names, a card shared by two countries, and teams whose tints are nearly the same."""
    d = national_demo(); shared = next(i for i, t in zip(d["Cards"]["id"], d["Cards"]["Team"]) if " / " in t)
    pg = demo_page(browser, "checklist", by="team", w=1280, demo=d)
    names = group_names(pg)
    check(f"national teams: one group per country, A–Z, none merged or combined ({names})", names == ["Barbados", "Canada", "Costa Rica", "Curaçao", "El Salvador", "Mexico"])
    check("national teams: the shared card is under both countries", shared in cards_in_group(pg, "Canada") and shared in cards_in_group(pg, "Curaçao"))
    st = row_style(pg, shared).lower()
    check(f"national teams: its number box blends the two ({st})", "gradient" in st and "#f8ced3" in st and "#cedcf8" in st)
    dots = pg.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#rail [data-f="team"]')].map((b) => [b.dataset.v, b.querySelector('.tdot')?.getAttribute('style') || '']))""")
    check(f"national teams: every country has its filter and dot ({dots})", list(dots) == names and all(dots.values()))
    pg.click('#rail [data-f="team"][data-v="Canada"]')
    check("national teams: filtering one doesn't bring in the other with the same tint", group_names(pg) == ["Canada"])
    pg.click("#clear"); pg.click('#rail [data-f="team"][data-v="Curaçao"]')
    check("national teams: an accented team can be filtered, and its chip names it", group_names(pg) == ["Curaçao"] and pg.inner_text("#chips .chip").strip() == "Curaçao")
    pg.click("#clear"); pg.fill("#q", "curacao")
    found = sorted({c for n in group_names(pg) for c in cards_in_group(pg, n)}); want = sorted(i for i, t in zip(d["Cards"]["id"], d["Cards"]["Team"]) if "Curaçao" in t)
    check(f"national teams: typing curacao finds Curaçao's cards ({found})", found == want)
    for typed, player in (("ordonez", "Diana Ordóñez"), ("NÉRILIA", "Nérilia Mondésir")):
        pg.fill("#q", typed); check(f"national teams: typing {typed} offers {player}", pg.is_visible(f'#suggest [data-pin="{player}"]'))
    pg.click('#suggest [data-pin="Nérilia Mondésir"]')
    check("national teams: she can be pinned", pg.is_visible('#chips [data-player="Nérilia Mondésir"]') and shared in [c for n in group_names(pg) for c in cards_in_group(pg, n)])
    pg.click("#clear"); rows = csv_rows(pg)
    check("national teams: the CSV keeps the accents", any("Curaçao" in str(r) for r in rows) and any("Diana Ordóñez" in str(r) for r in rows))
    if not pg.is_visible('[data-gvopen="team:Curaçao"]'): pg.click('.ghead:has-text("Curaçao")')
    pg.click('[data-gvopen="team:Curaçao"]')
    check("national teams: an accented team's page opens, with its players", "Curaçao" in pg.text_content("#gv .wtop h2") and "Nérilia Mondésir" in pg.text_content("#gv"))
    pg.click("#gv [data-gvopen='player:Nérilia Mondésir']")
    check("national teams: and so does an accented player's", "Nérilia Mondésir" in pg.text_content("#gv .wtop h2") and "Curaçao" in pg.text_content("#gv .wtop"))
    pg.close()
    pg = dash_page(browser, w=1280, demo=d)
    check(f"national teams: the Breakdown ranks all six ({[r['name'] for r in dash_rows(pg)]})", sorted(r["name"] for r in dash_rows(pg)) == names)
    pg.close()


# The 16 NWSL club colors and the tints the sandbox's Teams.Tint formula gives them (Nov 2026).
DOC_TINTS = {"#F1B1A5": "#F7D5CE", "#0D2032": "#D2E3F3", "#36E882": "#CEF8E0", "#3AB5E8": "#CEECF8", "#20604E": "#D5F1E9",
             "#000000": "#E0E0E0", "#FF6900": "#F8DFCE", "#62CBC9": "#D5F1F1", "#AB0033": "#F8CEDA", "#61259E": "#E3D2F4",
             "#99242B": "#F4D2D4", "#14002F": "#E0CEF8", "#FC1896": "#F8CEE5", "#2E407A": "#D6DCF0", "#FDB71A": "#F8EBCE",
             "#F3FB00": "#F7F8CE"}


def stored_lists(pg):
    return pg.evaluate("() => JSON.parse(localStorage.getItem('cl:watchlists') || 'null')")


def csv_rows(pg):
    with pg.expect_download() as dl:
        pg.click("#download")
    with open(dl.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_watchlists(browser):
    """Watchlists (owner, Dec 22): lists of players, marked with an icon where they are; a glimpse in Customize; their own tab."""
    pg = demo_page(browser, "checklist", by="team")
    got = pg.evaluate(f"() => Object.fromEntries(Object.keys({json.dumps(DOC_TINTS)}).map((c) => [c, window.__tintOf(c)]))")
    check("tints match the doc's Tint formula for all 16 club colors", got == DOC_TINTS)
    plain = {n: cards_in_group(pg, n) for n in group_names(pg)}
    check("watchlists: without a list there's no filter and no mark", pg.query_selector('[data-f="watch"], .wmark, .wcount') is None)
    pg.click("#custbtn")
    check("watchlists: Customize offers a new list and nothing to switch", pg.is_visible("#wlnew") and pg.query_selector("#wlall, .wg") is None)
    pg.close()

    marks = lambda pg: pg.evaluate("() => Object.fromEntries([...document.querySelectorAll('#list [data-card]')].filter((r) => r.querySelector('.wmark')).map((r) => [r.dataset.card, [...r.querySelectorAll('.wmark')].map((m) => m.title)]))")
    two = {"cl:watchlists": {"on": True, "current": "a", "lists": [
        {"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman", "temwa chawinga"], "on": True},
        {"id": "b", "name": "Forwards", "icon": "bolt", "color": "#2B5C8F", "players": ["Temwa Chawinga", "Alex Morgan"], "on": True}]}}
    pg = demo_page(browser, "checklist", by="team", w=1280, storage=two)
    check("watchlists: every card stays with its real team", {n: cards_in_group(pg, n) for n in group_names(pg)} == plain)
    m = marks(pg)
    check(f"watchlists: watched players' cards carry their lists' icons, and only those ({m})",
          set(m) == {"3", "10", "4", "11", "9", "13"} and m["3"] == ["Favorites"] and m["4"] == ["Favorites", "Forwards"])
    shared = pg.inner_html('[data-card="13"] .who strong')
    check("watchlists: on a shared card the icon follows the watched player", re.search(r"Chawinga<span class=\"wmark\"", shared) is not None and re.search(r"Gonzalez<span class=\"wmark\"", shared) is None)
    check("watchlists: screen readers hear the list's name", ", Favorites" in pg.text_content('[data-card="3"] .who strong'))
    head = pg.inner_text('.ghead[data-gkey="tWashington Spirit"] .wcount [aria-hidden="true"]:not(svg)')
    check(f"watchlists: a group's heading counts its watched cards ({head})", head == "2" and pg.query_selector('.ghead[data-gkey="tGotham FC"] .wcount') is not None)
    pg.click('#rail [data-f="watch"][data-v="a"]')
    check("watchlists: the filter shows only a list's cards", pg.inner_text("#count") == "6 cards")
    pg.click('[data-group="player"]')
    check("watchlists: grouped by player, the filter shows only its players", [n.split(",")[0].strip() for n in group_names(pg)] == ["Temwa Chawinga", "Trinity Rodman"])
    pg.click("#clear"); pg.click('[data-group="subset"]')
    pg.click("#tab-ones"); pg.click("#allgroups") if pg.get_attribute("#allgroups", "data-action") == "expand" else None
    check("watchlists: the 1/1s tab marks them too", pg.query_selector("#list .wmark") is not None)

    # The glimpse in Customize.
    pg.click("#custbtn")
    g = [" ".join(x.inner_text().split()) for x in pg.query_selector_all(".wg")]
    check(f"watchlists: Customize shows each list's players and counts, with nothing to press but its switch and its stripe ({g})", len(g) == 2 and "Trinity Rodman, temwa chawinga 6 cards" in g[0] and "1/1s live" in g[0] and pg.query_selector_all(".wg button") == pg.query_selector_all(".wg .gstripe") or len(pg.query_selector_all(".wg button")) == len(g) and "1 of 2 players in this set" in g[1])
    check("watchlists: lists aren't edited there", pg.query_selector("#ctpanel [data-wlrm], #ctpanel #wlname, #ctpanel input[type=color]") is None)
    pg.click('label:has(#wlon-a)')
    check("watchlists: a list switched off loses its marks and filter, and stays saved", pg.query_selector('.wmark[title="Favorites"], [data-f="watch"][data-v="a"]') is None and stored_lists(pg)["lists"][0]["on"] is False)
    check("watchlists: a stripe's chevron is light on blue", pg.evaluate("() => { const c = getComputedStyle(document.querySelector('.wg .gstripe')); return [c.color, c.backgroundColor]; }") == ["rgb(255, 255, 255)", "rgb(43, 92, 143)"])
    pg.click('label:has(#wlon-a)'); pg.click('label:has(#wlall)')
    check("watchlists: the main switch turns every mark off", pg.query_selector(".wmark") is None and pg.query_selector('[data-f="watch"]') is None)
    pg.click('label:has(#wlall)'); pg.click('label:has(#wlon-a)'); pg.click('.wg [data-gvopen="list:b"]')
    check("watchlists: a list's stripe opens it, behind the tabs, focus on its back link", pg.is_hidden("#ctdrawer") and pg.query_selector('.tab[aria-selected="true"]') is None and pg.inner_text(".wtop h2") == "FORWARDS" and pg.evaluate("() => document.activeElement.id") == "gvback")
    check("watchlists: Watchlists isn't one of the tabs, which stay reachable by keyboard", [t.inner_text().strip().lower() for t in pg.query_selector_all('.navtabs [role="tab"]')] == ["checklist", "1/1s", "breakdown"] and pg.evaluate("() => document.querySelector('#tab-checklist').tabIndex") == 0)
    check("watchlists: the back link names where it was opened from, and returns there", pg.inner_text("#gvback") == "1/1s")
    pg.click("#gvback"); pg.click("#custbtn"); pg.click('label:has(#wlon-a)'); pg.keyboard.press("Escape"); check("watchlists: back on 1/1s", pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.query_selector("#gvback") is None and pg.is_visible("#q"))
    pg.click("#tab-checklist"); check("watchlists: the filters come last, with no button", pg.query_selector_all("#rail .rh")[-1].inner_text().upper() == "WATCHLISTS" and pg.query_selector("#rail .gopen") is None); pg.click("#custbtn"); pg.click(".wg .gstripe >> nth=0"); pg.click('.gvrail [data-wlpick="b"]')
    check("watchlists: Customize opens them from the Checklist too", pg.inner_text(".wtop h2") == "FORWARDS" and pg.inner_text("#gvback") == "Checklist")
    check("watchlists: its page has no search or filters", pg.is_hidden("#q") and pg.is_hidden("#rail"))
    pg.click('.gvrail [data-wlpick="a"]')
    top = " ".join(pg.inner_text(".whead").split())
    check(f"watchlists: the list reads as a team ({top})", "FAVORITES" in top and "2 players 6 cards" in top)
    check("watchlists: each player's cards are listed, open from the start", sorted(cards_in_group(pg, "Trinity Rodman", "#gv")) == [3, 10] and sorted(cards_in_group(pg, "Temwa Chawinga", "#gv")) == [4, 9, 11, 13])
    check("watchlists: her other lists are marked, not the one that's shown", [x.get_attribute("title") for x in pg.query_selector_all(".ghead .wmark")] == ["Forwards"])
    check("watchlists: cards say how their 1/1s stand", "1/1" in pg.inner_text('[data-card="3"] small'))
    pg.click('[data-card="3"]')
    check("watchlists: a card opens to its parallels", pg.is_visible("#cpanel-3"))
    pg.keyboard.press("Escape"); check("watchlists: Escape closes it", pg.query_selector(".cpanel") is None)
    pg.click('[data-gkey="pTrinity Rodman"]'); check("watchlists: a player can be closed", pg.query_selector('#gv [data-card="3"]') is None and pg.query_selector('#gv [data-card="4"]') is not None)

    # Editing.
    pg.click("#wledit")
    pg.fill("#wlname", "Best"); check("watchlists: the name is saved as it's typed", stored_lists(pg)["lists"][0]["name"] == "Best" and "Best" in pg.inner_text(".gvrail"))
    pg.fill("#wlname", "forwards"); pg.press("#wlname", "Enter")
    check("watchlists: another list's name is refused", stored_lists(pg)["lists"][0]["name"] == "Best" and pg.input_value("#wlname") == "Best" and "already a list" in pg.inner_text("#toast"))
    pg.click('[data-wlicon="crown"]'); pg.click('[data-wlcolor="#0F7A55"]')
    l = stored_lists(pg)["lists"][0]
    check("watchlists: icon and color", (l["icon"], l["color"]) == ("crown", "#0F7A55") and pg.evaluate("() => document.activeElement.dataset.wlcolor") == "#0F7A55")
    pg.fill("#wladd", "gonzalez"); pg.press("#wladd", "Enter")
    check("watchlists: text only one player contains adds her", stored_lists(pg)["lists"][0]["players"][-1] == "Esther Gonzalez" and pg.query_selector('[data-gkey="pEsther Gonzalez"]') is not None)
    pg.fill("#wladd", " Sam   Coffey "); pg.click("#wladdgo")
    check("watchlists: a name from outside the set asks first, keeping the text", pg.is_visible("#wlask") and pg.input_value("#wladd") == "Sam Coffey" and len(stored_lists(pg)["lists"][0]["players"]) == 3)
    pg.press("#wladd", "Enter")
    check("watchlists: adding again takes it, set apart", stored_lists(pg)["lists"][0]["players"][-1] == "Sam Coffey" and "away" in pg.get_attribute('[data-wlrm="Sam Coffey"]', "class"))
    pg.fill("#wladd", "sam coffey"); pg.press("#wladd", "Enter"); check("watchlists: the same name twice is caught", "already on" in pg.inner_text("#toast"))
    pg.click('[data-wlrm="Sam Coffey"]'); check("watchlists: a player can be removed", len(stored_lists(pg)["lists"][0]["players"]) == 3)
    code = export_code(pg, "#wlexport") or ""
    check("watchlists: Export copies a WL1 code for that list alone", code.startswith("WL1:") and [x["n"] for x in json.loads(base64.b64decode(code[4:]).decode())["lists"]] == ["Best"])
    pg.click("#wldel"); pg.click("#wlkeep"); check("watchlists: Delete asks first", len(stored_lists(pg)["lists"]) == 2)
    pg.click("#wldel"); pg.click("#wldelyes"); check("watchlists: deleting a list shows one that's left", [x["name"] for x in stored_lists(pg)["lists"]] == ["Forwards"] and pg.inner_text(".wtop h2") == "FORWARDS")
    pg.click("#wledit"); pg.click("#wldel"); pg.click("#wldelyes")
    check("watchlists: deleting the last one goes back to the checklist", pg.query_selector("#gvback") is None and pg.get_attribute("#tab-checklist", "aria-selected") == "true" and pg.is_visible("#q"))
    pg.click("#custbtn"); import_code(pg, code)
    check("watchlists: an imported list comes back whole", [(x["name"], x["icon"], len(x["players"])) for x in stored_lists(pg)["lists"]] == [("Best", "crown", 3)])
    import_code(pg, "CT1:" + base64.b64encode(json.dumps({"teams": [{"n": "Old", "c": "#F08C00", "p": ["Trinity Rodman"]}]}).encode()).decode())
    check("watchlists: a custom team's code imports as a list", stored_lists(pg)["lists"][-1]["name"] == "Old" and stored_lists(pg)["lists"][-1]["icon"] == "star")
    import_code(pg, "WL1:abc"); check("watchlists: a broken code is refused", "Unrecognized code" in pg.inner_text("#toast"))
    pg.click("#ctboxno"); pg.click("#wlnew")
    check("watchlists: New list opens its page on its name", pg.evaluate("() => document.activeElement.id") == "wlname" and pg.input_value("#wlname") == "Watchlist 3" and pg.is_hidden("#ctdrawer"))
    check("watchlists: an empty list says 0 players", "0 players" in pg.evaluate("() => { document.querySelector('#wldone').click(); return document.querySelector('.wtop').innerText.replace(/\\s+/g, ' '); }"))
    pg.close()

    # Custom teams from v13 are copied over; the old key isn't touched.
    old = {"on": True, "teams": [{"id": "t1", "name": "Trinity Squared", "color": "#F08C00", "players": ["Trinity Rodman"]}]}
    pg = demo_page(browser, "checklist", by="team", custom=old)
    pg.click("#custbtn")
    check("watchlists: a custom team from v13 becomes a list with a star", "Trinity Squared" in pg.inner_text(".wg") and "Washington Spirit" in group_names(pg) and pg.query_selector('.ghead .wcount[title="Trinity Squared"]') is not None)
    pg.click('label:has(#wlall)')
    check("watchlists: v13's own custom teams are left alone", pg.evaluate("() => JSON.parse(localStorage.getItem('cl:customTeams'))") == old)
    pg.click('label:has(#wlall)')
    fill = pg.evaluate("() => document.querySelector('.wg .wi').getAttribute('fill')")
    check(f"watchlists: a pale color is darkened to show on white ({fill})", fill != "#F08C00")
    pg.keyboard.press("Escape"); check("watchlists: Escape closes Customize, focus back on its button", pg.is_hidden("#ctdrawer") and pg.evaluate("() => document.activeElement.id") == "custbtn")
    pg.close()

    # The lists' order: one order everywhere.
    pg = demo_page(browser, "checklist", w=1280, storage=two); names = lambda: [x["name"] for x in stored_lists(pg)["lists"]]
    pg.set_viewport_size({"width": 1280, "height": 500})
    check("filters: they scroll with the page, not by themselves", pg.evaluate("() => { const r = document.querySelector('#rail'); return r.scrollHeight === r.clientHeight && r.clientHeight > innerHeight && document.documentElement.scrollHeight >= r.getBoundingClientRect().bottom; }"))
    pg.evaluate("() => scrollTo(0, 300)"); check("filters: scrolling the page moves them", pg.evaluate("() => document.querySelector('#rail').getBoundingClientRect().top < 0"))
    pg.set_viewport_size({"width": 1280, "height": 900}); pg.evaluate("() => scrollTo(0, 0)")
    pg.click("#custbtn"); pg.click(".wg .gstripe >> nth=0")
    check("watchlists: + and Reorder sit beside the heading on their page", [x.get_attribute("title") for x in pg.query_selector_all(".gvrail h2 button")] == ["New list", "Reorder"] and "New list" not in pg.inner_text(".gvrail"))
    pg.click(".gvrail [data-wlsort]")
    check("watchlists: Reorder gives each list its arrows, the ends off", pg.query_selector(".gvrail [data-wlpick]") is None and pg.is_disabled('.gvrail [data-wlid="a"][data-wlmove="-1"]') and pg.is_disabled('.gvrail [data-wlid="b"][data-wlmove="1"]'))
    pg.click('.gvrail [data-wlid="a"][data-wlmove="1"]')
    check("watchlists: a list moves down, and focus stays with it", names() == ["Forwards", "Favorites"] and pg.evaluate("() => [document.activeElement.dataset.wlid, document.activeElement.dataset.wlmove]") == ["a", "-1"] and pg.inner_text(".wtop h2") == "FAVORITES")
    pg.click(".gvrail [data-wlsorted]"); check("watchlists: Done brings the lists back, in the new order", [x.get_attribute("data-wlpick") for x in pg.query_selector_all(".gvrail [data-wlpick]")] == ["b", "a"])
    pg.click("#gvback"); check("watchlists: the filters and the icons after a name follow it", [x.get_attribute("data-v") for x in pg.query_selector_all('#rail [data-f="watch"]')] == ["b", "a"] and marks(pg).get("4", ["Forwards", "Favorites"]) == ["Forwards", "Favorites"])
    pg.click("#custbtn"); check("watchlists: every list has its stripe, in order", pg.evaluate("() => [...document.querySelectorAll('.wg .gstripe')].map((b) => b.dataset.gvopen)") == ["list:b", "list:a"]); pg.click(".wg .gstripe >> nth=0"); check("watchlists: and it opens that one", pg.inner_text(".wtop h2") == "FORWARDS")
    pg.close()

    # The Breakdown: marks, unchanged numbers, the glimpse. The Break tab has no marks.
    pg = dash_page(browser, w=1280); before = dash_rows(pg); pg.close()
    pg = dash_page(browser, w=1280, demo=boxes_demo(), storage=two)
    check("watchlists: the Breakdown marks watched players", pg.query_selector(".tcard .wmark") is not None and "Watchlists" not in pg.inner_text(".navtabs"))
    pg.click("#custbtn"); check("watchlists: Customize has the glimpse there too", len(pg.query_selector_all(".wg")) == 2)
    pg.click(".wg .gstripe >> nth=0"); pg.click('.gvrail [data-wlpick="b"]')
    check("watchlists: a list opens there too, without leaving the page", pg.inner_text(".wtop h2") == "FORWARDS" and pg.inner_text("#gvback") == "Breakdown" and pg.is_hidden("#q") and stored_lists(pg)["current"] == "b")
    pg.click("#gvback"); check("watchlists: back on the Breakdown, on its tab", pg.get_attribute("#tab-breakdown", "aria-selected") == "true" and pg.is_visible(".tcard"))
    pg.close(); pg = dash_page(browser, brk=True, w=1280, demo=boxes_demo(), storage=two); set_boxes(pg, 1, 2)
    check("watchlists: the Break tab has no marks", pg.query_selector("#list .wmark") is None)
    pg.close()
    pg = dash_page(browser, w=1280, storage=two)
    check("watchlists: the Breakdown's numbers don't change", dash_rows(pg) == before)
    pg.close()

    pg = demo_page(browser, "checklist", w=390, storage=two); pg.click("#custbtn"); pg.click(".wg .gstripe >> nth=0")
    check("watchlists: a list's page fits on a phone, its lists above", pg.evaluate("() => document.documentElement.scrollWidth") == 390 and pg.is_visible('.wtabs [data-wlpick="b"]') and pg.is_hidden("#rail"))
    pg.click('.wtabs [data-wlpick="b"]'); pg.click("#wledit")
    small = pg.evaluate("() => [...document.querySelectorAll('.wed button, .wtabs button')].filter((b) => b.getBoundingClientRect().height < 44).map((b) => b.textContent || b.getAttribute('aria-label'))")
    check(f"watchlists: its controls are 44px tall there ({small})", not small)
    check("watchlists: + and Reorder stay in view on a phone", all(x.bounding_box()["x"] + x.bounding_box()["width"] <= 390 for x in pg.query_selector_all(".wtabrow .wgo button")) and len(pg.query_selector_all(".wtabrow .wgo button")) == 2)
    pg.click(".wtabrow [data-wlsort]"); order = lambda: [x["name"] for x in stored_lists(pg)["lists"]]
    small = pg.evaluate("() => [...document.querySelectorAll('.wsort button')].filter((b) => b.getBoundingClientRect().height < 44).length")
    pg.click('.wsort [data-wlid="b"][data-wlmove="-1"]')
    check(f"watchlists: on a phone the lists can be put in order too ({small})", order() == ["Forwards", "Favorites"] and small == 0 and pg.is_hidden(".wtabs") and pg.evaluate("() => document.documentElement.scrollWidth") == 390)
    pg.close()


def test_group_pages(browser):
    """A team, a watchlist and a break's spot share one page (owner, Dec 22), opened by its list icon and left by its back link."""
    if not DASH.exists():
        return
    facts = lambda pg, sel: pg.evaluate("(q) => { const c = document.querySelector(q); return [c.querySelector('.tfig b').textContent, c.querySelector('.tmore').innerText.trim(), ...(c.querySelector('.tfoot') || { innerText: '' }).innerText.split(/ · |\\n/).filter((x) => !x.startsWith('0 '))]; }", sel)
    top = lambda pg: " ".join(pg.inner_text("#gv .whead").split())
    focus = lambda pg, a: pg.evaluate("(a) => document.activeElement.getAttribute(a)", a)

    pg = dash_page(browser, w=1280, demo=boxes_demo())
    teams = pg.evaluate("() => [...document.querySelectorAll('.tcard')].map((c) => c.dataset.group)")
    want = {t: facts(pg, f'.tcard[data-group="{t}"]') for t in teams}
    check("pages: a closed card has no list icon", pg.query_selector("#list [data-gvopen]") is None)
    pg.click(".tmore >> nth=1"); pg.click(".tpanel .gstripe")
    check("pages: an opened team's list icon opens its page, behind the tabs", pg.inner_text(".wtop h2") == teams[1].upper() and pg.inner_text("#gvback") == "Breakdown" and pg.is_hidden(".tcard") and pg.query_selector('.tab[aria-selected="true"]') is None and pg.evaluate("() => document.activeElement.id") == "gvback")
    check("pages: every team is beside it, in the Breakdown's order", pg.evaluate("() => [...document.querySelectorAll('.gvrail [data-gvpick]')].map((b) => b.dataset.gvpick)") == teams)
    wrong = []
    for t in teams:
        pg.click(f'.gvrail [data-gvpick="{t}"]')
        if any(x not in top(pg) for x in want[t]): wrong.append((t, want[t], top(pg)))
    check(f"pages: each team's numbers are its card's ({wrong})", not wrong)
    pg.set_viewport_size({"width": 1280, "height": 300}); pg.evaluate("() => scrollTo(0, 250)")
    check("pages: the teams beside it scroll with the page, not by themselves", pg.evaluate("() => { const r = document.querySelector('.gvrail'); return r.scrollHeight === r.clientHeight && r.getBoundingClientRect().top < 0; }"))
    pg.set_viewport_size({"width": 1280, "height": 900}); pg.evaluate("() => scrollTo(0, 0)")
    pg.click('.gvrail [data-gvpick="Washington Spirit"]')
    check("pages: its players' cards are listed, the team named once", sorted(cards_in_group(pg, "Trinity Rodman", "#gv")) == [3, 10] and "Washington Spirit" not in pg.inner_text("#gv .group"))
    pg.click('#gv [data-card="3"]')
    check("pages: a card opens to its parallels, its 1/1s links", pg.is_visible("#cpanel-3") and pg.query_selector("#gv [data-one]") is not None)
    pg.keyboard.press("Escape"); check("pages: Escape closes the card, not the page", pg.query_selector(".cpanel") is None and pg.is_visible("#gvback"))
    twice = pg.evaluate("() => { const n = {}; for (const b of document.querySelectorAll('#gv [data-card]')) n[b.dataset.card] = (n[b.dataset.card] || 0) + 1; return n; }")
    for t in teams:
        if any(v > 1 for v in twice.values()): break
        pg.click(f'.gvrail [data-gvpick="{t}"]'); twice = pg.evaluate("() => { const n = {}; for (const b of document.querySelectorAll('#gv [data-card]')) n[b.dataset.card] = (n[b.dataset.card] || 0) + 1; return n; }")
    both = [k for k, v in twice.items() if v > 1]
    if both:
        pg.click(f'#gv [data-card="{both[0]}"] >> nth=1')
        check("pages: a card two teammates share opens only where it was clicked", len(pg.query_selector_all("#gv .cpanel")) == 1 and pg.query_selector_all(f'#gv [data-card="{both[0]}"]')[1].get_attribute("aria-expanded") == "true")
        pg.keyboard.press("Escape")
    pg.click("#gvback"); check("pages: back, on the team that was opened", pg.is_visible(".tpanel") and focus(pg, "data-gvopen") == f"team:{teams[1]}")
    pg.click(".tpanel >> xpath=preceding-sibling::article[1] >> .tmore")
    pg.click("#prodrow [data-prodpick] >> nth=1"); t = pg.evaluate("() => document.querySelector('.tcard').dataset.group"); f = facts(pg, ".tcard"); pg.click(".tmore"); pg.click(".tpanel .gstripe")
    check(f"pages: a team follows the Product choice ({f})", all(x in top(pg) for x in f) and "of value in " in top(pg))
    pg.click("#tab-breakdown"); check("pages: the tab it came from closes it too", pg.is_visible(".tcard") and pg.query_selector("#gvback") is None)
    pg.close()

    pg = dash_page(browser, brk=True, w=1280, demo=boxes_demo(), storage={"cl:watchlists": {"on": True, "lists": [{"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman"], "on": True}]}})
    set_boxes(pg, 1, 4); pg.fill("#bnamein", "Friday")
    check("pages: while a break is edited, an opened spot has no list icon", (pg.click(".tmore"), pg.is_visible(".tpanel") and pg.query_selector(".tpanel .gstripe") is None)[1])
    pg.click(".tmore")
    pg.click("#esave")
    for start in (False, True):
        what = "a running break" if start else "a break"
        if start: pg.click("#bstart"); pg.click("#list .ck >> nth=1")
        f = facts(pg, ".tcard"); name = pg.inner_text(".tcard h2"); pg.click(".tmore"); pg.click(".tpanel .gstripe")
        check(f"pages: {what}'s spot opens with its card's numbers ({f})", pg.inner_text(".wtop h2") == name and all(x in top(pg) for x in f) and ("asking $" if start else "cost ") in top(pg))
        check(f"pages: {what}'s name leads back, its spots beside", pg.inner_text("#gvback") == "Friday" and pg.inner_text(".gvrail h2") == ("FOR SALE" if start else "SPOTS") and len(pg.query_selector_all(".gvrail [data-gvpick]")) == 6)
        check(f"pages: no watchlist icons in {what}", pg.query_selector("#gv .wmark") is None)
        if start: check("pages: no selling controls on a spot's page", pg.is_hidden("#rsel") and pg.query_selector("#gv .ck, #gv input") is None)
        pg.click("#gvback"); pg.click(".tmore")
    check("pages: a break's cards leave the card counts to the list", pg.query_selector(".tcard .tfoot") is None)
    check("pages: the spots selected to sell stay selected", pg.is_checked("#list .ck >> nth=1") and pg.is_visible("#rprice"))
    pg.close()

    pg = demo_page(browser, "checklist", by="team", w=1280)
    check("pages: closed team headings have no list icon", pg.query_selector("#list .gstripe") is None)
    pg.click('[data-gkey="tGotham FC"]'); pg.click('[data-gvopen="team:Gotham FC"]')
    check("pages: an opened heading's list icon opens it from the Checklist", pg.inner_text(".wtop h2") == "GOTHAM FC" and pg.inner_text("#gvback") == "Checklist")
    pg.click("#gvback"); check("pages: the Checklist is as it was, that team open", focus(pg, "data-gvopen") == "team:Gotham FC" and len(pg.query_selector_all('#list .ghead[aria-expanded="true"]')) == 1)
    pg.click('[data-gkey="tWashington Spirit"]'); pg.click('[data-gvopen="team:Washington Spirit"]'); pg.click('#gv [data-card="3"]'); one = pg.query_selector("#gv [data-one]")
    one.click(); check("pages: from there a 1/1 opens the 1/1s tab", pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.query_selector("#gvback") is None)
    pg.close()
    for w, page in ((390, dash_page(browser, w=390)), (390, demo_page(browser, "checklist", by="team", w=390))):
        page.click(".tmore, .ghead")
        small = page.evaluate("() => [...document.querySelectorAll('[data-gvopen]')].filter((b) => b.offsetParent && Math.min(b.getBoundingClientRect().height, b.getBoundingClientRect().width) < 43.5).length")
        page.click("[data-gvopen] >> nth=0 >> visible=true"); wide = page.evaluate("() => document.documentElement.scrollWidth")
        check(f"pages: on a phone the list icon is 44px to tap, and the page fits ({small}, {wide})", small == 0 and wide == 390 and page.is_visible(".wtabs"))
        page.close()


def test_player_pages(browser):
    """A page per player, and the design review's fixes (owner, Dec 22)."""
    lists = {"cl:watchlists": {"on": True, "current": "a", "lists": [{"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman"], "on": True}]}}
    head = lambda pg: " ".join(pg.inner_text(".whead").split())
    pg = dash_page(browser, demo=valued_demo(), w=1280, storage={**lists, "cl:view": {"groups": {"breakdown": "player"}, "sortBy": "value"}})
    row = pg.query_selector("#list .prow2"); name = pg.inner_text("#list .prow2 .pn >> nth=0"); share = row.query_selector(".c-val").inner_text().strip(); cards = int(row.query_selector(".c-cards").inner_text())
    side = lambda: pg.evaluate("() => [document.querySelector('.gvrail h2')?.textContent || '', [...document.querySelectorAll('.gvrail .wpickl span')].map((x) => x.textContent)]")
    check("players: a row ends with its chevron, and her name isn't a button", row.query_selector(".c-go button") is not None and row.query_selector(".c-name button") is None)
    row.query_selector(".c-val").click()
    check(f"players: a row opens her page with its own numbers ({head(pg)})", pg.inner_text(".wtop h2").strip().lower() == name.lower() and share in head(pg) and "#1 of" in head(pg) and f"{cards} card" in head(pg))
    check("players: all her cards are there, by kind", len(pg.evaluate("() => [...new Set([...document.querySelectorAll('#gv [data-card]')].map((r) => r.dataset.card))]")) == cards and pg.query_selector_all("#gv .ghead")[0].inner_text().strip().upper().startswith("BASE"))
    check(f"players: from the whole table, only she's on the left ({side()})", side() == ["", [name]])
    check("players: her team is plain text", pg.inner_text(".wsub") != "" and pg.query_selector(".wtop [data-gvopen], .gvrail [data-gvopen]") is None)
    onit = lambda: name in stored_lists(pg)["lists"][0]["players"]; on = onit(); label = pg.inner_text("#wlpick").strip()
    check(f"players: the dropdown says where she is ({label})", label == ("Favorites" if on else "Add to a watchlist"))
    pg.click("#wlpick"); check("players: it lists the watchlists, checked, and New list", pg.evaluate("() => [...document.querySelectorAll('.wlmenu .mi')].map((b) => [b.textContent.trim(), b.getAttribute('aria-checked')])") == [["Favorites", str(on).lower()], ["New list", None]])
    pg.click('[data-wlpickto="a"]')
    check("players: picking a list adds or removes her, and the menu stays open on it", onit() != on and pg.get_attribute('[data-wlpickto="a"]', "aria-checked") == str(not on).lower() and pg.evaluate("() => document.activeElement.dataset.wlpickto") == "a")
    pg.keyboard.press("Enter"); check("players: pressing again puts it back", onit() == on)
    pg.keyboard.press("Escape"); check("players: Escape closes the menu, back on its button", pg.query_selector(".wlmenu") is None and pg.evaluate("() => document.activeElement.id") == "wlpick" and pg.query_selector("#gvback") is not None)
    pg.click("#gvback"); check("players: back on her row", pg.evaluate("() => document.activeElement.dataset.gvopen") == f"player:{name}")
    pg.click('#groupby [data-group="team"]'); pg.click('.tcard[data-group="Kansas City Current"] h2'); check("players: names in an opened team aren't buttons", pg.query_selector(".tpanel .tp button") is None and pg.query_selector(".tpanel .gstripe") is not None)
    pg.click(".tpanel .tp b >> nth=0"); check("players: and pressing one goes nowhere", pg.query_selector("#gvback") is None)
    pg.click(".tpanel .gstripe"); pg.click('#gv [data-gvopen="player:Temwa Chawinga"]')
    check(f"players: from a team, her teammates are on the left under its name ({side()})", side()[0] == "Kansas City Current" and "Croix Bethune" in side()[1] and pg.inner_text("#gvback") == "Kansas City Current")
    pg.click('.gvrail [data-gvpick]:has-text("Croix Bethune")'); check("players: another one keeps the list", pg.inner_text(".wtop h2").strip() == "CROIX BETHUNE" and side()[0] == "Kansas City Current")
    pg.go_back(); pg.wait_for_function("() => document.querySelector('.wtop h2').textContent.trim() === 'Kansas City Current'")
    check("players: looking at a teammate isn't a step", pg.inner_text("#gvback") == "Breakdown"); pg.click("#gvback")
    pg.click('#groupby [data-group="player"]')
    for q in ("temwa", "rodman"): pg.fill("#q", q); pg.press("#q", "ArrowDown"); pg.press("#q", "Enter")
    pg.click('#list .prow2:has-text("Temwa")')
    check(f"players: from a filtered list, its players are on the left with no heading ({side()})", side()[0] == "" and sorted(side()[1]) == ["Temwa Chawinga", "Trinity Rodman"])
    pg.click("#gvback"); pg.click("#clear"); pg.click("#custbtn"); pg.click(".wg .gstripe"); pg.click('#gv [data-gvopen="player:Trinity Rodman"]')
    check(f"players: from a watchlist, that list's players ({side()})", side() == ["Favorites", ["Trinity Rodman"]] and pg.inner_text("#gvback") == "Favorites")
    pg.click("#wlpick"); pg.click('[data-wlpickto=""]')
    check("players: New list starts one with her on it", stored_lists(pg)["lists"][-1]["players"] == ["Trinity Rodman"] and pg.evaluate("() => document.activeElement.id") == "wlname")
    pg.close()

    pg = demo_page(browser, "checklist", by="player", w=390, storage=lists); pg.click("#list .ghead >> nth=0"); pg.click("#list .gstripe"); check("players: on a phone, no row of names for her alone", pg.is_hidden(".wtabs"))
    pg.click("#wlpick"); check("players: on a phone the lists are a sheet, 44px to tap", pg.is_visible(".sheet.wlmenu") and pg.get_attribute("[data-wldone]", "role") == "menuitem" and pg.evaluate("() => [...document.querySelectorAll('.wlmenu button')].every((b) => b.getBoundingClientRect().height >= 44)"))
    pg.click("[data-wldone]"); check("players: Done closes it", pg.query_selector(".wlmenu") is None and pg.evaluate("() => document.documentElement.scrollWidth") == 390)
    pg.close()

    pg = dash_page(browser, w=1280, h=620)
    last = pg.query_selector_all("#list .tcard")[-1]; last.query_selector("h2").click(); pg.wait_for_timeout(600)
    box = pg.query_selector(".tpanel").bounding_box()
    check(f"players: a card opens from anywhere on it, its players in view ({box['y']:.0f}, {box['height']:.0f})", box["y"] >= 0 and box["y"] + box["height"] <= 620)
    pg.close()

    pg = demo_page(browser, "checklist", by="team", w=1280)
    check("few: with every card shown, sections start closed", pg.query_selector('#list .ghead[aria-expanded="true"]') is None)
    pg.fill("#q", "rodman"); pg.press("#q", "ArrowDown"); pg.press("#q", "Enter"); heads = pg.query_selector_all("#list .ghead")
    check("few: a pin that leaves a few cards opens them", len(heads) > 0 and all(x.get_attribute("aria-expanded") == "true" for x in heads) and pg.query_selector("#list [data-card]") is not None)
    pg.click("#list .ghead >> nth=0"); check("few: a section can still be closed", pg.get_attribute("#list .ghead >> nth=0", "aria-expanded") == "false")
    pg.click('#rail [data-f="team"] >> nth=0') if pg.query_selector('#rail [data-f="team"]') else None
    check("few: one Clear all, for pins and filters", len([x for x in pg.query_selector_all("button") if x.is_visible() and x.inner_text().strip() == "Clear all"]) == 1)
    pg.click("#clear"); check("few: it clears both, and the sections close again", pg.is_hidden("#clear") and pg.query_selector("#chips button") is None and pg.query_selector('#list .ghead[aria-expanded="true"]') is None)
    pg.close()


def test_quick_filter(browser):
    """The quick filter beside a list's main numbers, and the legend behind the ? (owner, Dec 22)."""
    pg = dash_page(browser, w=1280)
    pg.click('.tcard[data-group="Kansas City Current"] h2'); pg.click(".tpanel .gstripe")
    ids = lambda: pg.evaluate("() => [...new Set([...document.querySelectorAll('#gv [data-card]')].map((r) => r.dataset.card))]")
    all_, figs = ids(), pg.evaluate("() => [...document.querySelectorAll('.wquick button')].map((b) => [b.dataset.gvfig, +b.querySelector('b').textContent])")
    check(f"filter: one row per kind the team has, none chosen ({figs})", len(figs) > 1 and pg.query_selector('.wf1[aria-pressed="true"]') is None and pg.query_selector(".wstats button") is None)
    for k, n in figs:
        pg.click(f'[data-gvfig="{k}"]'); got = ids()
        check(f"filter: {k} shows only those cards, one filter at a time ({len(got)} of {n})", (len(got) == n if k != "ones" else 0 < len(got) <= n) and set(got) <= set(all_) and len(pg.query_selector_all('.wf1[aria-pressed="true"]')) == 1 and pg.evaluate("() => document.activeElement.dataset.gvfig") == k)
        check(f"filter: {k} leaves the numbers alone and shows no empty players", pg.evaluate("() => [...document.querySelectorAll('.wquick button')].map((b) => [b.dataset.gvfig, +b.querySelector('b').textContent])") == figs and pg.evaluate("() => [...document.querySelectorAll('#gv .group')].every((g) => g.querySelector('[data-card]'))"))
    k = figs[-1][0]; got = ids(); pg.click('#gv [data-gvopen^="player:"] >> nth=0'); check("filter: a player opened from it starts with none", pg.query_selector('.wf1[aria-pressed="true"]') is None)
    pg.click("#gvback"); check("filter: Back brings the team's filter back", pg.get_attribute(f'[data-gvfig="{k}"]', "aria-pressed") == "true" and ids() == got)
    pg.click(f'[data-gvfig="{k}"]'); check("filter: pressing it again shows every card", ids() == all_)
    pg.click(f'[data-gvfig="{k}"]'); pg.click("#gvback"); pg.click('.tpanel .gstripe'); check("filter: a list opened again starts with none", ids() == all_)
    pg.close()
    pg = demo_page(browser, "checklist", by="team", w=390, demo=fotl_demo())
    check("product: on a phone it's one button beside Filters", pg.is_visible("#prodbtn") and pg.is_hidden("#prodrow") and pg.inner_text("#prodbtn").strip() == "All products" and abs(pg.query_selector("#prodbtn").bounding_box()["y"] - pg.query_selector("#fbtn").bounding_box()["y"]) < 1)
    pg.click("#prodbtn"); check("product: it opens a sheet of them, one chosen", pg.is_visible(".sheet.prodmenu") and pg.evaluate("() => [...document.querySelectorAll('.prodmenu .mi')].map((b) => [b.textContent.trim(), b.getAttribute('aria-checked')])") == [["All products", "true"], ["Hobby", "false"], ["Hobby FOTL", "false"]])
    pg.click('.prodmenu [data-prodpick="2"]'); check("product: a choice closes it, back on the button", pg.query_selector(".prodmenu") is None and pg.inner_text("#prodbtn").strip() == "Hobby FOTL" and pg.evaluate("() => document.activeElement.id") == "prodbtn")
    pg.click("#tab-breakdown"); check("product: the Breakdown has it beside View", pg.inner_text("#prodbtn").strip() == "Hobby FOTL" and pg.is_visible("#viewsheet") and len(pg.query_selector_all("#list .tcard")) == 3)
    small = pg.evaluate("() => [...document.querySelectorAll('button, #q')].filter((b) => b.offsetParent && b.getBoundingClientRect().height < 43.5).map((b) => b.id || b.className)")
    check(f"product: controls there are 44px tall ({small})", small == [])
    pg.close()
    pg = dash_page(browser, w=320, storage={"cl:view": {"groups": {"breakdown": "player"}}}); check("table: it fits a 320px phone, inside the margins", pg.evaluate("() => document.documentElement.scrollWidth") == 320 and pg.evaluate("() => document.querySelector('.ptable').getBoundingClientRect().right <= document.querySelector('#q').getBoundingClientRect().right + 1")); pg.close()
    pg = dash_page(browser, w=390); pg.click(".tcard h2 >> nth=0"); pg.click(".tpanel .gstripe")
    check("filter: on a phone the buttons are 44px tall and the page fits", pg.evaluate("() => [...document.querySelectorAll('.wquick button')].every((b) => b.getBoundingClientRect().height >= 44) && document.documentElement.scrollWidth") == 390)
    pg.click("#lgbtn"); box = pg.query_selector("#legend").bounding_box()
    check("legend: on a phone it opens from the bottom", abs(box["y"] + box["height"] - pg.viewport_size["height"]) < 2 and box["x"] == 0 and box["width"] == 390)
    pg.click("#legend .lgx"); check("legend: Close returns to the ?", pg.is_hidden("#legend") and pg.evaluate("() => document.activeElement.id") == "lgbtn")
    pg.close()
    for what, pg in (("the Checklist", demo_page(browser, "checklist", by="team", w=1280, storage={"cl:watchlists": {"on": True, "current": "a", "lists": [{"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman"], "on": True}]}})), ("Break", dash_page(browser, brk=True, demo=boxes_demo()))):
        pg.click("#lgbtn"); names = pg.evaluate("() => [...document.querySelectorAll('#legend li')].map((x) => x.textContent.trim())")
        check(f"legend: {what} lists the icons in use, by name ({names})", all(any(n.endswith(x) for n in names) for x in ("Autograph", "Parallels", "Live", "Pulled")) and "Favorites" not in names and "Custom print run" in names and pg.evaluate("() => [...document.querySelectorAll('#legend li')].every((x) => x.querySelector('.lgi').innerHTML.trim())"))
        pg.keyboard.press("Tab"); check("legend: focus stays in it", pg.evaluate("() => document.activeElement.className") == "lgx")
        pg.keyboard.press("Escape"); check("legend: Escape closes it", pg.is_hidden("#legend") and pg.evaluate("() => document.activeElement.id") == "lgbtn")
        pg.click("#lgbtn"); pg.mouse.click(300, 500); check("legend: a click elsewhere closes it", pg.is_hidden("#legend"))
        pg.close()


def test_steps(browser):
    """The browser's Back and Forward (owner, Dec 22): tabs and lists are steps, inside a frame as in Grist, Break included."""
    if not (WIDGET.parent / "lib/steps.js").exists():
        return
    import http.server, shutil, threading
    site = TMP / "steps"; shutil.rmtree(site, ignore_errors=True); shutil.copytree(WIDGET.parent, site / "w")
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=str(site), **k)
        def log_message(self, *a): pass
    servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) for _ in range(2)]
    for x in servers: threading.Thread(target=x.serve_forever, daemon=True).start()
    top, inner = f"http://127.0.0.1:{servers[0].server_port}", f"http://localhost:{servers[1].server_port}"
    sets = {"years": [{"year": "2026", "sets": [{"name": "Test", "doc": "abc", "url": f"{top}/p/10/?a", "breakdown": f"{top}/p/12/?a"}]}]}
    for n, f in (("10", "index"), ("12", "breakdown")):
        h = site / "w" / f"{f}.html"
        h.write_text(h.read_text().replace(PLUGIN_TAG, f"<script>window.DEMO_DATA={json.dumps(boxes_demo())};window.DEMO_SETS={json.dumps(sets)};window.DEMO_DOC_ID='abc';window.DEMO_DOC_NAME='Test';</script>"))
        (site / "p" / n).mkdir(parents=True); (site / "p" / n / "index.html").write_text(f'<iframe src="{inner}/w/{f}.html" style="width:1240px;height:700px;border:0"></iframe>')
    (site / "start.html").write_text("start")
    pg = browser.new_page(viewport={"width": 1280, "height": 760}); pg.set_default_timeout(5000); pg.on("pageerror", lambda e: page_errors.append(str(e)))
    def frame():
        for _ in range(40):
            f = next((x for x in pg.frames if "/w/" in x.url), None)
            try:
                if f and f.query_selector("#list .group, #gv .group"): return f
            except Exception: pass
            pg.wait_for_timeout(100)
    def at(tries=3):
        pg.wait_for_timeout(400)
        try: return shown()
        except Exception:  # the page was still changing
            if tries: return at(tries - 1)
            raise
    def shown():
        if "start" in pg.url: return "away"
        return frame().evaluate("() => { const w = document.querySelector('.wtop h2'), t = document.querySelector('.tab[aria-selected=\"true\"]'); return w ? w.textContent : t ? t.textContent : ''; }")
    # Run after the call returns: leaving the page would cut the call short.
    def back(): pg.evaluate("() => { setTimeout(() => history.back(), 0); }"); return at()
    def fwd(): pg.evaluate("() => { setTimeout(() => history.forward(), 0); }"); return at()
    pg.goto(top + "/start.html"); pg.goto(top + "/p/10/?a"); f = frame(); pg.wait_for_timeout(300)
    f.click("#tab-breakdown"); f.click(".tmore >> nth=1"); f.click(".tpanel .gstripe"); first = at(); f.click(".gvrail [data-gvpick] >> nth=3"); last = at()
    check(f"back: one press leaves a list, however many teams were looked at ({first}, {last})", first != last and back() == "Breakdown")
    check("back: Forward returns to the last of them", fwd() == last)
    f.click("#gvback"); check("back: the page's own back link is the same step", at() == "Breakdown" and back() == "Checklist" and fwd() == "Breakdown")
    # A 1/1 opened from a list changes the filters; Back brings back the list, and then the page as it was.
    f.fill("#q", "rodman"); f.press("#q", "ArrowDown"); f.press("#q", "Enter"); f.click(".tpanel .gstripe"); f.click('#gv [data-card="3"]'); f.click("#gv [data-one]")
    check("back: from a 1/1, back to the list it was opened from", at() == "1/1s" and back() == "Washington Spirit" and f.is_visible("#cpanel-3"))
    check("back: and then to the Breakdown, with its own pins", back() == "Breakdown" and f.evaluate("() => [...document.querySelectorAll('#chips .chip')].map((x) => x.textContent)") == ["Trinity Rodman"])
    check("back: its steps are still there", back() == "Checklist")
    check("back: no press does nothing: the next leaves the widget", back() == "away")
    fwd()
    f = frame(); f.click("#tab-ones"); pg.reload(); check("back: a reload keeps the tab", at() == "1/1s")
    # A deleted list takes its step with it.
    f = frame(); f.click("#tab-breakdown"); f.click("#custbtn"); f.click("#wlnew"); f.click("#wldel"); f.click("#wldelyes"); check("back: a deleted list leaves no empty step", at() == "Breakdown" and back() == "1/1s")
    f.click("#tab-breakdown"); f.click(".tmore >> nth=5"); y = f.evaluate("() => { scrollTo(0, 200); return scrollY; }"); f.evaluate("() => document.querySelector('.tpanel .gstripe').click()"); at()
    check(f"back: to where the page was scrolled ({y})", back() == "Breakdown" and y > 0 and f.evaluate("() => scrollY") == y)
    pg.close()
    for x in servers: x.shutdown()


def stats_panel(pg, key):
    """Flips a group (by its key, e.g. 'tGotham FC') to its stats, waits out the animation, and returns the panel's text."""
    pg.wait_for_function("() => !document.querySelector('.flip-out, .flip-in')")
    if pg.get_attribute(f'.gstats[data-gstats="{key}"]', "aria-pressed") != "true":
        pg.click(f'.gstats[data-gstats="{key}"]')
    pg.wait_for_selector(f'.group.flipped[data-group="{key}"] .ss-panel')
    pg.wait_for_function("() => !document.querySelector('.flip-out, .flip-in')")
    return pg.inner_text(f'.group.flipped[data-group="{key}"] .ss-panel')


def flip_back(pg, how):
    if how == "button":
        pg.click(".group.flipped .gstats")
    elif how == "back":
        pg.click(".group.flipped .ss-foot [data-gstats]")
    elif how == "escape":
        pg.keyboard.press("Escape")
    elif how == "dimmed":
        pg.mouse.click(30, pg.evaluate("() => { const g = document.querySelector('#list .group:not(.flipped)'); const r = g.getBoundingClientRect(); return r.top + r.height / 2; }"))
    pg.wait_for_function("() => !document.querySelector('.group.flipped') && !document.querySelector('.flip-out, .flip-in')")


def metric(pg, key, m):
    """One row of a flipped group's stats panel (m: autos, hits, live, cards) as a dict of its texts and bar fill."""
    return pg.evaluate("""([key, m]) => {
      const r = document.querySelector(`.group.flipped[data-group="${CSS.escape(key)}"] .ss-row[data-metric="${m}"]`);
      if (!r) return null;
      const t = (s) => { const e = r.querySelector(s); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null; };
      const i = r.querySelector('.ss-meter i'), tick = r.querySelector('.ss-even');
      return { big: t('.ss-big'), rank: t('.ss-rank'), share: t('.ss-share b'), x: t('.ss-x'), count: t('.ss-count'),
               fill: i ? Math.round(parseFloat(i.style.width)) : null,
               tick: tick ? Math.round(100 * (tick.getBoundingClientRect().left + 1 - r.querySelector('.ss-meter').getBoundingClientRect().left) / r.querySelector('.ss-meter').getBoundingClientRect().width) : null };
    }""", [key, m])


def test_stats(browser):
    """Group stats live on the Breakdown's team cards (the checklist's stats flip was dropped, Dec 2026)."""
    for tab, by in [("checklist", "subset"), ("checklist", "team"), ("ones", "team")]:
        pg = demo_page(browser, tab, by=by)
        check(f"{tab} by {by}: no stats buttons on the checklist", pg.query_selector(".gstats, .ss-panel") is None)
        pg.close()

    pg = dash_page(browser)
    foot = pg.inner_text('#list .tcard[data-group="Kansas City Current"] .tfoot')
    check(f"team card footer: cards, autos, case hits and live 1/1s ({foot!r})",
          foot.splitlines() == ["4 cards · 1 auto · 0 case hits", "4 of 4 1/1s live"])
    pull = pg.inner_text('#list .tcard[data-group="Gotham FC"] .tfoot').splitlines()[-1]
    check(f"team card footer: pulled and off-market 1/1s aren't live ({pull})", pull == "2 of 4 1/1s live")
    check("team card: its top three players", 1 <= len(pg.query_selector_all('#list .tcard[data-group="Kansas City Current"] .ttop .tp')) <= 3)
    pg.close()



def open_sections(pg):
    return [b.get_attribute("data-sec") for b in pg.query_selector_all(".menu .msec, .sheet .msec") if b.get_attribute("aria-expanded") == "true"]


def visible_sets(pg):
    return [a.inner_text().split("\n")[0] for a in pg.query_selector_all(".menu .mi.si, .sheet .mi.si") if a.is_visible()]


def test_set_switcher(browser):
    all_sets = [x for y in SETS["years"] for x in y["sets"]]
    featured = [x["name"] for x in sorted((x for x in all_sets if x.get("featured")), key=lambda x: -x.get("order", float("-inf")))][:3]
    pg = demo_page(browser, h=640)
    check("listed doc: set name as the title, with subtitle",
          pg.text_content("#setbtn").strip() == "Prizm Black" and pg.text_content(".setsub") == "2026 Panini · NWSL"
          and pg.evaluate("() => document.querySelector('.setsub').getBoundingClientRect().bottom <= document.querySelector('#setbtn').getBoundingClientRect().top + 2"))
    pg.click("#setbtn")
    secs = [b.get_attribute("data-sec") for b in pg.query_selector_all(".menu .msec")]
    check(f"sections are Featured then each year {secs}", secs == ["featured"] + [f"y:{y['year']}" for y in SETS["years"]])
    check("Featured starts open, years closed", open_sections(pg) == ["featured"] and visible_sets(pg) == featured)
    check("current set is focused when the menu opens", pg.evaluate("() => document.activeElement.getAttribute('aria-current')") == "page")
    pg.click('.menu .msec[data-sec="y:2026"]')
    check("opening a year closes Featured", open_sections(pg) == ["y:2026"] and visible_sets(pg) == [x["name"] for x in SETS["years"][0]["sets"]])
    check("the menu stays open while switching sections", pg.query_selector(".menu"))
    pg.click('.menu .msec[data-sec="y:2026"]')
    check("clicking the open section closes it", open_sections(pg) == [] and visible_sets(pg) == [])
    pg.click('.menu .msec[data-sec="featured"]')
    check("reopening Featured", open_sections(pg) == ["featured"])
    check("current set marked in each section it appears in", len(pg.query_selector_all('.menu [aria-current="page"]')) == 2)
    links = pg.eval_on_selector_all(".menu a.mi", "els => els.map(a => [a.getAttribute('href'), a.target])")
    check("set links open in the same tab with style=singlePage", links and all(l[1] == "_top" and "style=singlePage" in l[0] for l in links))
    # Arrow keys only visit what's showing: 3 featured sets, then the section buttons.
    order = []
    for _ in range(6):
        pg.keyboard.press("ArrowDown")
        order.append(pg.evaluate("() => document.activeElement.dataset.sec || document.activeElement.innerText.split('\\n')[0]"))
    check(f"arrow keys skip sets in closed sections {order}", "y:2026" in order and order.count("featured") == 1 and len(set(order)) == 5)
    pg.keyboard.press("Escape")
    check("Escape closes the set menu", not pg.query_selector(".menu"))
    pg.close()

    soon = {"years": [{"year": "2026", "sets": [all_sets[0], {"name": "Coming Soon...", "sub": "2026 Parkside - CONCACAF", "featured": True}]}]}
    pg = demo_page(browser, sets=soon)
    pg.click("#setbtn")
    check("an entry without a url isn't listed",
          pg.query_selector('.menu .mi.si:has-text("Coming Soon...")') is None and pg.query_selector('.menu .mi.si') is not None)
    pg.close()

    pg = demo_page(browser, w=390, h=760)
    pg.click("#setbtn")
    check("[phone] set menu opens as a bottom sheet with Featured open", pg.query_selector(".sheet.setmenu") and open_sections(pg) == ["featured"])
    pg.click('.sheet .msec[data-sec="y:2026"]')
    check("[phone] tapping a year switches sections", open_sections(pg) == ["y:2026"])
    pg.close()

    many = {"years": [{"year": "2026", "sets": [dict(x, featured=True) for x in all_sets] + [dict(all_sets[0], name="Extra", doc="x", featured=True)]}]}
    pg = demo_page(browser, sets=many)
    pg.click("#setbtn")
    check("Featured shows at most three", len(pg.query_selector_all("#msec-0 .mi.si")) == 3)
    pg.close()
    # Order comes from the `order` numbers, not file position; sets without one go last.
    # Years list lowest first; Featured lists highest first and keeps the three highest.
    base = {k: v for k, v in all_sets[0].items() if k not in ("order", "featured")}
    shuffled = {"years": [{"year": "2026", "sets": [
        dict(base, name="C", doc="c", order=30, featured=True), dict(base, name="Unnumbered", doc="u", featured=True),
        dict(base, name="A", doc="a", order=10, featured=True), dict(base, name="D", doc="d", order=40, featured=True),
        dict(base, name="B", doc="b", order=20)]}]}
    pg = demo_page(browser, sets=shuffled)
    pg.click("#setbtn")
    check("Featured lists the three highest-numbered featured sets, highest first", visible_sets(pg) == ["D", "C", "A"])
    pg.click('.menu .msec[data-sec="y:2026"]')
    check("a year lists its sets by order, unnumbered last", visible_sets(pg) == ["A", "B", "C", "D", "Unnumbered"])
    pg.close()
    none = {"years": [{"year": "2026", "sets": [{k: v for k, v in x.items() if k != "featured"} for x in all_sets]}, {"year": "2025", "sets": [dict(all_sets[0], name="Old set", doc="old", featured=False)]}]}
    pg = demo_page(browser, sets=none)
    pg.click("#setbtn")
    check("no featured sets: no Featured section, all years closed",
          [b.get_attribute("data-sec") for b in pg.query_selector_all(".menu .msec")] == ["y:2026", "y:2025"] and open_sections(pg) == [])
    pg.close()

    pg = demo_page(browser, doc="9Abbfx43q1qkGw3t1Qm9BL", name="Checklist Sandbox")
    check("unlisted doc: its own name as the title, nothing marked",
          pg.text_content("#setbtn").strip() == "Checklist Sandbox" and (pg.click("#setbtn") or not pg.query_selector(".menu [aria-current]")))
    pg.close()
    pg = demo_page(browser, sets=None)
    check("no sets.json: plain title, no menu", pg.query_selector("h1.setbtn") and not pg.query_selector("#setbtn"))
    pg.close()


def test_navigation(browser):
    """The header band: the set menu, and the tabs, which link the Checklist's page and Break's; switching sets keeps the page."""
    BD = "https://docs.getgrist.com/pCMKPajFwTiu/2026-Panini-Prizm-Black-NWSL/p/12?style=singlePage"
    CL = "https://docs.getgrist.com/pCMKPajFwTiu/2026-Panini-Prizm-Black-NWSL/p/10?style=singlePage"
    tabs = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab')].filter((t) => !t.hidden).map((t) => [t.textContent, t.getAttribute('aria-selected')])")
    pg = demo_page(browser)
    check(f"checklist: tabs Checklist (current), 1/1s and Breakdown ({tabs(pg)})",
          tabs(pg) == [["Checklist", "true"], ["1/1s", "false"], ["Breakdown", "false"]] and pg.text_content("#setbtn").strip() == "Prizm Black")
    check("no Break link", pg.query_selector("#tab-go-break") is None)
    pg.close()

    pg = demo_page(browser, demo=boxes_demo())
    check(f"with public box prices, still no Break link ({tabs(pg)})", [t for t, _ in tabs(pg)] == ["Checklist", "1/1s", "Breakdown"])
    pg.close()

    pg = demo_page(browser, w=390, h=760)
    check("[phone] the tabs and the set name fit the screen",
          pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab:not([hidden]), #setbtn, #custbtn')].every((e) => e.getBoundingClientRect().right <= innerWidth)"))
    pg.close()

    # From Break, a set with that page opens there; one without opens on its Checklist.
    sets = json.loads(json.dumps(SETS))
    crown = next(x for y in sets["years"] for x in y["sets"] if x["name"] == "Crown Royale")
    crown["breakdown"] = crown["url"].replace("/p/10", "/p/12")
    next(x for y in sets["years"] for x in y["sets"] if x["name"] == "Prizm Black").pop("breakdown", None)  # one set without a Breakdown
    pg = dash_page(browser, brk=True, demo=boxes_demo(), sets=sets)
    check(f"break: Checklist, 1/1s and Breakdown link back, Break is current ({tabs(pg)})",
          tabs(pg) == [["Checklist", None], ["1/1s", None], ["Breakdown", None], ["Break", "true"]] and pg.get_attribute("#tab-go-breakdown", "href") == CL
          and pg.get_attribute("#tab-go-checklist", "href") == CL and pg.get_attribute("#tab-go-ones", "href") == CL)
    pg.click("#setbtn")
    hrefs = dict(pg.eval_on_selector_all(".menu.setmenu a.mi", "els => els.map(a => [a.querySelector('b').textContent, a.getAttribute('href')])"))
    check("switching sets from Break keeps the page where the set has one", hrefs.get("Crown Royale") == crown["breakdown"])
    check("…and opens the set's Checklist where it doesn't", hrefs.get("Prizm Black", "").endswith("/p/10?style=singlePage"))
    pg.close()

    pg = demo_page(browser, sets=sets)
    pg.click("#setbtn")
    hrefs = dict(pg.eval_on_selector_all(".menu.setmenu a.mi", "els => els.map(a => [a.querySelector('b').textContent, a.getAttribute('href')])"))
    check("from the Checklist, sets open on their Checklist", hrefs.get("Crown Royale") == crown["url"])
    pg.close()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def test_in_grist_frame(browser):
    """Inside an iframe with a stand-in Grist API: the doc's title must come from the REST API, never the doc ID."""
    site = TMP / "site"
    (site / "widgets/w").mkdir(parents=True, exist_ok=True)
    (site / "sets.json").write_text(json.dumps(SETS))
    if (WIDGET.parent / "lib").is_dir():
        shutil.copytree(WIDGET.parent / "lib", site / "widgets/w/lib", dirs_exist_ok=True)
    # Served over http, as Grist serves the widget: a file:// page can't fetch sets.json.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # Grist's address holds the doc's short id for some visitors: 12 characters of the full one that sets.json lists.
    for api_ok, doc, short, want in ((True, "9Abbfx43q1qkGw3t1Qm9BL", False, "Checklist Sandbox"),
                                     (False, "9Abbfx43q1qkGw3t1Qm9BL", False, "Checklists"),
                                     (False, "pCMKPajFwTiuzyVLySNiMT", False, "Prizm Black"),
                                     (True, "pCMKPajFwTiuzyVLySNiMT", True, "Prizm Black"),
                                     (False, "pCMKPajFwTiuzyVLySNiMT", True, "Prizm Black"),
                                     (True, "9Abbfx43q1qkGw3t1Qm9BL", True, "Checklist Sandbox")):
        stub = f"""<script>
        const DATA = {json.dumps(DEMO)}, DOC = {json.dumps(doc)}, AT = {json.dumps(doc[:12] if short else doc)}, API_OK = {json.dumps(api_ok)};
        window.grist = {{ ready() {{}}, onRecords() {{}}, docApi: {{
          fetchTable: async (t) => {{
            if (t === '_grist_Views') return {{ id: [10, 12, 3], name: ['Checklist', 'Breakdown', 'Cards'] }};
            if (t === '_grist_Pages') return {{ id: [1, 2, 3], viewRef: [10, 12, 3] }};
            if (!DATA[t]) throw new Error('no table ' + t); return DATA[t]; }},
          getAccessToken: async () => ({{ token: 'tok', baseUrl: 'https://docs.example.com/api/docs/' + AT }}),
          getDocName: async () => DOC, applyUserActions: async () => {{}} }} }};
        const realFetch = window.fetch;
        window.fetch = (u, o) => String(u).startsWith('https://docs.example.com/api/docs/')
          ? Promise.resolve(API_OK ? new Response(JSON.stringify({{ id: DOC, name: 'Checklist Sandbox', urlId: DOC.slice(0, 12) }})) : new Response('denied', {{ status: 403 }}))
          : realFetch(u, o);
        </script>"""
        (site / "widgets/w/index.html").write_text(WIDGET.read_text().replace(PLUGIN_TAG, stub))
        (site / "host.html").write_text('<iframe src="widgets/w/index.html" style="width:760px;height:500px;border:0"></iframe>')
        pg = browser.new_page()
        pg.set_default_timeout(5000)
        pg.on("pageerror", lambda e: page_errors.append(str(e)))
        pg.goto(f"http://127.0.0.1:{server.server_port}/host.html")
        pg.wait_for_timeout(700)
        frame = pg.frames[1]
        head = frame.query_selector("#sethead:not([hidden]) .setbtn")
        title = head.text_content().strip() if head else None
        check(f"in Grist (API {'ok' if api_ok else 'refused'}, {'short' if short else 'full'} id {doc[:6]}…): title {title!r}", title == want)
        if short and want == "Prizm Black":
            sub = frame.query_selector("#sethead .setsub")
            frame.click("#setbtn")
            here = frame.eval_on_selector_all('.menu.setmenu a.mi[aria-current="page"] b', "els => [...new Set(els.map((e) => e.textContent))]")
            check(f"in Grist, short id: the set's subtitle shows, it's marked in the set menu, and its full id is used ({here})",
                  sub is not None and sub.text_content() == "2026 Panini · NWSL" and here == [want] and frame.evaluate("() => Nav.docId()") == doc)
        if api_ok and not short:
            check("in Grist: the shared stats file loads from beside the widget", frame.evaluate("() => !!window.SetStats"))
            check("in Grist: no Break link", frame.query_selector("#tab-go-break") is None)
        pg.close()
    server.shutdown()


def test_sticky_and_back_to_top(browser, w):
    """The search box and filter chips stay in view while the tabs and the rest scroll away; Back to top returns."""
    pg = demo_page(browser, tab="checklist", by="subset", w=w, h=420)
    expand_all(pg)  # Expand all, so the page is long enough to scroll
    pg.wait_for_timeout(100)
    check(f"{w}px: page is taller than the screen once expanded", pg.evaluate("document.documentElement.scrollHeight > innerHeight * 2"))
    check(f"{w}px: footer with Back to top shows", pg.is_visible("#foot #totop"))
    check(f"{w}px: floating button hidden at the top", not pg.evaluate("document.querySelector('#fab').classList.contains('show')"))
    pg.evaluate("window.scrollTo(0, 600)")
    pg.wait_for_timeout(250)
    tops = pg.evaluate("""() => Object.fromEntries(['#toolbar', '#q', '#activebar', '.band', '.summary'].map((s) =>
      [s, document.querySelector(s).getBoundingClientRect().top]))""")
    check(f"{w}px: toolbar pinned to the top after scrolling", abs(tops["#toolbar"]) < 1)
    check(f"{w}px: search box and filter chips in view", 0 <= tops["#q"] < 60 and 0 <= tops["#activebar"] < 110)
    check(f"{w}px: the header band and summary scrolled away", tops[".band"] < -40 and tops[".summary"] < 0)
    check(f"{w}px: toolbar shows its stuck shadow", pg.evaluate("document.querySelector('#toolbar').classList.contains('stuck')"))
    check(f"{w}px: floating Back to top shows after scrolling", pg.evaluate("document.querySelector('#fab').classList.contains('show')"))
    y_before = pg.evaluate("window.scrollY")
    pg.click("#fbtn")
    box = pg.evaluate("(() => { const r = document.querySelector('#filters').getBoundingClientRect(); return [r.top, r.bottom]; })()")
    check(f"{w}px: the Filters sheet opens in view while scrolled ({box})", 0 <= box[0] < 420 and box[1] <= 421)
    pg.click("#filters [data-fdone]")
    pg.wait_for_timeout(100)
    check(f"{w}px: closing the filters panel leaves the list where it was", abs(pg.evaluate("window.scrollY") - y_before) < 2)
    pg.click("#fab")
    pg.wait_for_function("window.scrollY === 0", timeout=3000)
    check(f"{w}px: floating button scrolls back to the top", pg.evaluate("window.scrollY") == 0)
    pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg.wait_for_timeout(250)
    check(f"{w}px: floating button hides when the footer is in view", not pg.evaluate("document.querySelector('#fab').classList.contains('show')"))
    pg.focus("#totop")
    pg.keyboard.press("Enter")
    pg.wait_for_function("window.scrollY === 0", timeout=3000)
    check(f"{w}px: footer button by keyboard returns to the top and focuses the tab",
          pg.evaluate("document.activeElement.matches('.tab[aria-selected=\"true\"]')"))
    expand_all(pg)  # Collapse all: the short page has no footer
    pg.wait_for_timeout(100)
    short = pg.evaluate("document.documentElement.scrollHeight <= innerHeight + 4")
    check(f"{w}px: footer hidden when the page fits on screen", (not short) or pg.is_hidden("#foot"))
    pg.close()


def test_sticky_headings(browser):
    """An open section's heading stays under the toolbar until the section has scrolled away (#111)."""
    # From the top of the page to its end, in steps: the first section on screen below the toolbar has its heading in view.
    walk = """async () => {
        const bad = [], bar = document.querySelector('#toolbar'); let held = 0;
        for (let y = 0; y < document.documentElement.scrollHeight - innerHeight; y += 37) {
          scrollTo(0, y); await new Promise((f) => requestAnimationFrame(f));
          const under = bar.getBoundingClientRect().bottom;
          const g = [...document.querySelectorAll('#list .group')].find((x) => x.getBoundingClientRect().bottom > under + 1), h = g.querySelector('.ghwrap').getBoundingClientRect(), box = g.getBoundingClientRect();
          if (bar.classList.contains('stuck') && box.top < under - 1 && box.bottom > under + h.height) {
            held++;
            const at = document.elementFromPoint(h.left + 60, h.top + h.height / 2);
            if (Math.abs(h.top - under) > 1 || !at || !at.closest('.ghead')) bad.push([y, Math.round(h.top - under)]);
          }
        }
        return [held, bad]; }"""
    for w, h in ((1280, 420), (390, 560), (320, 560)):
        for tab, by in ((t, b) for t in ("checklist", "ones") for b in ("subset", "team", "player")):
            pg = demo_page(browser, tab, by=by, w=w, h=h); expand_all(pg)
            held, bad = pg.evaluate(walk)
            check(f"sticky heading: {tab} by {by} at {w}px, held at {held} stops ({bad[:3]})", held > 3 and not bad)
            pg.close()
    for w in (1280, 390):
        pg = demo_page(browser, "checklist", by="subset", w=w, h=420); expand_all(pg)
        ids = pg.evaluate("() => [...document.querySelector('#list .group').querySelectorAll('[data-card]')].map((b) => b.dataset.card)")
        pg.click(f'[data-card="{ids[1]}"]'); held, bad = pg.evaluate(walk)
        check(f"sticky heading: it stays through a section split by an opened card, at {w}px ({held}, {bad[:3]})", held > 3 and not bad and pg.locator("#list .cpanel").count() == 1)
        pg.keyboard.press("Escape")
        # Tab to a card above the ones on screen: it stops below the heading.
        pg.evaluate("(id) => document.querySelector(`[data-card=\"${id}\"]`).focus({ preventScroll: true })", ids[4]); pg.evaluate("() => scrollBy(0, document.activeElement.getBoundingClientRect().top - 200)")
        for _ in range(3): pg.keyboard.press("Shift+Tab")
        check(f"sticky heading: a card reached with the keyboard isn't behind it, at {w}px", pg.evaluate("() => document.activeElement.getBoundingClientRect().top >= document.activeElement.closest('.group').querySelector('.ghwrap').getBoundingClientRect().bottom - 1"))
        # Closing it from there leaves the list at that section.
        pg.evaluate("() => { const g = document.querySelector('#list .group'); scrollTo(0, scrollY + g.getBoundingClientRect().bottom - 300); }"); pg.wait_for_timeout(100)
        key = pg.get_attribute("#list .ghead", "data-gkey"); pg.click("#list .ghead"); pg.wait_for_timeout(100)
        got = pg.evaluate("(k) => { const b = document.querySelector(`#list [data-gkey=\"${k}\"]`), r = b.getBoundingClientRect(); return [b.getAttribute('aria-expanded'), Math.round(r.top - document.querySelector('#toolbar').getBoundingClientRect().bottom), document.activeElement === b]; }", key)
        check(f"sticky heading: it closes the section and stays in view, with the focus, at {w}px ({got})", got[0] == "false" and 0 <= got[1] < 200 and got[2])
        pg.close()
    pg = demo_page(browser, "checklist", by="team", w=390, h=420); expand_all(pg)
    pg.evaluate("() => { const g = document.querySelector('#list .group'); scrollTo(0, scrollY + g.getBoundingClientRect().bottom - 260); }"); pg.wait_for_timeout(100)
    name = pg.text_content("#list .ghead .gt"); pg.click("#list .gstripe")
    check(f"sticky heading: its stripe still opens the page ({name})", name in pg.text_content("#gv .wtop h2"))
    pg.close()

    # The pages of a team, a player and a watchlist: their headings are held at the top of the window.
    walk_gv = """async () => {
        const bad = []; let held = 0;
        for (let y = 0; y < document.documentElement.scrollHeight - innerHeight; y += 13) {
          scrollTo(0, y); await new Promise((f) => requestAnimationFrame(f));
          for (const g of document.querySelectorAll('#gv .group')) {
            const h = g.querySelector('.ghwrap')?.getBoundingClientRect(), box = g.getBoundingClientRect();
            if (!h || !g.querySelector('.gpart') || box.top >= -1 || box.bottom <= h.height) continue;
            held++;
            const at = document.elementFromPoint(h.left + 60, h.top + h.height / 2);
            if (Math.abs(h.top) > 1 || !at || !at.closest('.ghead')) bad.push([y, Math.round(h.top)]);
          }
        }
        return [held, bad]; }"""
    wl = {"cl:watchlists": {"on": True, "current": "a", "lists": [{"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman", "Rose Lavelle", "Esther Gonzalez"], "on": True}]}}
    for w in (1280, 390, 320):
        pg = demo_page(browser, "checklist", by="team", w=w, h=300)
        if not pg.is_visible('[data-gvopen="team:Gotham FC"]'): pg.click('.ghead:has-text("Gotham FC")')
        pg.click('[data-gvopen="team:Gotham FC"]'); held, bad = pg.evaluate(walk_gv)
        check(f"sticky heading: held at the top of a team's page at {w}px ({held}, {bad[:3]})", held > 3 and not bad)
        pg.evaluate("() => scrollTo(0, 0)"); pg.locator("#gv .group [data-gcard], #gv .group [data-card]").first.click(); held, bad = pg.evaluate(walk_gv)
        check(f"sticky heading: and through a section split by an opened card ({held}, {bad[:3]})", held > 3 and not bad and pg.locator("#gv .cpanel").count() == 1)
        pg.keyboard.press("Escape")
        pg.evaluate("() => { const g = [...document.querySelectorAll('#gv .group')].sort((a, b) => b.offsetHeight - a.offsetHeight)[0]; g.dataset.t = 1; scrollTo(0, scrollY + g.getBoundingClientRect().top + 40); }"); pg.wait_for_timeout(100)
        head = pg.locator("#gv .group[data-t] .ghead"); key = head.get_attribute("data-gkey"); at = head.evaluate("(b) => Math.round(b.getBoundingClientRect().top)"); head.click(); pg.wait_for_timeout(100)
        got = pg.evaluate("(k) => { const b = document.querySelector(`#gv [data-gkey=\"${k}\"]`), r = b.getBoundingClientRect(); return [b.getAttribute('aria-expanded'), r.top >= 0 && r.bottom <= innerHeight, document.activeElement === b]; }", key)
        check(f"sticky heading: closing a player there keeps her in view, with the focus, at {w}px (was at {at}, {got})", at == 0 and got == ["false", True, True])
        pg.close()
        for what, link in (("a player's", "#gv .gstripe"), ("a watchlist's", '.wg [data-gvopen="list:a"]')):
            pg = demo_page(browser, "checklist", by="team", w=w, h=300, storage=wl)
            if what == "a player's":
                if not pg.is_visible('[data-gvopen="team:Gotham FC"]'): pg.click('.ghead:has-text("Gotham FC")')
                pg.click('[data-gvopen="team:Gotham FC"]')
            else: pg.click("#custbtn")
            pg.locator(link).first.click(); held, bad = pg.evaluate(walk_gv)
            check(f"sticky heading: held at the top of {what} page at {w}px ({held}, {bad[:3]})", held > 0 and not bad)
            pg.close()


def main():
    print(f"Testing {WIDGET.relative_to(ROOT)}")
    with sync_playwright() as pw:
        chrome = os.environ.get("CHROME_PATH")
        browser = pw.chromium.launch(executable_path=chrome or None, args=["--allow-file-access-from-files"])
        # A step that can't find what it needs fails its whole group instead of stopping the run.
        groups = [(f"checklist and 1/1s at {w}px", test_checklist_and_ones, (w,)) for w in (760, 390)] + [
            ("doc without Off_Market", test_without_off_market, ()),
            ("team shading and multi-team cards", test_teams, ()),
            ("national teams", test_national_teams, ()),
            ("watchlists", test_watchlists, ()),
            ("pages of teams, lists and spots", test_group_pages, ()),
            ("player pages", test_player_pages, ()),
            ("quick filter and legend", test_quick_filter, ()),
            ("back and forward", test_steps, ()),
            ("team and player stats", test_stats, ()),
            ("dashboard", test_dashboard, ()),
            ("card-type badges", test_type_badges, ()),
            ("player table", test_player_table, ()),
            ("accessibility review fixes", test_accessibility, ()),
            ("player value", test_value, ()),
            ("break tab", test_break, ()),
            ("saved break", test_saved_break, ()),
            ("custom spots", test_spots, ()),
            ("running a break", test_runs, ()),
            ("shared view", test_shared_view, ()),
            ("quick wins", test_quick_wins, ()),
            ("remaining review fixes", test_remaining, ()),
            ("row style and View sheet", test_row_and_sheet, ()),
            ("card sequence", test_sequence, ()),
            ("1/1 bonus", test_one_of_one_bonus, ()),
            ("box facts", test_box_facts, ()),
            ("value from boxes", test_value_from_boxes, ()),
            ("site text", test_text, ()),
            ("navigation", test_navigation, ()),
            ("set switcher", test_set_switcher, ())] + [
            (f"sticky toolbar and back to top at {w}px", test_sticky_and_back_to_top, (w,)) for w in (760, 390)] + [
            ("sticky section headings", test_sticky_headings, ()),
            ("inside a Grist frame", test_in_grist_frame, ())]
        for label, fn, args in groups:
            try:
                fn(browser, *args)
            except Exception as e:
                check(f"{label}: stopped early ({type(e).__name__}: {str(e).splitlines()[0]})", False)
        browser.close()
    for e in page_errors:
        print("PAGE ERROR " + e)
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not page_errors else 1)


if __name__ == "__main__":
    main()
