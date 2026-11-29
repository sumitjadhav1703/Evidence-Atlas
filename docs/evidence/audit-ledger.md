# Audit remediation ledger

This ledger tracks every finding in the [line-by-line code audit](../audit/evidence-atlas-audit.md) through Waves 1–5 of the remediation plan. Each finding gets a failing regression before its fix. Status is one of `OPEN`, `FIXED`, `NOT_REPRODUCED` (the regression passed before any change, so the finding was skipped), `COVERAGE_ADDED` (tests only), or `DEFERRED` with a reason.

The owner stated that all 67 findings were verified against `main` at `8e81b30`. Per-PR evidence notes record commands, environments and results.

| ID | Task | Regression test | Observed before the fix | Status | PR |
| --- | --- | --- | --- | --- | --- |
| C1 | 1.1 | `test_m2_citations.py::test_c1_unclosed_comment_does_not_mask_the_rest_of_the_report` | Prose variant returned zero checks; quote variant returned `verified` (exit 0) with a fabricated quote below the unclosed `<!--` | FIXED | 1 |
| H1 | 1.2 | `test_m2_fetch.py::test_h1_robots_groups_do_not_bleed_across_unusual_agent_tokens` | `Disallow: /research` for `MJ12bot`, `360Spider`, `Baiduspider/2.0`, `GPTBot/1.0` and `AhrefsBot/7.0` leaked into the `*` and `EvidenceAtlas` groups and blocked the page (10 cases) | FIXED | 2 |
| H2 | 1.2 | `test_m2_fetch.py::test_h2_seeds_only_rejects_a_redirect_to_a_sibling_subdomain`, `test_m2_frontier.py::test_h2_*` | A `seeds-only` seed on `www.` redirected to `cdn.` on the same registrable domain, and the crawler fetched the sibling's robots.txt; `SeedScope.admits` accepted sibling hosts | FIXED | 2 |
| H3 | 1.3 | | | OPEN | |
| H4 | 1.3 | | | OPEN | |
| H5 | 1.3 | | | OPEN | |
| H6 | 1.3 | | | OPEN | |
| H7 | 1.1 | `test_m2_citations.py::test_h7_*` | `normalize_text` kept `U+00AD`, `U+200B`–`U+200D`, `U+2060` and `U+FEFF`. `injection_text("Ig\u200bnore previous instructions")` was `False`. Soft-hyphen and zero-width quotes gave `quote_mismatch`. Role and tool-call markers and tag-character smuggling were not flagged | FIXED. Bidirectional controls are kept for matching, because stripping them let a reordered quote verify (review finding) | 1 |
| H8 | 1.1 | `test_m2_citations.py::test_h8_*` | Reproduced: backticks paired across two quotes, masking `[S1#B1]` (exit 4). This matches CommonMark, which renders that span as code. The audit's fix (quotes before code spans) let a quote's backtick move a code span over a visible fabricated claim, which then verified. It was reverted in review | DEFERRED (owner decision): the current behavior fails closed and escaped backticks (`\` before the backtick) verify. Guard tests added | 1 |
| H9 | 1.1 | `test_m2_citations.py::test_h9_trivial_punctuation_keeps_quote_anchor_linkage` | `"q". [S1#B1]`, `"q", …`, `"q" (…)`, `"q"; …` and `"q" — …` each reported the quote as `not_found` (exit 4) | FIXED | 1 |
| H10 | 3.1 | | | OPEN | |
| H11 | 2.2 | | | OPEN | |
| H12 | 4.1 | | | OPEN | |
| H13 | 2.2 | | | OPEN | |
| H14 | 5.1 | | | OPEN | |
| H15 | 5.1 | | | OPEN | |
| H16 | 5.1 | | | OPEN | |
| H17 | 5.1 | | | OPEN | |
| H18 | 5.1 | | | OPEN | |
| H19 | 5.2 | | | OPEN | |
| H20 | 5.2 | | | OPEN | |
| H21 | 5.2 | | Coverage only, per the owner | OPEN (COVERAGE_ADDED expected) | |
| M1 | 1.2 | `test_m2_fetch.py::test_m1_*` | robots.txt over 500 KiB deferred the origin (`deferred` instead of `blocked_robots`); HTTP 400, 405, 418 and 451 on robots.txt deferred the origin | FIXED | 2 |
| M2 | 3.2a | | | OPEN | |
| M3 | 1.2 | `test_m2_fetch.py::test_m3_guarded_urls_round_trip_to_the_same_canonical_key` | The blank `ok` source did not reproduce. No input was found where `redirect_lookup` hits and the reuse check then misses: a 200,000-case fuzz of absolute URLs, review's 150,000-case fuzz, and a collect probe with `%7E` and `%2F` aliases. Review did find a related key mismatch, logged as R1 below | NOT_REPRODUCED | 2 |
| M4 | 1.3 | | | OPEN | |
| M5 | 1.3 | | | OPEN | |
| M6 | 1.3 | | | OPEN | |
| M7 | 1.3 | | | OPEN | |
| M8 | 1.3 | | | OPEN | |
| M9 | 1.1 | `test_m2_citations.py::test_m9_*` | `„…“` and `„…”` quotes were ignored, leaving a bare anchor only. Nested `“outer “inner” outer”` was cut at the inner quote | FIXED. Unclosed curly and low quotes now fail closed (see the wave-1-task-1 note, fourth review) | 1 |
| M10 | 3.2a | | | OPEN | |
| M11 | 3.1 | | | OPEN | |
| M12 | 2.2 | | | OPEN | |
| M13 | 2.2 | | | OPEN | |
| M14 | 2.2 | | | OPEN | |
| M15 | 4.1 | | | OPEN | |
| M16 | 4.1 | | | OPEN | |
| M17 | 4.1 | | | OPEN | |
| M18 | 4.1 | | | OPEN | |
| M19 | 2.1 | `test_m6_transactions.py::test_m19_*` | A simulated junction was removed by `rmdir()`. A folder swapped for a symlink, or one that gained a file, appeared in both `remove` and `keep`, also through the CLI | FIXED | 4 |
| M20 | 2.1 | `test_m6_transactions.py::test_m20_*` | `setup --dry-run` exited 0 with a backup plan where `setup` exits 5 with `SKILL_CONFLICT`, and listed an `adopt` that setup does not do. The CLI rejected `--dry-run --yes`. `setup --uninstall` listed only skill entries | FIXED | 4 |
| M21 | 2.2 | | | OPEN | |
| M22 | 4.1 | | | OPEN | |
| M23 | 5.1 | | | OPEN | |
| M24 | 5.1 | | | OPEN | |
| M25 | 5.1 | | | OPEN | |
| M26 | 5.1 | | | OPEN | |
| M27 | 5.1 | | | OPEN | |
| M28 | 5.1 / 5.2 | | | OPEN | |
| L1 | 1.2 | `test_m2_fetch.py::test_l1_*` | `https://192.88.99.1/` was requested; `create_guarded_connector()` with no resolver never closed the resolver it created | FIXED | 2 |
| L2 | 1.3 | | | OPEN | |
| L3 | 2.2 | | | OPEN | |
| L4 | 1.3 | | | OPEN | |
| L5 | 1.3 | | | OPEN | |
| L6 | 1.1 | `test_m2_citations.py::test_l6_line_numbers_count_every_line_ending_style` | `verify_report` on a CR-only report put the second claim at line 1, column 24 instead of line 3, column 1. Not reachable through `eatlas check`, which reads with universal newlines, so the regression calls the API directly | FIXED | 1 |
| L7 | 3.2a | | | OPEN | |
| L8 | 4.2 | | | OPEN | |
| L9 | 4.2 | | | OPEN | |
| L10 | 4.1 | | | OPEN | |
| L11 | 4.1 | | | OPEN | |
| L12 | 5.1 | | | OPEN | |
| L13 | 5.1 | | | OPEN | |
| L14 | 5.1 | | | OPEN | |
| L15 | 5.1 | | | OPEN | |
| L16 | 5.1 | | | OPEN | |
| L17 | 5.2 | | | OPEN | |

## Findings raised in review

These came up during independent review. They are outside the audit's 67 IDs and are tracked here so nothing is lost.

| ID | Raised in | Finding | Status |
| --- | --- | --- | --- |
| R1 | PR 2 review | A relative redirect `Location` with an encoded colon, such as `a%3Ab`, gives a guarded URL that re-parses to a different canonical key (`a:b`). `redirect_lookup` then misses an already completed page and fetches it again, which can produce a second source for the same page. No blank source results. | DEFERRED to task 2.3 (crawl wave isolation and resume), which owns `crawl.py` key handling |
