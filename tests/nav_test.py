"""Headless browser tests for the shared navigation.

Usage:
    python3 tests/nav_test.py          # nav/dev
    python3 tests/nav_test.py nav/v2   # a numbered version

Released pages load nav/latest/ and can't be changed, so every version has to keep doing what they rely on. These checks
are that promise: add to them, but don't loosen one to make a new version pass.

Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
"""
import functools
import http.server
import json
import os
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDER = (sys.argv[1] if len(sys.argv) > 1 else "nav/dev").strip("/")
results, errors = [], []

# Everything a page may call. A name can be added, never taken out.
API = ["mount", "header", "tight", "menu", "sets", "loadSets", "setGroups", "openMenu", "closeMenu", "placeMenu", "menuOpen", "dragClose", "injectStyles"]
SETS = {"years": [
    {"year": "2026", "sets": [
        {"order": 20, "name": "Crown Royale", "sub": "2026 Panini · NWSL", "doc": "two", "url": "https://sets.test/2", "featured": True},
        {"order": 10, "name": "Donruss Optic", "sub": "2026 Panini · NWSL", "doc": "one", "url": "https://sets.test/1", "featured": True},
        {"name": "Unnumbered", "doc": "nine", "url": "https://sets.test/9"},
        {"order": 40, "name": "CONCACAF Collection", "doc": "four", "url": "https://sets.test/4", "featured": True},
        {"order": 30, "name": "Prizm Black", "doc": "three", "url": "https://sets.test/3", "featured": True},
        {"order": 50, "name": "No link", "doc": "five"}]},
    {"year": "2025", "sets": [{"order": 1, "name": "Older", "doc": "old", "url": "https://sets.test/old"}]}, {"year": "2024", "sets": []}]}
PAGE = """<!DOCTYPE html><html lang="en"><head><title>Nav</title><meta name="viewport" content="width=device-width, initial-scale=1"><script src="/widgets/v16/lib/page.js"></script><script src="/%s/nav.js"></script></head>
<body><header id="band"></header><main class="wrap"><div id="panel">Panel</div><div style="height:2000px"></div></main></body></html>"""
# A checklist's header: a line above the name, the set menu, and tabs. Break's: a menu of its own, links, and a button.
SETUP = """() => { window.did = []; const say = (x) => () => did.push(x);
  Nav.mount(document.querySelector('#band'), { tools: [{ id: 'custbtn', label: 'Customize', icon: 'gear', controls: 'drawer' }], fitted: (t) => did.push('fitted ' + t) });
  window.checklist = (on = 'checklist') => ({ sub: '2026 Panini · NWSL', title: 'Prizm Black', panel: 'panel', menu: { id: 'setbtn', says: 'Switch checklist', open: (b) => Nav.menu(b, { label: 'Checklists', cls: 'setmenu', groups: Nav.setGroups({ featured: true, current: 'three' }) }) },
    tabs: ['Checklist', '1/1s', 'Breakdown'].map((label, i) => { const id = ['checklist', 'ones', 'breakdown'][i]; return { id: 'tab-' + id, label, selected: on === id, pick: () => { did.push(id); Nav.header(checklist(id)); } }; }) });
  window.breaks = (more = {}) => ({ title: 'Friday night mix', badge: 'Dev', panel: 'panel', menu: { id: 'bmenu', says: 'Switch break', open: (b) => Nav.menu(b, { label: 'Breaks', cls: 'breakmenu', groups: [
      { heading: 'Recent', items: [{ key: 'a', label: 'Friday night mix', note: 'Team break', current: true, pick: say('a') }, { key: 'b', label: 'Watch <party>', note: 'Player break', current: false, pick: say('b') }] },
      { line: true, items: [{ key: 'active', label: 'Active', note: '3 breaks', more: true, pick: say('active') }] }, { line: true, items: [{ key: 'new', label: 'New break', icon: 'plus', pick: say('new') }, { key: 'copy', label: 'Duplicate', icon: '', pick: say('copy') }] }] }) },
    tabs: [{ id: 'tab-break', label: 'Break', selected: true, pick: say('break') }], links: [{ label: 'Crown Royale', href: 'https://sets.test/2' }, { label: 'Prizm Black', href: 'https://sets.test/3' }], lists: true, action: { id: 'bnew', label: 'New break', pick: say('action') }, ...more }); }"""


def check(name, cond):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def open_page(browser, base, w=1100, setup=True, ctx=None):
    pg = (ctx or browser.new_context(viewport={"width": w, "height": 900})).new_page(); pg.set_default_timeout(5000)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/nav-test.html", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=PAGE % FOLDER))
    pg.route("**/sets.json", lambda r: r.fulfill(content_type="application/json", body=json.dumps(SETS)))
    pg.route("https://sets.test/**", lambda r: r.fulfill(content_type="text/html", body="a set"))
    pg.goto(f"{base}/nav-test.html")
    if setup: pg.evaluate(SETUP); pg.evaluate("(s) => { Nav.sets(s); }", SETS)
    return pg


seen = lambda pg, q: pg.evaluate("(q) => [...document.querySelectorAll(q)].filter((e) => e.offsetParent).map((e) => e.innerText.trim())", q)
did = lambda pg: pg.evaluate("() => did.splice(0)")
focus = lambda pg: pg.evaluate("() => document.activeElement.id")


def test_sheet_stays(browser, base):
    """On a phone a sheet stays open while it's swiped, and when the browser's address bar comes or goes; the page behind keeps still."""
    for h, longer in ((780, False), (420, True)):
        for where in ("sheet", "its end", "beside it"):
            ctx = browser.new_context(viewport={"width": 390, "height": h}, has_touch=True, is_mobile=True); pg = open_page(browser, base, ctx=ctx)
            pg.evaluate("() => Nav.header(checklist())"); pg.tap("#setbtn"); pg.tap('[data-sec="y:2026"]'); pg.wait_for_timeout(100)
            if where == "its end": pg.evaluate("() => { document.querySelector('.sheet').scrollTop = 9999; }")
            top, fits = pg.evaluate("() => { const s = document.querySelector('.sheet'); return [s.getBoundingClientRect().top, s.scrollHeight <= s.clientHeight]; }")
            y = top - 8 if where == "beside it" else h - 40; cdp = ctx.new_cdp_session(pg)
            for i in range(13): cdp.send("Input.dispatchTouchEvent", {"type": "touchMove" if i else "touchStart", "touchPoints": [{"x": 200, "y": max(2, y - i * 10)}]}); pg.wait_for_timeout(16)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); pg.wait_for_timeout(200)
            on, page, sheet = pg.evaluate("() => [Nav.menuOpen(), scrollY, document.querySelector('.sheet')?.scrollTop]")
            check(f"sheet, {'longer than' if longer else 'fits'} the screen, a swipe on {where}: it stays, and the page keeps still", fits != longer and on and page == 0 and (where != "sheet" or not longer or sheet > 0))
            pg.set_viewport_size({"width": 390, "height": h + 56}); pg.wait_for_timeout(100); on = pg.evaluate("() => Nav.menuOpen()")
            pg.set_viewport_size({"width": 800, "height": 390}); pg.wait_for_timeout(100)
            check("sheet: it stays when the address bar goes, and closes on a wide screen", on and not pg.evaluate("() => Nav.menuOpen()")); ctx.close()
    pg = open_page(browser, base); pg.evaluate("() => Nav.header(checklist())"); pg.click("#setbtn"); pg.evaluate("() => scrollTo(0, 100)"); pg.wait_for_timeout(100)
    check("dropdown: it closes when the page scrolls", not pg.evaluate("() => Nav.menuOpen()")); pg.context.close()


def test_left_tab(browser, base):
    """A tab that's left by the browser's Back, so without a click on another, doesn't go on looking selected."""
    ctx = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True); pg = open_page(browser, base, ctx=ctx)
    pg.evaluate("() => Nav.header(checklist())"); pg.tap("#tab-ones"); pg.evaluate("() => Nav.header(checklist('checklist'))")
    colors = pg.evaluate("() => ['checklist', 'ones', 'breakdown'].map((x) => getComputedStyle(document.querySelector('#tab-' + x)).color)")
    check(f"tabs: on a phone, one that was tapped and left looks like the others ({colors})", colors[1] == colors[2] != colors[0])
    check("tabs: the focus goes along", focus(pg) == "tab-checklist"); ctx.close()
    pg = open_page(browser, base); pg.evaluate("() => Nav.header(checklist())"); pg.focus("#custbtn"); pg.evaluate("() => Nav.header(checklist('ones'))")
    check("tabs: focus elsewhere stays where it is", focus(pg) == "custbtn")
    pg.hover("#tab-breakdown"); check("tabs: a mouse still lights one up", pg.evaluate("() => getComputedStyle(document.querySelector('#tab-breakdown')).color") == colors[0]); pg.context.close()


# The row of products, as a checklist and as Break give it. o: what's different in the row; m: in the rest.
ROWS = """() => { window.did = []; const say = (x) => () => did.push(x), versions = { live: 'https://sets.test/live', dev: 'https://sets.test/dev' }, watchlists = { pick: say('watchlists') };
  Nav.mount(document.querySelector('#band'), { tools: [{ id: 'lgbtn', label: 'Icons', text: '?', controls: 'legend' }] });
  window.lists = (o = {}, m = {}) => ({ title: 'Prizm Black', sub: '2026 Panini', panel: 'panel', menu: { id: 'setbtn', says: 'Switch checklist', parts: () => ({ label: 'Checklists', actions: [{ label: 'Export CSV', icon: '', pick: say('csv') }], all: [{ label: 'All checklists', more: true, pick: say('all') }], recent: [{ label: 'Prizm Black', current: true, pick: say('here') }, { label: 'Crown Royale', current: false, pick: say('royale') }] }) },
    tabs: ['Checklist', '1/1s'].map((label, i) => ({ id: 'tab-' + i, label, selected: !i, pick: say(label) })), row: { on: 'checklists', versions, watchlists, ...o }, ...m });
  window.abreak = (o = {}, m = {}) => ({ title: 'Friday night mix', panel: 'panel', menu: { id: 'bmenu', says: 'Switch break', parts: () => ({ label: 'Breaks', recent: [{ label: 'Friday night mix', current: true, pick: say('here') }], actions: [{ label: 'Duplicate', icon: '', pick: say('copy') }] }) },
    tabs: [{ id: 'tab-break', label: 'Break', selected: true, pick: say('break') }], links: [{ label: 'Crown Royale', href: 'https://sets.test/2' }], lists: true, action: { id: 'bnew', label: 'New break', pick: say('new') }, row: { on: 'breaks', versions, ...o }, ...m }); }"""


def test_row(browser, base):
    """The row of products: what the owner, a visitor and an unknown visitor see, and what a page's header becomes under it."""
    def shown(w=1100, **k):
        pg = open_page(browser, base, w=w, setup=False, **k); pg.evaluate(ROWS); pg.evaluate("(s) => { Nav.sets(s); }", SETS); return pg
    draw = lambda pg, js: (pg.evaluate("() => Nav.header(" + js + ")"), pg.wait_for_timeout(50))
    row = lambda pg: seen(pg, ".nrow .prod, .rswin > *, .nrow .custbtn")
    pg = shown(); draw(pg, "lists({ owner: true })")
    check(f"row, owner: both products, the switch, Watchlists and ? ({row(pg)})", row(pg) == ["Checklists", "Breaks", "Live", "Dev", "Watchlists", "?"])
    check("row: the current product is marked, and only that one", pg.evaluate("() => [...document.querySelectorAll('.prod[aria-current]')].map((x) => x.id)") == ["row-checklists"])
    check("row: products are links on the site, in the whole window", pg.evaluate("() => [...document.querySelectorAll('.nrow nav a')].map((a) => [new URL(a.href).pathname, a.target])") == [["/checklists/", "_top"], ["/break/", "_top"]])
    check("row, owner: the switch leads to dev, and says which this is", pg.get_attribute(".rswin a", "href") == "https://sets.test/dev" and seen(pg, ".rswin [aria-current]") == ["Live"] and not pg.evaluate("() => document.querySelector('#band').classList.contains('dev')"))
    if pg.query_selector(".brt"):
        at = lambda: pg.evaluate("() => { const a = document.querySelector('.brt'); return [a.closest('a, button') === null && !a.querySelector('a, button'), document.documentElement.scrollWidth <= innerWidth, getComputedStyle(a.querySelector('.brtt')).display !== 'none', a.getBoundingClientRect().height, a.getBoundingClientRect().width]; }")
        check(f"mark: it's there with its words, and isn't a link ({at()})", at()[:3] == [True, True, True] and pg.get_attribute(".brt svg", "aria-label") == "BRT" and pg.text_content(".brtt") == "Trading cardtoolbox")
        for w in range(1100, 600, -20):
            pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(30)
            if not at()[2]: break
        check("mark: its words go before any product's name does", at()[2] is False and all(pg.is_visible(f"{q} .rl") and pg.query_selector(f"{q} .rl").bounding_box()["width"] > 10 for q in ("#row-breaks", "#row-watchlists")))
        pg.add_style_tag(content=".prod { letter-spacing: 3px !important; }"); pg.set_viewport_size({"width": 320, "height": 800}); pg.wait_for_timeout(100); check(f"mark: on a phone it's alone, and the row fits ({at()})", at()[2] is False and pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth"))
        pg.set_viewport_size({"width": 1100, "height": 800}); pg.wait_for_timeout(100); check("mark: and its words come back", at()[2] is True)
        pg.evaluate("() => Nav.pageTitle('Friday night mix', true)"); check("title: what's open, then the name", pg.title() == "Friday night mix · BRT (dev)")
    pg.click("#row-watchlists"); check("row: Watchlists does what the page says", did(pg) == ["watchlists"])
    if "watchlists.menu" in (ROOT / FOLDER / "nav.js").read_text():
        pg.evaluate("() => { const s = lists({ owner: true }); s.row.watchlists = { menu: true, pick: (b) => { did.push(b.id); Nav.menu(b, { label: 'W', groups: [{ items: [{ label: 'One' }] }] }); } }; Nav.header(s); }"); pg.click("#row-watchlists")
        check("row: Watchlists can be a menu under its button", did(pg) == ["row-watchlists"] and pg.get_attribute("#row-watchlists", "aria-haspopup") == "menu" and pg.get_attribute("#row-watchlists", "aria-expanded") == "true"); pg.keyboard.press("Escape")
    pg.focus("#row-breaks"); draw(pg, "lists({ owner: true, on: 'watchlists' })"); check("row: the focus stays when it's redrawn", focus(pg) == "row-breaks" and pg.get_attribute("#row-watchlists", "aria-current") == "true")
    for who, js in (("a visitor", "owner: false"), ("an unknown visitor", ""), ("a role that isn't true", "owner: 'editors'")):
        draw(pg, "lists({ " + js + " })"); check(f"row, {who}: no Breaks, and no switch", row(pg) == ["Checklists", "Watchlists", "?"])
    draw(pg, "abreak()"); check("row, a visitor on Break: it's there, with no switch, and Watchlists only when the page has it", row(pg) == ["Checklists", "Breaks", "?"])
    draw(pg, "abreak({ go: { breaks: () => did.push('breaks') } })"); pg.click("#row-breaks"); check("row: a page can show a product without leaving", did(pg) == ["breaks"])
    draw(pg, "lists({ owner: true, dev: true })")
    check("row, dev: products and the switch are dev's", pg.evaluate("() => [...document.querySelectorAll('.nrow nav a')].map((a) => new URL(a.href).pathname)") == ["/checklists/dev/", "/break/dev/"] and seen(pg, ".rswin [aria-current]") == ["Dev"] and pg.get_attribute(".rswin a", "href") == "https://sets.test/live" and pg.evaluate("() => document.querySelector('#band').classList.contains('dev')"))
    # Under the row.
    draw(pg, "lists({ owner: true })"); pg.click("#setbtn")
    check(f"title menu: recent, all, actions, whatever order they're given in ({seen(pg, '.titlemenu .mi')})", seen(pg, ".titlemenu .mi") == ["Prizm Black", "Crown Royale", "All checklists", "Export CSV"] and seen(pg, ".titlemenu .mhd") == ["Recent"])
    pg.click(".titlemenu .mi:has-text('All')"); check("title menu: an item does what it says", did(pg) == ["all"])
    check("row: two tabs are shown", seen(pg, ".navtabs .tab") == ["CHECKLIST", "1/1S"])
    draw(pg, "abreak({ owner: true })")
    check("row: one tab isn't, nor links or lists", not pg.is_visible(".navtabs") and pg.get_attribute("#panel", "role") is None and pg.evaluate("() => Nav.tight()"))
    a, b = pg.query_selector("#bmenu").bounding_box(), pg.query_selector("#bnew").bounding_box()
    check("row: the action is beside the title", b["x"] > a["x"] + a["width"] and abs((a["y"] + a["height"] / 2) - (b["y"] + b["height"] / 2)) < 12)
    pg.click("#bnew"); pg.click("#bmenu"); check("title menu: the action is first among the actions, and the switch isn't there", did(pg) == ["new"] and seen(pg, ".titlemenu .mi") == ["Friday night mix", "New break", "Duplicate"]); pg.keyboard.press("Escape")
    pg.set_viewport_size({"width": 390, "height": 800}); pg.wait_for_timeout(100)
    check("row, narrowed to a phone: the action and the switch leave for the title's menu", not pg.is_visible("#bnew") and not pg.is_visible(".rswin"))
    # The letters change after the row is drawn, as when the page's font arrives late.
    pg.evaluate("() => { document.querySelector('.nrowin').style.width = '120px'; document.fonts.dispatchEvent(new Event('loadingdone')); }")
    wide = pg.evaluate("() => document.querySelector('.nrow').className")
    pg.evaluate("() => { document.querySelector('.nrowin').style.width = ''; document.fonts.dispatchEvent(new Event('loadingdone')); }")
    check(f"row: it's measured again when a font arrives ({wide})", "less" in wide and "less" not in pg.evaluate("() => document.querySelector('.nrow').className"))
    # A page that has no row gets the header as it was, also after one that had.
    pg.set_viewport_size({"width": 1100, "height": 800}); pg.wait_for_timeout(50); draw(pg, "abreak({}, { row: undefined, menu: null })")
    check(f"without a row: the header as it was ({seen(pg, '#band button, #band a')})", not pg.is_visible(".nrow") and seen(pg, "#band button, #band a") == ["?", "BREAK", "CROWN ROYALE", "ALL CHECKLISTS", "New break"]); pg.context.close()
    pg = shown(); draw(pg, "lists({}, { row: undefined })"); check("without a row: nothing empty is left for screen readers", pg.evaluate("() => [...document.querySelectorAll('#band nav')].every((n) => !n.offsetParent)")); pg.context.close()
    # Phones.
    for w in (600, 390, 320):
        pg = shown(w); draw(pg, "lists({ owner: true, dev: true })")
        fits = pg.evaluate("() => { const r = document.querySelector('.nrowin'); return document.documentElement.scrollWidth <= innerWidth && r.scrollWidth <= r.clientWidth; }")
        small = pg.evaluate("() => [...document.querySelectorAll('.nrow a, .nrow button')].filter((b) => b.offsetParent).map((b) => [b.id, b.getBoundingClientRect()]).filter(([, r]) => r.height < 44 || r.width < 44).map(([x]) => x)")
        check(f"row at {w}px: it fits, with 44px controls ({small})", fits and not small)
        label = pg.evaluate("() => { const l = document.querySelector('#row-watchlists .rl'); return [l.textContent, l.offsetWidth > 1]; }")
        # At 390px it depends on the letters: Barlow Condensed fits, and a wider font in its place doesn't.
        check(f"row at {w}px: Watchlists has its name, and shows it where it fits ({label})", label[0] == "Watchlists" and (w == 390 or label[1] == (w == 600)))
        pg.click("#setbtn"); check(f"title menu at {w}px: the switch is last", seen(pg, ".sheet .mi")[-2:] == ["Live", "Dev"] and pg.evaluate("() => [...document.querySelectorAll('.sheet a')].map((a) => [a.href, a.getAttribute('aria-current')])") == [["https://sets.test/live", None], ["https://sets.test/dev", "page"]])
        pg.keyboard.press("Escape"); draw(pg, "lists({})"); pg.click("#setbtn"); check(f"title menu at {w}px: a visitor has no switch", "Dev" not in seen(pg, ".sheet .mi")); pg.keyboard.press("Escape")
        n = pg.evaluate("() => { Nav.header(lists({ owner: true })); const a = Nav.versions(); Nav.header(lists({})); return [a.length, a[0].items.length, Nav.versions().length]; }"); check(f"versions at {w}px: a page's own menu can have the owner's switch ({n})", n == [1, 2, 0])
        draw(pg, "abreak({ owner: true }, { menu: null })"); pg.click("#navtitle"); check(f"title at {w}px: with no menu of its own it has the owner's switch, and the action stays", seen(pg, ".sheet .mi") == ["Live", "Dev"] and pg.is_visible("#bnew")); pg.keyboard.press("Escape")
        draw(pg, "abreak({}, { menu: null })"); check(f"title at {w}px: for a visitor it's plain", pg.locator("#sethead button").count() == 0); pg.context.close()


def test_api(browser, base):
    pg = open_page(browser, base, setup=False); has = pg.evaluate("() => Object.keys(Nav)")
    check(f"api: every name pages use is there ({[x for x in API if x not in has]} missing)", all(x in has for x in API))
    got = pg.evaluate("async () => { const s = await Nav.loadSets(); return [s.years.map((y) => [y.title, y.sets.map((x) => x.name)]), s.featured.map((x) => x.name), s.all.length]; }")
    check(f"sets: read from the site, by number, without the unlinked and the empty years ({got[0]})", got[0] == [["2026", ["Donruss Optic", "Crown Royale", "Prizm Black", "CONCACAF Collection", "Unnumbered"]], ["2025", ["Older"]]])
    check(f"sets: the three highest are featured, highest first ({got[1]})", got[1] == ["CONCACAF Collection", "Prizm Black", "Crown Royale"])
    check("sets: with none it's empty rather than an error", pg.evaluate("() => [Nav.sets(null).all.length, Nav.setGroups().length]") == [0, 0])
    pg.evaluate("() => { document.body.insertAdjacentHTML('beforeend', '<button id=x style=\"position:fixed;top:50px;left:50px\">x</button>'); document.querySelector('#x').onclick = (e) => Nav.openMenu(e.target, { label: 'Own', items: '<button class=\"mi\" role=\"menuitem\">One</button><button class=\"mi\" role=\"menuitem\">Two</button>' }); }")
    pg.click("#x"); check("menus: a page can still open one of its own", pg.evaluate("() => Nav.menuOpen() && document.activeElement.textContent") == "One" and pg.get_attribute("#x", "aria-expanded") == "true")
    pg.keyboard.press("ArrowDown"); a = pg.evaluate("() => document.activeElement.textContent"); pg.keyboard.press("Escape")
    check("menus: arrow keys move in it, and Escape closes it and returns", a == "Two" and focus(pg) == "x" and not pg.evaluate("() => Nav.menuOpen()")); pg.context.close()


def test_checklist(browser, base):
    pg = open_page(browser, base); pg.evaluate("() => Nav.header(checklist())")
    check("checklist: its name with the line above, and three tabs", seen(pg, ".setsub") == ["2026 PANINI · NWSL"] and seen(pg, "h1 #setbtn") == ["PRIZM BLACK"] and seen(pg, ".navtabs .tab") == ["CHECKLIST", "1/1S", "BREAKDOWN"] and not seen(pg, ".nact, .tsep, .devtag"))
    check("checklist: Customize opens a dialog", pg.get_attribute("#custbtn", "aria-controls") == "drawer" and pg.get_attribute("#custbtn", "aria-label") == "Customize")
    check("tabs: the selected one names the panel, and takes the keyboard", pg.get_attribute("#panel", "aria-labelledby") == "tab-checklist" and pg.evaluate("() => [...document.querySelectorAll('[role=tab]')].map((t) => t.tabIndex)") == [0, -1, -1])
    pg.focus("#tab-checklist"); pg.keyboard.press("ArrowRight"); a = focus(pg); pg.keyboard.press("End"); b = focus(pg); pg.keyboard.press("ArrowRight")
    check(f"tabs: the arrow keys and End choose one and keep the focus ({a}, {b})", (a, b, focus(pg)) == ("tab-ones", "tab-breakdown", "tab-checklist") and did(pg) == ["ones", "breakdown", "checklist"])
    pg.click("#setbtn"); sec = lambda: pg.evaluate("() => [...document.querySelectorAll('[data-sec]')].map((b) => [b.dataset.sec, b.getAttribute('aria-expanded')])")
    check(f"set menu: Featured is open, the years are closed ({sec()})", sec() == [["featured", "true"], ["y:2026", "false"], ["y:2025", "false"]] and pg.get_attribute("#setbtn", "aria-expanded") == "true")
    check("set menu: the set shown is marked, and has the focus", pg.evaluate("() => document.activeElement.matches('a[aria-current=\"page\"]') && document.activeElement.innerText.startsWith('Prizm Black')"))
    pg.click('[data-sec="y:2026"]'); check("set menu: opening a year closes Featured", sec()[:2] == [["featured", "false"], ["y:2026", "true"]] and len(seen(pg, ".setmenu a")) == 5)
    pg.click(".setmenu a[aria-current=page]:visible"); check("set menu: picking the set shown only closes it", pg.url.endswith("nav-test.html") and not pg.evaluate("() => Nav.menuOpen()") and focus(pg) == "setbtn")
    pg.click("#setbtn"); pg.click('[data-sec="y:2025"]'); pg.click(".setmenu a:visible"); pg.wait_for_url("https://sets.test/old"); check("set menu: a set opens", True); pg.context.close()
    pg = open_page(browser, base); pg.evaluate("() => { Nav.sets(null); Nav.header({ title: 'Checklist <Sandbox>' }); }")
    check("checklist: without sets, a plain name and no row", seen(pg, "h1.setbtn") == ["CHECKLIST <SANDBOX>"] and pg.locator("#sethead button").count() == 0 and not pg.is_visible(".navtabs")); pg.context.close()


def test_break(browser, base):
    pg = open_page(browser, base); pg.evaluate("() => Nav.header(breaks())")
    check("break: name, mark, tab, links, checklists and button", seen(pg, "#bmenu, .devtag, .navtabs .tab, .nact") == ["FRIDAY NIGHT MIX", "DEV", "BREAK", "CROWN ROYALE", "PRIZM BLACK", "ALL CHECKLISTS", "New break"] and not pg.evaluate("() => Nav.tight()"))
    check("break: a link opens in the whole window", pg.evaluate("() => [...document.querySelectorAll('.nlinks a')].every((a) => a.target === '_top')"))
    pg.click("#bnew"); pg.click("#tab-break"); check("break: the button and the tab do what they're given", did(pg) == ["action", "break"])
    pg.click("#bmenu"); check(f"menu: text is shown as text ({seen(pg, '.breakmenu .si b')})", seen(pg, ".breakmenu .si b") == ["Friday night mix", "Watch <party>"] and seen(pg, ".breakmenu .mhd") == ["Recent"])
    check("menu: a choice of one says which", pg.evaluate("() => [...document.querySelectorAll('[role=menuitemradio]')].map((x) => x.getAttribute('aria-checked'))") == ["true", "false"])
    for k in ("b", "active", "new", "copy"):
        if not pg.evaluate("() => Nav.menuOpen()"): pg.click("#bmenu")
        pg.click(f'.breakmenu [data-key="{k}"]')
    check("menu: each item does its own, and closes it", did(pg) == ["b", "active", "new", "copy"] and focus(pg) == "bmenu")
    pg.click("#tab-lists"); check(f"checklists: by year, the first one open ({seen(pg, '.setmenu .msec b')})", [x[:4] for x in seen(pg, ".setmenu .msec b")] == ["2026", "2025"] and len(seen(pg, ".setmenu a")) == 5); pg.keyboard.press("Escape")
    # Redrawing keeps the focus, and an open menu's button.
    pg.focus("#bmenu"); pg.evaluate("() => Nav.header(breaks({ title: 'Renamed' }))"); check("redraw: the focus stays on the name", focus(pg) == "bmenu" and seen(pg, "#bmenu") == ["RENAMED"])
    pg.focus("#bnew"); pg.evaluate("() => Nav.header(breaks({ links: [] }))"); check("redraw: and on the button", focus(pg) == "bnew" and seen(pg, ".nlinks a") == [])
    pg.evaluate("() => Nav.header(breaks({ menu: null, action: null, lists: false, links: [], badge: '' }))"); check("redraw: what's left out is gone", not seen(pg, "#bmenu, .nact, .tsep, #tab-lists, .devtag") and seen(pg, ".navtabs .tab") == ["BREAK"]); pg.context.close()


def test_fits(browser, base):
    ok = """() => { const v = [...document.querySelectorAll('#band button, #band a')].filter((e) => e.offsetParent), r = v.map((e) => e.getBoundingClientRect());
        return document.documentElement.scrollWidth <= innerWidth && r.every((x) => x.left >= 0 && x.right <= innerWidth && (innerWidth > 600 || x.height >= 44)) && r.every((x, i) => r.every((y, j) => i === j || x.right <= y.left + 1 || y.right <= x.left + 1 || x.bottom <= y.top + 1 || y.bottom <= x.top + 1)); }"""
    long = "The very long Friday night break with all the boxes in it, W"
    for w in (1100, 760, 390, 320):
        pg = open_page(browser, base, w=w); got = {}
        for name, s in (("break", "breaks()"), ("long", f"breaks({{ title: {json.dumps(long)} }})"), ("lists", "breaks({ tabs: ['Active', 'Finished'].map((label, i) => ({ id: 't' + i, label, selected: !i })), links: [], action: { id: 'bnew', label: 'New break', short: true } })"), ("many", "breaks({ links: ['Crown Royale', 'Prizm Black', 'Donruss Optic', 'CONCACAF Collection', 'USWNT Thermal'].map((label) => ({ label, href: 'x' })) })")):
            pg.evaluate(f"() => Nav.header({s})"); got[name] = pg.evaluate(ok)
        check(f"fit at {w}px: nothing runs over or overlaps ({got})", all(got.values()))
        check(f"fit at {w}px: with too many links they're left out, and the page can tell", pg.evaluate("() => Nav.tight()") and not seen(pg, ".nlinks a") and seen(pg, "#tab-lists") == ["CHECKLISTS"])
        pg.evaluate("() => Nav.header(checklist())"); pg.click("#setbtn"); box = pg.locator(".setmenu").bounding_box()
        check(f"fit at {w}px: the menu is {'a sheet' if w <= 600 else 'under the name'}", pg.locator(".sheet.setmenu").count() == (w <= 600) and box["x"] >= 0 and box["x"] + box["width"] <= w); pg.context.close()
    pg = open_page(browser, base); pg.evaluate("() => Nav.header(breaks())"); did(pg); pg.set_viewport_size({"width": 500, "height": 900}); pg.wait_for_timeout(100); a = did(pg); pg.set_viewport_size({"width": 1100, "height": 900}); pg.wait_for_timeout(100)
    check(f"fit: the page is told when the room changes, once each way ({a})", a == ["fitted true"] and did(pg) == ["fitted false"]); pg.context.close()


def test_icons(browser, base):
    """What acts on the thing in the title, as icons at its right (#217)."""
    ICONS = "{ icons: [['copy', 'Duplicate'], ['out', 'Export'], ['bin', 'Delete']].slice(%d).map(([icon, label]) => ({ id: 'i' + icon, label, icon, pick: () => did.push(icon) })) }"
    for w in (1100, 390, 320):
        pg = open_page(browser, base, w=w, setup=False); pg.evaluate(ROWS); draw = lambda js: (pg.evaluate("() => Nav.header(" + js + ")"), pg.wait_for_timeout(50)); say = lambda x: f"icons at {w}px: {x}"
        labels = lambda: pg.evaluate("() => [...document.querySelectorAll('.nicon')].filter((x) => x.offsetParent).map((x) => x.getAttribute('aria-label'))")
        draw("abreak()"); check(say("none unless the page has some"), labels() == [])
        draw("abreak({}, " + ICONS % 0 + ")"); check(say("in the order they're given"), labels() == ["Duplicate", "Export", "Delete"])
        at = pg.evaluate("() => { const r = (q) => document.querySelector(q).getBoundingClientRect(), t = r('#bmenu'), b = [...document.querySelectorAll('.nicon')].map((x) => x.getBoundingClientRect()); return { under: b[0].top >= t.bottom - 1, right: b[0].left >= t.right, size: Math.min(...b.map((x) => Math.min(x.width, x.height))), fits: document.documentElement.scrollWidth <= innerWidth && b.every((x) => x.left >= 0 && x.right <= innerWidth) }; }")
        check(say(f"{'under' if w < 600 else 'beside'} the title, and they fit ({at})"), at["fits"] and at["under" if w < 600 else "right"] and at["size"] >= (44 if w < 600 else 40))
        for i in ("copy", "out", "bin"): pg.click("#i" + i)
        check(say("each does its own"), did(pg) == ["copy", "out", "bin"])
        pg.focus("#iout"); draw("abreak({}, Object.assign(" + ICONS % 0 + ", { title: 'Other' }))"); check(say("the focus stays when the title changes"), focus(pg) == "iout")
        draw("abreak({}, " + ICONS % 1 + ")"); check(say("and when an icon goes"), focus(pg) == "iout" and labels() == ["Export", "Delete"])
        pg.mouse.move(5, 500); pg.keyboard.press("Tab"); pg.keyboard.press("Shift+Tab"); tip = pg.evaluate("() => getComputedStyle(document.querySelector('#iout'), '::after').display + getComputedStyle(document.querySelector('#ibin'), '::after').display")
        check(say(f"the name shows on the one with the keyboard's focus ({tip})"), tip == "blocknone")
        if w > 600: pg.hover("#ibin"); check(say("and on hover"), pg.evaluate("() => getComputedStyle(document.querySelector('#ibin'), '::after').display") == "block")
        draw("lists({}, " + ICONS % 2 + ")"); one = pg.evaluate("() => { const a = document.querySelector('#setbtn').getBoundingClientRect(), b = document.querySelector('#ibin').getBoundingClientRect(); return b.left >= a.right && b.top < a.bottom; }")
        check(say("one stays beside the title"), one); draw("abreak()"); check(say("and they go when the page leaves them out"), labels() == []); pg.context.close()


def main():
    print(f"Testing {FOLDER}")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT))); threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        for fn in (test_api, test_checklist, test_break, test_fits, test_sheet_stays, test_left_tab, test_row, test_icons):
            # What older versions don't have.
            if FOLDER == "nav/v1" and fn in (test_sheet_stays, test_left_tab): print(f"SKIP {fn.__name__}: new in v2"); continue
            if FOLDER in ("nav/v1", "nav/v2") and fn is test_row: print("SKIP test_row: new in v3"); continue
            if fn is test_icons and "nicon" not in (ROOT / FOLDER / "nav.js").read_text(): print("SKIP test_icons: new in v5"); continue
            try: fn(browser, f"http://127.0.0.1:{srv.server_port}")
            except Exception as e: check(f"{fn.__name__}: stopped early ({type(e).__name__}: {str(e)[:400]})", False)
        browser.close()
    for e in errors: print("PAGE ERROR " + e)
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    main()
