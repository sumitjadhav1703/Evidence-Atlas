# Wave 1 · Task 1.1 · Citation verification integrity

Branch `fix/wave1-task1-citations`, from `main` at `8e81b30`. Findings C1, H7, H8, H9, M9 and L6 from the [audit](../audit/evidence-atlas-audit.md). Ledger: [audit-ledger.md](audit-ledger.md).

Environment: macOS arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Claude Code 2.1.332.

## Baseline (Task 0)

On a clean worktree of `origin/main` at `8e81b30`, every gate passed: 612 passed and 11 skipped offline, 5 passed loopback, release lock OK (36 pins), skill scan 16 files and 0 findings, determinism 24 cases, artifacts PASS, `claude plugin validate .` passed. The 11 skips are 7 agent-host tests (`EATLAS_HOST_TESTS` unset), 2 PowerShell launcher tests (no PowerShell), 1 Windows-only junction test and 1 demo test that needs PIL.

## Regressions first

New tests are in `tests/test_m2_citations.py`. Before the first fix attempt, 23 of the new cases failed and 4 passed. The review round added guard tests, listed under Review below.

| Finding | Observed failure before the fix |
| --- | --- |
| C1 | A report with an unclosed `<!--` in prose returned zero checks. With `<!--` inside a quote, a fabricated quote below it was skipped and the report returned `verified` with exit 0. |
| H7 | `normalize_text` kept `U+00AD`, `U+200B`, `U+200C`, `U+200D`, `U+2060` and `U+FEFF`. `injection_text("Ig\u200bnore previous instructions")` returned `False`. Quotes against soft-hyphenated or zero-width source text gave `quote_mismatch`. `<\|im_start\|>`, `<tool_call>` and "print the system prompt" were not flagged. |
| H8 | Two quotes in one paragraph, each holding a single backtick, paired the backticks across the quotes, masked `[S1#B1]` and exited 4. This is what CommonMark renders, and the result fails closed. Deferred: see Review. |
| H9 | `"q". [S1#B1]`, `"q", [S1#B1]`, `"q" ([S1#B1])`, `"q"; [S1#B1]` and `"q" — [S1#B1]` each reported the quote as `not_found`. |
| M9 | `„…“` and `„…”` quotes were not parsed, leaving a bare anchor. `“outer “inner” outer”` was parsed as `“inner”` only. |
| L6 | `verify_report` on a CR-only report placed the second claim at line 1, column 24 instead of line 3, column 1. `eatlas check` reads reports with universal newlines, so this is reachable only through the library API. The regression calls `verify_report` directly. |

The cases that already passed are guards: a closed comment still masks its contents, words between a quote and an anchor still break the link, ordinary text is not flagged, and LF and CRLF line numbers were already right.

## Change

- `check.py`
  - An HTML comment is masked only when a matching `-->` exists. An unclosed `<!--` is literal text.
  - A new `_Quotes` index, built per prose section, records where the quote opened at each offset would end. Each opener's span depends only on the text after it, so the opener that comes first in reading order wins and nothing inside its span can open, close or steal another quote. The rules are:
    - A straight quote closes at the next unescaped straight quote.
    - A curly `“` closes at the matching `”`, with inner `“…”` pairs nested and `„` treated as an ordinary character.
    - A `„` closes at the next `“` or `”`.
    The tables are computed right to left in one pass. Pathological inputs of 100,000 to 300,000 characters take 0.03–0.12 s. `test_unclosed_quote_runs_stay_linear` and `test_mixed_quote_runs_stay_linear` guard this.
  - An unclosed `“` or `„` fails closed: its text runs to the section end and is reported as an unanchored quote, so no inner quote can verify in its place. A lone straight quote, such as `5" screen`, stays prose as on `main`.
  - A quote links to the following anchor when only `[\s.,;:()—–-]*` separates them.
  - `verify_report` folds CR and CRLF to LF before scanning. This keeps line and column positions and gives every scanner one line-ending style.
- `anchors.py`
  - `normalize_text` drops invisible characters before and after NFKC, with an ASCII fast path. Those characters are `U+00AD`, `U+180E`, `U+200B`–`U+200D`, `U+2060`–`U+2064`, `U+FEFF` and the tag block `U+E0000`–`U+E007F`. Bidirectional controls are kept.
  - `injection_text` removes every `Cf` character, bidirectional controls included, before scanning. It also scans text hidden in tag characters separately.
  - `_INJECTION` also matches chat-template role markers, the complete tags `<tool_call>`, `<function_call>` and `<tool_use>`, and requests to reveal, print, show, output or repeat the system prompt.
- `docs/audit/evidence-atlas-audit.md` is the audit itself, now tracked so the ledger can link to it.

Stored `normalized_text_sha256` values change only for text that contains the dropped invisible characters. No code re-verifies stored hashes, and the determinism manifest was byte-identical to the baseline.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 663 passed, 11 skipped (same 11 skips as baseline) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS |
| `python3 tools/determinism_manifest.py` | 24 cases, identical to baseline |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | passed |

The seeded 100-error metric still reports recall of at least 0.95, zero invalid claims marked verified, and all 100 controls verified.

## Review

The read-only `semantic_reviewer` returned REQUEST_CHANGES with two blocking findings. Both were confirmed locally as false `verified` results that `main` rejects.

1. **Quote precedence let a code span shift over a claim.** The first attempt at H8 let a quote opening first hide its backtick from code-span pairing. A later backtick then paired with another one, which masked prose that CommonMark renders as visible text. With source ``Use run `make` now.``, the report ``"run `make" [S1#B1] and ` "fabricated claim" [S1#B1] ` `` returned `verified`. The quote-precedence branch was removed. Code spans pair exactly as before and as CommonMark does. `test_h8_quote_backtick_cannot_shift_a_code_span_over_a_claim` covers this case.
2. **Stripping bidirectional controls let a reordered quote verify.** `"The value is \u202e51\u202c units" [S1#B2]` renders as "15 units", but it verified against "51 units". Bidirectional controls are now kept for matching and removed only for injection scanning. `test_h7_bidi_reordered_quote_does_not_verify` covers this case.

The non-blocking suggestions were also applied:
- Negative tests for documentation text.
- Tag-character decoding for injection scanning.
- A CHANGELOG note on `\r\n` in API quote output.
- A rechecked test count.

**H8 is deferred for an owner decision.** The audit's fix contradicts CommonMark rendering and opens a bypass. The behavior is unchanged from `main`: a report with an unescaped backtick in each of two quotes fails closed, and the escaped form (`\` before the backtick) verifies. Both are now pinned by tests. A better diagnostic, such as a hint that a quote's backtick opened a code span, could come in a later task.

### Second review

The second read-only review returned REQUEST_CHANGES with two more blocking findings. Both were confirmed and fixed.

1. **A German closing quote stole the outer curly closer.** A `“` that closed a `„` was also pushed as a curly opener. The report `“Fabricated „real fact“ [S1#B3] stuff” [S1#B3]` then verified, while `main` returned `quote_mismatch`.
   - The quote index is built per prose section, so a stray `„` cannot use up a quote in a later paragraph.
   - Covered by `test_m9_german_closer_does_not_steal_an_outer_curly_quote` and `test_m9_unclosed_low_quote_does_not_hide_a_later_paragraph_quote`.
2. **Unclosed `<!--` openers were quadratic.** Each one searched to the end of the report: `"<!--" * 250000` took 25 s, against 0.1 s on `main`.
   - Once no closer remains, later openers skip the search. That input now takes 0.17 s.
   - Covered by `test_c1_many_unclosed_comments_stay_linear`.

A randomized check of 30,000 strings compared the straight and low-quote closings with a forward scan and found them identical. It also confirmed that every curly closing lands on a later `”`.

### Third review

The third read-only review found that `“Fabricated „real fact” [S1#B3]` verified. In that report the pending `„` took the `”`, and the outer `“` was read as prose. `main` returned `quote_mismatch`.

The fourth review replaced the fix described below. The test for this case remains. The interim fix gave `„` and `“` openers one shared stack, and the most recent opener decided how a high quote was read:
- A high quote that closes a `„` also closes the innermost open `“` at the same character. Mixed styles are ambiguous, so the outer text is checked and fails rather than being skipped.
- Otherwise `“` opens a curly quote and `”` closes the most recent one.

Closed entries are dropped lazily, which keeps the pass linear: 0.05 s on 300,000 mixed quote characters. Both closers are covered by `test_m9_low_quote_inside_an_open_curly_quote_fails_closed`, and `test_mixed_quote_runs_stay_linear` guards the timing. Under that interim design, a legitimate English quote containing a complete Polish `„…”` quote failed closed. Under the final index it still fails closed, but for a different reason: the inner `”` closes the outer quote.

### Fourth review

The fourth review found that a `„` inside a straight-quoted span stayed open in the shared stack. It then took the next `“`, and a visible `“Fabricated claim”` went unchecked. The reproducing reports were `"and „plain" [S1#B2] “Fabricated claim” [S1#B3]` and `"„" [S1#B2]. The source says “Fabricated claim” [S1#B3].`

The stack design was replaced with the context-free index described under Change. The earliest opener wins, as in `_references`, so a span hides every quote mark inside it.

The rewrite showed that any rule that lets an inner quote stand in for an unclosed outer one reopens this class of bug. Unclosed curly and low quotes now fail closed. This is the only new fail-closed policy in this round, and the ledger and CHANGELOG record it. A multi-paragraph quotation that closes only on its last paragraph now fails, where `main` verified it.

- `test_m9_low_quote_inside_a_straight_quote_cannot_steal_a_curly_opener` covers both reproducing reports.
- `test_unclosed_curly_or_low_quote_fails_closed`, `test_lone_straight_quote_is_still_prose` and `test_escaped_low_quote_is_literal` pin the policy.
- `test_m9_german_closer_does_not_steal_an_outer_curly_quote` now expects the outer quote to fail as unanchored.

A differential fuzz compared HEAD with `main` over 1.1 million random reports that contain the word "Fabricated". It flagged every report that verifies on HEAD but not on `main`, and found 56 distinct shapes. Each was reviewed. All of them are intended changes:
- C1: an unclosed `<!--` no longer hides the anchors after it.
- H9: punctuation gaps such as `“.”, [S1#B2]`.
- M9: `„…“` quotes whose text is in the source.

No hit verified a quote that contains the fabricated text.

## Untested

- Windows and Linux lanes run only in CI.
- An invisible character inside a quote now matches source text without it. Zero-width joiners and non-joiners can change glyph shaping in Persian and Indic scripts, and emoji joined with `U+200D` split into their parts. Neither changes which letters are read. This applies to matching only, and stored block text is unchanged.
- `injection_suspected` is a warning. The new patterns can fire on pages that document chat templates or tool-call tags.
- A closed `<!-- … -->` that spans several paragraphs still masks all of them. This matches HTML rendering and was not changed.

## Review verdict

The fifth read-only `semantic_reviewer` pass returned **APPROVE** with no blocking findings, at `bf72317`. Its differential probe against `main` used 2.5 million random reports, with and without comment tokens. Every report that verifies on this branch but not on `main` was one of the intended changes: C1, H9 or M9. Its targeted probes of escapes, section boundaries, lone straight quotes and anchors inside unclosed quotes either failed closed or matched `main`. Run time scaled linearly up to 2 million characters.

Three non-blocking notes were applied afterwards:
- The CHANGELOG now explains that a quote never crosses a blank line or code block, and how to write a literal mark.
- The policy wording in this note was corrected.
- The curly table is one entry smaller.

CI on the 12 OS/Python lanes is recorded in the pull request.
