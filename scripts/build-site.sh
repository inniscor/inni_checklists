#!/usr/bin/env bash
# Builds the GitHub Pages site into _site/.
# Copies every tracked file except .github/, scripts/ and tests/, then publishes the
# version named in widgets/LATEST as widgets/latest/.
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

rm -rf _site
mkdir _site
git ls-files -z | grep -zv -e '^\.github/' -e '^scripts/' -e '^tests/' | xargs -0 cp --parents -t _site
cp -r "widgets/$version" _site/widgets/latest
touch _site/.nojekyll

# Fingerprint the shared files: each widget page asks for lib/<name>.js?v=<hash of that file>, so a browser that cached
# the shared files of an earlier publish (Pages lets it keep them 10 minutes) fetches the ones that match the page.
python3 - <<'PY'
import hashlib, pathlib, re
site = pathlib.Path("_site")
for page in [*site.glob("widgets/**/*.html"), *site.glob("break/*.html")]:
    def stamp(m):
        f = page.parent / m.group(2)
        if not f.is_file():
            return m.group(0)
        return f'{m.group(1)}{m.group(2)}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:10]}{m.group(3)}'
    text = page.read_text()
    new = re.sub(r'(<script src=")(lib/[\w.-]+\.js)(")', stamp, text)
    if new != text:
        page.write_text(new)
PY

echo "Published widgets/latest from widgets/$version"
