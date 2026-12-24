"""versions.json: what live and dev point to. The site's build and the tests read it here.

For each page, "version" is the folder it's made from, and the other names are the parts it loads: "nav" for nav/, "widgets"
for the files Break takes from a checklist release. A page's own script tags name a version of each part too, but what's
in versions.json replaces it, so a released page can be pointed elsewhere without changing its folder.

    python3 scripts/versions.py            checks versions.json
    python3 scripts/versions.py _site      makes the live and dev pages in the site, once the repository's files are there
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Where each page is served.
PLACES = {("live", "widgets"): "widgets/latest", ("live", "break"): "break", ("dev", "widgets"): "widgets/dev", ("dev", "break"): "break/dev"}
# <script src="../../nav/latest/nav.js">: the way up, the part, its version.
LOADS = re.compile(r'(<script src=")((?:\.\./)+)(\w+)/(latest|dev|v\d+)/')


def read(root=ROOT):
    return json.loads((root / "versions.json").read_text())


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
            out.append(f"{where} needs {' and '.join(sorted(want[where]))}, and nothing else"); continue
        for page, entry in pages.items():
            at = f"{where} {page}"
            for part, version in entry.items():
                folder = f"{page if part == 'version' else part}/{version}"
                if not re.fullmatch(r"v\d+" if where == "live" else r"v\d+|dev", str(version)):
                    out.append(f"{at}: {part} is {version!r}, and needs {'a number like v1' if where == 'live' else 'a number like v1, or dev'}")
                elif not (root / folder).is_dir():
                    out.append(f"{at}: {part} points to {folder}/, which doesn't exist")
            html = root / page / str(entry.get("version")) / "index.html"
            if not html.is_file():
                out.append(f"{at}: there's no {page}/{entry.get('version')}/index.html"); continue
            loads = {m[3] for m in LOADS.finditer(html.read_text())}
            for part in sorted(loads - set(entry)):
                out.append(f"{at}: {part} is missing, and the page loads it")
            for part in sorted(set(entry) - loads - {"version"}):
                out.append(f"{at}: the page doesn't load {part}")
    return out


def entry(folder, root=ROOT):
    """What a page's folder loads: what versions.json gives it when it's live or dev, and otherwise what its own script tags
    say, latest being the live widgets' navigation."""
    page, version = folder.strip("/").split("/")[-2:]
    data = read(root)
    for where in ("live", "dev"):
        if data[where][page]["version"] == version:
            return {k: v for k, v in data[where][page].items() if k != "version"}
    loads = {m[3]: m[4] for m in LOADS.finditer((root / page / version / "index.html").read_text())}
    return {k: data["live"]["widgets"]["nav"] if v == "latest" else v for k, v in loads.items()}


def point(html, loads):
    """A page's text with its script tags asking for these versions."""
    return LOADS.sub(lambda m: f"{m[1]}{m[2]}{m[3]}/{loads.get(m[3], m[4])}/", html)


def build(site, root=ROOT):
    data = read(root)
    for (where, page), place in PLACES.items():
        e = data[where][page]; source, target = root / page / e["version"], site / place
        if where == "dev":
            shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target, dirs_exist_ok=True)
        for f in target.glob("*.html"):
            text = point(f.read_text(), e)
            # A page served one folder higher than the one it's made from has one step less to go up.
            if "/" not in place:
                text = LOADS.sub(lambda m: f"{m[1]}{m[2][3:]}{m[3]}/{m[4]}/", text)
            f.write_text(text)
        print(f"{place}/ is {page}/{e['version']}, with {', '.join(f'{k}/{v}' for k, v in e.items() if k != 'version')}")
    # Numbered pages that aren't live, such as one that a document is pinned to, ask for nav/latest/.
    shutil.copytree(root / "nav" / data["live"]["widgets"]["nav"], site / "nav/latest")


if __name__ == "__main__":
    wrong = problems()
    if wrong:
        sys.exit("\n".join(wrong))
    if len(sys.argv) > 1:
        build(Path(sys.argv[1]))
