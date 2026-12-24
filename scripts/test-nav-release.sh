#!/usr/bin/env bash
# Tests the navigation version named in nav/LATEST with every page that would get it: the live widgets and Break, and the
# release before each, which a rollback would bring back. Pages with a navigation of their own (widgets up to v16, Break v1)
# or a pinned one don't load nav/latest/ and are skipped.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

version="$(tr -d '[:space:]' < nav/LATEST)"
python3 tests/nav_test.py "nav/$version"

for kind in widgets break; do
  live="$(tr -dc '0-9' < "$kind/LATEST")"
  for n in "$live" "$((live - 1))"; do
    folder="$kind/v$n"
    [ -d "$folder" ] || continue
    if ! grep -qE 'src="[^"]*nav/latest/' "$folder/index.html"; then echo "$folder has its own navigation"; continue; fi
    if [ "$kind" = widgets ]; then python3 tests/widget_test.py "$folder"; else python3 tests/break_page_test.py "$folder"; fi
  done
done
