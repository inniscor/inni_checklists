# For agents working on this repository

Soccer card checklists: the data is in Grist, one document per set. The widgets those documents show, and a standalone page called Break, are plain HTML and JavaScript with no build step. The [README](README.md) covers everything here in more detail.

## Before you start
- **An internal architecture document exists** and isn't in this repository. If you don't have it, ask the owner for it. This repository is public: don't copy the document, its link, or the owner's notes into a file, an issue or a pull request.
- **Tasks are GitHub issues.** Link the pull request to its issue.

## Where to work
| Folder | Rule |
|---|---|
| `widgets/dev/` | Widget changes go here. Only the Sandbox document uses it |
| `widgets/v1/`, `v2/`, … | Released and frozen. Never edit one, not even for a small fix |
| `widgets/latest/` | Generated when the site is published. Never commit it |
| `break/dev/` | Changes to the Break page go here. It's at `/break/dev/`, with its own saved breaks. |
| `break/v1/`, … | Released and frozen, like the widgets'. The live page, `/break/`, is made from the one named in `break/LATEST` |
| `nav/dev/` | Changes to the shared navigation go here. A new version may only add to what pages use: see [Navigation](README.md#navigation) |
| `nav/v1/`, … | Released and frozen. `nav/latest/` is generated, like the widgets' |
| `checklists/dev/` | The page listing every set, at `/checklists/dev/` |
| `checklists/v1/`, … | Released and frozen. The live page, `/checklists/`, is made from the one named in `checklists/LATEST` |
| `shared/dev/` | Changes to what the checklists and Break share go here, such as the cards, the values and the watchlists. They reach both dev pages, so run both pages' tests. See [Shared files](README.md#shared-files) |
| `shared/v1/`, … | Released and frozen |
| `versions.json` | Which version of each component (the navigation, and the shared files) the live and dev pages load. It overrides the pages' script tags. The pages' own live versions are in `widgets/LATEST`, `break/LATEST` and `checklists/LATEST`. See [Which components each page loads](README.md#which-components-each-page-loads) |
| `sets.json` | Read by every live set and by Break as soon as it's merged |

## Testing
```
pip install playwright && python3 -m playwright install chromium
python3 tests/widget_test.py        # widgets/dev, about 2 minutes
python3 tests/break_page_test.py    # break/dev
python3 tests/nav_test.py           # nav/dev
python3 tests/checklists_page_test.py  # checklists/dev
python3 tests/versions_test.py      # versions.json and the site's build
python3 scripts/test-live.py --all  # everything that's live
```
Set `CHROME_PATH` to use an installed Chrome. Add a test for every fault you fix.

## Ask the owner first
- Before **merging** a pull request, and before **releasing** (changing `widgets/LATEST`, `break/LATEST`, `checklists/LATEST`, or anything under `live` in `versions.json`). You can make a change, run the tests and open a pull request without asking.
- Before changing anything in a live Grist document. Checks in the Sandbox and the live sets are done by hand.
- Before changing a document's widget URL. Grist then resets the widget's access to "none", and it stops loading.

## With each change
- Note a widget change under **Unreleased** in `widgets/CHANGELOG.md`, with anything the documents need under **Requires**. A Break change goes in `break/CHANGELOG.md`, a navigation change in `nav/CHANGELOG.md`, a change to the page listing every set in `checklists/CHANGELOG.md`, and a change to the shared files in `shared/CHANGELOG.md`.
- If visitors will see a difference, update the user guide section of the README, and tell the owner that the User Guide needs it too.
- Text on screen is labels only: no explanations, and counts or actions rather than "No …" or "Not …".
