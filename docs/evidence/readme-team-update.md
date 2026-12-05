# PyPI badges and README polish (PR #46)

Branch `release/v0.1.0-pypi-badges`, rebuilt on `main` at `adf9224`, 2026-12-05. macOS 27.2.1 arm64, uv 0.13.12, uv-managed CPython 3.13.14, gh 2.106.0.

## Why

`evidence-atlas` 0.1.0 is on PyPI (release run 47496275608, GitHub Release `v0.1.0`), so the held-back PyPI badges can go in.

While this PR was open, two README updates were pushed straight to `main`. The first, `8c9e7c9`, renamed the sections, so CI run 47498197003 failed on all 16 test lanes: `tests/test_distribution_readme.py` stopped at collection with `ValueError: substring not found`. A first version of this PR adapted the tests to that layout. The second push, `adf9224`, went back to the PR #43 layout and kept a new "what it does" table, and the existing tests pass on it. This PR was then rebuilt on `adf9224`, keeping only the badges, the visual polish and one stricter test.

## Changes

- **Badges.** The static Python 3.11 to 3.14 badge is replaced by the PyPI version and PyPI Python versions badges, centered under the tagline. On 2026-12-05 shields.io rendered them as `pypi: v0.1.0` and `python: 3.11 | 3.12 | 3.13 | 3.14`.
- **Look.**
  - The recorded demo and its caption are centered.
  - Three highlight cards (Strict, Local, Agent-ready) sit under the demo. Each repeats a claim already made further down the page.
  - The "what it does" table has check and cross marks.
  - A footer links PyPI, Releases, the changelog, issues and the security policy.
- **Tests.** Any number followed by "seconds" or "minutes" now fails the speed-claim test. The absolute-link test stops at a double quote, so links inside HTML attributes are checked too.

## Checks

| Command | Result |
| --- | --- |
| `gh api markdown -f mode=gfm` with GitHub's light stylesheet, viewed in the browser pane at desktop width and at 375×812 | logo, centered badges, demo, cards, marked table and footer render; at 375 pixels the page scroll width is 375 |
| `readme_renderer[md]` 46.0, GFM (what PyPI uses) | 7 images, 6 tables, `align="center"` kept on the badge `div` |
| `uv lock --check` | passed |
| `uv run --locked ruff check .` and `ruff format --check .` | passed |
| `uv run --locked pytest -q -W error` | 2039 passed, 19 skipped |
| `python3 tools/check_release_lock.py` | matches, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS |

## Not tested here

- The README as GitHub and PyPI show it after merge. PyPI shows the 0.1.0 README until the next release.
- Who may push to `main`. Branch protection is a repository setting only the owner can change.
