"""versions.json: which version of each component the live and dev pages load. The site's build and the tests read it here.

The pages themselves aren't in it: Grist links to them, so they stay where they are, and the live version of each is the one
in its LATEST file. The components are "nav", the navigation, and "shared", the files both pages use. Checklists up
to v18 have their own copies of those, and Break up to v3 takes them from a checklist release, "widgets". A page's script
tags name a version of each too, but what's in versions.json replaces it, so a released page can be given another without
changing its folder.

    python3 scripts/versions.py            checks versions.json, and the LATEST files
    python3 scripts/versions.py _site      makes the live and dev pages in the site, once the repository's files are there
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Where each page is served.
PLACES = {("live", "widgets"): "widgets/latest", ("live", "break"): "break", ("dev", "widgets"): "widgets/dev", ("dev", "break"): "break/dev",
          # The page listing every set has only its dev version so far.
          ("dev", "checklists"): "checklists/dev"}
# <script src="../../nav/latest/nav.js">: the way up, the part, its version.
LOADS = re.compile(r'(<script src=")((?:\.\./)+)(\w+)/(latest|dev|v\d+)/')


def read(root=ROOT):
    return json.loads((root / "versions.json").read_text())


def version(where, page, root=ROOT):
    """The folder a page is made from."""
    return "dev" if where == "dev" else (root / page / "LATEST").read_text().strip()


def problems(root=ROOT):
    """What's wrong with versions.json, a line each."""
    try:
        data = read(root)
    except (OSError, ValueError) as e:
        return [f"versions.json can't be read: {e}"]
    out = []
    want = {}
    for where, page in PLACES:
        want.setdefault(where, set()).add(page)
    if set(data) != set(want):
        return [f"versions.json needs {' and '.join(want)}, and nothing else"]
    for where, pages in data.items():
        if set(pages) != want[where]:
            out.append(f"{where} needs {', '.join(sorted(want[where]))}, and nothing else"); continue
        for page, entry in pages.items():
            at = f"{where} {page}"
            for part, asked in entry.items():
                folder = f"{part}/{asked}"
                if not re.fullmatch(r"v\d+" if where == "live" else r"v\d+|dev", str(asked)):
                    out.append(f"{at}: {part} is {asked!r}, and needs {'a number like v1' if where == 'live' else 'a number like v1, or dev'}")
                elif not (root / folder).is_dir():
                    out.append(f"{at}: {part} points to {folder}/, which doesn't exist")
            try:
                made_from = version(where, page, root)
            except OSError:
                out.append(f"{page}/LATEST is missing"); continue
            html = root / page / made_from / "index.html"
            if not re.fullmatch(r"v\d+|dev" if where == "dev" else r"v\d+", made_from) or not html.is_file():
                out.append(f"{page}/LATEST is {made_from!r}, and there's no such version"); continue
            loads = {m[3] for m in LOADS.finditer(html.read_text())}
            for part in sorted(loads - set(entry)):
                out.append(f"{at}: {part} is missing, and the page loads it")
            for part in sorted(set(entry) - loads):
                out.append(f"{at}: the page doesn't load {part}")
    return out


def entry(folder, root=ROOT):
    """What a page's folder loads: what versions.json gives it when it's live or dev, and otherwise what its own script tags
    say, latest being the live widgets' navigation."""
    page, number = folder.strip("/").split("/")[-2:]
    data = read(root)
    for where in ("live", "dev"):
        if page in data[where] and version(where, page, root) == number:
            return data[where][page]
    loads = {m[3]: m[4] for m in LOADS.finditer((root / page / number / "index.html").read_text())}
    return {k: data["live"]["widgets"]["nav"] if v == "latest" else v for k, v in loads.items()}


def point(html, loads):
    """A page's text with its script tags asking for these versions."""
    return LOADS.sub(lambda m: f"{m[1]}{m[2]}{m[3]}/{loads.get(m[3], m[4])}/", html)


def build(site, root=ROOT):
    data = read(root)
    for (where, page), place in PLACES.items():
        e, made_from, target = data[where][page], version(where, page, root), site / place
        shutil.copytree(root / page / made_from, target, dirs_exist_ok=True)
        for f in target.glob("*.html"):
            text = point(f.read_text(), e)
            # A page served one folder higher than the one it's made from has one step less to go up.
            if "/" not in place:
                text = LOADS.sub(lambda m: f"{m[1]}{m[2][3:]}{m[3]}/{m[4]}/", text)
            f.write_text(text)
        print(f"{place}/ is {page}/{made_from}, with {', '.join(f'{k}/{v}' for k, v in e.items())}")
    # Numbered pages that aren't live, such as one that a document is pinned to, ask for nav/latest/.
    shutil.copytree(root / "nav" / data["live"]["widgets"]["nav"], site / "nav/latest")


if __name__ == "__main__":
    wrong = problems()
    if wrong:
        sys.exit("\n".join(wrong))
    if len(sys.argv) > 1:
        build(Path(sys.argv[1]))
