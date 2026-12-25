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


def main():
    print(f"Testing {FOLDER}")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT))); threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        for fn in (test_api, test_checklist, test_break, test_fits, test_sheet_stays, test_left_tab):
            # What v1 doesn't have.
            if FOLDER == "nav/v1" and fn in (test_sheet_stays, test_left_tab): print(f"SKIP {fn.__name__}: new in v2"); continue
            try: fn(browser, f"http://127.0.0.1:{srv.server_port}")
            except Exception as e: check(f"{fn.__name__}: stopped early ({type(e).__name__}: {str(e)[:400]})", False)
        browser.close()
    for e in errors: print("PAGE ERROR " + e)
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    main()
