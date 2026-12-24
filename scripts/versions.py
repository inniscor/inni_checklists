#!/usr/bin/env python3
"""Which version of every part is live, and what's in dev.

    python3 scripts/versions.py                          # a table, for the files as they are now
    python3 scripts/versions.py --html versions.html     # the page the site has at /versions/

A part is a folder with a LATEST file: widgets/, break/ and nav/. Nothing here is kept by hand. The version comes from
LATEST, its date from the part's CHANGELOG.md, and what a part loads from the script tags of its page. A new part appears by
itself once it has a LATEST; give it a name in NAMES.

What it can't know is which widget address each Grist document uses. That's set in Grist.
"""
import html
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/inniscor/inni_checklists"
NAMES = {"widgets": "Checklists", "break": "Break", "nav": "Navigation"}
# <script src="../../nav/latest/nav.js">: another part, and the version of it that's asked for.
LOADS = re.compile(r'<script src="(?:\.\./)+(\w+)/(latest|dev|v\d+)/')

number = lambda v: int(v[1:])


def day(iso):
    if not iso:
        return "—"
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


def latest(root, part):
    return (root / part / "LATEST").read_text().strip()


def loads(root, part, folder):
    """The other parts that a version's page loads: [{part, asked, version, newer}]. newer: the live version, when it's past this one."""
    page, found = root / part / folder / "index.html", []
    for other, asked in dict.fromkeys(LOADS.findall(page.read_text())) if page.is_file() else []:
        live = latest(root, other) if (root / other / "LATEST").is_file() else None
        version = live if asked == "latest" and live else asked
        newer = live if live and re.fullmatch(r"v\d+", version) and number(version) < number(live) else None
        found.append({"part": other, "asked": asked, "version": version, "newer": newer})
    return found


def sections(root, part):
    """The changelog's sections: {"Unreleased": (None, text), "v3": ("2026-12-24", text)}."""
    file = root / part / "CHANGELOG.md"
    if not file.is_file():
        return {}
    pieces = re.split(r"^## (.+)$", file.read_text(), flags=re.M)[1:]
    out = {}
    for head, text in zip(pieces[::2], pieces[1::2]):
        m = re.match(r"(v\d+|Unreleased)(?:\D*(\d{4}-\d\d-\d\d))?", head.strip())
        if m:
            out[m[1]] = (m[2], text.strip())
    return out


def files(folder):
    """A version's files, without what a release changes by itself: which version of a part is loaded."""
    same = lambda text: re.sub(rb'(<script src="(?:\.\./)+\w+/)(?:latest|dev|v\d+)/', rb"\1*/", text)
    return {str(f.relative_to(folder)): same(f.read_bytes()) for f in sorted(folder.rglob("*")) if f.is_file()}


def read(root=ROOT):
    out = []
    for part in sorted((p.parent.name for p in root.glob("*/LATEST")), key=lambda p: (list(NAMES).index(p) if p in NAMES else len(NAMES), p)):
        live, log = latest(root, part), sections(root, part)
        live_loads, dev_loads = loads(root, part, live), loads(root, part, "dev")
        # A part that follows the live or the dev version of another isn't a change. Another numbered one is.
        pinned = lambda xs: {(x["part"], x["asked"] if re.fullmatch(r"v\d+", x["asked"]) else "") for x in xs}
        changed = files(root / part / "dev") != files(root / part / live) or pinned(live_loads) != pinned(dev_loads)
        notes = log.get("Unreleased", (None, ""))[1]
        out.append({"part": part, "name": NAMES.get(part, part.capitalize()), "live": live, "date": log.get(live, (None, ""))[0], "loads": live_loads,
                    "dev_loads": dev_loads, "changed": changed, "notes": notes, "count": len(re.findall(r"^- ", notes, flags=re.M))})
    return out


def state(p):
    """Dev, in a few words."""
    if p["count"]:
        return f"{p['count']} change{'' if p['count'] == 1 else 's'}"
    return "Changed, 0 notes" if p["changed"] else f"Same as {p['live']}"


def load_name(x):
    return f"{NAMES.get(x['part'], x['part'].capitalize())} {x['version']}"


# ---------- the table ----------
def table(parts):
    say = lambda xs: ", ".join(load_name(x) + (f" ({x['newer']} is live)" if x["newer"] else "") for x in xs) or "—"
    rows = [["Part", "Live", "Released", "Loads", "Dev", "Dev loads"]] + [
        [p["name"], p["live"], day(p["date"]), say(p["loads"]), state(p), say(p["dev_loads"])] for p in parts]
    wide = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    line = lambda r: "  ".join(c.ljust(w) for c, w in zip(r, wide)).rstrip()
    return "\n".join([line(rows[0]), line(["-" * w for w in wide]), *map(line, rows[1:])])


# ---------- the page ----------
def inline(text):
    """A changelog line: **bold**, `code`, [links](https://…) and #123."""
    codes = []
    text = re.sub(r"`([^`]+)`", lambda m: codes.append(m[1]) or f"\0{len(codes) - 1}\0", text)
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"(?<![\w&/])#(\d+)\b", rf'<a href="{REPO}/issues/\1">#\1</a>', text)
    return re.sub(r"\0(\d+)\0", lambda m: f"<code>{html.escape(codes[int(m[1])])}</code>", text)


def notes_html(text):
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            items.clear()
    for line in text.splitlines():
        s = line.strip()
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif s and items and line[0] == " ":
            items[-1] += " " + re.sub(r"^- ", "", s)
        elif s:
            flush()
            out.append(f"<h4>{inline(s.lstrip('# '))}</h4>" if s.startswith("#") else f"<p>{inline(s)}</p>")
    flush()
    return "".join(out)


STYLE = """
:root{--cond:"Barlow Condensed","Arial Narrow",sans-serif;--muted:#5E5A52;--line:#E3DFD7}
*{box-sizing:border-box}body{margin:0;background:#F5F3EF;color:#161616;font:15px/1.5 Barlow,system-ui,sans-serif}
.in{max-width:1100px;margin:0 auto;padding:0 16px}header{background:#33301F;color:#fff;padding:16px 0 14px}
h1{margin:0;font:800 40px/1.05 var(--cond);text-transform:uppercase}header p{margin:4px 0 0;color:#D8D3BC;font-size:14px}header a{color:#fff}
main.in{padding-top:20px;padding-bottom:48px}a{color:#2B5C8F;text-underline-offset:3px}:focus-visible{outline:2px solid #2B5C8F;outline-offset:2px}header :focus-visible{outline-color:#E9B824}
section{background:#fff;border-radius:8px;box-shadow:0 1px 0 #D6D2C9;padding:16px 18px;margin-bottom:14px}
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 16px}h2{margin:0;font:700 24px/1.2 var(--cond);text-transform:uppercase}.top a{font-size:14px;font-weight:600}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin-top:10px}h3{margin:0;font:700 13px/1.4 Barlow,sans-serif;color:var(--muted)}
.big{margin:0;font:800 34px/1.1 var(--cond)}.big a{color:inherit}.when{margin:2px 0 0;color:var(--muted);font-size:14px}
.uses{margin-top:10px;padding-top:8px;border-top:1px solid var(--line)}.loads{list-style:none;margin:2px 0 0;padding:0;font-size:14px}.loads li{display:flex;flex-wrap:wrap;gap:2px 10px;padding:2px 0}.old{font-weight:600;color:#A04A14}
details{margin-top:14px;border-top:1px solid var(--line);padding-top:4px}summary{cursor:pointer;font-weight:600;font-size:14px;min-height:44px;display:flex;align-items:center}summary::before{content:"";width:7px;height:7px;margin:0 11px 0 3px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(-45deg)}details[open] summary::before{transform:rotate(45deg)}
.notes{font-size:14px;overflow-wrap:anywhere}.notes h4{margin:10px 0 4px;font-size:14px}.notes p{margin:0 0 8px}.notes ul{margin:0;padding-left:20px}.notes li{margin-bottom:6px}code{font-size:.92em;background:#F5F3EF;border-radius:4px;padding:1px 4px}
@media (max-width:600px){h1{font-size:30px}.two{gap:16px}.big{font-size:28px}.top a{display:inline-flex;align-items:center;min-height:44px}}
"""
# Where a part can be opened by itself, from /versions/.
PAGES = {"break": ("../break/", "../break/dev/")}


def page(parts, commit="", when=None):
    def side(p, dev):
        xs, link = p["dev_loads" if dev else "loads"], PAGES.get(p["part"])
        text = html.escape(state(p) if dev else p["live"])
        used = "".join(f'<li><span>{html.escape(load_name(x))}</span>' + (f'<span class="old">{x["newer"]} is live</span>' if x["newer"] else "") + "</li>" for x in xs)
        return (f'<div><h3>{"Dev" if dev else "Live"}</h3><p class="big">' + (f'<a href="{link[dev]}">{text}</a>' if link else text) + "</p>"
                + ('<p class="when" aria-hidden="true">&nbsp;</p>' if dev else f'<p class="when">{day(p["date"])}</p>') + (f'<div class="uses"><h3>Loads</h3><ul class="loads">{used}</ul></div>' if used else "") + "</div>")
    body = "".join(
        f'<section aria-labelledby="{p["part"]}"><div class="top"><h2 id="{p["part"]}">{html.escape(p["name"])}</h2><a href="{REPO}/blob/main/{p["part"]}/CHANGELOG.md" aria-label="{html.escape(p["name"])} changelog">Changelog</a></div>'
        f'<div class="two">{side(p, False)}{side(p, True)}</div>'
        + (f'<details><summary>In dev: {state(p)}</summary><div class="notes">{notes_html(p["notes"])}</div></details>' if p["count"] else "") + "</section>" for p in parts)
    sub = " · ".join(x for x in (f"Published {day(when)}" if when else "", f'<a href="{REPO}/commit/{commit}">{commit[:7]}</a>' if commit else "") if x)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Versions</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;600;700&amp;family=Barlow+Condensed:wght@700;800&amp;display=swap">
<style>{STYLE}</style></head>
<body><header><div class="in"><h1>Versions</h1><p>{sub}</p></div></header><main class="in">{body}</main></body></html>
"""


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--html":
        target = Path(sys.argv[2])
        target.parent.mkdir(parents=True, exist_ok=True)
        # The day of the commit that's published, so the same commit always gives the same page.
        target.write_text(page(read(), git("rev-parse", "HEAD"), git("log", "-1", "--format=%cs")))
    elif len(sys.argv) == 1:
        print(table(read()))
    else:
        sys.exit(__doc__)
