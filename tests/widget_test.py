"""Headless browser tests for the checklist widget.

Usage:
    python3 tests/widget_test.py [widget folder]     # default: widgets/dev

Loads the widget with sample data (tests/fixtures/demo.json) in demo mode, plus once inside an iframe with a
stand-in for the Grist plugin API, and checks layout, the status menu (including the Pulls changes it makes), the
Status filter, the set switcher and its fallbacks, at desktop and phone widths.

Needs Playwright for Python (pip install playwright, then: python3 -m playwright install chromium).
Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
Runs one group of checks per processor at a time; JOBS=1 runs them one by one.
Exits non-zero if any check fails or the page throws an error.
"""
import base64
import concurrent.futures
import contextlib
import copy
import csv
import functools
import http.server
import io
import json
import multiprocessing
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
sys.path.insert(0, str(ROOT / "scripts"))
import versions  # noqa: E402
# The shared navigation it loads (nav/): the one versions.json gives this folder.
# What it loads from elsewhere: the folder its script tags name, and the one that versions.json gives it.
PARTS = {f"{m[3]}/{m[4]}": ROOT / m[3] / versions.entry(f"widgets/{WIDGET.parent.name}")[m[3]] for m in versions.LOADS.finditer(WIDGET.read_text())}


def from_files(page):
    """The page with those folders as file addresses."""
    for asked, folder in PARTS.items():
        page = page.replace(f'src="../../{asked}/', f'src="{folder.as_uri()}/')
    return page


def copy_parts(site):
    for asked, folder in PARTS.items():
        shutil.copytree(folder, site / asked, dirs_exist_ok=True)


NAV = re.search(r'src="\.\./\.\./(nav/(\w+))/nav\.js"', WIDGET.read_text())
NAV_DIR = NAV and ROOT / "nav" / versions.entry(f"widgets/{WIDGET.parent.name}")["nav"]
DEMO = json.loads((ROOT / "tests/fixtures/demo.json").read_text())
SETS = json.loads((ROOT / "sets.json").read_text())
# The label of the tab that ranks teams and players: Breakdown up to v17, which is still tested with each navigation release.
VERSION = re.fullmatch(r"v(\d+)", WIDGET.parent.name)
RANKINGS = "Breakdown" if VERSION and int(VERSION[1]) <= 17 else "Rankings"
# Up to v19 a gear button opened Customize: the watchlists, their switches and Import. Since then they're on the Watchlists page.
MENU = "Watch.openMenu(" in WIDGET.read_text()  # after v20: the row's button opens a menu of them
GEAR = "id: 'custbtn'" in WIDGET.read_text()
ALL_SETS = "Index" if "label: 'Index'" in WIDGET.read_text() else "All checklists"  # the set menu's last item, renamed after v22
_view = next((d / "view.js" for d in PARTS.values() if (d / "view.js").is_file()), WIDGET.parent / "lib" / "view.js")
VALUE = "Value" if "'Value']" in (_view.read_text() if _view.is_file() else "") else "Value %"  # as Sort by names it
RELICS = "Relics" if VALUE == "Value" else "Memorabilia"  # renamed with it
RAIL_PRODUCT = "Breakdown.productSection(" in WIDGET.read_text()  # after v22: the Checklist's and 1/1s' product choice is in the filters
PRODUCTS, PRODUCT_ON = ("#rail", "aria-checked") if RAIL_PRODUCT else ("#prodrow", "aria-pressed")
PLUGIN_TAG = '<script src="https://docs.getgrist.com/grist-plugin-api.js"></script>'
TMP = Path(tempfile.mkdtemp(prefix="widget-test-"))

results, page_errors = [], []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


# The doc's pages, as the widget reads them from Grist (to link Checklist and Breakdown).
PAGES = [{"id": 10, "name": "Checklist"}, {"id": 12, "name": "Breakdown"}]


def demo_page(browser, tab="checklist", by="subset", w=760, h=900, demo=None, sets=SETS, sort="name",
              doc="pCMKPajFwTiuzyVLySNiMT", name="2026 Panini Prizm Black NWSL", custom=None, pages=PAGES, url_id="", storage=None, access=None, dev=False, raw=None):
    """The widget in demo mode: data, set list and doc identity come from window globals instead of Grist."""
    js = ("localStorage.clear();"
          f"localStorage.setItem('cl:tab',{json.dumps(json.dumps(tab))});"
          f"localStorage.setItem('cl:view',{json.dumps(json.dumps({'groupBy': by, 'sortBy': sort}))});"
          f"window.DEMO_DATA={json.dumps(demo or DEMO)};window.DEMO_SETS={json.dumps(sets)};"
          f"window.DEMO_DOC_ID={json.dumps(doc)};window.DEMO_DOC_NAME={json.dumps(name)};window.DEMO_PAGES={json.dumps(pages)};window.DEMO_URL_ID={json.dumps(url_id)};window.DEMO_ACCESS={json.dumps(access)};window.DEMO_DEV={json.dumps(dev)};"
          + "".join(f"localStorage.setItem({json.dumps(k)},{json.dumps(v)});" for k, v in (raw or {}).items()))
    if custom is not None:
        js += f"localStorage.setItem('cl:customTeams',{json.dumps(json.dumps(custom))});"
    for k, v in (storage or {}).items():
        js += f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});"
    f = TMP / f"demo_{tab}_{w}.html"
    # The page is written to a temp folder, so files beside the widget (lib/) are loaded from the widget folder itself.
    f.write_text(from_files(WIDGET.read_text()).replace(PLUGIN_TAG, f"<script>{js}</script>").replace('src="lib/', f'src="{(WIDGET.parent / "lib").as_uri()}/'))
    pg = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
    pg.set_default_timeout(5000)
    pg.on("pageerror", lambda e: page_errors.append(str(e)))
    pg.goto(f.as_uri())
    pg.wait_for_function("() => document.querySelector('#list .group, #list .empty') && document.querySelector('h1')?.textContent.trim()")
    pg.evaluate("() => new Promise((f) => requestAnimationFrame(() => requestAnimationFrame(f)))")  # drawn, and measured
    return pg


def dash_page(browser, w=760, h=900, demo=None, custom=None, doc="pCMKPajFwTiuzyVLySNiMT", sets=SETS, pages=PAGES, storage=None):
    """The Breakdown (a tab of the widget), in demo mode, like demo_page."""
    js = ("localStorage.clear();localStorage.setItem('cl:tab','\"breakdown\"');"
          f"window.DEMO_DATA={json.dumps(demo or DEMO)};window.DEMO_SETS={json.dumps(sets)};"
          f"window.DEMO_DOC_ID={json.dumps(doc)};window.DEMO_DOC_NAME='Checklist Sandbox';window.DEMO_PAGES={json.dumps(pages)};")
    if custom is not None:
        js += f"localStorage.setItem('cl:customTeams',{json.dumps(json.dumps(custom))});"
    for k, v in (storage or {}).items():
        js += f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});"
    f = TMP / f"dash_{w}.html"
    f.write_text(from_files(WIDGET.read_text()).replace(PLUGIN_TAG, f"<script>{js}</script>").replace('src="lib/', f'src="{(WIDGET.parent / "lib").as_uri()}/'))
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
    check("tabs: the product and the pinned player carry to the Checklist", pg.is_visible('#chips [data-player="Temwa Chawinga"]') and pg.get_attribute(f'{PRODUCTS} [data-prodpick="2"]', PRODUCT_ON) == "true" and pg.is_visible(f'{PRODUCTS} [data-prodpick="2"]') and pg.is_visible("#prodrow") != RAIL_PRODUCT)
    pg.click("#tab-ones"); live, all_ = (int(x) for x in re.match(r"(\d+) of (\d+) live", pg.inner_text("#count")).groups())
    check(f"tabs: 1/1s are counted live, there and in the headings ({live} of {all_})", 0 < live <= all_ and all(x.endswith(" live") for x in pg.evaluate("() => [...document.querySelectorAll('#list .gcount')].map((x) => x.textContent)")))
    check("tabs: one product at a time, and the 1/1s tab has the same choice", (pg.click("#tab-ones"), pg.click(f'{PRODUCTS} [data-prodpick="1"]'))[1] is None and pg.evaluate("([at, on]) => [...document.querySelectorAll(`${at} [data-prodpick][${on}=\"true\"]`)].map((b) => b.dataset.prodpick)", [PRODUCTS, PRODUCT_ON]) == ["1"])
    pg.click(f'{PRODUCTS} [data-prodpick="2"]')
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
    check("a11y: the header's tabs are the in-page views", pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab')].filter((t) => t.offsetParent).every((t) => t.matches('[role=tablist] [role=tab]'))"))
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
    open_import(pg)
    check("a11y: the Customize close button is named what it shows (Done on phones)", pg.evaluate("() => { const b = document.querySelector('#ctclose'); return !b.hasAttribute('aria-label') && b.innerText.trim() === 'Done'; }"))
    pg.keyboard.press("Escape")
    if not GEAR: pg.click("#gvback")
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
          heads[1:3] == ["Player", "Team"] and heads[5:] == ["Autographs", RELICS, "Case hits", "Live 1/1s"])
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
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "mem" and pg.inner_text("#sortbtn").strip() == RELICS)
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
          esther["badges"][0][2] == esther["badges"][0][3] == "1 autograph" and esther["badges"][2][2] == "1 live 1/1" and esther["badges"][1][2] == ("1 relic" if RELICS == "Relics" else "1 memorabilia card"))
    check("badges: names are bold", all(int(r["weight"]) >= 700 for r in rows))
    check("badges: the panel's player list still reads name and number", dash_players(pg, "Gotham FC")[0]["name"] == "Esther Gonzalez")
    pg.close()

    # One name for the same kind of card, wherever it's written (#110): the legend, sorts, filters, tags and the CSV.
    pg = dash_page(browser, demo=d, w=1280)
    sorts = sort_options(pg); pg.click("#lgbtn"); legend = pg.inner_text("#legend"); pg.keyboard.press("Escape")
    pg.click("#tab-checklist"); types = {t for r in csv_rows(pg) for t in r["Types"].split("; ")}; body = pg.evaluate("() => document.body.innerText") + " ".join([*sorts, legend, *types])
    check(f"case hits: one name in the legend, Sort by and the CSV ({sorts}, {types})", "Case hits" in sorts and "Case hit" in legend.splitlines() and "Case hit" in types and "SSP" not in body)
    pg.close()

    pg = dash_page(browser, demo=d, w=390)
    dash_open(pg, "Gotham FC")
    pos = pg.evaluate("() => { const r = document.querySelector('#list .tpanel .tp'); const n = r.querySelector('.pname').getBoundingClientRect(), b = r.querySelector('.tbadges').getBoundingClientRect(); return [n.bottom <= b.top + 1, b.left - n.left]; }")
    check(f"badges: on a phone they sit under the name ({pos})", pos[0] and abs(pos[1]) < 1)
    pg.close()


def test_value(browser):
    # Without weights: no Value option, no Value row.
    pg = dash_page(browser)
    check("value: no player weights, no Value in Sort by", VALUE not in sort_options(pg))
    pg.close()

    pg = dash_page(browser, demo=valued_demo())
    check("value: with weights, Value % follows A–Z in Sort by and is the default",
          sort_options(pg) == ["A–Z", VALUE, "Cards", "Autos", "Live 1/1s"] and pg.get_attribute("#sortbtn", "data-sort-current") == "value")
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


def export_code(pg, link):
    """Click an Export link with the clipboard stubbed; returns the copied code."""
    pg.evaluate("() => { window.__clip = null; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t) => { window.__clip = t; return Promise.resolve(); } } }); }")
    pg.click(link); pg.wait_for_timeout(50)
    return pg.evaluate("() => window.__clip")


def import_code(pg, code):
    """Paste a code into the Customize drawer's Import box and import it."""
    if not GEAR and not pg.is_visible("#ctboxin"): visible(pg, "#gv [data-wlimport]").click()
    if GEAR and pg.get_attribute("#ctimpbtn", "aria-expanded") != "true": pg.click("#ctimpbtn")
    pg.fill("#ctboxin", code); pg.click("#ctboxgo")


def visible(pg, q):
    return next(x for x in pg.query_selector_all(q) if x.is_visible())


def open_lists(pg, i=0):
    """The Watchlists page, on the list at that place."""
    if GEAR: pg.click("#custbtn"); pg.click(f".wg .gstripe >> nth={i}"); return
    pg.click("#row-watchlists")
    if pg.query_selector("[data-wlgo]"): pg.click(f"[data-wlgo] >> nth={i}"); return
    here = [x for x in pg.query_selector_all("#gv [data-wlpick]") if x.is_visible()]
    if here and here[i].get_attribute("aria-pressed") != "true": here[i].click()


def open_import(pg):
    if GEAR: pg.click("#custbtn"); return
    open_lists(pg); visible(pg, "#gv [data-wlimport]").click()


def new_list(pg):
    if GEAR: pg.click("#custbtn"); pg.click("#wlnew"); return
    pg.click("#row-watchlists")
    if pg.query_selector("[data-wladdnew]"): pg.click("[data-wladdnew]")
    else: visible(pg, "#gv [data-wlnew]").click()


def switch_list(pg, i=0):
    """Turn the list at that place on or off."""
    if GEAR: pg.click("#custbtn"); pg.click(f".wg >> nth={i} >> label"); pg.keyboard.press("Escape"); return
    open_lists(pg, i); pg.click("label:has(#wlshow)"); pg.click("#gvback")


def boxes_demo():
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, None]}
    return d


DOC = "pCMKPajFwTiuzyVLySNiMT"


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

    pg = dash_page(browser, demo=boxes_demo(), storage={"cl:view": {"groupBy": "team", "sortBy": "autos"}})
    check("sort: a saved Autos sort is used", pg.get_attribute("#sortbtn", "data-sort-current") == "autos")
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

    # Value_Settings: a factor on a kind scales what it adds.
    f = hobby_only_demo(); f["Value_Settings"] = box_demo(settings={"Autos": 3})["Value_Settings"]
    pg = dash_page(browser, demo=f); rows = {r["name"]: pct(r["value"]) for r in dash_rows(pg)}; pg.close()
    got = {t: 100 * s for t, s in hobby_box_shares(f, {"Autos": 3}).items()}
    check(f"value from boxes: an Autos factor of 3 weighs autos three times as much ({rows})",
          all(abs(rows[t] - got[t]) < 0.06 for t in got) and any(abs(got[t] - want[t]) > 0.5 for t in want))


def test_remaining(browser):
    """UX review, Dec 10: keyboard tabs, viewers."""
    pg = dash_page(browser, demo=fotl_demo())
    pg.focus("#tab-breakdown"); pg.keyboard.press("ArrowLeft")
    check("tabs: the left arrow selects the tab before and keeps focus on it",
          pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.evaluate("() => document.activeElement.id") == "tab-ones"
          and pg.get_attribute("#tab-breakdown", "tabindex") == "-1" and pg.get_attribute("#list", "role") == "tabpanel")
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


def products_demo():
    """fotl_demo with four products, one with a long name. Base is in all of them, the autographs in the long one only."""
    d = fotl_demo()
    d["Products"] = {"id": [1, 2, 3, 4], "Product": ["Hobby", "Prizm Black Hobby First Off The Line", "Blaster", "International Hobby"], "Box_Price": [150, 350, 40, 120]}
    d["Parallels"]["ParallelProducts_Product"] = [["L", 1, 2, 3, 4] if s == 1 else ["L", 2] if s == 3 else ["L", 1, 4] for s in d["Parallels"]["Subset"]]
    return d


def test_product_choice(browser):
    """After v22 (#257): the product is a single choice, first in the filters on the Checklist and 1/1s and above the search in Rankings."""
    if not RAIL_PRODUCT:
        return
    names = ["All products", "Hobby", "Prizm Black Hobby First Off The Line", "Blaster", "International Hobby"]
    radios = lambda pg, at: pg.evaluate("(at) => [...document.querySelectorAll(`${at} [role=radio]`)].map((b) => [b.querySelector('.rl').textContent, b.getAttribute('aria-checked'), b.tabIndex, +b.querySelector('.rn').textContent])", at)
    top = lambda pg, sel: pg.query_selector(sel).bounding_box()["y"]
    focus = lambda pg: pg.evaluate("() => [document.activeElement.closest('#rail, #filters')?.id, document.activeElement.dataset.prodpick]")
    chosen = lambda pg, at="#rail": [r[0] for r in radios(pg, at) if r[1] == "true"]
    shown = lambda pg: int(re.search(r"(\d+) (?:cards?|live)", pg.inner_text("#count"))[1])
    for tab in ("checklist", "ones"):
        pg = demo_page(browser, tab, by="team", w=1280, demo=products_demo()); got = radios(pg, "#rail")
        check(f"product, {tab}: first in the rail, one choice by full name, All products chosen ({got})", [r[0] for r in got] == names and [r[1:3] for r in got] == [["true", 0]] + [["false", -1]] * 4
              and pg.evaluate("() => document.querySelector('#rail .rsec [role=radiogroup]').getAttribute('aria-labelledby') === document.querySelector('#rail h2').id && document.querySelector('#rail h2').textContent === 'Product'"))
        check(f"product, {tab}: nothing but the search stands above the count", pg.is_hidden("#prodrow") and pg.is_hidden("#prodbtn") and top(pg, "#summary") - top(pg, "#q") < 80)
        check(f"product, {tab}: a long name wraps inside the rail", pg.evaluate("() => { const r = document.querySelector('#rail').getBoundingClientRect(), b = document.querySelector('#rail [data-prodpick=\"2\"]'); return b.offsetHeight > 35 && b.scrollWidth <= b.clientWidth && b.getBoundingClientRect().right <= r.right + 1; }"))
        ns = []
        for i in range(5):
            pg.click(f"#rail [role=radio] >> nth={i}"); ns.append(shown(pg) if tab == "checklist" else int(re.search(r"of (\d+)", pg.inner_text("#count"))[1]))
        check(f"product, {tab}: the number beside each is what choosing it lists ({ns})", ns == [r[3] for r in got] and len(set(ns)) > 1)
        pg.click('#rail [data-prodpick=""]'); pg.keyboard.press("ArrowDown"); a = chosen(pg), focus(pg); pg.keyboard.press("ArrowUp"); pg.keyboard.press("ArrowLeft"); b = chosen(pg), focus(pg); pg.keyboard.press("ArrowRight")
        check(f"product, {tab}: arrow keys choose, round the ends, and keep the focus ({a}, {b})", a == (["Hobby"], ["rail", "1"]) and b == (["International Hobby"], ["rail", "4"]) and chosen(pg) == ["All products"])
        pg.keyboard.press("Tab"); check(f"product, {tab}: Tab leaves the group for the next filter", pg.evaluate("() => !!document.activeElement.dataset.f"))
        pg.click('#rail [data-prodpick="3"]'); check(f"product, {tab}: alone it offers no Clear all", pg.is_hidden("#clear") and not pg.is_visible(".prodchip"))
        pg.click("#rail [data-f=team] >> nth=0"); pg.click("#clear"); check(f"product, {tab}: Clear all leaves it", chosen(pg) == ["Blaster"] and pg.query_selector('#rail [data-f][aria-checked="true"]') is None)
        pg.click("#tab-breakdown"); check(f"product, {tab}: in Rankings its buttons are above the search, before it for the keyboard", pg.get_attribute('#prodrow [data-prodpick="3"]', "aria-pressed") == "true" and top(pg, "#prodrow") + 32 <= top(pg, "#q")
              and pg.evaluate("() => !!(document.querySelector('#prodrow').compareDocumentPosition(document.querySelector('#q')) & 4)"))
        pg.set_viewport_size({"width": 1280, "height": 420}); pg.evaluate("() => scrollTo(0, 320)"); pg.wait_for_timeout(150)
        check(f"product, {tab}: the search still sticks there, without the buttons", abs(top(pg, "#toolbar")) < 1 and top(pg, "#prodrow") < -30 and pg.evaluate("() => document.querySelector('#toolbar').classList.contains('stuck')"))
        pg.go_back(); pg.wait_for_timeout(200); check(f"product, {tab}: Back keeps it", chosen(pg) == ["Blaster"] and pg.is_hidden("#prodrow")); pg.close()

        for w in (820, 390, 320):
            pg = demo_page(browser, tab, by="team", w=w, demo=products_demo()); pg.focus("#fbtn"); pg.keyboard.press("Enter")
            check(f"product, {tab} at {w}px: first in the Filters sheet, with the focus on the choice", pg.is_hidden("#prodbtn") and pg.is_hidden("#prodrow") and pg.inner_text("#filters h2 >> nth=0").upper() == "PRODUCT" and focus(pg) == ["filters", ""])
            pg.keyboard.press("Shift+Tab"); last = pg.evaluate("() => 'fdone' in document.activeElement.dataset"); pg.keyboard.press("Tab"); check(f"product, {tab} at {w}px: the focus stays in the sheet", last and focus(pg) == ["filters", ""])
            pg.keyboard.press("ArrowDown"); pg.keyboard.press("ArrowDown"); check(f"product, {tab} at {w}px: the arrow keys choose there too", chosen(pg, "#filters") == [names[2]] and focus(pg) == ["filters", "2"])
            pg.click("#filters [data-f=team] >> nth=0"); pg.click("#filters [data-rclear]"); check(f"product, {tab} at {w}px: Clear all in the sheet leaves it", chosen(pg, "#filters") == [names[2]])
            pg.click("#filters [data-f=team] >> nth=0"); pg.click("#filters [data-fdone]"); chips = pg.evaluate("() => [...document.querySelectorAll('#chips .chip')].map((c) => [c.textContent, c.getAttribute('aria-label')])")
            check(f"product, {tab} at {w}px: with the sheet closed it's the first chip, named ({chips})", chips[0] == [f"Product: {names[2]}", f"Remove Product: {names[2]}"] and len(chips) == 2 and pg.inner_text("#fcount").strip() == "1")
            check(f"product, {tab} at {w}px: the chips fit and are 44px tall", pg.evaluate("() => document.documentElement.scrollWidth") == w and pg.evaluate("() => [...document.querySelectorAll('#activebar button')].filter((b) => b.offsetParent).every((b) => b.offsetHeight >= 44)"))
            pg.click("#clear"); check(f"product, {tab} at {w}px: Clear all leaves its chip", pg.is_visible(".prodchip") and len(pg.query_selector_all("#chips .chip")) == 1 and pg.is_hidden("#clear"))
            pg.click(".prodchip"); check(f"product, {tab} at {w}px: its chip goes back to all products", pg.query_selector(".prodchip") is None and chosen(pg) == ["All products"] and pg.evaluate("() => document.activeElement.id") == "fbtn"); pg.close()
    for w in (1280, 390):
        pg = demo_page(browser, "checklist", by="team", w=w); n = len(pg.query_selector_all("#rail [role=radio]")); pg.click("#tab-breakdown")
        check(f"product: with one in the set, nothing is shown at {w}px", n == 0 and pg.is_hidden("#prodrow") and pg.is_hidden("#prodbtn")); pg.close()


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
    held = """() => { const all = [...document.querySelectorAll('.num')].filter((n) => n.offsetParent && n.textContent); return [[...new Set(all.map((n) => n.textContent.length))],
        all.every((n) => { const r = document.createRange(); r.selectNodeContents(n); const t = r.getBoundingClientRect(), b = n.getBoundingClientRect(), next = n.nextElementSibling.getBoundingClientRect();
          return r.getClientRects().length === 1 && t.left >= b.left && t.right <= b.right && b.right <= next.left; }), document.documentElement.scrollWidth <= innerWidth]; }"""
    long = sequence_demo(); long["Cards"]["Card_Number"] = [n + "-1998" if n == "SG-TR" else n for n in long["Cards"]["Card_Number"]]
    got = []
    for tab, by, w in [(t, b, w) for t in ("checklist", "ones") for b in ("subset", "team", "player") for w in (1280, 320)]:
        p2 = demo_page(browser, tab, by=by, w=w, demo=long); expand_all(p2); got.append(p2.evaluate(held)); p2.close()
    check(f"long numbers, 5 and 10 characters: on one line inside the box, on both tabs, every grouping, at 1280 and 320px ({got})", all(ok and fits for _, ok, fits in got) and all({5, 10} <= set(n) for n, _, _ in got[:6]))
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
        pg.mouse.click(5, 895)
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


def test_pull_history(browser):
    """Every status change is kept in Pull_History, and Undo brings back the date a pull was reported (#189)."""
    if "Pull_History" not in WIDGET.read_text(): return  # up to v21
    old = 1700000000
    for off, start in ((False, "Pulled"), (True, "Off market")):
        for has in (True, False):
            for date in (old, None):
                d = copy.deepcopy(DEMO)
                P = d["Pulls"]
                P["id"], P["Card_Key"], P["Parallel_Key"], P["Off_Market"], P["Reported_At"] = [1], [3], [9], [off], [date]
                if has: d["Pull_History"] = {"id": []}
                pg = demo_page(browser, "ones", demo=d)
                pg.click('.ghead:has-text("Base")')
                pg.click('[data-status="3:9"]'); pg.click('.mi[data-set="live"]')
                pg.wait_for_selector(".tundo")
                gone = not pull_rows(pg, 3, 9)[0]
                pg.click(".tundo"); pg.wait_for_timeout(120)
                rows, P = pull_rows(pg, 3, 9)
                name = f"history: {start}, date {date}, {'with' if has else 'without'} the table"
                check(f"{name}: Live, then Undo, restores the status and its date",
                      gone and len(rows) == 1 and P["Off_Market"][rows[0]] is off and P["Reported_At"][rows[0]] == date)
                H = pg.evaluate("() => window.DEMO_DATA.Pull_History || null")
                if has:
                    check(f"{name}: both changes are kept", list(zip(H["Card_Key"], H["Parallel_Key"], H["From_Status"], H["To_Status"], H["Reported_At"]))
                          == [(3, 9, start, "Live", date), (3, 9, "Live", start, date)])
                else:
                    check(f"{name}: nothing else is written", H is None)
                pg.close()
    # A failure that doesn't say whether the table is there: the status stays as it was.
    pg = demo_page(browser, "ones")
    pg.evaluate("() => Object.defineProperty(window.DEMO_DATA, 'Pull_History', { get() { throw new Error('Connection lost'); } })")
    pg.click('.ghead:has-text("Base")')
    pg.click('[data-status="3:9"]'); pg.click('.mi[data-set="pulled"]'); pg.wait_for_timeout(120)
    check("history: when it can't be checked, nothing is written and the status goes back",
          not pull_rows(pg, 3, 9)[0] and pg.inner_text('[data-status="3:9"]').strip() == "Live" and pg.query_selector(".tundo") is None)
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
        if pg.query_selector("#csvbtn"): pg.click("#csvbtn")
        elif pg.query_selector("#download"): pg.click("#download")
        else: pg.click("#setbtn"); pg.click('[data-key="csv"]')
    with open(dl.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_watchlists(browser):
    """Watchlists (owner, Dec 22): lists of players, marked with an icon where they are; a glimpse in Customize; their own tab."""
    pg = demo_page(browser, "checklist", by="team")
    got = pg.evaluate(f"() => Object.fromEntries(Object.keys({json.dumps(DOC_TINTS)}).map((c) => [c, window.__tintOf(c)]))")
    check("tints match the doc's Tint formula for all 16 club colors", got == DOC_TINTS)
    plain = {n: cards_in_group(pg, n) for n in group_names(pg)}
    check("watchlists: without a list there's no filter and no mark", pg.query_selector('[data-f="watch"], .wmark, .wcount') is None)
    if GEAR:
        pg.click("#custbtn")
        check("watchlists: Customize offers a new list and nothing to switch", pg.is_visible("#wlnew") and pg.query_selector("#wlall, .wg") is None)
    else:
        pg.click("#row-watchlists")
        check("watchlists: with no lists the page offers a new one and Import", pg.is_visible("#gv [data-wlnew]") and pg.is_visible("#gv [data-wlimport]") and pg.inner_text("#gv .ebig") == "0 lists" and pg.get_attribute("#row-watchlists", "aria-current") == "true" and pg.get_attribute("#row-checklists", "aria-current") is None)
        pg.click("#gv [data-wlimport]"); pg.keyboard.press("Escape"); check("watchlists: leaving Import returns the focus to its button", pg.is_hidden("#ctdrawer") and pg.evaluate("() => document.activeElement.matches('[data-wlimport]')"))
        pg.click("#gvback"); check("watchlists: and its back link leaves it", pg.is_visible("#q") and pg.get_attribute("#row-checklists", "aria-current") == "true")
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

    if GEAR:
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
        check("watchlists: Watchlists isn't one of the tabs, which stay reachable by keyboard", [t.inner_text().strip().lower() for t in pg.query_selector_all('.navtabs [role="tab"]')] == ["checklist", "1/1s", RANKINGS.lower()] and pg.evaluate("() => document.querySelector('#tab-checklist').tabIndex") == 0)
        check("watchlists: the back link names where it was opened from, and returns there", pg.inner_text("#gvback") == "1/1s")
        pg.click("#gvback"); pg.click("#custbtn"); pg.click('label:has(#wlon-a)'); pg.keyboard.press("Escape"); check("watchlists: back on 1/1s", pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.query_selector("#gvback") is None and pg.is_visible("#q"))
        pg.click("#tab-checklist"); check("watchlists: the filters come last, with no button", pg.query_selector_all("#rail .rh")[-1].inner_text().upper() == "WATCHLISTS" and pg.query_selector("#rail .gopen") is None); pg.click("#custbtn"); pg.click(".wg .gstripe >> nth=0"); pg.click('.gvrail [data-wlpick="b"]')
        check("watchlists: Customize opens them from the Checklist too", pg.inner_text(".wtop h2") == "FORWARDS" and pg.inner_text("#gvback") == "Checklist")
    else:
        open_lists(pg)
        check("watchlists: the row opens the one opened last, behind the tabs, focus on its back link", pg.query_selector('.tab[aria-selected="true"]') is None and pg.inner_text(".wtop h2") == "FAVORITES" and pg.evaluate("() => document.activeElement.id") == "gvback" and pg.inner_text("#gvback") == "1/1s")
        pg.click("label:has(#wlshow)"); check("watchlists: its switch is off, with the focus, and saved", stored_lists(pg)["lists"][0]["on"] is False and not pg.is_checked("#wlshow") and pg.evaluate("() => document.activeElement.id") == "wlshow")
        pg.click("#gvback"); check("watchlists: a list switched off loses its marks and filter", pg.get_attribute("#tab-ones", "aria-selected") == "true" and pg.query_selector('.wmark[title="Favorites"], [data-f="watch"][data-v="a"]') is None and pg.query_selector('.wmark[title="Forwards"]') is not None)
        switch_list(pg); pg.click("#tab-checklist"); check("watchlists: and has them again", pg.query_selector('[data-f="watch"][data-v="a"]') is not None)
        check("watchlists: the filters come last, with no button", pg.query_selector_all("#rail .rh")[-1].inner_text().upper() == "WATCHLISTS" and pg.query_selector("#rail .gopen") is None)
        open_lists(pg, 1); check("watchlists: choosing another one keeps the way back", pg.inner_text(".wtop h2") == "FORWARDS" and pg.inner_text("#gvback") == "Checklist")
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
    if GEAR: check("watchlists: deleting the last one goes back to the checklist", pg.query_selector("#gvback") is None and pg.get_attribute("#tab-checklist", "aria-selected") == "true" and pg.is_visible("#q"))
    else: check("watchlists: deleting the last one leaves the page empty, focus on New list", pg.inner_text("#gv .ebig") == "0 lists" and pg.evaluate("() => document.activeElement.matches('[data-wlnew]')"))
    open_import(pg); import_code(pg, code)
    check("watchlists: an imported list comes back whole", [(x["name"], x["icon"], len(x["players"])) for x in stored_lists(pg)["lists"]] == [("Best", "crown", 3)])
    import_code(pg, "CT1:" + base64.b64encode(json.dumps({"teams": [{"n": "Old", "c": "#F08C00", "p": ["Trinity Rodman"]}]}).encode()).decode())
    check("watchlists: a custom team's code imports as a list", stored_lists(pg)["lists"][-1]["name"] == "Old" and stored_lists(pg)["lists"][-1]["icon"] == "star")
    import_code(pg, "WL1:abc"); check("watchlists: a broken code is refused", "Unrecognized code" in pg.inner_text("#toast"))
    pg.click("#ctboxno"); pg.click("#wlnew") if GEAR else visible(pg, "#gv [data-wlnew]").click()
    check("watchlists: New list opens its page on its name", pg.evaluate("() => document.activeElement.id") == "wlname" and pg.input_value("#wlname") == "Watchlist 3" and pg.is_hidden("#ctdrawer"))
    check("watchlists: an empty list says 0 players", "0 players" in pg.evaluate("() => { document.querySelector('#wldone').click(); return document.querySelector('.wtop').innerText.replace(/\\s+/g, ' '); }"))
    pg.close()

    # Custom teams from v13 are copied over; the old key isn't touched.
    old = {"on": True, "teams": [{"id": "t1", "name": "Trinity Squared", "color": "#F08C00", "players": ["Trinity Rodman"]}]}
    pg = demo_page(browser, "checklist", by="team", custom=old)
    if GEAR:
        pg.click("#custbtn")
        check("watchlists: a custom team from v13 becomes a list with a star", "Trinity Squared" in pg.inner_text(".wg") and "Washington Spirit" in group_names(pg) and pg.query_selector('.ghead .wcount[title="Trinity Squared"]') is not None)
        pg.click('label:has(#wlall)')
        check("watchlists: v13's own custom teams are left alone", pg.evaluate("() => JSON.parse(localStorage.getItem('cl:customTeams'))") == old)
        pg.click('label:has(#wlall)')
        fill = pg.evaluate("() => document.querySelector('.wg .wi').getAttribute('fill')")
        check(f"watchlists: a pale color is darkened to show on white ({fill})", fill != "#F08C00")
        pg.keyboard.press("Escape"); check("watchlists: Escape closes Customize, focus back on its button", pg.is_hidden("#ctdrawer") and pg.evaluate("() => document.activeElement.id") == "custbtn")
    else:
        check("watchlists: a custom team from v13 becomes a list with a star", pg.query_selector('.ghead .wcount[title="Trinity Squared"]') is not None and "Washington Spirit" in group_names(pg))
        fill = pg.evaluate("() => document.querySelector('.wcount .wi').getAttribute('fill')"); check(f"watchlists: a pale color is darkened to show on white ({fill})", fill != "#F08C00")
        switch_list(pg); check("watchlists: v13's own custom teams are left alone", pg.evaluate("() => JSON.parse(localStorage.getItem('cl:customTeams'))") == old)
        pg.close(); pg = demo_page(browser, "checklist", by="team", w=1280, storage={"cl:watchlists": {**two["cl:watchlists"], "on": False}})
        check("watchlists: all of them off in Customize is each of them off here", pg.query_selector(".wmark") is None and stored_lists(pg)["on"] is True and [x["on"] for x in stored_lists(pg)["lists"]] == [False, False])
    pg.close()

    if MENU: watch_menu(browser, two)
    # The lists' order: one order everywhere.
    pg = demo_page(browser, "checklist", w=1280, storage=two); names = lambda: [x["name"] for x in stored_lists(pg)["lists"]]
    pg.set_viewport_size({"width": 1280, "height": 500})
    check("filters: they scroll with the page, not by themselves", pg.evaluate("() => { const r = document.querySelector('#rail'); return r.scrollHeight === r.clientHeight && r.clientHeight > innerHeight && document.documentElement.scrollHeight >= r.getBoundingClientRect().bottom; }"))
    pg.evaluate("() => scrollTo(0, 300)"); check("filters: scrolling the page moves them", pg.evaluate("() => document.querySelector('#rail').getBoundingClientRect().top < 0"))
    pg.set_viewport_size({"width": 1280, "height": 900}); pg.evaluate("() => scrollTo(0, 0)")
    open_lists(pg)
    check("watchlists: + and Reorder sit beside the heading on their page", [x.get_attribute("title") for x in pg.query_selector_all(".gvrail h2 button")] == ["New list", *([] if GEAR else ["Import"]), "Reorder"] and "New list" not in pg.inner_text(".gvrail"))
    pg.click(".gvrail [data-wlsort]")
    check("watchlists: Reorder gives each list its arrows, the ends off", pg.query_selector(".gvrail [data-wlpick]") is None and pg.is_disabled('.gvrail [data-wlid="a"][data-wlmove="-1"]') and pg.is_disabled('.gvrail [data-wlid="b"][data-wlmove="1"]'))
    pg.click('.gvrail [data-wlid="a"][data-wlmove="1"]')
    check("watchlists: a list moves down, and focus stays with it", names() == ["Forwards", "Favorites"] and pg.evaluate("() => [document.activeElement.dataset.wlid, document.activeElement.dataset.wlmove]") == ["a", "-1"] and pg.inner_text(".wtop h2") == "FAVORITES")
    pg.click(".gvrail [data-wlsorted]"); check("watchlists: Done brings the lists back, in the new order", [x.get_attribute("data-wlpick") for x in pg.query_selector_all(".gvrail [data-wlpick]")] == ["b", "a"])
    pg.click("#gvback"); check("watchlists: the filters and the icons after a name follow it", [x.get_attribute("data-v") for x in pg.query_selector_all('#rail [data-f="watch"]')] == ["b", "a"] and marks(pg).get("4", ["Forwards", "Favorites"]) == ["Forwards", "Favorites"])
    if GEAR: pg.click("#custbtn"); check("watchlists: every list has its stripe, in order", pg.evaluate("() => [...document.querySelectorAll('.wg .gstripe')].map((b) => b.dataset.gvopen)") == ["list:b", "list:a"]); pg.click(".wg .gstripe >> nth=0"); check("watchlists: and it opens that one", pg.inner_text(".wtop h2") == "FORWARDS")
    pg.close()

    # The Breakdown: marks, unchanged numbers, the glimpse.
    pg = dash_page(browser, w=1280); before = dash_rows(pg); pg.close()
    pg = dash_page(browser, w=1280, demo=boxes_demo(), storage=two)
    check("watchlists: the Breakdown marks watched players", pg.query_selector(".tcard .wmark") is not None and "Watchlists" not in pg.inner_text(".navtabs"))
    open_lists(pg); pg.click('.gvrail [data-wlpick="b"]')
    check("watchlists: a list opens there too, without leaving the page", pg.inner_text(".wtop h2") == "FORWARDS" and pg.inner_text("#gvback") == RANKINGS and pg.is_hidden("#q") and stored_lists(pg)["current"] == "b")
    pg.click("#gvback"); check("watchlists: back on the Breakdown, on its tab", pg.get_attribute("#tab-breakdown", "aria-selected") == "true" and pg.is_visible(".tcard"))
    pg.close()
    pg = dash_page(browser, w=1280, storage=two)
    check("watchlists: the Breakdown's numbers don't change", dash_rows(pg) == before)
    pg.close()

    pg = demo_page(browser, "checklist", w=390, storage=two); open_lists(pg)
    check("watchlists: a list's page fits on a phone, its lists above", pg.evaluate("() => document.documentElement.scrollWidth") == 390 and pg.is_visible('.wtabs [data-wlpick="b"]') and pg.is_hidden("#rail"))
    pg.click('.wtabs [data-wlpick="b"]'); pg.click("#wledit")
    small = pg.evaluate("() => [...document.querySelectorAll('.wed button, .wtabs button')].filter((b) => b.getBoundingClientRect().height < 44).map((b) => b.textContent || b.getAttribute('aria-label'))")
    check(f"watchlists: its controls are 44px tall there ({small})", not small)
    check("watchlists: + and Reorder stay in view on a phone", all(x.bounding_box()["x"] + x.bounding_box()["width"] <= 390 for x in pg.query_selector_all(".wtabrow .wgo button")) and len(pg.query_selector_all(".wtabrow .wgo button")) == (2 if GEAR else 3))
    pg.click(".wtabrow [data-wlsort]"); order = lambda: [x["name"] for x in stored_lists(pg)["lists"]]
    small = pg.evaluate("() => [...document.querySelectorAll('.wsort button')].filter((b) => b.getBoundingClientRect().height < 44).length")
    pg.click('.wsort [data-wlid="b"][data-wlmove="-1"]')
    check(f"watchlists: on a phone the lists can be put in order too ({small})", order() == ["Forwards", "Favorites"] and small == 0 and pg.is_hidden(".wtabs") and pg.evaluate("() => document.documentElement.scrollWidth") == 390)
    pg.close()


def test_group_pages(browser):
    """A team, a watchlist and a break's spot share one page (owner, Dec 22), opened by its list icon and left by its back link."""
    facts = lambda pg, sel: pg.evaluate("(q) => { const c = document.querySelector(q); return [c.querySelector('.tfig b').textContent, c.querySelector('.tmore').innerText.trim(), ...(c.querySelector('.tfoot') || { innerText: '' }).innerText.split(/ · |\\n/).filter((x) => !x.startsWith('0 '))]; }", sel)
    top = lambda pg: " ".join(pg.inner_text("#gv .whead").split())
    focus = lambda pg, a: pg.evaluate("(a) => document.activeElement.getAttribute(a)", a)

    pg = dash_page(browser, w=1280, demo=boxes_demo())
    teams = pg.evaluate("() => [...document.querySelectorAll('.tcard')].map((c) => c.dataset.group)")
    want = {t: facts(pg, f'.tcard[data-group="{t}"]') for t in teams}
    check("pages: a closed card has no list icon", pg.query_selector("#list [data-gvopen]") is None)
    pg.click(".tmore >> nth=1"); pg.click(".tpanel .gstripe")
    check("pages: an opened team's list icon opens its page, behind the tabs", pg.inner_text(".wtop h2") == teams[1].upper() and pg.inner_text("#gvback") == RANKINGS and pg.is_hidden(".tcard") and pg.query_selector('.tab[aria-selected="true"]') is None and pg.evaluate("() => document.activeElement.id") == "gvback")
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
    check("players: looking at a teammate isn't a step", pg.inner_text("#gvback") == RANKINGS); pg.click("#gvback")
    pg.click('#groupby [data-group="player"]')
    for q in ("temwa", "rodman"): pg.fill("#q", q); pg.press("#q", "ArrowDown"); pg.press("#q", "Enter")
    pg.click('#list .prow2:has-text("Temwa")')
    check(f"players: from a filtered list, its players are on the left with no heading ({side()})", side()[0] == "" and sorted(side()[1]) == ["Temwa Chawinga", "Trinity Rodman"])
    pg.click("#gvback"); pg.click("#clear"); open_lists(pg); pg.click('#gv [data-gvopen="player:Trinity Rodman"]')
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
    pg = dash_page(browser, w=390, demo=fotl_demo()) if RAIL_PRODUCT else demo_page(browser, "checklist", by="team", w=390, demo=fotl_demo())
    check("product: on a phone it's one button beside Filters, or View in Rankings", pg.is_visible("#prodbtn") and pg.is_hidden("#prodrow") and pg.inner_text("#prodbtn").strip() == "All products" and abs(pg.query_selector("#prodbtn").bounding_box()["y"] - pg.query_selector("#viewsheet" if RAIL_PRODUCT else "#fbtn").bounding_box()["y"]) < 1)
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
    if any(k.startswith("shared/") for k in PARTS):
        size = pg.viewport_size; pg.set_viewport_size({**size, "height": size["height"] - 56}); pg.wait_for_timeout(100)
        check("legend: on a phone it stays when the address bar comes or goes", pg.is_visible("#legend")); pg.set_viewport_size(size); pg.wait_for_timeout(100)
    pg.click("#legend .lgx"); check("legend: Close returns to the ?", pg.is_hidden("#legend") and pg.evaluate("() => document.activeElement.id") == "lgbtn")
    pg.close()
    for what, pg in (("the Checklist", demo_page(browser, "checklist", by="team", w=1280, storage={"cl:watchlists": {"on": True, "current": "a", "lists": [{"id": "a", "name": "Favorites", "icon": "star", "color": "#B85A22", "players": ["Trinity Rodman"], "on": True}]}})),):
        pg.click("#lgbtn"); names = pg.evaluate("() => [...document.querySelectorAll('#legend li')].map((x) => x.textContent.trim())")
        check(f"legend: {what} lists the icons in use, by name ({names})", all(any(n.endswith(x) for n in names) for x in ("Autograph", "Parallels", "Live", "Pulled")) and "Favorites" not in names and "Custom print run" in names and pg.evaluate("() => [...document.querySelectorAll('#legend li')].every((x) => x.querySelector('.lgi').innerHTML.trim())"))
        pg.keyboard.press("Tab"); check("legend: focus stays in it", pg.evaluate("() => document.activeElement.className") == "lgx")
        pg.keyboard.press("Escape"); check("legend: Escape closes it", pg.is_hidden("#legend") and pg.evaluate("() => document.activeElement.id") == "lgbtn")
        pg.click("#lgbtn"); pg.mouse.click(300, 500); check("legend: a click elsewhere closes it", pg.is_hidden("#legend"))
        pg.close()


def test_steps(browser):
    """The browser's Back and Forward (owner, Dec 22): tabs and lists are steps, inside a frame as in Grist."""
    if "steps.js" not in WIDGET.read_text():
        return
    import http.server, shutil, threading
    site = TMP / "steps"; shutil.rmtree(site, ignore_errors=True); shutil.copytree(WIDGET.parent, site / "w")
    copy_parts(site)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=str(site), **k)
        def log_message(self, *a): pass
    servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet) for _ in range(2)]
    for x in servers: threading.Thread(target=x.serve_forever, daemon=True).start()
    top, inner = f"http://127.0.0.1:{servers[0].server_port}", f"http://localhost:{servers[1].server_port}"
    sets = {"years": [{"year": "2026", "sets": [{"name": "Test", "doc": "abc", "url": f"{top}/p/10/?a"}]}]}
    for n, f in (("10", "index"),):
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
    check(f"back: one press leaves a list, however many teams were looked at ({first}, {last})", first != last and back() == RANKINGS)
    check("back: Forward returns to the last of them", fwd() == last)
    f.click("#gvback"); check("back: the page's own back link is the same step", at() == RANKINGS and back() == "Checklist" and fwd() == RANKINGS)
    # A 1/1 opened from a list changes the filters; Back brings back the list, and then the page as it was.
    f.fill("#q", "rodman"); f.press("#q", "ArrowDown"); f.press("#q", "Enter"); f.click(".tpanel .gstripe"); f.click('#gv [data-card="3"]'); f.click("#gv [data-one]")
    check("back: from a 1/1, back to the list it was opened from", at() == "1/1s" and back() == "Washington Spirit" and f.is_visible("#cpanel-3"))
    check("back: and then to the Breakdown, with its own pins", back() == RANKINGS and f.evaluate("() => [...document.querySelectorAll('#chips .chip')].map((x) => x.textContent)") == ["Trinity Rodman"])
    check("back: its steps are still there", back() == "Checklist")
    check("back: no press does nothing: the next leaves the widget", back() == "away")
    fwd()
    f = frame(); f.click("#tab-ones"); pg.reload(); check("back: a reload keeps the tab", at() == "1/1s")
    # A deleted list takes its step with it.
    f = frame(); f.click("#tab-breakdown"); new_list(f); f.click("#wldel"); f.click("#wldelyes")
    if GEAR: check("back: a deleted list leaves no empty step", at() == RANKINGS and back() == "1/1s")
    else: check("back: a deleted list leaves the empty page, one step from the tab", back() == RANKINGS and back() == "1/1s")
    f.click("#tab-breakdown"); f.click(".tmore >> nth=5"); y = f.evaluate("() => { scrollTo(0, 200); return scrollY; }"); f.evaluate("() => document.querySelector('.tpanel .gstripe').click()"); at()
    check(f"back: to where the page was scrolled ({y})", back() == RANKINGS and y > 0 and f.evaluate("() => scrollY") == y)
    pg.close()
    for x in servers: x.shutdown()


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
    if not GEAR: return test_set_menu(browser)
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


def watch_menu(browser, two):
    """The row's Watchlists button: a menu of the lists, each with its switch (#182)."""
    on = lambda pg: [x["on"] for x in stored_lists(pg)["lists"]]; focus = lambda pg: pg.evaluate("() => { const a = document.activeElement; return a.id || a.dataset.wlsw || a.dataset.wlgo; }")
    for w in (1280, 390):
        pg = demo_page(browser, "checklist", by="team", w=w, h=700, storage=two); pg.click("#row-watchlists"); seen = lambda q: pg.evaluate("(q) => [...document.querySelectorAll(q)].filter((x) => x.offsetParent).map((x) => x.textContent.trim())", q)
        check(f"watchlists menu, {w}px: every list with its switch, over the page ({seen('.wllists [data-wlsw]')})", seen(".wllists [data-wlsw]") == [f"{x['name']} {len(x['players'])} player{'' if len(x['players']) == 1 else 's'}" for x in two["cl:watchlists"]["lists"]] and pg.query_selector("#gvback") is None and pg.is_visible("#q") and bool(pg.query_selector(".sheet.wllists")) == (w == 390) and pg.get_attribute("#row-watchlists", "aria-expanded") == "true" and focus(pg) == "a")
        pg.click('[data-wlsw="a"]')
        check(f"watchlists menu, {w}px: switching one off changes the page behind it, and the menu stays", on(pg) == [False, True] and pg.query_selector('.wcount[title="Favorites"]') is None and pg.query_selector('.wcount[title="Forwards"]') is not None and pg.get_attribute('[data-wlsw="a"]', "aria-checked") == "false" and focus(pg) == "a")
        pg.click('[data-wlsw="b"]'); pg.click('[data-wlsw="a"]'); check(f"watchlists menu, {w}px: several can be switched", on(pg) == [True, False] and pg.query_selector('.wcount[title="Favorites"]') is not None and pg.query_selector('.wcount[title="Forwards"]') is None)
        small = pg.evaluate("() => [...document.querySelectorAll('.wllists .mi')].filter((x) => x.getBoundingClientRect().height < 44 || x.getBoundingClientRect().width < 44).length"); check(f"watchlists menu, {w}px: it fits, and on a phone its controls are 44px ({small})", (w != 390 or small == 0) and pg.evaluate("() => { const r = document.querySelector('.wllists').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }"))
        pg.keyboard.press("Escape"); check(f"watchlists menu, {w}px: Escape closes it, focus back on its button", pg.query_selector(".wllists") is None and focus(pg) == "row-watchlists" and pg.get_attribute("#row-watchlists", "aria-expanded") == "false")
        pg.close()
    pg = demo_page(browser, "checklist", by="team", w=1280, storage=two); pg.click('#rail [data-f="watch"][data-v="a"]'); pg.focus("#row-watchlists"); pg.keyboard.press("Enter"); pg.keyboard.press("Space")
    check("watchlists menu: by keyboard, switching off the list that's filtered on clears that filter", on(pg) == [False, True] and pg.inner_text("#count") == "13 cards" and pg.is_visible(".wllists"))
    pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter"); check("watchlists menu: a list's arrow opens its page, also when it's off", pg.query_selector(".wllists") is None and pg.inner_text(".wtop h2") == "FAVORITES" and not pg.is_checked("#wlshow") and focus(pg) == "gvback")
    pg.click("#row-watchlists"); pg.click('[data-wlsw="a"]'); check("watchlists menu: on a list's page, its own switch follows", pg.is_checked("#wlshow") and pg.is_visible(".wllists"))
    pg.click("[data-wladdnew]"); check("watchlists menu: New list opens its page on its name", focus(pg) == "wlname" and len(on(pg)) == 3 and pg.query_selector(".wllists") is None); pg.close()
    pg = demo_page(browser, "checklist", w=390, storage=two); pg.click("#row-watchlists"); pg.click("[data-wldone]"); check("watchlists menu: Done closes the sheet", pg.query_selector(".wllists") is None); pg.close()
    pg = demo_page(browser, "checklist"); check("watchlists menu: with no lists the button opens the page, and isn't said to be a menu", pg.get_attribute("#row-watchlists", "aria-haspopup") is None); pg.close()


def test_set_menu(browser):
    """The set's menu: the sets opened last, and the page listing every one. The CSV is an icon by the name (#217); up to v21 it's in the menu."""
    icon = "id: 'csvbtn'" in WIDGET.read_text(); more = [] if icon else ["Export CSV"]
    sets = {x["name"]: x for y in SETS["years"] for x in y["sets"] if x.get("doc")}; docs = lambda *n: json.dumps([sets[x]["doc"] for x in n])
    items = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.setmenu .mi b, .setmenu .mi:not(:has(b))')].map((x) => x.textContent.trim().replace(/\\d+ checklists?$/, ''))")
    pg = demo_page(browser, h=640, raw={"cl:lastsets": docs("Crown Royale", "Prizm Black", "Donruss Optic")})
    check("listed doc: set name as the title, with subtitle", pg.text_content("#setbtn").strip() == "Prizm Black" and pg.text_content(".setsub") == "2026 Panini · NWSL")
    pg.click("#setbtn"); got = items(pg)
    check(f"set menu: this set, those opened before it, and all of them ({got})", got == ["Prizm Black", "Crown Royale", "Donruss Optic", ALL_SETS, *more])
    check("set menu: this set is marked, and has the focus", pg.locator(".setmenu [aria-current]").text_content().startswith("Prizm Black") and pg.evaluate("() => document.activeElement.textContent").startswith("Prizm Black"))
    links = pg.eval_on_selector_all(".setmenu a.mi", "els => els.map(a => [a.getAttribute('href'), a.target])")
    check(f"set menu: every link opens in the whole window ({links[-1]})", len(links) == 4 and all(l[1] == "_top" for l in links) and links[1][0] == sets["Crown Royale"]["url"] and links[-1][0].endswith("/checklists/"))
    check("set menu: it's remembered for next time, once", pg.evaluate("() => localStorage.getItem('cl:lastsets')").replace(" ", "") == docs("Prizm Black", "Crown Royale", "Donruss Optic").replace(" ", ""))
    pg.keyboard.press("Escape"); check("Escape closes the set menu", not pg.query_selector(".menu"))
    if icon:
        there = lambda: pg.is_visible("#csvbtn")
        check("CSV: an icon by the name, with its own name", there() and pg.get_attribute("#csvbtn", "aria-label") == "Export CSV")
        pg.fill("#q", "zzzz"); pg.wait_for_selector("#list [data-clear-filters]"); check("CSV: gone with 0 cards", not there()); pg.click("#list [data-clear-filters]"); check("CSV: and back with them", there())
        pg.click("#tab-ones"); check("CSV: on 1/1s too", there())
    pg.click("#tab-breakdown"); pg.click("#setbtn"); check("set menu: no CSV on Rankings", "Export CSV" not in items(pg) and not pg.is_visible("#csvbtn")); pg.close()
    for bad in ("{", '"x"', "[1, null, \"gone\"]"):
        pg = demo_page(browser, raw={"cl:lastsets": bad}); pg.click("#setbtn"); check(f"set menu: {bad} in the browser's storage is passed over", items(pg)[:2] == ["Prizm Black", ALL_SETS]); pg.close()
    pg = demo_page(browser, w=390, h=760); pg.click("#setbtn"); check("[phone] set menu opens as a bottom sheet", pg.query_selector(".sheet.setmenu") is not None and items(pg) == ["Prizm Black", ALL_SETS, *more])
    if icon: pg.keyboard.press("Escape"); r = pg.locator("#csvbtn").bounding_box(); check(f"[phone] CSV: 44px, beside the name ({r})", min(r["width"], r["height"]) >= 44 and r["y"] < pg.locator("#setbtn").bounding_box()["y"] + 44 and pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth"))
    pg.close()
    pg = demo_page(browser, doc="9Abbfx43q1qkGw3t1Qm9BL", name="Checklist Sandbox", dev=True, raw={"cl:lastsets": docs("Crown Royale")}); pg.click("#setbtn")
    check("unlisted doc: its own name as the title, nothing marked, and it isn't remembered", pg.text_content("#setbtn").strip() == "Checklist Sandbox" and not pg.query_selector(".menu [aria-current]") and items(pg)[0] == "Crown Royale" and "9Abb" not in pg.evaluate("() => localStorage.getItem('cl:lastsets')"))
    check("unlisted doc: from dev, all of them are dev's page", pg.get_attribute('.setmenu [data-key="all"]', "href").endswith("/checklists/dev/")); pg.close()
    pg = demo_page(browser, sets=None); pg.wait_for_timeout(100); check("no sets.json: the title is still there", "Prizm Black" in pg.text_content("h1")); pg.close()


def pg_loaded(browser):
    """Before the cards arrive the tabs are shown and do nothing; the header drawn again keeps the keyboard's focus."""
    pg = demo_page(browser)
    out = pg.evaluate("""() => { const b = document.querySelector('#setbtn'); b.focus();
      const doc = SetDoc.shown(), was = { ...doc }; doc.sub = 'Changed'; document.querySelector('#tab-ones').click();
      return [typeof Nav.header, document.querySelector('.setsub').textContent, document.activeElement.id, was.title]; }""")
    pg.close()
    return out == ["function", "Changed", "setbtn", "Prizm Black"] and (NAV_DIR / "nav.js").is_file()


def test_navigation(browser):
    """The header band: the set menu and the tabs."""
    tabs = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab')].filter((t) => !t.hidden).map((t) => [t.textContent, t.getAttribute('aria-selected')])")
    pg = demo_page(browser)
    check(f"checklist: tabs Checklist (current), 1/1s and {RANKINGS} ({tabs(pg)})",
          tabs(pg) == [["Checklist", "true"], ["1/1s", "false"], [RANKINGS, "false"]] and pg.text_content("#setbtn").strip() == "Prizm Black")
    check("no Break link", pg.query_selector("#tab-go-break") is None)
    pg.close()

    pg = demo_page(browser, demo=boxes_demo())
    check(f"with public box prices, still no Break link ({tabs(pg)})", [t for t, _ in tabs(pg)] == ["Checklist", "1/1s", RANKINGS])
    pg.close()

    pg = demo_page(browser, w=390, h=760)
    check("[phone] the tabs and the set name fit the screen",
          pg.evaluate("() => [...document.querySelectorAll('.navtabs .tab:not([hidden]), #setbtn, .custbtn')].every((e) => e.getBoundingClientRect().right <= innerWidth)"))
    pg.close()

    if NAV:
        check("the header is the shared navigation's, and its folder is there", pg_loaded(browser))

    pg = demo_page(browser, demo=boxes_demo()); open_import(pg)
    check("the Customize drawer has no Break section; that's on Break", pg.is_visible("#ctdrawer") and pg.query_selector("#bksec") is None); pg.close()

    # An old link to a Break page in sets.json isn't used.
    sets = json.loads(json.dumps(SETS))
    crown = next(x for y in sets["years"] for x in y["sets"] if x["name"] == "Crown Royale")
    crown["breakdown"] = crown["url"].replace("/p/10", "/p/12")
    pg = demo_page(browser, sets=sets, raw={"cl:lastsets": json.dumps([crown["doc"]])})
    pg.click("#setbtn")
    hrefs = dict(pg.eval_on_selector_all(".menu.setmenu a.mi", "els => els.map(a => [a.querySelector('b').textContent, a.getAttribute('href')])"))
    check("from the Checklist, sets open on their Checklist", hrefs.get("Crown Royale") == crown["url"])
    pg.close()


def test_row(browser):
    """The row of products: the owner's, by the role that Grist gives, and everyone else's."""
    if "row: { on:" not in WIDGET.read_text(): return
    row = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.nrow .prod, .rswin > *, .nrow .custbtn')].filter((x) => x.offsetParent).map((x) => x.id || x.textContent)")
    pg = demo_page(browser, access="owners", w=1100)
    check(f"row, owner: both products, the switch and the tools ({row(pg)})", row(pg) == ["row-checklists", "row-breaks", "Live", "Dev", "row-watchlists", "lgbtn"])
    check("row, owner: Dev opens the Sandbox, in the whole window", "Checklist-Sandbox" in pg.get_attribute(".rswin a", "href") and pg.get_attribute(".rswin a", "target") == "_top" and not pg.is_visible(".devtag"))
    check("row: the tabs are as they were", len(pg.query_selector_all(".navtabs [role=tab]")) == 3 and pg.is_visible(".navtabs")); pg.close()
    for who in ("editors", "viewers", None):
        pg = demo_page(browser, access=who, w=1100); check(f"row, {who or 'an unknown role'}: no Breaks and no switch ({row(pg)})", row(pg) == ["row-checklists", "row-watchlists", "lgbtn"]); pg.close()
    check_owner = lambda who: demo_page(browser, access=who, w=1100, raw={"cl:owner": "true"})
    pg = check_owner("owners"); check("row: the owner is remembered, and no link on dev says so", pg.evaluate("() => localStorage.getItem('cl:owner')") == "true" and pg.get_attribute("#row-breaks", "href").split("#")[0].endswith("/break/") and (VERSION is not None or "#owner" not in pg.content().split("<body")[-1])); pg.close()
    pg = check_owner("viewers"); check("row: another role forgets it", pg.evaluate("() => localStorage.getItem('cl:owner')") is None and "row-breaks" not in row(pg)); pg.close()
    pg = check_owner(None); check("row: with no answer it's kept, but Breaks isn't shown", pg.evaluate("() => localStorage.getItem('cl:owner')") == "true" and "row-breaks" not in row(pg)); pg.close()
    pg = demo_page(browser, access="owners", w=390); pg.click("#setbtn")
    check("row, owner on a phone: the switch is last in the set menu", pg.evaluate("() => [...document.querySelectorAll('.sheet .mi')].filter((x) => x.offsetParent).map((x) => x.textContent).slice(-2)") == ["Live", "Dev"] and "row-breaks" in row(pg)); pg.close()
    # The Sandbox: dev, and Live leads to the live set opened last, or to a featured one.
    prizm, first = "pCMKPajFwTiuzyVLySNiMT", Nav_featured(SETS)
    for last, want in ((prizm, next(x["url"] for y in SETS["years"] for x in y["sets"] if x.get("doc") == prizm)), (None, first)):
        pg = demo_page(browser, access="owners", w=1100, doc="9Abbfx43q1qkGw3t1Qm9BL", name="Checklist Sandbox", dev=True, raw={"cl:lastsets": json.dumps([last])} if last else None)
        check(f"row, the Sandbox: it's dev, and Live opens {'the live set opened last' if last else 'a featured set'}", pg.is_visible(".devtag") and pg.text_content(".rswin [aria-current]") == "Dev" and pg.get_attribute(".rswin a", "href") == want and pg.get_attribute("#row-breaks", "href").split("#")[0].endswith("/break/dev/")); pg.close()
    pg = demo_page(browser, access="owners"); check("row: a live set is remembered", pg.evaluate("() => localStorage.getItem('cl:lastsets')") == json.dumps([prizm])); pg.close()


def Nav_featured(sets):
    """The first featured set: the one with the highest number."""
    return max((x for y in sets["years"] for x in y["sets"] if x.get("featured") and x.get("url")), key=lambda x: x.get("order", 0))["url"]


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
    copy_parts(site)
    # Served over http, as Grist serves the widget: a file:// page can't fetch sets.json.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # Grist's address holds the doc's short id for some visitors: 12 characters of the full one that sets.json lists.
    for api_ok, doc, short, want in ((True, "9Abbfx43q1qkGw3t1Qm9BL", False, "Checklist Sandbox"),
                                     (False, "9Abbfx43q1qkGw3t1Qm9BL", False, "Checklist Sandbox" if 'SANDBOX' in (WIDGET.parent / 'lib/setdoc.js').read_text() else "Checklists"),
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
            if (t === 'Pull_History') throw new Error(localStorage.getItem('test:history'));
            if (!DATA[t]) throw new Error('no table ' + t); return DATA[t]; }},
          getAccessToken: async () => localStorage.getItem('test:wait') ? new Promise(() => {{}}) : ({{ token: 'tok', baseUrl: 'https://docs.example.com/api/docs/' + AT }}),
          getDocName: async () => DOC, applyUserActions: async (a) => {{ (window.sent ||= []).push(a); }} }} }};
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
                  sub is not None and sub.text_content() == "2026 Panini · NWSL" and here == [want] and frame.evaluate("() => window.SetDoc ? SetDoc.shown().id : Nav.docId()") == doc)
        if "async function owns" in (WIDGET.parent / "lib/setdoc.js").read_text():
            # Grist answers the lookup of the document as if nobody were signed in, so it never says that they own it.
            for own in (True, False):
                got = frame.evaluate("""async ([own, ok, id]) => { const was = window.fetch;
                    window.fetch = (u, o) => /\\/timing[?]auth=/.test(u) ? Promise.resolve(new Response(own ? '{"status":"disabled"}' : '{"error":"No owner access"}', { status: own ? 200 : 403 }))
                      : /[?]auth=/.test(u) ? Promise.resolve(ok ? new Response(JSON.stringify({ id, name: 'X', access: 'editors' })) : new Response('denied', { status: 403 })) : was(u, o);
                    await SetDoc.load({ sets: await Nav.loadSets(), inGrist: true }); window.fetch = was; return SetDoc.access(); }""", [own, api_ok, doc])
                want_role = "owners" if own else "editors" if api_ok else None
                check(f"in Grist (API {'ok' if api_ok else 'refused'}): {'the owner is known as one' if own else 'anyone else is not the owner'} ({got})", got == want_role)
        if api_ok and not short and "SetDoc.owner()" in WIDGET.read_text():
            for mark in ("true", None):
                frame.evaluate("(m) => { localStorage.setItem('test:wait', 1); m ? localStorage.setItem('cl:owner', m) : localStorage.removeItem('cl:owner'); }", mark)
                pg.reload(); pg.wait_for_timeout(500); frame = pg.frames[1]
                check(f"in Grist, before it answers: {'the owner of last time has Breaks in the row' if mark else 'nobody else has'}", (frame.query_selector("#row-breaks") is not None) == bool(mark) and frame.query_selector("#row-checklists") is not None)
            frame.evaluate("() => localStorage.removeItem('test:wait')"); pg.reload(); pg.wait_for_timeout(700); frame = pg.frames[1]
        if api_ok and not short and "Pull_History" in WIDGET.read_text():
            # Grist's answers for an editor who may not read the table, and for a document without it.
            for reply, tables in (("Blocked by table read access rules", ["Pulls", "Pull_History"]), ("[Sandbox] KeyError 'Pull_History'", ["Pulls"])):
                frame.evaluate("(r) => { localStorage.setItem('test:history', r); localStorage.setItem('cl:view', '{\"groupBy\":\"subset\"}'); }", reply)
                pg.reload(); pg.wait_for_timeout(700); frame = pg.frames[1]
                frame.click("#tab-ones")
                if not frame.is_visible('[data-status="3:9"]'): frame.click('.ghead:has-text("Base")')
                frame.click('[data-status="3:9"]'); frame.click('.mi[data-set="pulled"]'); pg.wait_for_timeout(120)
                sent = frame.evaluate("() => (window.sent || []).map((c) => c.map((a) => a[1]))")
                check(f"in Grist, {reply!r}: one call writes {tables} ({sent})", sent == [tables])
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
        for (let y = 0; y < document.documentElement.scrollHeight - innerHeight; y += 74) {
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
        for (let y = 0; y < document.documentElement.scrollHeight - innerHeight; y += 26) {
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
            elif GEAR: pg.click("#custbtn")
            else: open_lists(pg)
            if GEAR or what == "a player's": pg.locator(link).first.click()
            held, bad = pg.evaluate(walk_gv)
            check(f"sticky heading: held at the top of {what} page at {w}px ({held}, {bad[:3]})", held > 0 and not bad)
            pg.close()


def run_group(group):
    """One group of checks, in a process and a browser of its own. Returns what it printed, its results and the page's errors."""
    label, name, args = group
    results.clear(); page_errors.clear()
    out = io.StringIO()
    with contextlib.redirect_stdout(out), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None, args=["--allow-file-access-from-files"])
        # A step that can't find what it needs fails its whole group instead of stopping the run.
        try:
            globals()[name](browser, *args)
        except Exception as e:
            check(f"{label}: stopped early ({type(e).__name__}: {str(e).splitlines()[0]})", False)
        browser.close()
    return out.getvalue(), list(results), list(page_errors)


def main():
    print(f"Testing {WIDGET.relative_to(ROOT)}", flush=True)
    groups = [(f"checklist and 1/1s at {w}px", test_checklist_and_ones, (w,)) for w in (760, 390)] + [
        ("doc without Off_Market", test_without_off_market, ()),
        ("history of 1/1s", test_pull_history, ()),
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
        ("shared view", test_shared_view, ()),
        ("quick wins", test_quick_wins, ()),
        ("remaining review fixes", test_remaining, ()),
        ("product choice", test_product_choice, ()),
        ("row style and View sheet", test_row_and_sheet, ()),
        ("card sequence", test_sequence, ()),
        ("1/1 bonus", test_one_of_one_bonus, ()),
        ("value from boxes", test_value_from_boxes, ()),
        ("site text", test_text, ()),
        ("navigation", test_navigation, ()),
        ("row", test_row, ()),
        ("set switcher", test_set_switcher, ())] + [
        (f"sticky toolbar and back to top at {w}px", test_sticky_and_back_to_top, (w,)) for w in (760, 390)] + [
        ("sticky section headings", test_sticky_headings, ()),
        ("inside a Grist frame", test_in_grist_frame, ())]
    named = [(label, fn.__name__, args) for label, fn, args in groups]
    # The browser's Back and Forward depend on timing, so they run once the rest is done.
    alone = [g for g in named if g[1] == "test_steps"]
    # The longest first, so that nothing long is left for the end.
    together = sorted((g for g in named if g not in alone), key=lambda g: g[1] != "test_sticky_headings")
    passed, errors = [], []
    jobs = int(os.environ.get("JOBS") or os.cpu_count() or 1)
    with concurrent.futures.ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        for batch in (together, alone):
            for text, got, wrong in pool.map(run_group, batch):
                print(text, end="", flush=True); passed += got; errors += wrong
    for e in errors:
        print("PAGE ERROR " + e)
    print(f"{sum(passed)}/{len(passed)} checks passed")
    sys.exit(0 if all(passed) and not errors else 1)


if __name__ == "__main__":
    main()
