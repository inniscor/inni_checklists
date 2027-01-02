#!/usr/bin/env python3
"""Tests extension/'s sidebar, loaded in Chrome, with widgets/dev shown inside another site as Grist shows it. No request leaves this machine.

    python3 tests/sidebar_test.py
"""
import json, os, pathlib, subprocess, sys, tempfile
from urllib.parse import urlparse
sys.argv = [sys.argv[0], "break/dev"]
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import break_page_test as bt
import widget_test as wt
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT, SITE, GRIST = ROOT / "extension", "https://inniscor.github.io/inni_checklists/", "https://docs.getgrist.com/"
results = []
def check(what, ok): results.append(ok); print("PASS" if ok else "FAIL", what)


def partitioned(p):
    """Playwright turns off Chrome's separate storage for a site inside another one. Its flags without that, as (theirs, ours)."""
    b = p.chromium.launch_persistent_context(tempfile.mkdtemp(), headless=True, channel=None if os.environ.get("CHROME_PATH") else "chromium", executable_path=os.environ.get("CHROME_PATH"))
    flag = next(a for a in subprocess.run(["ps", "-eo", "args", "-ww"], capture_output=True, text=True).stdout.split() if a.startswith("--disable-features=") and "ThirdPartyStoragePartitioning" in a)
    b.close(); return flag, flag.replace("ThirdPartyStoragePartitioning,", "")


MERGE = """() => {
  const l = (id, name, players, more) => ({ id, name, icon: 'star', color: '#B85A22', players, on: true, ...more }), out = {}, M = Lists.merge, names = (x) => x.map((y) => y.name + ':' + y.players.join('+')).join(' ');
  const A = l('a', 'A', ['Ann']), B = l('b', 'B', ['Bea']);
  out['the first time, both are kept'] = names(M([A], [B], null)) === 'B:Bea A:Ann';
  out['the first time, one name is one list'] = names(M([A], [l('z', 'a', ['Zoe', 'ANN'])], null)) === 'a:Zoe+ANN';
  out['added in each'] = names(M([A, B], [A, l('c', 'C', [])], [A])) === 'A:Ann C: B:Bea';
  out['deleted in one'] = names(M([A], [A, B], [A, B])) === 'A:Ann' && names(M([A, B], [A], [A, B])) === 'A:Ann';
  out['deleted in one and changed in the other, it stays'] = names(M([A], [A, l('b', 'B', ['Bea', 'Bo'])], [A, B])) === 'A:Ann B:Bea+Bo';
  out['players added in each'] = names(M([l('a', 'A', ['Ann', 'Amy'])], [l('a', 'A', ['Ann', 'Abi'])], [A])) === 'A:Ann+Abi+Amy';
  out['a player taken out of one'] = names(M([l('a', 'A', [])], [l('a', 'A', ['Ann', 'Abi'])], [A])) === 'A:Abi';
  out['renamed in one, switched off in the other'] = (() => { const [x] = M([l('a', 'New', ['Ann'])], [l('a', 'A', ['Ann'], { on: false })], [A]); return x.name === 'New' && x.on === false; })();
  out['put in another order'] = names(M([B, A], [A, B], [A, B])) === 'B:Bea A:Ann';
  out['the same twice changes nothing'] = (() => { const x = M([A, B], [l('c', 'C', [])], null); return Lists.same(M(x, x, x), x) && Lists.same(M(x, x, null), x); })();
  out['a code comes back as it was'] = (() => { const x = l('a', 'Élite ☆', ['Zoé']), [y] = Lists.read(Lists.code(x)); return y.name === x.name && y.players[0] === 'Zoé' && Lists.read('hello') === null; })();
  return out; }"""


def main():
    same = lambda a, b: a.read_bytes() == b.read_bytes()
    mine = list((EXT / "shared").glob("*.js")); check("shared/: copies of one released version", any(all(same(f, v / f.name) for f in mine) for v in (ROOT / "shared").glob("v*") if all((v / f.name).is_file() for f in mine)))
    with sync_playwright() as p:
        theirs, ours = partitioned(p); tmp = tempfile.mkdtemp()
        ctx = p.chromium.launch_persistent_context(tmp, headless=True, channel=None if os.environ.get("CHROME_PATH") else "chromium", executable_path=os.environ.get("CHROME_PATH"), viewport={"width": 1000, "height": 900},
            ignore_default_args=["--disable-extensions", theirs], args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}", "--no-proxy-server", ours])
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000); home = worker.url.replace("background.js", ""); errors = []
        data, down = bt.stand_ins(), {"on": False}
        demo = "<script>" + "".join(f"window.{k}={json.dumps(v)};" for k, v in {"DEMO_DATA": wt.DEMO, "DEMO_SETS": wt.SETS, "DEMO_DOC_ID": bt.ONE, "DEMO_DOC_NAME": "Prizm Black", "DEMO_PAGES": wt.PAGES, "DEMO_URL_ID": "", "DEMO_ACCESS": None, "DEMO_DEV": False}.items()) + "</script>"
        def site(route):
            f = ROOT / urlparse(route.request.url).path.replace("/inni_checklists/", "", 1); f = f / "index.html" if f.is_dir() else f
            if not f.is_file(): return route.fulfill(status=404, body="")
            if f.parts[-3:] == ("widgets", "dev", "index.html"): return route.fulfill(content_type="text/html", body=f.read_text().replace(wt.PLUGIN_TAG, demo))
            route.fulfill(path=str(f))
        def answer(route):
            if down["on"]: return route.abort()
            doc, t = route.request.url.split("/api/docs/")[1].split("/tables/"); got = data.get(doc, {}).get(t.split("/")[0])
            route.fulfill(status=200 if got else 404, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(got or {}))
        ctx.route("https://fonts.g*/**", lambda r: r.abort()); ctx.route(SITE + "**", site)
        ctx.route(GRIST + "**", lambda r: r.fulfill(content_type="text/html", body=f'<iframe style="width:950px;height:850px" src="{SITE}widgets/dev/"></iframe>')); ctx.route("**/api/docs/**", answer)
        ctx.route(SITE + "sets.json*", lambda r: r.abort() if down["on"] else r.fulfill(content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(bt.SETS)))
        def panel(w=400):
            s = ctx.new_page(); s.set_default_timeout(6000); s.set_viewport_size({"width": w, "height": 860}); s.on("pageerror", lambda e: errors.append(str(e))); s.goto(home + "sidebar.html"); return s
        stored = lambda: worker.evaluate("async () => ((await chrome.storage.local.get('watch')).watch || { lists: [] }).lists")
        flat = lambda s: " ".join(s.split())

        s = panel(); s.wait_for_selector("[data-set]")
        for what, ok in s.evaluate(MERGE).items(): check(f"merge: {what}", ok)
        # The sets, and a checklist
        check("sets: each set that has a page, by year", s.locator("[data-set]").count() == sum(1 for y in bt.SETS["years"] for x in y["sets"] if x.get("url")) and s.locator("#head").is_hidden())
        s.fill("#find", "zzz"); check("sets: a search with none", "0 sets" in s.text_content("main")); s.fill("#find", "")
        s.click(f"[data-set='{bt.ONE}']"); s.wait_for_selector(".sec"); check("set: its sections start closed", s.locator(".sec[aria-expanded=true]").count() == 0 and s.locator(".chip").count() == 0)
        s.fill("#q", "rodman"); check(f"search: opens what's left ({s.locator('.cardrow').count()} cards)", s.locator(".cardrow").count() == 2 and s.evaluate("document.activeElement.id") == "q")
        s.fill("#q", "zzz"); s.click("#clear"); check("search: 0 cards, and Clear filters", s.input_value("#q") == "" and s.locator(".sec").count() == 3)
        s.fill("#q", "lavelle"); s.click(".cardrow >> nth=0"); check("card: its parallels, with their runs", "Prizms Gold /10" in flat(s.inner_text(".pars")) and s.locator(".pars .slash").count() == 1)
        s.fill("#q", "rodman"); s.click(".cardrow >> nth=1"); check("card: its own print runs, beside the subset's", "/49 /5" in flat(s.inner_text(".pars")))
        s.fill("#q", ""); s.click("#filters"); s.click(".sheet label:has-text('Autograph')"); s.click("#fdone"); check("filters: by type", s.locator(".cardrow").count() == 3 and "on" in s.get_attribute("#filters", "class")); s.click("#filters"); s.click("#fclear"); s.click("#fdone")
        # A player, and her watchlists
        s.fill("#q", "lavelle"); s.click(".cardrow >> nth=0"); s.click(".go2"); s.wait_for_selector(".nums"); head = flat(s.inner_text(".her") + s.inner_text(".nums"))
        check(f"player: her team, rank, cards and live 1/1s ({head})", "GOTHAM" in head.upper() and "of 9 players" in head and "2 cards" in head and "1 live 1/1" in head)
        s.click("#watch"); s.click("#newher"); s.wait_for_selector("#lname"); s.fill("#lname", "Favorites"); s.press("#lname", "Tab"); s.wait_for_timeout(200)
        check("lists: New list, from her page, has her and takes a name", [(l["name"], l["players"]) for l in stored()] == [("Favorites", ["Rose Lavelle"])])
        s.fill("#pname", "trinity rodman"); s.press("#pname", "Enter"); s.wait_for_timeout(200); check("lists: a player typed in is written as the set has her", stored()[0]["players"] == ["Rose Lavelle", "Trinity Rodman"] and s.evaluate("document.activeElement.id") == "pname")
        s.click("#done"); s.click("#nsets"); s.click(f"[data-set='{bt.ONE}']"); s.fill("#q", ""); s.click(".chip >> nth=1"); check(f"chips: a list leaves its cards ({flat(s.inner_text('#chips'))})", s.locator(".cardrow").count() == 4 and "Favorites 4" in flat(s.inner_text("#chips")))
        fits = "document.documentElement.scrollWidth <= innerWidth && document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth"
        for w in (320, 400): s.set_viewport_size({"width": w, "height": 860}); check(f"{w}px: fits", s.evaluate(fits))
        wide = s.add_style_tag(content="* { letter-spacing: .12em !important; }"); s.set_viewport_size({"width": 320, "height": 860}); check("320px: fits with wider letters, as when the fonts can't load", s.evaluate(fits)); wide.evaluate("(e) => e.remove()"); s.set_viewport_size({"width": 400, "height": 860})

        # A checklist inside Grist, and the sidebar
        mark = lambda f, n: f.evaluate("(n) => Watch.marks(n)", n)
        def widget():
            g = ctx.new_page(); g.on("pageerror", lambda e: errors.append(str(e))); g.goto(GRIST + "x"); f = next(f for f in g.frames if "/widgets/" in f.url); f.wait_for_selector("#list .group"); return g, f
        def until(f, js, ms=6000):
            for _ in range(ms // 100):
                if f.evaluate(js): return True
                f.page.wait_for_timeout(100)
            return False
        g, f = widget(); check("sync: a checklist gets the sidebar's lists by itself", until(f, "Watch.marks('Rose Lavelle').includes('Favorites')"))
        own = "(l) => { const w = JSON.parse(localStorage.getItem('cl:watchlists')); w.lists.push(l); localStorage.setItem('cl:watchlists', JSON.stringify(w)); window.dispatchEvent(new StorageEvent('storage', { key: 'cl:watchlists' })); }"
        f.evaluate(own, {"id": "wlx", "name": "From Grist", "icon": "moon", "color": "#0F7A55", "players": ["Temwa Chawinga"], "on": True}); s.bring_to_front(); g.bring_to_front(); s.wait_for_selector(".chip:has-text('From Grist')"); check("sync: and the sidebar the checklist's", [l["name"] for l in stored()] == ["Favorites", "From Grist"])
        s.click("#nlists"); s.click("[data-list=wlx]"); s.click("#edit"); s.click("#del"); s.click("#del2"); check("sync: one deleted in the sidebar goes from the checklist", until(f, "!Watch.marks('Temwa Chawinga')") and len(stored()) == 1)
        f.evaluate("(n) => GroupView.open('player', n)", "Rose Lavelle"); check("sync: the checklist's page for her has the list", "Favorites" in f.evaluate("JSON.stringify(Watch.lists())"))
        # Off, changed in both, and on again
        s.click("#gear"); check("settings: how many lists, and when they were synced", "1 list · Synced" in s.text_content("main") and "For sellers" not in s.text_content("main")); s.click("#sync"); s.wait_for_timeout(200)
        f.evaluate(own, {"id": "wly", "name": "Away", "icon": "eye", "color": "#161616", "players": ["Sophia Wilson"], "on": True}); g.wait_for_timeout(1600); check("sync: off, nothing crosses", len(stored()) == 1)
        s.click("#sync"); s.wait_for_timeout(1500); check("sync: on again, what was added meanwhile does", until(f, "true") and [l["name"] for l in stored()] == ["Favorites", "Away"])
        # Installed again: an empty sidebar takes nothing away
        worker.evaluate("chrome.storage.local.clear()"); g.reload(); f = next(x for x in g.frames if "/widgets/" in x.url); f.wait_for_selector("#list .group"); g.wait_for_timeout(1800)
        check("sync: an extension installed again gets the lists back", [l["name"] for l in stored()] == ["Favorites", "Away"] and f.evaluate("Watch.lists().length") == 2)
        # Codes
        s.click("#import"); s.fill("#code", "nope"); s.click("#codes button"); said = s.text_content("#toast"); s.fill("#code", s.evaluate("Lists.code({ id: 'q', name: 'Shared', icon: 'bolt', color: '#C62828', players: ['Kiki Van Zanten'] })")); s.click("#codes button"); s.wait_for_timeout(300)
        check("settings: a code is imported, and another is refused", "Unrecognized code" in said and "Shared" in [l["name"] for l in stored()])
        g.close()

        # Sellers, and the connection
        o = ctx.new_page(); o.goto(SITE + "break/dev/#owner"); o.wait_for_selector("#bnew"); o.close(); s.wait_for_selector("#token"); check("settings: the Whatnot token is there in the owner's browser", "For sellers" in s.text_content("main"))
        down["on"] = True; s.close(); s = panel(); s.wait_for_selector(".sec"); check("offline: the set that was open opens from what was kept", s.locator(".sec").count() == 3 and "Prizm" in s.text_content("#head"))
        s.click("#nsets"); s.click(f"[data-set='{bt.TWO}']"); s.wait_for_selector("#retry"); down["on"] = False; s.click("#retry"); s.wait_for_selector(".sec"); check("offline: another one can be tried again", True)
        icons = s.evaluate("Object.entries(Lists.ICONS).map(([k, v]) => [k, v[1]])"); there = (ROOT / "shared/dev/watchlists.js").read_text(); check("icons: those of the checklists", all(d in there for _, d in icons) and len(icons) == 8)
        check(f"no errors {errors}", not errors); ctx.close()
    print(f"{sum(results)}/{len(results)} checks passed"); sys.exit(0 if all(results) else 1)


if __name__ == "__main__": main()
