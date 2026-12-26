#!/usr/bin/env bash
# Builds the GitHub Pages site into _site/.
# Copies every tracked file except .github/, scripts/, tests/ and extension/, then makes the live pages from the versions named in
# widgets/LATEST, break/LATEST and checklists/LATEST, and gives the live and dev pages the components in versions.json (scripts/versions.py).
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

python3 scripts/versions.py
for made in widgets/latest nav/latest break/index.html break/lib checklists/index.html; do
  if [ -e "$made" ]; then
    echo "$made is generated at publish time; remove it from the repo" >&2
    exit 1
  fi
done
# What's in a dev folder changes with every merge, so nothing released may load it.
if grep -lE 'src="[^"]*(nav|shared)/dev/' widgets/v*/*.html break/v*/*.html checklists/v*/*.html; then
  echo "A released page loads a dev folder. Change nav/dev/ to nav/latest/, and shared/dev/ to a numbered version" >&2
  exit 1
fi

rm -rf _site
mkdir _site
git ls-files -z | grep -zv -e '^\.github/' -e '^scripts/' -e '^tests/' -e '^extension/' | xargs -0 cp --parents -t _site
python3 scripts/versions.py _site
touch _site/.nojekyll

# Fingerprint the shared files: each widget page asks for lib/<name>.js?v=<hash of that file>, and the same for other parts', so a browser that cached
# the shared files of an earlier publish (Pages lets it keep them 10 minutes) fetches the ones that match the page.
python3 - <<'PY'
import hashlib, pathlib, re, sys
site = pathlib.Path("_site")
for page in [*site.glob("widgets/**/*.html"), *site.glob("break/**/*.html"), *site.glob("checklists/**/*.html")]:
    def stamp(m):
        f = page.parent / m.group(2)
        if not f.is_file():
            return m.group(0)
        return f'{m.group(1)}{m.group(2)}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:10]}{m.group(3)}'
    text = page.read_text()
    new = re.sub(r'(<script src=")((?:lib|(?:\.\./)+(?:nav/\w+|shared/\w+|widgets/\w+/lib))/[\w.-]+\.js)(")', stamp, text)
    if new != text:
        page.write_text(new)

# Every file a Break page asks for is there, whichever folder the page is in, and so is every component a page loads.
for page in [*site.glob("widgets/**/*.html"), *site.glob("break/**/index.html"), *site.glob("checklists/**/index.html")]:
    for src in re.findall(r'<script src="([^"?]+)', page.read_text()):
        if ("break" in page.parts or "/nav/" in src or "/shared/" in src) and not (page.parent / src).resolve().is_file():
            sys.exit(f"{page} asks for {src}, which isn't there")
PY
