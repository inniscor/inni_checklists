"""Tests for versions.json, the LATEST files and what the site makes of it (scripts/versions.py, scripts/test-live.py).

Usage:
    python3 tests/versions_test.py

No browser. Most checks change a copy of versions.json and see what the site would hold.
"""
import contextlib
import importlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import versions  # noqa: E402

test_live = importlib.import_module("test-live"); plan = test_live.plan
results = []


def check(name, cond):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)


def copy():
    """A repository with a few small pages."""
    root = Path(tempfile.mkdtemp(prefix="versions-test-"))
    tags = lambda *srcs: "".join(f'<script src="{s}"></script>' for s in ("lib/own.js", *srcs))
    page = lambda text: {"index.html": text, "lib/own.js": "own"}
    nav = "../../nav/%s/nav.js"; lib = "../../widgets/%s/lib/own.js"
    tree = {"nav/v1": {"nav.js": "1"}, "nav/v2": {"nav.js": "2"}, "nav/dev": {"nav.js": "dev"},
            "widgets/v1": page("one" + tags(nav % "latest")), "widgets/v2": page("two" + tags(nav % "latest")), "widgets/dev": page("widgets dev" + tags(nav % "dev")),
            "checklists/v1": page("checklists one" + tags(nav % "latest")), "checklists/dev": page("checklists dev" + tags(nav % "dev")),
            "break/v1": page("break one" + tags(nav % "latest", lib % "v1")), "break/dev": page("break dev" + tags(nav % "dev", lib % "v1"))}
    for folder, files in tree.items():
        for name, text in files.items():
            f = root / folder / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)
    (root / "widgets/LATEST").write_text("v2\n"); (root / "break/LATEST").write_text("v1\n"); (root / "checklists/LATEST").write_text("v1\n")
    return root


def data(**changes):
    d = {"live": {"checklists": {"nav": "v2"}, "widgets": {"nav": "v2"}, "break": {"nav": "v2", "widgets": "v1"}},
         "dev": {"checklists": {"nav": "dev"}, "widgets": {"nav": "dev"}, "break": {"nav": "dev", "widgets": "v1"}}}
    for path, value in changes.items():
        where, page, part = path.split("_"); d[where][page][part] = value
    return d


def made(root, d):
    (root / "versions.json").write_text(json.dumps(d))
    site = Path(tempfile.mkdtemp(prefix="versions-site-"))
    for folder in ("nav", "widgets", "break", "checklists"):
        shutil.copytree(root / folder, site / folder)
    with contextlib.redirect_stdout(io.StringIO()):
        versions.build(site, root)
    return lambda place: ((site / place / "index.html").read_text(), {m[3]: m[2] + m[4] for m in versions.LOADS.finditer((site / place / "index.html").read_text())}, site)


def test_build():
    root = copy(); at = made(root, data())
    text, loads, site = at("widgets/latest"); check("live checklists: the version named, with the navigation named", text.startswith("two") and loads == {"nav": "../../v2"})
    text, loads, _ = at("break"); check("live Break: the same, with its checklist files, one folder higher", text.startswith("break one") and loads == {"nav": "../v2", "widgets": "../v1"})
    check("dev: each page stays its own", at("widgets/dev")[0].startswith("widgets dev") and at("break/dev")[1] == {"nav": "../../dev", "widgets": "../../v1"})
    check("the page listing every set: live one folder higher, and dev", at("checklists")[0].startswith("checklists one") and at("checklists")[1] == {"nav": "../v2"} and at("checklists/dev")[1] == {"nav": "../../dev"})
    check("a page's own files come with it", (site / "break/lib/own.js").is_file() and (site / "widgets/latest/lib/own.js").is_file())
    check("numbered pages are published as they are, and get the live navigation", at("widgets/v1")[1] == {"nav": "../../latest"} and (site / "nav/latest/nav.js").read_text() == "2")
    (root / "widgets/LATEST").write_text("v1\n"); at = made(root, data()); check("a page's own version comes from its LATEST", at("widgets/latest")[0].startswith("one") and at("widgets/latest")[1] == {"nav": "../../v2"}); (root / "widgets/LATEST").write_text("v2\n")
    at = made(root, data(live_break_nav="v1")); check("one page can stay on an older navigation", at("break")[1]["nav"] == "../v1" and at("widgets/latest")[1]["nav"] == "../../v2")
    at = made(root, data(live_break_widgets="v2", dev_break_widgets="dev")); check("Break's checklist files can be moved, live and dev apart", at("break")[1]["widgets"] == "../v2" and at("break/dev")[1]["widgets"] == "../../dev")
    at = made(root, data(dev_widgets_nav="v1")); check("dev can load a released component", at("widgets/dev")[1] == {"nav": "../../v1"} and at("widgets/dev")[0].startswith("widgets dev"))


def test_mistakes():
    root = copy()

    def said(d):
        (root / "versions.json").write_text(d if isinstance(d, str) else json.dumps(d)); return " | ".join(versions.problems(root))
    check("nothing is said about a right one", said(data()) == "")
    check("a component's version that doesn't exist", "live break: nav points to nav/v7/" in said(data(live_break_nav="v7")))
    check("dev isn't allowed live", "needs a number like v1" in said(data(live_widgets_nav="dev")))
    check("a name that's misspelled", "the page doesn't load navv" in said(data(live_widgets_navv="v1")))
    d = data(); del d["live"]["break"]["widgets"]; check("a part left out", "live break: widgets is missing" in said(d))
    d = data(); del d["dev"]["break"]; check("a page left out", "dev needs break, checklists, widgets" in said(d))
    d = data(); d["live"]["other"] = {"nav": "v2"}; check("a page there isn't", "live needs break, checklists, widgets, and" in said(d))
    check("a page isn't given its own version here", "the page doesn't load version" in said(data(live_break_version="v1")))
    check("a file that can't be read", "can't be read" in said("{"))
    (root / "widgets/LATEST").write_text("v9\n"); check("a LATEST that names no version", "widgets/LATEST is 'v9'" in said(data()))


def test_plan():
    def new(**c):
        d = data(**c)["live"]; d["widgets"].setdefault("version", "v2"); d["break"].setdefault("version", "v1"); d["checklists"].setdefault("version", "v1"); return d
    live = new(); yes = lambda f: True
    check("tests: nothing changed, nothing to test", plan(live, live, yes) == [])
    check("tests: a release tests that page", plan(live, new(live_widgets_version="v3"), yes) == ["widgets/v3"])
    check("tests: other checklist files for Break test Break", plan(live, new(live_break_widgets="v2"), yes) == ["break/v1"])
    check("tests: a new navigation is tested by itself, with its page, and with the one before", plan(live, new(live_widgets_nav="v3"), yes) == ["nav/v3", "widgets/v2", "widgets/v1"])


def test_matches_dev():
    root = copy(); (root / "versions.json").write_text(json.dumps(data())); same = lambda f: test_live.matches_dev(f, root)
    write = lambda f, text: (root / f).write_text(text)
    check("matches dev: not a version that differs", not same("widgets/v2") and not same("nav/v2"))
    write("nav/v2/nav.js", "dev"); check("matches dev: a navigation with the same files", same("nav/v2"))
    page = (root / "widgets/dev/index.html").read_text(); write("widgets/v2/index.html", page.replace("nav/dev/", "nav/latest/"))
    check("matches dev: a release that only asks for its parts elsewhere", same("widgets/v2"))
    write("nav/v2/nav.js", "2"); check("matches dev: not when a part it loads differs", not same("widgets/v2"))
    write("nav/v2/nav.js", "dev"); write("widgets/v2/lib/own.js", "other"); check("matches dev: not when one of its own files differs", not same("widgets/v2"))
    write("widgets/v2/lib/own.js", "own"); write("widgets/v2/lib/more.js", ""); check("matches dev: not with a file more", not same("widgets/v2"))


def test_here():
    check(f"here: versions.json is right {versions.problems()}", not versions.problems())
    built = subprocess.run(["bash", "scripts/build-site.sh"], cwd=ROOT, capture_output=True, text=True)
    check(f"here: the site builds {built.stderr[-200:]}", built.returncode == 0)
    d = versions.read()
    for (where, page), place in versions.PLACES.items():
        text = (ROOT / "_site" / place / "index.html").read_text()
        got = {m[3]: m[4] for m in versions.LOADS.finditer(text)}
        check(f"here: {place}/ loads what versions.json says ({got})", got == d[where][page])
    check("here: a component has no LATEST to disagree with it", not (ROOT / "nav/LATEST").exists())


if __name__ == "__main__":
    test_build(); test_mistakes(); test_plan(); test_matches_dev(); test_here()
    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)
