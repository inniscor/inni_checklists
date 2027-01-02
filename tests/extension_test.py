#!/usr/bin/env python3
"""Tests extension/, loaded in Chrome, with break/dev and a stand-in for Whatnot's API. No request leaves this machine.

    python3 tests/extension_test.py
"""
import functools, http.server, json, os, pathlib, shutil, ssl, subprocess, sys, tempfile, threading, time
from urllib.parse import parse_qs, urlparse
sys.argv = [sys.argv[0], "break/dev"]
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import break_page_test as bt
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://inniscor.github.io/inni_checklists/"
results = []
def check(what, ok): results.append(ok); print("PASS" if ok else "FAIL", what)

T0 = 1_700_000_000
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(T0 + t))
shows = [{"id": "S1", "title": "Friday mixer", "status": "live", "scheduled_start_at": iso(500), "created_at": iso(0)}, {"id": "S2", "title": "Old", "status": "ended", "scheduled_start_at": iso(-9000), "created_at": iso(-9999)}]
def order(n, show, title, price, t, **more):
    return {"id": f"o{n}", "show_id": show, "status": "pending_fulfillment", "transaction_type": "buy_it_now", "created_at": iso(t), "buyer": {"username": "SECRETBUYER"}, "_items": [{"id": f"i{n}", "quantity": 1, "unit_price": {"amount": f"{price:.2f}", "currency": "USD"}, "purchased_item": {"title": title}}], **more}
# Newest first: 120 of another show, then this one's, then older ones that needn't be read.
orders = [order(1000 + i, "S2", "Single", 5, 3000 - i) for i in range(120)] + [order(3, "S1", "Mixer - Houston Dash", 21, 300), order(2, "S1", "Mixer - Gotham FC", 56.5, 200), order(9, "S1", "Mixer - Washington Spirit", 99, 150, status="cancelled"), order(8, "S1", "Free pack", 0, 140, transaction_type="giveaway")] + [order(5000 + i, "S2", "Single", 5, -10 - i) for i in range(400)]
asked, plan = [], {"429": 0}


class Whatnot(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def say(self, x, status=200, **headers):
        b = json.dumps(x).encode(); self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        for k, v in headers.items(): self.send_header(k.replace("_", "-"), v)
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; path = u.path.replace("/seller-api/rest/v2", ""); token = (self.headers.get("Authorization") or "").replace("Bearer ", "")
        asked.append((time.time(), path, q, token))
        if token not in ("wn_pat_tk_good", "wn_pat_tk_half"): return self.say({"type": "unauthenticated"}, 401)
        if path == "/orders" and token == "wn_pat_tk_half": return self.say({"type": "missing-scope", "required_scopes": ["read:orders"]}, 403)
        if plan["429"]: plan["429"] -= 1; return self.say({}, 429, Retry_After="1")
        if path == "/shows": return self.say({"data": [s for s in shows if s["status"] == q.get("status", "scheduled")], "next_cursor": None})
        if path == "/orders":
            at, n = int(q.get("cursor", 0)), int(q.get("limit", 10)); return self.say({"data": [{k: v for k, v in o.items() if k != "_items"} for o in orders[at:at + n]], "next_cursor": str(at + n) if at + n < len(orders) else None})
        self.say({"data": next(o for o in orders if o["id"] == path.split("/")[2])["_items"], "next_cursor": None})


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=api.whatnot.com", "-keyout", tmp / "k", "-out", tmp / "c"], check=True, capture_output=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Whatnot); tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(tmp / "c", tmp / "k"); srv.socket = tls.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # Chrome's question whether the extension may reach Whatnot can't be answered here, so this copy is allowed from the start.
    ext = tmp / "extension"; shutil.copytree(ROOT / "extension", ext); m = json.loads((ext / "manifest.json").read_text())
    m["host_permissions"] = m.pop("optional_host_permissions"); (ext / "manifest.json").write_text(json.dumps(m))
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(tmp / "profile"), headless=True, channel=None if os.environ.get("CHROME_PATH") else "chromium", executable_path=os.environ.get("CHROME_PATH"), ignore_https_errors=True, viewport={"width": 1100, "height": 900}, ignore_default_args=["--disable-extensions"],
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}", "--ignore-certificate-errors", "--no-proxy-server", f"--host-resolver-rules=MAP api.whatnot.com:443 127.0.0.1:{srv.server_port}"])
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
        home = worker.url.replace("background.js", ""); errors = []

        def site(route):
            f = ROOT / urlparse(route.request.url).path.replace("/inni_checklists/", "", 1)
            f = f / "index.html" if f.is_dir() else f
            route.fulfill(path=str(f)) if f.is_file() else route.fulfill(status=404, body="")
        data = bt.stand_ins()
        def answer(route):
            doc, t = route.request.url.split("/api/docs/")[1].split("/tables/"); got = data.get(doc, {}).get(t.split("/")[0])
            route.fulfill(status=200 if got else 404, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(got or {}))
        ctx.route("https://fonts.googleapis.com/**", lambda r: r.abort()); ctx.route(SITE + "**", site); ctx.route("**/api/docs/**", answer)
        ctx.route(SITE + "sets.json*", lambda r: r.fulfill(content_type="application/json", body=json.dumps(bt.SETS)))
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e))); pg.goto(SITE + "break/dev/"); pg.click("#bnew"); bt.add_box(pg, "Prizm Black Hobby", 6, 150); pg.click("#esave"); pg.click("#bstart"); pg.wait_for_selector("#rsync:not([hidden])")
        check("page: with no token, it's asked for", pg.text_content("#wtoken") == "Add token" and not asked)
        with ctx.expect_page() as opened: pg.click("#wtoken")
        tk = opened.value; tk.wait_for_selector("#token"); check("token: it's entered in the extension's settings", tk.url == home + "sidebar.html#settings")
        enter = lambda t: [tk.fill("#token", t), tk.click("#save"), tk.wait_for_timeout(100), [tk.wait_for_timeout(50) for _ in range(100) if tk.evaluate("!!document.querySelector('#save')?.disabled")], tk.wait_for_timeout(100)]
        enter("hello"); check("token: something else is refused, and isn't sent", tk.text_content("main .bad") == "Token refused" and not asked)
        enter("wn_pat_tk_bad"); check("token: refused by Whatnot", tk.text_content("main .bad") == "Token refused")
        enter("wn_pat_tk_half"); check("token: a missing permission is named", tk.text_content("main .bad") == "Missing permission: read:orders")
        check("token: none of those is kept", "token" not in worker.evaluate("chrome.storage.local.get()"))
        enter("wn_pat_tk_good"); tk.wait_for_selector("#untoken"); check("token: kept once it works, and not shown", tk.locator("#token").count() == 0 and "wn_pat" not in tk.content()); tk.close()

        pg.bring_to_front(); pg.evaluate("window.dispatchEvent(new Event('focus'))"); pg.wait_for_selector("#wshow:not([disabled])")
        check("page: the shows, by when they are", pg.locator("#wshow optgroup").evaluate_all("(x) => x.map((g) => g.label)") == ["Live", "Ended"])
        n = len(asked); plan["429"] = 1; pg.select_option("#wshow", "S1"); pg.wait_for_function("document.querySelector('#wnhead').textContent.includes('Synced')", timeout=20000)
        sold = lambda: [" ".join(x.split()) for x in pg.locator("#rsold .rrow > span").all_inner_texts()]
        check(f"sync: the show's sales come in, after a wait when Whatnot asks for one ({sold()})", sold() == ["Houston Dash $21", "Gotham FC $56.50"] and pg.locator("#wnlist .rrow").count() == 0)
        reads = [a for a in asked[n:] if a[1] == "/orders"]; check(f"sync: read back to when the show was made, and no further ({len(reads)})", [a[2].get("cursor") for a in reads][-1] == "100" and len(reads) == 4)
        check("sync: only sales are asked about: not cancelled, given away or another show's", sorted({a[1] for a in asked if "/items" in a[1]}) == ["/orders/o2/items", "/orders/o3/items"])
        times = [a[0] for a in asked]; check("sync: under 10 requests a second", all(times[i + 9] - times[i] > 0.9 for i in range(len(times) - 9)))
        n = len(asked); orders.insert(0, order(4, "S1", "Slab", 40, 4000)); pg.evaluate("Whatnot.poll()"); pg.wait_for_selector("#wnlist .rrow")
        check("sync: after that, one page of orders and the new one's items", [a[1] for a in asked[n:]] == ["/orders", "/orders/o4/items"] and "Slab" in pg.text_content("#wnlist"))
        n = len(asked); pg.wait_for_timeout(30500); check("sync: again every 30 seconds, by itself", len([a for a in asked[n:] if a[1] == "/orders"]) == 1)

        # A second listing, and then an order for the same spot in each.
        orders.insert(0, order(6, "S1", "Late night - Angel City FC", 33, 4100)); pg.evaluate("Whatnot.poll()"); pg.wait_for_selector(".wlists")
        check("listings: the first stays ticked when a second comes in", pg.locator(".wlists label:has(:checked)").all_text_contents() == ["Mixer · 2"] and "Angel City" not in str(sold()))
        pg.click(".wlists label:has-text('Late night')"); check(f"listings: ticked, its order sells ({sold()})", sold() == ["Angel City FC $33", "Houston Dash $21", "Gotham FC $56.50"])
        orders[:0] = [order(11, "S1", "Mixer - Washington Spirit", 80, 4300), order(10, "S1", "Late night - Washington Spirit", 75, 4200)]; pg.evaluate("Whatnot.poll()"); pg.wait_for_function("document.querySelector('#rsold').textContent.includes('Washington')")
        check(f"listings: the earliest order gets a spot that both have ({sold()})", sold()[0] == "Washington Spirit $75" and "Mixer - Washington Spirit" in pg.text_content("#wnlist"))

        seen = pg.evaluate("""async () => { const all = []; window.addEventListener('message', (e) => all.push(JSON.stringify(e.data)));
            const say = (what, args) => new Promise((r) => { const id = 'x' + Math.random(); const f = (e) => { if (e.data.brt === 'answer' && e.data.id === id) { removeEventListener('message', f); r(e.data); } }; addEventListener('message', f); window.postMessage({ brt: 'ask', id, what, args }, location.origin); setTimeout(() => r('none'), 6000); });
            const got = []; for (const w of ['has', 'remove', 'save', 'constructor']) got.push(await say(w, { token: 'x' })); await say('sales', { show: 'S1', since: SINCE }); return { got, all: all.join(), saved: JSON.stringify(localStorage) }; }""".replace("SINCE", str(T0 * 1000)))
        check("page: can't read, change or remove the token", all(g == "none" or not g.get("ok") for g in seen["got"]) and worker.evaluate("chrome.storage.local.get('token')") == {"token": "wn_pat_tk_good"})
        check("page: never gets the token or who bought", not any(w in seen["all"] + seen["saved"] for w in ("wn_pat", "SECRETBUYER")) and "Mixer - Gotham FC" in seen["all"])
        other = ctx.new_page(); other.goto(SITE + "README.md"); check("page: only Break is answered", other.evaluate("() => new Promise((r) => { addEventListener('message', (e) => { if (e.data.brt === 'answer') r(true); }); postMessage({ brt: 'ask', id: 1, what: 'hello' }, '*'); setTimeout(() => r(false), 700); })") is False); other.close()
        check(f"no errors on the page {errors}", not errors); ctx.close()
    srv.shutdown(); print(f"{sum(results)}/{len(results)} checks passed"); sys.exit(0 if all(results) else 1)


if __name__ == "__main__": main()
