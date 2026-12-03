# Bug hunt fixes: citation checks (B1–B6)

Branch `fix/bughunt-check`, from `main` at `e02b733`. Findings B1 to B6 of the [December 2026 bug hunt](../audit/bug-hunt-2026-12.md). Environment: macOS 27.2.1 (arm64), CPython 3.13.14, uv 0.12.5, markdown-it-py 4.3.0.

Owner decisions applied (2026-12-02): B4 quotes match at word boundaries, checking every occurrence; B5 superscripts and subscripts are mapped inside `anchors.normalize_text` before NFKC, with `PARSER_VERSION` bumped to `"3"`. [ADR 0002](../adr/0002-deterministic-anchors-and-verification.md) states both rules.

## Changes

| Finding | Fix |
| --- | --- |
| B1, B2 | `check._literal_ranges` takes inline literals from markdown-it's own inline parse (CommonMark with GFM tables). The `backticks`, `link`, `image`, `autolink` and `html_inline` rules are wrapped to record what they consume, and `check._content_map` maps each block's content back to report offsets. Code spans, raw HTML tags and comments, autolinks and link destinations and titles are masked; link text and image alt text stay visible. Raw HTML blocks mask only their tags and comments (`check._html_tags`, with markdown-it's terminator guard). Tags that GitHub's tag filter shows as text are never masked. B1 and B2 share one root cause, regex masking instead of a parse, so one commit fixes both. |
| B3 | `check._prose` reads quotation-mark character references (`&quot;`, `&#34;`, `&#x22;`, `&ldquo;`, `&rdquo;`, `&laquo;`, ...) and the fullwidth `＂` as the marks they render, keeping raw offsets. A bare anchor that follows a closing mark the scanner did not open with (`\"`, `”`, `“`, `»`, `«`, `›`, `‹`) has the phrase back to the nearest mark of the same family checked as its quote (`check._unparsed`). With no such mark it fails closed with an empty quote, except a straight `"`, which stays an inch or ditto mark. |
| B4 | `check._find` requires a non-word character or the block edge next to a match whose quote edge is a word character (`\w` or a combining mark), trying every occurrence. `verify_report`, `suggested_anchor` and `eatlas cite` share it. |
| B5 | `anchors._SCRIPTS` maps U+00B2, U+00B3, U+00B9 and the superscripts and subscripts in U+2070–U+209F to `^x` and `_x` before NFKC. Circled and parenthesized digits keep folding: they label items and the folded digit keeps their value (`test_normalization_equates_compatibility_characters_and_spacing` pins `③` = `3`). `PARSER_VERSION` is `"3"` in its own commit. |
| B6 | Container prefixes of a paragraph's continuation lines, located from markdown-it block maps, are left out of quote text and read as whitespace between a quote and its anchor. |

## Regressions first

All in `tests/test_m2_citations.py`; 38 new test cases. Each `check_report` call runs the CLI (`eatlas check --json`) end to end; `test_b1_to_b4_mcp_check_matches_the_cli` runs the MCP `eatlas_check` tool in process and compares its checks with the CLI's.

| Finding | Test | Before the fix | After |
| --- | --- | --- | --- |
| B1 | `test_b1_backtick_in_a_literal_cannot_hide_a_visible_quote[autolink, html-attribute, link-destination, table-cell]` | `assert 0 == 4` (exit 0, fabricated quote verified), all 4 | exit 4, `quote_mismatch` |
| B1 | `test_b1_code_spans_and_literals_are_still_masked` (guard) | `assert 4 == 0`: a link title's `[S1#B1]` was read as an anchor | pass |
| B2 | `test_b2_visible_comment_opener_does_not_mask[across-paragraphs, inside-attributes]` | `assert 0 == 4`, both | exit 4, `quote_mismatch` |
| B2 | `test_b2_comments_in_html_blocks_are_still_masked` (guard) | passed | pass |
| B3 | `test_b3_every_visible_quotation_mark_is_checked[13 forms]`: `&quot;`, `&#34;`, `&#x22;`/`&#X22;`, `&ldquo;…&rdquo;`, `＂`, `”…”`, `«…»`, `»…«`, `‹…›`, `\"…\"`, `\“…\”`, `"…\"`, `\"…"` | `assert 0 == 4`, all 13 | exit 4 for the fabricated quote, exit 0 for the real one |
| B3 | `test_b3_unparsed_closing_mark_before_an_anchor_fails_closed[», ”, &raquo;]` | `assert 0 == 4`, all 3 | exit 4, empty quote, `quote_mismatch` |
| B3 | `test_b3_escaped_marks_away_from_an_anchor_stay_literal` | passed | pass |
| B4 | `test_b4_quote_must_match_at_word_boundaries` | `assert 0 == 4` | exit 4 |
| B4 | `test_b4_every_occurrence_is_tried`, `test_b4_punctuation_edges_and_block_edges_need_no_boundary` (guards) | passed | pass |
| B5 | `test_b5_superscripts_and_subscripts_stay_distinct` | `AssertionError: assert '102' == '10^2'` | pass |
| B5 | `test_b5_superscript_number_does_not_verify_a_different_number` | `assert 0 == 4` | exit 4 |
| B6 | `test_b6_quote_wrapped_across_container_lines_verifies[blockquote, nested, list-in-quote, anchor-next]` | `assert 4 == 0`, all 4 (`list` and `lazy` passed) | exit 0, `verified` |
| B6 | `test_b6_container_marker_inside_the_quote_text_still_counts` (guard) | passed | pass |
| B1–B4 | `test_b1_to_b4_mcp_check_matches_the_cli` | `assert 0 == 4` | exit 4, MCP checks equal CLI checks |

## Tests that changed

- `tests/test_m12_perf.py`: `_reference_normalize` applies `anchors._SCRIPTS` (B5). `test_block_search_matches_the_reference` and `test_check_and_find_match_the_reference` compare against `_reference_contains`, an independent word-boundary reference (B4). `test_verified_report_normalizes_only_cited_blocks` cut its quotes at 30 characters, mid-word; it now cuts at the last space. These tests pinned the old substring rule, which the owner changed.
- No golden fixture changed. No fixture pins `parser_version` `"2"`.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 159 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1723 passed, 19 skipped (PowerShell, Windows-only and agent-host cases) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/skill_scan.py --format text` | 17 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py --out <scratch>/determinism.json` | 24 cases written. Against `e02b733` all 24 differ, only in `evidence.json`; against `e02b733` with `PARSER_VERSION = "3"` none differ. So the only change is the recorded parser version; no fixture has superscripts. (`python3` without the project environment cannot import `evidence_atlas`, so the tool ran under `uv run`.) |
| `git diff e02b733 --check` | clean |

## Performance

markdown-it's inline parse is linear but slower than the old regex pass. Measured with `_references` on this machine: 5.4 MB of ordinary prose with quotes, code and links 3.7 s (2.3 s before); 0.9 MB of `*a ` 1.6 s (0.3 s); 1.6 MB of `[a](` 13 s, of which plain `markdown_it.parse` takes about 5 s per 0.8 MB, all of it in markdown-it's link destination parser. Doubling each adversarial input doubles the time. The existing linear-time guards (`test_c1_many_unclosed_comments_stay_linear`, `test_unclosed_quote_runs_stay_linear`, `test_mixed_quote_runs_stay_linear`) pass unchanged.

## Not tested or left open

- A 40,000-report random fuzz of container, table, HTML and quote syntax raised no exception. 8 inline blocks in 48,448 could not be placed in the report: a paragraph whose first line holds only a list marker and Unicode whitespace that CommonMark trims. Such content is checked unmasked, which fails closed.
- GitHub's sanitizer strips more HTML than markdown-it shows; only its tag filter is modelled. Text inside a raw HTML block that a browser would hide (an unclosed comment, `<script>` content) is checked, which fails closed.
- Single quotation marks (`'…'`, `‘…’`) are still not quotes. Entities inside raw HTML blocks are decoded, but a Markdown escape there is treated as an escape, although HTML shows the backslash.
- Compatibility characters that contain a superscript, such as `㎡`, still fold through NFKC to `m2`.
- With the word-boundary rule, a quote in a script without spaces between words (Chinese, Japanese, Thai) verifies only when it starts and ends next to punctuation, whitespace or a block edge. ADR 0002 records this cost.
- `REPORT_TEMPLATE.md` (`render.REPORT_TEMPLATE`, outside this branch's files) still recommends backslash escapes for literal quotation marks. That stays true away from an anchor; directly before an anchor an escaped pair is now checked as a quote.
- Windows and Linux were not run locally; CI covers them.
