# Release prep before publishing 0.1.0

Branch `fix/release-prep`, from `main` at `93faf33`, 2026-12-03. macOS arm64, uv-managed CPython 3.13.14 and 3.14.7.

## What changed and why

- **Python 3.14.** `requires-python` is `>=3.11,<3.15` with the 3.14 classifier, and CI adds a 3.14 lane to each of the four operating systems (16 lanes; `determinism_compare --expect 16`). Re-locking added only cp314 wheel hashes to `uv.lock` and `requirements-release.txt`; no package version changed.
- **3.14 test failures.** On 3.14 with `-W error`, 69 tests failed because `tld` 0.13.2 (the newest release) calls the deprecated `codecs.open` while loading its suffix list. A pytest `filterwarnings` entry does not help, because the command-line `-W error` wins. `frontier._OfflineSuffixParser.get_tld_names` now ignores exactly that warning around the load.
- **Changelog.** The unreleased entries are folded into the dated `## [0.1.0]` section, the false "MCP server is not part of this release" limitation is removed, and compare links are added.
- **Local state.** `.impeccable/` is gitignored, and `tools/check_artifacts.py` refuses `.kiro`, `.impeccable` and `.claude` in an sdist.
- **Release workflow comment** points to `docs/dev/RELEASE.md`; the old pointer named the pre-rename repository.
- **Project URLs** add `Changelog` and `Documentation`.
- **Audit A1-3.** `tools/determinism_manifest.py` wrote a manifest of empty cases and exited 0 when run with a Python that could not import `evidence_atlas`. It now exits 1 and names the cases with an unexpected exit code. The documented command is `uv run --locked python tools/determinism_manifest.py`.
- **CodeQL alerts #1 and #2** (`py/overly-large-range`, `src/evidence_atlas/check.py:82`). CodeQL read the astral escapes `\U00016fe0`, `\U0001b000` and `\U00020000` in the `_UNSPACED` literal class as U+FFFD, so it reported three distinct ranges as overlapping. The class is now built from a table of code points. A comparison over every code point from U+0000 to U+10FFFF, surrogates excluded, found 0 differences between the old and new patterns.

## Commands and results

| Command | Result |
| --- | --- |
| `uv run --locked pytest -q -W error tests/test_m4_determinism.py -k unexpectedly` before the fix | 1 failed |
| `python3 tools/determinism_manifest.py --out det.json` (system Python 3.15, no `evidence_atlas`) after the fix | exit 1, names all 24 cases |
| `uv run --locked python tools/determinism_manifest.py --out det.json` | exit 0, 24 cases |
| `uv run --locked pytest -q -W error tests/test_m2_frontier.py -k codecs` with the old `frontier.py` | 1 failed |
| Same, with the fix | passed |
| `UV_PROJECT_ENVIRONMENT=<scratch> uv run --locked --python 3.14 pytest -q -W error` | 1940 passed, 20 skipped, 1 failed (the new test's cache name, fixed after this run) |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `uv run --locked pytest -q -W error` (3.13.14) | 1942 passed, 20 skipped |
| `python3 tools/skill_scan.py --format text` | PASS |

## Not tested here

- Python 3.14 on Windows, Linux and Intel macOS: the new CI lanes cover them.
- `pip install` on 3.15: uv ignores the `requires-python` upper bound, so `uv tool install` on 3.15 installs anyway (audit A1-1).
