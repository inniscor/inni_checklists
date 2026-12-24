#!/usr/bin/env bash
# Builds the GitHub Pages site into _site/.
# Copies every tracked file except .github/, scripts/ and tests/, then publishes the
# version named in widgets/LATEST as widgets/latest/, the one named in break/LATEST at /break/, and the one named in
# nav/LATEST as nav/latest/ (from its first release on). Last, it makes versions/, the page of what's live and in dev.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

version="$(tr -d '[:space:]' < widgets/LATEST)"
if ! [[ "$version" =~ ^v[0-9]+$ ]]; then
  echo "widgets/LATEST must contain a version like v1, got: '$version'" >&2
  exit 1
fi
if [ ! -f "widgets/$version/index.html" ]; then
  echo "widgets/LATEST points at $version, but widgets/$version/index.html does not exist" >&2
  exit 1
fi
if [ -e widgets/latest ]; then
  echo "widgets/latest is generated at publish time; remove it from the repo" >&2
  exit 1
fi

break_version="$(tr -d '[:space:]' < break/LATEST)"
if ! [[ "$break_version" =~ ^v[0-9]+$ ]]; then
  echo "break/LATEST must contain a version like v1, got: '$break_version'" >&2
  exit 1
fi
if [ ! -f "break/$break_version/index.html" ]; then
  echo "break/LATEST points at $break_version, but break/$break_version/index.html does not exist" >&2
  exit 1
fi
if [ -e break/index.html ] || [ -e break/lib ]; then
  echo "break/index.html and break/lib are generated at publish time; make changes in break/dev/" >&2
  exit 1
fi

nav_version=""
if [ -f nav/LATEST ]; then
  nav_version="$(tr -d '[:space:]' < nav/LATEST)"
  if ! [[ "$nav_version" =~ ^v[0-9]+$ ]]; then
    echo "nav/LATEST must contain a version like v1, got: '$nav_version'" >&2
    exit 1
  fi
  if [ ! -f "nav/$nav_version/nav.js" ]; then
    echo "nav/LATEST points at $nav_version, but nav/$nav_version/nav.js does not exist" >&2
    exit 1
  fi
fi
if [ -e nav/latest ]; then
  echo "nav/latest is generated at publish time; remove it from the repo" >&2
  exit 1
fi
if [ -e versions ]; then
  echo "versions/ is generated at publish time; change scripts/versions.py" >&2
  exit 1
fi
# nav/dev changes with every merge, so nothing released may load it.
if grep -lE 'src="[^"]*nav/dev/' widgets/v*/*.html break/v*/*.html; then
  echo "A released page loads nav/dev/. Change it to nav/latest/, or to a numbered version" >&2
  exit 1
fi

rm -rf _site
mkdir _site
git ls-files -z | grep -zv -e '^\.github/' -e '^scripts/' -e '^tests/' | xargs -0 cp --parents -t _site
cp -r "widgets/$version" _site/widgets/latest
cp -r "break/$break_version/." _site/break/
if [ -n "$nav_version" ]; then cp -r "nav/$nav_version" _site/nav/latest; fi
# The live copy sits one folder above the numbered one it's made from.
sed -i -E 's#src="\.\./\.\./(widgets|nav)/#src="../\1/#' _site/break/index.html
touch _site/.nojekyll

# Fingerprint the shared files: each widget page asks for lib/<name>.js?v=<hash of that file>, and the same for nav/, so a browser that cached
# the shared files of an earlier publish (Pages lets it keep them 10 minutes) fetches the ones that match the page.
python3 - <<'PY'
import hashlib, pathlib, re, sys
site = pathlib.Path("_site")
for page in [*site.glob("widgets/**/*.html"), *site.glob("break/**/*.html")]:
    def stamp(m):
        f = page.parent / m.group(2)
        if not f.is_file():
            return m.group(0)
        return f'{m.group(1)}{m.group(2)}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:10]}{m.group(3)}'
    text = page.read_text()
    new = re.sub(r'(<script src=")((?:lib|(?:\.\./)+nav/\w+)/[\w.-]+\.js)(")', stamp, text)
    if new != text:
        page.write_text(new)

# Every file a Break page asks for is there, whichever folder the page is in, and so is every page's navigation.
for page in [*site.glob("widgets/**/*.html"), *site.glob("break/**/index.html")]:
    for src in re.findall(r'<script src="([^"?]+)', page.read_text()):
        if ("break" in page.parts or "/nav/" in src) and not (page.parent / src).resolve().is_file():
            sys.exit(f"{page} asks for {src}, which isn't there")
PY

python3 scripts/versions.py --html _site/versions/index.html

echo "Published widgets/latest from widgets/$version"
echo "Published break/ from break/$break_version"
if [ -n "$nav_version" ]; then echo "Published nav/latest from nav/$nav_version"; fi
