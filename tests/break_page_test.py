"""Headless browser tests for the standalone Break page.

Usage:
    python3 tests/break_page_test.py             # break/dev
    python3 tests/break_page_test.py break/v2    # a numbered version
    python3 tests/break_page_test.py break/v2 --as-dev   # one that matches break/dev, which has been tested: only what depends on its address

Also builds the site (scripts/build-site.sh, from the files git knows) and checks that dev and live keep apart there.

Serves the repository and answers the page's requests for sets.json and Grist's tables with two small stand-in sets, so
nothing here reaches the network. Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
"""
import base64
import copy
import functools
import http.server
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import threading

from playwright.sync_api import sync_playwright

FOLDER = (sys.argv[1] if len(sys.argv) > 1 else "break/dev").strip("/")
AS_DEV = "--as-dev" in sys.argv
sys.argv = sys.argv[:1]
import widget_test as wt  # noqa: E402  (its sample data and expected box shares)

ONE, TWO = "docOne11111111111111111", "docTwo22222222222222222"
SETS = {"years": [{"year": "2026", "sets": [{"name": "Prizm Black", "doc": ONE, "url": "x"}, {"name": "Crown Royale (incomplete)", "doc": TWO, "url": "x"}]}]}
FACTS = [(1, "Autos", None, 1, "Stated", False), (1, "Parallels", None, 6, "Stated", False), (1, "Inserts", None, 3, "Estimate", False)]
LOADS = wt.versions.entry(FOLDER)
# Whether this version has the row of products (from v5).
# Up to v4 a gear button opened Customize, with Import and Export.
GEAR = "id: 'custbtn'" in (wt.ROOT / FOLDER / "index.html").read_text()
BRAND = "Nav.pageTitle(" in (wt.ROOT / FOLDER / "lib/breaknav.js").read_text()
# Whether what acts on the break is by its name, as icons (from v9). Up to v8 it's in the menu under the name.
PLAIN = "canDuplicate" in (wt.ROOT / FOLDER / "lib/breaknav.js").read_text()  # after v10: shorter wording, Duplicate is a button and Copy spots an icon
ICONS = PLAIN or 'id="bspots"' in (wt.ROOT / FOLDER / "index.html").read_text()
WHATNOT = wt.ROOT / FOLDER / "lib/whatnot.js"
LISTS = WHATNOT.exists() and "wlists" in WHATNOT.read_text()  # after v10: a break can have several Whatnot listings
DEV_TITLE = " (dev)" if FOLDER == "break/dev" else ""
ROW = "row: { on:" in (wt.ROOT / FOLDER / "lib/breaknav.js").read_text()
# A page's text, apart from which version of a part it loads and from how far up.
loose = lambda html: re.sub(r"\?v=\w+", "", wt.versions.LOADS.sub(r"\1\3/", html))
JOINS = "joinPlayers" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: Bundle makes one spot while selling, where it was one sale
HOLDS = "holdsHtml" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: a bundle says what it holds, under its name
SPLITS = "goesTo" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: a player split from a bundle has her own spot again, and a bundle of one ends
# What a list says of a break's sales, with none pending: the amount, followed by "collected" up to v10.
MONEY = lambda x: x if PLAIN else f"{x} collected"
APART_BY = ".rbig span" if PLAIN else "#rsold h2 b"  # how far the sales are over or under their targets: beside the total, or beside Sold up to v10
ASKS = "ui.selling" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: the price is asked for once Sell is pressed
LISTS_OUT = "outOf" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: spots removed in edit mode are listed while the break sells
APART = "rapart" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: the record has what the unsold spots cost under the profit, not in it
PAIRS = "many = !here && n > 1" in (wt.ROOT / FOLDER / "index.html").read_text()  # after v10: the editor's Bundle is for two or more spots or players, and one player's Split doesn't ask for a name
BAR = "--for-sale" in (wt.ROOT / FOLDER / "lib/runs.js").read_text()  # after v10: the spots for sale have a heading, and Search is only for them, in one bar with the actions
SELL = "#rsellyes" if ASKS else "#rsell"  # what makes the sale
SHEET = (wt.ROOT / FOLDER / "lib/sheet.js").exists()  # after v10: a break being set up is a price sheet, with its costs in a panel
PRICE = "Price" if "labels: { value: 'Price' }" in (wt.ROOT / FOLDER / "index.html").read_text() else ""  # after v10: what Sort by calls the order by amount
CANCELS = "enameno" in (wt.ROOT / FOLDER / "index.html").read_text()  # after v10: naming a spot has Cancel, where Clear was
SPOT = "#list .srow" if SHEET else "#list .tcard"  # a spot of a break being set up
OUT = "" if SHEET else " · "  # between a line's name and what it says
LOST = ".bplan .lost dt" if SHEET else ".bchip.lost"
EDITS = "swapPanel" in (wt.ROOT / FOLDER / "index.html").read_text()  # after v10: a break is edited in its price sheet, with the editor in the costs' place
TOTAL, EVEN = ("#btotal", "#bplaneven") if EDITS else ("#btotal2", "#beven")  # the editor's target and break even
COSTS = ".bplan dt" if SHEET else ".bchip"  # a line of what it costs
INDEX = "bi-sell" in (wt.ROOT / FOLDER / "lib/breaknav.js").read_text()  # after v11: one page lists every break, and Break opens on it
ENTRY = "#blists [data-open]"  # a break in the list
OPENS = f"{ENTRY} .bname" if INDEX else "#blists tbody th button"  # its name, which opens it
NAME = ".bname" if INDEX else "th button"
# A window that was on a break, and was reloaded: it stays there, where opening the page shows the index.
RELOADED = """(() => { const k = (/\\/break\\/dev\\//.test(location.pathname) ? 'dev:' : '') + 'bk:page'; if (sessionStorage.getItem(k)) return; sessionStorage.setItem(k, 'break');
    const was = performance.getEntriesByType.bind(performance); performance.getEntriesByType = (t) => t === 'navigation' ? [{ type: 'reload' }] : was(t); })();"""
results, errors = [], []


def check(name, cond):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)


def stand_ins():
    """Two sets with the same row ids. The second has other weights, its own settings and a public box price."""
    a = wt.hobby_only_demo(FACTS); del a["Products"]["Box_Price"]; a["Products"]["Product"] = ["Prizm Black Hobby"]
    b = wt.hobby_only_demo(FACTS); b["Products"]["Product"] = ["Hobby Box"]; b["Products"]["Box_Price"] = [110]
    b["Players"]["Weight"] = [1 + 3 * (i % 5) for i in range(len(b["Players"]["id"]))]
    b["Value_Settings"] = {"id": [1], "Setting": ["Autos"], "Value": [5], "Source": [""], "As_Of": [None]}
    return {ONE: a, TWO: b}


def open_page(browser, base, data, w=1100, storage=None, broken=None, keep=None, at=None, hold=None, wait=True, tail="", index=False):
    """broken: documents that fail (and "list", for sets.json). hold: which requests wait for pg.release(), a test of (doc, table).
    index: as the page opens; else as it reloads on a break."""
    at = at or FOLDER
    ctx = keep or browser.new_context(viewport={"width": w, "height": 900})
    pg = ctx.new_page(); pg.set_default_timeout(6000)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    asked, held = [], []

    def tables(route):
        doc, t = re.search(r"/api/docs/([^/]+)/tables/([^/]+)/data", route.request.url).groups()
        asked.append((route.request.method, doc, t))
        if hold and hold(doc, t):
            return held.append((doc, t, route))
        answer(doc, t, route)

    def answer(doc, t, route):
        if broken and doc in broken:
            return route.fulfill(status=500, body="{}")
        got = data[doc].get(t)
        return route.fulfill(status=200 if got else 404, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(got or {}))
    pg.route("**/api/docs/**", tables)

    def listed(route):
        asked.append(("GET", "list", "")); held.append(("list", "", route)) if hold and hold("list", "") else list_now(route)

    def list_now(route):
        route.fulfill(status=500, body="{}") if broken and "list" in broken else route.fulfill(content_type="application/json", body=json.dumps(SETS))

    def release(which=lambda doc, t: True):
        nonlocal hold
        was = hold; hold = lambda doc, t: bool(was and was(doc, t)) and not which(doc, t)
        for x in [x for x in held if which(x[0], x[1])]:
            held.remove(x); list_now(x[2]) if x[0] == "list" else answer(*x)
        pg.wait_for_timeout(250)
    pg.release = release
    pg.route("**/sets.json", listed)
    pg.route("**/fonts.g*/**", lambda r: r.abort())
    if storage and at.endswith("/dev"):
        storage = {"dev:" + k: v for k, v in storage.items()}
    if storage:
        pg.add_init_script("".join(f"if (!localStorage.getItem({json.dumps(k)})) localStorage.setItem({json.dumps(k)},{json.dumps(json.dumps(v))});" for k, v in storage.items()))
    if INDEX and not index: pg.add_init_script(RELOADED)
    pg.goto(f"{base}/{at}/{tail}")
    pg.wait_for_selector(":is(#bnew, #bedit, #beditor, #rfinish):visible")
    if wait:
        pg.wait_for_function("() => !document.querySelector('main').textContent.includes('Loading…')")
    pg.asked = asked
    return pg


def act(pg, key):
    """Copy spots, Duplicate, Export or Delete, for the break that's shown."""
    if pg.locator("#bexport").count(): pg.click({"spots": "#bspots", "copy": "#bcopy", "export": "#bexport", "delete": "#bdelete"}[key])
    elif key == "delete": pg.click("#rdel")
    else: pg.click("#bmenu"); pg.click(f'.breakmenu [data-key="{key}"]')


def add_box(pg, text, qty, price=None):
    pg.fill("#badd", text); pg.press("#badd", "Enter")
    line = pg.locator("#breakbar .bline[data-prod]", has_text=text)
    line.locator(".bqty").fill(str(qty))
    if price is not None:
        line.locator(".bprice").fill(str(price))


def costs(pg):
    return pg.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#list .tcard, #list .srow')].map((c) =>
        [c.dataset.group, Number(c.querySelector('.tfig b, .c-target').textContent.replace(/[^0-9.]/g, ''))]))""")


def code(prefix, x):
    return prefix + base64.b64encode(json.dumps(x).encode()).decode()


def import_code(pg, text):
    if pg.query_selector("#custbtn"): pg.click("#custbtn"); pg.click("#ctimpbtn")
    else: pg.click("#row-breaks"); pg.click("#bimport")
    pg.fill("#ctboxin", text); pg.click("#ctboxgo"); pg.wait_for_timeout(100)
    if pg.is_visible("#ctclose"): pg.click("#ctclose")


def export_code(pg):
    """The code of the break or run that's shown, as the page offers it when the browser won't copy it."""
    pg.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(); }")
    if pg.query_selector("#custbtn"): pg.click("#custbtn"); pg.click("#bkexport")
    else: act(pg, "export")
    pg.wait_for_selector("#ctboxin"); out = pg.input_value("#ctboxin"); pg.click("#ctclose"); return out


def expected(data, lines):
    """Each spot's cost worked out apart from the page: every line split by its own set's box."""
    out = {}
    for doc, n, price in lines:
        s = data[doc].get("Value_Settings")
        shares = wt.hobby_box_shares(data[doc], dict(zip(s["Setting"], s["Value"])) if s and s["id"] else None)
        for t, x in shares.items():
            out[t] = out.get(t, 0) + x * n * price
    return out


def test_edit_bars(browser, base):
    """Saving or leaving a break is apart from the actions for its spots (#211)."""
    focus = lambda pg: pg.evaluate("() => document.activeElement.id || Object.keys(document.activeElement.dataset)[0] || ''")
    label = lambda pg: pg.inner_text("#ecancel")
    box = lambda pg, x: pg.locator(x).bounding_box()
    for w in (1100, 390, 320):
        pg = open_page(browser, base, stand_ins(), w=w); say = lambda x: f"edit bars at {w}px: {x}"
        pg.click("#bnew"); check(say("a new break with nothing in it closes"), label(pg) == "Close"); pg.click("#ecancel"); check(say("Close doesn't ask"), not pg.is_visible("#beditor"))
        pg.click("#bnew"); pg.fill("#bnamein", "Friday"); add_box(pg, "Prizm Black Hobby", 6, 150)
        check(say("it names the new break, and Delete break"), "New break" in pg.inner_text("#ehwhat") and "Friday" in pg.inner_text("#ehwhat") and label(pg) == ("Delete" if PLAIN else "Delete break"))
        for i in (0, 1): pg.locator("#list [data-selspot]").nth(i).check()
        check(say("the spots' bar has no way out and no Save"), pg.locator("#toolbar :is(#ecancel, #esave)").count() == 0 and pg.is_visible("#toolbar #eadd"))
        pg.evaluate("() => { document.querySelector('#list').style.minHeight = '2000px'; scrollTo(0, 1500); }"); pg.wait_for_timeout(150)
        head, bar = box(pg, "#ehead"), box(pg, "#toolbar")
        check(say(f"both stay in view, one under the other ({head['y']:.0f}, {bar['y']:.0f})"), abs(head["y"]) < 1 and abs(bar["y"] - head["height"]) < 1)
        check(say("nothing scrolls sideways"), pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        pg.click("#ecancel"); check(say("it asks about deleting, beside the spots' actions"), "Delete break?" in pg.inner_text("#ehask") and pg.is_visible("#eadd") and not pg.is_visible("#esave"))
        check(say("the answer in focus keeps the break"), focus(pg) == "ekeep"); pg.keyboard.press("Enter")
        check(say("Enter keeps editing, with the selection"), pg.is_visible("#beditor") and pg.is_visible("#esave") and focus(pg) == "ecancel" and pg.locator("#list [data-selspot]:checked").count() == 2)
        pg.click("#ecancel"); pg.keyboard.press("Escape"); check(say("so does Escape"), pg.is_visible("#esave") and focus(pg) == "ecancel")
        pg.click("#esave"); check(say("the bar goes once it's saved"), not pg.is_visible("#ehead") and NAMED(pg) == "Friday")
        pg.click("#bedit"); check(say("a saved break with no changes closes"), label(pg) == "Close" and "Editing" in pg.inner_text("#ehwhat"))
        pg.fill("#bnamein", "Saturday"); check(say("a changed one says Discard changes"), label(pg) == "Discard changes"); pg.click("#ecancel")
        check(say("and asks that"), "Discard changes?" in pg.inner_text("#ehask")); pg.click("#ediscard"); check(say("discarding keeps the saved break"), NAMED(pg) == "Friday"); pg.context.close()


def test_icons(browser, base):
    """The menu under the name goes places. What acts on the break is by its name, as icons (#215, #217)."""
    focus = lambda pg: pg.evaluate("() => document.activeElement.id || Object.keys(document.activeElement.dataset)[0] || ''")
    for w in (1100, 390, 320):
        phone = w < 600; pg = open_page(browser, base, stand_ins(), w=w); say = lambda x: f"icons at {w}px: {x}"
        buttons = lambda: pg.locator("#bsummary :is(.racts, .pacts) button").all_inner_texts()
        icons = lambda: pg.evaluate("() => [...document.querySelectorAll('.nicon')].filter((x) => x.offsetParent).map((x) => x.getAttribute('aria-label'))")
        fits = lambda: pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        check(say("none without a break"), icons() == [])
        new_break(pg, "Saturday", ("Prizm Black Hobby", 1, 100)); new_break(pg, "Friday", ("Prizm Black Hobby", 6, 150))
        pg.click("#bmenu"); got = MENU_KEYS(pg)[2:]; pg.keyboard.press("Escape")
        check(say(f"the menu under the name only goes places ({got})"), got == ["active"] + ([] if INDEX else ["finished"]) + (["new"] if phone else []))
        check(say(f"being set up ({buttons()}, {icons()})"), buttons() == (["Duplicate", "Edit", "Start"] if PLAIN else ["Copy spots", "Edit break", "Start break"]) and icons() == ["Copy spots" if PLAIN else "Duplicate", "Export", "Delete" if PLAIN else "Delete break"] and fits())
        pg.focus("#bcopy"); pg.keyboard.press("Enter"); check(say("Duplicate opens a copy, and an edit has no icons"), pg.input_value("#bnamein") == "Friday copy" and icons() == []); pg.click("#ecancel"); pg.click("#ediscard")
        pg.click("#bedit"); check(say("Delete break isn't in the editor of a saved break"), "Delete" not in pg.inner_text("#beditor") + pg.inner_text("#ehead")); pg.click("#ecancel")
        pg.click("#bdelete"); check(say("Delete break asks, with the focus on Keep"), "Delete this break?" in pg.inner_text("#bsummary") and focus(pg) == "dno")
        pg.keyboard.press("Enter"); check(say("Keep keeps it"), NAMED(pg) == "Friday" and focus(pg) == "bdelete")
        # The question is about the break it was asked for.
        pg.click("#bdelete"); pg.click("#bmenu"); pg.click(".breakmenu .si:has-text('Saturday')"); check(say("opening another break drops the question"), NAMED(pg) == "Saturday" and "Delete this" not in pg.inner_text("#bsummary"))
        pg.click("#bmenu"); pg.click(".breakmenu .si:has-text('Friday')"); check(say("and it's not there on return"), "Delete this" not in pg.inner_text("#bsummary"))
        # A spot's page.
        pg.locator("#list [data-toggle]").first.click(); pg.locator("[data-gvopen]").first.click(); pg.wait_for_selector("#gvback"); check(say(f"on a spot's page too ({icons()})"), icons() == ["Copy spots" if PLAIN else "Duplicate", "Export", "Delete" if PLAIN else "Delete break"])
        pg.click("#bdelete"); check(say("Delete there goes to the break, and asks"), not pg.is_visible("#gvback") and pg.is_visible("[data-delyes]") and focus(pg) == "dno"); pg.keyboard.press("Enter")
        pg.click("#row-breaks"); check(say("none on the list of breaks"), icons() == []); pg.go_back(); pg.wait_for_selector("#bstart")
        pg.click("#bstart"); pg.wait_for_selector("#rfinish")
        check(say(f"selling ({buttons()}, {icons()})"), buttons() == (["Duplicate", "Finish"] if PLAIN else ["Copy spots", "Finish break"]) and icons() == ["Copy spots" if PLAIN else "Duplicate", "Export", "Delete" if PLAIN else "Delete run"] and fits())
        pg.click("#bdelete"); check(say("Delete run asks, with the focus on Keep"), "Delete this run?" in pg.inner_text("#bsummary") and focus(pg) == "rno")
        pg.keyboard.press("Enter"); check(say("Keep keeps the run"), pg.is_visible("#rfinish") and focus(pg) == "bdelete")
        pg.click("#rfinish"); pg.click("#rfinishyes")
        check(say(f"finished ({buttons()}, {icons()})"), buttons() == (["Duplicate"] if PLAIN else []) + ["Reopen", "Print"] and icons() == ([] if PLAIN else ["Duplicate"]) + ["Export", "Delete" if PLAIN else "Delete break"] and fits())
        pg.click("#rreopen"); pg.click("#bdelete"); pg.click("#rdelyes"); pg.click("#bdelete"); pg.click("[data-delyes]")
        check(say("deleting the run, then the break, leaves the other one"), NAMED(pg) == "Saturday" and focus(pg) == "bmenu" and pg.evaluate("() => Breaks.list().length") == 1)
        pg.click("#bdelete"); pg.click("[data-delyes]"); check(say("and the last one can go too"), pg.evaluate("() => Breaks.list().length") == 0 and focus(pg) == "bnew" and icons() == []); pg.context.close()


def test_mixed(browser, base):
    data = stand_ins(); pg = open_page(browser, base, data)
    check("empty: no spots until a box is counted", pg.locator("#list :is(.tcard, .srow)").count() == 0)
    pg.click("#bnew"); pg.click("#badd")
    names = pg.locator("#baddlist li").all_text_contents()
    check(f"boxes: both sets' products are offered, each saying its set once ({names})", names == ["Prizm Black Hobby", "Crown Royale Hobby Box"])
    add_box(pg, "Prizm Black Hobby", 6, 150)
    add_box(pg, "Crown Royale Hobby Box", 4)
    check("boxes: a public box price is filled in", pg.locator("#breakbar .bline[data-prod]", has_text="Crown").locator(".bprice").input_value() == "110")
    tip = pg.locator("#breakbar .btip").first.text_content()
    check(f"boxes: the box's contents don't repeat the set's name ({tip})", "Prizm" not in tip and "auto" in tip)
    pg.click("#esave")
    got, want = costs(pg), expected(data, [(ONE, 6, 150), (TWO, 4, 110)])
    check(f"mix: spots add up to the total ({sum(got.values())})", sum(got.values()) == 1340 and "1,340" in pg.text_content("#btotal"))
    check(f"mix: each line is split by its own set's box, weights and settings ({got})", set(got) == set(want) and all(abs(got[t] - want[t]) <= 1.01 for t in want))
    apart = expected(data, [(ONE, 6, 150)]), expected(data, [(TWO, 4, 110)])
    check("mix: the two sets really do split differently", any(abs(apart[0][t] / 900 - apart[1][t] / 440) > 0.01 for t in want))
    check("nothing is written to Grist", {m for m, _, _ in pg.asked} == {"GET"})

    # Kept in this browser, and a pulled 1/1 is picked up from either set.
    pg2 = open_page(browser, base, data, keep=pg.context)
    check("saved: the break comes back after a reload", costs(pg2) == got)
    pg2.click("#list [data-toggle]"); pg2.locator("[data-gvopen]").first.click(); pg2.wait_for_selector("#gv .csec, #gv .group, #gv section")
    for b in pg2.locator("#gv [aria-expanded=false][data-group], #gv [aria-expanded=false][data-toggle]").all(): b.click()
    pg2.wait_for_timeout(100)
    text = pg2.text_content("#gv")
    check("a spot's page lists the cards of both sets", "Prizm Black · " in text and "Crown Royale · " in text)

    # Runs work as they do in the widget.
    pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    raw = json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]
    check(f"run: it names both sets and keeps the costs ({raw['set']})", raw["set"] == "Prizm Black + Crown Royale" and sum(s["base"] for s in raw["spots"]) == 1340)
    pg.locator("#list .ck").first.check(); sale(pg)
    check("run: a spot can be sold", ("1 spot" if PLAIN else "1 of") in pg.text_content("#rsold h2"))
    pg.context.close()


def dollars(text):
    """Every amount in a text, without its sign: "−$1,016.95" → 1016.95."""
    return [float(x.replace(",", "")) for x in re.findall(r"\$([\d,]+(?:\.\d+)?)", text)]


def price(pg, x):
    """Enters a price for the spots selected."""
    if ASKS: pg.click("#rsell")
    pg.fill("#rprice", str(x))


def sale(pg, x=None):
    """Sells the spots selected, for what they ask unless there's a price."""
    if x is not None: price(pg, x)
    elif ASKS: pg.click("#rsell")
    pg.click(SELL)


def sell(pg, i, price):
    """Sells a spot by its place in the run."""
    pg.locator(f'[data-rpick="{i}"]').check(); sale(pg, str(price))


def test_target(browser, base):
    """The target covers the costs, the profit and the fees on the sales; a run shows the sales against it."""
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150)
    pg.fill("#goal", "180"); pg.fill("#fee", "11.5"); total, even = 1080 / 0.885, 900 / 0.885
    said = [pg.text_content(x) for x in (EVEN, TOTAL, "#feesum", "#goalsum")]
    check(f"target: break even, the target and the fees ({said})", said == ["$1,017", "$1,220", "$140", "$180"])
    pg.fill("#price", "50"); check("target: Other costs move break even too", pg.text_content(EVEN) == "$1,073" and pg.text_content(TOTAL) == "$1,277"); pg.fill("#price", "")
    pg.click("#esave"); check("target: the summary names the profit and the fees", ("Profit$180" if SHEET else "Profit · $180" if PLAIN else "Target profit · $180") in pg.text_content("#bsummary") and ("Fees 11.5%$140" if SHEET else "Fees 11.5% · $140") in pg.text_content("#bsummary"))
    copied = open_page(browser, base, stand_ins()); import_code(copied, export_code(pg)); copied.click("#bedit")
    check("target: a code carries the profit apart from Other costs", [copied.input_value(x) for x in ("#price", "#goal", "#fee")] == ["", "180", "11.5"]); copied.context.close()

    pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    run = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]
    t = [s["base"] for s in run()["spots"]]
    check("run: the spots' targets add up to the break's", sum(t) == 1220)
    where = lambda k: pg.evaluate("(k) => { const b = document.querySelector('.rfill').getBoundingClientRect(), l = document.querySelector(k).getBoundingClientRect(); return (l.left + l.width / 2 - b.left) / b.width; }", k)
    lines = where(".rline.even"), where(".rline.goal")
    check(f"run: the bar has a line at break even and one at the target ({lines})", pg.locator(".rline").count() == 2 and abs(lines[0] / lines[1] - even / total) < 0.01 and [x.strip() for x in pg.locator(".rlab").all_text_contents()] == ["Break even $1,017", "Target $1,220"])
    check("run: nothing sold, nothing over or under", pg.text_content("#rsold h2").strip() == ("Sold 0 spots$0" if PLAIN else f"Sold 0 of {len(t)}") and pg.locator(".rbig span").count() == 0)
    card = pg.locator('#list [data-rspot="0"]'); said = card.locator(".ttop").text_content()
    check(f"run: a card has its target and break even where its players were ({said})", [x.is_visible() for x in card.locator(".ttop .tp").all()] == [True, True] and dollars(said) == [t[0], math.ceil(t[0] * even / total)] and ("asking" in card.locator(".tfig").text_content()) == (not PLAIN) and "Target" not in card.locator(".tfig").text_content())
    card.locator(".tmore").click(); check("run: its players are listed when it's opened", pg.locator("#list .tpanel .pname").count() > 0); pg.locator('#list [data-rspot="0"] .tmore').click()
    sell(pg, 0, t[0] + 4)
    sell(pg, 1, t[1] - 43); sell(pg, 2, t[2])
    rows = pg.locator("#rsold .rv").all_text_contents()
    check(f"run: each sold spot is over, under or on its target ({rows})", sorted(rows) == ["$4 over", "$43 under", "On target"])
    check("run: and the heading adds them up", pg.text_content(APART_BY) == "$39 under" and dollars(pg.text_content(".rbig b")) == [sum(t[:3]) - 39] and (not PLAIN or dollars(pg.text_content("#rsold h2")) == [sum(t[:3]) - 39]))
    fill = pg.evaluate("document.querySelector('.rfill .got').getBoundingClientRect().width / document.querySelector('.rfill').getBoundingClientRect().width")
    check("run: the bar fills with the sales, and its lines stay put", abs(fill / lines[1] - (sum(t[:3]) - 39) / total) < 0.01 and (where(".rline.even"), where(".rline.goal")) == lines)
    text = pg.text_content("#rside"); check("run: the fees and the profit wait for the record", "ee" not in text.replace("Break even", "") and "rofit" not in text)

    # Remove takes a spot off the sale, as unsold. It's under the sold ones until it's asked for, and no price moves.
    was = pg.locator("#list .ttop").all_text_contents(); pg.locator('[data-rpick="3"]').check(); pg.click("#rrem")
    check("unsold: Remove takes the spot off the sale at once", pg.locator('[data-rpick="3"]').count() == 0 and pg.text_content("#rmore").strip() == ("1 removed" if PLAIN else "1 unsold") and run()["moves"] == [])
    check("unsold: the sold spots are the only ones listed, and the numbers stay", pg.locator("#rsold .rrow").count() == 3 and "$39 under" in pg.text_content(APART_BY) and pg.locator("#list .ttop").all_text_contents() == was[1:] and pg.locator(".rfill > *").count() == 1)
    pg.click("#rmore"); own = t[3] * 900 / 1220
    check("unsold: it opens to the spot, at its cost", pg.locator("#rsold .rrow").count() == 4 and abs(dollars(pg.locator("#rsold .rv").last.text_content())[0] - own) <= 1)
    pg.locator("#rsold .rrow").last.click(); pg.click("#rback"); check("unsold: and it can be put back", pg.locator("#rmore").count() == 0 and pg.locator('[data-rpick="3"]').count() == 1)
    pg.locator('[data-rpick="3"]').check(); pg.click("#rrem")
    name = run()["spots"][1]["name"]; pg.locator("#rsold .rrow", has_text=name).click(); pg.click("#rback")
    check("undo: a sale that fell through leaves the numbers", "$4 over" in pg.text_content(APART_BY) and pg.locator('[data-rpick="1"]').count() == 1)
    sell(pg, 1, t[1] - 43)
    for i in range(5, len(t) - 1): sell(pg, i, t[i])  # the last stays for sale

    # A sale with no fees is measured without the fees: against the target less its fees, and none are taken from it.
    bare = math.floor(t[4] * 0.885 + 0.5); pg.locator('[data-rpick="4"]').check(); price(pg, bare + 5); check("fees: on unless they're cleared", pg.is_checked("#rfee")); pg.locator("#rfee").uncheck()
    check("no fees: the price typed stays, and the target is without the fees", pg.input_value("#rprice") == str(bare + 5) and pg.text_content("#rsel .ewhat small") == f"Target ${bare}")
    fill = lambda: pg.evaluate("document.querySelector('.rfill .got').getBoundingClientRect().width / document.querySelector('.rfill').getBoundingClientRect().width")
    was = fill(); pg.click(SELL); row = pg.locator("#rsold .rrow", has_text="$5 over" if PLAIN else "No fees")
    check("no fees: the sold spot says so, and is $5 over", row.count() == 1 and row.locator(".rv").text_content() == "$5 over" and "$34 under" in pg.text_content(APART_BY))
    check("no fees: it goes further on the bar", abs((fill() - was) / lines[1] - (bare + 5) / 0.885 / total) < 0.01)
    row.click(); row = pg.locator("#rsold li.on .rrow"); pg.locator("#rsoldfee").check(); check("no fees: it can be changed after the sale", pg.locator("#rsold li.on .rv").text_content() == f"${t[4] - bare - 5} under" and "No fees" not in pg.text_content("#rsold li.on .rrow") and "free" not in run()["spots"][4])
    pg.locator("#rsoldfee").uncheck(); pg.click("#rdone")
    pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc")
    table = lambda k: pg.evaluate("(k) => [...document.querySelector(k).rows].map((r) => [...r.cells].map((c) => c.innerText.trim()))", k)
    num = lambda x: 0 if x == "$—" else dollars(x)[0] * (-1 if "−" in x else 1)
    sheet = table(".rsheet"); aside = table(".rapart") if APART else [r for r in sheet if r[0].startswith("Unsold")]; out = abs(num(aside[0][1])); rec = {r[0]: num(r[1]) for r in sheet}; near = lambda a, b: abs(a - b) < 0.011
    taxed = sum(t[:-1]) - t[3] - t[4] - 39; sales = taxed + bare + 5
    check(f"record: sales, costs, fees, unsold and profit are a line each ({list(rec)})", list(rec) == [f"Sales {len(t) - 2} spots", "Costs", "Fees 11.5%", *([] if APART else ["Unsold 2 spots"]), "Profit", "Target profit"] and len(aside) == 1 and aside[0][0] == ("Unsold 2 spots at cost" if APART else "Unsold 2 spots"))
    of = lambda k: next(v for x, v in rec.items() if x.startswith(k)); fees = -of("Fees")
    check(f"record: the lines come to the profit ({rec})", of("Sales") == sales and near(-of("Costs") + out, 900) and abs(fees - taxed * 0.115) < 0.06 and near(rec["Profit"], sales - 900 - fees + (out if APART else 0)) and rec["Target profit"] == 180)
    every = table(".rspots"); head, *rows = [r for r in every if len(r) > 1]; foot, rest = [r for r in rows if r[0].startswith("Total")] if APART else (rows[-1], None); rows = [r for r in rows if not r[0].startswith("Total")]; own = rows[-2:]
    check(f"record: a spot has its cost, price, fees and profit ({rows[0]})", [x.lower() for x in head] == ["spot", "cost", "sold for", "fees", "profit"] and all(near(num(r[4]), num(r[2]) - num(r[3]) - num(r[1])) for r in (rows[:-2] if APART else rows)))
    check(f"record: the unsold spots are last, with $— for a price and fees ({own})", all(r[2:] == ["$—"] * 3 if APART else r[2:4] == ["$—", "$—"] for r in own) and near(sum(num(r[1]) for r in own), out))
    check("record: under a heading of their own", every.index(["Unsold"]) == len(rows) - (0 if APART else 1) and pg.locator(".rout").count() == 0)
    check("record: so has the sale with no fees", [r[3] for r in rows[:-2]].count("$—") == 1 and "No fees" not in pg.text_content(".rdoc") and "Yours" not in pg.text_content(".rdoc"))
    check(f"record: the columns add up to the totals ({foot})", near(sum(num(r[1]) for r in rows), 900) and near(num(foot[1]), 900 - (out if APART else 0)) and (not APART or near(num(rest[1]), out) and rest[0] == "Total unsold" and rest[2:] == ["$—"] * 3) and num(foot[2]) == sales and near(sum(num(r[3]) for r in rows), fees) and near(num(foot[3]), fees) and near(sum(num(r[4]) for r in rows), rec["Profit"]) and near(num(foot[4]), rec["Profit"]))
    text = pg.text_content(".rdoc"); check("record: the spots' targets are left out", "under" not in text and "over" not in text)
    pg.context.close()

    # A player break is a table: its prices are columns, and on a phone break even is with the spot that's selected.
    for w in (1100, 320):
        pg = open_page(browser, base, stand_ins(), w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "180"); pg.fill("#fee", "11.5"); pg.click('[data-btype="player"]'); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
        head = pg.locator("#list thead .c-even"); pg.locator('[data-rpick="0"]').check()
        check(f"player break at {w}px: break even is there", head.count() == 1 and head.is_visible() == (w > 600) and pg.is_visible(".rphone") == (w <= 600) and pg.evaluate("document.documentElement.scrollWidth <= innerWidth")); pg.context.close()

    # From before v7: the profit was typed as Other costs, and a run kept no plan.
    before = {"id": "a", "name": "Before", "type": "team", "boxes": {f"{ONE.lower()}:prizm black hobby": {"qty": 6, "price": 150}}, "other": 180, "fee": 10, "spots": []}
    was = {"id": "r1", "breakId": "zz", "name": "Older", "type": "team", "set": "Prizm Black", "boxes": "2 × Prizm Black Hobby", "started": 1766000000000, "finished": None, "moves": [{"from": 3, "to": [0, 1, 2]}], "spots": [{"name": n, "color": "#336699", "base": 150, "players": [], "state": "spread" if n == "Dd" else "open"} for n in ("Aa", "Bb", "Cc", "Dd")]}
    pg = open_page(browser, base, stand_ins(), storage={"bk:breaks": {"sets": {"mix": {"name": "", "current": "a", "draft": None, "list": [before]}}}, "cl:runs": {"sets": {"mix": {"current": None, "list": [was]}}}})
    pg.click("#bedit"); check("before v7: Other costs open as the target profit", [pg.input_value(x) for x in ("#price", "#goal", "#fee")] == ["", "180", "10"] and pg.text_content(TOTAL) == "$1,200" and pg.text_content(EVEN) == "$1,000")
    pg.fill("#price", "20"); pg.click("#esave"); pg.reload(); pg.wait_for_selector("#bedit"); pg.wait_for_function("() => !document.querySelector('main').textContent.includes('Loading…')"); pg.click("#bedit")
    check("before v7: once saved, Other costs stay Other costs", [pg.input_value(x) for x in ("#price", "#goal")] == ["20", "180"]); pg.click("#ecancel")
    pg.click("#row-breaks"); pg.locator("#blists", has_text="Older").get_by_text("Older").first.click(); pg.wait_for_selector("#rfinish")
    check("before v7: a run has the target line only", pg.locator(".rline").count() == 1 and pg.text_content(".rlab") == "Target $600")
    sell(pg, 0, 90); pg.locator('[data-rpick="1"]').check(); pg.click("#rrem"); check("before v7: a cost that was spread stays spread", pg.text_content("#rmore").strip() == ("2 removed" if PLAIN else "1 unsold · 1 removed") and "$200" in pg.text_content("#list"))
    if LISTS_OUT: pg.click("#rmore"); rows = pg.locator("#rsold h3, #rmore ~ ul .rrow span b").all_text_contents(); check(f"before v7: it's under Removed, as in the record ({rows})", rows == ["Unsold", "Bb", "Removed", "Dd"]); pg.locator("#rsold .rrow", has_text="Dd").click(); check("before v7: and can be returned", pg.locator("#rback").count() == 1); pg.click("#rdone")
    pg.click("#rfinish"); pg.click("#rfinishyes")
    text = pg.text_content(".rdoc"); check(f"before v7: and its record has the break price as its cost ({text})", "Costs−$200.00" in text and ("Unsold 2 spots at cost$400.00" if APART else "Unsold 2 spots−$400.00") in text and ("Profit−$110.00" if APART else "Profit−$510.00") in text and "Fees" not in text and pg.locator(".rout li").all_text_contents() == ["Dd"] and "Dd" not in pg.text_content(".rspots")); pg.context.close()

    # Without a target profit the spots only have to break even: one line. The labels fit at every width.
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    check("run: without a target profit the one line is break even", pg.locator(".rline").count() == 1 and pg.text_content(".rlab") == "Break even $900"); pg.context.close()
    for w in (320, 390, 900, 1280):
        for goal in ("180", "2500"):
            pg = open_page(browser, base, stand_ins(), w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", goal); pg.fill("#fee", "11.5")
            wide = pg.evaluate("document.documentElement.scrollWidth <= innerWidth"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
            pg.locator('[data-rpick="0"]').check(); bar = pg.evaluate("() => { const b = document.querySelector('#toolbar').getBoundingClientRect(); return [...document.querySelectorAll('#rsel > *')].every((x) => { const r = x.getBoundingClientRect(); return r.left >= b.left && r.right <= b.right && r.bottom <= b.bottom && x.scrollWidth <= x.clientWidth + 1; }) && [...document.querySelectorAll('#list .tcard .ttop .tp')].every((x) => x.offsetHeight > 0); }"); sell(pg, 0, 5)
            inside = pg.evaluate("() => { const m = document.querySelector('#rmoney').getBoundingClientRect(); return [...document.querySelectorAll('.rlab')].every((x) => { const r = x.getBoundingClientRect(); return r.left >= m.left && r.right <= m.right; }) && document.documentElement.scrollWidth <= innerWidth; }")
            pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc"); pg.add_style_tag(content=".rdoc, .rdoc * { font-family: 'DejaVu Sans', Verdana, sans-serif !important; }")  # wider than its own fonts, which may not load
            bar = bar and pg.evaluate("() => { const b = document.querySelector('.rdoc').getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.rdoc :is(td, th)')].every((x) => x.getBoundingClientRect().right <= b.right && x.scrollWidth <= x.clientWidth + 1); }")
            check(f"target at {w}px, ${goal}: the fields, the controls, the bar, its labels and the record fit", wide and bar and inside); pg.context.close()


def check_removed(pg, gone):
    """While a break sells, the line under the Sold list has the spots removed in edit mode too (#240). Leaves the run as it was."""
    run = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]
    line = lambda: pg.text_content("#rmore").strip()
    # What the line opens: each heading with its spots, and whether they're buttons.
    groups = lambda: pg.evaluate("""() => { const out = []; for (let x = document.querySelector('#rmore').nextElementSibling; x; x = x.nextElementSibling) if (x.tagName === 'H3') out.push([x.textContent]); else for (const li of x.children) out.at(-1).push([(li.querySelector('.rrow span b') || li).textContent, !!li.querySelector('button')]); return out; }""")
    was, money = run(), pg.inner_text("#rmoney")
    check(f"removed before the sale: counted with no other removed ({line()})", line() == "1 removed" and groups() == [])
    pg.click("#rmore"); check(f"removed before the sale: by name alone, under Removed ({groups()})", groups() == [["Removed", [gone, False]]] and "$" not in pg.inner_text(".rgone"))
    pg.locator(".rgone li").click(); check("removed before the sale: a click opens and selects nothing", pg.locator("#rsold .redit, #rback").count() == 0 and pg.locator("#list .ck:checked").count() == 0 and run() == was)
    other = was["spots"][1]["name"]; pg.locator('[data-rpick="1"]').check(); pg.click("#rrem"); pg.locator("#rmore[aria-expanded=true]").count() or pg.click("#rmore")
    check(f"removed: both kinds are counted, each under its heading ({line()}, {groups()})", line() == "2 removed" and groups() == [["Unsold", [other, True]], ["Removed", [gone, False]]] and pg.inner_text("#rmoney") == money)
    both = groups(); pg.fill("#q", other); pg.wait_for_timeout(250); check(f"removed: search leaves both there ({groups()})", line() == "2 removed" and groups() == both)
    pg.click("#rmore"); check("removed: and the line can be closed", groups() == []); pg.click("#rmore"); pg.fill("#q", ""); pg.wait_for_timeout(250)
    pg.click("#stream"); check("removed: streamer mode leaves both out", pg.locator("#rmore, .rgone").count() == 0 and gone not in pg.inner_text("main")); pg.click("#stream")
    pg.locator("#rmore[aria-expanded=true]").count() or pg.click("#rmore"); pg.locator("#rsold .rrow", has_text=other).click(); pg.click("#rback")
    check("removed: Return is for the one taken off the sale", line() == "1 removed" and run()["spots"] == was["spots"])
    # A run from before it kept the names has its break's.
    pg.evaluate("() => { const x = JSON.parse(localStorage.getItem('cl:runs')); delete x.sets.mix.list[0].out; localStorage.setItem('cl:runs', JSON.stringify(x)); }"); pg.reload(); pg.wait_for_selector("#rfinish")
    check("removed: a run without the names has its break's", line() == "1 removed"); pg.click("#rmore"); check("removed: and lists them", groups() == [["Removed", [gone, False]]])
    pg.evaluate("(out) => { const x = JSON.parse(localStorage.getItem('cl:runs')); x.sets.mix.list[0].out = out; localStorage.setItem('cl:runs', JSON.stringify(x)); }", was["out"]); pg.reload(); pg.wait_for_selector("#rfinish")


def test_unsold_apart(browser, base):
    """The record's profit is Sales less Costs and Fees, and what the unsold spots cost is apart from it (#242)."""
    if not APART: return
    def record(sold, left, plan={"boxes": 1300, "other": 40, "goal": 160, "fee": 11.5}):
        """sold: [(cost, price, more)]; left: [(cost, state)]."""
        spot = lambda k, cost, **x: {"name": f"Spot {k}", "color": "#336699", "base": cost, "players": [], **x}
        spots = [spot(k, c, state="sold", price=p, at=1766000000000 + k, **x) for k, (c, p, x) in enumerate(sold)]; spots += [spot(len(sold) + k, c, state=st) for k, (c, st) in enumerate(left)]
        run = {"id": "r1", "breakId": "zz", "name": "Done", "type": "team", "set": "", "boxes": "", "started": 1766000000000, "finished": 1766000900000, "moves": [], "spots": spots, **({"plan": plan} if plan else {})}
        pg = open_page(browser, base, stand_ins(), wait=False, storage={"cl:runs": {"sets": {"mix": {"current": "r1", "list": [run]}}}})
        if not pg.locator(".rdoc").count(): pg.click("#row-breaks"); pg.locator("#blists").get_by_text("Done", exact=True).first.click()
        pg.wait_for_selector(".rdoc"); pg.tables = [[[" ".join(c.split()) for c in r] for r in t] for t in pg.evaluate("() => [...document.querySelectorAll('.rdoc table')].map((t) => [...t.rows].map((r) => [...r.cells].map((c) => c.innerText)))")]
        return pg
    sold, left = [(400, 300, {}), (300, 130, {}), (186, 60, {"free": True, "pending": True})], [(200, "open"), (154, "open"), (100, "kept")]
    pg = record(sold, left); sheet, aside, rows = pg.tables
    check(f"unsold: Sales less Costs and Fees is the Profit ({sheet})", sheet == [["Sales 3 spots $60 pending", "$490.00"], ["Costs", "−$886.00"], ["Fees 11.5%", "−$49.45"], ["Profit", "−$445.45"], ["Target profit", "$160.00"]])
    check(f"unsold: its count and cost are under that, on their own ({aside})", aside == [["Unsold 3 spots at cost", "$454.00"]] and pg.evaluate("() => { const [a, b] = ['.rsheet .rgoal', '.rapart'].map((q) => document.querySelector(q).getBoundingClientRect()); return b.top - a.bottom >= 20; }"))
    check(f"unsold: the spots' totals are the same as above ({rows})", [r for r in rows if r[0].startswith("Total")] == [["Total sold", "$886.00", "$490.00", "$49.45", "−$445.45"], ["Total unsold", "$454.00", "$—", "$—", "$—"]] and [r[4] for r in rows if r[0] in ("Spot 3", "Spot 4", "Spot 5")] == ["$—"] * 3)
    was = pg.inner_text(".rdoc"); saved = pg.evaluate("localStorage.getItem('cl:runs')"); pg.emulate_media(media="print"); check("unsold: printed the same", pg.inner_text(".rdoc") == was and pg.is_visible(".rapart")); pg.emulate_media(media="screen")
    check("unsold: the saved run has no profit in it", "profit" not in saved and "unsold" not in saved); pg.context.close()
    pg = record([], left); sheet, aside, rows = pg.tables
    check(f"unsold: with nothing sold, the sheet is at zero ({pg.tables})", [r[1] for r in sheet[:4]] == ["$—"] * 4 and sheet[0][0] == "Sales 0 spots" and aside == [["Unsold 3 spots at cost", "$1,340.00"]] and [r[0] for r in rows if r[0].startswith("Total")] == ["Total unsold"]); pg.context.close()
    pg = record([(c, p, {}) for c, p in ((800, 1000), (540, 700))], []); check(f"unsold: with everything sold, there's nothing of it ({pg.tables})", len(pg.tables) == 2 and pg.tables[0][3] == ["Profit", "$164.50"] and pg.tables[1][-1] == ["Total sold", "$1,340.00", "$1,700.00", "$195.50", "$164.50"] and "nsold" not in pg.inner_text(".rdoc")); pg.context.close()
    pg = record([(100, 0, {})], [(50, "open")], plan=None); check(f"unsold: a spot sold for $0 still has its cost in the profit ({pg.tables})", pg.tables[2][1] == ["Spot 0", "$100.00", "$—", "−$100.00"] and pg.tables[0][-1] == ["Profit", "−$100.00"]); pg.context.close()


def test_take_out(browser, base):
    """A spot removed in edit mode is out of the break, and the others split the whole target."""
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "180"); pg.fill("#fee", "11.5"); before = costs(pg)
    pick = lambda n: pg.locator(f'#list [data-selspot="{n}"]').check()
    gone, second, *_ = names = list(before); left = 1220 - before[gone]
    pick(gone); check("remove: offered for a spot", pg.text_content("#etake") == "Remove"); pg.click("#etake"); after = costs(pg)
    check(f"remove: the others take on its cost, each in proportion ({after})", gone not in after and sum(after.values()) == 1220 and all(abs(after[n] - before[n] * 1220 / left) <= 1.5 for n in after))
    check("remove: break even and the target stay", pg.text_content(EVEN) == "$1,017" and pg.text_content(TOTAL) == "$1,220" and f"{len(names) - 1} spots" in pg.text_content("#esel"))
    check("remove: it's listed under the others", pg.text_content("#bouth") == "1 removed" and gone in pg.text_content(".bout"))
    pg.click("#ecancel"); pg.click("#ediscard") if pg.is_visible("#ediscard") else None; pg.context.close()

    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "180"); pg.fill("#fee", "11.5"); pick(gone); pg.click("#etake"); pg.click("[data-putin]")
    check("remove: Put back returns it at its own cost", costs(pg) == before and pg.locator(".bout").count() == 0)
    pick(gone); pg.click("#etake"); pg.click("#esave")
    check("remove: saved, the summary names it and the list leaves it out", f"Removed{OUT}{gone}" in pg.text_content("#bsummary") and costs(pg) == after and pg.locator(".bout").count() == 0)
    again = open_page(browser, base, stand_ins(), keep=pg.context); check("remove: it's still out after a reload", costs(again) == after and f"Removed{OUT}{gone}" in again.text_content("#bsummary")); again.close()
    copied = open_page(browser, base, stand_ins()); import_code(copied, export_code(pg)); check("remove: a code carries it", costs(copied) == after); copied.context.close()
    pg.click("#bstart"); pg.wait_for_selector("#rfinish"); spots = json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    check("remove: the sale starts without it", {s["name"]: s["base"] for s in spots} == after and sum(s["base"] for s in spots) == 1220)
    if LISTS_OUT: check_removed(pg, gone)
    sell(pg, 0, 400); pg.locator('[data-rpick="1"]').check(); pg.click("#rrem"); pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc")
    listed = lambda: [pg.locator(".rout h3").inner_text().lower(), pg.locator(".rout li").all_text_contents()]
    check(f"remove: the record lists it apart from the spots that were for sale ({listed()})", listed() == ["removed 1 spot", [gone]] and gone not in pg.text_content(".rspots") and pg.locator(".rleft tr").count() == len(after) + APART)
    pg.evaluate("() => { const x = JSON.parse(localStorage.getItem('cl:runs')); delete x.sets.mix.list[0].out; localStorage.setItem('cl:runs', JSON.stringify(x)); }"); pg.reload(); pg.wait_for_selector(".rdoc")
    check("remove: so does one that started before it kept them", listed()[1] == [gone]); pg.context.close()

    # A custom spot is followed when it's renamed, and one spot always stays.
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150)
    pick(gone); pick(second); pg.click("#eadd"); pg.fill("#ename", "Pair"); pg.click("#ecreate"); pick("Pair"); pg.click("#etake")
    check("remove: a custom spot too, with both its teams", "Pair" in pg.text_content(".bout") and len(costs(pg)) == len(names) - 2 and sum(costs(pg).values()) == 900)
    for n in list(costs(pg))[:-1]: pick(n)
    many = len(costs(pg)) - 1; pg.click("#enames"); check("select: three or more are counted, with a list of them", many > 2 and pg.text_content("#enames").strip() == f"{many} spots" and pg.locator("#enamelist li").count() == many)
    pg.click("#etake"); last = costs(pg); pick(list(last)[0])
    check(f"remove: the last spot stays, with the whole cost ({last})", len(last) == 1 and sum(last.values()) == 900 and pg.locator("#etake").count() == 0); pg.context.close()

    # In a player break, and on a phone.
    pg = open_page(browser, base, stand_ins(), w=320); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]'); n = pg.locator("#list tbody :is(tr.group, .srow)").count()
    pg.locator("#list tbody .ck").first.check(); pg.click("#etake"); got = [int(re.sub(r"\D", "", x.split("%")[0].rsplit(" ", 1)[0])) for x in pg.locator("#list tbody :is(.c-val, .c-target)").all_text_contents()]
    check(f"remove: a player's spot, on a phone ({sum(got)})", pg.locator("#list tbody :is(tr.group, .srow)").count() == n - 1 and sum(got) == 900 and pg.evaluate("document.documentElement.scrollWidth <= innerWidth") and pg.locator("[data-putin]").evaluate("(x) => x.offsetHeight") >= 44); pg.context.close()


def test_put_back(browser, base):
    """Several put back in a row: the next button takes the place of the one pressed (#219)."""
    for w, end in ((1100, False), (1100, True), (390, False), (390, True)):
        pg = open_page(browser, base, stand_ins(), w=w); pg.set_viewport_size({"width": w, "height": 420}); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]')
        for i in range(4): pg.locator("#list tbody .ck").nth(i).check()
        pg.click("#etake"); top = "() => document.activeElement.getBoundingClientRect().top"; moved, focus = [], []
        if end: pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        for i in ((0, 0, 0) if end else (1, 1, 1)):
            b = pg.locator("[data-putin]").nth(min(i, pg.locator("[data-putin]").count() - 1)); b.scroll_into_view_if_needed(); was = b.evaluate("(x) => x.getBoundingClientRect().top"); b.evaluate("(x) => x.click()")
            moved.append(abs(pg.evaluate(top) - was)); focus.append(pg.evaluate("document.activeElement.matches('[data-putin]')"))
        at = f"{w}px{', at the end of the page' if end else ''}"; check(f"remove at {at}: Put back leaves the next one in the same place ({moved})", max(moved) <= 2 and all(focus) and pg.evaluate("scrollY") > 0)
        y = pg.evaluate("scrollY"); n = pg.get_attribute("[data-putin]", "data-putin"); pg.evaluate("document.querySelector('[data-putin]').click()"); now = pg.evaluate("[scrollY, document.documentElement.scrollHeight - innerHeight]")
        check(f"remove at {at}: the last one leaves the page where it was ({y}, {now})", abs(now[0] - min(y, now[1])) <= 2 and pg.locator(".bout").count() == 0 and pg.evaluate("document.activeElement.dataset.selspot") == n and pg.text_content("#toast") == f"{'Returned' if PLAIN else 'Put back'} {n}"); pg.context.close()


def copied_spots(pg):
    """What Copy spots puts on the clipboard, as (name, price, players) rows, and the message it shows."""
    pg.evaluate("() => { navigator.clipboard.writeText = (t) => { window.copied = t; return Promise.resolve(); }; }")
    act(pg, "spots"); pg.wait_for_function("document.querySelector('#toast.show')")
    return [tuple(x.split("\t")) for x in pg.evaluate("window.copied").split("\n")], pg.text_content("#toast")


def test_copy_spots(browser, base):
    """The spots, asking prices and players, as rows for Whatnot's custom spot sheet."""
    offered = lambda pg: pg.locator("#bspots").count() if ICONS else [pg.click("#bmenu"), pg.locator('.breakmenu [data-key="spots"]').count(), pg.keyboard.press("Escape")][1]
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "180"); pg.fill("#fee", "11.5")
    names = list(costs(pg)); pick = lambda n: pg.locator(f'#list [data-selspot="{n}"]').check()
    pick(names[0]); pg.click("#etake"); pick(names[1]); pick(names[2]); pg.click("#eadd"); pg.fill("#ename", "Pair - A"); pg.click("#ecreate"); pg.click("#esave")
    want = costs(pg); rows, said = copied_spots(pg)
    check(f"copy spots: a name and a plain price for each, dearest first ({rows})", {n: p for n, p, _ in rows} == {n: str(int(c * 1.2 + .5)) for n, c in want.items()} and [int(p) for _, p, _ in rows] == sorted((int(p) for _, p, _ in rows), reverse=True))
    check(f"copy spots: custom spots by their own names, removed ones left out ({said})", "Pair - A" in [x[0] for x in rows] and names[0] not in [x[0] for x in rows] and said == f"{len(rows)} spots copied")
    about = {n: d for n, _, d in rows}
    check(f"copy spots: the players are the description, dearest first ({about})", about["Pair - A"] == "Trinity Rodman, Temwa Chawinga, Croix Bethune" and about["Houston Dash"] == "Kiki Van Zanten")
    pg.click("#bstart"); pg.wait_for_selector("#rfinish"); kept = json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    check("copy spots: in the order of what each player adds", all([n for n, _ in sorted(x["players"], key=lambda p: -p[1])] == about[x["name"]].split(", ") for x in kept)); check("copy spots: the same list once it's selling", copied_spots(pg)[0] == rows)
    check("copy spots: with the prices on the cards", [int(re.sub(r"\D", "", x)) for x in pg.locator(".tfig b").all_text_contents()] == [int(p) for _, p, _ in rows])
    sell(pg, 0, 400); check("copy spots: a sold spot is left out", copied_spots(pg)[0] == rows[1:])
    pg.evaluate("() => { navigator.clipboard.writeText = () => Promise.reject(); }"); act(pg, "spots"); pg.wait_for_selector("#ctboxin")
    check("copy spots: shown to copy by hand when the browser won't", pg.input_value("#ctboxin") == "\n".join("\t".join(r) for r in rows[1:]) and pg.get_attribute("#ctboxin", "aria-label") == "Spots"); pg.click("#ctclose")
    check("export: still a code, called one", export_code(pg).startswith("RN1:"))
    pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc"); check("copy spots: gone from a finished break", offered(pg) == 0); pg.context.close()

    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]'); pg.click("#esave"); rows, _ = copied_spots(pg)
    check(f"copy spots: a player's own spot has no description ({rows[0]})", len(rows) > 5 and all(len(x) == 3 and not x[2] for x in rows)); pg.context.close()

    # A break with more spots than Whatnot takes, and one whose set can't be read.
    data = stand_ins(); pg = open_page(browser, base, data)
    run = {"id": "r1", "breakId": "", "name": "Big", "set": "Crown Royale", "boxes": "3 × Hobby", "products": [1], "type": "player", "started": 1, "spots": [{"name": f"Player {i}", "base": 10, "players": [], "state": "open"} for i in range(76)]}
    import_code(pg, code("RN1:", {"d": TWO, "r": run})); rows, said = copied_spots(pg)
    check(f"copy spots: over 75, the message has Whatnot's limit ({said})", len(rows) == 76 and said == "76 spots copied · Whatnot limit: 75"); pg.context.close()
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click("#esave")
    down = open_page(browser, base, data, keep=pg.context, broken={ONE}, wait=False); down.wait_for_selector("#bmenu"); down.wait_for_timeout(500)
    check("copy spots: waits for a price", offered(down) == 0); pg.context.close()


STAND_IN = """
  // Answers as the extension does (extension/bridge.js), from window.wn, which the test changes.
  window.wn = { token: true, error: null, asked: [], shows: [{ id: 'S2', title: 'Next week', status: 'scheduled', at: 1.7e12, created: 1 }, { id: 'S1', title: 'Friday mixer', status: 'live', at: 1.7e12, created: 5 }], orders: [], hold: false };
  window.addEventListener('message', (e) => { const m = e.data; if (!m || m.brt !== 'ask') return; wn.asked.push([m.what, m.args]);
    const say = (x) => window.postMessage({ brt: 'answer', id: m.id, ...x }, '*'), known = new Set((m.args || {}).known || []);
    if (wn.error && m.what !== 'hello') return say({ ok: false, error: wn.error, detail: wn.detail });
    say({ ok: true, value: { hello: { version: '1', token: wn.token }, shows: wn.shows, sales: { top: wn.orders.length ? wn.orders.at(-1).id : null, orders: wn.orders.filter((o) => !known.has(o.id)) }, token: null }[m.what] }); });
"""


def test_whatnot(browser, base):
    """The sales of a Whatnot show, through a stand-in for the extension."""
    data = stand_ins(); ctx = browser.new_context(viewport={"width": 1100, "height": 900}); ctx.add_init_script(STAND_IN)
    pg = open_page(browser, base, data, keep=ctx)
    order = lambda n, title, price, at=0: pg.evaluate("([n, t, p, a]) => { wn.orders.push({ id: 'o' + n, at: 1.7e12 + (a || n) * 60000, items: [{ id: 'i' + n, title: t, price: p }] }); }", [n, title, price, at])
    poll = lambda: [pg.evaluate("Whatnot.poll()"), pg.wait_for_timeout(60)]
    run = lambda: next(r for r in json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"] if not r.get("finished"))
    state = lambda: {s["name"]: (s["price"] if s["state"] == "sold" else s["state"]) for s in run()["spots"]}
    odd = lambda: pg.locator("#wnlist .rrow b:first-child").all_text_contents()
    pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#fee", "11.5"); names = list(costs(pg))
    for n in ("Angel City FC", "Portland Thorns FC"): pg.locator(f'#list [data-selspot="{n}"]').check()
    pg.click("#eadd"); pg.fill("#ename", "West - Others"); pg.click("#ecreate"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#wshow:not([disabled])")
    check("whatnot: the shows are offered, live ones first", pg.locator("#wshow optgroup").evaluate_all("(x) => x.map((g) => g.label)") == ["Live", "Scheduled"] and "Friday mixer" in pg.text_content("#wshow"))

    order(1, "NWSL Mixer PYT - Gotham FC", 56); order(2, "Rodman auto /25", 80); order(3, "NWSL Mixer PYT – west -  others", 30); pg.select_option("#wshow", "S1"); pg.wait_for_selector("#wstop"); pg.wait_for_timeout(150)
    got = state(); check(f"whatnot: orders sell the spots they name, a custom one with a dash included ({got})", got["Gotham FC"] == 56 and got["West - Others"] == 30 and got["Washington Spirit"] == "open")
    check("whatnot: at the order's time, with fees", [s["at"] for s in run()["spots"] if s["name"] == "Gotham FC"] == [1.7e12 + 60000] and "No fees" not in pg.text_content("#rsold") and "$86" in pg.text_content(".rbig"))
    check(f"whatnot: an order that names no spot is unmatched ({odd()})", odd() == ["Rodman auto /25"] and pg.text_content("#wnlist h2") == "Orders 1")
    check("whatnot: the show and when it synced", re.search(r"Friday mixer\s*Synced \d+:\d\d [AP]M", pg.text_content("#wnhead")) is not None)
    poll(); check("whatnot: asked again, it says what it has and nothing is counted twice", pg.evaluate("wn.asked.at(-1)") == ["sales", {"show": "S1", "since": 5, "to": "o3", "known": ["o1", "o2", "o3"]}] and state() == got and len(run()["sync"]["items"]) == 3)

    # By hand, undone and dismissed (Ignore, after v10).
    i = next(k for k, s in enumerate(run()["spots"]) if s["name"] == "Washington Spirit"); sell(pg, i, 200); order(4, "NWSL Mixer PYT - Washington Spirit", 210); poll()
    check(f"whatnot: a spot sold by hand keeps its price, and its order is unmatched ({odd()})", state()["Washington Spirit"] == 200 and odd() == ["NWSL Mixer PYT - Washington Spirit", "Rodman auto /25"])
    pg.click("#rsold .rrow:has-text('Gotham FC')"); pg.click("#rback"); poll()
    check("whatnot: a sale that's undone stays undone, with its order unmatched", state()["Gotham FC"] == "open" and "NWSL Mixer PYT - Gotham FC" in odd())
    pg.click("#wnlist .rrow:has-text('Gotham FC')"); check("whatnot: opened, it has the spot it names, and only those not sold", pg.locator("#wspots label:has(:checked)").all_text_contents() == ["Gotham FC"] and "Washington Spirit" not in pg.text_content("#wspots"))
    pg.click("#wsold"); check("whatnot: given its spot by hand", state()["Gotham FC"] == 56 and "Gotham FC" not in str(odd()))
    pg.click("#wnlist .rrow:has-text('Rodman')"); check("whatnot: a spot has to be chosen for one that names none", pg.is_disabled("#wsold")); pg.click("#woff")
    check("whatnot: dismissed, it's gone", odd() == ["NWSL Mixer PYT - Washington Spirit"]); pg.click(".tundo"); check("whatnot: and Undo brings it back", "Rodman auto /25" in odd())
    pg.click("#wnlist .rrow:has-text('Rodman')"); pg.click("#woff"); poll(); pg.reload(); pg.wait_for_selector("#wstop"); pg.evaluate("wn.orders = []"); poll()
    check("whatnot: all of it is still so after a reload", odd() == ["NWSL Mixer PYT - Washington Spirit"] and state()["Gotham FC"] == 56 and pg.evaluate("wn.asked.findLast((x) => x[0] === 'sales')[1].known.length") == 4)

    # One order for two spots.
    pg.evaluate("wn.orders = []"); order(11, "Dash + West combo", 100, 11); pg.click("#rsold .rrow:has-text('West - Others')"); pg.click("#rback"); poll(); one = lambda n: next(s for s in run()["spots"] if s["name"] == n)
    asks = {n: int(re.sub(r"\D", "", pg.locator(f'.group:has-text("{n}") .tfig b').text_content())) for n in ("Houston Dash", "West")}
    pg.click("#wnlist .rrow:has-text('combo')"); pg.check('#wspots label:has-text("Houston Dash") input'); poll(); pg.check('#wspots label:has-text("West") input')
    check("whatnot: spots ticked for an order stay ticked while it syncs", pg.locator("#wspots :checked").count() == 2); pg.click("#wsold"); a, b = one("Houston Dash"), one("West - Others")
    check(f"whatnot: one order sells both, sharing its price by what they're asking ({asks}, {a['price']}, {b['price']})", a["state"] == b["state"] == "sold" and a["price"] + b["price"] == 100 and abs(a["price"] - 100 * asks["Houston Dash"] / sum(asks.values())) <= 1 and a["at"] == 1.7e12 + 11 * 60000)
    entry = pg.locator("#rsold .rrow.many"); check(f"whatnot: they're one entry ({entry.all_inner_texts()})", entry.count() == 1 and entry.locator("b:not(.rv)").all_text_contents() == ["West - Others", "Houston Dash"] and ("$100" if PLAIN else "$100 · 2 spots") in entry.text_content() and "combo" not in str(odd()))
    pg.evaluate("() => { const x = JSON.parse(localStorage.getItem('cl:runs')); for (const s of Object.values(x.sets)) for (const r of s.list) for (const p of r.spots) delete p.bundle; localStorage.setItem('cl:runs', JSON.stringify(x)); }")
    pg.reload(); pg.wait_for_selector("#wstop"); poll(); check("whatnot: also when it was saved before there were bundles", pg.locator("#rsold .rrow.many").count() == 1 and "combo" not in str(odd()))
    pg.click("#rsold .rrow.many"); pg.click("#rback"); check("whatnot: undone, both are for sale and the order is unmatched once", one("Houston Dash")["state"] == one("West - Others")["state"] == "open" and str(odd()).count("combo") == 1)

    # Something going wrong.
    pg.evaluate("wn.error = 'net'"); poll(); check("whatnot: says when it can't be reached", "Whatnot unreachable" in pg.text_content("#wnhead") and pg.is_visible("#wstop"))
    pg.evaluate("wn.error = 'scope'; wn.detail = 'read:orders'"); poll(); check("whatnot: names a permission that's missing", "Missing permission: read:orders" in pg.text_content("#wnhead"))
    pg.evaluate("wn.error = 'token'; wn.token = false"); poll(); check("whatnot: asks for a token when it's refused", "Token refused" in pg.text_content("#wnhead")); pg.click("#wtoken"); pg.wait_for_timeout(60); check("whatnot: which the extension takes", pg.evaluate("wn.asked.at(-1)[0]") == "token")
    pg.evaluate("wn.error = null; wn.token = true; window.dispatchEvent(new Event('focus'))"); pg.wait_for_selector("#wstop"); pg.wait_for_timeout(100); check("whatnot: and goes on once there's one", "Synced" in pg.text_content("#wnhead"))
    pg.click("#wstop"); pg.wait_for_selector("#wshow"); n = pg.evaluate("wn.asked.filter((x) => x[0] === 'sales').length"); poll(); check("whatnot: Stop sync stops it, and the orders go", pg.evaluate("wn.asked.filter((x) => x[0] === 'sales').length") == n and odd() == [])
    pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc"); check("whatnot: not on a finished break", not pg.is_visible("#rsync")); pg.close()

    # Two breaks in one show, and a phone. Up to v10 a break has one listing; test_listings has the rest.
    if not LISTS:
        pg = open_page(browser, base, data, keep=ctx); pg.set_viewport_size({"width": 320, "height": 800}); act(pg, "copy"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#wshow:not([disabled])")
        order(1, "Break 1 - Gotham FC", 50); order(2, "Break 2 - Gotham FC", 70); order(3, "Break 2 - Washington Spirit", 90, 1); pg.select_option("#wshow", "S1"); pg.wait_for_selector("#wlisting")
        check(f"whatnot: two listings, so nothing sells until one is chosen ({odd()})", set(state().values()) == {"open"} and len(odd()) == 3 and pg.locator("#wlisting option").all_text_contents() == ["Choose", "Break 1 · 1", "Break 2 · 2"])
        pg.select_option("#wlisting", label="Break 1 · 1"); check("whatnot: the chosen listing's orders sell", state()["Gotham FC"] == 50 and state()["Washington Spirit"] == "open" and len(odd()) == 2)
        pg.select_option("#wlisting", label="Break 2 · 2"); check(f"whatnot: another choice replaces them ({state()})", state()["Gotham FC"] == 70 and state()["Washington Spirit"] == 90 and odd() == ["Break 1 - Gotham FC"])
        pg.click("#wnlist .rrow"); check("whatnot: fits a phone", pg.evaluate("document.documentElement.scrollWidth <= innerWidth") and all(h >= 44 for h in pg.locator("#rsync :is(select, button)").evaluate_all("(x) => x.map((y) => Math.round(y.getBoundingClientRect().height))")))
    ctx.close()
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); check("whatnot: without the extension, nothing of it shows", not pg.is_visible("#rsync")); pg.context.close()


def test_listings(browser, base):
    """A break with several of a show's Whatnot listings."""
    data = stand_ins(); ctx = browser.new_context(viewport={"width": 320, "height": 900}); ctx.add_init_script(STAND_IN); pg = open_page(browser, base, data, keep=ctx)
    order = lambda n, title, price, at: pg.evaluate("([n, t, p, a]) => { wn.orders.push({ id: 'o' + n, at: 1.7e12 + a * 60000, items: [{ id: 'i' + n, title: t, price: p }] }); }", [n, title, price, at])
    poll = lambda p=pg: [p.evaluate("Whatnot.poll()"), p.wait_for_timeout(60)]
    run = lambda p=pg: json.loads(p.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][-1]
    sold = lambda p=pg: {s["name"]: s["price"] for s in run(p)["spots"] if s["state"] == "sold"}
    odd = lambda p=pg: p.locator("#wnlist .rrow b:first-child").all_text_contents()
    boxes = lambda: pg.locator(".wlists label").evaluate_all("(x) => x.map((l) => [l.textContent, l.querySelector('input').checked])")
    tick = lambda name, p=pg: p.click(f".wlists label:has-text('{name}')")
    def start(show="S1"): pg.evaluate("wn.orders = []"); new_break(pg, "Listings", ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#wshow:not([disabled])"); return lambda: [pg.select_option("#wshow", show), pg.wait_for_selector("#wstop"), pg.wait_for_timeout(100)]

    # The same spot in two listings. What arrives first isn't the earliest.
    go = start(); order(1, "Break 1 - Gotham FC", 50, 9); order(2, "Break 2 - Gotham FC", 70, 4); order(3, "Break 2 - Washington Spirit", 90, 5); order(4, "Break 1 - Houston Dash", 40, 6); order(5, "Houston Dash", 45, 7); go()
    check(f"listings: several, so nothing sells until one is ticked ({boxes()})", boxes() == [["Break 1 · 2", False], ["Break 2 · 2", False], ["Untitled · 1", False]] and sold() == {} and len(odd()) == 5)
    check("listings: a labelled group of checkboxes", pg.get_by_role("group", name="Listings", exact=True).get_by_role("checkbox", name="Break 1 · 2", exact=True).count() == 1)
    pg.focus("#wlist0"); pg.keyboard.press("Space"); check(f"listings: ticked from the keyboard, its orders sell ({sold()})", sold() == {"Gotham FC": 50, "Houston Dash": 40} and pg.evaluate("document.activeElement.id") == "wlist0")
    pg.keyboard.press("Tab"); pg.keyboard.press("Space"); check(f"listings: another joins it, and a spot already sold stays sold ({sold()}, {odd()})", sold() == {"Gotham FC": 50, "Houston Dash": 40, "Washington Spirit": 90} and sorted(odd()) == ["Break 2 - Gotham FC", "Houston Dash"] and pg.evaluate("document.activeElement.id") == "wlist1")
    tick("Break 1"); check(f"listings: cleared, its sales are undone, and the other's order gets the spot ({sold()})", sold() == {"Gotham FC": 70, "Washington Spirit": 90} and boxes()[0][1] is False)
    tick("Untitled"); check("listings: an order that's only the spot's name has a listing too", sold()["Houston Dash"] == 45 and run()["sync"]["listings"] == ["Break 2", ""]); pg.reload(); pg.wait_for_selector(".wlists")
    check("listings: kept through a reload", [c for _, c in boxes()] == [False, True, True] and sold() == {"Gotham FC": 70, "Washington Spirit": 90, "Houston Dash": 45})
    tick("Break 2"); tick("Untitled"); check("listings: with none ticked, nothing is sold and every order waits", sold() == {} and run()["sync"]["listing"] is None and all(x.get("wait") for x in run()["sync"]["items"]))

    # By hand, and orders that come in while two are ticked.
    tick("Break 1"); tick("Break 2"); pg.click("#rsold .rrow:has-text('Washington Spirit')"); pg.click("#rback"); pg.click("#wnlist .rrow:has-text('Washington Spirit')"); pg.click("#wsold")
    tick("Break 2"); check(f"listings: a spot given by hand stays when its listing is cleared ({sold()})", sold() == {"Gotham FC": 50, "Houston Dash": 40, "Washington Spirit": 90}); tick("Break 2")
    spare = [s["name"] for s in run()["spots"] if s["state"] == "open"][:2]; pg.evaluate("wn.orders = []"); order(11, f"Break 1 - {spare[0]}", 31, 30); order(12, f"Break 2 - {spare[0]}", 32, 20); poll()
    check(f"listings: of two that arrive together, the earliest order gets the spot ({sold()})", sold()[spare[0]] == 32 and f"Break 1 - {spare[0]}" in odd())
    pg.evaluate("wn.orders = []"); order(13, f"Break 1 - {spare[0]}", 33, 10); poll(); check("listings: an earlier one that arrives later goes to Orders", sold()[spare[0]] == 32 and odd().count(f"Break 1 - {spare[0]}") == 2)
    pg.click(f"#rsold .rrow:has-text('{spare[0]}')"); pg.click("#rback"); poll(); tick("Break 1"); check("listings: a sale undone by hand stays undone when a listing is cleared", spare[0] not in sold()); tick("Break 1")

    # Long names, on a phone.
    long = "NWSL Prizm Black " + "Hobby" * 14; pg.evaluate("wn.orders = []"); order(14, f"{long} - {spare[1]}", 20, 40); poll()
    check("listings: long names fit a phone", pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.wlists label')].every((l) => l.scrollWidth <= l.clientWidth && l.getBoundingClientRect().height >= 44)") and len(boxes()) == 4)

    # Synced from the Active list, by the same rule.
    pg.evaluate("wn.orders = []"); order(15, f"Break 2 - {spare[1]}", 22, 60); order(16, f"Break 1 - {spare[1]}", 21, 50); n = len(odd()); pg.click("#row-breaks") if pg.is_visible("#row-breaks") else act(pg, "active"); pg.wait_for_selector(ENTRY)
    at = pg.locator(ENTRY, has_text="Listings"); at.locator("[data-sync]").click(); pg.wait_for_function("() => !document.querySelector('#blists [aria-disabled]')"); pg.wait_for_timeout(60)
    check(f"listings: Sync in the list sells to the earliest, and counts the other ({at.text_content()})", sold()[spare[1]] == 21 and f"{n + 1}\u00a0orders" in at.text_content())

    # Saved before a break could have several, and opened by v10 after.
    at.locator(NAME).click(); pg.wait_for_selector(".wlists"); kept = sold(); raw = pg.evaluate("localStorage.getItem('cl:runs')")
    def save(p, listing):
        p.evaluate("""([raw, listing]) => { const x = JSON.parse(raw); if (listing !== false) for (const s of Object.values(x.sets)) for (const r of s.list) if (r.sync) { delete r.sync.listings; r.sync.listing = listing; for (const i of r.sync.items) delete i.late; }
            localStorage.setItem('cl:runs', JSON.stringify(x)); }""", [raw, listing]); p.reload(); p.wait_for_selector("#wstop"); p.wait_for_timeout(100)
        # An order that names no spot, so that it's saved again.
        p.evaluate("wn.orders = [{ id: 'o' + Math.random(), at: 1.8e12, items: [{ id: 'i' + Math.random(), title: 'Slab', price: 5 }] }]"); poll(p)
    for listing, on in (("Break 2", ["Break 2"]), ("", ["Untitled"]), (None, [])):
        save(pg, listing); check(f"listings: a break saved with one listing opens with it ({listing!r})", [n.split(" · ")[0] for n, c in boxes() if c] == on and sold() == kept)
    save(pg, False); first = run()["sync"]["listings"]
    old = open_page(browser, base, data, keep=ctx, at="break/v10"); save(old, False)
    check(f"listings: v10 opens it with every sale, and the first listing ({first})", len(first) == 2 and sold(old) == kept and old.locator("#wlisting option:checked").text_content().startswith(first[0]))
    raw = old.evaluate("localStorage.getItem('cl:runs')"); back = json.loads(raw)["sets"]["mix"]["list"][-1]["sync"]; save(pg, False)
    check("listings: saved by v10 and opened again, every sale is there", "listings" not in back and len(back["items"]) == len(run()["sync"]["items"]) - 1 and sold() == kept and run()["sync"]["listings"] == first[:1]); ctx.close()


def test_ignored(browser, base):
    """Whatnot orders that are ignored: listed with the removed spots, and brought back to Orders (#241)."""
    data = stand_ins(); ctx = browser.new_context(viewport={"width": 1280, "height": 900}); ctx.add_init_script(STAND_IN); pg = open_page(browser, base, data, keep=ctx)
    def arrive(*orders): pg.evaluate("(l) => { wn.orders = l.map(([n, t, p]) => ({ id: 'o' + n, at: 1.7e12 + n * 60000, items: [{ id: 'i' + n, title: t, price: p }] })); }", [list(o) for o in orders]); pg.evaluate("Whatnot.poll()"); pg.wait_for_timeout(60)
    run = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][-1]
    item = lambda n: {k: v for k, v in next(x for x in run()["sync"]["items"] if x["id"] == f"i{n}").items() if k in ("off", "wait", "late", "hand")}
    sold = lambda: {s["name"]: s["price"] for s in run()["spots"] if s["state"] == "sold"}
    odd = lambda: pg.locator("#wnlist .rrow b:first-child").all_text_contents(); rows = lambda: pg.locator("#rsold .wign li span b").all_text_contents()
    line = lambda: pg.text_content("#rmore").strip() if pg.locator("#rmore").count() else ""
    focus = lambda: pg.evaluate("(({ dataset, id, ariaLabel, textContent }) => dataset.wrow ? textContent : ariaLabel || id)(document.activeElement)")
    tick = lambda name: pg.click(f".wlists label:has-text('{name}')")
    def ignore(title): pg.click(f"#wnlist .rrow:has-text('{title}')"); pg.click("#woff")
    def opened(): pg.locator("#rmore[aria-expanded=true]").count() or pg.click("#rmore")
    def back(title): opened(); pg.click(f"#rsold .wign li:has-text('{title}') button")
    def stored(change): pg.evaluate("(f) => { const x = JSON.parse(localStorage.getItem('cl:runs')); new Function('r', f)(x.sets.mix.list.at(-1)); localStorage.setItem('cl:runs', JSON.stringify(x)); }", change); pg.reload(); pg.wait_for_selector("#wstop"); pg.wait_for_timeout(100)
    new_break(pg, "Mixed", ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#wshow:not([disabled])"); pg.select_option("#wshow", "S1"); pg.wait_for_selector("#wstop")

    # Ignored, and where it's listed.
    arrive((1, "Slab", 80), (2, "Rodman auto", 12.5), (3, "Break 1 - Gotham FC", 50), (4, "Break 2 - Washington Spirit", 90)); every = ["Break 2 - Washington Spirit", "Break 1 - Gotham FC", "Rodman auto", "Slab"]
    check("ignored: nothing is, at first", odd() == every and line() == ""); pg.click("#wnlist .rrow:has-text('Rodman')"); check("ignored: an opened order has Ignore in place of Remove", pg.text_content("#woff") == "Ignore"); pg.click("#woff")
    check(f"ignored: it leaves Orders, and the next has the focus ({focus()})", odd() == every[:2] + ["Slab"] and pg.text_content("#wnlist h2") == "Orders 3" and "Slab" in focus() and pg.text_content("#toast") == "IgnoredUndo")
    check(f"ignored: the line is there with no removed spot ({line()})", line() == "1 ignored"); pg.click(".tundo"); check(f"ignored: Undo brings it back, with the focus ({focus()})", odd() == every and line() == "" and "Rodman" in focus())
    ignore("Rodman"); ignore("Slab"); pg.locator('[data-rpick="0"]').check(); pg.click("#rrem"); check(f"ignored: counted apart from the spots ({line()})", line() == "1 removed · 2 ignored")
    opened(); check("ignored: after Unsold, under a heading, with title and price", pg.locator("#rsold h3").all_text_contents() == ["Unsold", "Ignored"] and pg.locator(".wign li span").all_inner_texts() == ["Rodman auto\n$12.50", "Slab\n$80"])
    pg.fill("#q", "zzz"); pg.wait_for_timeout(250); check("ignored: search leaves them there", rows() == ["Rodman auto", "Slab"] and line() == "1 removed · 2 ignored"); pg.fill("#q", ""); pg.wait_for_timeout(250)
    pg.click("#stream"); check("ignored: streamer mode leaves them out", pg.locator("#rmore, .wign").count() == 0); pg.click("#stream")
    stored(""); pg.evaluate("wn.orders = [{ id: 'again', at: 1.7e12, items: [{ id: 'i1', title: 'Slab', price: 80 }, { id: 'i2', title: 'Rodman auto', price: 12.5 }, { id: 'i5', title: 'Topps', price: 5 }] }]; Whatnot.poll()"); pg.wait_for_timeout(60); opened()
    check(f"ignored: read again from Whatnot, and after a reload, they stay so ({rows()})", rows() == ["Rodman auto", "Slab"] and "Slab" not in odd() and "Topps" in odd())
    pg.get_by_role("button", name="Return Rodman auto", exact=True).press("Enter"); check(f"ignored: Return, from the keyboard, goes on to the next ({focus()})", "Rodman auto" in odd() and rows() == ["Slab"] and focus() == "Return Slab" and pg.text_content("#toast") == "Returned to Orders")
    pg.keyboard.press("Enter"); check(f"ignored: after the last, to the line that opens the section ({focus()})", rows() == [] and focus() == "rmore" and line() == "1 removed")
    pg.click("#rsold .rrow:has-text('$')"); pg.click("#rback"); ignore("Slab"); back("Slab"); check(f"ignored: and with no line, to the order ({focus()})", line() == "" and "Slab" in focus())

    # What Return does to an order that names a spot. Neither listing is ticked.
    ignore("Gotham"); check("ignored: what waited no longer does", item(3) == {"off": True, "late": True}); back("Gotham")
    check("ignored: back, it waits for its listing as it did", item(3) == {"wait": True} and sold() == {}); tick("Break 1"); check("ignored: which sells it", sold() == {"Gotham FC": 50}); tick("Break 1")
    ignore("Gotham"); tick("Break 1"); check("ignored: its listing ticked, it stays ignored", sold() == {} and item(3) == {"off": True, "late": True} and line() == "1 ignored")
    tick("Break 1"); tick("Break 1"); check("ignored: and cleared, and ticked again", sold() == {} and line() == "1 ignored")
    back("Gotham"); arrive((6, "Hobby case", 9)); tick("Break 2"); check(f"ignored: back while its listing is ticked, it sells nothing by itself ({sold()})", sold() == {"Washington Spirit": 90} and "Break 1 - Gotham FC" in odd())
    pg.click("#wnlist .rrow:has-text('Gotham')"); check("ignored: opened, it has the spot it names", pg.locator("#wspots label:has(:checked)").all_text_contents() == ["Gotham FC"]); pg.click("#wsold"); check("ignored: which it's given by hand", sold()["Gotham FC"] == 50 and item(3) == {"hand": True})
    pg.click("#rsold .rrow:has-text('Gotham')"); pg.click("#rback"); tick("Break 1"); ignore("Gotham"); back("Gotham"); tick("Break 1"); check("ignored: one whose sale was undone by hand stays undone when its listing is ticked", "Gotham FC" not in sold() and item(3) == {})
    # Undo, once its listing was ticked meanwhile.
    arrive((7, "Break 3 - Houston Dash", 30)); ignore("Houston"); tick("Break 3"); pg.click(".tundo"); arrive((8, "Box", 1)); check("ignored: Undo sells nothing either, with its listing ticked since", "Houston Dash" not in sold() and "Break 3 - Houston Dash" in odd())
    tick("Break 3"); tick("Break 3"); check("ignored: cleared and ticked again, it does sell", sold()["Houston Dash"] == 30)
    # One that came late for its spot, which is for sale again by the time it's back.
    arrive((9, "Break 2 - Houston Dash", 31)); ignore("Break 2 - Houston"); tick("Break 3"); check("ignored: a spot that's for sale again isn't sold to it", "Houston Dash" not in sold()); back("Break 2 - Houston"); arrive((10, "Pack", 2))
    check("ignored: nor once it's back", "Houston Dash" not in sold() and "Break 2 - Houston Dash" in odd())

    # Saved before this, when they were removed. And v10, which shares live's breaks, opens what this saves.
    stored("const x = r.sync.items.find((y) => y.id === 'i10'); x.off = true;"); opened(); check(f"ignored: orders removed before this are listed ({rows()})", rows() == ["Pack"])
    kept, n = sold(), len(odd()); old = open_page(browser, base, data, keep=ctx, at="break/v10"); old.evaluate("(x) => localStorage.setItem('cl:runs', x)", pg.evaluate("localStorage.getItem('cl:runs')")); old.reload(); old.wait_for_selector("#wnlist .rrow")
    check("ignored: v10 opens it, without them", kept == {s["name"]: s["price"] for s in json.loads(old.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][-1]["spots"] if s["state"] == "sold"} and old.locator("#wnlist .rrow").count() == n); old.close()

    # Long titles, and rows that fit.
    arrive((20, "NWSL Prizm Black " + "Hobby" * 14, 1234.5), (21, "NWSL Mixer PYT - a player or a team to be named", 20)); ignore("NWSL Prizm"); ignore("NWSL Mixer")
    for w in (1280, 900, 390, 320):
        pg.set_viewport_size({"width": w, "height": 900}); opened(); pg.wait_for_timeout(200); look = pg.evaluate("""() => ({ page: document.documentElement.scrollWidth <= innerWidth, rows: [...document.querySelectorAll('.wign li')].every((l) => l.scrollWidth <= l.clientWidth && [...l.children].every((c) => c.scrollWidth <= c.clientWidth + 1 && c.getBoundingClientRect().right <= l.getBoundingClientRect().right)), tall: Math.min(...[...document.querySelectorAll('.wign button, #rmore')].map((b) => b.getBoundingClientRect().height)) })""")
        check(f"ignored: rows fit at {w}px ({look})", look["page"] and look["rows"] and look["tall"] >= (44 if w < 900 else 38))
    pg.set_viewport_size({"width": 1280, "height": 900})

    # When they show: as Orders does.
    pg.click("#row-breaks"); pg.wait_for_selector(ENTRY); at = pg.locator(ENTRY, has_text="Mixed"); check(f"ignored: left out of the Active list's count ({at.text_content()})", f"{n}\u00a0orders" in at.text_content()); at.locator(NAME).click(); pg.wait_for_selector("#rmore")
    pg.click("#wstop"); pg.wait_for_selector("#wshow:not([disabled])"); check("ignored: with the sync stopped, they go with Orders", line() == "" and odd() == [])
    pg.select_option("#wshow", "S1"); pg.wait_for_selector("#wstop"); check(f"ignored: the same show brings them back ({line()})", line() == "3 ignored")
    bare = browser.new_context(viewport={"width": 1280, "height": 900}); alone = open_page(browser, base, data, keep=bare); alone.evaluate("(x) => localStorage.setItem('cl:runs', x)", pg.evaluate("localStorage.getItem('cl:runs')")); alone.reload(); INDEX and alone.locator(OPENS).first.click(); alone.wait_for_selector("#rfinish"); alone.wait_for_timeout(200)
    check("ignored: without the extension, nothing of them shows", alone.locator("#rsold h2").count() == 1 and alone.locator("#rmore").count() == 0); bare.close()
    pg.click("#wstop"); pg.wait_for_selector("#wshow:not([disabled])"); pg.select_option("#wshow", "S2"); pg.wait_for_selector("#wstop"); pg.wait_for_timeout(100); pg.evaluate("wn.orders = []"); check("ignored: another show drops them, as it does Orders", line() == "" and not any(x.get("off") for x in run()["sync"]["items"]))
    arrive((30, "Mystery", 3)); ignore("Mystery"); pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc"); said = pg.inner_text("main"); pg.click("#bmenu"); pg.click('.breakmenu [data-key="active"]' if INDEX else '.breakmenu [data-key="finished"]'); pg.wait_for_selector(ENTRY)
    check("ignored: neither the record nor the Finished list mentions them", "Mystery" not in said and "ignored" not in said.lower() and "order" not in pg.inner_text("#blists")); ctx.close()


def test_index_sync(browser, base):
    """Active: each run's sales on a bar, and its Whatnot show synced by hand, one run or all of them."""
    data = stand_ins(); ctx = browser.new_context(viewport={"width": 1280, "height": 900}); ctx.add_init_script(STAND_IN); pg = open_page(browser, base, data, keep=ctx)
    # Everything the extension is asked, with a break's show: S1 for One, S2 for Two.
    pg.evaluate("wn.orders = []"); asked = lambda p=pg: p.evaluate("wn.asked.filter((x) => x[0] === 'sales').map((x) => x[1].show)")
    order = lambda n, title, price: pg.evaluate("([n, t, p]) => { wn.orders.push({ id: 'o' + n, at: 1.7e12 + n * 60000, items: [{ id: 'i' + n, title: t, price: p }] }); }", [n, title, price])
    runs = lambda: {r["name"]: r for r in json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"]}
    row = lambda name, p=pg: p.locator(ENTRY, has_text=name); settled = lambda p=pg: p.wait_for_function("() => !document.querySelector('#blists [aria-disabled]')")
    def index(p=pg): p.click("#row-breaks"); p.wait_for_selector(ENTRY)
    new_break(pg, "Setup", ("Prizm Black Hobby", 6, 150)); index()
    if INDEX: check("index: with no show to sync, there's nothing of Whatnot", pg.locator("#blsync, .bsync").count() == 0 and "Whatnot" not in pg.text_content("#blists"))
    else:
        check("index: with no show to sync, there's no column for it", pg.locator("#blsync").count() == 0 and "Whatnot" not in pg.text_content("#blists")); cell = row("Setup").locator("td").nth(1); pg.wait_for_function("document.querySelector('#blists').textContent.includes(' spots')"); check(f"index: a break being set up is Created, with an empty bar ({cell.text_content()})", cell.text_content() == "Created · 6 spots" and pg.get_attribute(".bprog", "aria-label") == "Collected $0, Break even $900" and pg.locator(".bmark").count() == 1 and pg.locator(".bprog .got").evaluate("(x) => x.getBoundingClientRect().width") == 0)
        pg.click("#bnew"); pg.fill("#bnamein", "Profit"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); index(); look = lambda: row("Profit").locator(".bprog").evaluate("(x) => [x.getAttribute('aria-label'), ...[...x.children].map((c) => c.getAttribute('style'))]"); before = look()
        row("Profit").locator(NAME).click(); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); index(); check(f"index: its lines stay where they are once it starts ({before}, {look()})", len(before) == 4 and look() == before and MONEY("$0") in row("Profit").text_content())
        row("Profit").locator(NAME).click(); act(pg, "delete"); pg.click("#rdelyes"); act(pg, "delete"); pg.locator("#breakbar .bbtn.dark", has_text="Delete").click(); new_break(pg, "Empty"); index(); check("index: with no price there's a bar and no lines", row("Empty").locator(".bprog").count() == 1 and row("Empty").locator(".bmark").count() == 0)
    for name, show in (("One", "S1"), ("Two", "S2")):
        new_break(pg, name, ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#wshow:not([disabled])"); pg.select_option("#wshow", show); pg.wait_for_function("document.querySelector('#wnhead').textContent.includes('Synced')")
    new_break(pg, "By hand", ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); sell(pg, 0, 300)
    index(); bar = lambda name, p=pg: p.evaluate("(r) => { const b = r.querySelector('.bprog').getBoundingClientRect(), g = r.querySelector('.got').getBoundingClientRect(); return [Math.round(100 * g.width / b.width), r.querySelector('.bprog').getAttribute('aria-label')]; }", row(name, p).element_handle())
    check(f"index: a run's sales are on its bar, against its target ({bar('By hand')})", bar("By hand") == [round(100 * 300 / (900 / 0.94)), "Collected $300, Break even $900"] and MONEY("$300") in row("By hand").text_content() and ("5 for sale1 sold" if INDEX else "1 of 6 sold") in row("By hand").text_content())
    check("index: only runs with a show have Sync", [pg.locator(ENTRY, has_text=n).locator("[data-sync]").count() for n in ("One", "Two", "By hand", "Setup")] == [1, 1, 0, 0])

    # Nothing is asked by itself.
    order(1, "Mixer - Gotham FC", 210); n = len(asked()); was = pg.evaluate("wn.asked.length")
    pg.evaluate("Whatnot.poll(); document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(200)
    check("index: sales aren't asked for by themselves", len(asked()) == n and pg.evaluate("wn.asked.slice(%d).every((x) => x[0] === 'hello')" % was))
    row("One").locator("[data-sync]").click(); settled(); pg.wait_for_timeout(50)
    gotham = lambda name: next(s for s in runs()[name]["spots"] if s["name"] == "Gotham FC")
    check(f"index: Sync asks for that run's show alone, and sells ({asked()[n:]})", asked()[n:] == ["S1"] and gotham("One")["price"] == 210 and gotham("Two")["state"] == "open" and MONEY("$210") in row("One").text_content() and bar("One")[1].startswith("Collected $210"))
    check(f"index: it says when, and stays where it is ({row('One').locator('.bsync').text_content()})", re.search(r"Synced \d+:\d\d [AP]M", row("One").text_content()) is not None and pg.evaluate("document.activeElement.dataset.sync") == runs()["One"]["id"] and pg.is_visible("#blists") and "Gotham FC · $210" in pg.text_content("#toast"))
    order(2, "Slab", 40); n = len(asked()); pg.click("#blsync"); settled(); pg.wait_for_timeout(50)
    check(f"index: Sync all asks for each once ({asked()[n:]})", sorted(asked()[n:]) == ["S1", "S2"] and gotham("Two")["price"] == 210 and pg.evaluate("document.activeElement.id") == "blsync")
    check("index: orders that match no spot are counted", all("1\u00a0order" in row(x).text_content() for x in ("One", "Two")))

    # In step with the break, in this tab and another.
    pg.evaluate("wn.orders = []"); order(3, "Mixer - Houston Dash", 90); n = len(asked()); row("One").locator(NAME).click(); pg.wait_for_function("document.querySelector('#rsold').textContent.includes('Houston Dash')")
    check("index: the break opened syncs by itself, at once", asked()[n:] == ["S1"] and "$300" in pg.text_content(".rbig"))
    other = open_page(browser, base, data, keep=ctx); index(other); other.wait_for_timeout(100); was = asked(other); check("index: the same sales in another tab", MONEY("$300") in row("One", other).text_content() and "Synced" in row("One", other).text_content())
    i = next(k for k, s in enumerate(runs()["One"]["spots"]) if s["name"] == "Washington Spirit"); sell(pg, i, 100); other.wait_for_function("(x) => document.querySelector('#blists').textContent.includes(x)", arg=MONEY("$400")); check("index: a sale made there shows here", asked(other) == was); other.close()

    # A break that isn't open in either window is synced from one, while the other sells.
    beside = open_page(browser, base, data, keep=ctx); open_break(beside, "By hand"); beside.wait_for_selector("#rfinish"); beside.locator('[data-rpick="1"]').check(); price(beside, 77)
    index(); pg.evaluate("wn.orders = []"); order(4, "Mixer - Houston Dash", 95); row("Two").locator("[data-sync]").click(); settled(); beside.wait_for_timeout(200)
    dash = lambda name: next(s for s in runs()[name]["spots"] if s["name"] == "Houston Dash"); check("index: a sale synced for a break that isn't open is saved, and stays off the others", dash("Two")["price"] == 95 and dash("One")["price"] == 90 and dash("By hand")["state"] == "open")
    check("index: what's typed in another window stays", beside.input_value("#rprice") == "77" and beside.is_checked('[data-rpick="1"]')); beside.click(SELL); beside.wait_for_timeout(200)
    check("index: and selling it there keeps what was synced", dash("Two")["price"] == 95 and sum(s["state"] == "sold" for s in runs()["By hand"]["spots"]) == 2); beside.close()

    # Something going wrong.
    index(); pg.evaluate("wn.error = 'net'"); row("One").locator("[data-sync]").click(); settled(); check("index: what went wrong is on its row", "Whatnot unreachable" in row("One").text_content() and "unreachable" not in row("Two").text_content())
    pg.evaluate("wn.error = 'token'; wn.token = false"); n = len(asked()); pg.click("#blsync"); pg.wait_for_selector("#bltoken"); check("index: without a token, it stops and asks for one", len(asked()) == n + 1 and pg.locator("[data-sync]").count() == 0 and "Token refused" in pg.text_content(".bltools")); pg.click("#bltoken"); pg.wait_for_timeout(50); check("index: which the extension takes", pg.evaluate("wn.asked.at(-1)[0]") == "token")
    pg.evaluate("wn.error = null; wn.token = true; window.dispatchEvent(new Event('focus'))"); pg.wait_for_selector("#blsync"); pg.click("#blsync"); settled(); pg.wait_for_timeout(50); check("index: and goes on once there's one", "unreachable" not in pg.text_content("#blists"))
    pg.reload(); pg.wait_for_timeout(200); pg.click("#row-breaks") if not pg.is_visible("#blists") else None; pg.wait_for_selector("#blsync"); check("index: when each was synced is kept", "Synced" in row("Two").text_content())
    for w in (1000, 760, 601, 390, 320):
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(50); high = pg.locator("#blists button").evaluate_all("(x) => x.map((b) => Math.round(b.getBoundingClientRect().height))")
        check(f"index: fits at {w}px ({high})", pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#blists :is(tbody :is(td, th), button)')].every((x) => x.getBoundingClientRect().right <= innerWidth)") and (w > 600 or min(high) >= 44))
        if os.environ.get("SHOTS"): pg.screenshot(path=f"{os.environ['SHOTS']}/index-{w}.png", full_page=True)
    if os.environ.get("SHOTS"): pg.set_viewport_size({"width": 1280, "height": 800}); pg.wait_for_timeout(3500); pg.screenshot(path=f"{os.environ['SHOTS']}/index-1280.png")
    ctx.close()
    pg = open_page(browser, base, data); new_break(pg, "One", ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); index(pg); check("index: without the extension, the bar but no Sync", pg.locator(".bprog").count() == 1 and pg.locator("#blsync, [data-sync]").count() == 0); pg.context.close()


def test_index(browser, base):
    """The index (#234, #235): Break opens on it, a reload stays on a break, every break is in its part, and a box starts a new one."""
    if not INDEX: return
    data = stand_ins(); focus = lambda p: p.evaluate("() => document.activeElement.id")
    # With no breaks: every set's boxes.
    pg = open_page(browser, base, data, index=True); boxes = lambda: pg.evaluate("() => [...document.querySelectorAll('.biset')].map((s) => [s.querySelector('h3').textContent, ...[...s.querySelectorAll('button')].map((b) => b.textContent)])")
    check(f"index, no breaks: Breaks, and every set's boxes with their prices ({boxes()})", NAMED(pg) == "Breaks" and boxes() == [["Prizm Black", "Hobby$—"], ["Crown Royale (incomplete)", "Hobby Box$110"]] and pg.is_visible("#bimport") and pg.locator("#blists section").count() == 1)
    pg.click('[data-box]:has-text("Hobby Box")'); line = pg.locator("#breakbar .bline[data-prod]"); check("index: a box opens a new break with one of it", pg.is_visible("#beditor") and line.count() == 1 and "Crown Royale Hobby Box" in line.text_content() and line.locator(".bqty").input_value() == "1" and pg.text_content(TOTAL) == "$110")
    pg.click("#ecancel"); pg.click("#ediscard"); check("index: deleting it goes back there, with nothing saved", pg.is_visible("#blists") and pg.locator(ENTRY).count() == 0)
    pg.click('[data-box]:has-text("Hobby Box")'); pg.fill("#bnamein", "Saved"); pg.click("#esave"); check("index: saving it shows the break", NAMED(pg) == "Saved" and pg.is_visible("#bstart"))
    # Opening and reloading.
    pg.reload(); pg.wait_for_selector("#bedit"); check("index: a reload stays on the break", NAMED(pg) == "Saved")
    new = open_page(browser, base, data, keep=pg.context, index=True); check("index: a new window opens on it", new.is_visible("#blists") and [x[0] for x in PART(new, "setup")] == ["Saved"]); new.close()
    pg.goto(pg.url); pg.wait_for_selector("#blists:visible"); check("index: so does opening the page again in the same one", NAMED(pg) == "Breaks"); pg.reload(); pg.wait_for_selector("#bnew"); check("index: and a reload stays on it", pg.is_visible("#blists"))
    pg.locator(ENTRY).first.click(); pg.click("#bedit"); pg.fill("#bnamein", "Half done"); pg.goto(pg.url); pg.wait_for_selector("#beditor"); check("index: an edit that was left open comes first", pg.input_value("#bnamein") == "Half done"); pg.context.close()

    # Selling and finished, with money worked out by hand: 10% fees, costs of 90, so break even is 100, and a target of 150 or, without a profit, 100.
    def run(i, name, sold, fin=None, goal=0, pend=0):
        spots = [{"name": f"S{k}", "color": "#336699", "base": 15 if goal else 10, "players": [], "state": "open"} for k in range(10)]
        for k, x in enumerate(sold): spots[k].update(state="sold", price=x, at=k, **({"pending": True} if k < pend else {}))
        return {"id": f"r{i}", "breakId": f"b{i}", "name": name, "type": "team", "set": "Prizm Black", "boxes": "1 × Prizm Black Hobby", "started": 1766000000000 + i, "finished": fin, "moves": [], "plan": {"boxes": 90, "other": 0, "goal": goal, "fee": 10}, "spots": spots}
    runs = [run(1, "Behind", [20, 30], goal=45, pend=1), run(2, "Past even", [110], goal=45), run(3, "Past target", [200], goal=45), run(4, "No goal", [40])] + [run(10 + k, f"Done {k}", [20] * 5, fin=1766100000000 + k) for k in range(6)] + [run(20, "Lost", [5] * 10, fin=1766000000000)]
    pg = open_page(browser, base, data, w=1280, index=True, storage={"cl:runs": {"sets": {"mix": {"current": "r1", "list": runs}}}}); card = lambda n: " ".join(pg.locator(".bicard", has_text=n).inner_text().split())
    gaps = {n: pg.locator(".bicard", has_text=n).locator(".bisales").inner_text().split("\n") for n in ("Behind", "Past even", "Past target", "No goal")}
    check(f"index: each card's sales, and how far from the next line ({gaps})", gaps["Behind"] == ["$50", "$50 to break even"] and gaps["Past even"] == ["$110", "$10 over break even"] and gaps["Past target"] == ["$200", "$50 over target"] and gaps["No goal"] == ["$40", "$60 to break even"])
    check(f"index: its spots and lines ({card('Behind')}; {card('No goal')})", "8 for sale 1 sold 1 pending · $20" in card("Behind") and "Target $150" in card("Behind") and "Break even $100" in card("No goal") and "Target" not in card("No goal"))
    rows = lambda: [[c.strip() for c in r.locator("td").all_text_contents()] for r in pg.locator("#blists tbody tr").all()]; total = lambda: [x.replace("profit", "") for x in pg.locator("#blists tfoot td").all_text_contents()]
    check(f"index: the last five finished, and a total of them all ({rows()}, {total()})", len(rows()) == 5 and [x.replace("profit", "") for x in rows()[0]] == ["$100", "$10", "$45"] and total() == ["$650", "$65", "$225"])
    pg.click("#biall"); check(f"index: All lists the rest, and the total stays ({focus(pg)})", len(rows()) == 7 and rows()[-1][2].startswith("−$45") and total() == ["$650", "$65", "$225"] and focus(pg) == "biall" and pg.get_attribute("#biall", "aria-expanded") == "true"); pg.click("#biall"); check("index: and puts them away", len(rows()) == 5)
    pg.click("#stream"); said = pg.inner_text("#blists"); check("index: streamer mode has names and how many are sold", "$" not in said and "2 of 10 sold" in said and "Done 5" in said and pg.locator(".bprog, [data-box], #bimport").count() == 0); pg.click("#stream")
    for w in (1280, 1000, 760, 390, 320):
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(60)
        check(f"index at {w}px: it fits", pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth && (innerWidth > 600 || [...document.querySelectorAll('#blists button')].every((b) => b.getBoundingClientRect().height >= 43.5))"))
    pg.context.close()
    # Boxes that can't be read.
    broken = {TWO}; pg = open_page(browser, base, data, broken=broken, index=True); pg.wait_for_selector("[data-retry]"); check("index: a set whose boxes fail is named, beside the others", len(boxes()) == 1 and "Loading failed: Crown Royale" in pg.inner_text("#blists")); broken.clear(); pg.click("[data-retry]"); pg.wait_for_function("document.querySelectorAll('.biset').length === 2"); check("index: Try again brings them", pg.locator("[data-retry]").count() == 0); pg.context.close()


def test_spot_count(browser, base):
    """Active: how many spots a break being set up has, the same as when it's opened and once it starts."""
    pg = open_page(browser, base, stand_ins(), w=1280); P, C = ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4)
    def make(name, boxes, how=lambda: None):
        pg.click("#bnew"); pg.fill("#bnamein", name)
        for b in boxes: add_box(pg, *b)
        pg.click('[data-btype="team"]'); how(); pg.click("#esave")
    def pick(*names):
        for n in names: pg.locator(f'#list [data-selspot="{n}"]').check()
    def custom(): pick("Angel City FC", "Portland Thorns FC"); pg.click("#eadd"); pg.fill("#ename", "West"); pg.click("#ecreate")
    def less(): pick("Houston Dash"); pg.click("#etake")
    make("Teams", [P]); make("Players", [P], lambda: pg.click('[data-btype="player"]')); make("Both sets", [P, C]); make("Custom", [P], custom); make("Fewer", [P], less); make("No boxes", [])
    if INDEX:
        pg.click("#row-breaks"); pg.wait_for_function("[...document.querySelectorAll('.birows li small')].filter((x) => / spots?$/.test(x.textContent)).length === 5"); got = {n: "Created · " + w.split(" · ")[-1] for n, w, _ in PART(pg, "setup")}
        check(f"spot count: none without boxes ({got})", got["No boxes"] == "Created · 0 boxes" and got["Custom"] == got["Fewer"] == "Created · 5 spots" and got["Teams"] == "Created · 6 spots")
    else:
        pg.click("#row-breaks"); pg.wait_for_function("[...document.querySelectorAll('#blists tbody tr')].filter((r) => / spots?$/.test(r.children[2].textContent)).length === 5"); got = {re.sub(r"(Team|Player) break.*", "", r[0]): r[2] for r in ROWS(pg)}
        check(f"spot count: without boxes, just Created ({got})", got["No boxes"] == "Created" and got["Custom"] == got["Fewer"] == "Created · 5 spots" and got["Teams"] == "Created · 6 spots")
    for name in ("Teams", "Players", "Both sets", "Custom", "Fewer"):
        pg.locator(ENTRY, has_text=name).last.locator(NAME).click(); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); n = pg.evaluate("(name) => JSON.parse(localStorage.getItem('cl:runs')).sets.mix.list.find((r) => r.name === name).spots.length", name)
        check(f"spot count: {name}, as many as it starts with ({n})", got[name] == f"Created · {n} spots"); pg.click("#row-breaks")
    pg.context.close()


def test_join(browser, base):
    """Bundle while a break sells: spots or players become one spot for sale, and Return takes it apart."""
    if not JOINS: return
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}); ctx.add_init_script(STAND_IN); pg = open_page(browser, base, stand_ins(), keep=ctx)
    pg.click("#bnew"); pg.fill("#bnamein", "Joined"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    run = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]; spots = lambda: run()["spots"]; first = spots(); total = sum(s["base"] for s in first)
    pick = lambda *idx: [pg.locator(f'[data-rpick="{i}"]').check() for i in idx]; cards = lambda: pg.locator("#list [data-rspot]").evaluate_all("l => l.map((x) => Number(x.dataset.rspot))"); toast = lambda: pg.text_content("#toast")
    shown = lambda: sum(s["base"] for s in spots() if s["state"] != "part"); short = lambda n: re.sub(r" (FC|SC|CF)$", "", n); idle = lambda: [{k: v for k, v in s.items() if k != "note"} for s in spots()]; start = idle()
    pick(0); check("join: not offered for one spot", pg.locator("#rbundle").count() == 0); pick(2); pg.click("#rbundle")
    check("join: it's named first, from its spots", pg.input_value("#rname") == f"{short(first[0]['name'])} + {short(first[2]['name'])}" and pg.evaluate("document.activeElement.id") == "rname" and pg.locator("#rsell").count() == 0 and spots() == first)
    pg.keyboard.press("Escape"); check("join: Escape leaves the name, and keeps what's selected", pg.locator("#rname").count() == 0 and pg.is_visible("#rsell") and pg.evaluate("document.activeElement.id") == "rbundle")
    if CANCELS:
        ticked = lambda: pg.locator("#list .ck:checked").evaluate_all("l => l.map((x) => x.dataset.rpick || x.dataset.rwho)"); was = ticked(); label = pg.input_value
        def cancels(what):
            """Cancel, by its name, twice: with a click, and with a double click, whose second half would land on Clear."""
            for press in ("click", "dblclick"):
                pg.click("#rbundle"); name = label("#rname"); pg.fill("#rname", "Typed"); shown_ = pg.locator("#rclear").count(); getattr(pg.get_by_role("button", name="Cancel", exact=True), press)()
                check(f"join: {what}, Cancel ({press}) goes back to the actions, with the same selected", not shown_ and pg.locator("#rname").count() == 0 and pg.is_visible("#rclear") and ticked() == was and pg.evaluate("document.activeElement.id") == "rbundle")
                pg.click("#rbundle"); check(f"join: {what}, what was typed isn't kept ({press})", label("#rname") == name); pg.keyboard.press("Escape")
        cancels("spots"); pg.click("#rsell"); pg.dblclick("#rsellno"); check("join: a double click on Sell's Cancel keeps them too", ticked() == was and pg.evaluate("document.activeElement.id") == "rsell")
    pg.click("#rbundle"); pg.fill("#rname", first[1]["name"]); pg.keyboard.press("Enter"); check(f"join: another spot's name is refused ({toast()})", "already in use" in toast() and spots() == first)
    pg.fill("#rname", ""); pg.click("#rcreate"); check("join: it needs a name", spots() == first and pg.is_visible("#rname"))
    pg.fill("#rname", "Pair"); pg.click("#rcreate"); s = spots(); j = len(first); want = first[0]["base"] + first[2]["base"]
    check(f"join: one spot for sale, with both targets and every player ({cards()})", cards() == [j] + [k for k in range(1, j) if k != 2] and s[j]["base"] == want and s[j]["state"] == "open" and sorted(s[j]["players"]) == sorted(first[0]["players"] + first[2]["players"]) and shown() == total)
    check("join: no other price moves", [x["base"] for x in s[:j]] == [x["base"] for x in first] and f"${round(want * 1.2)}" in pg.inner_text(f'[data-rspot="{j}"]').replace(",", "") and pg.text_content("#btotal").replace(",", "") == f"${total}")
    check("join: it's selected, ready for a price", pg.locator(f'[data-rpick="{j}"]').is_checked() and pg.evaluate("document.activeElement.id") == ("rsell" if ASKS else "rprice") and pg.text_content("#count") == f"{j - 1} spots")
    if BAR:
        rows = []
        for w in (601, 700, 760, 820, 900, 1000):
            pg.set_viewport_size({"width": w, "height": 900}); pg.evaluate("scrollTo(0, 0)"); pg.wait_for_timeout(60); rows.append(pg.evaluate("() => { const b = document.querySelector('#toolbar').getBoundingClientRect(), l = ['#q', '#rsel .ewhat', '#rsell', '#rjoin', '#rrem', '#rclear'].map((x) => document.querySelector(x).getBoundingClientRect()); return l.every((x, i) => x.left >= b.left && x.right <= b.right && x.bottom <= b.bottom && l.slice(i + 1).every((y) => x.right <= y.left + 1 || x.bottom <= y.top + 1 || y.right <= x.left + 1 || y.bottom <= x.top + 1)) && (innerWidth < 900 || b.height <= 61); }"))
        check(f"join: with Return, the actions fit from 601 to 1000px ({rows})", all(rows))
    for w in (390, 320, 1280):
        pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(60)
        if w < 601 or not BAR: check(f"join: Clear is above the actions at {w}px", pg.evaluate("() => document.querySelector('#rclear').getBoundingClientRect().bottom <= document.querySelector('#rsell').getBoundingClientRect().top + 1 && document.documentElement.scrollWidth <= innerWidth"))
    match = lambda t: pg.evaluate("(t) => Whatnot.match(Runs.active(), t)", t); check("join: a Whatnot order can name the bundle, and not what's in it", match("Mixer - Pair") == {"spot": j, "listing": "Mixer"} and match(f"Mixer - {first[0]['name']}") is None)
    check("join: Copy spots has the bundle", [x[0] for x in pg.evaluate("Runs.forSale()")] == ["Pair"] + [x["name"] for k, x in enumerate(first) if k not in (0, 2)])
    sale(pg, "300"); check("join: it sells as one spot", spots()[j]["price"] == 300 and pg.locator("#rsold .rrow").count() == 1 and pg.text_content("#rsold h2 small") == "1 spot" and f"${want - 300} under" in pg.text_content(".rbig"))
    pg.reload(); pg.wait_for_selector("#rfinish"); check("join: still one after a reload", spots()[j]["state"] == "sold" and spots()[0]["into"] == j and shown() == total)
    index = pg.locator("#row-breaks"); index.click(); pg.wait_for_selector(ENTRY); said = pg.text_content(ENTRY); check(f"join: the Active list counts it once ({said})", (f"{j - 2} for sale1 sold" if INDEX else f"1 of {j - 1} sold") in said and f"${total}" in said.replace(",", "")); pg.locator(OPENS).click(); pg.wait_for_selector("#rfinish")
    pg.click("#rsold .rrow"); pg.fill("#rnotein", "Sam"); pg.click("#rback"); check("join: a sale that's returned leaves the bundle for sale", cards()[0] == j and spots()[j]["state"] == "open")
    # A bundle in a bundle is one, and a player split from it has a spot of her own.
    pick(j, 1); pg.click("#rbundle"); pg.fill("#rname", "Three"); pg.click("#rcreate"); check("join: a bundle can go in another, which has its spots", len(spots()) == j + 1 and spots()[j]["name"] == "Three" and [x.get("into") for x in spots()] == [j] * 3 + [None] * (j - 2) and cards()[0] == j and shown() == total)
    her = first[0]["players"][0][0]; pg.click(f'[data-rspot="{j}"] .tmore'); pg.locator(f'[data-rwho="{j}:{[p[0] for p in spots()[j]["players"]].index(her)}"]').check(); pg.click("#rout"); check("join: a player can be split from a bundle, whose name stays", spots()[j + 1]["name"] == her and spots()[j + 1]["from"] == 0 and spots()[j]["name"] == "Three" and shown() == total)
    pg.click("#rclear"); pick(j); check("join: Return doesn't wait for her", pg.is_visible("#rjoin")); pg.click("#rclear"); pick(j + 1); pg.click("#rjoin"); check(f"join: she goes back to her team, in the bundle ({toast()})", toast() == "Returned to Three" and shown() == total)
    pick(j); pg.click("#rjoin"); check("join: Return sends every spot back as it started, with the note on the first", idle() == start and spots()[0]["note"] == "Sam" and cards() == list(range(j)) and all(x["name"] in toast() for x in first[:3]))
    # Players.
    i = next(k for k, x in enumerate(first) if len(x["players"]) > 2); names = [p[0] for p in first[i]["players"]]; who = lambda *ks: [pg.locator(f'[data-rwho="{i}:{k}"]').check() for k in ks]
    if not pg.locator(f'[data-rwho="{i}:0"]').count(): pg.click(f'[data-rspot="{i}"] .tmore')
    who(0); check("join players: not for one", pg.locator("#rbundle").count() == 0); who(1); check("join players: offered with Split for two", pg.is_visible("#rout") and pg.is_visible("#rbundle"))
    if CANCELS: was = ticked(); cancels("players")
    pg.click("#rbundle"); check("join players: named from their last names", pg.input_value("#rname") == " + ".join(n.split(" ")[-1] for n in names[:2])); pg.fill("#rname", "Two"); pg.keyboard.press("Enter"); s = spots(); two = s[-1]
    check("join players: one spot has them, and the rest is Others", two["name"] == "Two" and sorted(p[0] for p in two["players"]) == sorted(names[:2]) and (s[i]["name"].endswith("- Others") or [s[i]["name"]] == names[2:]) and two["base"] + s[i]["base"] == first[i]["base"] and shown() == total and cards()[cards().index(i) + 1] == len(s) - 1)
    pg.reload(); pg.wait_for_selector("#rfinish"); pick(len(s) - 1); pg.click("#rjoin"); back = spots(); check(f"join players: Return sends them home ({toast()})", len(back) == j and back[i]["name"] == first[i]["name"] and back[i]["base"] == first[i]["base"] and sorted(p[0] for p in back[i]["players"]) == sorted(names) and "whole" not in back[i])
    if not pg.locator(f'[data-rwho="{i}:0"]').count(): pg.click("#rclear") if pg.locator("#rclear").count() else None; pg.click(f'[data-rspot="{i}"] .tmore')
    who(*range(len(names))); check("join players: a whole spot is one already", pg.locator("#rbundle").count() == 0); pg.click("#rclear")
    for w in (1280, 1001, 920, 768, 390, 320):
        pg.set_viewport_size({"width": w, "height": 800}); pg.locator("#rnameno").count() and pg.click("#rnameno"); pg.locator("[data-rpick]:checked").count() and pg.click("#rclear"); pick(0, 1); pg.click("#rbundle"); pg.wait_for_timeout(60)
        check(f"join: the name fits at {w}px", pg.evaluate("() => { const b = document.querySelector('#toolbar').getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && document.querySelector('#rname').offsetWidth >= 110 && [...document.querySelectorAll('#rsel > *')].filter((x) => x.offsetParent).every((x) => { const r = x.getBoundingClientRect(); return r.left >= b.left && r.right <= b.right && r.bottom <= b.bottom; }); }"))
    pg.fill("#rname", "Duo"); pg.click("#rcreate"); sale(pg, "100"); pg.click("#rfinish"); pg.click("#rfinishyes"); doc = pg.text_content(".rdoc")
    check("join: the record has the bundle as one spot, with what's in it under its name", "Duo" in doc and not any(first[k]["name"] in [x.split("\n")[0].strip() for x in pg.locator(".rspots th").all_inner_texts()] for k in (0, 1)) and "$1,000" not in doc and "Sales 1 spot" in doc and f"Unsold {j - 2} spots" in doc); pg.context.close()


def test_holds(browser, base):
    """A bundle says what it holds, under its name: for sale, sold, pending, unsold and on the record (#267)."""
    if not HOLDS: return
    def spot(name, base, *players, rest=0, **x):
        each = [(base - rest) // len(players)] * len(players) if players else []; each = [t - k for k, t in enumerate(each)]; each[:1] = [base - rest - sum(each[1:])] if each else []
        return {"name": name, "color": "#336699", "base": base, "players": [list(x) for x in zip(players, each)], "state": "open", **x}
    def opened(spots, kind="team", w=1280):
        run = {"id": "r1", "breakId": "zz", "name": "Held", "type": kind, "set": "Prizm Black", "boxes": "", "started": 1766000000000, "finished": None, "moves": [], "plan": {"boxes": sum(s["base"] for s in spots) * 8 // 10, "other": 0, "goal": 50, "fee": 10}, "out": ["Chicago Stars FC"], "spots": spots}
        return open_page(browser, base, stand_ins(), w=w, storage={"cl:runs": {"sets": {"mix": {"current": "r1", "list": [run]}}}})
    spots = lambda: pg.evaluate("Runs.active().spots"); at = lambda name: next(i for i, s in reversed(list(enumerate(spots()))) if s["name"] == name)
    def said(name, where="#list [data-rspot]"):
        """The lines under a name, in the list or another place."""
        return pg.locator(where).evaluate_all("(l, n) => l.filter((x) => { const b = x.querySelector('h2, .pn, span > b') || x.querySelector('th'); return b && (b.querySelector('small') ? b.firstChild.textContent : b.textContent).trim() === n; }).flatMap((x) => [...x.querySelectorAll('.rholds')].map((y) => y.textContent))", name)
    def clear(): pg.locator("#rclear").count() and pg.click("#rclear")
    def make(name, *names):
        clear(); [pg.locator(f'[data-rpick="{at(n)}"]').check() for n in names]; pg.click("#rbundle"); pg.fill("#rname", name); pg.click("#rcreate"); clear()
    def tick(*picks):
        clear()
        for n, who in picks:
            i, more = at(n), pg.locator(f'#list [data-toggle="r{at(n)}"]:visible')
            if more.get_attribute("aria-expanded") == "false": more.click()
            pg.locator(f'[data-rwho="{i}:{[p[0] for p in spots()[i]["players"]].index(who)}"]').check()
    def split(n, who): tick((n, who)); pg.click("#rout"); clear()
    def give(n): clear(); pg.locator(f'[data-rpick="{at(n)}"]').check(); pg.click("#rjoin"); clear()
    close = lambda: [pg.locator("#list [aria-expanded=true]").first.click() for _ in range(pg.locator("#list [aria-expanded=true]").count())]
    teams = lambda: [spot("Gotham FC", 200, "Ann A", "Bea B", "Cat C"), spot("Washington Spirit", 180, "Dee D", "Eve E", "Fay F"), spot("Kansas City Current", 160, "Gia G", "Hal H", rest=40), spot("Seattle Reign FC", 140, "Ida I"), spot("Angel City FC", 120, "Joy J", "Kim K"),
                     spot("Racing Louisville FC", 100, "Liv L", "Mia M"), spot("Houston Dash", 80, "Nia N", "Oda O"), spot("Utah Royals", 60, "Pia P", "Quinn Q"),
                     spot("Veterans", 90, "Rae R", "Sue S", custom=True), spot("Portland Thorns FC - Others", 40, "Tia T", "Una U", custom=True), spot("Viv V", 30, "Viv V", custom=True), spot("Star", 20, "Wen W", custom=True)]
    pg = opened(teams()); before = spots()
    check(f"holds: a spot made in the editor has its players, and a team, a player and Others have nothing ({pg.locator('#list .rholds').all_text_contents()})", pg.locator("#list .rholds").count() == 2 and said("Veterans") == ["Rae R, Sue S"] and said("Star") == ["Wen W"])
    make("Duo", "Kansas City Current", "Gotham FC"); check(f"holds: teams by name, highest target first ({said('Duo')})", said("Duo") == ["Gotham FC, Kansas City Current"])
    check("holds: it's between the name and the price, and read once", pg.evaluate("(i) => { const c = document.querySelector(`[data-rspot=\"${i}\"]`), [a, b, d] = ['h2', '.rholds', '.tfig b'].map((q) => c.querySelector(q).getBoundingClientRect()); return a.bottom <= b.top && b.bottom <= d.top && !c.getAttribute('aria-label').includes('Gotham') && c.querySelectorAll('.rholds').length === 1; }", at("Duo")))
    split("Duo", "Ann A"); check(f"holds: a team that a player left is its Others ({said('Duo')})", said("Duo") == ["Kansas City Current, Gotham FC - Others"] and said("Ann A") == [])
    split("Duo", "Bea B"); check(f"holds: with one player left, it's her name ({said('Duo')})", said("Duo") == ["Kansas City Current, Cat C"])
    split("Duo", "Gia G"); check(f"holds: a team with other cards is still its Others with one ({said('Duo')})", said("Duo") == ["Kansas City Current - Others, Cat C"])
    pg.locator(f'[data-rpick="{at("Ann A")}"]').check(); sale(pg, "50"); check("holds: a player who's sold isn't in it", not any("Ann A" in x for x in pg.locator("#list .rholds").all_text_contents())); pg.click("#rsold .rrow"); pg.click("#rback")
    split("Duo", "Hal H"); check("holds: the bundle ended, and the two left have no line", not any(s["name"] == "Duo" for s in spots()) and said("Cat C") == said("Kansas City Current - Others") == [])
    for n in ("Ann A", "Bea B", "Gia G"): give(n)
    make("Duo", "Kansas City Current", "Gotham FC"); check(f"holds: with everyone back, they're whole ({said('Duo')})", said("Duo") == ["Gotham FC, Kansas City Current"])
    make("All", "Duo", "Veterans", "Viv V", "Star", "Portland Thorns FC - Others", "Seattle Reign FC"); short, every = "Gotham FC, Kansas City Current, Seattle Reign FC, Rae R, Sue S, Portland Thorns FC - Others", ", Viv V, Wen W"
    check(f"holds: a bundle in it is what that one holds, and past six it's how many more ({said('All')})", said("All") == [short + " +2"])
    pg.click(f'#list [data-toggle="r{at("All")}"]'); check("holds: an opened card has them all", said("All") == [short + every]); close(); check("holds: and a closed one six", said("All") == [short + " +2"])
    split("All", "Ann A"); check(f"holds: a player split from it left her team in it ({said('All')})", "Gotham FC - Others" in said("All")[0]); make("Again", "All", "Ann A"); pg.click(f'#list [data-toggle="r{at("Again")}"]')
    check(f"holds: back in a third, she's there once, and her team isn't whole ({said('Again')})", "Ann A" in said("Again")[0] and "Gotham FC - Others" in said("Again")[0] and "Ann A (2)" not in said("Again")[0]); pg.context.close()
    # Players picked from two teams, with a whole one.
    pg = opened(teams()); tick(("Washington Spirit", "Dee D"), ("Angel City FC", "Joy J")); pg.click("#rbundle"); pg.fill("#rname", "Pair"); pg.click("#rcreate"); check(f"holds: players picked are their own names ({said('Pair')})", said("Pair") == ["Dee D, Joy J"] and said("Washington Spirit - Others") == [])
    make("Mix", "Pair", "Gotham FC"); check(f"holds: with a whole team ({said('Mix')})", said("Mix") == ["Gotham FC, Dee D, Joy J"])
    tick(("Kansas City Current", "Gia G"), ("Kansas City Current", "Hal H"), ("Houston Dash", "Nia N")); pg.click("#rbundle"); pg.fill("#rname", "Every"); pg.click("#rcreate"); clear(); check(f"holds: every player of a team picked is each of them ({said('Every')})", sorted(said("Every")[0].split(", ")) == ["Gia G", "Hal H", "Nia N"])
    split("Veterans", "Rae R"); check("holds: a spot from the editor with one player left has her name alone", said("Sue S") == [] and not said("Veterans")); give("Rae R"); check("holds: and its players when she's back", said("Veterans") == ["Rae R, Sue S"])
    close(); saved = spots(); check("holds: nothing is saved for it", {k for s in saved for k in s} <= {"name", "color", "custom", "base", "players", "state", "price", "at", "note", "from", "into", "picked", "whole"})
    code = pg.evaluate("Runs.exportCode()"); pg.evaluate("localStorage.removeItem('cl:runs')"); pg.reload(); pg.wait_for_selector("#bnew"); pg.evaluate("(c) => Runs.importCode(c)", code); pg.wait_for_selector("#rfinish"); check(f"holds: an export code carries it ({said('Mix')})", said("Mix") == ["Gotham FC, Dee D, Joy J"])
    # Sold, pending, unsold and the record, here and in streamer mode.
    row = "#rsold li"; pg.locator(f'[data-rpick="{at("Mix")}"]').check(); sale(pg, "300"); check(f"holds: in Sold ({said('Mix', row)})", said("Mix", row) == ["Gotham FC, Dee D, Joy J"] and pg.locator("#rsold .rrow").get_attribute("aria-label") is None)
    pg.click("#rsold .rrow"); pg.locator("#rpend").check(); pg.click("#rdone"); check("holds: in Pending", said("Mix", row) == ["Gotham FC, Dee D, Joy J"] and pg.locator("#rsold h2.wait + ul .rholds").count() == 1)
    pg.locator(f'[data-rpick="{at("Every")}"]').check(); pg.click("#rrem"); pg.locator("#rmore[aria-expanded=true]").count() or pg.click("#rmore"); check("holds: among the unsold", len(said("Every", row)) == 1)
    pg.click("#stream"); check("holds: streamer mode has it, for sale and sold, and not the unsold", said("Mix", row) == ["Gotham FC, Dee D, Joy J"] and said("Veterans") == ["Rae R, Sue S"] and not any("Hal H" in x for x in pg.locator(".rholds").all_text_contents()) and "Chicago" not in pg.inner_text("main")); pg.click("#stream")
    # Two spots that one order sold: each keeps its name, with the line for the one that needs it.
    pg.evaluate("([a, b]) => { const r = Runs.active(); Runs.sellAt(r, [a, b], 200, 1.7e12); Runs.commit(r); }", [at("Veterans"), at("Utah Royals")]); many = pg.locator("#rsold .rrow.many span").evaluate("x => [...x.children].map((y) => y.textContent)"); check(f"holds: spots sold together keep their names ({many})", many[:3] == (["Utah Royals", "Veterans", "Rae R, Sue S"] if many[0] == "Utah Royals" else ["Veterans", "Rae R, Sue S"] + many[2:3]) and "Utah Royals" in many)
    pg.click("#rfinish"); pg.click("#rfinishyes"); rec = ".rspots tbody tr"; check("holds: on the record, sold and unsold", said("Mix", rec) == ["Gotham FC, Dee D, Joy J"] and said("Veterans", rec) == ["Rae R, Sue S"] and len(said("Every", rec)) == 1 and pg.locator(".rspots .rholds").count() == 4)
    for w in (390, 320): pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(60); check(f"holds: on the record at {w}px it's under the figures, across the page", pg.evaluate("() => { const d = document.querySelector('.rspots').getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.rspots .rholds')].every((x) => { const r = x.getBoundingClientRect(); return Math.abs(r.width - d.width) < 2 && [...x.closest('tr').querySelectorAll('td')].every((y) => { const t = document.createRange(); t.selectNodeContents(y); return t.getBoundingClientRect().bottom <= r.top + 1; }); }); }"))
    pg.set_viewport_size({"width": 1280, "height": 900})
    pg.emulate_media(media="print"); check("holds: and printed", pg.locator(".rspots .rholds").first.is_visible()); pg.emulate_media(media="screen")
    pg.click("#stream"); check("holds: the streamer's record has the sold ones", said("Mix", ".rspots tr") == ["Gotham FC, Dee D, Joy J"] and pg.locator(".rdoc .rholds").count() == 2); pg.context.close()
    # A player break.
    names = ["Ann A", "Bea B", "Cat C", "Dee D", "Eve E", "Fay F", "Gia G", "Hal H"]; pg = opened([spot(n, 90 - 5 * k, n) for k, n in enumerate(names)] + [spot("Low", 30, "Ida I", "Joy J", custom=True)], "player")
    check("holds: in a player break, the spot from the editor alone", pg.locator("#list .rholds").count() == 1 and said("Low") == ["Ida I, Joy J"]); make("Trio", "Cat C", "Ann A", "Bea B"); check(f"holds: its players ({said('Trio')})", said("Trio") == ["Ann A, Bea B, Cat C"])
    split("Trio", "Ann A"); check(f"holds: one split from it has left ({said('Trio')})", said("Trio") == ["Bea B, Cat C"]); make("Seven", "Dee D", "Eve E", "Fay F", "Gia G", "Trio", "Hal H"); check(f"holds: seven ({said('Seven')})", said("Seven") == ["Bea B, Cat C, Dee D, Eve E, Fay F, Gia G +1"])
    for w in (1280, 900, 390, 320): pg.set_viewport_size({"width": w, "height": 900}); pg.wait_for_timeout(60); check(f"holds: fits at {w}px", pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.rholds')].every((x) => x.offsetParent && x.scrollWidth <= x.clientWidth + 1)"))
    pg.context.close()


def test_sell(browser, base):
    """Sell asks for the price, and Sell again or Enter makes the sale. Cancel and Escape go back."""
    if not ASKS: return
    pg = open_page(browser, base, stand_ins()); new_break(pg, "Asked", ("Prizm Black Hobby", 6, 150)); pg.click("#bedit"); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    spots = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]; start = spots(); at = lambda: pg.evaluate("document.activeElement.id")
    pick = lambda *idx: [pg.locator(f'[data-rpick="{i}"]').check() for i in idx]; bar = lambda: pg.locator("#rsel button").all_text_contents(); said = lambda: pg.text_content("#rsel .ewhat small")
    asking = lambda *idx: "$" + format(sum(math.floor(start[i]["base"] * 1.2 + 0.5) for i in idx), ",")
    pick(0, 1); target = said(); check(f"sell: a spot selected has actions, and no price ({bar()})", bar() == ["Clear", "Sell", "Bundle", "Remove"] and pg.locator("#rprice, #rfee").count() == 0 and "Sold for" not in pg.text_content("#rsel"))
    pg.click("#rsell"); check(f"sell: Sell asks for the price, and sells nothing ({bar()})", bar() == ["Sell", "Cancel"] and pg.input_value("#rprice") == asking(0, 1) and pg.is_checked("#rfee") and at() == "rprice" and pg.evaluate("getSelection().toString()") == asking(0, 1) and spots() == start)
    pg.fill("#rprice", "x"); pg.keyboard.press("Enter"); check("sell: what isn't a price is refused", spots() == start and at() == "rprice" and "Invalid" in pg.text_content("#toast"))
    pg.fill("#rprice", "5"); pg.locator("#rfee").uncheck(); check("sell: the price stays when Fees is cleared", pg.input_value("#rprice") == "5" and said() != target)
    pg.click("#rsellno"); check("sell: Cancel goes back, with the same spots selected", spots() == start and at() == "rsell" and pg.locator("[data-rpick]:checked").count() == 2 and said() == target and pg.locator("#rprice").count() == 0)
    pg.keyboard.press("Enter"); check("sell: it starts over at the asking price, with fees", at() == "rprice" and pg.input_value("#rprice") == asking(0, 1) and pg.is_checked("#rfee"))
    pg.keyboard.press("Escape"); check("sell: Escape goes back too", at() == "rsell" and pg.locator("[data-rpick]:checked").count() == 2); pg.keyboard.press("Escape"); check("sell: and then clears the selection", pg.locator("[data-rpick]:checked").count() == 0)
    pick(0); pg.click("#rsell"); pg.fill("#rprice", "5"); pick(1); check("sell: another spot selected goes back to the actions", pg.locator("#rprice").count() == 0 and pg.is_visible("#rbundle")); pg.click("#rsell"); check("sell: and the price is for both", pg.input_value("#rprice") == asking(0, 1)); pg.click("#rsellno"); pg.click("#rclear")
    pick(0); pg.focus("#rsell"); pg.keyboard.down("Enter"); [pg.keyboard.down("Enter") for _ in range(3)]; pg.keyboard.up("Enter"); check("sell: Enter held down asks, and doesn't sell", spots() == start and at() == "rprice"); pg.click("#rsellno")
    for w in (1280, 1001, 900, 768, 601, 390, 320):
        pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(60); pg.dblclick("#rsell"); check(f"sell: a double click asks, and doesn't sell, at {w}px", spots() == start and at() == "rprice" and pg.is_checked("#rfee"))
        check(f"sell: the price fits at {w}px", pg.evaluate("() => { const b = document.querySelector('#toolbar').getBoundingClientRect(), x = [...document.querySelectorAll('#rsel > *')].filter((x) => x.offsetParent).map((x) => x.getBoundingClientRect()); return document.documentElement.scrollWidth <= innerWidth && new Set(x.map((r) => Math.round(r.top + r.height / 2))).size <= (innerWidth > 600 ? 1 : 3) && x.every((r) => r.left >= b.left && r.right <= b.right && r.bottom <= b.bottom) && [...document.querySelectorAll('#rsel button')].every((x) => x.offsetHeight >= (innerWidth > 600 ? 30 : 44)); }"))
        if os.environ.get("SHOTS"): pg.screenshot(path=f"{os.environ['SHOTS']}/sell-{w}-price.png")
        pg.click("#rsellno")
        if os.environ.get("SHOTS"): pg.screenshot(path=f"{os.environ['SHOTS']}/sell-{w}.png")
    pg.set_viewport_size({"width": 1280, "height": 900}); pg.click("#rsell"); pg.keyboard.press("Enter"); s = spots(); check("sell: Enter sells at the asking price, and search is next", s[0]["state"] == "sold" and f"${s[0]['price']:,}" == asking(0) and at() == "q")
    pg.context.close()


def test_bundle(browser, base):
    """Spots sold together by hand, as one entry in the sold list."""
    if JOINS: return
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    spots = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    entries = lambda: [" | ".join(x.split("\n")) for x in pg.locator("#rsold .rrow").all_inner_texts()]
    pick = lambda *idx: [pg.locator(f'[data-rpick="{i}"]').check() for i in idx]
    asks = [int(re.sub(r"\D", "", x)) for x in pg.locator(".tfig b").all_text_contents()]; base_ = [s["base"] for s in spots()]
    pick(0); check("bundle: not offered for one spot", pg.locator("#rbundle").count() == 0); pick(2); check("bundle: offered for two", pg.text_content("#rbundle") == "Bundle")
    pg.fill("#rprice", "300"); pg.click("#rbundle"); s = spots(); under = base_[0] + base_[2] - 300
    check(f"bundle: one entry, with one price and one figure ({entries()})", len(entries()) == 1 and s[0]["name"] in entries()[0] and s[2]["name"] in entries()[0] and ("$300" if PLAIN else "$300 · 2 spots") in entries()[0] and f"${abs(under)} {'under' if under > 0 else 'over'}" in entries()[0])
    check("bundle: the price is shared by what they were asking", s[0]["price"] + s[2]["price"] == 300 and abs(s[0]["price"] - 300 * asks[0] / (asks[0] + asks[2])) <= 1 and pg.text_content("#rsold h2 small") == ("2 spots" if PLAIN else f"2 of {len(s)}"))
    pick(1, 3); sale(pg, "90"); check(f"bundle: Sold keeps the spots apart ({entries()})", len(entries()) == 3 and pg.locator(".rrow.many").count() == 1)
    pg.click(".rrow.many"); check("bundle: opened, each spot's part, and one Undo sale", pg.locator(".rparts tr").count() == 2 and f"${s[0]['price']}" in pg.text_content(".rparts") and pg.locator("#rback").count() == 1)
    pg.fill("#rsoldfor", "400.50"); pg.fill("#rnotein", "Sam"); pg.locator("#rsoldfee").uncheck(); s = spots()
    check("bundle: a new price is shared again, and Fees is for them all", round(s[0]["price"] + s[2]["price"], 2) == 400.5 and s[0].get("free") and s[2].get("free") and pg.input_value("#rsoldfor") == "$400.50"); pg.click("#rdone")
    check(f"bundle: its note shows once, or only when it's open ({entries()})", sum(e.count("Sam") for e in entries()) == (0 if PLAIN else 1) and ("No fees" in pg.locator(".rrow.many").inner_text()) == (not PLAIN)); pg.reload(); pg.wait_for_selector("#rfinish"); check("bundle: still one after a reload", pg.locator(".rrow.many").count() == 1)
    if not BAR: pg.fill("#q", s[2]["name"]); pg.wait_for_timeout(100); check("bundle: found by either name", pg.locator(".rrow.many").count() == 1); pg.fill("#q", ""); pg.wait_for_timeout(100)
    pg.set_viewport_size({"width": 320, "height": 800}); pg.click(".rrow.many"); check("bundle: fits a phone", pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    pg.click("#rback"); s = spots(); check("bundle: Undo sale undoes them all, and only them", s[0]["state"] == s[2]["state"] == "open" and "bundle" not in s[0] and s[1]["state"] == s[3]["state"] == "sold" and len(entries()) == 2)
    pick(0, 2); check("bundle: the bar fits a phone too", pg.is_visible("#rbundle") and pg.evaluate("document.documentElement.scrollWidth <= innerWidth")); pg.context.close()


def selling(kind="team", n=24):
    """A break that's being sold, with enough spots to scroll: three are sold, one of those pending, and one was removed."""
    names = ["Racing Louisville Football Club", "Washington Spirit - Others", "Gotham FC"]
    spots = [{"name": names[i] if i < 3 else f"Spot {i + 1}", "color": "#336699", "base": 200 - 5 * i, "players": [[f"Player {i}-{k}", (200 - 5 * i) // 3] for k in range(3 if kind == "team" else 1)], "state": "open"} for i in range(n)]
    for i in (3, 4, 5): spots[i].update(state="sold", price=100 + i, at=i, **({"pending": True} if i == 5 else {}))
    return {"cl:runs": {"sets": {"mix": {"current": "r1", "list": [{"id": "r1", "breakId": "zz", "name": "Long", "type": kind, "set": "Prizm Black", "boxes": "6 × Prizm Black Hobby", "started": 1766000000000, "finished": None, "moves": [], "plan": {"boxes": 2900, "other": 0, "goal": 100, "fee": 10}, "out": ["Chicago Stars FC"], "spots": spots}]}}}}


def test_split_and_return(browser, base):
    """Split gives a player her own spot, under her name and at her target, and a bundle left with one spot ends. Return sends her to
    the spot she started the sale in, and a bundle's spots back to where they were (#264)."""
    if not SPLITS: return
    TEAMS = {"Gotham FC": {"Ann A": 120, "Bea B": 70, "Cat C": 60}, "Kansas City Current": {"Dee D": 180, "Eve E": 60}, "Washington Spirit": {"Fay F": 207, "": 43}, "Angel City FC": {"Gia G": 110}, "Seattle Reign FC": {"Hal H": 60, "Ida I": 40, "": 60}}
    PLAYERS = {"Ann A": 207, "Bea B": 181, "Cat C": 120, "Dee D": 111, "Eve E": 70}; LOW = {"Hal H": 40, "Ida I": 30, "Joy J": 20}  # Low was made in the editor
    def made(kind): return [{"name": n, "color": "#336699", "base": sum(l.values()), "players": [[p, x] for p, x in l.items() if p], "state": "open", **({"custom": True} if n == "Low" else {})} for n, l in (TEAMS.items() if kind == "team" else [*((n, {n: x}) for n, x in PLAYERS.items()), ("Low", LOW)])]
    def opened(kind, spots=None, keep=None, **more):
        run = {"id": "r1", "breakId": "zz", "name": "Moves", "type": kind, "started": 1766000000000, "finished": None, "moves": [], "plan": {"boxes": 500, "other": 0, "goal": 50, "fee": 10}, "spots": spots or made(kind), **more}
        return open_page(browser, base, stand_ins(), w=1280, keep=keep, storage=None if keep and keep.pages else {"cl:runs": {"sets": {"mix": {"current": "r1", "list": [run]}}}})
    class Sale:
        def __init__(s, pg): s.pg, s.first = pg, None; s.first, s.total = s.state(), sum(x["base"] for x in s.seen()); s.who = sorted(p[0] for x in s.seen() for p in x["players"])
        def spots(s): return s.pg.evaluate("Runs.active().spots")
        def seen(s): return [x for x in s.spots() if x["state"] != "part"]
        def state(s): return sorted(f"{x['name']} {x['base']}" + ("" if [p[0] for p in x["players"]] == [x["name"]] else f" ({', '.join(p[0].split(' ')[0] for p in x['players'])})") + {"open": "", "kept": " unsold"}.get(x["state"], f" sold {x['price']}") + (f" [{x['note']}]" if x["note"] else "") for x in s.seen())
        def at(s, name): return next(i for i, x in enumerate(s.spots()) if x["name"] == name and x["state"] != "part")
        def clear(s): s.pg.locator("#rclear").count() and s.pg.click("#rclear")
        def pick(s, *names): s.clear(); [s.pg.locator(f'[data-rpick="{s.at(n)}"]').check() for n in names]
        def tick(s, spot, *who):
            i = s.at(spot); b = s.pg.locator(f'#list [data-toggle="r{i}"]:visible'); b.get_attribute("aria-expanded") == "true" or b.click()
            for w in who: s.pg.locator(f'[data-rwho="{i}:{[p[0].split(" ")[0] for p in s.spots()[i]["players"]].index(w)}"]').check()
        def side(s, name, note=None):
            i = s.at(name); row = f'#rsold [data-rrow="{i}"]'; s.pg.locator(row).count() or s.pg.click("#rmore"); s.pg.click(row)
            if note is not None: s.pg.fill("#rnotein", note)
            s.pg.click("#rback")
        def name_it(s, name): s.pg.click("#rbundle"); s.pg.fill("#rname", name); s.pg.click("#rcreate")
        def do(s, step):
            """'bundle Trio: Ann A, Bea B', 'pick Stars: Gotham FC/Ann, Angel City FC/Gia', 'split Trio: Ann', 'return Ann A', 'sell Ann A', 'remove Ann A', 'undo Ann A', 'note Ann A: Sam'"""
            what, rest = step.split(" ", 1); head, _, tail = rest.partition(": "); l = tail.split(", ") if tail else head.split(", ")
            if what == "bundle": s.pick(*l); s.name_it(head)
            elif what == "pick": s.clear(); [s.tick(*x.split("/")) for x in l]; s.name_it(head)
            elif what == "split":
                s.clear(); s.tick(head, *l); s.pg.click("#rout"); got = [s.spots()[int(x)] for x in s.pg.locator("[data-rpick]:checked").evaluate_all("l => l.map((x) => x.dataset.rpick)")]
                if not (len(got) == len(l) and sorted(p[0].split(" ")[0] for x in got for p in x["players"]) == sorted(l) and s.pg.evaluate("document.activeElement.id") == "rsell"): return "what's selected"
            elif what == "return":
                s.pick(*l); title = s.pg.get_attribute("#rjoin", "title"); s.pg.click("#rjoin")
                if s.pg.text_content("#toast") != title.replace("Return ", "Returned ", 1): return f"{title}, and then {s.pg.text_content('#toast')}"
            elif what == "sell": s.pick(head); sale(s.pg, "100")
            elif what == "remove": s.pick(head); s.pg.click("#rrem")
            elif what == "undo": s.side(head)
            elif what == "note": s.pick(head); s.pg.click("#rrem"); s.side(head, tail)
            return s.wrong()
        def wrong(s):
            """What doesn't hold after a step: the total, a player in one spot, one name each, and a bundle as its spots are."""
            all_, seen = s.spots(), s.seen(); parts = lambda i: [x for x in all_ if x["state"] == "part" and x["into"] == i]; who = lambda l: sorted(p[0] for x in l for p in x["players"]); names = [x["name"] for x in seen]
            if sum(x["base"] for x in seen) != s.total or who(seen) != s.who: return "total or players"
            if len(set(names)) != len(names) or any(re.search(r"\(\d\)", n) for n in names): return "names"
            if any(parts(i) and (len(parts(i)) < 2 or x["state"] == "part" or who(parts(i)) != who([x]) or sum(y["base"] for y in parts(i)) != x["base"]) for i, x in enumerate(all_)): return "a bundle"
            if any(x.get("from") is not None and (parts(x["from"]) or not all_[x["from"]].get("whole")) for x in all_): return "where from"
        def offered(s, name): s.pick(name); n = s.pg.locator("#rjoin").count(); s.clear(); return n == 1
        def holds(s, name): i = s.at(name); l = s.pg.locator(f'[data-rspot="{i}"] .rholds, [data-rrow="{i}"] .rholds').all_text_contents(); return l[0] if l else ""
    def run(what, kind, *steps, spots=None):
        """steps: what's done, and then what some spots are, 'start' when all are as they were, '-Ann A' for no Return, '+Ann A' for one, or 'Trio = Ann A, Bea B' for what it says it holds."""
        pg = opened(kind, spots); s = Sale(pg); bad = []
        for step in steps:
            if isinstance(step, str):
                try: x = s.do(step)
                except Exception as e: bad.append((step, str(e)[:120], s.state())); break
                bad += [(step, x)] if x else []; last = step; continue
            for x in step:
                ok = s.state() == s.first if x == "start" else s.offered(x[1:]) == (x[0] == "+") if x[0] in "+-" else s.holds(x.split(" = ")[0]) == x.split(" = ")[1] if " = " in x else x in s.state()
                if not ok: bad.append((last, x, s.state()))
        check(f"moves, {kind} break: {what} {bad or ''}", not bad); pg.context.close()
    trio, three = "bundle Trio: Ann A, Bea B, Cat C", "Trio 508 (Ann, Bea, Cat)"
    run("she has her spot again, and the bundle the rest", "player", trio, [three, "+Trio"], "split Trio: Ann", ["Ann A 207", "Trio 301 (Bea, Cat)", "-Ann A", "+Trio", "Trio = Bea B, Cat C"], "return Trio", ["start", "-Ann A"])
    run("a sale of hers and the bundle's Return don't wait for each other", "player", trio, "split Trio: Ann", "sell Ann A", "return Trio", ["Ann A 207 sold 100", "Bea B 181"], "undo Ann A", ["start"])
    run("the same the other way, and unsold", "player", trio, "split Trio: Ann", "sell Trio", ["Trio 301 (Bea, Cat) sold 100", "-Ann A", "Trio = Bea B, Cat C"], "remove Ann A", "undo Trio", "return Trio", ["Ann A 207 unsold"], "undo Ann A", ["start"])
    run("all three split, and the bundle is gone", "player", trio, "split Trio: Ann, Bea, Cat", ["start", "-Cat C"])
    run("one left, and it ends", "player", trio, "split Trio: Ann", "split Trio: Bea", ["start", "-Cat C"])
    run("two of them in a new bundle", "player", trio, "pick Two: Trio/Ann, Trio/Bea", ["Cat C 120", "Two 388 (Ann, Bea)"], "return Two", ["start"])
    run("a bundle in a bundle is one", "player", "bundle Pair: Ann A, Bea B", "bundle Duo: Cat C, Dee D", "bundle Four: Pair, Duo", ["Four 619 (Ann, Bea, Cat, Dee)", "Four = Ann A, Bea B, Cat C, Dee D"], "split Four: Ann", ["Ann A 207", "Four = Bea B, Cat C, Dee D"], "return Four", ["start"])
    run("two bundles, and she's in the second", "player", trio, "split Trio: Ann", "bundle Duo: Ann A, Dee D", "return Trio", ["Duo 318 (Ann, Dee)"], "return Duo", ["start"])
    run("a bundle with her name gives it up", "player", "bundle Ann A: Ann A, Bea B, Cat C", "split Ann A: Ann", ["Ann A 207", "Ann A - Others 301 (Bea, Cat)", "Ann A - Others = Bea B, Cat C"], "return Ann A - Others", ["start"])
    run("each note goes with its spot", "player", "note Ann A: Sam", "note Bea B: Lou", trio, ["Trio 508 (Ann, Bea, Cat) [Sam · Lou]"], "split Trio: Ann", ["Ann A 207 [Sam]", "Trio 301 (Bea, Cat) [Lou]"], "note Ann A: Max", "return Trio", ["Ann A 207 [Max]", "Bea B 181 [Lou]", "Cat C 120"])
    run("a bundle's own note stays with it, and goes to the one left", "player", "note Ann A: Sam", trio, "note Trio: Deal", "split Trio: Ann", ["Ann A 207 [Sam]", "Trio 301 (Bea, Cat) [Deal]"], "split Trio: Bea", ["Bea B 181", "Cat C 120 [Deal]"])
    run("a spot from the editor is where she's from, and has no Return", "player", ["-Low"], "split Low: Hal", ["Hal H 40", "Low 50 (Ida, Joy)", "+Hal H", "-Low"], "bundle Duo: Hal H, Ann A", ["Duo = Ann A, Hal H"], "split Duo: Hal", ["Ann A 207"], "return Hal H", ["start"])
    run("all but one of its players", "player", "split Low: Hal, Ida", ["Joy J 20", "-Joy J"], "return Hal H", ["Low 60 (Hal, Joy)"], "return Ida I", ["start"])
    run("a spot from the editor in a bundle", "player", "bundle Mix: Low, Ann A", ["Mix = Ann A, Hal H, Ida I, Joy J"], "split Mix: Hal", ["Mix 257 (Ann, Ida, Joy)", "Mix = Ann A, Ida I, Joy J"], "return Hal H", ["Mix 297 (Ann, Hal, Ida, Joy)"], "split Mix: Hal", "return Mix", ["Low 50 (Ida, Joy)"], "return Hal H", ["start"])
    run("a spot from the editor with her name gives it up, until she's back", "player", "split Hal H: Hal", ["Hal H 40", "Hal H - Others 50 (Ida, Joy)"], "return Hal H", ["start"], spots=[{**x, "name": "Hal H"} if x["name"] == "Low" else x for x in made("player")])
    mix = "bundle Mix: Gotham FC, Kansas City Current, Angel City FC"
    run("out of a whole team, and back with it", "team", mix, ["Mix = Gotham FC, Kansas City Current, Angel City FC"], "split Mix: Ann", ["Ann A 120", "Mix 480 (Dee, Gia, Bea, Cat, Eve)", "Mix = Kansas City Current, Gotham FC - Others, Angel City FC"], "return Ann A", ["Mix 600 (Dee, Ann, Gia, Bea, Cat, Eve)", "Mix = Gotham FC, Kansas City Current, Angel City FC"], "return Mix", ["start"])
    run("the bundle first", "team", mix, "split Mix: Ann", "sell Ann A", "return Mix", ["Gotham FC - Others 130 (Bea, Cat)", "Ann A 120 sold 100"], "undo Ann A", "return Ann A", ["start"])
    run("both sold", "team", mix, "split Mix: Ann", "sell Mix", ["-Ann A"], "sell Ann A", "undo Ann A", ["-Ann A"], "undo Mix", "return Ann A", "return Mix", ["start"])
    run("a team's only player is the team's spot, with its cards, and the bundle ends", "team", "bundle Mix: Gotham FC, Washington Spirit", ["Mix = Gotham FC, Washington Spirit"], "split Mix: Fay", ["start", "-Washington Spirit"])
    run("everyone, and each team keeps its cards", "team", "bundle Mix: Washington Spirit, Seattle Reign FC", "split Mix: Fay, Hal, Ida", ["Washington Spirit 250 (Fay)", "Hal H 60", "Seattle Reign FC - Others 100 (Ida)"], "return Hal H", ["start"])
    run("picked from teams, she goes to hers", "team", "pick Stars: Gotham FC/Ann, Gotham FC/Bea, Kansas City Current/Dee", ["Stars = Dee D, Ann A, Bea B", "Cat C 60"], "split Stars: Ann", ["Ann A 120", "Stars = Dee D, Bea B"], "return Ann A", ["Gotham FC - Others 180 (Ann, Cat)", "Stars 250 (Dee, Bea)"], "return Stars", ["start"])
    run("picked, and the bundle first", "team", "pick Stars: Gotham FC/Ann, Gotham FC/Bea, Kansas City Current/Dee", "split Stars: Ann", "return Stars", ["Gotham FC - Others 130 (Bea, Cat)", "Kansas City Current 240 (Dee, Eve)"], "return Ann A", ["start"])
    run("picked, and all split", "team", "pick Stars: Gotham FC/Ann, Gotham FC/Bea, Kansas City Current/Dee", "split Stars: Ann, Bea, Dee", ["Ann A 120", "Bea B 70", "Dee D 180"], "return Ann A, Bea B, Dee D", ["start"])
    run("picked, while her team's rest is sold", "team", "pick Stars: Gotham FC/Ann, Gotham FC/Bea, Kansas City Current/Dee", "sell Cat C", "split Stars: Ann", ["-Ann A"], "return Stars", ["Bea B 70", "-Bea B"], "undo Cat C", "return Ann A, Bea B", ["start"])
    run("her own spot before the bundle is hers after it, and the other team's has its name", "team", "split Gotham FC: Ann", "bundle Mix: Ann A, Angel City FC", "split Mix: Ann", ["Ann A 120", "Angel City FC 110 (Gia)"], "bundle Mix: Ann A, Angel City FC", "return Mix", ["Ann A 120", "+Ann A"], "return Ann A", ["start"])
    run("the same, picked out of one bundle for another", "team", "split Gotham FC: Ann", "bundle Mix: Ann A, Angel City FC, Washington Spirit", "pick New: Mix/Ann, Kansas City Current/Dee", "return New", ["Ann A 120", "Mix 360 (Fay, Gia)"], "return Ann A", "return Mix", ["start"])
    run("her team's rest is bundled while she's out", "team", "split Gotham FC: Ann", "bundle Mix: Gotham FC - Others, Angel City FC", "return Ann A", ["Mix = Gotham FC, Angel City FC"], "split Mix: Ann", "split Mix: Bea", ["Mix 170 (Gia, Cat)", "Mix = Angel City FC, Cat C"], "return Ann A, Bea B", "return Mix", ["start"])
    run("she and her team's rest in one bundle", "team", "split Gotham FC: Ann", "bundle Mix: Gotham FC - Others, Ann A", ["Mix = Gotham FC - Others, Ann A"], "return Mix", ["+Ann A"], "return Ann A", "pick Mix: Gotham FC/Ann, Kansas City Current/Dee", ["Mix = Dee D, Ann A"], "bundle All: Mix, Gotham FC - Others", "return All", ["start"])
    run("a bundle with her name, or a team's", "team", "bundle Ann A: Gotham FC, Angel City FC, Washington Spirit", "split Ann A: Ann", ["Ann A 120", "Ann A - Others 490 (Fay, Gia, Bea, Cat)"], "return Ann A - Others", "return Ann A", ["start"], "bundle Gotham FC: Gotham FC, Angel City FC, Washington Spirit", "split Gotham FC: Gia", ["Gotham FC 500 (Fay, Ann, Bea, Cat)", "Angel City FC 110 (Gia)"])
    run("one change to both at once", "team", "split Gotham FC: Ann", "split Gotham FC - Others: Bea", "bundle Mix: Cat C, Angel City FC", "return Ann A, Mix", ["Gotham FC - Others 180 (Ann, Cat)", "Bea B 70"], "return Bea B", ["start"])

    # The bundle's name is suggested when she's put back with it, and not with two bundles.
    pg = opened("player"); s = Sale(pg); s.do(trio); s.do("split Trio: Ann"); s.pick("Trio", "Ann A"); pg.click("#rbundle"); said = pg.input_value("#rname"); pg.click("#rcreate"); check(f"moves: put back with the bundle, its name is there ({said})", said == "Trio" and three in s.state() and not s.wrong())
    s.do("bundle Duo: Dee D, Eve E"); s.pick("Trio", "Duo"); pg.click("#rbundle"); check("moves: two bundles have both names", pg.input_value("#rname") == "Trio + Duo"); pg.click("#rnameno")
    # The names she and the bundle have: to copy, in streamer mode, after an export, among the unsold and on the record.
    s.do("split Trio: Ann"); copied = [x[0] for x in pg.evaluate("Runs.forSale()")]; check(f"moves: Copy spots has her name ({copied})", sorted(copied) == ["Ann A", "Duo", "Low", "Trio"]); s.clear()
    pg.click("#stream"); check("moves: so does streamer mode", "Ann A" in pg.inner_text("#list") and s.holds("Trio") == "Bea B, Cat C"); pg.click("#stream"); s.do("sell Ann A"); s.do("remove Trio"); pg.click("#rmore"); check("moves: and the unsold", "Trio = " + s.holds("Trio") == "Trio = Bea B, Cat C")
    was, code = s.spots(), pg.evaluate("Runs.exportCode()"); pg.evaluate("localStorage.removeItem('cl:runs')"); pg.reload(); pg.wait_for_selector("#bnew"); pg.evaluate("(c) => Runs.importCode(c)", code); pg.wait_for_selector("#rfinish"); check("moves: an export code keeps it all", s.spots() == was)
    pg.click("#rfinish"); pg.click("#rfinishyes"); rec = pg.inner_text(".rspots"); check("moves: and the record", "Ann A" in rec and "(2)" not in rec and "Bea B, Cat C" in rec); pg.context.close()

    # Runs saved before: a player split from a bundle, and a bundle in a bundle.
    part = lambda n, x, into, **k: {"name": n, "color": "#336699", "base": x, "players": [[n, x]], "state": "part", "into": into, **k}; one = lambda n, x, who, **k: {"name": n, "color": "#336699", "base": x, "players": [[p, y] for p, y in who.items()], "state": "open", "custom": True, **k}
    A, B, C, D = (["Ann A", 207], ["Bea B", 181], ["Cat C", 120], ["Dee D", 111]); rest = dict([B, C])
    sold = {"on": True, "show": {"id": "S1", "title": "x", "created": 5}, "listings": ["Mixer"], "items": [{"id": "i1", "order": "o1", "title": "Mixer - Ann A (2)", "price": 90, "at": 5, "spots": [4]}]}
    def old(what, spots, then, **more):
        pg = opened("player", spots, **more); s = Sale(pg); before = sorted((x["name"], x["base"], x["state"], x.get("price") or 0) for x in spots if x["state"] != "part"); now = sorted((x["name"], x["base"], x["state"], x["price"]) for x in s.seen())
        check(f"saved before: {what} ({now})", now == before and sum(x[1] for x in now) == s.total); pg.evaluate("Runs.commit()"); kept = s.spots(); pg.reload(); pg.wait_for_selector("#rfinish"); check(f"saved before: {what}, the same after a reload", s.spots() == kept); then(s, pg); pg.context.close()
    def first(s, pg): s.side("Ann A (2)"); s.clear(); no = s.offered("Trio"); s.pick("Ann A (2)"); pg.click("#rjoin"); check("saved before: her order's sale is undone, and she goes back to the bundle, which is a spot like any other", not no and three in s.state() and s.spots()[s.at("Trio")]["state"] == "open" and not pg.evaluate("Runs.active().sync.items[0].spots.length") and not s.wrong())
    old("she was split and sold", [part(*A, 3), part(*B, 3), part(*C, 3), one("Trio", 301, rest, whole="Trio"), one("Ann A (2)", 207, dict([A]), **{"from": 3, "state": "sold", "price": 90, "at": 5}), one(*D, dict([D]))], first, sync=sold)
    def second(s, pg): bad = [s.do(x) for x in ("split Three: Ann", "return Three")]; check(f"saved before: a bundle in a bundle is one ({bad}, {s.state()})", not any(bad) and s.state() == ["Ann A 207", "Bea B 181", "Cat C 120"])
    old("a bundle in a bundle", [part(*A, 3), part(*B, 3), part(*C, 4), {**one("Pair", 388, dict([A, B])), "state": "part", "into": 4}, one("Three", 508, dict([A, B, C]))], second)
    def third(s, pg): check("saved before: back in a bundle under (2), she comes out with it", s.do("split Trio: Ann") == "names" and "Ann A (2) 207 (Ann)" in s.state() and "Trio 301 (Bea, Cat)" in s.state())
    old("she was put back with the bundle", [part(*A, 3), part(*B, 3), part(*C, 3), {**one("Trio", 301, rest, whole="Trio"), "state": "part", "into": 5}, {**one("Ann A (2)", 207, dict([A]), **{"from": 3}), "state": "part", "into": 5}, one("Trio", 508, dict([A, B, C]))], third)
    def fourth(s, pg): check("saved before: one whose bundle went into another stays by herself", not s.offered("Ann A (2)") and not s.offered("Four") and s.spots()[s.at("Four")]["players"] == [list(C), list(D)])
    old("split from an inner and an outer one", [part(*A, 4), part(*B, 4), part(*C, 4), part(*D, 6), {**one("Trio", 301, rest, whole="Trio"), "state": "part", "into": 6}, one("Ann A (2)", 207, dict([A]), **{"from": 4}), one("Four", 231, dict([C, D]), whole="Four"), one("Bea B (2)", 181, dict([B]), **{"from": 6})], fourth)

    # Orders: numbers change on a split, and each order keeps its own spot. An order sells her only when it comes after the split.
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}); ctx.add_init_script(STAND_IN); pg = open_page(browser, base, stand_ins(), keep=ctx, storage={"cl:runs": {"sets": {"mix": {"current": "r1", "list": [{"id": "r1", "name": "Moves", "type": "player", "started": 1, "spots": made("player")}]}}}})
    s = Sale(pg); pg.wait_for_selector("#wshow:not([disabled])"); n = 0
    def order(title, price):
        nonlocal n; n += 1; pg.evaluate("([n, t, p]) => wn.orders.push({ id: 'o' + n, at: 1.7e12 + n * 60000, items: [{ id: 'i' + n, title: t, price: p }] })", [n, title, price]); pg.evaluate("Whatnot.poll()"); pg.wait_for_timeout(80)
    of = lambda: {x["title"]: [s.spots()[i]["name"] for i in x["spots"]] for x in pg.evaluate("Runs.active().sync.items")}
    pg.evaluate("wn.orders.push({ id: 'o0', at: 1.7e12, items: [{ id: 'i0', title: 'Mixer - Low', price: 30 }] })"); pg.select_option("#wshow", "S1"); pg.wait_for_selector("#wstop"); pg.wait_for_timeout(150)
    s.do(trio); s.do("bundle Duo: Dee D, Eve E"); order("Mixer - Duo", 150); order("Mixer - Ann A", 222); order("Other - Bea B", 99); s.do("split Trio: Ann"); pg.evaluate("Whatnot.poll()"); pg.wait_for_timeout(80)
    check(f"moves: an order that came while she was in the bundle doesn't sell her by the split ({of()})", of() == {"Mixer - Low": ["Low"], "Mixer - Duo": ["Duo"], "Mixer - Ann A": [], "Other - Bea B": []} and "Ann A 207" in s.state()); pg.click("#wnlist .rrow:has-text('Ann A')"); check("moves: opened, it has her spot ticked", pg.locator("#wspots label:has(:checked)").all_text_contents() == ["Ann A"])
    pg.locator("#wspots label", has_text="Low").count() or pg.locator("#wspots label", has_text="Trio").locator("input").check(); s.do("split Trio: Bea"); check("moves: what's ticked there goes back to the spot it names when the numbers change", pg.locator("#wspots label:has(:checked)").all_text_contents() == ["Ann A"])
    check(f"moves: the bundle ended, and every order has its own spot ({of()})", of() == {"Mixer - Low": ["Low"], "Mixer - Duo": ["Duo"], "Mixer - Ann A": [], "Other - Bea B": []} and not s.wrong()); order("Mixer - Cat C", 130); check("moves: one that comes after it sells her", "Cat C 120 sold 130" in s.state())
    s.side("Duo"); check("moves: and Return undoes the right sale", "Duo 181 (Dee, Eve)" in s.state() and of()["Mixer - Duo"] == [] and of()["Mixer - Cat C"] == ["Cat C"])
    order("Third - Bea B", 77); before = s.state(); s.clear(); box = pg.locator(".wlists label", has_text="Third").locator("input"); box.check(); check("moves: a listing that's ticked sells hers", "Bea B 181 sold 77" in s.state() and "Bea B 181" in before); ctx.close()
    # Spots that one order sold together stay together.
    pg = opened("player"); s = Sale(pg); s.do(trio); pg.evaluate("([a, b]) => { const r = Runs.active(); Runs.sellAt(r, [a, b], 150, 1.7e12); Runs.commit(r); }", [s.at("Dee D"), s.at("Low")]); s.do("split Trio: Ann, Bea"); rows = pg.locator("#rsold .rrow.many span > b").all_text_contents(); s.side("Dee D"); check(f"moves: a joint sale is still one, and undone as one ({rows})", sorted(rows) == ["Dee D", "Low"] and s.state() == s.first); pg.context.close()

    # A second window on the same break: what's opened in it stays with its spot, and what's typed there can't land on another.
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}); a = opened("player", keep=ctx); b = open_page(browser, base, stand_ins(), keep=ctx, w=1280); s, z = Sale(a), Sale(b); s.do(trio); s.do("bundle Duo: Dee D, Eve E"); b.wait_for_timeout(200)
    shown = lambda: b.locator("#list [data-toggle][aria-expanded=true]:visible").evaluate_all("l => l.map((x) => x.closest('[data-rspot]').querySelector('.pn').textContent)")
    b.locator(f'#list [data-toggle="r{z.at("Duo")}"]:visible').click(); z.pick("Duo"); b.click("#rsell"); b.fill("#rprice", "5"); s.do("split Trio: Ann, Bea"); b.wait_for_timeout(250)
    check(f"moves: in the other window, the opened spot is still the one ({shown()}), with the price let go", shown() == ["Duo"] and b.locator("#rprice").count() == 0 and z.state() == s.state() and not z.wrong())
    z.do("sell Duo"); a.wait_for_timeout(250); check("moves: and it sells from there", "Duo 181 (Dee, Eve) sold 100" in s.state() and s.state() == z.state())
    b.click("#rsold .rrow"); b.fill("#rnotein", "Sam"); a.wait_for_timeout(200); s.do("bundle Trio: Ann A, Bea B, Cat C"); s.do("split Trio: Ann"); s.do("split Trio: Bea"); b.wait_for_timeout(250); check("moves: a note typed there stays with its sale", "Duo 181 (Dee, Eve) sold 100 [Sam]" in z.state() and z.state() == s.state() and b.locator("#rnotein").count() == 0)
    s.do("undo Duo"); s.do(trio); b.wait_for_timeout(200); i = z.at("Duo"); b.locator(f'[data-gvopen="spot:{i}"]:visible').count() or b.locator(f'#list [data-toggle="r{i}"]:visible').click(); b.locator(f'[data-gvopen="spot:{i}"]:visible').first.click(); s.do("split Trio: Ann, Bea"); b.wait_for_timeout(300)
    check(f"moves: a spot's page stays on it ({b.evaluate('GroupView.at()')})", b.evaluate("GroupView.at().id") == str(z.at("Duo")) and "Duo" in b.inner_text("#gv")); ctx.close()

    # Any order of steps: each one leaves the targets, the players and the names right, and Return ends where it started.
    for kind, seed in (("player", 5), ("team", 7), ("team", 11)):
        pg = opened(kind); s = Sale(pg); got = pg.evaluate(WALK, [seed, 250]); pg.evaluate("document.activeElement.blur()")
        check(f"moves, {kind} break: 250 steps in any order ({got['bad'] or got['did']})", not got["bad"] and min(got["did"].values()) > 3)
        check(f"moves, {kind} break: and every Return leads back to the start ({s.state()})", s.state() == s.first and not s.wrong()); pg.context.close()


def test_edit_split(browser, base):
    """While a break is edited, a bundle left with one player ends, and a player break calls taking one out Split (#264)."""
    if not SPLITS: return
    data = stand_ins(); AC, GO, KC, WS, PT = "Angel City FC", "Gotham FC", "Kansas City Current", "Washington Spirit", "Portland Thorns FC"; GT, RL, JS, TR, TC, CB = "Gisele Thompson", "Rose Lavelle", "Jaedyn Shaw", "Trinity Rodman", "Temwa Chawinga", "Croix Bethune"
    shown = lambda: pg.evaluate("() => Object.fromEntries([...document.querySelectorAll('#list .ck[data-selspot]')].map((c) => [c.dataset.selspot, c.closest('.srow').querySelector('.c-target').textContent]))"); order = lambda: list(shown()); focus = lambda: pg.evaluate("document.activeElement.dataset.selspot || document.activeElement.dataset.toggle")
    total = lambda: sum(costs(pg).values()); spots = lambda: {x["name"]: x["players"] for x in pg.evaluate("Breaks.spots()")}
    def sel(*l): [pg.click(f'#list [data-selspot="{n}"]') for n in l]
    def who(spot, *l):
        pg.locator(f'#list [data-toggle="{spot}"][aria-expanded="true"]').count() or pg.locator(f'#list [data-toggle="{spot}"]:visible').first.click(); [pg.locator(f'#list [data-selplayer="{n}"]').check() for n in l]
    def bundle(name): pg.click("#eadd"); pg.fill("#ename", name); pg.click("#ecreate")
    pg = open_page(browser, base, data, w=1280); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]'); was, each = order(), costs(pg); a, b, c, d = was[:4]
    sel(a, b, c); bundle("Trio"); who("Trio", a); check("edit split: a player break says Split", pg.get_by_role("button", name="Split", exact=True).count() == 1 and pg.locator("#toolbar").get_by_role("button", name="Return", exact=True).count() == 0); pg.click("#eremove"); check(f"edit split: she has her spot, and the bundle the rest ({spots()})", spots() == {"Trio": [b, c]} and a in order() and total() == 900)
    who("Trio", b); pg.click("#eremove"); check(f"edit split: one left, and it ends, with both in its place ({order()})", spots() == {} and sorted(order()[:3]) == sorted([a, b, c]) and costs(pg) == each and focus() == b)
    sel(a, b); bundle("Pair"); who("Pair", a); sel(d); bundle("Other"); check(f"edit split: it ends when she's bundled elsewhere ({order()})", sorted(spots()) == ["Other"] and order().index("Other") == order().index(b) + 1 and total() == 900)
    sel(b, c); bundle("Pair"); who("Pair", b); pg.click("#emore"); pg.click("#eaddlist button"); check(f"edit split: and when she's added to another ({order()})", sorted(spots()) == ["Other"] and order().index(c) < 3 and len(spots()["Other"]) == 3 and total() == 900); pg.context.close()
    pg = open_page(browser, base, data, w=1280); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); start = costs(pg)
    who(GO, RL, JS); who(KC, TC); bundle("Stars"); who("Stars", RL); pg.click("#eremove"); check("edit split: in a team break, Return sends her to her team", spots() == {"Stars": [JS, TC]} or sorted(spots()["Stars"]) == sorted([JS, TC]))
    at = order().index("Stars"); who("Stars", JS); pg.click("#eremove"); check(f"edit split: the one left has a spot of her own, in its place ({order()}, {spots()})", spots() == {TC: [TC]} and order().index(TC) == at and total() == 900)
    sel(TC); pg.click("#edel"); pg.click("#edelyes"); check("edit split: and deleting that sends her to her team", costs(pg) == start)
    sel(WS, AC); bundle("Mix"); who("Mix", GT); pg.click("#eeach"); check(f"edit split: one who's all of her team is its spot ({order()})", spots() == {GT: [GT]} and WS in order() and total() == 900); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); names = [x[0] for x in pg.evaluate("Runs.forSale()")]; check(f"edit split: and the sale has those names ({names})", {GT, WS, GO, KC} <= set(names) and "Mix" not in names); pg.context.close()


# Random steps through the page's own buttons, then every sale and bundle returned. After each, what has to hold.
WALK = """([seed, steps]) => {
  const $ = (s) => document.querySelector(s), all = (s) => [...document.querySelectorAll(s)], R = () => Runs.active(), did = { bundle: 0, pick: 0, split: 0, back: 0, sell: 0, remove: 0, undo: 0 };
  const rnd = (n) => { seed = (seed * 48271) % 2147483647; return seed % n; }, some = (l, n) => { l = [...l]; const out = []; while (l.length && out.length < n) out.push(l.splice(rnd(l.length), 1)[0]); return out; };
  const who = (l) => l.flatMap((s) => s.players.map((p) => p[0])).sort().join(), seen = () => R().spots.filter((s) => s.state !== 'part'), sum = (l) => l.reduce((a, s) => a + s.base, 0), total = sum(seen()), everyone = who(seen()); let n = 0, last = '';
  const clear = () => $('#rclear')?.click(), name = () => { $('#rbundle').click(); $('#rname').value = 'B' + ++n; $('#rcreate').click(); };
  const wrong = () => { const s = R().spots, v = seen(), names = v.map((x) => x.name), into = (i) => s.filter((x) => x.state === 'part' && x.into === i);
    if (sum(v) !== total || who(v) !== everyone) return 'total or players'; if (new Set(names).size < names.length || names.some((x) => /\\(\\d\\)/.test(x))) return 'names ' + names;
    if (v.some((x) => x.players.length < 1 || x.base < 0)) return 'an empty spot';
    for (const [i, x] of s.entries()) { const p = into(i); if (p.length && (p.length < 2 || x.state === 'part' || who(p) !== who([x]) || sum(p) !== x.base)) return 'bundle ' + x.name; if (x.state === 'part' && !(x.into > i)) return 'part'; if (x.from != null && (into(x.from).length || !s[x.from].whole || s[x.from].from != null)) return 'from ' + x.name; }
    const was = JSON.stringify(R()); if (JSON.stringify(JSON.parse(localStorage.getItem('cl:runs') || localStorage.getItem('dev:cl:runs')).sets.mix.list[0]) !== was) return 'not saved'; return ''; };
  const back = () => { const t = $('#rjoin').title; $('#rjoin').click(); const said = (x) => x.replace(/^Return(ed)? (to )?/, '').split(', ').sort().join(); return said($('#toast').textContent) === said(t) ? '' : t + ' / ' + $('#toast').textContent; };
  const open = (i) => { const b = all(`#list [data-toggle="r${i}"]`).find((x) => x.offsetParent); if (b && b.getAttribute('aria-expanded') === 'false') b.click(); };
  const act = { bundle: () => { const l = some(all('[data-rpick]'), 2 + rnd(2)).map((x) => x.dataset.rpick); if (l.length < 2) return 0; l.forEach((i) => $(`[data-rpick="${i}"]`).click()); name(); },
    pick: () => { const l = some(all('[data-rpick]').map((x) => x.dataset.rpick).filter((i) => R().spots[i].players.length > 1), 1); if (!l.length) return 0; open(l[0]); some(all('[data-rwho]').map((x) => x.dataset.rwho), 2).forEach((k) => $(`[data-rwho="${k}"]`).click()); if (!$('#rbundle')) { clear(); return 0; } name(); },
    split: () => { const l = some(all('[data-rpick]').map((x) => x.dataset.rpick).filter((i) => R().spots[i].players.length > 1), 1); if (!l.length) return 0; open(l[0]); some(all('[data-rwho]').map((x) => x.dataset.rwho), 1 + rnd(3)).forEach((k) => $(`[data-rwho="${k}"]`).click()); $('#rout').click(); },
    back: () => { some(all('[data-rpick]').map((x) => x.dataset.rpick), 1 + rnd(2)).forEach((i) => $(`[data-rpick="${i}"]`).click()); if (!$('#rjoin')) { clear(); return 0; } return back(); },
    sell: () => { const l = some(all('[data-rpick]'), 1); if (!l.length) return 0; l[0].click(); $('#rsell').click(); $('#rsellyes').click(); }, remove: () => { const l = some(all('[data-rpick]'), 1); if (!l.length) return 0; l[0].click(); $('#rrem').click(); },
    undo: () => { if ($('#rmore[aria-expanded=false]')) $('#rmore').click(); const l = some(all('#rsold [data-rrow]'), 1); if (!l.length) return 0; l[0].click(); $('#rback').click(); } };
  const order = ['bundle', 'pick', 'split', 'split', 'back', 'back', 'sell', 'remove', 'undo', 'undo', 'undo'], log = [];
  for (let k = 0; k < steps; k++) { clear(); const a = order[rnd(order.length)], x = act[a](); if (x === 0) continue; did[a]++; log.push(a); const bad = x || wrong(); if (bad) return { did, bad: `${k} ${log.slice(-4)}: ${bad} ` + JSON.stringify(R().spots.map((s, i) => [i, s.name, s.state, s.into, s.from, s.whole])) }; }
  clear(); for (let k = 0; k < 60; k++) { if (act.undo() === 0) break; }
  for (let k = 0; k < 60; k++) { clear(); const i = all('[data-rpick]').map((x) => x.dataset.rpick).find((i) => { clear(); $(`[data-rpick="${i}"]`).click(); return $('#rjoin'); }); if (i == null) break; const bad = back() || wrong(); if (bad) return { did, bad: 'returning: ' + bad }; }
  clear(); return { did, bad: '' };
}"""


def test_for_sale(browser, base):
    """While a break sells, the spots for sale have a heading with Sort by, and one bar has Search and what acts on those selected (#236)."""
    if not BAR: return
    data = stand_ins(); at = lambda: pg.evaluate("document.activeElement.id || document.activeElement.dataset.rpick"); flat = lambda k: " ".join(pg.inner_text(k).split())
    top = lambda k: pg.evaluate("(k) => document.querySelector(k).getBoundingClientRect().top", k); end = lambda k: pg.evaluate("(k) => document.querySelector(k).getBoundingClientRect().bottom", k); near = lambda a, b: abs(a - b) < 1
    card = lambda i: f'[data-rpick="{i}"]'; cards = lambda: pg.locator("#list [data-rspot]").evaluate_all("l => l.map((x) => Number(x.dataset.rspot))")
    pg = open_page(browser, base, data, storage=selling())
    check(f"for sale: a heading with how many, and Sort by ({flat('#summary')})", flat("#summary").upper() == f"FOR SALE 21 SPOTS SORT BY {PRICE or 'Target'}".upper() and pg.get_by_role("heading", name="For sale", exact=True).count() == 1 and pg.get_attribute("#count", "aria-live") == "polite")
    check("for sale: with nothing selected the bar has Search alone, named for what it searches", pg.get_by_role("combobox", name="Search spots for sale", exact=True).is_visible() and pg.get_attribute("#q", "placeholder") == "Search" and pg.is_hidden("#rsel"))
    side = pg.inner_text("#rside"); pg.fill("#q", "player 1"); check(f"for sale: a search says how many of them ({flat('#count')})", flat("#count") == "11 of 21 spots" and len(cards()) == 11)
    check("for sale: and leaves Pending, Sold and the removed whole", pg.inner_text("#rside") == side and pg.locator("#rmore[aria-expanded=false]").count() == 1)
    # A selection the search hides stays selected, with its actions.
    pg.locator(card(1)).check(); pg.fill("#q", "gotham"); check("for sale: what a search hides stays selected", cards() == [2] and "Washington" in pg.inner_text("#rsel") and pg.is_visible("#rsell"))
    pg.fill("#q", "zzz"); check("for sale: with 0 found the heading stays", flat("#count") == "0 of 21 spots" and pg.is_visible("#rhead") and pg.is_visible("#rsell")); pg.click("#list [data-clear-all]")
    check("for sale: and the search can be cleared", pg.input_value("#q") == "" and len(cards()) == 21 and at() == "q"); pg.click("#rclear"); check("for sale: Clear leaves Search alone, and in focus", pg.is_hidden("#rsel") and at() == "q")
    pg.click("#sortbtn"); pg.click('.sortmenu [data-sort="name"]'); check("for sale: Sort by sorts them, and keeps the focus", cards()[0] == 2 and at() == "sortbtn" and flat("#sortbtn") == "A–Z"); pg.reload(); pg.wait_for_selector("#rfinish"); check("for sale: and is remembered", cards()[0] == 2); pg.click("#sortbtn"); pg.click('.sortmenu [data-sort="value"]')
    pg.click("#stream"); pg.evaluate("scrollTo(0, 0)"); check("for sale: in streamer mode, sorted by what's asked, with the Sold heading beside it", flat("#count") == "21 spots" and flat("#sortbtn") == (PRICE or "Asking") and near(top("#summary"), top("#rsold h2"))); pg.click("#stream")
    # By keyboard, and where the focus goes. The actions come before the spots, as they're seen, and Enter on a spot goes to them.
    pg.focus(card(0)); pg.keyboard.press("Enter"); check("for sale: Enter does nothing with nothing selected", at() == "0" and pg.is_hidden("#rsel"))
    pg.keyboard.press("Space"); check("for sale: ticked by keyboard, the spot keeps the focus", at() == "0" and pg.is_visible("#rsel")); pg.keyboard.press("Enter"); check("for sale: Enter goes to its actions", at() == "rsell" and pg.is_checked(card(0)))
    pg.focus("#q"); seen = []
    for _ in range(6): seen.append(at()); pg.keyboard.press("Tab")
    check(f"for sale: Tab goes as it's seen: Search, Clear, the actions, Sort by, the spots ({seen})", seen == ["q", "rclear", "rsell", "rrem", "sortbtn", "0"])
    gaps = pg.evaluate("() => { const n = document.querySelector('#rsel .ewhat').getBoundingClientRect(), c = document.querySelector('#rclear').getBoundingClientRect(), s = document.querySelector('#rsell').getBoundingClientRect(); return [Math.round(c.left - n.right), Math.round(s.left - c.right)]; }"); check(f"for sale: Clear is beside what's selected, and away from the actions ({gaps})", 0 <= gaps[0] <= 20 and gaps[1] > 100)
    pg.focus(card(0)); pg.keyboard.press("Space"); check("for sale: cleared by keyboard, the spot keeps the focus", at() == "0" and pg.is_hidden("#rsel"))
    pg.locator(card(0)).check(); pg.focus("#rsell"); pg.keyboard.press("Escape"); check("for sale: Escape clears what's selected", pg.is_hidden("#rsel") and at() == "q")
    other = open_page(browser, base, data, keep=pg.context); pg.locator(card(0)).check(); pg.click("#rsell"); other.locator(card(0)).check(); sale(other, "90"); pg.wait_for_function("document.querySelector('#count').textContent === '20 spots'")
    check("for sale: when another window sells the spot, the focus goes to Search", pg.is_hidden("#rsel") and at() == "q"); pg.context.close()

    tap = lambda i: (pg.evaluate("(k) => document.querySelector(k).click()", card(i)), pg.wait_for_timeout(80)); to = lambda i, y: (pg.evaluate("([k, y]) => scrollBy(0, document.querySelector(k).getBoundingClientRect().top - y)", [card(i), y]), pg.wait_for_timeout(80))
    for kind in ("team", "player"):
        for w in (1280, 900, 760, 601, 390, 320):
            pg = open_page(browser, base, data, w=w, storage=selling(kind)); pg.set_viewport_size({"width": w, "height": 800}); tag = f"for sale, {kind}, {w}px"; level = lambda: near(top("#summary"), top("#rsold h2"))
            # The actions come and go without moving the spots. Beside two columns nothing moves at all. On narrower screens the bar grows.
            where = lambda: (top(card(1)), top("#summary"), end("#toolbar"), pg.evaluate("scrollY")); held = slice(None) if w >= 900 else slice(2)
            was, beside = where(), level(); tap(1); now = where(); beside = beside and level(); tap(1); then = where()
            check(f"{tag}: the spot and the heading stay where they are as the actions come and go ({was}, {now}, {then})", all(near(a, b) and near(a, c) for a, b, c in zip(was[held], now[held], then[held])))
            if w >= 900: check(f"{tag}: the headings are level and as tall, with the actions and without them", beside and near(end("#summary") - top("#summary"), 44) and near(end("#rsold h2") - top("#rsold h2"), 44) and near(was[2] - top("#toolbar"), 60))
            to(16, 500); a = top(card(16)); tap(16); b = top(card(16)); tap(16); check(f"{tag}: and the spot far down the page ({a}, {b})", near(a, b) and near(a, top(card(16)))); tap(16)
            box = {k: (top(k), end(k)) for k in ("#toolbar", "#q", "#rsel", "#summary")}; check(f"{tag}: the bar stays in view, whole, and the heading scrolls away ({box})", near(box["#toolbar"][0], 0) and box["#q"][0] >= 0 and box["#rsel"][1] <= box["#toolbar"][1] and box["#summary"][1] < 0 and (box["#rsel"][0] >= box["#q"][1]) == (w < 900))
            stick = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#rcols')).getPropertyValue('--stick-h'))"); check(f"{tag}: what's scrolled into view stops under it ({stick})", abs(stick - box["#toolbar"][1] - 8) < 1.5); tap(16)
            to(16, end("#toolbar") + 5); tap(16); check(f"{tag}: a spot right under the bar comes out from under it", top(card(16)) >= end("#toolbar")); tap(16)
            pg.evaluate("scrollTo(0, 0)"); [pg.locator(card(i)).check() for i in (0, 1)]
            fits = "() => { scrollTo(0, 0); const b = document.querySelector('#rcols').getBoundingClientRect(), l = [...document.querySelectorAll('#rhead, #count, #sortbtn, .toolbar .search, #rsel > *')].filter((x) => x.offsetParent).map((x) => x.getBoundingClientRect()); return document.documentElement.scrollWidth <= innerWidth && l.every((x, i) => x.left >= b.left && x.right <= b.right && l.slice(i + 1).every((y) => x.right <= y.left + 1 || y.right <= x.left + 1 || x.bottom <= y.top + 1 || y.bottom <= x.top + 1)); }"
            ok = [pg.evaluate(fits)]; pg.click("#rsell"); ok.append(pg.evaluate(fits)); pg.click("#rsellno"); pg.click("#rbundle"); ok.append(pg.evaluate(fits)); CANCELS and ok.append(top("#rnameno") == top("#rname")); pg.keyboard.press("Escape"); pg.fill("#q", "player"); ok.append(pg.evaluate(fits)); pg.fill("#q", "")
            check(f"{tag}: the bar and the actions fit, with long names ({ok})", all(ok))
            if w <= 600:
                tall = pg.evaluate("[...document.querySelectorAll(':is(#toolbar, #summary) :is(button, #q)')].filter((x) => x.offsetParent).every((x) => x.getBoundingClientRect().height >= 44)"); tops = [top(k) for k in ("#breakbar", "#rmoney", "#toolbar", "#rsel", "#summary", "#list", "#rsold")]; check(f"{tag}: controls are 44px, and the parts are in order", tall and tops == sorted(tops))
            pg.context.close()
    # On a narrow screen, a double click where the bar grows or shrinks does one thing.
    pg = open_page(browser, base, data, w=700, storage=selling()); pg.evaluate("scrollTo(0, 900)"); pg.wait_for_timeout(60); pg.locator(card(16)).check(); pg.dblclick("#rclear"); check("for sale: a double click on Clear selects nothing under it", pg.locator("#list .ck:checked").count() == 0 and pg.is_hidden("#rsel"))
    # An opened sale's fields stop under the bar.
    pg.evaluate("scrollTo(0, 0)"); pg.locator(card(0)).check(); pg.locator("#rsold .rrow").last.click(); pg.evaluate("scrollBy(0, document.querySelector('#rpend').getBoundingClientRect().top - 20)"); pg.wait_for_timeout(80); pg.evaluate("document.querySelector('#rpend').click()"); pg.wait_for_timeout(80)
    check("for sale: an opened sale comes into view under the bar", top("#rpend") >= end("#toolbar") and at() == "rpend"); pg.click("#rdone"); pg.evaluate("scrollTo(0, 0)")
    # A spot's page, and back. Then the last ones are removed.
    pg.click('[data-toggle="r1"]'); pg.click('#list .tpanel [data-gvopen^="spot:"]'); pg.wait_for_selector("#gv:visible"); gone = pg.is_hidden("#toolbar"); pg.click("#gvback"); pg.wait_for_selector("#rhead:visible")
    check("for sale: a spot's page has no Search, and what's selected is there after it", gone and pg.is_visible("#rsell") and pg.locator("#sortbtn").count() == 1); pg.context.close()
    pg = open_page(browser, base, data, storage=selling(n=7)); [pg.locator(card(i)).check() for i in (0, 1, 2, 6)]; pg.click("#rrem")
    check("for sale: with nothing left the heading stays, at 0 spots", flat("#count") == "0 spots" and pg.is_hidden("#rsel") and pg.inner_text("#list") == "" and at() == "q")
    pg.click("#rfinish"); pg.wait_for_selector(".rdoc"); check("for sale: a finished break has neither", pg.is_hidden("#toolbar") and pg.is_hidden("#summary") and pg.is_hidden("#rmoney"))
    # With the Whatnot extension, its panel is level with the heading, and on a phone it's under the money.
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}); ctx.add_init_script(STAND_IN); wn = pg; pg = open_page(browser, base, data, keep=ctx, storage=selling()); pg.wait_for_selector("#wshow"); pg.locator(card(0)).check(); pg.evaluate("scrollTo(0, 0)"); wide = near(top("#rsync"), top("#summary")) and end("#rsync") <= top("#rsold") + 1
    pg.set_viewport_size({"width": 390, "height": 900}); pg.wait_for_timeout(80); tops = [top(k) for k in ("#rmoney", "#rsync", "#toolbar", "#summary", "#rsold")]; check("for sale: the Whatnot panel is beside the heading, and on a phone under the money", wide and tops == sorted(tops)); ctx.close(); pg = wn
    # Setup and the editor keep their own.
    pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); check("for sale: not in the editor", pg.is_hidden("#rhead") and pg.is_visible("#toolbar #q") and pg.is_visible("#viewbar #sortbtn")); pg.click("#esave"); check("for sale: nor in a break being set up", pg.is_hidden("#rhead") and pg.is_visible("#count") and pg.get_attribute("#q", "aria-label") == "Search players or teams"); pg.context.close()


def test_pending(browser, base):
    """Sales whose payment is still to come: a list and a part of the bar of their own."""
    pg = open_page(browser, base, stand_ins()); new_break(pg, "Owed", ("Prizm Black Hobby", 6, 150)); pg.click("#bedit"); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    spots = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    heads = lambda: [" ".join(x.split()) for x in pg.locator("#rsold h2").all_text_contents()]
    width = lambda k: pg.evaluate("(k) => { const x = document.querySelector('.rfill ' + k); return x ? x.getBoundingClientRect().width / x.parentNode.getBoundingClientRect().width : 0; }", k)
    row = lambda n: pg.locator("#rsold .rrow", has_text=n); s = spots(); n = len(s); sell(pg, 0, "100.10"); sell(pg, 1, "50.20"); full = width(".got"); top = pg.text_content(".rbig b"), pg.text_content(".rbig span")
    check("pending: a sale starts as paid", len(heads()) == 1 and pg.locator(".wait").count() == 0 and pg.locator("#rpend").count() == 0)
    row(s[1]["name"]).click(); check("pending: a checkbox with that label, beside Fees and like it", pg.get_by_role("checkbox", name="Pending", exact=True).count() == 1 and not pg.is_checked("#rpend") and pg.evaluate("() => { const [a, b] = ['#rsoldfee', '#rpend'].map((x) => document.querySelector(x).closest('label').getBoundingClientRect()); return a.top === b.top && a.right < b.left && a.height === b.height && b.height >= 44; }") and pg.locator(".redit .bbtn").all_text_contents() == ["Return", "Done"]); pg.click("#rpend")
    check(f"pending: it has a list of its own, with what's owed ({heads()})", heads()[0].startswith("Pending 1 spot") and heads()[0].endswith("$50.20") and heads()[1] == "Sold 1 spot$100.10" and pg.locator("#rsold ul").first.locator(".rrow").count() == 1 and s[1]["name"] in pg.locator("#rsold ul").first.inner_text())
    check("pending: the spot stays open, with the checkbox ticked and in focus", pg.is_checked("#rpend") and pg.evaluate("document.activeElement.id") == "rpend" and spots()[1]["pending"] is True)
    pg.keyboard.press("Space"); off = not pg.is_checked("#rpend") and len(heads()) == 1 and "pending" not in spots()[1] and pg.evaluate("document.activeElement.id") == "rpend"
    pg.keyboard.press("Space"); check("pending: Space clears it and ticks it again, in focus each time", off and pg.is_checked("#rpend") and len(heads()) == 2 and spots()[1]["pending"] is True and pg.evaluate("document.activeElement.id") == "rpend")
    pg.fill("#rnotein", "Sam"); pg.fill("#rsoldfor", ""); pg.click("#rpend"); kept = pg.input_value("#rsoldfor"), pg.input_value("#rnotein"); pg.click("#rsoldfee"); pg.click("#rsoldfee"); check(f"pending: a price being typed and a note stay as they are ({kept})", kept == ("", "Sam") == (pg.input_value("#rsoldfor"), pg.input_value("#rnotein")) and spots()[1]["price"] == 50.2 and spots()[1]["note"] == "Sam")
    pg.fill("#rsoldfor", "50.20"); pg.fill("#rnotein", ""); pg.locator(".redit label", has_text="Pending").click(); check("pending: its label ticks it too", pg.is_checked("#rpend") and pg.evaluate("document.activeElement.id") == "rpend")
    check("pending: the number at the top is every sale, and so is over or under", (pg.text_content(".rbig b"), pg.text_content(".rbig span")) == top == ("$150.30", top[1]) and pg.locator(".rbig small").evaluate("(x) => x.offsetWidth") <= 1)
    check("pending: the bar is as full as before, part of it orange", abs(width(".got") + width(".wait") - full) < 0.005 and abs(width(".wait") / full - 50.2 / 150.3) < 0.01 and all(pg.evaluate("(k) => getComputedStyle(document.querySelector(k)).backgroundColor", k) == "rgb(184, 90, 34)" for k in (".rfill .wait", "#rsold h2.wait")))
    fits = lambda: pg.evaluate("() => { const b = document.querySelector('.redit').getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.redit :is(.bbtn, .rfee)')].every((x) => x.getBoundingClientRect().right <= b.right - 15); }")
    pg.add_style_tag(content=".redit * { font-family: 'DejaVu Sans', Verdana, sans-serif !important; }")  # wider than its own fonts, which may not load
    settle = lambda: pg.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
    for w in (320, 900, 1100): pg.set_viewport_size({"width": w, "height": 800}); settle(); paid = fits(); pg.click("#rpend"); settle(); check(f"pending: its checkboxes and buttons stay inside at {w}px, either way, in a wide font", paid and fits()); pg.click("#rpend")
    pg.reload(); pg.wait_for_selector("#rfinish"); check("pending: kept after a reload", heads()[0].startswith("Pending 1 spot"))
    pg.click("#row-breaks"); pg.wait_for_selector(ENTRY); said = pg.text_content(ENTRY); check(f"pending: the Active list says so ({said})", ("1 sold1 pending · $50.20" if INDEX else f"1 of {n} sold · 1 pending") in said and ("$150.30" in said and "$100.10" not in said and (INDEX or "$50.20" not in said) if PLAIN else "$100.10 collected · $50.20 pending" in said) and ("Sales $150.30 (Collected $100.10, Pending $50.20), " if PLAIN else "Collected $100.10, Pending $50.20") in pg.get_attribute(".bprog", "aria-label") and pg.locator(".bprog .wait").count() == 1); pg.locator(OPENS).click(); pg.wait_for_selector("#rfinish")
    row(s[0]["name"]).click(); pg.click("#rpend"); check(f"pending: with every sale pending, Sold is $0 and the top stays ({heads()})", heads()[1] == "Sold 0 spots$0" and (pg.text_content(".rbig b"), pg.text_content(".rbig span")) == top); pg.click("#rpend")
    check("pending: clearing it moves it back", heads()[0].startswith("Pending 1 spot") and "pending" not in spots()[0] and not pg.is_checked("#rpend")); pg.click("#rdone")
    row(s[1]["name"]).click(); pg.click("#rback"); check("pending: Return clears it", "pending" not in spots()[1] and len(heads()) == 1); sell(pg, 1, 60); check("pending: the next sale of that spot is paid", len(heads()) == 1)
    for i in (2, 3): pg.locator(f'[data-rpick="{i}"]').check()
    if JOINS: pg.click("#rbundle"); pg.fill("#rname", "Duo"); pg.click("#rcreate"); sale(pg, "80"); pg.click("#rsold .rrow:has-text('Duo')")
    else: pg.fill("#rprice", "80"); pg.click("#rbundle"); pg.click(".rrow.many")
    pg.click("#rpend"); check(f"pending: a bundle is pending as one ({heads()})", heads()[0].startswith("Pending 1 spot" if JOINS else "Pending 2 spots") and heads()[0].endswith("$80") and [x["name"] for x in spots() if x.get("pending")] == (["Duo"] if JOINS else [x["name"] for x in s[2:4]]))
    pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector(".rdoc"); text = pg.text_content(".rsheet"); check(f"pending: the record counts the sales, and marks those ({text})", f"Sales {3 if JOINS else 4} spots $80 pending$240.10" in text and pg.locator(".rspots small", has_text="Pending").count() == (1 if JOINS else 2))
    pg.context.close()

    # A sale of two spots in one entry, as a Whatnot order makes, and a list longer than the window.
    pg = open_page(browser, base, stand_ins()); new_break(pg, "Order", ("Prizm Black Hobby", 6, 150)); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); n = len(spots())
    pg.evaluate("""() => { const all = JSON.parse(localStorage.getItem('cl:runs')); all.sets.mix.list[0].spots.forEach((x, i) => Object.assign(x, { state: 'sold', price: 30, at: 1000 - i }, i < 2 ? { bundle: 'two' } : { pending: true })); localStorage.setItem('cl:runs', JSON.stringify(all)); }"""); pg.reload(); pg.wait_for_selector("#rfinish")
    first = lambda: [x.get("pending", False) for x in spots()[:2]]; pg.click(".rrow.many"); pg.locator("#rpend").focus(); one = pg.locator("#rpend").count() == 1 and not pg.is_checked("#rpend"); pg.keyboard.press("Space"); ticked = first(), pg.is_checked("#rpend"), heads()[0], pg.locator("#rsold ul").first.locator(".rrow.many").count()
    pg.keyboard.press("Space"); check(f"pending: one checkbox sets every spot of an order, and clears them ({ticked})", one and ticked[:2] == ([True, True], True) and ticked[2].startswith(f"Pending {n} spots") and ticked[3] == 1 and first() == [False, False] and heads()[1].startswith("Sold 2 spots") and not any("pending" in x for x in spots()[:2]))
    for w, h in ((1280, 420), (390, 640), (320, 640)):
        pg.set_viewport_size({"width": w, "height": h}); settle(); seen = []
        for _ in range(2):
            pg.locator("#rpend").focus(); pg.keyboard.press("Space"); settle()
            seen.append(pg.evaluate("() => { const x = document.querySelector('#rpend'), seen = (y) => { const b = y.getBoundingClientRect(), at = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!at && y.contains(at); }; return document.activeElement === x && seen(x) && seen(document.querySelector('#rsold li.on .rrow')); }"))
        check(f"pending: the sale is in view in either list at {w}px ({seen})", seen == [True, True])
    pg.context.close()


def test_streamer(browser, base):
    """Streamer mode: asking and sold prices only, in one window."""
    pg = open_page(browser, base, stand_ins(), w=1280); new_break(pg, "On air", ("Prizm Black Hobby", 6, 150))
    check("streamer: a break being set up has no button", not pg.locator("#stream").is_visible())
    pg.click("#bedit"); pg.fill("#goal", "180"); pg.fill("#fee", "11.5"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    spots = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    s = spots(); n = len(s); big = max(range(n), key=lambda i: len(s[i]["players"])); a, b, c = [i for i in range(n) if i != big][:3]
    sell(pg, a, 61); sell(pg, b, 47); pg.locator("#rsold .rrow", has_text=s[b]["name"]).click(); pg.fill("#rnotein", "Secret buyer"); pg.click("#rpend"); pg.click("#rdone")
    pg.locator(f'[data-rpick="{c}"]').check(); pg.click("#rrem")
    b2 = pg.locator("#stream"); tall = lambda: pg.evaluate("document.documentElement.scrollHeight")
    check("streamer: the button is in the footer while a break sells, 44px and named", b2.is_visible() and b2.get_attribute("aria-label") == "Streamer mode" and b2.get_attribute("aria-pressed") == "false" and b2.bounding_box()["width"] == 44)
    ask = lambda i: math.floor(s[i]["base"] * 1.2 + 0.5); text = lambda: " ".join(pg.inner_text("body").split()) + " " + " ".join(pg.locator("[aria-label]").evaluate_all("(x) => x.map((y) => y.getAttribute('aria-label'))"))
    def private(where, also=()):
        """Words and amounts that only the seller sees."""
        t = text(); bad = [w for w in ("Target", "Break even", "over", "under", "Secret", "unsold", "Pending", "pending", "Profit", "Costs", "collected", *also) if re.search(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", t, re.I)]
        bad += [f"${x['base']}" for i, x in enumerate(s) if re.search(rf"\${x['base']}(?![\d.,])", t) and x["base"] not in [ask(k) for k in range(n)] + [61, 47]]
        check(f"streamer: {where} has nothing private ({bad})", not bad)
    b2.click(); check("streamer: pressed, and in focus", b2.get_attribute("aria-pressed") == "true" and pg.evaluate("document.activeElement.id") == "stream")
    private("a break being sold", ("$1,220", "$1,017")); check("streamer: the cards have the price alone", "asking" not in pg.inner_text("#list").lower())
    heads = [" ".join(x.split()) for x in pg.locator("#rsold h2").all_text_contents()]; rows = [" ".join(x.split()) for x in pg.locator("#rsold .rrow").all_inner_texts()]
    check(f"streamer: one Sold list, latest first, with prices ({heads}, {rows})", heads == ["Sold 2 spots"] and rows == [f"{s[b]['name']} $47", f"{s[a]['name']} $61"])
    check("streamer: Duplicate and New break are away, Export and Delete stay", [pg.locator(x).is_visible() for x in ("#bcopy", "#bnew", "#bexport", "#bdelete")] == [False, False, True, True])
    check(f"streamer: sorted by {PRICE or 'Asking'}", (PRICE or "Asking") in pg.inner_text("#viewbar"))
    pg.locator(f'#list [data-toggle="r{big}"]').first.click(); parts = dollars(pg.inner_text("#list .tpanel"))
    check(f"streamer: the players' prices add up to the spot's ({parts}, {ask(big)})", len(parts) == len(s[big]["players"]) and abs(sum(parts) - ask(big)) < 0.01)
    pg.locator("#list .tpanel [data-rwho]").first.check(); check("streamer: a player selected has an asking price", pg.inner_text("#rsel .ewhat small") == f"Asking ${parts[0]:g}"); private("a spot opened, with a player selected"); pg.click("#rclear")
    pg.locator("#list .tpanel .vopen, #list .tpanel h3 button").first.click(); pg.wait_for_selector("#gv"); private("a spot's page"); pg.click("#gv .back") if pg.locator("#gv .back").is_visible() else pg.go_back(); pg.wait_for_selector("#rfinish")

    # Selling, and what's in the Sold list, work as before.
    pg.locator(f'[data-rpick="{big}"]').check(); private("a spot selected"); sale(pg, "90"); check("streamer: a spot is sold", spots()[big]["price"] == 90)
    pg.locator("#rsold .rrow", has_text=s[b]["name"]).click(); check("streamer: a sale opens on its price, without its note", pg.evaluate("document.activeElement.id") == "rsoldfor" and pg.locator("#rnotein").count() == 0 and pg.is_checked("#rpend"))
    for on in (False, True): pg.locator("#rpend").focus(); pg.keyboard.press("Space"); check(f"streamer: Pending {'ticked' if on else 'cleared'} in the one list, still open and in focus", pg.is_checked("#rpend") is on and spots()[b].get("pending", False) is on and pg.locator("#rsold h2").count() == 1 and pg.evaluate("document.activeElement.id") == "rpend")
    pg.fill("#rsoldfor", "50"); pg.click("#rdone"); check("streamer: its price is changed, and the note kept", spots()[b]["price"] == 50 and spots()[b]["note"] == "Secret buyer")

    # The mode is this window's.
    other = pg.context.new_page(); other.add_init_script(RELOADED if INDEX else ""); other.route("**/api/docs/**", lambda r: r.abort()); other.route("**/fonts.g*/**", lambda r: r.abort()); other.goto(pg.url); other.wait_for_selector("#rfinish")
    check("streamer: another window has every number", other.get_attribute("#stream", "aria-pressed") == "false" and "Target" in other.inner_text("#rmoney") and (PLAIN or "Secret buyer" in other.inner_text("#rsold"))); other.close()
    pg.reload(); pg.wait_for_selector("#rfinish"); check("streamer: kept after a reload", pg.get_attribute("#stream", "aria-pressed") == "true"); private("a reloaded page", ("$1,220", "$1,017"))
    for w in (320, 390, 1280):
        pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(80); box = b2.bounding_box()
        check(f"streamer: fits at {w}px", pg.evaluate("document.documentElement.scrollWidth <= innerWidth") and box["x"] + box["width"] <= w)

    # The lists, and a finished break.
    pg.click("#row-breaks"); pg.wait_for_selector(ENTRY); private("the Active list", ("Total", "$1,220")); check("streamer: the list has how many are sold", f"3 of {n} sold" in pg.inner_text("#blists") and pg.locator("#bimport, .bprog").count() == 0)
    pg.locator(OPENS).click(); pg.wait_for_selector("#rfinish"); pg.click("#rfinish"); pg.click("#rfinishyes") if pg.locator("#rfinishyes").count() else None; pg.wait_for_selector(".rdoc")
    private("a finished break", ("Fees", "Total", "Cost")); check("streamer: a finished break has its sold spots and prices", sorted(dollars(pg.inner_text(".rdoc table"))) == [50, 61, 90])
    pg.click("#stream"); check("streamer: off, the record is whole", "Profit" in pg.inner_text(".rdoc") and pg.locator("#bnew").is_visible() and pg.locator("#bcopy").is_visible())

    # A break being set up gives way to the list, which leaves it out.
    new_break(pg, "Next week", ("Prizm Black Hobby", 1, 100)); pg.click("#row-breaks"); pg.wait_for_selector(ENTRY); pg.click("#stream"); check("streamer: breaks being set up aren't listed", "Next week" not in pg.inner_text("main") and ("Dry" in pg.inner_text("#blists") or INDEX or "0 breaks" in pg.inner_text("#blists")) and pg.locator("[data-box]").count() == 0)
    pg.reload(); pg.wait_for_selector("#stream:visible"); check("streamer: after a reload too", "Next week" not in pg.inner_text("body") and pg.locator("#blists").is_visible())
    pg.click("#stream"); check("streamer: and are back when it's off", "Next week" in pg.inner_text("#blists"))

    # A player break's table.
    pg.click("#bnew"); pg.click('[data-btype="player"]'); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "180"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish"); pg.click("#stream")
    heads = [x.strip() for x in pg.locator("#list thead th").all_inner_texts()]; cells = pg.locator("#list tbody tr").first.locator("td, th").count(); check(f"streamer: a player break has its asking prices alone ({heads}, {cells})", [x.lower() for x in heads] == ["spot", "players", "asking"] and cells == 4 and "target" not in pg.inner_text("main").lower()); pg.context.close()


def test_own_spot(browser, base):
    """Players taken out of a spot while the break sells."""
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.fill("#goal", "100"); pg.fill("#fee", "10"); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    spots = lambda: json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]
    first = spots(); i = next(k for k, s in enumerate(first) if len(s["players"]) > 2); team = first[i]; rest = [s for k, s in enumerate(first) if k != i]
    names = [p[0] for p in team["players"]]; total = sum(s["base"] for s in first); bar = lambda: pg.inner_text("#rsel")
    who = lambda *ks: [pg.locator(f'[data-rwho="{i}:{k}"]').check() for k in ks]; open_ = lambda: pg.click(f'[data-rspot="{i}"] .tmore')
    open_(); who(0); check(f"own spot: offered for one player ({bar()})", pg.text_content("#rout") == ("Split" if PLAIN else "Own spot") and names[0] in bar() and pg.locator("#rsell").count() == 0 and "1 selected" in pg.inner_text(f'[data-rspot="{i}"]'))
    pg.locator('[data-rpick]').nth(0).check(); check("own spot: selecting a spot lets go of the players", pg.locator("#rout").count() == 0 and pg.locator("[data-rwho]:checked").count() == 0)
    who(0); pg.click("#rout"); s = spots(); new = s[-1]
    check(f"own spot: she has one, and the rest is Others ({s[i]['name']}, {new['name']})", new["name"] == names[0] and s[i]["name"] == team["name"] + " - Others" and [p[0] for p in s[i]["players"]] == names[1:])
    check("own spot: the target is split, and no other price moves", new["base"] + s[i]["base"] == team["base"] and abs(new["base"] - team["players"][0][1]) <= 1 and [x for k, x in enumerate(s[:-1]) if k != i] == rest)
    order = pg.locator("#list [data-rspot]").evaluate_all("l => l.map((x) => Number(x.dataset.rspot))"); check(f"own spot: it's beside the spot it left ({order})", order.index(len(s) - 1) == order.index(i) + 1)
    check("own spot: it's selected, ready for a price", pg.locator(f'[data-rpick="{len(s) - 1}"]').is_checked() and pg.evaluate("document.activeElement.id") == ("rsell" if ASKS else "rprice"))
    sale(pg, "77"); check("own spot: it sells by itself", spots()[-1]["price"] == 77 and spots()[i]["state"] == "open")
    pg.reload(); pg.wait_for_selector("#rfinish"); check("own spot: still there after a reload", spots()[-1]["from"] == i and pg.locator("#rsold .rrow").count() == 1)
    pg.click("#rsold .rrow"); pg.click("#rback"); pg.locator(f'[data-rpick="{len(s) - 1}"]').check(); pg.click("#rjoin"); back = spots()
    check(f"own spot: Put back returns her ({back[i]['name']})", len(back) == len(first) and back[i]["name"] == team["name"] and back[i]["base"] == team["base"] and sorted(p[0] for p in back[i]["players"]) == sorted(names) and "whole" not in back[i])
    open_(); who(*range(len(names))); check("own spot: Spot for each, for several", pg.text_content("#rout") == ("Split" if PLAIN else "Spot for each")); pg.click("#rout"); s = spots()
    check("own spot: every player picked leaves a spot for each and no Others", len(s) == len(first) + len(names) - 1 and sorted(x["name"] for x in [s[i], *s[len(first):]]) == sorted(names) and sum(x["base"] for x in s) == total and pg.locator("[data-rpick]:checked").count() == len(names))
    fits = """() => { const b = document.querySelector('#toolbar').getBoundingClientRect(), l = [...document.querySelectorAll('#rsel > *')].map((x) => x.getBoundingClientRect());
        return document.querySelector('#rsel .ewhat').clientWidth > 90 && l.every((x, i) => x.left >= b.left && x.right <= b.right && l.slice(i + 1).every((y) => x.right <= y.left + 1 || y.right <= x.left + 1 || x.bottom <= y.top + 1 || y.bottom <= x.top + 1)); }"""
    pg.locator(f'[data-rpick="{i}"]').uncheck(); check("own spot: Put back is there with Bundle", pg.is_visible("#rjoin") and pg.is_visible("#rbundle"))
    for w in (1280, 1100, 1001, 920, 768, 620, 320):
        pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(60); check(f"own spot: with several selected, the bar has room for it all at {w}px", pg.evaluate(fits))
    pg.set_viewport_size({"width": 320, "height": 800}); check("own spot: the bar fits a phone", pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    pg.click("#rclear"); kids = list(range(len(first), len(s)))
    for k in kids[:1]: pg.locator(f'[data-rpick="{k}"]').check()
    pg.click("#rjoin"); s = spots(); check(f"own spot: one of several goes back, and the others keep their places ({[x['name'] for x in s]})", sum(x["base"] for x in s) == total and s[i]["name"].endswith("- Others") and all(x["from"] == i for x in s[len(first):]) and len(s[i]["players"]) == 2)
    pg.locator(f'[data-rpick="{i}"]').check(); sale(pg); pg.locator(f'[data-rpick="{len(first)}"]').check(); check("own spot: Put back waits until the spot she left is for sale", pg.locator("#rjoin").count() == 0)
    pg.click("#rfinish"); pg.click("#rfinishyes"); check("own spot: the record lists it", s[len(first)]["name"] in pg.text_content(".rspots")); pg.context.close()


def test_costs(browser, base):
    """Every cost is the same in every version: a change to the shared files must not move one unnoticed."""
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Crown Royale Hobby Box", 4, 110); pg.click("#esave"); pg.wait_for_timeout(150)
    want = {"Kansas City Current": 415, "Gotham FC": 283, "Washington Spirit": 276, "Angel City FC": 263, "Portland Thorns FC": 71, "Houston Dash": 32}
    check(f"costs: a saved break's are as they were {costs(pg)}", costs(pg) == want)
    pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    run = lambda: {s["name"]: s["base"] for s in json.loads(pg.evaluate("() => localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]["spots"]}
    check("costs: a running break's too", run() == want)
    pg.click("#rfinish"); pg.wait_for_timeout(200); check("costs: and a finished one's", run() == want); pg.context.close()


def test_headings(browser, base):
    """On a spot's page an open section's heading stays at the top while its cards scroll by."""
    for w in (1200, 320):
        pg = open_page(browser, base, stand_ins(), w=w); pg.set_viewport_size({"width": w, "height": 420})
        pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Crown Royale Hobby Box", 4, 110); pg.click("#esave"); pg.wait_for_timeout(150)
        pg.locator("#list [data-toggle]").first.click(); pg.locator("[data-gvopen]").first.click(); pg.wait_for_selector("#gv .group")
        pg.evaluate("() => scrollTo(0, document.querySelector('#gv .group').getBoundingClientRect().top + scrollY + 70)")
        # The page hears that the list's toolbar is gone a frame or two after it opens, and until then keeps room for it.
        top = "document.querySelector('#gv .group [data-gkey]').getBoundingClientRect().top"
        try: pg.wait_for_function(f"() => {top} >= 0 && {top} < 40", timeout=3000)
        except Exception: pass
        got = pg.evaluate(top)
        check(f"spot page, {w}px: its section's heading stays in view ({got})", 0 <= got < 40 and pg.evaluate("document.documentElement.scrollWidth <= innerWidth")); pg.context.close()


MENU_KEYS = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.breakmenu [data-key]')].map((x) => x.dataset.key)")


def test_row(browser, base):
    """The row of products on Break, as a visitor sees it, and as the owner does once a checklist's link has marked the browser."""
    if not ROW: return
    data = stand_ins(); pg = open_page(browser, base, data, w=1100); row = lambda: pg.evaluate("() => [...document.querySelectorAll('.nrow .prod, .nrow .custbtn, .rswin')].filter((x) => x.offsetParent).map((x) => x.id)")
    check(f"row: Checklists, Breaks, and the tools, with no switch ({row()})", row() == ["row-checklists", "row-breaks", "lgbtn"] and pg.get_attribute("#row-breaks", "aria-current") == "true")
    check("row: with no breaks, New break is beside the title", pg.is_visible("#bnew") and not pg.is_visible(".navtabs"))
    new_break(pg, "One", ("Prizm Black Hobby", 6, 150)); check("row: a break has no row of tabs, and its boxes are the links", not pg.is_visible(".navtabs") and pg.locator(f"{COSTS} a").count() == 1)
    if BRAND: check(f"title: the break that's open ({pg.title()})", pg.title() == "One · BRT" + DEV_TITLE)
    pg.click("#row-breaks"); check("row: Breaks shows the list", pg.is_visible("#blists") and (INDEX or pg.is_visible("#tab-active")) and pg.evaluate("document.activeElement.id") == ("blists" if INDEX else "tab-active"))
    if BRAND: check("title: the list of them", pg.title() == "Breaks · BRT" + DEV_TITLE)
    pg.go_back(); pg.wait_for_timeout(100); check("row: and Back returns to the break", pg.is_visible("#bedit") and not pg.is_visible("#blists"))
    pg.click("#bedit"); pg.click("#row-breaks"); check("row: an edit with nothing to lose is left for the list", pg.is_visible("#blists")); pg.go_back(); pg.wait_for_timeout(100)
    pg.click("#bedit"); pg.fill("#bnamein", "Changed"); pg.click("#row-breaks"); check("row: one with changes asks first", pg.is_visible("#ediscard") and not pg.is_visible("#blists") and pg.input_value("#bnamein") == "Changed")
    pg.click("#ediscard"); pg.click("#lgbtn"); check("row: ? opens the icons", pg.is_visible("#legend")); pg.keyboard.press("Escape")
    pg.click("#bmenu"); check(f"menu: what it ends with, and no switch ({[x for x in MENU_KEYS(pg)]})", MENU_KEYS(pg)[1:] == ["active"] if INDEX else MENU_KEYS(pg)[-2:] == ["active", "finished"] if ICONS else [x for x in MENU_KEYS(pg) if x != "spots"][-3:] == ["new", "copy", "export"]); pg.keyboard.press("Escape")
    out = export_code(pg); check("export: closing the code returns the focus to its button", out.startswith("BK3:") and pg.evaluate("document.activeElement.id") == ("bexport" if ICONS else "bmenu"))
    pg.click("#row-breaks"); pg.click("#bimport"); check("import: on the list of breaks, in a box with the focus", pg.evaluate("document.activeElement.id") == "ctboxin" and pg.text_content("#ctdtitle") == "Import")
    pg.keyboard.press("Escape"); check("import: leaving it returns the focus", pg.evaluate("document.activeElement.id") == "bimport")
    if not INDEX: pg.click("#tab-finished"); check("import: with no breaks too", pg.is_visible("#bimport") and "0 breaks" in pg.text_content("#blists"))
    pg.context.close()
    # The owner's browser.
    pg = open_page(browser, base, data, w=1100, tail="#owner"); there = lambda q: pg.get_attribute(q, "href") if FOLDER == "break/dev" else pg.get_attribute(q, "href").split("#")[0]
    check(f"row, the owner: the switch, and the address without the mark ({row()}, {pg.url})", "#" not in pg.url and pg.locator(".rswin [aria-current]").text_content() == ("Dev" if FOLDER == "break/dev" else "Live") and there(".rswin a").endswith("/break/" if FOLDER == "break/dev" else "/break/dev/") and there("#row-checklists").endswith("/checklists/dev/" if FOLDER == "break/dev" else "/checklists/"))
    pg.reload(); pg.wait_for_selector("#bnew"); check("row, the owner: and next time, without it", pg.is_visible(".rswin"))
    pg.set_viewport_size({"width": 390, "height": 800}); new_break(pg, "One", ("Prizm Black Hobby", 6, 150)); pg.click("#bmenu")
    check("row, the owner on a phone: the switch is last in the menu", pg.evaluate("() => [...document.querySelectorAll('.breakmenu .mi')].map((x) => x.textContent).slice(-2)") == ["Live", "Dev"]); pg.context.close()
    pg = open_page(browser, base, data, w=320); check("row, 320px: with no breaks, New break stays", pg.is_visible("#bnew")); new_break(pg, "One", ("Prizm Black Hobby", 6, 150))
    check("row, 320px: it fits, and New break is in the menu", not pg.is_visible("#bnew") and pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")); pg.click("#bmenu"); check("row, 320px: there it is", pg.is_visible('.breakmenu [data-key="new"]')); pg.context.close()


def test_moved_player(browser, base):
    data = stand_ins(); d = data[TWO]
    solo = next(i for i, p in enumerate(d["Cards"]["Players"]) if len([x for x in p if x != "L"]) == 1 and " / " not in str(d["Cards"]["Team"][i]))
    pid = [x for x in d["Cards"]["Players"][solo] if x != "L"][0]; name = d["Players"]["Player_Name"][d["Players"]["id"].index(pid)]
    was = d["Cards"]["Team"][solo]; now = next(t for t in d["Cards"]["Team"] if t and " / " not in t and t != was)
    for i, p in enumerate(d["Cards"]["Players"]):
        if [x for x in p if x != "L"] == [pid]:
            d["Cards"]["Team"][i] = now
    where = "(n) => [...document.querySelectorAll('#list .tpanel .tp, #list .sub')].some((r) => r.textContent.includes(n))"
    for text, team in (("Prizm Black Hobby", was), ("Crown Royale Hobby Box", now)):
        pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, text, 1, 100); pg.click("#esave")
        pg.click(f'#list [data-toggle="{team}"]')
        check(f"moved player: in a {text} break {name} is under {team}", pg.evaluate(where, name)); pg.context.close()


def test_codes(browser, base):
    data = stand_ins(); pg = open_page(browser, base, data)
    import_code(pg, code("BK2:", [{"d": TWO, "n": "Crown Royale", "b": [{"n": "From Grist", "t": "team", "b": [["hobby box", 3, 100]], "s": []}]}]))
    check("import: a set's own break finds its box here", "From Grist" in pg.text_content("#bmenu") and "300" in pg.text_content("#btotal"))
    out = export_code(pg)
    other = open_page(browser, base, data); import_code(other, out)
    check("export: a BK3: code opens in another browser", out.startswith("BK3:") and costs(other) == costs(pg) and sum(costs(other).values()) == 300)
    run = {"id": "r1", "breakId": "", "name": "Old run", "set": "Crown Royale", "boxes": "3 × Hobby", "products": [1], "type": "team", "started": 1, "spots": [{"name": "Gotham FC", "base": 50, "players": [], "state": "open"}]}
    import_code(other, code("RN1:", {"d": TWO, "r": run}))
    kept = json.loads(other.evaluate("localStorage.getItem('cl:runs')"))["sets"]
    check("import: a set's own run moves here, with its product", list(kept) == ["mix"] and kept["mix"]["list"][0]["products"][0] > 1e6 and other.is_visible("#rfinish"))
    pg.context.close(); other.context.close()


def test_lost_box(browser, base):
    """A saved box whose product was renamed or removed in Grist (#116)."""
    data = stand_ins(); pg = open_page(browser, base, data); pg.click("#bnew"); pg.fill("#bnamein", "Friday")
    add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Crown Royale Hobby Box", 4, 120); pg.click("#esave"); before = costs(pg)
    out = export_code(pg)
    data[TWO]["Products"]["Product"] = ["Hobby"]
    for how, p in (("saved", open_page(browser, base, data, keep=pg.context)), ("imported", open_page(browser, base, data))):
        if how == "imported": import_code(p, out)
        chip = p.locator(f"#breakbar {LOST}")
        check(f"lost box, {how}: named with its quantity, and counted ({chip.all_text_contents()})", chip.count() == 1 and "4 × Crown Royale Hobby Box" in chip.text_content() and "10 boxes" in p.text_content("#bsummary"))
        check(f"lost box, {how}: no total, spot costs or Start break", p.text_content("#btotal") == "$—" and p.locator("#bstart").count() == 0 and "$" not in p.text_content("#list"))
        p.click("#bedit"); line = p.locator("#breakbar .bline.lost")
        check(f"lost box, {how}: it's in edit mode too, with $— as the total", line.count() == 1 and p.text_content(TOTAL) == "$—" and p.text_content("#bboxsum") == "$—")
        p.locator(".bswap").select_option(label="Crown Royale Hobby")
        check(f"lost box, {how}: replacing it keeps its quantity and price", p.locator(".bline.lost").count() == 0 and p.locator(".bline[data-prod]", has_text="Crown Royale").locator(".bqty").input_value() == "4" and p.text_content(TOTAL) == "$1,380")
        p.click("#esave"); check(f"lost box, {how}: the costs are back", costs(p) == before and p.is_visible("#bstart"))
    p.context.close()
    old = open_page(browser, base, data, w=390, storage={"bk:breaks": {"sets": {"mix": {"current": "a", "list": [{"id": "a", "type": "team", "boxes": {f"{ONE}:prizm black hobby".lower(): {"qty": 1, "price": 100}, f"{TWO}:hobby box".lower(): {"qty": 2}}, "spots": []}]}}}})
    check("lost box: one saved before names were kept is still named", "2 × Crown Royale Hobby Box" in old.text_content(LOST))
    fits = lambda: old.evaluate("[...document.querySelectorAll('#breakbar *')].every((e) => e.getBoundingClientRect().right <= innerWidth)")
    a = fits(); old.click("#bedit"); check("lost box: it fits a phone, in the summary and in edit mode", a and fits())
    old.click(".bline.lost [data-rm]"); old.click("[data-keep]"); check("lost box: Remove asks first", old.locator(".bline.lost").count() == 1)
    old.click(".bline.lost [data-rm]"); old.click("[data-rmyes]"); old.click("#esave")
    check("lost box: removing it brings the total back", old.text_content("#btotal") == "$100" and old.locator(LOST).count() == 0)
    import_code(old, code("BK2:", [{"d": TWO[:12], "n": "", "b": [{"n": "Short id", "t": "team", "b": [["hobby", 3, 100]], "s": []}]}]))
    check("import: a code that names its set by the short id finds its box", old.text_content("#btotal") == "$300"); pg.context.close(); old.context.close()


def pick_players(pg, picks):
    """In edit mode: open each spot and select players in it, by place. Returns their names."""
    names = []
    for spot, n in picks:
        if not pg.locator(f'#list [data-toggle="{spot}"][aria-expanded="true"]').count(): pg.locator(f'#list [data-toggle="{spot}"]').first.click()
        for b in pg.locator("#list [data-selplayer]").all()[:n]: names.append(b.get_attribute("data-selplayer")); b.click()
    return names


def test_spot_for_each(browser, base):
    """Several players of a team break get a spot each, in one step (#131)."""
    data = stand_ins()
    for w in (1280, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); before = costs(pg)
        big = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard, .srow)')].map((c) => c.dataset.group)")[:2]
        one = pick_players(pg, [(big[0], 1)]); check(f"each at {w}px: one player selected is offered it after v10", pg.locator("#eeach").count() == (1 if PAIRS else 0))
        pg.click("#eclear"); names = pick_players(pg, [(big[0], 1), (big[1], 1)])
        fits = pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#esel *')].every((e) => e.getBoundingClientRect().right <= innerWidth)")
        check(f"each at {w}px: with two selected it's beside Custom spot, and fits", pg.is_visible("#eeach") and pg.is_visible("#eadd") and fits and (w < 600 or pg.locator("#esel").bounding_box()["height"] < 60))
        pg.focus("#eeach"); pg.keyboard.press("Enter"); after = costs(pg)
        check(f"each at {w}px: each has her own spot, and the total is the same ({names})", len(set(names)) == 2 and set(names) <= set(after) and sum(after.values()) == 900)
        labels = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard, .srow)')].map((c) => c.textContent)")
        check(f"each at {w}px: their teams keep the others, labeled so", set(big) <= set(after) and sum("Others" in x for x in labels) == 2)
        check(f"each at {w}px: the first new spot has the focus, in view, and the selection is cleared", pg.evaluate("() => { const e = document.activeElement, r = e.getBoundingClientRect(); return [e.dataset.selspot, r.top >= 0 && r.top < innerHeight]; }")[1] and pg.evaluate("() => document.activeElement.dataset.selspot") in names and pg.locator("#eeach, #eadd").count() == 0)
        order = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard, .srow)')].map((c) => c.dataset.group)")
        check(f"each at {w}px: each comes right after the spot she left ({order[:5]})", all(order.index(n) == order.index(b) + 1 for n, b in zip(names, big)))
        pg.click("#esave"); again = open_page(browser, base, data, keep=pg.context); check(f"each at {w}px: the spots are saved", costs(again) == costs(pg) and set(names) <= set(costs(again)))
        pg.context.close()
    # Out of a spot they share, which is named after one of them; and one who's already on her own stays there.
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150)
    big = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard, .srow)')].map((c) => c.dataset.group)")[:2]
    a, b = pick_players(pg, [(big[0], 1), (big[1], 1)]); pg.click("#eadd"); pg.fill("#ename", a); pg.click("#ecreate")
    pick_players(pg, [(a, 2)]); pg.click("#eeach"); got = costs(pg)
    check(f"each: two in one custom spot get one each, and that spot is gone ({list(got)})", a in got and b in got and not any("(custom)" in n for n in got))
    pick_players(pg, [(a, 1), (b, 1)]); pg.click("#eeach"); check("each: doing it again changes nothing", costs(pg) == got)
    pg.click('[data-btype="player"]'); pg.locator("#list .ck").nth(0).click(); pg.locator("#list .ck").nth(1).click()
    check("each: a player break has no use for it", pg.locator("#eeach").count() == 0); pg.context.close()


def test_add_to_spot(browser, base):
    """Players moved to a custom spot that's already there, from a list or with the spot selected too (#210)."""
    data = stand_ins()
    order = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .ck[data-selspot]')].map((c) => c.dataset.selspot)")
    lists = lambda pg: pg.evaluate("() => Object.fromEntries(Breaks.spots().map((s) => [s.name, [...s.players].sort()]))")
    fits = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#esel *')].every((e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })")
    for w in (1280, 1010, 700, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]')
        sel = lambda *l: [pg.click(f'#list [data-selspot="{n}"]') for n in l]
        make = lambda name, *l: (sel(*l), pg.click("#eadd"), pg.fill("#ename", name), pg.click("#ecreate"))
        n = order(pg); sel(n[4]); check(f"add at {w}px: without a custom spot it isn't offered", pg.locator("#emore, .eaddto").count() == 0); pg.click("#eclear")
        make("Stars", n[2], n[3]); make("A spot with quite a long name, 40 letters", n[5], n[6]); two = [x for x in lists(pg) if x != "Stars"][0]; was = order(pg)
        sel(n[0]); pg.focus("#emore"); pg.keyboard.press("Enter")
        check(f"add at {w}px: one player selected has a list of the custom spots, and it fits", pg.locator("#eaddlist b").all_text_contents() == ["Stars", two] and fits(pg))
        check(f"add at {w}px: each has its color and its number of players", [x.split() for x in pg.locator("#eaddlist li").all_text_contents()] == [["Stars2", "players"], (two + "2 players").split()] and pg.locator("#eaddlist .gdotc").count() == 2)
        pg.keyboard.press("Escape"); check(f"add at {w}px: Escape closes the list and keeps the selection", pg.locator("#eaddlist").count() == 0 and pg.evaluate("() => document.activeElement.id") == "emore")
        pg.click("#emore"); pg.click("#list", position={"x": 2, "y": 2}); check(f"add at {w}px: so does a press outside it", pg.locator("#eaddlist").count() == 0)
        pg.click("#emore")
        pg.click('#eaddlist button:has-text("Stars")')
        check(f"add at {w}px: she's in it, and it keeps its name and place", lists(pg)["Stars"] == sorted([n[0], n[2], n[3]]) and order(pg) == [x for x in was if x != n[0]])
        check(f"add at {w}px: the focus is on the spot and the selection is cleared", pg.evaluate("() => document.activeElement.dataset.selspot") == "Stars" and pg.locator("#eclear").count() == 0)
        sel(n[1], n[4], "Stars"); check(f"add at {w}px: with the spot selected the button has its name, with no naming, and it fits", pg.inner_text(".eaddto") == "Add to Stars" and pg.locator("#eadd, #emore").count() == 0 and fits(pg))
        pg.click(".eaddto"); check(f"add at {w}px: both are in it", lists(pg)["Stars"] == sorted(n[:5]))
        left = [x for x in order(pg) if x not in ("Stars", two)]
        if left: sel(left[0], two); check(f"add at {w}px: a long name fits", fits(pg)); pg.click("#eclear")
        sel("Stars", two); check(f"add at {w}px: two custom spots selected aren't offered it", pg.locator("#emore, .eaddto").count() == 0); pg.click("#eclear")
        # As a team break, a player leaves one custom spot for the other.
        pg.click('[data-btype="team"]'); a = pick_players(pg, [(two, 1)])[0]; pg.click("#emore")
        check(f"add at {w}px: in a team break, the spot she's in isn't listed", pg.locator("#eaddlist b").all_text_contents() == ["Stars"] and fits(pg))
        pg.click("#eaddlist button"); check(f"add at {w}px: she leaves the spot she was in, and the total is the same", a in lists(pg)["Stars"] and a not in lists(pg).get(two, []) and (two not in lists(pg)) == SPLITS and sum(costs(pg).values()) == 900)
        now = lists(pg); pg.click("#esave"); again = open_page(browser, base, data, keep=pg.context); check(f"add at {w}px: it's saved", lists(again) == now); pg.context.close()


def test_spot_names(browser, base):
    """A spot name is refused only when something in the break has it (#214)."""
    data = stand_ins(); far = data[TWO]["Players"]; far["Player_Name"] = ["Far " + x for x in far["Player_Name"]]  # nobody in both sets
    order = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .ck[data-selspot]')].map((c) => c.dataset.selspot)")
    spots = lambda pg: pg.evaluate("() => Object.fromEntries(Breaks.spots().map((s) => [s.name, [...s.players].sort()]))")

    def start(kind="player"):
        pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click(f'[data-btype="{kind}"]'); return pg

    def named(pg, name, *l, button="#eadd"):
        """Whether the spots selected can have this name; what the message says if not."""
        for n in l: pg.click(f'#list [data-selspot="{n}"]')
        pg.click(button); pg.fill("#ename", name); pg.click("#ecreate")
        if not pg.locator("#ename").count(): return True
        said = pg.evaluate("() => document.body.innerText.match(/“[^”]*” is [^\\n]*/)[0]"); pg.keyboard.press("Escape"); pg.click("#eclear"); return said

    # The owner's steps: a group from Group low costs, renamed, then its old name again; then deleted and made by hand.
    pg = start(); pg.click("#elow"); pg.fill("#elowin", "100000"); pg.click("#elowgo")
    g = next(n for n in order(pg) if n.endswith(" - Others")); who = spots(pg)[g]
    check("names: a low-cost group is renamed, and back", named(pg, "Temp", g, button="#erename") is True and named(pg, g, "Temp", button="#erename") is True and spots(pg)[g] == who)
    named(pg, "Temp", g, button="#erename"); one, two = [n for n in order(pg) if " - Others" not in n and n != "Temp"][:2]
    check("names: its old name goes to another spot", named(pg, g, one, two) is True)
    for n in (g, "Temp"): pg.click(f'#list [data-selspot="{n}"]'); pg.click("#edel"); pg.click("#edelyes")
    check("names: deleted, it's made again by hand", named(pg, g, *who) is True and spots(pg)[g] == who)
    for n in (one, g): pg.click(f'#list [data-selspot="{n}"]')
    pg.click(".eaddto")  # one more player, so there's something to work out again
    pg.click("#elow"); pg.fill("#elowin", "100000"); pg.click("#elowgo"); check("names: grouping low costs again leaves one of each name", len(order(pg)) == len(set(order(pg))) and order(pg).count(g) == 1)
    pg.click('[data-btype="team"]'); labels = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard h2, .srow .pn)')].map((h) => h.textContent.trim())")
    check(f"names: as a team break, each name is there once ({labels})", len(labels) == len(set(labels))); pg.context.close()
    # In a team break the rest of a team has that name while it's shown.
    pg = start("team"); teams = order(pg); pick_players(pg, [(teams[0], 1)])
    if PAIRS: pg.click("#eeach")
    else: pg.click("#eadd"); pg.fill("#ename", "Mine"); pg.click("#ecreate")
    said = named(pg, teams[0] + " - Others", teams[1], teams[2]); check(f"names: the rest of a team keeps its name ({said})", said == f"“{teams[0]} - Others” is already in use"); pg.context.close()
    # In use, and removed.
    pg = start(); n = order(pg); named(pg, "Stars", n[0], n[1]); said = named(pg, "stars", n[2], n[3]); check(f"names: one in the list is refused ({said})", said == "“stars” is already in use")
    pg.click('#list [data-selspot="Stars"]'); pg.click("#etake"); said = named(pg, "Stars", n[2], n[3]); check(f"names: for a removed spot, it says where ({said})", said == "“Stars” is in Removed"); pg.context.close()
    # Hidden with its boxes: the name is free, and the old spot comes back with a number.
    pg = start(); n = order(pg); named(pg, "Stars", n[0], n[1]); add_box(pg, "Hobby Box", 2, 100)
    line = pg.locator("#breakbar .bline[data-prod]", has_text="Prizm Black"); line.locator("[data-rm]").click(); pg.click("[data-rmyes]"); m = order(pg)
    check("names: a hidden spot's name can be used", "Stars" not in m and named(pg, "Stars", m[0], m[1]) is True)
    check("names: the hidden one keeps its players, with a number", spots(pg) == {"Stars": sorted(m[:2]), "Stars (2)": sorted(n[:2])})
    add_box(pg, "Prizm Black Hobby", 6, 150); check("names: with its boxes back, both are in the list", {"Stars", "Stars (2)"} <= set(order(pg))); pg.context.close()


def test_split_one(browser, base):
    """In a team break, Split gives one player a spot under her own name in one step, as it does several. Rename changes it."""
    if not PAIRS: return
    data = stand_ins(); spots = lambda pg: {x["name"]: x["players"] for x in pg.evaluate("Breaks.spots()")}
    order = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .ck[data-selspot]')].map((c) => c.dataset.selspot)")
    for w, press in ((1280, "click"), (1280, "dblclick"), (1280, "Enter"), (320, "click")):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); team = order(pg)[0]; say = lambda x: f"split one at {w}px, {press}: {x}"
        [her] = pick_players(pg, [(team, 1)])
        if press == "Enter": pg.focus("#eeach"); pg.keyboard.press("Enter")
        else: getattr(pg.locator("#eeach"), press)()
        check(say(f"she has a spot with her name, and no name is asked for ({spots(pg)})"), spots(pg) == {her: [her]} and pg.locator("#ename").count() == 0)
        check(say("it's after the team she left, and the total is the same"), order(pg).index(her) == order(pg).index(team) + 1 and sum(costs(pg).values()) == 900)
        check(say(f"the message names her ({pg.text_content('#toast')})"), pg.text_content("#toast") == f"{her} · 1 player")
        check(say("it has the focus, with nothing selected"), (press == "dblclick" or pg.evaluate("document.activeElement.dataset.selspot") == her) and pg.locator("#list .ck:checked").count() == 0)
        pg.click(f'#list [data-selspot="{her}"]'); pg.click("#erename"); pg.fill("#ename", "Mine"); pg.click("#ecreate"); check(say("it can be renamed"), spots(pg) == {"Mine": [her]})
        pick_players(pg, [("Mine", 1)]); pg.click("#eeach"); check(say(f"split again, she keeps it ({pg.text_content('#toast')})"), spots(pg) == {"Mine": [her]} and pg.text_content("#toast") == "Mine · 1 player"); pg.context.close()
    # Out of a bundle that has her name.
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); t = order(pg)
    a, b, c = pick_players(pg, [(t[0], 1), (t[1], 1), (t[2], 1)]); pg.click("#eadd"); pg.fill("#ename", a); pg.click("#ecreate")
    pg.locator(f'#list [data-toggle="{a}"]').first.click(); pg.locator(f'#list [data-selplayer="{a}"]').check(); pg.click("#eeach"); got = spots(pg)
    check(f"split one: out of a bundle with her name, the name is hers ({got})", got.get(a) == [a] and sorted(map(sorted, got.values())) == sorted([[a], sorted([b, c])]) and sum(costs(pg).values()) == 900); pg.context.close()


def test_bundle_two(browser, base):
    """The editor's Bundle is for two or more spots or players (#249). Every other action is there as before."""
    if not PAIRS: return
    data = stand_ins()
    bar = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#esel button:not(#enames)')].filter((b) => b.offsetParent).map((b) => b.textContent.trim().replace(/ selection$/, ''))")
    main = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#esel .ego')].map((b) => b.textContent.trim())")
    order = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .ck[data-selspot]')].map((c) => c.dataset.selspot)")
    fits = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#esel *')].every((e) => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; }) && [...document.querySelectorAll('#esel button:not(#enames)')].every((b) => b.offsetHeight >= 44)")
    focus = lambda pg: pg.evaluate("() => document.activeElement.id || document.activeElement.dataset.selspot || ''")
    for w in (1280, 900, 760, 601, 390, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150)
        sel = lambda *l: [pg.click(f'#list [data-selspot="{n}"]') for n in l]
        def cancels(what, button, name):
            """Naming has Cancel in Clear's place. Pressed once or twice, or with Escape, it goes back to the actions with the same selected."""
            if not CANCELS: return
            ticked = lambda: pg.locator("#list .ck").evaluate_all("l => l.filter((x) => x.checked || x.indeterminate).map((x) => x.dataset.selspot || x.dataset.selplayer)"); was, acts = ticked(), bar(pg)
            for press in ("click", "dblclick", "Escape"):
                pg.click(button); start, got, fit = pg.input_value("#ename"), bar(pg), fits(pg) and pg.evaluate("document.querySelector('#ename').offsetWidth >= 100 && document.querySelector('#ename').offsetTop === document.querySelector('#enameno').offsetTop"); pg.fill("#ename", "Typed")
                if press == "Escape": pg.keyboard.press("Escape")
                else: getattr(pg.get_by_role("button", name="Cancel", exact=True), press)()
                check(f"two at {w}px: naming {what} has Cancel for Clear, and fits ({got})", got == [name, "Cancel"] and fit)
                check(f"two at {w}px: naming {what}, {press} keeps what's selected", was and ticked() == was and bar(pg) == acts and "#" + focus(pg) == button)
                pg.click(button); check(f"two at {w}px: naming {what}, what was typed isn't kept ({press})", pg.input_value("#ename") == start); pg.keyboard.press("Escape")
        def has(what, want, lead=None):
            got = bar(pg); check(f"two at {w}px: {what} ({got})", got == ["Clear"] + want and (lead is None or main(pg) == lead) and fits(pg))
        t = order(pg)
        pg.focus(f'#list [data-selspot="{t[0]}"]'); pg.keyboard.press("Space"); has("one team's spot has nothing to bundle with", ["Remove"], []); check(f"two at {w}px: the focus stays on it", focus(pg) == t[0])
        pg.focus("#eclear"); pg.keyboard.press("Tab"); check(f"two at {w}px: Tab goes from Clear to Remove", focus(pg) == "etake")
        check(f"two at {w}px: Clear is beside what's selected", pg.evaluate("() => { const n = document.querySelector('#esel .ewhat').getBoundingClientRect(), c = document.querySelector('#eclear').getBoundingClientRect(); return c.left - n.right >= 0 && c.left - n.right <= 20 && c.top < n.bottom; }"))
        sel(t[1]); has("two spots", ["Bundle", "Remove"], ["Bundle"]); cancels("two spots", "#eadd", "Create"); sel(t[1]); has("back to one", ["Remove"], []); pg.click("#eclear")
        pick_players(pg, [(t[0], 1)]); has("one player has Split", ["Split"], ["Split"]); pg.click("#eclear")
        pick_players(pg, [(t[0], 2)]); has("two players of one spot", ["Bundle", "Split"], ["Bundle"]); pg.click("#eclear")
        every = pick_players(pg, [(t[0], 99)]); check(f"two at {w}px: the spot has several players ({len(every)})", len(every) > 1); has("all of a spot's players, one by one", ["Bundle", "Split"], ["Bundle"]); pg.click("#eclear")
        sel(t[1]); pick_players(pg, [(t[0], 1)]); has("a spot and a player of another", ["Bundle"], ["Bundle"]); pg.click("#eclear")
        sel(t[1], t[2]); pg.click("#eadd"); pg.fill("#ename", "Pair"); pg.click("#ecreate")
        sel("Pair"); has("a custom spot", ["Rename", "Delete", "Remove"], ["Rename"]); cancels("a custom spot again", "#erename", "Rename"); sel(t[0]); has("with another, they're added to it", ["Add to Pair", "Remove"], ["Add to Pair"]); pg.click("#eclear")
        sel(t[0]); has("one team's spot can still be added to it", ["Add to…", "Remove"], ["Add to…"]); pg.click("#emore"); check(f"two at {w}px: and the list opens", pg.locator("#eaddlist b").all_text_contents() == ["Pair"]); pg.keyboard.press("Escape"); pg.click("#eclear")
        pick_players(pg, [("Pair", 1)]); has("one player of a custom spot", ["Return", "Split"], ["Return"]); pg.click("#eclear")
        pick_players(pg, [("Pair", 2)]); has("two of them", ["Return", "Bundle", "Split"], ["Return"]); pg.click("#eclear")
        pg.click('[data-btype="player"]'); p = [n for n in order(pg) if n != "Pair"]
        sel(p[0]); has("player break: one player", ["Add to…", "Remove"], ["Add to…"]); sel(p[1]); has("player break: two", ["Bundle", "Add to…", "Remove"], ["Bundle"]); pg.click("#eclear")
        pg.click('#list [data-toggle="Pair"]:visible'); pg.locator("#list [data-selplayer]").first.click(); has("player break: one player of a custom spot", ["Split" if SPLITS else "Return"], ["Split" if SPLITS else "Return"]); pg.click("#eclear"); pg.context.close()
    # A change to the boxes can leave one of the two while they're being named.
    far = data[TWO]["Players"]; far["Player_Name"] = ["Far " + x for x in far["Player_Name"]]
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Hobby Box", 2, 100); pg.click('[data-btype="player"]'); l = order(pg)
    for n in (next(x for x in l if x.startswith("Far ")), next(x for x in l if not x.startswith("Far "))): pg.click(f'#list [data-selspot="{n}"]')
    pg.click("#eadd"); line = pg.locator("#breakbar .bline[data-prod]", has_text="Prizm Black"); line.locator("[data-rm]").click(); pg.click("[data-rmyes]")
    check(f"two: with one left, naming goes back to its actions ({bar(pg)})", pg.locator("#list .ck:checked").count() == 1 and pg.locator("#ename").count() == 0 and bar(pg) == ["Clear", "Remove"]); pg.context.close()


def test_low_costs(browser, base):
    """A player break's low-cost players, grouped into their teams' Others by an amount (#132)."""
    data = stand_ins()
    # Each player's team as the set has it, and a break by player.
    teams = {}
    d = data[ONE]
    for t, ps in zip(d["Cards"]["Team"], d["Cards"]["Players"]):
        ids = [x for x in ps if x != "L"]
        for i in ids:  # one seen only on a shared card goes with its first team
            n = d["Players"]["Player_Name"][d["Players"]["id"].index(i)]
            if len(ids) == 1 or n not in teams: teams[n] = t.split(" / ")[0]
    rows = lambda pg: pg.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#list .group, #list .srow')].map((g) => [g.dataset.group, Number((g.textContent.match(/\\$([\\d,]+)/) || [0, '0'])[1].replace(/,/g, ''))]))""")
    def want(cost, under):
        low = {}
        for n, c in cost.items():
            if c < under: low.setdefault(teams[n], []).append(n)
        return {f"{t} - Others": sum(cost[n] for n in l) for t, l in low.items() if len(l) > 1}, [n for l in low.values() if len(l) > 1 for n in l]
    for w in (1280, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150)
        check(f"low costs at {w}px: a team break doesn't offer it", pg.locator("#elow").count() == 0)
        pg.click('[data-btype="player"]'); start = rows(pg)
        amount = sorted(start.values())[len(start) * 2 // 3]; groups, gone = want(start, amount)
        pg.focus("#elow"); pg.keyboard.press("Enter")
        check(f"low costs at {w}px: it opens on the amount, ready to type over", pg.evaluate("() => document.activeElement.id === 'elowin' && getSelection().toString() === '10' || document.activeElement.selectionEnd === 2"))
        pg.keyboard.type(str(amount)); said = pg.inner_text("#elowwhat").split("\n")
        check(f"low costs at {w}px: it says how many players, spots and dollars first ({said}, {len(start)} players, under {amount})", len(groups) > 0 and said[0] == f"{len(gone)} players" and said[1].startswith(f"{len(groups)} spot") and said[1].endswith(f"${sum(groups.values()):,}") and rows(pg) == start)
        check(f"low costs at {w}px: it fits", pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#esel *')].every((e) => e.getBoundingClientRect().right <= innerWidth)") and (w < 600 or pg.locator("#esel").bounding_box()["height"] < 60))
        pg.keyboard.press("Enter"); after = rows(pg)
        check(f"low costs at {w}px: each team's low-cost players are in its Others, and the rest are as they were ({sorted(set(after) - set(start))})",
              set(after) == (set(start) - set(gone)) | set(groups) and sum(after.values()) == 900 and all(abs(after[g] - groups[g]) <= len(gone) for g in groups))
        pg.click("#elow"); check(f"low costs at {w}px: the same amount again has nothing to change", pg.input_value("#elowin") == str(amount) and pg.is_disabled("#elowgo"))
        pg.keyboard.press("Escape"); check(f"low costs at {w}px: Escape closes it", pg.evaluate("() => document.activeElement.id") == "elow" and pg.locator("#elowin").count() == 0)
        pg.click("#elow"); pg.fill("#elowin", "100000"); pg.click("#elowgo"); every = rows(pg)
        check(f"low costs at {w}px: a higher amount grows the same Others ({list(every)})", sum(n.endswith(" - Others") for n in every) == len(want(start, 1e9)[0]) and set(every) == (set(start) - set(want(start, 1e9)[1])) | set(want(start, 1e9)[0]))
        pg.click("#elow"); pg.fill("#elowin", ""); pg.click("#elowgo"); check(f"low costs at {w}px: with no amount, everyone is back in her own spot", rows(pg) == start)
        pg.context.close()
    # A custom spot is left alone; after a change to a team break, the stars' team and its Others have different names.
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 150); pg.click('[data-btype="player"]'); start = rows(pg); low = sorted(start, key=start.get)[:2]
    for n in low: pg.click(f'#list [data-selspot="{n}"]')
    pg.click("#eadd"); pg.fill("#ename", "Mine"); pg.click("#ecreate"); pg.click("#elow"); pg.fill("#elowin", "100000"); pg.click("#elowgo"); got = rows(pg)
    check(f"low costs: a custom spot made by hand is left alone ({list(got)})", "Mine" in got and got["Mine"] in range(sum(start[n] for n in low) - 2, sum(start[n] for n in low) + 3))
    pg.click("#elow"); pg.fill("#elowin", str(sorted(start.values())[len(start) * 2 // 3])); pg.click("#elowgo"); kept = rows(pg)
    pg.click('[data-btype="team"]'); names = pg.evaluate("() => [...document.querySelectorAll('#list :is(.tcard h2, .srow .pn)')].map((h) => h.textContent.trim())")
    check(f"low costs: as a team break, no two spots have one name ({names})", len(names) == len(set(names)) and any(n.endswith("Others") for n in names))
    pg.click('[data-btype="player"]'); pg.click("#esave"); again = open_page(browser, base, data, keep=pg.context); check("low costs: the Others are saved", rows(again) == kept); pg.context.close()
    pg = open_page(browser, base, data); pg.click("#bnew"); pg.click('[data-btype="player"]'); add_box(pg, "Prizm Black Hobby", 6, 0)
    check("low costs: with no price it isn't offered", pg.locator("#elow").count() == 0); pg.context.close()


def test_failure(browser, base):
    """A set that can't be read stops only the breaks that use it."""
    data = stand_ins(); first = open_page(browser, base, data)
    new_break(first, "One", ("Prizm Black Hobby", 6, 150)); one = costs(first)
    new_break(first, "Both", ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4, 110)); both = costs(first)
    broken = {TWO}; pg = open_page(browser, base, data, broken=broken, keep=first.context)
    check("failure: the break that uses the set names it", pg.text_content("#list").startswith("Loading failed: Crown Royale") and "Prizm" not in pg.text_content("#list"))
    check("failure: its boxes are listed, with no total, costs or Start break", "4 × Crown Royale Hobby Box" in pg.text_content("#bsummary") and "10 boxes" in pg.text_content("#bsummary") and pg.text_content("#btotal") == "$—" and pg.locator("#bstart").count() == 0 and "Renamed" not in pg.text_content("#bsummary"))
    pg.evaluate("BreakNav.go('active')")
    # A set's boxes are read apart from its cards, so they can fail a moment later.
    try: pg.wait_for_function("() => document.querySelector('#blists').textContent.includes('Loading failed')", timeout=4000)
    except Exception: pass
    text = pg.text_content("#blists")
    check(f"failure: the list has every break, and names the set ({text})", "One" in text and "$900" in text and "$—" in text and "Loading failed: Crown Royale" in text)
    pg.locator("#blists [data-open]", has_text="One").click(); pg.wait_for_selector(SPOT)
    check("failure: a break without it works", costs(pg) == one and pg.locator("#bstart").count() == 1)
    pg.click("#bnew"); pg.click("#badd")
    check("failure: a new break offers the other set's boxes, and names the set", pg.locator("#baddlist li").all_text_contents() == ["Prizm Black Hobby"] and "Loading failed: Crown Royale" in pg.text_content("#beditor"))
    pg.fill("#bnamein", "Typed"); broken.clear(); pg.click("[data-retry]"); pg.wait_for_function("() => !document.querySelector('[data-retry]')"); pg.click("#badd")
    check("failure: Try again brings them, and keeps what's typed", pg.locator("#baddlist li").all_text_contents() == ["Prizm Black Hobby", "Crown Royale Hobby Box"] and pg.input_value("#bnamein") == "Typed")
    pg.click("#ecancel"); pg.click("#ediscard"); pg.close()

    # Only the cards fail: the boxes and their prices are known, the costs aren't.
    pg = open_page(browser, base, data, keep=first.context, hold=lambda d, t: d == TWO and t == "Cards", wait=False); pg.wait_for_timeout(300)
    pg.evaluate("Breaks.pick(Breaks.list().find((b) => b.label === 'Both').id)"); pg.wait_for_timeout(200)
    check("failure: with only the cards missing there's no total or cost either", pg.text_content("#btotal") == "$—" and "$" not in pg.text_content("#list"))
    pg.release(); check("failure: then the costs are the same", costs(pg) == both); pg.close()

    # The list of sets itself.
    broken = {"list"}; pg = open_page(browser, base, data, broken=broken, keep=first.context)
    check("failure: without the list of sets, the break is there and Checklists is named", "Both" in pg.text_content("#bmenu") and "Loading failed: Checklists" in pg.text_content("#list"))
    broken.clear(); pg.click("[data-retry]"); pg.wait_for_selector(SPOT); check("failure: Try again finishes it", costs(pg) == both)
    pg.context.close()


def test_other_costs_only(browser, base):
    pg = open_page(browser, base, stand_ins()); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 1); pg.fill("#price", "100")
    c = costs(pg); check(f"no box price: Other costs split by the boxes ({c})", sum(c.values()) == 100 and len(set(c.values())) > 1); pg.context.close()


def check_run_bar(browser, base):
    """The bar's name and total stay readable beside the boxes, before, during and after a run (#117)."""
    look = """() => { const bar = document.querySelector('#bsummary'), r = (q) => bar.querySelector(q).getBoundingClientRect(), n = document.querySelector('#sethead .setbtn'), plan = bar.querySelector('.ptop'), out = r(plan ? '.ptop' : '.bsum1'), all = [out, r(plan ? 'dl' : '.bchips'), r(plan ? '.pacts' : '.racts')];
        const hit = (a, b) => a.width && b.width && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
        const said = bar.querySelector('.bsum1 > small, .ptop small'), line = parseFloat(getComputedStyle(said).fontSize) * 1.9;
        return { name: n.scrollWidth <= n.clientWidth, small: said.getBoundingClientRect().height <= line, apart: !hit(all[0], all[1]) && !hit(all[0], all[2]) && !hit(all[1], all[2]),
                 inside: [...bar.querySelectorAll('*')].every((e) => e.getBoundingClientRect().right <= bar.getBoundingClientRect().right + 1), fits: document.documentElement.scrollWidth <= innerWidth }; }"""
    data = stand_ins()
    for w in (1280, 1000, 900, 620, 390, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); pg.fill("#bnamein", "Friday night break")
        add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Crown Royale Hobby Box", 6, 110); pg.click("#esave")
        got = {"before": pg.evaluate(look)}
        pg.click("#bstart"); pg.wait_for_selector("#rfinish"); got["running"] = pg.evaluate(look)
        # Four products with long names, as a run stores them.
        pg.evaluate("() => { document.querySelector('#bsummary .bchip').textContent = '6 × Prizm Black Hobby, 6 × Crown Royale Hobby Box, 12 × Donruss Optic Hobby International, 10 × CONCACAF Collection Hobby Box'; }")
        got["four products"] = pg.evaluate(look)
        pg.click("#rfinish"); got["asking"] = pg.evaluate(look); pg.click("#rfinishyes"); pg.wait_for_selector("#rreopen"); got["finished"] = pg.evaluate(look)
        # The record fits in wider fonts than its own, which may not load.
        pg.add_style_tag(content=".rdoc, .rdoc * { font-family: 'DejaVu Sans', Verdana, sans-serif !important; }"); got["wide font"] = {"fits": pg.evaluate("document.documentElement.scrollWidth <= innerWidth")}
        bad = {k: [x for x in v if not v[x]] for k, v in got.items() if not all(v.values())}
        check(f"bar at {w}px: name in full, nothing overlaps or runs over ({bad})", not bad)
        pg.context.close()


def test_sheet(browser, base):
    """A break being set up is a price sheet, which asks what its sale will, beside what it costs (#248)."""
    if not SHEET: return
    data = stand_ins(); d = data[ONE]
    d["Cards"]["Players"][0] = ["L"]  # a team's card, with no player
    text = lambda pg, q: [re.sub(r"\s+", " ", x).strip() for x in pg.locator(q).all_inner_texts()]
    rows = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .srow')].map((r) => [r.querySelector('.sname b').textContent, ...['.c-target', '.c-ask'].map((q) => Number(r.querySelector(q).textContent.replace(/[$,]/g, '')))])")
    subs = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list .sub')].map((r) => [r.querySelector('.pname').textContent, parseFloat(r.querySelector('.c-share').textContent), ...['.c-target', '.c-ask'].map((q) => Number(r.querySelector(q).textContent.replace(/[$,]/g, '')))])")
    fits = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#list *, #bsummary *')].every((e) => e.getBoundingClientRect().right <= innerWidth)")
    lines = lambda pg: dict(zip(text(pg, ".bplan dt"), text(pg, ".bplan dd")))

    for kind in ("team", "player"):
        pg = open_page(browser, base, data); pg.click("#bnew"); pg.fill("#bnamein", "Friday"); add_box(pg, "Prizm Black Hobby", 6, 150); add_box(pg, "Crown Royale Hobby Box", 4); pg.fill("#goal", "100"); pg.fill("#fee", "11.5"); pg.fill("#price", "25")
        big = list(costs(pg)); pick_players(pg, [(big[0], 1), (big[2], 1)]); pg.click("#eadd"); pg.fill("#ename", "Stars"); pg.click("#ecreate"); pg.click(f'[data-btype="{kind}"]')
        pg.locator("#list [data-selspot]").last.check(); pg.click("#etake"); pg.click("#esave"); say = lambda x: f"sheet, a {kind} break: {x}"
        heads = text(pg, "#list thead th")
        check(say(f"a table with its columns named ({heads})"), heads[-3:] == ["SHARE", "TARGET ▾", "ASKING"] and pg.get_by_role("columnheader", name="Target").get_attribute("aria-sort") == "descending" and pg.locator("#list tbody th[scope=row]").count() == pg.locator("#list tbody tr").count())
        got = lines(pg); check(say(f"what it costs, line by line ({got})"), got == {"6 × Prizm Black Hobby": "$900", "4 × Crown Royale Hobby Box": "$440", "Miscellaneous": "$25", "Fees 11.5%": "$190", "Profit": "$100", "Removed": got["Removed"]} and pg.text_content("#bplaneven") == "$1,542" and not got["Removed"][0].isdigit())
        total = int(dollars(pg.text_content("#btotal"))[0]); kept = list(got.values())
        check(say("the costs, the fees and the profit add up to the target, and so do the spots"), sum(dollars(x)[0] for x in kept[:5]) == total == sum(r[1] for r in rows(pg)) == 1655)
        want = rows(pg); check(say("each asks 20% over its target"), all(a == math.floor(t * 1.2 + .5) for _, t, a in want))
        # An opened spot's players are in the same columns, and add up to it.
        parts = {}
        for n in [b.get_attribute("data-toggle") for b in pg.locator("#list .smore").all()]:
            pg.click(f'#list .smore[data-toggle="{n}"]'); parts[n] = subs(pg); row = pg.locator("#list .srow.open"); t, a = (int(row.locator(q).inner_text().replace("$", "").replace(",", "")) for q in (".c-target", ".c-ask"))
            check(say(f"{n}'s players add up to it ({parts[n]}, {t}, {a})"), parts[n] and sum(x[2] for x in parts[n]) == t and sum(x[3] for x in parts[n]) == a and abs(sum(x[1] for x in parts[n]) - float(row.locator(".c-share").inner_text()[:-1])) < 0.25)
        if kind == "team": check(say("the team's card with no player is a row of its own"), [x[0] for x in parts["Gotham FC"]][-1] == "Other cards" and sum(x[-1][0] == "Other cards" for x in parts.values()) == 1)
        check(say("one is open at a time"), pg.locator("#list .srow.open").count() == 1); pg.keyboard.press("Escape")
        check(say("Escape closes it, and the focus stays on its button"), pg.locator("#list .sub").count() == 0 and pg.evaluate("document.activeElement.dataset.toggle") == list(parts)[-1])
        # The sale asks the same.
        pg.click("#bstart"); pg.wait_for_selector("#rfinish"); run = json.loads(pg.evaluate("localStorage.getItem('cl:runs')"))["sets"]["mix"]["list"][0]
        asked = pg.evaluate("() => Runs.forSale().map(([n, x]) => [n, x])"); shown = [int(re.sub(r"\D", "", x)) for x in pg.locator("#list .tfig b" if kind == "team" else "#list .rp b").all_inner_texts()]
        check(say(f"once it starts, every spot asks what the sheet said, and in all ({asked})"), sorted(asked) == sorted([n, a] for n, _, a in want) and sorted(shown) == sorted(a for _, _, a in want) and sum(shown) == sum(a for _, _, a in want))
        check(say("with Search back in the bar across the page, and nothing of the setup"), pg.locator("#toolbar.running + .rlow").count() == 1 and pg.locator("#viewsheet:visible, #clear:visible, #chips:visible, .bplan:visible").count() == 0)
        check(say("and has the same target"), sorted([s["name"], s["base"]] for s in run["spots"]) == sorted([n, t] for n, t, _ in want))
        pg.click("#stream"); pg.wait_for_timeout(100)
        for n, l in parts.items():
            i = next((i for i, s in enumerate(run["spots"]) if s["name"] in (n, n + " - Others")), None); pg.click(f'#list [data-toggle="r{i}"]:visible')
            check(say(f"{n}'s players ask the same in streamer mode"), [int(x) for x in dollars(" ".join(pg.locator("#list .tpanel .tp > b").all_inner_texts()))] == [x[3] for x in l if x[0] != "Other cards"])
        pg.click("#row-breaks"); pg.evaluate("Runs.pick(null)"); pg.wait_for_timeout(100)
        check(say("streamer mode has nothing of one being set up"), not pg.is_visible(".bplan, .psheet") and "Target" not in pg.inner_text("main")); pg.context.close()

    # Cents in a cost are on every line.
    pg = open_page(browser, base, data); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 6, 149.99); pg.fill("#fee", "10"); pg.fill("#goal", "20"); pg.click("#esave"); got = lines(pg)
    check(f"sheet: with cents in a cost, every line has them ({got})", got == {"6 × Prizm Black Hobby": "$899.94", "Fees 10%": "$102.22", "Profit": "$20.00"} and pg.text_content("#bplaneven") == "$1,000" and pg.text_content("#btotal") == "$1,022" and sum(r[1] for r in rows(pg)) == 1022)
    # Its own numbers go and the spots stay, by share, without a price.
    pg.click("#bedit"); pg.locator(".bprice").fill("0"); pg.fill("#fee", ""); pg.fill("#goal", ""); pg.click("#esave")
    check(f"sheet: without a price the spots have their shares ({text(pg, '#list thead th')})", text(pg, "#list thead th")[1:] == ["SPOT", "SHARE ▾"] and "$" not in pg.inner_text("#list") and pg.text_content("#btotal") == "$0" and pg.locator("#bstart").count() == 0)
    pg.locator("#list .smore").first.click(); check("sheet: and so do their players", "%" in pg.locator("#list .sub").first.inner_text()); pg.context.close()

    # By keyboard, and what the page does as it redraws.
    pg = open_page(browser, base, data, w=1280); new_break(pg, "Friday", ("Prizm Black Hobby", 6, 150)); b = pg.locator("#list .smore").nth(1); n = b.get_attribute("data-toggle"); on = lambda: pg.evaluate("[document.activeElement.dataset.toggle, document.activeElement.getAttribute('aria-expanded')]")
    b.focus(); pg.keyboard.press("Enter"); check("sheet: Enter opens a row", on() == [n, "true"] and pg.locator("#list .sub").count() > 0)
    pg.evaluate("Breaks.pick(Breaks.currentId())"); check("sheet: a redraw keeps the focus and what's open", on() == [n, "true"]); pg.keyboard.press("Enter"); check("sheet: and closes it", on() == [n, "false"])
    pg.click(f'#list .srow[data-group="{n}"] .c-target'); check("sheet: a press anywhere on the row does too", on() == [n, "true"]); y = lambda: pg.locator("#list .smore").nth(3).bounding_box()["y"]
    pg.evaluate("document.querySelector('#list').style.minHeight = '2000px'; scrollTo(0, 200)"); pg.wait_for_timeout(50); was = y(); pg.locator("#list .smore").nth(3).click(); check(f"sheet: the row pressed stays put as the one over it closes ({was}, {y()})", abs(y() - was) < 2)
    pg.click("#list .gstripe"); pg.wait_for_selector("#gvback"); check("sheet: a spot's page opens, with its target", "target" in pg.inner_text("#gv") and "price" not in pg.inner_text("#gv .gvhead, #gv").split("of break")[0]); pg.click("#gvback")
    check("sheet: and Back has the spot still open", pg.locator("#list .srow.open").count() == 1)
    pg.click("#bedit"); check("sheet: an edit has the same spot open, and Search in the bar across the page", pg.locator(f"#list {'.srow' if EDITS else '.tcard'}.open").count() == 1 and pg.locator("#toolbar.editing + .rlow #summary").count() == 1 and pg.is_hidden("#viewsheet")); pg.click("#ecancel")
    check("sheet: and so has the sheet after it", pg.locator("#list .srow.open").count() == 1 and pg.locator("#list .tcard").count() == 0)
    # Search is right over the sheet, whatever is pinned.
    near = lambda: pg.evaluate("() => { const r = (q) => document.querySelector(q).getBoundingClientRect(); return [r('.psheet').top - r('#q').bottom, r('#q').top]; }")
    a = near(); pg.fill("#q", "tem"); c = near(); pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter"); e = near()
    check(f"sheet: Search is right over it, and stays there ({a}, {c}, {e})", all(0 <= x[0] <= 10 for x in (a, c, e)) and a[1] == c[1] == e[1])
    check(f"sheet: a pinned player's spot is open to her, and can't be closed ({text(pg, '#summary')})", pg.locator("#list .srow").count() == 1 and pg.locator("#list .sub").count() == 1 and pg.get_attribute("#list .smore", "aria-disabled") == "true" and "1 of" in pg.text_content("#count"))
    pg.click("#clear"); pg.fill("#q", "gotham"); check("sheet: a team's name leaves its spot closed", pg.locator("#list .srow").count() == 1 and pg.locator("#list .sub").count() == 0); pg.fill("#q", "zzz"); pg.click("[data-clear-all]")
    pg.click('#list [data-psort="name"]'); check("sheet: its headings sort it", pg.get_attribute("#list .c-name", "aria-sort") == "ascending" and pg.evaluate("document.activeElement.dataset.psort") == "name" and [r[0] for r in rows(pg)] == sorted(r[0] for r in rows(pg)) and "A–Z" in pg.inner_text("#sortbtn"))
    if PRICE:
        pg.click('#list [data-psort="value"]'); pg.click("#sortbtn"); items = pg.locator(".sortmenu [role=menuitemradio]").evaluate_all("l => l.map((x) => [x.textContent.trim(), x.getAttribute('aria-checked')])")
        check(f"sheet: sorted by its Target heading, Sort by has Price ({items})", items == [["A–Z", "false"], ["Price", "true"]] and pg.inner_text("#sortbtn").strip().startswith("Price") and pg.get_attribute("#list th.c-target", "aria-sort") == "descending" and pg.inner_text("#list th.c-target").upper().startswith("TARGET")); pg.keyboard.press("Escape")
    tip = pg.locator(".bplan .binfo").first; tip.click(); check("sheet: a box's (i) says what it holds", tip.get_attribute("aria-expanded") == "true" and "auto" in pg.locator(".bplan .btip").first.inner_text()); pg.context.close()

    for w in (1280, 900, 390, 320):
        for kind in ("team", "player"):
            pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 60, 150); add_box(pg, "Crown Royale Hobby Box", 4); pg.fill("#fee", "11.5"); big = list(costs(pg))
            pick_players(pg, [(big[0], 1), (big[1], 1)]); pg.click("#eadd"); pg.fill("#ename", "A spot with quite a long name, 40 letters"); pg.click("#ecreate"); pg.click(f'[data-btype="{kind}"]'); pg.click("#esave"); pg.locator("#list .smore").first.click()
            box = lambda q: pg.locator(q).first.bounding_box(); p, s = box(".bplan"), box(".psheet"); beside = p["x"] >= s["x"] + s["width"] and p["y"] < s["y"]
            check(f"sheet at {w}px, {kind}: the costs are {'beside it' if w >= 900 else 'over it'}, and it fits", fits(pg) and (beside if w >= 900 else p["y"] + p["height"] <= s["y"]))
            if w < 600 and PRICE: check(f"sheet at {w}px, {kind}: Sort has Price ({pg.inner_text('#viewsheet')})", " ".join(pg.inner_text("#viewsheet").split()) == "Sort: Price")
            if w < 600: check(f"sheet at {w}px, {kind}: what's pressed is 44px tall", all(x.bounding_box()["height"] >= 44 for q in (".bplan .bbtn", ".bplan .binfo", "#list .smore", "#list .psort", "#viewsheet") for x in pg.locator(q).all()))
            pg.click("#bdelete"); check(f"sheet at {w}px, {kind}: the question about deleting fits", "Delete this break?" in pg.inner_text(".pacts") and fits(pg)); pg.context.close()


def test_edit_sheet(browser, base):
    """A break is edited in its price sheet, with the editor in the costs' place (#248)."""
    if not EDITS: return
    data = stand_ins(); data[ONE]["Cards"]["Players"][0] = ["L"]  # a team's card, with no player
    top = lambda pg, q: pg.evaluate("(q) => document.querySelector(q).getBoundingClientRect().top", q)
    amounts = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#list tbody tr')].map((r) => [...r.querySelectorAll('.c-num')].map((c) => c.textContent))")
    fits = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#list *, #beditor *, #toolbar *')].every((e) => e.matches('.vh, .btip, .suggest *') || e.getBoundingClientRect().right <= innerWidth)")
    boxes = ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4)

    for w in (1280, 900, 390, 320):
        wide = w >= 900; say = lambda x: f"edit sheet at {w}px: {x}"
        pg = open_page(browser, base, data, w=w); pg.click("#bnew")
        check(say("a new break has an empty sheet with its headings, beside or under the editor"), [x.inner_text().split()[0] for x in pg.locator("#list thead th:not(.c-rank)").all() if x.is_visible()] == (["SPOT", "SHARE", "TARGET", "ASKING"] if w > 600 else ["SPOT", "TARGET", "ASKING"]) and pg.locator("#list tbody tr").count() == 0 and pg.text_content("#count") == "0 spots" and pg.text_content(TOTAL) == "$0" and fits(pg))
        p, s = pg.locator("#beditor").bounding_box(), pg.locator(".psheet").bounding_box(); bar = pg.locator("#toolbar").bounding_box()
        check(say("the bar is across the page"), (p["x"] >= s["x"] + s["width"] and bar["y"] + bar["height"] <= min(p["y"], s["y"])) if wide else p["y"] + p["height"] <= bar["y"] < s["y"])
        pg.click("#ecancel"); new_break(pg, "Friday", *boxes); pg.evaluate("scrollTo(0, 0)")
        # Going in and out, what's in view keeps its place.
        hold = "#list .srow" if wide else "#breakbar"; was = top(pg, hold); pg.click("#bedit"); now = top(pg, hold)
        check(say(f"Edit leaves {'the rows' if wide else 'the panel'} where {'they were' if wide else 'it was'} ({was}, {now})"), abs(was - now) < 2)
        check(say("the name has the focus, in view, under the bars"), pg.evaluate("() => { const r = document.activeElement.getBoundingClientRect(); return document.activeElement.id === 'bnamein' && r.top >= document.querySelector('#ehead').getBoundingClientRect().bottom && r.bottom <= innerHeight; }"))
        k = pg.locator("#list .srow").evaluate_all("(l) => l.findIndex((r) => r.dataset.group === 'Gotham FC')")
        before = pg.locator("#q").bounding_box()["x"], top(pg, "#list"), pg.locator("#toolbar").bounding_box()["height"]
        if not wide: pg.locator("#list .srow").nth(k).evaluate("(x) => x.scrollIntoView({ block: 'center' })"); pg.wait_for_timeout(80); before = before[0], top(pg, "#list"), before[2]
        pg.locator("#list .srow").nth(k).click(position={"x": w // 4, "y": 20}); after = pg.locator("#q").bounding_box()["x"], top(pg, "#list"), pg.locator("#toolbar").bounding_box()["height"]
        check(say(f"selecting a spot moves nothing ({before}, {after})"), abs(after[1] - before[1]) < 2 and after[0] == before[0] and (not wide or after[2] == before[2]))
        box = pg.locator("#list .srow .ck").nth(k); name = pg.locator("#list .srow .pn").nth(k).inner_text().title().replace(" Fc", " FC")
        check(say("a press on a row ticks its box, which has the spot's name, and opens nothing"), box.is_checked() and box.get_attribute("aria-label").lower() == f"select {name}".lower() and pg.locator("#list .sub").count() == 0 and box.evaluate("(x) => x === document.activeElement"))
        pg.locator("#list .srow").nth(k).locator(".c-more").click(position={"x": 3, "y": 3}); subs = pg.locator("#list .sub .ck")
        check(say("its end opens it, and its players are ticked with it"), subs.count() > 1 and all(x.is_checked() for x in subs.all()) and box.is_checked())
        pg.locator("#list .sub", has=pg.locator(".ck")).first.locator(".pname").click(); n = subs.count()
        check(say("a press on a player's row takes her out, and the spot is partly selected"), not subs.first.is_checked() and all(x.is_checked() for x in subs.all()[1:]) and not box.is_checked() and box.evaluate("(x) => x.indeterminate") and f"{n} players · {n - 1} selected" in pg.locator("#list .srow").nth(k).inner_text() and f"{n} players, {n - 1} selected" in pg.locator("#list .srow").nth(k).locator(".smore").get_attribute("aria-label"))
        pg.locator("#list .smore").nth(k).click(); check(say("closed, it still says so"), pg.locator("#list .sub").count() == 0 and f"{n - 1} selected" in pg.locator("#list .srow").nth(k).inner_text())
        box.click(); check(say("its box then takes all of it"), box.is_checked() and not box.evaluate("(x) => x.indeterminate") and pg.locator("#list .sel").count() == 1); check(say("it fits"), fits(pg))
        if not wide: check(say("what's pressed is 44px tall"), pg.evaluate("() => [...document.querySelectorAll('#beditor :is(button, input, select), #toolbar :is(button, input), #list :is(.smore, .psort, .srow), #summary button')].filter((x) => x.offsetParent && !x.matches('.ck')).every((x) => x.getBoundingClientRect().height >= 44)"))
        pg.keyboard.press("Space"); check(say("Space clears it, and the bar is empty again"), not box.is_checked() and pg.locator("#eclear").count() == 0)
        # Closed from further down, the same row stays.
        pg.evaluate("() => { document.querySelector('#list').style.minHeight = '1800px'; scrollTo(0, scrollY + document.querySelectorAll('#list .srow')[3].getBoundingClientRect().top - 300); }"); pg.wait_for_timeout(80)
        row = f"""#list .srow[data-group="{pg.evaluate("() => [...document.querySelectorAll('#list .srow')].find((r) => r.getBoundingClientRect().top >= document.querySelector('#toolbar').getBoundingClientRect().bottom).dataset.group")}"]"""; was = top(pg, row); pg.click("#ecancel"); now = top(pg, row); check(say(f"Close leaves the rows where they were ({was}, {now})"), abs(was - now) < 2)
        pg.context.close()

    for kind in ("team", "player"):
        say = lambda x: f"edit sheet, a {kind} break: {x}"; pg = open_page(browser, base, data, w=1280); new_break(pg, "Friday", *boxes); pg.click("#bedit"); pg.click(f'[data-btype="{kind}"]')
        # While a number is typed, the sheet and the totals follow, and the caret stays.
        line = pg.locator("#breakbar .bline[data-prod]", has_text="Prizm"); live = lambda: [pg.text_content(x) for x in (TOTAL, EVEN, "#bboxsum", "#pricesum", "#goalsum", "#feesum")]
        for what, el, at in (("a price", line.locator(".bprice"), 1), ("Profit", pg.locator("#goal"), 0), ("Fees", pg.locator("#fee"), 0), ("a quantity", line.locator(".bqty"), 1), ("Miscellaneous", pg.locator("#price"), 0)):
            el.focus(); el.evaluate("(x, at) => { x.mine = true; x.setSelectionRange(at, at); }", at); was = amounts(pg), live(); pg.keyboard.type("1")
            check(say(f"typing {what} changes the sheet and the totals, and keeps the caret ({live()})"), amounts(pg) != was[0] and live()[0] != was[1][0] and pg.evaluate("[document.activeElement.mine, document.activeElement.selectionStart]") == [True, at + 1])
        for other in ("25", "12.50"):
            pg.fill("#price", other); whole = live(); sums = pg.locator("#beditor .bline:not(.bcost) .bsum").all_text_contents(); sheet = amounts(pg); nums = [dollars(x)[0] for x in whole]
            check(say(f"the lines add up to the target ({whole}, {sums})"), abs(sum(nums[2:]) - nums[0]) < 0.51 and abs(sum(dollars(" ".join(sums))) - nums[2]) < 0.01 and len({"." in x for x in whole[2:] + sums}) == 1 and ("." in whole[2]) == ("." in other))
            pg.click("#esave"); said = pg.locator(".bplan dd").all_text_contents()
            check(say(f"Save changes none of them ({said})"), [pg.text_content("#btotal"), pg.text_content("#bplaneven")] == whole[:2] and sorted(said) == sorted(sums + whole[3:]) and sorted(amounts(pg)) == sorted(sheet)); pg.click("#bedit")
        pg.click('#list [data-psort="name"]'); check(say("its headings sort it, as Sort by does"), "A–Z" in pg.inner_text("#sortbtn") and pg.get_attribute("#list .c-name", "aria-sort") == "ascending"); pg.click("#sortbtn"); pg.click('[data-sort="value"]')
        if PRICE: check(say("and Sort by calls the other Price"), pg.inner_text("#sortbtn").strip().startswith("Price") and pg.get_attribute("#list th.c-target", "aria-sort") == "descending")
        check(say("and back"), pg.get_by_role("columnheader", name="Target").get_attribute("aria-sort") == "descending")
        if kind == "team": pg.click('#list [data-toggle="Gotham FC"]'); check(say("Other cards can't be selected"), pg.locator("#list .sub").last.inner_text().strip().startswith("Other cards") and pg.locator("#list .sub").last.locator(".ck").count() == 0); pg.keyboard.press("Escape"); check(say("Escape closes a spot"), pg.locator("#list .sub").count() == 0 and pg.is_visible("#beditor"))
        pg.evaluate("document.querySelector('#beditor').style.minHeight = '2000px'; scrollTo(0, 900)"); pg.wait_for_timeout(100); h, b = pg.locator("#ehead").bounding_box(), pg.locator("#toolbar").bounding_box()
        check(say("with a tall editor both bars stay in view"), abs(h["y"]) < 1 and abs(b["y"] - h["height"]) < 1); pg.context.close()

    # Thousands, a long name and everything a selection can offer.
    for w in (1280, 900, 390, 320):
        pg = open_page(browser, base, data, w=w); pg.click("#bnew"); add_box(pg, "Prizm Black Hobby", 60, 149.99); add_box(pg, "Crown Royale Hobby Box", 40); pg.fill("#fee", "11.5"); big = list(costs(pg))
        for name, l in (("Stars", big[:2]), ("A spot with quite a long name, 40 letters", big[2:4])): pick_players(pg, [(x, 1) for x in l]); pg.click("#eadd"); pg.fill("#ename", name); check(f"edit sheet at {w}px: naming fits", fits(pg)); pg.click("#ecreate")
        pick_players(pg, [("Stars", 1), ("A spot with quite a long name, 40 letter", 1)]); tall = pg.locator("#toolbar").bounding_box()["height"]
        check(f"edit sheet at {w}px: big amounts and every action fit ({tall})", fits(pg) and pg.locator("#eremove, #eadd, #eeach").count() == 3 and (w < 900 or tall == 60)); pg.context.close()


def test_wording(browser, base):
    """What the shorter wording changed besides words (after v10)."""
    if not PLAIN: return
    pg = open_page(browser, base, stand_ins()); note = lambda *l: pg.evaluate("(lines) => SetStats.boxNote({ lines, gaps: ['Case hits'] })", list(l))
    line = lambda label, n, basis: {"label": label, "n": n, "basis": basis}
    got = note(line("Autos", 1, "Stated"), line("Inserts", 3, "Estimate"), line("Parallels", 6, "Odds"), line("Case hits", 0.1, "Implied")); check(f"box: only what's guaranteed ({got})", got == "1 auto")
    check("box: nothing guaranteed, nothing shown", note(line("Inserts", 3, "Estimate")) == "")
    new_break(pg, "Friday", ("Prizm Black Hobby", 6, 150)); pg.click("#bedit"); label = lambda: pg.text_content("#eadd, #eeach").strip()
    pg.locator("#list [data-selspot]").nth(0).check(); pg.locator("#list [data-selspot]").nth(1).check(); check("bundle: offered for spots", label() == "Bundle" and pg.text_content("#eclear") == "Clear")
    pg.click("#eclear"); check("clear selection: nothing's selected", pg.locator("#list .ck:checked").count() == 0)
    pg.locator("#list [data-toggle]").first.click(); pg.locator("#list [data-selplayer]").first.check(); check("split: offered for one player", label() == "Split"); pg.click("#eclear"); pg.click("#ecancel")
    pg.click("#bcopy"); check("Duplicate: in the summary", pg.input_value("#bnamein") == "Friday copy"); pg.click("#ecancel"); pg.click("#ediscard"); pg.locator(".breakmenu").count() or pg.click("#bstart"); pg.wait_for_selector("#rfinish")
    lines = pg.evaluate("() => { const b = document.querySelector('.rfill').getBoundingClientRect(), l = document.querySelector('.rline.goal').getBoundingClientRect(); return [b.top - l.top, l.bottom - b.bottom]; }"); check(f"bar: the target's line reaches further towards its label ({lines})", lines[1] > lines[0] >= 0)
    sell(pg, 0, 200); pg.locator('[data-rpick="1"]').check(); pg.click("#rrem"); check("Remove: the spot is one of those removed", pg.text_content("#rmore").strip() == "1 removed")
    pg.click("#rfinish"); pg.click("#rfinishyes"); check("Duplicate: on a finished break too", pg.locator("#bcopy").is_visible() and pg.locator("#bspots").count() == 0); pg.context.close()


def test_phone(browser, base):
    check_run_bar(browser, base)
    for w in (390, 320):
        pg = open_page(browser, base, stand_ins(), w=w); pg.click("#bnew"); add_box(pg, "Crown Royale Hobby Box", 2)
        wide = lambda: pg.evaluate("document.documentElement.scrollWidth - innerWidth")
        a = wide(); pg.click("#esave"); b = wide(); check(f"phone: no sideways scrolling at {w}px", a <= 0 and b <= 0); pg.context.close()


NAMED = lambda pg: pg.text_content("#sethead .setbtn").strip()
MENU = lambda pg: pg.evaluate("() => [...document.querySelectorAll('.breakmenu .si:not([data-key=active]):not([data-key=finished]) b')].map((b) => b.textContent)")
ROWS = lambda pg: pg.evaluate("() => [...document.querySelectorAll('#blists tbody tr')].map((r) => [...r.children].map((c) => c.textContent))")
# The index: each part's breaks, [name, what's said of it, its amount].
PART = lambda pg, part: pg.evaluate("""(id) => [...document.querySelectorAll(`[aria-labelledby="${id}"] [data-open]`)].map((r) => [r.querySelector('.bname').textContent, r.querySelector('small').textContent, (r.querySelector('.binum b, .bisales b, td:last-child') || {}).textContent || ''])""", {"selling": "bi-sell", "setup": "bi-set", "finished": "bi-done"}[part])


def new_break(pg, name, *boxes):
    if pg.is_visible("#bnew"): pg.click("#bnew")
    else: pg.click("#bmenu"); pg.click('.breakmenu [data-key="new"]')  # on phones, with the row of products
    pg.fill("#bnamein", name)
    for b in boxes: add_box(pg, *b)
    pg.click("#esave")


def finish(pg):
    pg.click("#bstart"); pg.wait_for_selector("#rfinish"); pg.click("#rfinish"); pg.click("#rfinishyes"); pg.wait_for_selector("#rreopen")


def test_navigation(browser, base):
    """The break's menu, the Active and Finished lists, and one break, one run (#141)."""
    data = stand_ins(); pg = open_page(browser, base, data, w=1280); P, C = ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4)
    check("nav: with no breaks there are boxes to start with, or it says so, and it offers a new one", (pg.is_visible("[data-box]") if INDEX else "0 breaks" in pg.text_content("#list")) and pg.is_visible("#bnew") and not pg.is_visible("#q") and pg.locator("#bmenu").count() == 0)
    new_break(pg, "One", P); new_break(pg, "Two", C); new_break(pg, "Three", P); new_break(pg, "Four", P, C)
    links = pg.evaluate("() => [...document.querySelectorAll('.nlinks a')].filter((a) => a.offsetParent).map((a) => a.textContent)")
    check(f"nav: the break's name is in the header, with its boxes' checklists ({links})", NAMED(pg) == "Four" and (links, pg.locator(f"{COSTS} a").count()) == (([], 2) if ROW else (["Prizm Black", "Crown Royale (incomplete)"], 0)))
    pg.click("#bmenu"); check(f"menu: the last three opened, latest first ({MENU(pg)})", MENU(pg) == ["Four", "Three", "Two"])
    check("menu: the one shown is marked", pg.locator('.breakmenu [aria-checked="true"]').text_content().startswith("Four"))
    if INDEX: check("menu: it ends with Index", pg.text_content('.breakmenu [data-key="active"]') == "Index")
    elif PLAIN: names = [pg.locator(f'.breakmenu [data-key="{k}"]').text_content() for k in ("active", "finished")]; check(f"menu: Active breaks and Finished breaks are names alone ({names})", names == ["Active breaks", "Finished breaks"])
    if INDEX:
        pg.click('.breakmenu [data-key="active"]'); r = PART(pg, "setup")
        check(f"index: every break being set up, with its checklists and target ({r[0]})", [x[0] for x in r] == ["Four", "Three", "Two", "One"] and re.fullmatch(r"Team break · 10 boxes · Prizm Black · Crown Royale( · \d+ spots)?", r[0][1]) is not None and r[0][2].startswith("$1,340"))
        check(f"index: the break is put away, and the title is Breaks alone ({pg.text_content('#sethead')})", not pg.is_visible("#breakbar") and NAMED(pg) == "Breaks" and pg.locator("#bmenu").count() == 0 and not pg.is_visible(".navtabs") and pg.is_visible("#bnew"))
    else:
        pg.click('.breakmenu [data-key="active"]'); r = ROWS(pg)
        check(f"active: every break, with its checklists, status and total ({r[0]})", [x[0][:3] for x in r] == ["Fou", "Thr", "Two", "One"] and r[0][1] == "Prizm Black, Crown Royale" and re.fullmatch(r"Created( · \d+ spots)?" if PLAIN else r"Set up .+", r[0][2]) and r[0][3] == "$1,340")
        check("active: the tab is selected and the break is put away", pg.get_attribute("#tab-active", "aria-selected") == "true" and not pg.is_visible("#breakbar") and not pg.is_visible("#tab-break"))
    pg.locator(ENTRY, has_text="One").first.click(); check("active: a row opens its break", NAMED(pg) == "One" and pg.is_visible("#bstart") and not pg.is_visible("#blists"))
    pg.go_back(); pg.wait_for_timeout(100); check("back: returns to the list", pg.is_visible("#blists") and (INDEX or pg.is_visible("#tab-active")))
    if INDEX: pg.locator(ENTRY, has_text="One").first.click()
    pg.click("#bmenu"); check(f"menu: opening one puts it first ({MENU(pg)})", MENU(pg) == ["One", "Four", "Three"]); pg.click(".breakmenu .si:has-text('One')")

    finish(pg); check("finish: the record is shown under the break's name", NAMED(pg) == "One" and pg.is_visible(".rdoc"))
    pg.click("#bmenu"); check(f"finished: it stays among the last opened, once ({MENU(pg)})", MENU(pg) == ["One", "Four", "Three"])
    if INDEX:
        pg.click('.breakmenu [data-key="active"]'); r = PART(pg, "finished"); row = pg.locator("#blists .btable tbody tr").first.locator("td").all_text_contents()
        check(f"index: a finished break is listed there, with nothing sold ({r}, {row})", len(r) == 1 and r[0][0] == "One" and "Prizm Black · 0 of 6 sold" in r[0][1] and row[:2] == ["$—", "$—"] and pg.locator(".btable tfoot").count() == 0)
        check("index: and no longer set up", [x[0] for x in PART(pg, "setup")] == ["Four", "Three", "Two"])
    else:
        pg.click('.breakmenu [data-key="finished"]'); r = ROWS(pg)
        check(f"finished: it's listed there ({r})", len(r) == 1 and r[0][0].startswith("One") and "6 boxes" in r[0][0] and r[0][1] == "Prizm Black" and r[0][2].startswith("Finished ") and "0 of 6 sold" in r[0][2] and r[0][3] == "$900")
        pg.click("#tab-active"); check("finished: and no longer in Active", [x[0][:3] for x in ROWS(pg)] == ["Fou", "Thr", "Two"])
    again = open_page(browser, base, data, keep=pg.context, w=1280); check("reload: the break opened last is shown", NAMED(again) == "One" and again.is_visible(".rdoc")); again.close()

    # Reopen, Duplicate and Delete.
    if INDEX: pg.locator(ENTRY, has_text="One").locator(NAME).click()
    else: pg.click("#tab-finished"); pg.click(OPENS)
    pg.click("#rreopen"); pg.click("#bmenu"); pg.click('[data-key="active"]')
    check("reopen: it's active again", [x[0] for x in PART(pg, "selling")] == ["One"] if INDEX else any(x[0].startswith("One") and x[2].startswith("Running") for x in ROWS(pg)))
    pg.locator(ENTRY, has_text="One").first.click(); act(pg, "copy")
    check("duplicate: a run's setup opens as a copy", pg.input_value("#bnamein") == "One copy" and pg.locator("#bmenu").count() == 0 and not pg.is_visible("#bnew"))
    pg.click("#ecancel"); pg.click("#ediscard"); check("duplicate: Cancel goes back to the run", NAMED(pg) == "One" and pg.is_visible("#rfinish"))
    act(pg, "delete"); check("delete: a run that's still going is called a run", "Delete this run?" in pg.text_content("#bsummary"))
    pg.click("#rdelyes"); check("delete: the break's setup is back", NAMED(pg) == "One" and pg.is_visible("#bstart"))
    finish(pg); act(pg, "delete"); check("delete: a finished one is called a break", "Delete this break?" in pg.text_content("#bsummary")); pg.click("#rdelyes")
    kept = json.loads(pg.evaluate("localStorage.getItem('bk:breaks')"))["sets"]["mix"]["list"]
    check(f"delete: it's gone, and the one opened before it is shown ({NAMED(pg)})", [b["name"] for b in kept] == ["Two", "Three", "Four"] and NAMED(pg) == "Four" and pg.evaluate("document.activeElement.id") == "bmenu")
    pg.click("#bmenu"); pg.click('[data-key="active"]' if INDEX else '[data-key="finished"]'); check("finished: empty again", not PART(pg, "finished") if INDEX else "0 breaks" in pg.text_content("#blists"))
    pg.click("#bnew"); check("new: from a list, it opens the editor", pg.is_visible("#beditor") and not pg.is_visible("#blists")); pg.click("#ecancel")
    if INDEX: check("new: closing it goes back to the list", pg.is_visible("#blists")); pg.locator(ENTRY, has_text="Four").locator(NAME).click()

    # The checklists.
    if not ROW: pg.click("#tab-lists"); got = pg.evaluate("() => [...document.querySelectorAll('.setmenu .mi')].filter((x) => x.offsetParent).map((x) => x.textContent)")
    if not ROW: check(f"checklists: by year only ({got})", got == ["20262 checklists", "Prizm Black", "Crown Royale (incomplete)"]); pg.keyboard.press("Escape")
    if not ROW: check("checklists: Escape returns to the button", pg.evaluate("document.activeElement.id") == "tab-lists")
    # From a spot's page, the menu opens another break.
    pg.click("#list [data-toggle]"); pg.locator("[data-gvopen]").first.click(); pg.wait_for_selector("#gvback"); pg.click("#bmenu"); pg.click(".breakmenu .si:has-text('Three')")
    check("menu: from a spot's page it opens the other break", NAMED(pg) == "Three" and not pg.is_visible("#gvback") and pg.is_visible("#bstart"))
    # An imported break is shown, whatever was open.
    finish(pg); pg.click("#bmenu"); pg.click('[data-key="active"]')
    import_code(pg, code("BK2:", [{"d": TWO, "n": "", "b": [{"n": "Came in", "t": "team", "b": [["hobby box", 3, 100]], "s": []}]}]))
    check("import: the break is shown in place of a list or a run", NAMED(pg) == "Came in" and pg.text_content("#btotal") == "$300" and not pg.is_visible("#blists")); pg.context.close()


def test_run_before(browser, base):
    """Breaks and runs saved by v1, where one break could be run several times."""
    spot = lambda n: {"name": "Gotham FC", "base": n, "players": [], "state": "open"}
    run = lambda i, fin: {"id": i, "breakId": "a", "name": "Weekly", "set": "Prizm Black + Crown Royale", "boxes": "2 × Prizm Black Hobby", "type": "team", "started": 1766000000000 + int(i[1]), "finished": fin, "spots": [spot(100 * int(i[1]))]}
    was = {"bk:breaks": {"sets": {"mix": {"current": "a", "list": [{"id": "a", "name": "Weekly", "type": "team", "boxes": {f"{ONE}:prizm black hobby".lower(): {"qty": 2, "price": 100}}, "spots": []}, {"id": "b", "name": "Never run", "type": "team", "boxes": {}, "spots": []}]}}},
           "cl:runs": {"sets": {"mix": {"current": None, "list": [run("r1", 1766100000000), run("r2", 1766200000000), run("r3", None)]}}}}
    pg = open_page(browser, base, stand_ins(), storage=was, w=1280)
    check("before: a break that was run shows a run, not its setup", NAMED(pg) == "Weekly" and pg.is_visible(".rdoc"))
    pg.click("#bmenu"); pg.click('[data-key="active"]'); 
    if INDEX: a, f = PART(pg, "selling") + PART(pg, "setup"), PART(pg, "finished"); check(f"before: every run is there ({a}, {f})", sorted(x[0] for x in a) == ["Never run", "Weekly"] and len(f) == 2 and "2025" in f[0][1])
    else: a = ROWS(pg); pg.click("#tab-finished"); f = ROWS(pg); check(f"before: every run has a row ({len(a)} active, {len(f)} finished)", sorted(x[0][:6] for x in a) == ["Never ", "Weekly"] and [x[3] for x in f] == ["$200", "$100"] and "2025" in f[0][2])
    (pg.locator(f"#blists .btable {NAME}") if INDEX else pg.locator(OPENS)).first.click(); act(pg, "delete"); pg.click("#rdelyes")
    kept = json.loads(pg.evaluate("localStorage.getItem('bk:breaks')"))["sets"]["mix"]["list"]
    check("before: deleting one run keeps the break for the others", [b["id"] for b in kept] == ["a", "b"] and pg.is_visible("#bmenu")); pg.context.close()


ALL = lambda doc, t: True  # noqa: E731


def test_loading(browser, base):
    """Each view opens with only what it needs, and nothing changes as the rest arrives (#150)."""
    data = stand_ins(); first = open_page(browser, base, data)
    pg = open_page(browser, base, data, hold=ALL, wait=False)
    check("loading, no breaks: says so at once, without the search", ("Start with a box" in pg.inner_text("#blists") if INDEX else "0 breaks" in pg.text_content("#list")) and not pg.is_visible("#q")); pg.context.close()

    new_break(first, "One", ("Prizm Black Hobby", 6, 150)); one = costs(first)
    new_break(first, "Both", ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4, 110)); both = costs(first)
    keep = first.context

    # A setup: its name at once; its costs once both of its sets are there, in either order.
    for late in (ONE, TWO):
        pg = open_page(browser, base, data, keep=keep, hold=ALL, wait=False)
        text = pg.text_content("#bsummary")
        check(f"loading, a setup, {late[:6]}: its name and boxes are there at once ({text})", "Both" in pg.text_content("#bmenu") and "10 boxes" in text and "$—" in text and pg.text_content("#list") == "Loading…" and pg.is_visible("#q"))
        pg.release(lambda d, t: d == "list"); pg.release(lambda d, t: d != late)
        text = pg.text_content("#bsummary")
        check(f"loading, a setup, {late[:6]}: no total or costs with one set missing, and no box called removed", "$—" in text and "Renamed" not in text and pg.locator("#bstart").count() == 0 and pg.text_content("#list") == "Loading…")
        pg.fill("#q", "a"); pg.release()
        check(f"loading, a setup, {late[:6]}: what's typed stays and is used", pg.input_value("#q") == "a" and pg.locator(SPOT).count() > 0 and pg.evaluate("document.activeElement.id") == "q")
        pg.fill("#q", ""); check(f"loading, a setup, {late[:6]}: the costs are the same", costs(pg) == both and pg.text_content("#btotal") == "$1,340"); pg.close()

    # A setup waits only for its own set, and what follows changes nothing.
    first.evaluate("Breaks.pick(Breaks.list().find((b) => b.label === 'One').id)")
    pg = open_page(browser, base, data, keep=keep, hold=lambda d, t: d == TWO, wait=False); pg.wait_for_selector(SPOT)
    check("loading, one set: open without the other", costs(pg) == one and pg.text_content("#btotal") == "$900")
    pg.locator("#list [data-toggle]").first.focus(); pg.locator("#list [data-toggle]").first.click(); pg.evaluate("(q) => { document.querySelector('#list').mine = document.querySelector(q); }", SPOT)
    pg.set_viewport_size({"width": 1100, "height": 400}); pg.evaluate("window.scrollTo(0, 120)"); pg.release()
    check("loading, one set: the other's arrival leaves the page as it is", pg.evaluate("(q) => document.querySelector('#list').mine === document.querySelector(q) && !!document.activeElement.dataset.toggle && document.querySelector(q + '.open') != null && window.scrollY === 120", SPOT) and costs(pg) == one)
    n = [d for _, d, t in pg.asked if t == "Cards"]; check(f"loading, one set: its set is read first ({n})", n == [ONE, TWO]); pg.close()

    # Editing: typed, chosen and opened stay.
    pg = open_page(browser, base, data, keep=keep, hold=lambda d, t: d == TWO, wait=False); pg.wait_for_selector(SPOT)
    pg.click("#bedit"); pg.fill("#bnamein", "One more"); pg.locator("#badd").type("o"); pg.wait_for_timeout(50)
    check(f"loading, editing: more boxes are on their way ({pg.locator('#baddlist li').all_text_contents()})", pg.locator("#baddlist li").all_text_contents() == ["Loading…"])
    pg.release(lambda d, t: t == "Products")
    check("loading, editing: they join the open list, and what's typed stays in focus", pg.locator("#baddlist li").all_text_contents() == ["Crown Royale Hobby Box"] and pg.input_value("#badd") == "o" and pg.input_value("#bnamein") == "One more" and pg.evaluate("document.activeElement.id") == "badd")
    pg.press("#badd", "Enter"); pg.locator(".bline[data-prod]", has_text="Crown").locator(".bqty").fill("4")
    check("loading, editing: a box whose cards are missing takes the total and costs away", pg.text_content(TOTAL) == "$—" and pg.text_content("#bboxsum") == "$—" and pg.text_content("#list") == "Loading…")
    pg.release()
    check("loading, editing: then they're the same, with the quantity still in focus", costs(pg) == both and pg.text_content(TOTAL) == "$1,340" and pg.evaluate("document.activeElement.classList.contains('bqty') && document.activeElement.value") == "4")
    check("loading, editing: and the box says what's in it", pg.locator(".bline[data-prod]", has_text="Crown").locator(".binfo").count() == 1)
    pg.click("#ecancel"); pg.click("#ediscard"); pg.close()

    # A draft whose own box is still on its way, left by a window that was closed.
    left = open_page(browser, base, data, keep=keep); left.evaluate("Breaks.pick(Breaks.list().find((b) => b.label === 'Both').id)"); left.click("#bedit"); left.close()
    pg = open_page(browser, base, data, keep=keep, hold=ALL, wait=False)
    check("loading, a draft: its boxes are there, on their way", pg.locator(".bline.waits").count() == 2 and "Loading…" in pg.locator(".bline.waits").first.text_content() and pg.locator(".bswap").count() == 0 and pg.text_content(TOTAL) == "$—")
    pg.fill("#bnamein", "Both now"); pg.evaluate("document.querySelector('#bnamein').setSelectionRange(2, 2)"); pg.release(); pg.release()
    check("loading, a draft: then they're ordinary lines, and the caret hasn't moved", pg.locator(".bline[data-prod]").count() == 2 and pg.locator(".bline.waits").count() == 0 and pg.evaluate("[document.activeElement.id, document.activeElement.value, document.activeElement.selectionStart]") == ["bnamein", "Both now", 2] and costs(pg) == both)
    pg.click("#ecancel"); pg.click("#ediscard"); pg.close(); first.wait_for_timeout(200)

    # A run needs nothing.
    first.evaluate("Breaks.pick(Breaks.list().find((b) => b.label === 'Both').id)"); first.click("#bstart"); first.wait_for_selector("#rfinish"); left = len(both)
    for how, args in (("held back", {"hold": ALL}), ("offline", {"broken": {ONE, TWO, "list"}})):
        pg = open_page(browser, base, data, keep=keep, wait=False, **args); pg.wait_for_timeout(100)
        check(f"loading, a run, {how}: every spot is there at once", pg.locator("#list .group").count() == left and "Loading" not in pg.text_content("main") and "Both" in pg.text_content("#bmenu"))
        pg.locator("#list .ck:not(:checked)").first.click(); sale(pg)
        check(f"loading, a run, {how}: a spot can be sold", re.search(r"[12] spot" if PLAIN else r"[12] of", pg.text_content("#rsold h2")) is not None); left -= 1
        if how == "offline":
            out = export_code(pg); check("loading, a run, offline: it can be exported", re.match(r"(RN1|BK3):" if GEAR else "RN1:", out) is not None)
        pg.close()

    # A spot's page: its sets, and it stays open while they come.
    pg = open_page(browser, base, data, keep=keep, hold=lambda d, t: d == TWO, wait=False)
    pg.locator("#list [data-toggle]:visible").first.click(); pg.locator("#list [data-gvopen]").first.click()
    text = pg.text_content("#gv"); check(f"loading, a run's spot: open, with its cards on their way", "Loading…" in text and "0 cards" not in text and pg.is_visible("#gvback") and not pg.is_visible("#rcols"))
    pg.release(); text = pg.text_content("#gv")
    check("loading, a run's spot: then the cards of both sets", "Loading" not in text and "Prizm Black · " in text and "Crown Royale · " in text); pg.close()
    broken = {TWO}; pg = open_page(browser, base, data, keep=keep, broken=broken, wait=False)
    pg.locator("#list [data-toggle]:visible").first.click(); pg.locator("#list [data-gvopen]").first.click(); pg.wait_for_selector("#gv [data-retry]")
    check("loading, a run's spot: a set that fails is named there", "Loading failed: Crown Royale" in pg.text_content("#gv"))
    broken.clear(); pg.click("#gv [data-retry]"); pg.wait_for_selector("#gv .group"); check("loading, a run's spot: Try again brings them", "Crown Royale · " in pg.text_content("#gv")); pg.close()

    # The lists need only the products, for the totals of what's set up.
    pg = open_page(browser, base, data, keep=keep, hold=lambda d, t: t != "Products", wait=False)
    pg.release(lambda d, t: d == "list"); pg.evaluate("BreakNav.go('active')"); pg.wait_for_timeout(100); text = pg.text_content("#blists")
    check(f"loading, the lists: totals from the products alone ({text})", "$900" in text and "$1,340" in text and ("Crown Royale" in text if INDEX else "Prizm Black, Crown Royale" in text) and "Loading" not in text); pg.close()
    first.click("#rfinish"); first.click("#rfinishyes"); first.wait_for_selector("#rreopen")
    pg = open_page(browser, base, data, keep=keep, broken={ONE, TWO, "list"}, wait=False); pg.wait_for_timeout(100)
    check("loading, a finished break, offline: it's all there, without the search", pg.locator("#rsold").count() == 1 and "$" in pg.text_content("main") and "Loading" not in pg.text_content("main") and not pg.is_visible("#q")); pg.close()
    keep.close()


def test_loading_back(browser, base):
    """The browser's Back to a spot's page: the card opened there and the place on the page are kept while the cards come."""
    data = stand_ins(); pg = open_page(browser, base, data, w=390); new_break(pg, "Both", ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4, 110))
    pg.locator("#list [data-toggle]:visible").first.click(); pg.locator("#list [data-gvopen]").first.click(); pg.wait_for_selector("#gv .group")
    pg.locator("#gv [data-card]").nth(3).click(); pg.evaluate("window.scrollTo(0, 400)"); at = pg.evaluate("[document.querySelector('#gv .card.open [data-card]').dataset.card, window.scrollY]")
    pg.evaluate("() => { const a = document.createElement('a'); a.href = '/nav/dev/nav.js'; a.target = '_top'; document.body.append(a); a.click(); }"); pg.wait_for_url("**/nav.js")
    # A checklist visited in between adds itself to the trail.
    pg.evaluate("() => { const k = Object.keys(sessionStorage).find((x) => x.endsWith('cl:trail')), t = JSON.parse(sessionStorage.getItem(k)); t.list[++t.pos] = { page: 'cards', sig: 'x', all: [{ tab: 'cards', list: null }] }; sessionStorage.setItem(k, JSON.stringify(t)); sessionStorage.removeItem(k.replace('trail', 'arrive')); }")
    pg.go_back(); pg.wait_for_selector("#gv .card.open"); pg.wait_for_timeout(200)
    now = pg.evaluate("[document.querySelector('#gv .card.open [data-card]').dataset.card, window.scrollY]")
    check(f"loading, coming back: the same card and place ({at} {now})", now == at); pg.context.close()


def test_two_tabs(browser, base):
    """Two tabs on one break: a change in one reaches the other, and neither changes it back. Opening another break moves only that tab."""
    data = stand_ins(); a = open_page(browser, base, data, w=1280); new_break(a, "One", ("Prizm Black Hobby", 6, 150)); new_break(a, "Two", ("Crown Royale Hobby Box", 4))
    b = open_page(browser, base, data, keep=a.context, w=1280)
    def both(what, one, two=None):
        a.wait_for_timeout(300); check(f"two tabs: {what} ({NAMED(a)}, {NAMED(b)})", (NAMED(a), NAMED(b)) == (one, two or one) and (two or (a.is_visible("#rfinish") == b.is_visible("#rfinish") and a.is_visible(".rdoc") == b.is_visible(".rdoc"))))
    both("both show the break saved last", "Two"); a.click("#bstart"); both("started", "Two"); check("two tabs: the other shows the run too", b.is_visible("#rfinish"))
    open_break(a, "One"); both("another one opened, in that tab only", "One", "Two"); a.reload(); a.wait_for_selector("#bedit"); both("and after a reload", "One", "Two")
    open_break(a, "Two"); both("and back", "Two")
    a.click("#rfinish"); a.click("#rfinishyes"); both("finished", "Two"); act(a, "delete"); a.click("#rdelyes"); both("deleted", "One")
    kept = json.loads(a.evaluate("localStorage.getItem('bk:breaks')"))["sets"]["mix"]["list"]; check("two tabs: a deleted break stays deleted", [x["name"] for x in kept] == ["One"]); a.context.close()


def open_break(pg, name):
    pg.click("#bmenu"); pg.click(f".breakmenu .si:has-text('{name}')")


def test_side_by_side(browser, base):
    """Two windows, each with a break of its own."""
    data = stand_ins(); ctx = browser.new_context(viewport={"width": 1100, "height": 900}); ctx.add_init_script(STAND_IN)
    a = open_page(browser, base, data, keep=ctx); new_break(a, "One", ("Prizm Black Hobby", 6, 150)); new_break(a, "Two", ("Crown Royale Hobby Box", 4)); open_break(a, "One")
    b = open_page(browser, base, data, keep=ctx); open_break(b, "Two"); wait = lambda: a.wait_for_timeout(300)
    kept = lambda k: json.loads(a.evaluate(f"localStorage.getItem('{k}')"))["sets"]["mix"]
    # Setting up.
    a.click("#bedit"); wait(); check("side by side: editing one leaves the other as it was", a.is_visible("#beditor") and not b.is_visible("#beditor") and NAMED(b) == "Two")
    b.click("#bedit"); a.fill("#bnamein", "One A"); b.fill("#bnamein", "Two B"); b.focus("#price"); b.keyboard.type("12"); a.fill("#goal", "50"); wait()
    check("side by side: each has its own edit, and what's typed stays", (a.input_value("#bnamein"), b.input_value("#bnamein"), b.input_value("#price"), a.input_value("#goal")) == ("One A", "Two B", "12", "50") and b.evaluate("document.activeElement.id") == "price")
    a.reload(); a.wait_for_selector("#beditor"); check("side by side: a reload brings back that window's edit", a.input_value("#bnamein") == "One A")
    c = open_page(browser, base, data, keep=ctx); check("side by side: a new window isn't in the others' edits", not c.is_visible("#beditor")); c.close()
    b.close(); wait(); b = open_page(browser, base, data, keep=ctx); check("side by side: an edit whose window was closed comes back in a new one", b.is_visible("#beditor") and b.input_value("#bnamein") == "Two B")
    a.click("#esave"); wait(); check("side by side: saving one leaves the other's edit open", NAMED(a) == "One A" and b.is_visible("#beditor") and b.input_value("#bnamein") == "Two B")
    b.click("#esave"); wait(); check("side by side: both are saved", {x["name"] for x in kept("bk:breaks")["list"]} == {"One A", "Two B"} and not kept("bk:breaks")["drafts"] and (NAMED(a), NAMED(b)) == ("One A", "Two B"))
    # Selling.
    a.click("#bstart"); b.click("#bstart"); a.wait_for_selector("#rfinish"); b.wait_for_selector("#rfinish"); wait()
    b.locator('[data-rpick="1"]').check(); price(b, 77); sell(a, 0, 100); wait()
    check("side by side: a sale in one leaves what's selected and typed in the other", b.input_value("#rprice") == "77" and b.is_checked('[data-rpick="1"]') and b.evaluate("document.activeElement.id") == "rprice")
    b.click(SELL); wait(); sold = {r["name"]: [s["price"] for s in r["spots"] if s["state"] == "sold"] for r in kept("cl:runs")["list"]}
    check(f"side by side: each sale is in its own break ({sold})", sold == {"One A": [100], "Two B": [77]} and (NAMED(a), NAMED(b)) == ("One A", "Two B"))
    # Both at the same moment, before either has heard of the other's.
    held = "window.addEventListener('storage', (e) => { if (window.deaf) e.stopImmediatePropagation(); }, true); window.deaf = false;"
    ctx.add_init_script(held); a.reload(); a.wait_for_selector("#rfinish"); check("side by side: a reload stays with that window's run", NAMED(a) == "One A")
    a.evaluate("window.deaf = true"); sell(b, 2, 60); wait(); sell(a, 3, 30); wait(); sold = {r["name"]: sum(s["state"] == "sold" for s in r["spots"]) for r in kept("cl:runs")["list"]}
    check(f"side by side: neither sale is lost when they're made at once ({sold})", sold == {"One A": 2, "Two B": 2}); a.evaluate("window.deaf = false")
    # Each one's Whatnot show, asked for at the same time.
    for pg in (a, b): pg.wait_for_selector("#wshow option[value=S1]", state="attached"); pg.select_option("#wshow", "S1")
    wait(); n = [pg.evaluate("wn.asked.filter((x) => x[0] === 'sales').length") for pg in (a, b)]
    for pg in (a, b): pg.evaluate("void Whatnot.poll()")
    wait(); more = [pg.evaluate("wn.asked.filter((x) => x[0] === 'sales').length") for pg in (a, b)]
    check(f"side by side: both ask Whatnot for their orders ({n}, {more})", more == [x + 1 for x in n]); ctx.close()


def test_navigation_fits(browser, base):
    data = stand_ins(); long = "The very long Friday night break with all the boxes in it, W"
    for w in (1280, 1000, 760, 601, 390, 320):
        pg = open_page(browser, base, data, w=w); new_break(pg, "One", ("Prizm Black Hobby", 6, 150)); finish(pg); new_break(pg, long[:60], ("Prizm Black Hobby", 6, 150), ("Crown Royale Hobby Box", 4))
        ok = lambda: pg.evaluate("""() => { const n = document.querySelector('.navtabs'), v = [...n.querySelectorAll('button, a')].filter((e) => e.offsetParent), r = v.map((e) => e.getBoundingClientRect());
            return document.documentElement.scrollWidth <= innerWidth && r.every((x) => x.right <= innerWidth) && r.every((x, i) => !i || x.left >= r[i - 1].right || x.top >= r[i - 1].bottom) && (innerWidth > 600 || r.every((x) => x.height >= 44)); }""")
        got = {"break": ok()}; bar, head = pg.locator(f"{COSTS} a").count(), pg.locator(".nlinks a:visible").count()
        pg.click("#bstart"); pg.wait_for_selector("#rfinish"); got["run"] = ok(); runbar = pg.locator(".bchip a").count()
        pg.evaluate("scrollTo(0, 0)"); pg.wait_for_timeout(100)  # the menu closes when the page scrolls
        pg.click("#bmenu"); got["menu"] = pg.evaluate("() => { const r = document.querySelector('.breakmenu').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; }")
        pg.click('[data-key="active"]'); got["active"] = ok(); got["rows"] = pg.evaluate("() => [...document.querySelectorAll('#blists [data-open] button')].every((b) => b.getBoundingClientRect().height < 130)")
        INDEX or pg.click("#tab-finished"); got["finished"] = ok()
        check(f"nav at {w}px: it fits ({got})", all(got.values()))
        check(f"nav at {w}px: each checklist is linked once, in the header or the boxes ({head}, {bar})", (head, bar) in ((2, 0), (0, 2)) and runbar == bar and (w > 600 or bar == 2)); pg.context.close()


def test_dev_and_live(browser, base):
    """On the built site, dev and live are different copies with their own saved data (#118)."""
    root = str(wt.ROOT); built = subprocess.run(["bash", "scripts/build-site.sh"], cwd=root, capture_output=True, text=True)
    check(f"site: it builds ({(built.stdout + built.stderr).strip()[-160:]})", built.returncode == 0)
    if built.returncode: return
    site, version = wt.ROOT / "_site", wt.versions.version("live", "break")
    live, numbered = (site / "break/index.html").read_text(), (site / f"break/{version}/index.html").read_text()
    check(f"site: /break/ is {version}, apart from its paths", loose(live) == loose(numbered) and all((site / "break/lib" / f.name).read_text() == f.read_text() for f in (wt.ROOT / f"break/{version}/lib").iterdir()))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site))); threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, data = f"http://127.0.0.1:{srv.server_port}", stand_ins()
    raw = lambda pg: pg.evaluate("() => { const f = document.createElement('iframe'); f.src = 'about:blank'; document.body.append(f); const l = f.contentWindow.localStorage, o = {}; for (let i = 0; i < l.length; i++) o[l.key(i)] = l.getItem(l.key(i)); f.remove(); return o; }")
    of = lambda pg, dev: {k: v for k, v in raw(pg).items() if k.startswith("dev:") == dev}
    def make(pg, name, n):
        pg.click("#bnew"); pg.fill("#bnamein", name); add_box(pg, "Prizm Black Hobby", n, 100); pg.click("#esave")
    # A break saved before the split opens on live, and dev starts empty.
    old = {"bk:breaks": {"sets": {"mix": {"current": "a", "list": [{"id": "a", "name": "Before", "type": "team", "boxes": {f"{ONE}:prizm black hobby".lower(): {"qty": 2, "price": 100}}, "spots": []}]}}}}
    pub = open_page(browser, base, data, storage=old, at="break"); dev = open_page(browser, base, data, keep=pub.context, at="break/dev")
    check("live: a break saved before the split still opens", "Before" in pub.text_content("header") + pub.text_content("#bsummary") and pub.text_content("#btotal") == "$200")
    check("dev: it starts empty", dev.locator("#bnew").count() == 1 and "Before" not in dev.text_content("#sethead"))
    check("dev: it says Dev in the header and the title, and live doesn't", dev.is_visible(".devtag") and "dev" in dev.title() and not pub.is_visible(".devtag") and pub.title() in ("Break", "Before · BRT"))
    was = of(pub, False)
    make(dev, "Test", 5); dev.click("#bstart"); dev.wait_for_selector("#rfinish"); dev.locator("#list .ck").first.check(); sale(dev)
    check(f"dev: a break and a run there are saved under dev's own names ({sorted(of(dev, True))})", {"dev:bk:breaks", "dev:cl:runs"} <= set(of(dev, True)))
    check("dev: and leave live's saved data exactly as it was", of(pub, False) == was and "Before" in pub.text_content("header") + pub.text_content("#bsummary") and pub.locator("#rfinish").count() == 0)
    mine = of(dev, True)
    pub.click("#bstart"); pub.wait_for_selector("#rfinish"); pub.wait_for_timeout(150)
    check("live: a run there leaves dev's as it was", of(dev, True) == mine and "Test" in dev.text_content("#sethead") and "cl:runs" in of(pub, False))
    # Two tabs of dev keep in step, as two of live do.
    a = open_page(browser, base, data, at="break/dev"); b = open_page(browser, base, data, keep=a.context, at="break/dev"); make(a, "Both", 1); b.wait_for_timeout(200)
    check("dev: another tab of dev picks up a change", "Both" in b.text_content("#sethead") + b.text_content("#blists")); a.context.close()
    # The owner's mark, from #owner on one of them.
    if "Nav.owner()" in (site / "break/lib/breaknav.js").read_text():
        o = open_page(browser, base, data, at="break/dev", tail="#owner"); o.click(".rswin a"); o.wait_for_url("**/break/"); o.wait_for_selector("#bnew"); there = o.locator(".rswin [aria-current]")
        check("owner: from dev the switch goes to live, which has it too", there.count() == 1 and there.text_content() == "Live"); o.click(".rswin a"); o.wait_for_url("**/break/dev/"); o.wait_for_selector("#bnew")
        check("owner: one mark for both", "dev:cl:owner" not in raw(o) and raw(o).get("cl:owner") == "true")
        o.evaluate("() => localStorage.removeItem('cl:owner')"); o.reload(); o.wait_for_selector("#bnew"); gone = o.locator(".rswin").count() == 0 or not o.is_visible(".rswin")
        o.evaluate("() => { location.hash = '#owner'; }"); o.wait_for_selector(".rswin a"); check("owner: #owner typed onto an open page is taken too", gone and "#" not in o.url); o.context.close()
    # A code from live opens in dev.
    c = open_page(browser, base, data, storage=old, at="break"); d = open_page(browser, base, data, keep=c.context, at="break/dev")
    import_code(d, export_code(c))
    check("dev: a break exported from live opens there", "Before" in d.text_content("#sethead") and d.text_content("#btotal") == "$200"); c.context.close()
    n = open_page(browser, base, data, keep=pub.context, at=f"break/{version}")
    check(f"/break/{version}/ shares live's saved data", "Before" in n.text_content("header") + n.text_content("#bsummary") and not n.is_visible(".devtag"))
    phone = open_page(browser, base, data, w=320, at="break/dev"); check("dev: its mark fits a phone", phone.evaluate("document.documentElement.scrollWidth <= innerWidth") and phone.is_visible(".devtag"))
    phone.context.close(); pub.context.close(); srv.shutdown()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

    # The site's pages have their parts' versions written in. In the repository, they're the ones versions.json gives the folder.
    def translate_path(self, path):
        if pathlib.Path(self.directory) == wt.ROOT:
            for part, version in LOADS.items():
                path = re.sub(rf"^/{part}/(?:latest|dev|v\d+)/", f"/{part}/{version}/", path)
        return super().translate_path(path)


# What a version brought. An older one, tested before a rollback to it, is spared these.
SINCE = {"test_headings": 4, "test_failure": 3, "test_loading": 3, "test_target": 7, "test_take_out": 7, "test_copy_spots": 8, "test_whatnot": 8, "test_bundle": 8, "test_edit_bars": 9, "test_icons": 9, "test_put_back": 9, "test_add_to_spot": 9, "test_spot_names": 9, "test_own_spot": 10, "test_index_sync": 11, "test_listings": 11, "test_ignored": 11, "test_spot_count": 11, "test_pending": 11, "test_streamer": 11, "test_two_tabs": 11, "test_side_by_side": 11, "test_sheet": 11}
NUMBER = re.search(r"/v(\d+)$", FOLDER)


def main():
    print(f"Testing {FOLDER}")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(wt.ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        for fn in (test_mixed, test_edit_bars, test_icons, test_target, test_unsold_apart, test_take_out, test_put_back, test_copy_spots, test_whatnot, test_listings, test_ignored, test_index, test_index_sync, test_spot_count, test_sell, test_bundle, test_join, test_holds, test_split_and_return, test_edit_split, test_for_sale, test_pending, test_streamer, test_own_spot, test_costs, test_headings, test_row, test_moved_player, test_codes, test_lost_box, test_spot_for_each, test_add_to_spot, test_split_one, test_bundle_two, test_spot_names, test_low_costs, test_failure, test_other_costs_only, test_sheet, test_edit_sheet, test_wording, test_phone, test_navigation, test_run_before, test_loading, test_loading_back, test_two_tabs, test_side_by_side, test_navigation_fits, test_dev_and_live):
            if AS_DEV and fn not in (test_mixed, test_row): continue
            if NUMBER and int(NUMBER[1]) < SINCE.get(fn.__name__, 0): print(f"SKIP {fn.__name__}: new in v{SINCE[fn.__name__]}"); continue
            try: fn(browser, base)
            except Exception as e: check(f"{fn.__name__}: stopped early ({type(e).__name__}: {str(e)[:400]})", False)
        browser.close()
    for e in errors: print("PAGE ERROR " + e)
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    main()
