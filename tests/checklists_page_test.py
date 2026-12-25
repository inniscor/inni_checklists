"""Tests the page listing every set (checklists/) on the site as it's built, with a stand-in for sets.json.

    python3 tests/checklists_page_test.py                 checklists/dev
    python3 tests/checklists_page_test.py checklists/v1   a release
"""
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SETS = {"years": [
    {"year": "2026", "sets": [
        {"order": 20, "name": "Crown Royale", "sub": "2026 Panini · NWSL", "doc": "two", "url": "https://sets.test/2"},
        {"order": 10, "name": "Donruss <Optic>", "sub": "2026 Panini · NWSL", "doc": "one", "url": "https://sets.test/1"},
        {"order": 30, "name": "Coming Soon..."}]},
    {"year": "2025", "sets": [{"order": 1, "name": "A set with a very long name that has to wrap on a narrow phone", "doc": "old", "url": "https://sets.test/old"}]}]}
FOLDER = (sys.argv[1] if len(sys.argv) > 1 else "checklists/dev").strip("/"); DEV = FOLDER == "checklists/dev"
BRAND = "Nav.pageTitle(" in (ROOT / FOLDER / "index.html").read_text()
SANDBOX = re.search(r"SANDBOX = '([^']+)'", (ROOT / "widgets/dev/lib/setdoc.js").read_text())[1]
results, errors = [], []


def check(name, cond):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def main():
    built = subprocess.run(["bash", "scripts/build-site.sh"], cwd=ROOT, capture_output=True, text=True)
    check(f"site: it builds {built.stderr[-200:]}", built.returncode == 0)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "_site"))); threading.Thread(target=srv.serve_forever, daemon=True).start()
    state = {"sets": SETS}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)

        def page(w=1100, at=""):
            pg = browser.new_context(viewport={"width": w, "height": 800}).new_page(); pg.set_default_timeout(5000)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.route("**/sets.json", lambda r: r.fulfill(content_type="application/json", body=json.dumps(state["sets"])) if state["sets"] else r.fulfill(status=500, body=""))
            pg.route("**/fonts.g*/**", lambda r: r.abort())
            pg.goto(f"http://127.0.0.1:{srv.server_port}/{FOLDER}/{at}"); pg.wait_for_selector(".sets, #retry"); return pg
        pg = page()
        got = pg.evaluate("() => [...document.querySelectorAll('.year')].map((h) => [h.textContent, [...h.nextElementSibling.querySelectorAll('b')].map((b) => b.textContent)])")
        check(f"sets: by year, in order, as text, without the one that isn't ready ({got})", got == [*([["Dev", ["Checklist Sandbox"]]] if DEV else []), ["2026", ["Donruss <Optic>", "Crown Royale"]], ["2025", [SETS["years"][1]["sets"][0]["name"]]]])
        check("sets: each opens its checklist", pg.evaluate("() => [...document.querySelectorAll('.sets a')].map((a) => a.href)")[1 if DEV else 0:] == ["https://sets.test/1", "https://sets.test/2", "https://sets.test/old"])
        if DEV: check("dev: the Sandbox is first, at the address the checklists use", pg.get_attribute(".sets a", "href") == (SANDBOX if DEV else "https://sets.test/1"))
        row = pg.evaluate("() => [...document.querySelectorAll('.nrow .prod, .nrow .rswin')].map((x) => [x.id, x.getAttribute('aria-current')])")
        check(f"row: a visitor's, with Checklists as the current product ({row})", row == [["row-checklists", "true"]])
        check(f"{'dev: it says so' if DEV else 'live: nothing says dev'} in the header and the title", pg.is_visible(".devtag") == DEV and pg.title() == ("Checklists · BRT" if BRAND else "Checklists") + (" (dev)" if DEV else "") and pg.text_content("h1") == "Checklists"); pg.context.close()
        pg = page(at="#owner"); see = lambda: pg.evaluate("(dev) => [[...document.querySelectorAll('.nrow .prod')].map((x) => x.id), ...[...document.querySelectorAll('.rswin a, #row-breaks')].map((x) => new URL(x.href).pathname + (dev ? new URL(x.href).hash : ''))]", DEV)
        want = [["row-checklists", "row-breaks"], *(["/break/dev/", "/checklists/"] if DEV else ["/break/", "/checklists/dev/"])]
        check(f"row, the owner: from #owner, Breaks and the switch, and no link has it ({see()})", see() == want and "#" not in pg.url); pg.reload(); pg.wait_for_selector(".sets"); check("row, the owner: remembered", see() == want); pg.context.close()
        if BRAND:
            pg = page(); icons = pg.evaluate("() => [...document.querySelectorAll('link[rel$=icon]')].map((l) => l.href)")
            check(f"tab icon: both files are on the site ({icons})", len(icons) == 2 and all(pg.request.get(i).ok for i in icons))
            for f in ("checklists", "break"):
                text = (ROOT / f / "dev/index.html").read_text(); picture = re.search(r'og:image" content="([^"]+)"', text)[1]
                check(f"shared link, {f}: a title, a description and a picture that's on the site", all(f'og:{k}"' in text for k in ("title", "description", "image")) and (ROOT / "_site" / picture.split("/inni_checklists/")[1]).is_file())
            pg.context.close()
        for w in (390, 320):
            pg = page(w); check(f"{w}px: it fits, and every set is at least 44px tall", pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.sets a')].every((a) => a.getBoundingClientRect().height >= 44)")); pg.context.close()
        state["sets"] = None; pg = page()
        check("failure: it says so", "Loading failed" in pg.text_content("#list"))
        state["sets"] = SETS; pg.click("#retry"); pg.wait_for_selector(".sets"); check("failure: Try again brings the sets, and the keyboard is on the first", pg.evaluate("() => document.activeElement.getAttribute('href')") == (SANDBOX if DEV else "https://sets.test/1")); pg.context.close()
        browser.close()
    for e in errors: print("PAGE ERROR " + e)
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) and not errors else 1)


if __name__ == "__main__":
    main()
