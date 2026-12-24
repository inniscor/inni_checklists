"""Tests for the versions page and its table (scripts/versions.py).

Usage:
    python3 tests/versions_test.py

Most checks use a small made-up repository, so they don't change with a release. The last ones read this one, and open the
page in a browser. Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import versions  # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)


def write(root, files):
    for name, text in files.items():
        f = root / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)


def tag(src):
    return f'<script src="{src}"></script>'


def made_up(root):
    page = lambda nav, *more: tag(f"../../nav/{nav}/nav.js") + tag("lib/own.js") + "".join(map(tag, more))
    write(root, {
        "widgets/LATEST": "v10\n", "widgets/CHANGELOG.md": "# Log\n\n## Unreleased\n\n## v10 — 2026-03-04\n\n- Ten\n\n## v9 — 2026-02-01\n\n- Nine\n",
        "widgets/v9/index.html": page("v1"), "widgets/v10/index.html": page("latest"), "widgets/dev/index.html": page("dev"),
        "break/LATEST": "v2\n", "break/CHANGELOG.md": "# Log\n\n## Unreleased\n\n### Changed\n- **Bold** with `a < b` and #12\n  more of it\n- Two <script>\n\n## v2 — 2026-03-05\n\n- Old\n",
        "break/v2/index.html": page("latest", "../../widgets/v9/lib/a.js", "../../widgets/v9/lib/b.js"), "break/dev/index.html": page("dev", "../../widgets/v10/lib/a.js"),
        "nav/LATEST": "v2\n", "nav/CHANGELOG.md": "# Log\n\n## Unreleased\n", "nav/v1/nav.js": "1", "nav/v2/nav.js": "2", "nav/dev/nav.js": "3"})
    return {p["part"]: p for p in versions.read(root)}


def test_made_up():
    root = Path(tempfile.mkdtemp(prefix="versions-test-")); parts = made_up(root)
    w, b, n = parts["widgets"], parts["break"], parts["nav"]
    names = lambda xs: [versions.load_name(x) for x in xs]
    check("parts: every folder with a LATEST, in order", list(parts) == ["widgets", "break", "nav"])
    check("live: the version in LATEST, with its date from the changelog", (w["live"], versions.day(w["date"])) == ("v10", "Mar 4, 2026"))
    check("live: a version missing from the changelog has a dash for its date", n["date"] is None and versions.day(n["date"]) == "—")
    check("loads: latest is shown as the version it stands for, and each part once", names(b["loads"]) == ["Navigation v2", "Checklists v9"])
    check("loads: dev is shown as dev", names(w["dev_loads"]) == ["Navigation dev"])
    check("older: v9 is older than v10, though it sorts after it as text", [x["newer"] for x in b["loads"]] == [None, "v10"])
    check("older: the live version and dev aren't", [x["newer"] for x in b["dev_loads"]] == [None, None])
    check("dev: the same files, but for which navigation they load, are the same version", not w["changed"] and versions.state(w) == "Same as v10")
    check("dev: the notes under Unreleased are counted", b["count"] == 2 and versions.state(b) == "2 changes")
    check("dev: changed files without a note are said to be", versions.state(n) == "Changed, 0 notes")
    write(root, {"break/dev/index.html": (root / "break/v2/index.html").read_text().replace("widgets/v9", "widgets/v10"), "break/CHANGELOG.md": "## Unreleased\n"})
    check("dev: moving to another numbered version of a part is a change", versions.read(root)[1]["changed"])
    write(root, {"shared/LATEST": "v1\n", "shared/v1/a.js": "", "shared/dev/a.js": ""})
    check("parts: a new one appears by itself", [p["name"] for p in versions.read(root)][-1] == "Shared")
    text = versions.table(list(parts.values()))
    check("table: a row for each part, saying what's older", len(text.splitlines()) == 5 and "Checklists v9 (v10 is live)" in text)
    page = versions.page(list(parts.values()), "0123456789abc", "2026-03-06")
    check("page: notes keep their bold, code, links and wrapped lines", "<b>Bold</b> with <code>a &lt; b</code> and <a href=" in page and "#12</a> more of it</li>" in page)
    check("page: a note can't add markup", "Two &lt;script&gt;" in page and "<script" not in page)
    check("page: when and from what it was published", "Published Mar 6, 2026" in page and ">0123456</a>" in page)
    return page


def test_here(browser, sample):
    parts = versions.read()
    check(f"here: every live version has a date ({[(p['name'], p['live'], p['date']) for p in parts]})", all(p["date"] for p in parts))
    ran = subprocess.run([sys.executable, "scripts/versions.py"], cwd=ROOT, capture_output=True, text=True)
    check("here: the script prints the table", ran.returncode == 0 and ran.stdout.strip() == versions.table(parts))
    built = subprocess.run(["bash", "scripts/build-site.sh"], cwd=ROOT, capture_output=True, text=True)
    made = ROOT / "_site/versions/index.html"
    check(f"site: the page is made when the site is built {built.stderr[-200:]}", built.returncode == 0 and made.is_file())
    links = re.findall(r'href="(\.\./[^"]+)"', made.read_text())
    check(f"site: its links to pages lead to one ({links})", links and all((made.parent / x / "index.html").is_file() for x in links))
    other = [f for f in (ROOT / "_site").rglob("*.html") if f != made and "versions/" in f.read_text()]
    check("site: no other page links to it, and it isn't for search engines", not other and 'content="noindex"' in made.read_text())
    for w in (1100, 320):
        pg = browser.new_page(viewport={"width": w, "height": 800}); pg.route("**/fonts.g*/**", lambda r: r.abort()); pg.set_content(sample)
        pg.click("summary")
        check(f"page: {w}px wide, with the notes open, nothing scrolls sideways", pg.is_visible(".notes li") and pg.evaluate("() => document.documentElement.scrollWidth") == w)
        pg.close()


if __name__ == "__main__":
    page = test_made_up()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        test_here(browser, page)
        browser.close()
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)
