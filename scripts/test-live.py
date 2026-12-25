#!/usr/bin/env python3
"""Tests the live pages that a change to versions.json or a LATEST file affects, with the components they load.

Compares them with the commit before (HEAD^1, main as it was before a pull request). A new navigation is also tested by
itself, and with the release before each page's, which a rollback would bring back. --all tests everything that's live.
"""
import json
import re
import subprocess
import sys

import versions

ROOT, TESTS = versions.ROOT, {"widgets": "tests/widget_test.py", "break": "tests/break_page_test.py", "checklists": "tests/checklists_page_test.py"}


def live(show):
    """Each live page's version and components. show: gives a file's text."""
    try:
        return {page: {"version": show(f"{page}/LATEST").strip(), **e} for page, e in json.loads(show("versions.json"))["live"].items()}
    except (OSError, subprocess.CalledProcessError):
        return {}


now = lambda: live(lambda f: (ROOT / f).read_text())
before = lambda: live(lambda f: subprocess.run(["git", "show", f"HEAD^1:{f}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout)


def plan(was, live, exists=lambda folder: (ROOT / folder).is_dir()):
    """The folders to test, in order."""
    navs = {e["nav"] for page, e in live.items() if (was.get(page) or {}).get("nav") != e["nav"]}
    out = [f"nav/{n}" for n in sorted(navs)]
    for page, e in live.items():
        if was.get(page) == e:
            continue
        out.append(f"{page}/{e['version']}")
        previous = f"{page}/v{int(e['version'][1:]) - 1}"
        if e["nav"] in navs and exists(previous):
            out.append(previous)
    return out


if __name__ == "__main__":
    todo = plan({} if "--all" in sys.argv else before(), now())
    if not todo:
        print("What's live is unchanged")
    for folder in todo:
        page = folder.split("/")[0]
        # Widgets up to v16 and Break v1 have a navigation of their own.
        if page != "nav" and not re.search(r'src="[^"]*nav/latest/', (ROOT / folder / "index.html").read_text()) and folder != f"{page}/{now()[page]['version']}":
            print(f"{folder} has its own navigation"); continue
        print(f"--- {folder}", flush=True)
        subprocess.run([sys.executable, "tests/nav_test.py" if page == "nav" else TESTS[page], folder], cwd=ROOT, check=True)
