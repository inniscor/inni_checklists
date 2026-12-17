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
import copy
import csv
import json
import os
import shutil
import sys
import tempfile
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


def dash_page(browser, w=760, h=900, demo=None, custom=None, doc="pCMKPajFwTiuzyVLySNiMT", sets=SETS, pages=PAGES, storage=None):
    """The Breakdown (breakdown.html beside the widget) in demo mode, like demo_page."""
    js = ("localStorage.clear();"
          f"window.DEMO_DATA={json.dumps(demo or DEMO)};window.DEMO_SETS={json.dumps(sets)};"
          f"window.DEMO_DOC_ID={json.dumps(doc)};window.DEMO_DOC_NAME='Checklist Sandbox';window.DEMO_PAGES={json.dumps(pages)};")
    if custom is not None:
        js += f"localStorage.setItem('cl:customTeams',{json.dumps(json.dumps(custom))});"
    for k, v in (storage or {}).items():
        js += f"localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});"
    f = TMP / f"dash_{w}.html"
    f.write_text(DASH.read_text().replace(PLUGIN_TAG, f"<script>{js}</script>").replace('src="lib/', f'src="{(WIDGET.parent / "lib").as_uri()}/'))
    pg = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
    pg.set_default_timeout(5000)
    pg.on("pageerror", lambda e: page_errors.append(str(e)))
    pg.goto(f.as_uri())
    pg.wait_for_selector("#list .group")
    return pg


def dash_rows(pg):
    return pg.evaluate("() => [...document.querySelectorAll('#list .group')].map((g) => ({ name: g.querySelector('.ghwrap .vname > span').textContent, rank: g.querySelector('.ghwrap .vrk').textContent, value: g.querySelector('.ghwrap .vfig b').firstChild.textContent.trim(), small: g.querySelector('.ghwrap .vfig > small')?.textContent || '', open: g.querySelector('.rowmain').getAttribute('aria-expanded') === 'true' }))")


def dash_players(pg, team):
    return pg.evaluate("(t) => [...document.querySelectorAll(`#list .group[data-group=\"${CSS.escape(t)}\"] .prow`)].map((r) => ({ name: r.querySelector('.vname > span')?.textContent, rank: r.querySelector('.vrk')?.textContent }))", team)


def dash_flip(pg, team, player=None):
    sel = f'.gstats[data-flip="{team}"]' + (f'[data-player="{player}"]' if player else ':not([data-player])')
    pg.wait_for_function("() => !document.querySelector('.flip-out, .flip-in')")
    pg.click(sel)
    pg.wait_for_selector(f'.group.flipped[data-group="{team}"] .ss-panel')
    pg.wait_for_function("() => !document.querySelector('.flip-out, .flip-in')")


def dash_back(pg, how="escape"):
    if how == "escape":
        pg.keyboard.press("Escape")
    else:
        pg.click(".group.flipped .ss-foot [data-flip]")
    pg.wait_for_function("() => !document.querySelector('.group.flipped') && !document.querySelector('.flip-out, .flip-in')")


def sort_by(pg, key):
    """Pick a Sort by option from the sort menu (shared by both pages, lib/view.js)."""
    pg.click("#sortbtn")
    pg.click(f'.menu [data-sort="{key}"], .sheet [data-sort="{key}"]')
    pg.wait_for_function("(k) => document.querySelector('#sortbtn')?.dataset.sortCurrent === k", arg=key)


def view_pick(pg, group=None, sort=None, done=True):
    """Phones: pick a grouping or a sort in the View sheet (lib/view.js)."""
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
    check("breakdown: set name from sets.json, view button reads Breakdown",
          pg.inner_text("#setbtn").strip() == "Prizm Black" and pg.inner_text("#viewbtn").strip() == "Breakdown")
    check("dashboard: no player weights, no tabs (Break needs value)",
          pg.is_hidden(".tabbar") and pg.get_attribute("#tab-default", "aria-selected") == "true")
    check("dashboard: no filters; search, Group by (Team, Player) and Sort by, like the checklist",
          pg.query_selector("#fbtn, #filters") is None and pg.is_visible("#q") and pg.is_visible("#sortbtn")
          and pg.evaluate("() => [...document.querySelectorAll('#groupby button')].map((b) => b.textContent)") == ["Team", "Player"]
          and pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true")
    check("dashboard: Sort by offers A–Z and the stats; without weights it sorts by Cards",
          sort_options(pg) == ["A–Z", "Cards", "Autos", "Case Hit/SSP", "1/1s pulled"] and pg.get_attribute("#sortbtn", "data-sort-current") == "cards")
    check("dashboard: by default teams are ranked by cards (shared cards count half; ties by numbered copies, then name)",
          [r["name"] for r in dash_rows(pg)] == ["Gotham FC", "Kansas City Current", "Angel City FC", "Washington Spirit", "Houston Dash", "Portland Thorns FC"])
    sort_by(pg, "autos")
    rows = dash_rows(pg)
    check("dashboard: Sort by Autos reorders (ties broken by numbered copies, then name)",
          [r["name"] for r in rows] == ["Kansas City Current", "Angel City FC", "Washington Spirit", "Gotham FC", "Houston Dash", "Portland Thorns FC"])
    check("dashboard: each team shows its rank and the ranked number, closed", rows[0]["rank"] == "1" and rows[0]["value"] == "1" and not any(r["open"] for r in rows))
    check("dashboard: team cards are tinted with their color", "#D5F1F1" in (pg.get_attribute('.group[data-group="Kansas City Current"] .ghwrap', "style") or "").upper())
    check("dashboard: the share shows as a bar along the bottom edge, full for the leader",
          pg.evaluate("() => document.querySelector('#list .group .ghwrap .vedge i').style.width") == "100%")
    pg.click('.rowmain[data-toggle="Kansas City Current"]')
    kc = dash_players(pg, "Kansas City Current")
    check("dashboard: clicking a team opens its players, ranked the same way", [p["name"] for p in kc] == ["Temwa Chawinga", "Croix Bethune"])
    check("dashboard: player ranks are across the whole set", kc[0]["rank"] == "1" and kc[1]["rank"] != "2")
    check("dashboard: one row style: no sublines, the number names its unit, its share under it",
          pg.query_selector(".ghwrap .vname small") is None and pg.inner_text(".ghwrap .vfig b") == "1 auto"
          and pg.evaluate("() => document.querySelector('.ghwrap .vfig > small').textContent").endswith("of the set"))
    check("dashboard: player rows use the same row", pg.query_selector(".prow .vrow .vfig b") is not None and pg.query_selector(".prow .vedge") is not None)
    check("dashboard: each player has a chart button", pg.query_selector('.prow .gstats[data-player="Temwa Chawinga"]') is not None)
    pg.click('.rowmain[data-toggle="Kansas City Current"]')
    check("dashboard: clicking it again closes it", dash_players(pg, "Kansas City Current") == [])

    dash_flip(pg, "Kansas City Current")
    check("dashboard: the team's chart button flips the card to the team's stats", metric(pg, "Kansas City Current", "autos")["share"] == "33.3% of the set's autos")
    check("dashboard: the rest of the list dims and can't be used", pg.evaluate("() => [...document.querySelectorAll('#list .group:not(.flipped)')].every((g) => g.inert)"))
    dash_back(pg)
    pg.click('.rowmain[data-toggle="Kansas City Current"]')
    dash_flip(pg, "Kansas City Current", "Temwa Chawinga")
    head = pg.inner_text('.group.flipped .ghwrap .vname')
    tc = metric(pg, "Kansas City Current", "autos")
    check("dashboard: a player's chart button flips the whole team card to her stats, headed by her own row",
          head.startswith("Temwa Chawinga") and "Kansas City Current" in head and tc["rank"].endswith("of 9 players")
          and pg.inner_text('.group.flipped .ghwrap .vrk') == "1")
    check("dashboard: the flipped card hides the player rows", pg.query_selector(".group.flipped .prow") is None)
    dash_back(pg, "button")
    check("dashboard: Back to the list returns to the open team", [p["name"] for p in dash_players(pg, "Kansas City Current")] == ["Temwa Chawinga", "Croix Bethune"])

    pg.fill("#q", "rodman")
    check("dashboard: typing a player's name shows her team, open, with only her",
          [r["name"] for r in dash_rows(pg)] == ["Washington Spirit"] and [p["name"] for p in dash_players(pg, "Washington Spirit")] == ["Trinity Rodman"])
    pg.fill("#q", "gotham")
    check("dashboard: typing a team's name shows the team as it is", [r["name"] for r in dash_rows(pg)] == ["Gotham FC"] and not dash_rows(pg)[0]["open"])
    pg.fill("#q", "zzz")
    check("dashboard: no match shows 0 in the count and Clear all in the list, like the checklist",
          pg.inner_text("#count").startswith("0 of 6 teams") and pg.inner_text("#list").strip() == "Clear all")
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

    team = {"on": True, "teams": [{"id": "t1", "name": "Trinity Squared", "color": "#7048E8", "players": ["Trinity Rodman", "Temwa Chawinga"]}]}
    pg = dash_page(browser, custom=team)
    sort_by(pg, "autos")
    rows = dash_rows(pg)
    check("dashboard: custom teams apply (Trinity Squared leads on autos, Washington is gone)",
          rows[0]["name"] == "Trinity Squared" and rows[0]["value"] == "2" and "Washington Spirit" not in [r["name"] for r in rows])
    pg.click('.rowmain[data-toggle="Trinity Squared"]')
    check("dashboard: a custom team opens to its claimed players", sorted(p["name"] for p in dash_players(pg, "Trinity Squared")) == ["Temwa Chawinga", "Trinity Rodman"])
    check("dashboard: Customize shows its dot", pg.is_visible("#custbtn .cdot"))
    pg.click("#custbtn")
    check("dashboard: the Customize drawer opens", pg.is_visible("#ctdrawer"))
    pg.uncheck("#cton")
    pg.keyboard.press("Escape")
    check("dashboard: turning custom teams off in its drawer updates the list", "Washington Spirit" in [r["name"] for r in dash_rows(pg)] and pg.is_hidden("#custbtn .cdot"))
    check("dashboard: the change is saved for the checklist too", stored_teams(pg)["on"] is False)
    pg.close()

    pg = dash_page(browser, w=390)
    pg.click('.rowmain[data-toggle="Gotham FC"]')
    check("dashboard: team cards and player rows fit on a phone",
          pg.evaluate("() => [...document.querySelectorAll('.group, .prow')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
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


def test_value(browser):
    if not DASH.exists():
        return
    # Without weights: no Value option, no Value row.
    pg = dash_page(browser)
    check("value: no player weights, no Value % in Sort by", "Value %" not in sort_options(pg))
    dash_flip(pg, "Gotham FC")
    check("value: no player weights, no Value row on the stats card", pg.query_selector('.group.flipped .ss-row[data-metric="value"]') is None)
    pg.close()

    pg = dash_page(browser, demo=valued_demo())
    check("value: with weights, Value % follows A–Z in Sort by and is the default",
          sort_options(pg) == ["A–Z", "Value %", "Cards", "Autos", "Case Hit/SSP", "1/1s pulled"] and pg.get_attribute("#sortbtn", "data-sort-current") == "value")
    sub = lambda: pg.evaluate("() => document.querySelector('#list .group .ghwrap .vfig > small').textContent")
    check("value: sorted by Value %, the line under it counts cards and autos, no points",
          "pts" not in sub() and "card" in sub() and "auto" in sub())
    rows = dash_rows(pg)
    # Washington: Rodman base 11 + auto 33. KC: Temwa 4 + 12 (auto) + her half of Bethune/Temwa (4) + her part of the
    # Gotham/KC dual (4), Bethune 5. Gotham: Rose 6, Esther 3, Rose/Shaw 12, Esther's part of the dual 3.
    # Shown as shares of the set's 128 points (Washington 44 = 34.4%); the points themselves never show.
    check("value: teams ranked by share of value, a dual card credits each club its own player's points",
          [(r["name"], r["value"]) for r in rows] == [("Washington Spirit", "34.4%"), ("Kansas City Current", "22.7%"), ("Gotham FC", "18.8%"),
                                                      ("Angel City FC", "15.6%"), ("Portland Thorns FC", "6.3%"), ("Houston Dash", "2.3%")])
    check("value: no second percentage beside the Value %", "%" not in sub())
    pg.click('.group[data-group="Kansas City Current"] .rowmain')
    check("value: players ranked by their own points, with set-wide ranks",
          dash_players(pg, "Kansas City Current") == [{"name": "Temwa Chawinga", "rank": "2"}, {"name": "Croix Bethune", "rank": "8"}])
    dash_flip(pg, "Kansas City Current", "Temwa Chawinga")
    t = pg.inner_text(".group.flipped .ss-row[data-metric='value']").replace("\n", " ")
    check("value: the stats card leads with Value % (share and rank, no points)",
          pg.evaluate("() => document.querySelector('.group.flipped .ss-row').dataset.metric") == "value"
          and "value %" in t.lower() and "18.8%" in t and "#2 of 9 players" in t and "18.8% of the set's value" in t and "points" not in t)
    dash_back(pg)
    sort_by(pg, "cards")
    check("value: picking Cards sorts by card count and is saved",
          pg.inner_text("#sortbtn").strip() == "Cards" and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "cards")
    check("value: sorted by Cards, the number names its unit and the line under it is its share, no points",
          "pts" not in sub() and sub().endswith("of the set") and pg.inner_text("#list .group .vfig b").endswith("cards"))
    pg.close()

    # The Checklist's stats card shows the same points (groups stay alphabetical).
    pg = demo_page(browser, by="team", demo=valued_demo())
    pg.click('.gstats[data-gstats="tKansas City Current"]')
    pg.wait_for_selector('.group.flipped .ss-panel')
    t = pg.inner_text(".group.flipped .ss-row[data-metric='value']").replace("\n", " ")
    check("value: the Checklist's stats card leads with the team's Value % (22.7%, no points)",
          pg.evaluate("() => document.querySelector('.group.flipped .ss-row').dataset.metric") == "value"
          and "22.7%" in t and "points" not in t)
    pg.close()

    team = {"on": True, "teams": [{"id": "t1", "name": "Temwa Fan Club", "color": "#7048E8", "players": ["Temwa Chawinga"]}]}
    pg = dash_page(browser, demo=valued_demo(), custom=team)
    vals = {r["name"]: r["value"].split()[0] for r in dash_rows(pg)}
    check("value: a custom team takes its players' points from shared cards; the other club keeps its own player's",
          vals["Temwa Fan Club"] == "18.8%" and vals["Kansas City Current"] == "3.9%" and vals["Gotham FC"] == "18.8%")
    pg.close()

    pg = demo_page(browser, "checklist", by="team", demo=valued_demo())
    t = stats_panel(pg, "tWashington Spirit")
    check("value: the checklist's stats card shows Value % with no point count", "34.4%" in t and "points" not in t)
    pg.close()


def test_break(browser):
    """The Break tab: a break price split over teams (or players) by their share of the set's value."""
    if not DASH.exists():
        return
    vals = lambda: [(r["name"], r["value"]) for r in dash_rows(pg)]
    small = lambda: pg.evaluate("() => document.querySelector('#list .group .ghwrap .vfig > small').textContent")
    pg = dash_page(browser, demo=valued_demo())
    check("break: enabled when the doc has player weights", not pg.is_disabled("#tab-break"))
    v = valued_demo(); del v["Products"]["Box_Price"]
    pv = dash_page(browser, demo=v)
    check("break: hidden from anyone who can't read Products.Box_Price (owner-only)", pv.is_hidden(".tabbar") and pv.is_hidden("#breakbar"))
    pv.close()
    check("break: price box hidden on the Default tab", pg.is_hidden("#breakbar") and pg.is_visible("#sortbtn"))
    pg.click("#tab-break")
    check("break: tab selected; price box shown, with the same Group by and Sort by",
          pg.get_attribute("#tab-break", "aria-selected") == "true" and pg.is_visible("#breakbar") and pg.is_visible("#sortbtn")
          and pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true")
    check("break: without a price, teams show their share of the value; the summary just counts teams",
          vals()[0] == ("Washington Spirit", "34.4%") and pg.inner_text("#count").strip() == "6 teams" and pg.is_visible(".tabbar"))
    pg.fill("#price", "1,000")
    rows = vals()
    check("break: a price turns each team's share into its cost, ranked by value",
          rows[:3] == [("Washington Spirit", "$344"), ("Kansas City Current", "$227"), ("Gotham FC", "$188")] and small() == "34.4%")
    check("break: team costs are whole dollars that add up exactly to the break price",
          all("." not in v for _, v in rows) and sum(int(v.replace("$", "").replace(",", "")) for _, v in rows) == 1000)
    check("break: the summary names the price", "$1,000 break" in pg.inner_text("#count"))
    check("break: the price box keeps focus while typing", pg.evaluate("() => document.activeElement.id") == "price")
    pg.fill("#price", "$80")
    rows = vals()
    check(f"break: a small break still prices spots in whole dollars that add up ({rows})",
          all("." not in v for _, v in rows) and sum(int(v[1:]) for _, v in rows) == 80)
    pg.click('.group[data-group="Kansas City Current"] .rowmain')
    costs = pg.evaluate("() => [...document.querySelectorAll('.group[data-group=\"Kansas City Current\"] .prow .vfig b')].map((b) => b.textContent)")
    check(f"break: a team opens to its players' costs, in whole dollars ({costs})", len(costs) == 2 and all(c.startswith("$") and "." not in c for c in costs))
    pg.click('#groupby [data-group="player"]')
    rows = vals()
    check("break: Group by Player lists every player, ranked by value, with her cost",
          len(rows) == 9 and rows[0][0] == "Trinity Rodman" and rows[1][0] == "Temwa Chawinga" and sum(int(v[1:]) for _, v in rows) == 80
          and pg.inner_text("#count").startswith("9 players"))
    check("break: a player's row names her team under her name",
          pg.evaluate("() => document.querySelector('#list .group .vname small').textContent").startswith("Washington Spirit"))
    pg.fill("#q", "gotham")
    check("break: searching a team name shows its players", {n for n, _ in vals()} == {"Rose Lavelle", "Esther Gonzalez", "Jaedyn Shaw"})
    pg.fill("#q", "")
    dash_flip(pg, "Trinity Rodman", "Trinity Rodman")
    check("break: a player's chart button flips her card to her stats", "34.4%" in pg.inner_text(".group.flipped .ss-row[data-metric='value']"))
    dash_back(pg)
    pg.fill("#price", "abc")
    check("break: a price that isn't a number counts as none", vals()[0] == ("Trinity Rodman", "34.4%"))
    pg.click("#tab-default")
    check("break: back on Default, the grouping carries over (by Player) and values are shares again",
          pg.is_hidden("#breakbar") and pg.get_attribute('#groupby [data-group="player"]', "aria-pressed") == "true" and vals()[0] == ("Trinity Rodman", "34.4%"))
    pg.close()

    # Boxes from the doc's Products: a count and a box price each (Box_Price prefilled), plus Other.
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, None], "Autos_Per_Box": [2, 3]}
    pg = dash_page(browser, demo=d)
    pg.click("#tab-break")
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    check("boxes: one line per product, box price from the doc, count 0, minus disabled",
          pg.evaluate("() => [...document.querySelectorAll('#breakbar .bline[data-prod] .bname strong')].map((x) => x.textContent)") == ["Hobby", "Hobby FOTL"]
          and pg.input_value(line(1) + " .bprice") == "150" and pg.input_value(line(2) + " .bprice") == ""
          and pg.inner_text(line(1) + " output") == "0" and pg.is_disabled(line(1) + ' [data-step="-1"]')
          and pg.text_content(line(1) + " .btip") == "2 autos per box" and pg.is_hidden(line(1) + " .btip"))
    check("boxes: no boxes, no price", pg.inner_text("#btotal") == "$—" and vals()[0] == ("Washington Spirit", "34.4%"))
    pg.click(line(1) + ' [data-step="1"]'); pg.click(line(1) + ' [data-step="1"]')
    check("boxes: two Hobby boxes make a $300 break and price the spots",
          pg.inner_text(line(1) + " .bsum") == "$300" and pg.inner_text("#btotal") == "$300"
          and vals()[0] == ("Washington Spirit", "$104") and sum(int(v[1:]) for _, v in vals()) == 300 and "$300 break (2 boxes)" in pg.inner_text("#count"))
    pg.fill("#price", "50")
    check("boxes: Other adds to the boxes", pg.inner_text("#btotal") == "$350" and "(2 boxes + other)" in pg.inner_text("#count"))
    pg.click(line(2) + ' [data-step="1"]')
    check("boxes: a counted box without a price holds the break price at $— (no spot costs) and marks its price box",
          pg.inner_text(line(2) + " .bsum") == "$—" and pg.inner_text("#btotal") == "$—" and vals()[0] == ("Washington Spirit", "34.4%")
          and pg.get_attribute(line(2) + " .bprice", "aria-invalid") == "true" and "break" not in pg.inner_text("#count"))
    pg.fill(line(2) + " .bprice", "200")
    check("boxes: typing a box price adds the box", pg.inner_text(line(2) + " .bsum") == "$200" and pg.inner_text("#btotal") == "$550"
          and pg.evaluate("() => document.activeElement.classList.contains('bprice')"))
    pg.fill(line(1) + " .bprice", "175")
    check("boxes: a doc's box price can be typed over", pg.inner_text("#btotal") == "$600")
    pg.click(line(1) + ' [data-step="-1"]')
    check("boxes: minus takes a box away", pg.inner_text(line(1) + " output") == "1" and pg.inner_text("#btotal") == "$425")
    pg.close()

    pg = dash_page(browser, w=390, demo=d)
    pg.click("#tab-break"); pg.click(line(1) + ' [data-step="1"]'); pg.fill("#price", "2350")
    check("break: box lines and costs fit on a phone",
          pg.evaluate("() => [...document.querySelectorAll('#breakbar, #breakbar .bline > *, .group')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
    view_pick(pg, group="player")
    check("break: player cards fit on a phone", pg.evaluate("() => [...document.querySelectorAll('.group')].every((g) => g.getBoundingClientRect().right <= innerWidth)"))
    pg.screenshot(path=str(TMP / "break_390.png"), full_page=True)
    pg.close()


def boxes_demo():
    d = valued_demo()
    d["Products"] = {"id": [1, 2], "Product": ["Hobby", "Hobby FOTL"], "Box_Price": [150, None], "Autos_Per_Box": [2, 3]}
    return d


def test_saved_break(browser):
    """Break prices stick: boxes, typed prices and Other are saved per set in this browser, with a share code."""
    if not DASH.exists():
        return
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    stored = lambda pg: pg.evaluate("() => JSON.parse(localStorage.getItem('cl:breaks') || 'null')")
    pg = dash_page(browser, demo=boxes_demo())
    pg.click("#tab-break")
    pg.click(line(1) + ' [data-step="1"]'); pg.click(line(1) + ' [data-step="1"]'); pg.click(line(2) + ' [data-step="1"]')
    pg.fill(line(2) + " .bprice", "200"); pg.fill("#price", "50")
    saved = stored(pg)
    s = (saved or {}).get("sets", {}).get("pCMKPajFwTiuzyVLySNiMT", {})
    check("saved break: boxes, the typed price and Other are saved under this doc, with the set's name",
          s.get("boxes") == {"hobby": {"qty": 2}, "hobby fotl": {"qty": 1, "price": 200}} and s.get("other") == 50 and s.get("name") == "Prizm Black")
    check("saved break: the Break tab is remembered", pg.evaluate("() => JSON.parse(localStorage.getItem('cl:breakdownTab'))") == "break")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), storage={"cl:breaks": saved, "cl:breakdownTab": "break"})
    check("saved break: on the next visit the Break tab opens with the break as it was left",
          pg.get_attribute("#tab-break", "aria-selected") == "true" and pg.inner_text(line(1) + " output") == "2"
          and pg.input_value(line(2) + " .bprice") == "200" and pg.input_value("#price") == "50" and pg.inner_text("#btotal") == "$550"
          and "$550 break (3 boxes + other)" in pg.inner_text("#count"))
    pg.fill(line(1) + " .bprice", "175")
    pg.fill(line(1) + " .bprice", "")
    pg.click("#q")
    check("saved break: clearing a typed box price goes back to the doc's",
          pg.input_value(line(1) + " .bprice") == "150" and "price" not in stored(pg)["sets"]["pCMKPajFwTiuzyVLySNiMT"]["boxes"]["hobby"])
    pg.click("#custbtn")
    sec = pg.inner_text("#bksec")
    check("saved break: the Customize drawer has a Break section after My teams, with this set's break",
          pg.evaluate("() => [...document.querySelectorAll('#ctpanel > .ctsection')].map((x) => x.id)") == ["ctteams", "bksec"]
          and "Prizm Black" in sec and "$550" in sec and "2 × Hobby" in sec and "1 × Hobby FOTL" in sec and "Other" in sec and "3 boxes" in sec)
    pg.click("#bksharebtn")
    code = pg.input_value("#bkcode")
    check("saved break: Share/import gives a BK1 code", code.startswith("BK1:"))
    pg.click("#bkreset")
    check("saved break: Reset asks once more", pg.inner_text("#bkreset").strip() == "Reset break?" and pg.inner_text("#btotal") == "$550")
    pg.click("#bkreset")
    check("saved break: Reset clears this set's break (back to the doc's prices, no boxes)",
          pg.inner_text("#btotal") == "$—" and pg.inner_text(line(1) + " output") == "0" and pg.input_value(line(1) + " .bprice") == "150"
          and pg.input_value("#price") == "" and stored(pg)["sets"] == {} and pg.query_selector("#bkreset") is None)
    pg.fill("#bkimport", code); pg.click("#bkdoimport")
    check("saved break: importing the code brings it back", pg.inner_text("#btotal") == "$550" and pg.inner_text(line(1) + " output") == "2")
    pg.click("#bksharebtn"); pg.fill("#bkimport", "CT1:abc"); pg.click("#bkdoimport")
    check("saved break: a code that isn't a break code is refused", pg.inner_text("#toast") == "Unrecognized code" and pg.inner_text("#btotal") == "$550")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), doc="9Abbfx43q1qk", storage={"cl:breaks": saved})
    pg.click("#tab-break")
    pg.click("#custbtn")
    check("saved break: each set keeps its own break; another set starts empty (no card in Customize)",
          pg.inner_text("#btotal") == "$—" and pg.query_selector("#bksec .bkcard") is None)
    pg.click("#bksharebtn")
    check("saved break: Share/import still offers the other set's code", pg.input_value("#bkcode").startswith("BK1:"))
    pg.close()

    v = boxes_demo(); del v["Products"]["Box_Price"]
    pg = dash_page(browser, demo=v, storage={"cl:breaks": saved})
    pg.click("#custbtn")
    check("saved break: no Break section for anyone who can't read box prices", pg.query_selector("#bksec") is None)
    pg.close()

    pg = demo_page(browser, "checklist", by="team", demo=boxes_demo(), storage={"cl:breaks": saved})
    pg.click("#custbtn")
    check("saved break: the checklist's Customize drawer shows the same Break section",
          pg.query_selector("#bksec") is not None and "$550" in pg.inner_text("#bksec"))
    pg.close()


def group_names(pg):
    return pg.evaluate("() => [...document.querySelectorAll('#list .group')].map((g) => g.querySelector('.vname > span').textContent)")


def test_shared_view(browser):
    """Group by and Sort by: the same controls on every tab and page, one saved choice."""
    AUTOS = ["Kansas City Current", "Angel City FC", "Washington Spirit", "Gotham FC", "Houston Dash", "Portland Thorns FC"]
    pg = demo_page(browser, "checklist", by="team", sort="name")
    check("view: the checklist has the same Group by and Sort by controls as the Breakdown",
          pg.evaluate("() => [...document.querySelectorAll('#groupby button')].map((b) => b.textContent)") == ["Subset", "Team", "Player"]
          and sort_options(pg) == ["A–Z", "Cards", "Autos", "Case Hit/SSP", "1/1s pulled"])
    sort_by(pg, "autos")
    check("view: Sort by Autos orders the checklist's teams like the Breakdown", [n for n in group_names(pg) if n in AUTOS] == AUTOS)
    check("view: the sorted number shows in each team's header, with its rank", pg.inner_text('.group[data-group="tKansas City Current"] .vfig b') == "1 auto"
          and pg.inner_text('.group[data-group="tKansas City Current"] .vrk') == "1")
    pg.click('.tab[data-tab="ones"]')
    check("view: the 1/1s tab keeps the grouping and the order", pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true"
          and pg.get_attribute("#sortbtn", "data-sort-current") == "autos" and [n for n in group_names(pg) if n in AUTOS][0] == "Kansas City Current")
    pg.click('#groupby [data-group="player"]')
    view = pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view'))")
    check("view: one saved choice for every tab", view == {"groupBy": "player", "sortBy": "autos"})
    pg.click('.tab[data-tab="checklist"]')
    check("view: back on the Checklist tab, it's by Player too", pg.get_attribute('#groupby [data-group="player"]', "aria-pressed") == "true")
    pg.click('#groupby [data-group="subset"]')
    sort_by(pg, "name")
    check("view: grouped by Subset, A–Z reads Set order and keeps the set's order",
          pg.inner_text("#sortbtn").strip() == "Set order" and group_names(pg)[0] == "Base")
    pg.close()

    pg = dash_page(browser, storage={"cl:view": {"groupBy": "player", "sortBy": "autos"}})
    check("view: the Breakdown opens with the checklist's choice (by Player, sorted by Autos)",
          pg.get_attribute('#groupby [data-group="player"]', "aria-pressed") == "true" and pg.inner_text("#sortbtn").strip() == "Autos"
          and pg.inner_text("#count").startswith("9 players"))
    pg.close()

    pg = dash_page(browser, storage={"cl:view": {"groupBy": "subset", "sortBy": "name"}})
    names = [r["name"] for r in dash_rows(pg)]
    check("view: Subset isn't on the Breakdown, so it groups by Team and keeps the saved choice",
          pg.get_attribute('#groupby [data-group="team"]', "aria-pressed") == "true"
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).groupBy") == "subset")
    rows = {r["name"]: r for r in dash_rows(pg)}
    check("view: sorted A–Z, the Breakdown lists teams by name, shows Cards, and has no ranks",
          names == sorted(names) and all(r["rank"] == "" for r in rows.values()) and rows["Gotham FC"]["value"] == "4")
    pg.click("#allgroups")
    check("view: Expand all opens every team on the Breakdown", all(r["open"] for r in dash_rows(pg)) and pg.inner_text("#allgroups") == "Collapse all")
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
    sort_by(pg, "pulled")
    rows = dash_rows(pg)
    live = {r["name"]: r["rank"] for r in rows}
    check("ranks: sorted by 1/1s pulled, equal numbers share a rank and ranks follow the order",
          [int(r["rank"]) for r in rows] == sorted(int(r["rank"]) for r in rows) and live["Angel City FC"] == live["Washington Spirit"])
    sort_by(pg, "cards")
    check("units: a count names its unit, with its share under it", pg.inner_text("#list .group .vfig b").endswith("cards") and "of the set" in pg.inner_text("#list .group .vfig > small"))
    check("aria: the count is the live region, not the list",
          pg.get_attribute("#count", "aria-live") == "polite" and pg.get_attribute("#list", "aria-live") is None)
    pg.focus('#groupby [data-group="player"]'); pg.keyboard.press("Enter")
    check("focus: choosing a grouping with the keyboard keeps focus on it",
          pg.evaluate("() => document.activeElement.matches('#groupby [data-group=\"player\"]')"))
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), storage={"cl:view": {"groupBy": "team", "sortBy": "autos"}, "cl:breakdownTab": "break"})
    check("break: Sort by offers A–Z and Value % only, so a saved Autos sort shows as Value % (and stays saved)",
          sort_options(pg) == ["A–Z", "Value %"] and pg.get_attribute("#sortbtn", "data-sort-current") == "value"
          and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view')).sortBy") == "autos")
    pg.click("#tab-default")
    check("break: back on Default, the saved Autos sort is used", pg.get_attribute("#sortbtn", "data-sort-current") == "autos")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), w=390, storage={"cl:breakdownTab": "break"})
    small = pg.evaluate("""() => [...document.querySelectorAll('#groupby button, #sortbtn, #allgroups, .step button')]
        .filter((b) => b.offsetParent).map((b) => b.getBoundingClientRect().height).filter((h) => h < 40)""")
    check(f"phone: Group by, Sort by, Expand all and the box steppers are at least 40px tall ({small})", small == [])
    pg.close()

    pg = demo_page(browser, "ones", by="subset")
    if pg.inner_text("#allgroups") == "Expand all":
        pg.click("#allgroups")
    pg.click(".par.status.live >> nth=0")
    pg.click('.menu [data-set="pulled"], .sheet [data-set="pulled"]')
    pg.wait_for_timeout(300)
    check("focus: after marking a 1/1, focus is back on its status pill", pg.evaluate("() => document.activeElement.matches('.par.status')"))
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
    pg = dash_page(browser, demo=d, storage={"cl:breakdownTab": "break"})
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
    pg.click(line(1) + ' [data-step="1"]'); pg.click(line(1) + ' [data-step="1"]')
    got, want = costs(pg), {t: 300 * s for t, s in hobby_box_shares(d).items()}
    check(f"box facts: two Hobby boxes split $300 by the box's value, as the spec works it out ({got})",
          sum(got.values()) == 300 and all(abs(got.get(t, 0) - v) <= 1 for t, v in want.items()))
    rows = dash_rows(pg)
    check("box facts: rows rank by cost, with the share of the break under each cost",
          [r["name"] for r in rows] == sorted(got, key=lambda t: -got[t]) and abs(float(rows[0]["small"].rstrip("%")) - 100 * got[rows[0]["name"]] / 300) < 0.4)
    hobby = got
    pg.click(line(2) + ' [data-step="1"]')
    one = costs(pg)
    pg.click(line(2) + ' [data-step="1"]'); pg.click(line(2) + ' [data-step="1"]')
    three = costs(pg)
    share = lambda c, t: c.get(t, 0) / sum(c.values())
    check(f"box facts: box counts matter: more FOTL boxes shift the shares toward the FOTL autos' teams ({one} → {three})",
          sum(one.values()) == 650 and sum(three.values()) == 1350 and share(three, "Washington Spirit") > share(one, "Washington Spirit") > share(hobby, "Washington Spirit"))
    pg.fill("#price", "100")
    other = costs(pg)
    check("box facts: Other is split in the same proportions as the boxes",
          sum(other.values()) == 1450 and all(abs(other[t] - three[t] * 1450 / 1350) <= 1 for t in three))
    pg.close()

    # A pulled 1/1 lowers that card's team: the copy leaves its pool (and its 1/1 bonus, where the doc has one, ends).
    pulled = box_demo(extra_pulls=[(3, 9)])  # Rodman's base Gold Vinyl
    for dd, lab in [(d, "before"), (pulled, "after")]:
        pg = dash_page(browser, demo=dd, storage={"cl:breakdownTab": "break"})
        pg.click(line(1) + ' [data-step="1"]'); pg.fill("#price", "850")
        if lab == "before":
            before = costs(pg)
        else:
            after = costs(pg)
        pg.close()
    check(f"box facts: a pulled 1/1 lowers its team's cost ({before['Washington Spirit']} → {after['Washington Spirit']})",
          after["Washington Spirit"] < before["Washington Spirit"] and sum(after.values()) == 1000)

    # Value_Settings: a factor on a kind scales its pulls; the model follows the doc's settings.
    f = box_demo(settings={"Autos": 3})
    pg = dash_page(browser, demo=f, storage={"cl:breakdownTab": "break"})
    pg.click(line(1) + ' [data-step="1"]')
    got, want = costs(pg), {t: 150 * s for t, s in hobby_box_shares(f, {"Autos": 3}).items()}
    check(f"box facts: an Autos factor of 3 weighs autos three times as much ({got})", all(abs(got.get(t, 0) - v) <= 1 for t, v in want.items())
          and got["Washington Spirit"] > hobby["Washington Spirit"] / 2)
    pg.close()

    # A kind the listing leaves out is named as a gap; a product without facts falls back to card-point shares.
    g = box_demo(facts=[(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False)])
    pg = dash_page(browser, demo=g, storage={"cl:breakdownTab": "break"})
    check("box facts: a kind with no rate is named", pg.text_content(line(1) + " .btip") == "1 auto · 6 parallels · inserts —")
    check("box facts: a product without facts or autos per box has no info button", pg.query_selector(line(2) + " .binfo") is None)
    pg.click(line(2) + ' [data-step="1"]')
    plain = costs(pg)
    pg.close()
    v = box_demo(facts=[])
    pg = dash_page(browser, demo=v, storage={"cl:breakdownTab": "break"})
    pg.click(line(2) + ' [data-step="1"]')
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

    pg = demo_page(browser, "checklist", by="team", sort="value", demo=d)
    got = {t: pct(pg.inner_text(f'.group[data-group="t{t}"] .vfig b')) for t in want}
    check(f"value from boxes: Checklist Value % is each team's share of the box, as the spec works it out ({got})",
          all(abs(got[t] - want[t]) < 0.06 for t in want))
    pg.close()

    pg = dash_page(browser, demo=d)
    rows = {r["name"]: pct(r["value"]) for r in dash_rows(pg)}
    check(f"value from boxes: the Breakdown's Default tab shows the same Value % ({rows})", all(abs(rows[t] - want[t]) < 0.06 for t in want))
    pg.close()

    # Not enough facts (a kind the box holds has no rate), or none: Value % is card points, as before.
    shares = {}
    for lab, facts in [("gap", [(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False)]), ("none", [])]:
        pg = demo_page(browser, "checklist", by="team", sort="value", demo=hobby_only_demo(facts))
        shares[lab] = {t: pg.inner_text(f'.group[data-group="t{t}"] .vfig b') for t in want}
        pg.close()
    check(f"value from boxes: with a gap in the box facts, Value % falls back to card points ({shares['gap']})",
          shares["gap"] == shares["none"] and any(abs(pct(shares["none"][t]) - want[t]) > 0.5 for t in want))

    # The box list: rates under one in two read as odds, and a single-version line is named by its set.
    o = hobby_only_demo([(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False),
                         (1, "Inserts", None, 0.25, "Estimate", False), (1, "Specific", ["L", 10], 0.1, "Estimate", True)])
    pg = dash_page(browser, demo=o, storage={"cl:breakdownTab": "break"})
    note = pg.text_content('#breakbar .bline[data-prod="1"] .btip')
    check(f"box list: small rates read as odds and a base-version line is named by its set ({note})",
          note == "1 auto · 6 parallels · inserts 1 in 4 (estimate) · Connections 1 in 10 (estimate)")
    pg.close()


def test_remaining(browser):
    """UX review, Dec 10: break by product, pulled counts, viewers, focus, keyboard tabs, phone box lines."""
    line = lambda pid: f'#breakbar .bline[data-prod="{pid}"]'
    def stat(pg, team, m):
        dash_flip(pg, team)
        v = metric(pg, team, m)["big"]
        dash_back(pg)
        pg.wait_for_function("() => !document.querySelector('.group.flipped, .flip-out, .flip-in')")
        return v
    pg = dash_page(browser, demo=fotl_demo(), storage={"cl:breakdownTab": "break"})
    check("break by product: with no boxes counted, the Break tab counts the whole set", stat(pg, "Kansas City Current", "autos") == "1")
    pg.click(line(1) + ' [data-step="1"]')
    names = [r["name"] for r in dash_rows(pg)]
    check("break by product: a Hobby-only break leaves out the FOTL-only autos", stat(pg, "Kansas City Current", "autos") == "0" and len(names) == 6)
    pg.click(line(1) + ' [data-step="-1"]'); pg.click(line(2) + ' [data-step="1"]')
    names = sorted(r["name"] for r in dash_rows(pg))
    check(f"break by product: a FOTL-only break counts only the teams with FOTL cards ({names})",
          names == ["Angel City FC", "Kansas City Current", "Washington Spirit"])
    rows = dash_rows(pg)
    check(f"break: rows show the spot's cost with its share under it ({rows[0]})", rows[0]["value"].startswith("$") and rows[0]["small"].endswith("%"))
    pg.click("#tab-default")
    check("Default tab: the whole set, and 1/1s count as pulled", stat(pg, "Kansas City Current", "autos") == "1" and metric is not None)
    pg.focus("#tab-default"); pg.keyboard.press("ArrowRight")
    check("tabs: the right arrow selects the next tab and keeps focus on it",
          pg.get_attribute("#tab-break", "aria-selected") == "true" and pg.evaluate("() => document.activeElement.id") == "tab-break"
          and pg.get_attribute("#tab-default", "tabindex") == "-1" and pg.get_attribute("#list", "role") == "tabpanel")
    pg.close()

    pg = dash_page(browser, demo=boxes_demo(), w=390, storage={"cl:breakdownTab": "break"})
    xs = pg.evaluate("""() => { const l = document.querySelector('#breakbar .bline[data-prod="1"]');
        return ['.money', '.step', '.bsum'].map((s) => l.querySelector(s).getBoundingClientRect().left); }""")
    check(f"phone: a box line reads price × count = total, left to right ({xs})", xs[0] < xs[1] < xs[2])
    pg.close()

    pg = demo_page(browser, "ones", by="subset", access="viewers")
    if pg.inner_text("#allgroups") == "Expand all":
        pg.click("#allgroups")
    check("viewers: each 1/1's status is a label, with no menu", all(b.is_disabled() for b in pg.query_selector_all(".par.status"))
          and pg.query_selector(".par.status .car") is None)
    pg.close()
    pg = demo_page(browser, "ones", by="subset", access="editors")
    if pg.inner_text("#allgroups") == "Expand all":
        pg.click("#allgroups")
    check("editors: the status menus stay", pg.query_selector(".par.status .car") is not None)
    pg.close()

    pg = demo_page(browser, "checklist", by="team")
    pg.click("#custbtn"); pg.click("#ctnew")
    pg.fill("[data-ctname]", "Rodmans")
    pg.keyboard.press("Tab")
    check("custom teams: Tab out of a renamed team's name moves on to the next field, not the drawer's Close",
          pg.evaluate("() => { const a = document.activeElement; return !!a.closest('[data-ct]') && !a.matches('[data-ctname]') && a.id !== 'ctclose'; }")
          and pg.input_value("[data-ctname]") == "Rodmans")
    pg.close()


def test_row_and_sheet(browser):
    """Owner's picks, Dec 11: one row style on all four tabs (#3 B), the phone View sheet (#6 B)."""
    pg = demo_page(browser, "checklist", by="team", sort="value", demo=valued_demo())
    head = pg.query_selector('.group[data-group="tWashington Spirit"] .ghwrap')
    check("row: the checklist header has rank, name, number, the line under it and the share edge",
          head.query_selector(".vrk").inner_text() == "1" and head.query_selector(".vname > span").inner_text() == "Washington Spirit"
          and head.query_selector(".vfig b").inner_text() == "34.4%" and head.query_selector(".vfig > small").inner_text() == "2 cards"
          and head.query_selector(".vedge i").get_attribute("style") == "width:100.0%")
    sort_by(pg, "name")
    check("row: sorted A–Z, no ranks, and the number stays Value %",
          all(e.inner_text() == "" for e in pg.query_selector_all("#list .vrk")) and pg.inner_text('.group[data-group="tWashington Spirit"] .vfig b') == "34.4%")
    pg.click('.tab[data-tab="ones"]')
    check("row: the 1/1s tab uses the same row, pulled under the number, no progress bar",
          pg.inner_text('.group[data-group="tGotham FC"] .vfig > small').endswith("pulled") and pg.query_selector("#list .ghead .bar") is None)
    check("sheet: no View button on wider screens", not pg.is_visible("#viewsheet"))
    pg.close()

    pg = demo_page(browser, "checklist", by="team", sort="value", demo=valued_demo(), w=390)
    check("sheet: on a phone, one View button replaces Group by, Sort by, Expand all and CSV",
          pg.inner_text("#viewsheet").strip() == "View: Team · Value %" and not pg.is_visible("#groupby") and not pg.is_visible("#sortbtn")
          and not pg.is_visible("#download") and not pg.is_visible("#allgroups"))
    pg.click("#viewsheet")
    acts = pg.evaluate("() => [...document.querySelectorAll('.sheet [data-act]')].map((b) => b.textContent)")
    check(f"sheet: it lists the groupings, the sorts and the page's actions ({acts})",
          len(pg.query_selector_all(".sheet [data-group]")) == 3 and len(pg.query_selector_all(".sheet [data-sort]")) == 6 and acts == ["Expand all", "Download CSV"])
    view_pick(pg, group="player", done=False)
    check("sheet: picking a grouping applies at once and keeps the sheet open",
          pg.is_visible(".sheet") and pg.get_attribute('.sheet [data-group="player"]', "aria-checked") == "true"
          and pg.inner_text("#viewsheet").strip() == "View: Player · Value %")
    view_pick(pg, sort="autos", done=False)
    check("sheet: then a sort, still open", pg.is_visible(".sheet") and pg.evaluate("() => JSON.parse(localStorage.getItem('cl:view'))") == {"groupBy": "player", "sortBy": "autos"})
    pg.click(".sheet [data-done]")
    check("sheet: Done closes it", pg.query_selector(".sheet") is None)
    pg.close()

    pg = dash_page(browser, w=390)
    check("sheet: the Breakdown has the same View button", pg.is_visible("#viewsheet") and not pg.is_visible("#groupby"))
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
    check(f"sequence: coded numbers show as printed, with # ({nums(pg, 3)})", nums(pg, 3) == ["#SG-TR", "#SG-TC", "#SG-GT"])
    check(f"sequence: cards keep the Sequence order, and a repeated printed number shows twice ({nums(pg, 1)[:3]})", nums(pg, 1)[:3] == ["#6", "#6", "#55"])
    rows = [r for r in csv_rows(pg) if r.get("Subset") == "Signatures"]
    check(f"sequence: CSV has the printed number ({[r.get('Number') or r.get('Card Number') for r in rows]})",
          [r.get("Number") or r.get("Card Number") for r in rows] == ["SG-TR", "SG-TC", "SG-GT"])
    pg.close()
    pg = demo_page(browser, "checklist", by="subset")
    expand_all(pg)
    check("sequence: a doc with the old whole-number Card_Number shows and orders as before", nums(pg, 1)[:3] == ["#1", "#9", "#55"])
    pg.close()


def test_one_of_one_bonus(browser):
    """Live 1/1s: a card's points × (1 + One_Of_One_Bonus × its live 1/1s); a pulled 1/1 takes its bonus away."""
    if not DASH.exists():
        return
    d = valued_demo()
    d["Subsets"]["One_Of_One_Bonus"] = [0.5] * len(d["Subsets"]["id"])
    pg = dash_page(browser, demo=d)
    vals = lambda: {r["name"]: r["value"] for r in dash_rows(pg)}
    # Every card has a 1/1; Rose's and Esther's base 1/1s are pulled. Washington 66 of 187.5 points, KC 43.5,
    # Gotham 31.5 (its two pulled base cards keep their plain points), Angel City 30, Portland 12, Houston 4.5.
    v = vals()
    check("1/1 bonus: live 1/1s add half a card's points; pulled ones don't",
          (v["Washington Spirit"], v["Kansas City Current"], v["Gotham FC"], v["Angel City FC"], v["Portland Thorns FC"], v["Houston Dash"])
          == ("35.2%", "23.2%", "16.8%", "16.0%", "6.4%", "2.4%"))
    # A pull logged elsewhere: the page notices when it's shown again (in Grist, also every 20 seconds).
    pg.evaluate("() => { const p = window.DEMO_DATA.Pulls; p.id.push(3); p.Card_Key.push(3); p.Parallel_Key.push(9); p.Off_Market.push(false); p.Reported_At.push(null); document.dispatchEvent(new Event('visibilitychange')); }")
    pg.wait_for_function("() => document.querySelector('#list .group .ghwrap .vfig b').textContent === '33.2%'")
    check("1/1 bonus: pulling Rodman's base 1/1 lowers Washington (60.5 of 182 points)", vals()["Washington Spirit"] == "33.2%")
    pg.evaluate("() => { const p = window.DEMO_DATA.Pulls; for (const k in p) p[k].shift(); document.dispatchEvent(new Event('visibilitychange')); }")
    pg.wait_for_function("() => [...document.querySelectorAll('#list .group')].some((g) => g.dataset.group === 'Gotham FC' && g.querySelector('.vfig b').textContent === '18.6%')")
    check("1/1 bonus: un-pulling Rose's base 1/1 gives Gotham its bonus back (34.5 of 185 points)", vals()["Gotham FC"] == "18.6%")
    pg.close()

    d["Pulls"] = copy.deepcopy(DEMO["Pulls"])
    pg = demo_page(browser, "checklist", by="team", demo=d)
    t = stats_panel(pg, "tWashington Spirit")
    check("1/1 bonus: the checklist's stats card uses the same values", "35.2%" in t)
    pg.close()


def test_text(browser):
    """Empty states offer Clear filters; the 1/1 status menu shows only the status names."""
    pg = demo_page(browser, "checklist", by="subset")
    pg.fill("#q", "zzzz")
    pg.wait_for_selector("#list [data-clear-filters]")
    check("text: no matching cards → 0 cards and a Clear all button, no sentence; no CSV",
          pg.inner_text("#count") == "0 cards" and pg.inner_text("#list .empty").strip() == "Clear all" and pg.is_hidden("#download"))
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
    for cid in (1, 2, 3):
        pg.click(f'button[data-card="{cid}"]')
    check(f"[{w}] chevron sits after the card name", pg.query_selector('button[data-card="1"] .who strong .chev'))
    rot = pg.evaluate("() => ['1', '5'].map((id) => getComputedStyle(document.querySelector(`[data-card=\"${id}\"] .chev`)).transform)")
    check(f"[{w}] chevron turns only on open rows", rot[0] != "none" and rot[1] == "none")
    off = tile_offsets(pg, "#list .card")
    check(f"[{w}] checklist number centered in its tile and on its line", all(abs(o["dx"]) < 1.5 and abs(o["dy"]) < 1.5 for o in off))
    chips = {x.get_attribute("data-one"): x.get_attribute("class") for x in pg.query_selector_all(".par.one")}
    check(f"[{w}] 1/1 chips show off / pulled / live", "off" in chips.get("1:9", "") and "pulled" in chips.get("2:9", "") and "live" in chips.get("3:9", ""))
    pg.click('[data-one="2:9"]')
    pg.wait_for_timeout(100)
    check(f"[{w}] a 1/1 chip opens the 1/1s tab focused on its status pill",
          pg.evaluate("() => document.activeElement && document.activeElement.dataset.status") == "2:9")
    pg.close()

    pg = demo_page(browser, "ones", w=w)
    pg.click('.ghead:has-text("Base")')
    ones_off = tile_offsets(pg, "#list .card.slot")
    check(f"[{w}] 1/1 number centered the same way as the checklist",
          all(abs(o["dx"]) < 1.5 and abs(o["dy"]) < 1.5 for o in ones_off) and abs(ones_off[0]["dx"] - off[0]["dx"]) < 1)
    labels = [x.inner_text().strip() for x in pg.query_selector_all(".par.status")][:3]
    check(f"[{w}] status pills read {labels}", labels == ["Off market", "Pulled", "Live"])

    pg.click('[data-status="3:9"]')
    if w > 600:
        check("[desktop] status dropdown has 3 choices with Live checked",
              len(pg.query_selector_all(".menu .mi")) == 3 and pg.get_attribute('.menu [data-set="live"]', "aria-checked") == "true")
        pg.keyboard.press("ArrowDown")
        pg.keyboard.press("ArrowDown")
        check("[desktop] arrow keys move through the choices", pg.evaluate("() => document.activeElement.dataset.set") == "off")
        pg.keyboard.press("Escape")
        check("[desktop] Escape closes and returns focus to the pill",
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
    check(f"[{w}] Status filter offers three states",
          [x.inner_text() for x in pg.query_selector_all('#filters [data-f="status"]')] == ["Live", "Pulled", "Off market"])
    pg.click('#filters [data-f="status"][data-v="off"]')
    check(f"[{w}] Off market filter shows only off-market 1/1s",
          [x.get_attribute("data-slotrow") for x in pg.query_selector_all("[data-slotrow]")] == ["1:9"])
    pg.close()


def test_without_off_market(browser):
    d = copy.deepcopy(DEMO)
    del d["Pulls"]["Off_Market"]
    pg = demo_page(browser, "ones", demo=d)
    pg.click('.ghead:has-text("Base")')
    pg.click("#fbtn")
    check("doc without Off_Market: two states in filter and menu",
          [x.inner_text() for x in pg.query_selector_all('#filters [data-f="status"]')] == ["Live", "Pulled"]
          and (pg.click('[data-status="3:9"]') or len(pg.query_selector_all(".menu .mi")) == 2))
    pg.close()


def group_names(pg):
    return [g.inner_text().strip() for g in pg.query_selector_all("#list .ghead .vname > span")]


def cards_in_group(pg, name):
    """Opens the group (if closed) and returns the card IDs listed under it."""
    head = pg.query_selector(f'#list .ghead:has(.vname > span:text-is("{name}"))')
    if head.get_attribute("aria-expanded") != "true":
        head.click()
        head = pg.query_selector(f'#list .ghead:has(.vname > span:text-is("{name}"))')
    section = head.evaluate_handle("h => h.closest('section')")
    return [int(b.get_attribute("data-card")) for b in section.query_selector_all("button[data-card]")]


def row_style(pg, card_id):
    return pg.eval_on_selector(f'button[data-card="{card_id}"]', "b => b.closest('.card').getAttribute('style') || ''")


def test_teams(browser):
    tint = dict(zip(DEMO["Teams"]["Team"], DEMO["Teams"]["Tint"]))
    multi = next(i for i, t in zip(DEMO["Cards"]["id"], DEMO["Cards"]["Team"]) if " / " in t)
    a, b = [x.strip() for x in DEMO["Cards"]["Team"][DEMO["Cards"]["id"].index(multi)].split(" / ")]
    pg = demo_page(browser, "checklist", by="team")
    names = group_names(pg)
    check(f"grouped by team: no combined group for #{multi}", not any(" / " in n for n in names) and a in names and b in names)
    check(f"multi-team card #{multi} is listed under {a} and under {b}", multi in cards_in_group(pg, a) and multi in cards_in_group(pg, b))
    heads = {h.inner_text().split("\n")[0].strip(): h.get_attribute("style") or "" for h in pg.query_selector_all("#list .ghead")}
    check("team headers are tinted with their team's color", all(tint[n] in heads[n] for n in names if n in tint))
    single = next(i for i, t in zip(DEMO["Cards"]["id"], DEMO["Cards"]["Team"]) if t == a)
    check(f"a single-team row tints its tile with {a}'s color", f"--blk:linear-gradient({tint[a]}, {tint[a]})" in row_style(pg, single))
    st = row_style(pg, multi)
    check(f"multi-team row blends {a} to {b}", "90deg" in st and st.index(tint[a]) < st.index(tint[b]))
    pg.click("#fbtn")
    pg.click(f'#filters [data-f="team"][data-v="{a}"]')
    check(f"team filter on {a}: only the {a} group shows, with the shared card", group_names(pg) == [a] and multi in cards_in_group(pg, a))
    pg.close()

    pg = demo_page(browser, "checklist", by="subset")
    check("grouped by subset: headers aren't tinted", not any(h.get_attribute("style") for h in pg.query_selector_all("#list .ghead")))
    pg.close()

    pg = demo_page(browser, "checklist", by="player")
    pg.fill("#q", "Esther")
    pg.click('#suggest [data-add="Esther Gonzalez"]')
    pg.fill("#q", "")
    pg.dispatch_event("#q", "input")
    check("pinned player, grouped by player: only that player's group shows", group_names(pg) == ["Esther Gonzalez"] and multi in cards_in_group(pg, "Esther Gonzalez"))
    pg.close()

    d = copy.deepcopy(DEMO)
    del d["Teams"]
    pg = demo_page(browser, "checklist", by="team", demo=d)
    cards_in_group(pg, a)
    check("no Teams table: no tiles or headers are tinted",
          not any(h.get_attribute("style") for h in pg.query_selector_all("#list .ghead")) and "--blk" not in row_style(pg, multi))
    pg.close()


# The 16 NWSL club colors and the tints the sandbox's Teams.Tint formula gives them (Nov 2026).
DOC_TINTS = {"#F1B1A5": "#F7D5CE", "#0D2032": "#D2E3F3", "#36E882": "#CEF8E0", "#3AB5E8": "#CEECF8", "#20604E": "#D5F1E9",
             "#000000": "#E0E0E0", "#FF6900": "#F8DFCE", "#62CBC9": "#D5F1F1", "#AB0033": "#F8CEDA", "#61259E": "#E3D2F4",
             "#99242B": "#F4D2D4", "#14002F": "#E0CEF8", "#FC1896": "#F8CEE5", "#2E407A": "#D6DCF0", "#FDB71A": "#F8EBCE",
             "#F3FB00": "#F7F8CE"}


def stored_teams(pg):
    return pg.evaluate("() => JSON.parse(localStorage.getItem('cl:customTeams') || 'null')")


def csv_rows(pg):
    with pg.expect_download() as dl:
        pg.click("#download")
    with open(dl.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_custom_teams(browser):
    pg = demo_page(browser, "checklist", by="team")
    got = pg.evaluate(f"() => Object.fromEntries(Object.keys({json.dumps(DOC_TINTS)}).map((c) => [c, window.__tintOf(c)]))")
    check("custom team tint matches the doc's Tint formula for all 16 club colors", got == DOC_TINTS)
    check("no custom teams: Customize shows no dot", pg.is_hidden("#custbtn .cdot") and "on" not in (pg.get_attribute("#custbtn", "class") or "").split())
    check("there's no custom-teams line in the summary", pg.query_selector("#ctnote") is None)
    pg.close()

    # Override: Rodman (Washington's only player) and Chawinga (on two shared cards) move to Trinity Squared.
    team = {"on": True, "teams": [{"id": "t1", "name": "Trinity Squared", "color": "#7048E8", "players": ["Trinity Rodman", "temwa chawinga"]}]}
    tint = pg_tint = None
    pg = demo_page(browser, "checklist", by="team", custom=team)
    tint = pg.evaluate("() => window.__tintOf('#7048E8')")
    names = group_names(pg)
    check("custom team is listed first when grouped by team", names[0] == "Trinity Squared")
    check("Washington Spirit disappears once its only player is claimed", "Washington Spirit" not in names)
    mine = cards_in_group(pg, "Trinity Squared")
    check("custom team holds the claimed players' cards (name match ignores case)", set(mine) == {3, 10, 4, 11, 9, 13})
    kc = cards_in_group(pg, "Kansas City Current")
    check("claimed cards leave the real team; the shared card with an unclaimed teammate stays", 9 in kc and 4 not in kc and 11 not in kc)
    check("shared card with one claimed player shows under the other player's team too", 13 in cards_in_group(pg, "Gotham FC"))
    check("a claimed card's tile uses the custom team's tint", f"--blk:linear-gradient({tint}, {tint})" in row_style(pg, 3))
    st = row_style(pg, 9)
    check("shared card blends the custom tint with the teammate's team", "90deg" in st and tint in st and "#D5F1F1" in st)
    heads = {h.inner_text().split("\n")[0].strip(): h.get_attribute("style") or "" for h in pg.query_selector_all("#list .ghead")}
    check("custom team header is tinted", tint in heads["Trinity Squared"])
    check("Customize shows its dot while custom teams are in effect", pg.is_visible("#custbtn .cdot") and "on" in pg.get_attribute("#custbtn", "class").split())
    rows = {r["Card Number"] + r["Subset"]: r for r in csv_rows(pg)}
    check("CSV: a claimed card's Team is the custom team", rows["55Base"]["Team"] == "Trinity Squared")
    check("CSV: a shared card lists both teams", rows["10Connections"]["Team"] in ("Trinity Squared / Kansas City Current", "Kansas City Current / Trinity Squared"))
    pg.click("#fbtn")
    check("Team filter lists the custom team and not the emptied one",
          pg.query_selector('#filters [data-f="team"][data-v="Trinity Squared"]') is not None and pg.query_selector('#filters [data-f="team"][data-v="Washington Spirit"]') is None)
    pg.click('#filters [data-f="team"][data-v="Trinity Squared"]')
    check("filtering on the custom team shows only its group", group_names(pg) == ["Trinity Squared"])
    pg.click("#custbtn")
    pg.uncheck("#cton")
    pg.keyboard.press("Escape")
    check("turning custom teams off removes the dot", pg.is_hidden("#custbtn .cdot"))
    names = group_names(pg)
    check("turning custom teams off restores the doc's teams", "Washington Spirit" in names and "Trinity Squared" not in names)
    st = stored_teams(pg)
    check("turning off keeps the team saved", st["on"] is False and st["teams"][0]["name"] == "Trinity Squared")
    pg.close()

    # Both players of a shared card claimed: the card belongs only to the custom team.
    both = {"on": True, "teams": [{"id": "t1", "name": "Duo", "color": "#D6336C", "players": ["Esther Gonzalez", "Temwa Chawinga"]}]}
    pg = demo_page(browser, "checklist", by="team", custom=both)
    duo = pg.evaluate("() => window.__tintOf('#D6336C')")
    check("card with every player claimed is only on the custom team",
          13 in cards_in_group(pg, "Duo") and 13 not in cards_in_group(pg, "Gotham FC") and 13 not in cards_in_group(pg, "Kansas City Current"))
    check("that card's tile uses only the custom tint", row_style(pg, 13) == f"--blk:linear-gradient({duo}, {duo});")
    pg.close()

    # 1/1s tab follows too.
    pg = demo_page(browser, "ones", by="team", custom=team)
    check("1/1s tab groups by the custom team", "Trinity Squared" in group_names(pg) and "Washington Spirit" not in group_names(pg))
    pg.close()

    # Building a team in the panel.
    pg = demo_page(browser, "checklist", by="team", custom={"on": True, "teams": []})
    pg.click("#custbtn")
    check("Customize opens the drawer", pg.is_visible("#ctdrawer") and pg.is_visible("#ctscrim"))
    check("drawer sits at the right edge on desktop", pg.evaluate("() => { const r = document.querySelector('#ctdrawer').getBoundingClientRect(); return Math.round(r.right) === innerWidth && r.top === 0 && r.width <= 420; }"))
    check("Customize sits across from the set title", pg.evaluate("() => { const b = document.querySelector('#custbtn').getBoundingClientRect(), h = document.querySelector('#sethead').getBoundingClientRect(); return b.left > h.right && Math.abs(b.top - h.top) < 30; }"))
    pg.click("#ctnew")
    check("New team focuses its name", pg.evaluate("() => document.activeElement.matches('[data-ctname]')"))
    pg.fill("[data-ctname]", "Gotham FC")
    pg.press("[data-ctname]", "Enter")
    check("a real team's name is refused", pg.input_value("[data-ctname]") == "My team")
    pg.fill("[data-ctname]", "Rodmans")
    pg.press("[data-ctname]", "Enter")
    pg.fill("[data-ctadd]", "trinity rodman")
    pg.press("[data-ctadd]", "Enter")
    check("claiming a player adds her chip", pg.query_selector('[data-ctrm="Trinity Rodman"]') is not None)
    check("the new team appears in the list", "Rodmans" in group_names(pg))
    pg.fill("[data-ctadd]", "tri")
    pg.press("[data-ctadd]", "Enter")
    check("typed text that only one player in this set contains adds her (no question)",
          stored_teams(pg)["teams"][0]["players"] == ["Trinity Rodman"] and pg.query_selector(".ctask") is None and "already on" in pg.inner_text("#toast"))
    pg.fill("[data-ctadd]", "  Sam   Coffey ")
    pg.press("[data-ctadd]", "Enter")
    check("a name that isn't in this set asks first, and keeps the text",
          pg.inner_text(".ctask") == "No player named “Sam Coffey” in this set. Add anyway?" and stored_teams(pg)["teams"][0]["players"] == ["Trinity Rodman"]
          and pg.input_value("[data-ctadd]").strip() == "Sam   Coffey".replace("   ", " ") or pg.input_value("[data-ctadd]").strip() == "Sam Coffey")
    pg.press("[data-ctadd]", "Enter")
    check("a name that isn't in this set is added as typed (spaces tidied) on the second Enter", stored_teams(pg)["teams"][0]["players"] == ["Trinity Rodman", "Sam Coffey"])
    check("it's shown dimmed and the notice says it isn't in this set",
          "away" in pg.get_attribute('[data-ctrm="Sam Coffey"]', "class") and "(from another set)" in pg.inner_text("#toast")
          and pg.get_attribute('[data-ctrm="Sam Coffey"]', "title") == "From another set")
    check("it doesn't change the checklist", "Rodmans" in group_names(pg) and len(group_names(pg)) == 6)
    pg.fill("[data-ctadd]", "sam coffey")
    pg.press("[data-ctadd]", "Enter")
    check("the same name twice is caught (case and accents ignored)", "already on" in pg.inner_text("#toast"))
    pg.click('[data-ctrm="Sam Coffey"]')
    check("removing a chip drops the name", stored_teams(pg)["teams"][0]["players"] == ["Trinity Rodman"])
    pg.click("#ctnew")
    second = pg.query_selector_all(".ctteam")[1]
    second.query_selector("[data-ctadd]").fill("Trinity Rodman")
    second.query_selector("[data-ctadd]").press("Enter")
    st = stored_teams(pg)
    check("claiming a player for another custom team moves her", st["teams"][0]["players"] == [] and st["teams"][1]["players"] == ["Trinity Rodman"])
    check("the move is announced", "Moved Trinity Rodman" in pg.inner_text("#toast"))
    pg.click("#ctsharebtn")
    code = pg.input_value("#ctcode")
    check("share code is offered", code.startswith("CT1:"))
    pg.keyboard.press("Escape")
    check("Escape closes the drawer", pg.is_hidden("#ctdrawer"))
    pg.click("#custbtn")
    first = pg.query_selector_all(".ctteam")[0]
    first.query_selector("[data-ctdel]").click()
    check("Delete asks once more", pg.query_selector_all(".ctteam")[0].query_selector(".ctdel.confirm") is not None)
    pg.query_selector_all(".ctteam")[0].query_selector("[data-ctdel]").click()
    check("confirmed Delete removes the team", len(stored_teams(pg)["teams"]) == 1)
    pg.close()

    pg = demo_page(browser, "checklist", by="team", custom={"on": True, "teams": []})
    pg.click("#custbtn")
    pg.click("#ctsharebtn")
    pg.fill("#ctimport", code)
    pg.click("#ctdoimport")
    st = stored_teams(pg)
    check("importing a code brings its teams", [t["players"] for t in st["teams"]] == [[], ["Trinity Rodman"]] and "Washington Spirit" not in group_names(pg))
    pg.close()

    # Each team has its own switch; the feature switch sits above them.
    two = {"on": True, "teams": [{"id": "a", "name": "Rodmans", "color": "#7048E8", "players": ["Trinity Rodman"]},
                                 {"id": "b", "name": "Chawingas", "color": "#D6336C", "players": ["Temwa Chawinga"], "on": False}]}
    pg = demo_page(browser, "checklist", by="team", custom=two)
    names = group_names(pg)
    check("a team that's switched off doesn't claim its players", "Chawingas" not in names and "Rodmans" in names and 4 in cards_in_group(pg, "Kansas City Current"))
    pg.click("#custbtn")
    check("panel says Share/import", pg.inner_text("#ctsharebtn") == "Share/import")
    check("My teams has no explanation line", pg.query_selector("#ctpanel .cthint") is None and "Claim players" not in pg.inner_text("#ctpanel"))
    pg.query_selector_all(".ctteam")[1].query_selector("[data-cton]").click()
    pg.keyboard.press("Escape")
    check("switching a team on applies it", "Chawingas" in group_names(pg) and 4 in cards_in_group(pg, "Chawingas"))
    pg.click("#custbtn")
    pg.query_selector_all(".ctteam")[0].query_selector("[data-cton]").click()
    names = group_names(pg)
    check("switching a team off returns its players to their teams", "Rodmans" not in names and "Washington Spirit" in names)
    check("each team's switch is saved", [t["on"] for t in stored_teams(pg)["teams"]] == [False, True])
    pg.uncheck("#cton")
    check("the feature switch turns every team off", not any(n in group_names(pg) for n in ("Rodmans", "Chawingas")))
    pg.check("#cton")
    check("turning the feature back on restores each team's own setting", "Chawingas" in group_names(pg) and "Rodmans" not in group_names(pg))
    pg.click("#ctsharebtn")
    code = pg.input_value("#ctcode")
    pg.close()
    pg = demo_page(browser, "checklist", by="team", custom={"on": True, "teams": []})
    pg.click("#custbtn"); pg.click("#ctsharebtn"); pg.fill("#ctimport", code); pg.click("#ctdoimport")
    check("share codes keep each team's switch", [t["on"] for t in stored_teams(pg)["teams"]] == [False, True])
    pg.close()

    # A name typed in another set (lower case, no accents) claims the player here.
    pg = demo_page(browser, "checklist", by="team", custom={"on": True, "teams": [{"id": "p", "name": "Personal Collection", "color": "#0C8599", "players": ["esther gonzalez", "Sam Coffey"]}]})
    check("a typed name claims the matching player in this set", 2 in cards_in_group(pg, "Personal Collection"))
    pg.close()

    # A team from another set: players missing here are kept but dimmed.
    away = {"on": True, "teams": [{"id": "t1", "name": "Mixed", "color": "#1C7ED6", "players": ["Trinity Rodman", "Alex Morgan"]}]}
    pg = demo_page(browser, "checklist", by="team", custom=away, w=390)
    pg.click("#custbtn")
    check("drawer is a bottom sheet on a phone", pg.evaluate("() => { const r = document.querySelector('#ctdrawer').getBoundingClientRect(); return r.left === 0 && Math.round(r.bottom) === innerHeight && r.top > 0; }"))
    check("a team with players starts closed, showing its count", "1 of 2 players in this set" in pg.inner_text(".ctteam") and pg.query_selector("[data-ctadd]") is None)
    pg.click(".ctopen")
    check("a player not in this set is kept and dimmed", "away" in pg.get_attribute('[data-ctrm="Alex Morgan"]', "class"))
    check("the open team still says how many of its players are here", "1 of 2 players in this set" in pg.inner_text(".ctteam"))
    pg.click("#ctclose")
    check("Done closes the sheet and returns focus to Customize", pg.is_hidden("#ctdrawer") and pg.evaluate("() => document.activeElement.id") == "custbtn")
    pg.screenshot(path=str(TMP / "my_teams_390.png"), full_page=True)
    pg.close()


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
    pg = demo_page(browser, "checklist", by="subset")
    check("grouped by subset: every subset has a stats button too", len(pg.query_selector_all(".gstats")) == len(group_names(pg)))
    pg.click(".gstats >> nth=0")
    pg.wait_for_selector(".group.flipped .ss-panel")
    check("a subset's stats rank it among the set's subsets", "of 3 subsets" in pg.inner_text(".group.flipped .ss-panel"))
    pg.close()

    d = copy.deepcopy(DEMO)
    d["Products"].update({"Autos_Per_Box": [2], "Boxes_Per_Case": [10], "Numbered_Per_Box": [None]})
    pg = demo_page(browser, "checklist", by="team", demo=d)
    heads = pg.query_selector_all("#list .ghwrap")
    check("grouped by team: every team header has a stats button at its right end",
          len(heads) == len(group_names(pg)) and all(h.evaluate("w => w.lastElementChild.classList.contains('gstats')") for h in heads))
    key = "tKansas City Current"
    pg.click(f'.gstats[data-gstats="{key}"]')
    check("the card flips: it turns away first", pg.query_selector(f'.group[data-group="{key}"].flip-out') is not None)
    text = stats_panel(pg, key)
    sec = f'.group[data-group="{key}"]'
    check("flipped: the stats replace the group's cards", pg.query_selector(f"{sec} button[data-card]") is None and pg.get_attribute(f"{sec} .gstats", "aria-pressed") == "true")
    check("flipping opens the group underneath", pg.get_attribute(f'[data-gkey="{key}"]', "aria-expanded") == "true")
    check("the flipped group can't be collapsed", pg.is_disabled(f'[data-gkey="{key}"]'))
    check("the rest of the list is dimmed and can't be used",
          pg.evaluate("() => [...document.querySelectorAll('#list .group:not(.flipped)')].every((g) => g.inert && +getComputedStyle(g).opacity < .5)"))
    rows = pg.evaluate(f"() => [...document.querySelectorAll('.group.flipped .ss-row')].map((r) => r.dataset.metric)")
    check("four rows, the top-line numbers only", rows == ["autos", "hits", "pulled", "cards"])
    check("no per-box estimates or other tiers", "Per box" not in text and "Numbered" not in text)
    au = metric(pg, key, "autos")
    check("Autos: number and rank on the left", au["big"] == "1" and au["rank"] == "#1 of 6 teams")
    check("Autos: share on the right (shared cards count half)", au["share"] == "33.3% of the set's autos" and au["x"] is None and au["count"] == "1 of 3 auto cards")
    check("no even-share tick; the bar is full for the leader (rank #1)", au["tick"] is None and au["fill"] == 100)
    ca = metric(pg, key, "cards")
    check("Cards: shared cards count in full on the left, half in the share", ca["big"] == "4" and ca["share"] == "26.9% of the checklist" and ca["fill"] == 100 and ca["tick"] is None)
    li = metric(pg, key, "pulled")
    check("the label keeps “1/1s” in lower case and counts pulled", pg.evaluate("() => document.querySelector('.group.flipped [data-metric=pulled] .ss-lab').innerText").startswith("1/1s ")
          and pg.evaluate("() => document.querySelector('.group.flipped [data-metric=pulled] .ss-lab').textContent") == "1/1s pulled")
    check(f"1/1s pulled: pulled of total on the left ({li})", li["big"] == "0 of 4")
    hi = metric(pg, key, "hits")
    check("a number the set doesn't have shows 0, with no message, bar or rank", hi["big"] == "0" and not hi["count"] and not hi["share"] and hi["fill"] is None and hi["rank"] == "")
    check("the case-hit row is labeled Case Hit/SSP", pg.evaluate("() => document.querySelector('.group.flipped [data-metric=hits] .ss-lab').textContent") == "Case Hit/SSP")
    check("no legend or explanatory note on the card", "tick =" not in text and "count half" not in text and "Whole set" not in text)
    check("with no product filter the footer holds just Back to cards", pg.inner_text(f"{sec} .ss-foot").strip() == "Back to cards")
    pg.click("#fbtn")
    check("the Type filter shows SSP as Case Hit/SSP", pg.inner_text('#filters [data-f="type"][data-v="SSP"]') == "Case Hit/SSP")
    pg.click('#filters [data-f="type"][data-v="Autograph"]')
    check("changing a filter keeps the group flipped", pg.query_selector(f'.group.flipped[data-group="{key}"] .ss-panel') is not None)
    pg.click('#filters [data-f="type"][data-v="Autograph"]')
    pg.click('#filters [data-f="product"][data-v="1"]')
    check("one product chosen: the footer says the numbers are for that product only", pg.inner_text(f"{sec} .ss-foot .ss-note") == "Hobby only")
    pg.click('#filters [data-f="product"][data-v="1"]')
    pg.click("#fbtn")
    flip_back(pg, "back")
    check("Back to cards flips it back, open, with its cards", pg.query_selector(f"{sec} button[data-card]") is not None and not pg.evaluate("() => document.querySelector('#list').classList.contains('focus')"))
    check("…and the list is usable again", pg.evaluate("() => ![...document.querySelectorAll('#list .group')].some((g) => g.inert)"))
    for how in ("button", "escape", "dimmed"):
        stats_panel(pg, key)
        flip_back(pg, how)
        check(f"flips back with {'the chart button' if how == 'button' else 'Escape' if how == 'escape' else 'a click on the dimmed list'}", pg.query_selector(".group.flipped") is None)
    stats_panel(pg, key)
    pg.click('.tab[data-tab="ones"]')
    check("switching tabs drops the flip", pg.query_selector(".group.flipped") is None and not pg.evaluate("() => document.querySelector('#list').classList.contains('focus')"))
    check("the 1/1s tab has the same stats buttons", len(pg.query_selector_all(".gstats")) == len(pg.query_selector_all("#list .group")) - len(pg.query_selector_all('#list .group[data-group="t(No team)"]')))
    pg.close()

    pg = demo_page(browser, "checklist", by="player")
    pg.emulate_media(reduced_motion="reduce")
    pg.click('.gstats[data-gstats="pTemwa Chawinga"]')
    check("with reduced motion the card changes without the flip", pg.query_selector(".flip-out, .flip-in") is None and pg.query_selector(".group.flipped") is not None)
    tc = metric(pg, "pTemwa Chawinga", "autos")
    check("grouped by player: ranks are among players, and nothing compares to an even share", tc["rank"].endswith("of 9 players") and tc["x"] is None and tc["tick"] is None)
    pg.close()

    team = {"on": True, "teams": [{"id": "t1", "name": "Trinity Squared", "color": "#7048E8", "players": ["Trinity Rodman", "Temwa Chawinga"]}]}
    pg = demo_page(browser, "checklist", by="team", custom=team)
    stats_panel(pg, "tTrinity Squared")
    ts = metric(pg, "tTrinity Squared", "autos")
    check("a custom team gets stats from its claimed cards", ts["big"] == "2" and ts["rank"] == "#1 of 6 teams" and ts["share"] == "66.7% of the set's autos")
    pg.click("#custbtn"); pg.uncheck("#cton"); pg.keyboard.press("Escape")
    check("turning the custom team off drops its flip", pg.query_selector(".group.flipped") is None and pg.query_selector('[data-gstats="tTrinity Squared"]') is None)
    stats_panel(pg, "tWashington Spirit")
    check("…and the real team's stats are back", metric(pg, "tWashington Spirit", "autos")["big"] == "1")
    pg.close()

    pg = demo_page(browser, "checklist", by="team", w=390)
    check("stats buttons fit on a phone", pg.evaluate("() => [...document.querySelectorAll('.ghwrap')].every((w) => w.getBoundingClientRect().right <= innerWidth)"))
    stats_panel(pg, "tGotham FC")
    check("on a phone each row keeps the number left and the share right",
          pg.evaluate("() => getComputedStyle(document.querySelector('.ss-row')).gridTemplateColumns.split(' ').length") == 2 and
          pg.evaluate("() => document.querySelector('.ss-panel').getBoundingClientRect().right <= innerWidth"))
    pg.screenshot(path=str(TMP / "stats_390.png"), full_page=True)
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
          pg.inner_text("#setbtn").strip() == "Prizm Black" and pg.inner_text(".setsub") == "2026 Panini · NWSL")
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
          pg.inner_text("#setbtn").strip() == "Checklist Sandbox" and (pg.click("#setbtn") or not pg.query_selector(".menu [aria-current]")))
    pg.close()
    pg = demo_page(browser, sets=None)
    check("no sets.json: plain title, no menu", pg.query_selector("h1.setbtn") and not pg.query_selector("#setbtn"))
    pg.close()


def test_navigation(browser):
    """The header: a view button (Checklist / Breakdown) and the set menu; switching sets keeps the view."""
    pg = demo_page(browser)
    check("checklist: view button reads Checklist, set name beside it",
          pg.inner_text("#viewbtn").strip() == "Checklist" and pg.inner_text("#setbtn").strip() == "Prizm Black"
          and pg.evaluate("() => { const v = document.querySelector('#viewbtn').getBoundingClientRect(), s = document.querySelector('#setbtn').getBoundingClientRect(); return s.left > v.right && Math.abs((s.top + s.bottom) / 2 - (v.top + v.bottom) / 2) < 12; }"))
    pg.click("#viewbtn")
    items = pg.eval_on_selector_all(".menu.viewmenu .mi", "els => els.map(a => [a.textContent.trim(), a.getAttribute('href'), a.getAttribute('aria-current'), a.target])")
    check("view menu lists Checklist (current) and Breakdown", [i[0] for i in items] == ["Checklist", "Breakdown"] and items[0][2] == "page")
    check("Breakdown links to this doc's Breakdown page, same tab, panels hidden",
          items[1][1] == "https://docs.getgrist.com/pCMKPajFwTiu/2026-Panini-Prizm-Black-NWSL/p/12?style=singlePage" and items[1][3] == "_top")
    check("the current view is focused when the menu opens", pg.evaluate("() => document.activeElement.dataset.view") == "checklist")
    pg.keyboard.press("Escape")
    check("Escape closes the view menu and returns focus", not pg.query_selector(".menu") and pg.evaluate("() => document.activeElement.id") == "viewbtn")
    pg.close()

    pg = demo_page(browser, doc="9Abbfx43q1qkGw3t1Qm9BL", name="Checklist Sandbox", url_id="9Abbfx43q1qk")
    pg.click("#viewbtn")
    check("an unlisted doc (the sandbox) links its pages by name, on Grist's address for it (urlId and slug)",
          pg.get_attribute('.menu.viewmenu [data-view="breakdown"]', "href") == "https://docs.getgrist.com/9Abbfx43q1qk/Checklist-Sandbox/p/12?style=singlePage")
    pg.close()

    pg = demo_page(browser, doc="9Abbfx43q1qkGw3t1Qm9BL", name="Checklist Sandbox", pages=[{"id": 10, "name": "Checklist"}])
    check("a doc without a Breakdown page: the view button can't open", pg.is_disabled("#viewbtn"))
    pg.close()

    pg = demo_page(browser, w=390, h=760)
    check("[phone] the set name sits under the view button, as on the Breakdown, with Customize labelled",
          pg.evaluate("() => document.querySelector('#setbtn').getBoundingClientRect().top - document.querySelector('#viewbtn').getBoundingClientRect().bottom > 0")
          and pg.is_visible("#custbtn .lab"))
    pg.click("#viewbtn")
    check("[phone] the view menu opens as a bottom sheet", pg.query_selector(".sheet.viewmenu") is not None)
    pg.close()

    # From the Breakdown, a set with a Breakdown page opens there; one without opens on its Checklist.
    sets = json.loads(json.dumps(SETS))
    crown = next(x for y in sets["years"] for x in y["sets"] if x["name"] == "Crown Royale")
    crown["breakdown"] = crown["url"].replace("/p/10", "/p/12")
    next(x for y in sets["years"] for x in y["sets"] if x["name"] == "Prizm Black").pop("breakdown", None)  # one set without a Breakdown
    pg = dash_page(browser, sets=sets)
    pg.click("#viewbtn")
    check("breakdown: view menu marks Breakdown and links back to Checklist",
          pg.get_attribute('.menu.viewmenu [data-view="breakdown"]', "aria-current") == "page"
          and pg.get_attribute('.menu.viewmenu [data-view="checklist"]', "href") == "https://docs.getgrist.com/pCMKPajFwTiu/2026-Panini-Prizm-Black-NWSL/p/10?style=singlePage")
    pg.keyboard.press("Escape")
    pg.click("#setbtn")
    hrefs = dict(pg.eval_on_selector_all(".menu.setmenu a.mi", "els => els.map(a => [a.querySelector('b').textContent, a.getAttribute('href')])"))
    check("switching sets from the Breakdown keeps the view where the set has one", hrefs.get("Crown Royale") == crown["breakdown"])
    check("…and opens the set's Checklist where it doesn't", hrefs.get("Prizm Black", "").endswith("/p/10?style=singlePage"))
    pg.close()

    pg = demo_page(browser, sets=sets)
    pg.click("#setbtn")
    hrefs = dict(pg.eval_on_selector_all(".menu.setmenu a.mi", "els => els.map(a => [a.querySelector('b').textContent, a.getAttribute('href')])"))
    check("from the Checklist, sets open on their Checklist", hrefs.get("Crown Royale") == crown["url"])
    pg.close()


def test_in_grist_frame(browser):
    """Inside an iframe with a stand-in Grist API: the doc's title must come from the REST API, never the doc ID."""
    site = TMP / "site"
    (site / "widgets/w").mkdir(parents=True, exist_ok=True)
    (site / "sets.json").write_text(json.dumps(SETS))
    if (WIDGET.parent / "lib").is_dir():
        shutil.copytree(WIDGET.parent / "lib", site / "widgets/w/lib", dirs_exist_ok=True)
    for api_ok, doc, want in ((True, "9Abbfx43q1qkGw3t1Qm9BL", "Checklist Sandbox"),
                              (False, "9Abbfx43q1qkGw3t1Qm9BL", "Checklists"),
                              (False, "pCMKPajFwTiuzyVLySNiMT", "Prizm Black")):
        stub = f"""<script>
        const DATA = {json.dumps(DEMO)}, DOC = {json.dumps(doc)}, API_OK = {json.dumps(api_ok)};
        window.grist = {{ ready() {{}}, onRecords() {{}}, docApi: {{
          fetchTable: async (t) => {{
            if (t === '_grist_Views') return {{ id: [10, 12, 3], name: ['Checklist', 'Breakdown', 'Cards'] }};
            if (t === '_grist_Pages') return {{ id: [1, 2, 3], viewRef: [10, 12, 3] }};
            if (!DATA[t]) throw new Error('no table ' + t); return DATA[t]; }},
          getAccessToken: async () => ({{ token: 'tok', baseUrl: 'https://docs.example.com/api/docs/' + DOC }}),
          getDocName: async () => DOC, applyUserActions: async () => {{}} }} }};
        const realFetch = window.fetch;
        window.fetch = (u, o) => String(u).startsWith('https://docs.example.com/api/docs/')
          ? Promise.resolve(API_OK ? new Response(JSON.stringify({{ name: 'Checklist Sandbox', urlId: DOC.slice(0, 12) }})) : new Response('denied', {{ status: 403 }}))
          : realFetch(u, o);
        </script>"""
        (site / "widgets/w/index.html").write_text(WIDGET.read_text().replace(PLUGIN_TAG, stub))
        (site / "host.html").write_text('<iframe src="widgets/w/index.html" style="width:760px;height:500px;border:0"></iframe>')
        pg = browser.new_page()
        pg.set_default_timeout(5000)
        pg.on("pageerror", lambda e: page_errors.append(str(e)))
        pg.goto((site / "host.html").as_uri())
        pg.wait_for_timeout(700)
        frame = pg.frames[1]
        head = frame.query_selector("#sethead:not([hidden]) .setbtn")
        title = head.inner_text().strip() if head else None
        check(f"in Grist (API {'ok' if api_ok else 'refused'}, doc {doc[:6]}…): title {title!r}", title == want)
        if api_ok:
            check("in Grist: the shared stats file loads from beside the widget", frame.evaluate("() => !!window.SetStats"))
            frame.click("#viewbtn")
            check("in Grist: Breakdown links to the doc's page named Breakdown, on the doc's own host",
                  frame.get_attribute('.menu.viewmenu [data-view="breakdown"]', "href") == f"https://docs.example.com/{doc[:12]}/Checklist-Sandbox/p/12?style=singlePage")
        pg.close()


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
    tops = pg.evaluate("""() => Object.fromEntries(['#toolbar', '#q', '#activebar', '.tabbar', '.summary'].map((s) =>
      [s, document.querySelector(s).getBoundingClientRect().top]))""")
    check(f"{w}px: toolbar pinned to the top after scrolling", abs(tops["#toolbar"]) < 1)
    check(f"{w}px: search box and filter chips in view", 0 <= tops["#q"] < 60 and 0 <= tops["#activebar"] < 110)
    check(f"{w}px: tabs and summary scrolled away", tops[".tabbar"] < -40 and tops[".summary"] < 0)
    check(f"{w}px: toolbar shows its stuck shadow", pg.evaluate("document.querySelector('#toolbar').classList.contains('stuck')"))
    check(f"{w}px: floating Back to top shows after scrolling", pg.evaluate("document.querySelector('#fab').classList.contains('show')"))
    y_before = pg.evaluate("window.scrollY")
    pg.click("#fbtn")
    box = pg.evaluate("(() => { const r = document.querySelector('#filters').getBoundingClientRect(); return [r.top, r.bottom]; })()")
    check(f"{w}px: filters panel opens in view while scrolled", 0 < box[0] < 160 and box[1] <= 420)
    pg.click("#fbtn")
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


def main():
    print(f"Testing {WIDGET.relative_to(ROOT)}")
    with sync_playwright() as pw:
        chrome = os.environ.get("CHROME_PATH")
        browser = pw.chromium.launch(executable_path=chrome or None, args=["--allow-file-access-from-files"])
        # A step that can't find what it needs fails its whole group instead of stopping the run.
        groups = [(f"checklist and 1/1s at {w}px", test_checklist_and_ones, (w,)) for w in (760, 390)] + [
            ("doc without Off_Market", test_without_off_market, ()),
            ("team shading and multi-team cards", test_teams, ()),
            ("custom teams", test_custom_teams, ()),
            ("team and player stats", test_stats, ()),
            ("dashboard", test_dashboard, ()),
            ("player value", test_value, ()),
            ("break tab", test_break, ()),
            ("saved break", test_saved_break, ()),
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
