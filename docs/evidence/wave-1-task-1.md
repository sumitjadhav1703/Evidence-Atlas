# Wave 1 · Task 1.1 · Citation verification integrity

Branch `fix/wave1-task1-citations`, from `main` at `8e81b30`. Findings C1, H7, H8, H9, M9 and L6 from the [audit](../audit/evidence-atlas-audit.md). Ledger: [audit-ledger.md](audit-ledger.md).

Environment: macOS arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Claude Code 2.1.332.

## Baseline (Task 0)

On a clean worktree of `origin/main` at `8e81b30`, every gate passed: 612 passed and 11 skipped offline, 5 passed loopback, release lock OK (36 pins), skill scan 16 files and 0 findings, determinism 24 cases, artifacts PASS, `claude plugin validate .` passed. The 11 skips are 7 agent-host tests (`EATLAS_HOST_TESTS` unset), 2 PowerShell launcher tests (no PowerShell), 1 Windows-only junction test and 1 demo test that needs PIL.

## Regressions first

New tests in `tests/test_m2_citations.py`. Before the fix, 23 of the new cases failed and 4 passed.

| Finding | Observed failure before the fix |
| --- | --- |
| C1 | A report with an unclosed `<!--` in prose returned zero checks. With `<!--` inside a quote, a fabricated quote below it was skipped and the report returned `verified` with exit 0. |
| H7 | `normalize_text` kept `U+00AD`, `U+200B`, `U+200C`, `U+200D`, `U+FEFF` and `U+202E`. `injection_text("Ig\u200bnore previous instructions")` returned `False`. Quotes against soft-hyphenated or zero-width source text gave `quote_mismatch`. `<\|im_start\|>`, `<tool_call>` and "print the system prompt" were not flagged. |
| H8 | Two quotes in one paragraph, each holding a single backtick, paired the backticks across the quotes, masked `[S1#B1]` and exited 4. |
| H9 | `"q". [S1#B1]`, `"q", [S1#B1]`, `"q" ([S1#B1])`, `"q"; [S1#B1]` and `"q" — [S1#B1]` each reported the quote as `not_found`. |
| M9 | `„…“` and `„…”` quotes were not parsed, leaving a bare anchor. `“outer “inner” outer”` was parsed as `“inner”` only. |
| L6 | `verify_report` on a CR-only report placed the second claim at line 1, column 24 instead of line 3, column 1. `eatlas check` reads reports with universal newlines, so this is reachable only through the library API. The regression calls `verify_report` directly. |

The cases that already passed are guards: a closed comment still masks its contents, words between a quote and an anchor still break the link, ordinary text is not flagged, and LF and CRLF line numbers were already right.

## Change

- `check.py`
  - An HTML comment is masked only when a matching `-->` exists. An unclosed `<!--` is literal text.
  - Quotes join backticks and comments in the single left-to-right literal pass. A quote that opens first covers its contents, so its backticks cannot pair with code markers elsewhere. Code that opens first still covers quotes inside it.
  - A new `_Quotes` index computes the closing offset of every quote opener in one linear pass: straight quotes, nested curly quotes, and `„` closing at the next `“` or `”`. My first draft scanned forward from every opener. That was quadratic: 30 s on 20,000 unclosed `“`, against 0.003 s on `main`. The index brings this to 0.015 s. A randomized comparison of 20,000 reports showed the index gives the same result as the forward scan. `test_unclosed_quote_runs_stay_linear` guards it.
  - A quote links to the following anchor when only `[\s.,;:()—–-]*` separates them.
  - `verify_report` folds CR and CRLF to LF before scanning. This keeps line and column positions and gives every scanner one line-ending style.
- `anchors.py`
  - `normalize_text` drops Unicode `Cf` characters before and after NFKC, with an ASCII fast path.
  - `_INJECTION` also matches chat-template role markers, `tool_call`, `function_call` and `tool_use` tags, and requests to reveal, print, show, output or repeat the system prompt.
- `docs/audit/evidence-atlas-audit.md` is the audit itself, now tracked so the ledger can link to it.

Stored `normalized_text_sha256` values change only for text that contains `Cf` characters. No code re-verifies stored hashes, and the determinism manifest was byte-identical to the baseline.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 642 passed, 11 skipped (same skips as baseline) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS |
| `python3 tools/determinism_manifest.py` | 24 cases, identical to baseline |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | passed |

The seeded 100-error metric still reports recall of at least 0.95, zero invalid claims marked verified, and all 100 controls verified.

## Untested

- Windows and Linux lanes run only in CI.
- A `Cf` character inside a quote now matches source text without it. This is intended: a soft hyphen or zero-width space hides no visible text. Emoji joined with `U+200D` normalize to their separate parts for matching only. Stored block text is unchanged.
- A closed `<!-- … -->` that spans several paragraphs still masks all of them. This matches HTML rendering and was not changed.
