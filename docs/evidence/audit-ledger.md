# Audit remediation ledger

This ledger tracks every finding in the [line-by-line code audit](../audit/evidence-atlas-audit.md) through Waves 1–5 of the remediation plan. Each finding gets a failing regression before its fix. Status is one of `OPEN`, `FIXED`, `NOT_REPRODUCED` (the regression passed before any change, so the finding was skipped), `COVERAGE_ADDED` (tests only), or `DEFERRED` with a reason.

The owner stated that all 67 findings were verified against `main` at `8e81b30`. Per-PR evidence notes record commands, environments and results.

| ID | Task | Regression test | Observed before the fix | Status | PR |
| --- | --- | --- | --- | --- | --- |
| C1 | 1.1 | `test_m2_citations.py::test_c1_unclosed_comment_does_not_mask_the_rest_of_the_report` | Prose variant returned zero checks; quote variant returned `verified` (exit 0) with a fabricated quote below the unclosed `<!--` | FIXED | 1 |
| H1 | 1.2 | `test_m2_fetch.py::test_h1_robots_groups_do_not_bleed_across_unusual_agent_tokens` | `Disallow: /research` for `MJ12bot`, `360Spider`, `Baiduspider/2.0`, `GPTBot/1.0` and `AhrefsBot/7.0` leaked into the `*` and `EvidenceAtlas` groups and blocked the page (10 cases) | FIXED | 2 |
| H2 | 1.2 | `test_m2_fetch.py::test_h2_seeds_only_rejects_a_redirect_to_a_sibling_subdomain`, `test_m2_frontier.py::test_h2_*` | A `seeds-only` seed on `www.` redirected to `cdn.` on the same registrable domain, and the crawler fetched the sibling's robots.txt; `SeedScope.admits` accepted sibling hosts | FIXED | 2 |
| H3 | 1.3 | `test_m1_capture.py::test_h3_*`, `::test_review3_hidden_table_parts_*`, `::test_review4_hidden_links_*` | Hidden text was emitted into blocks. In later review rounds, hidden table parts, hidden links and hidden link text were also emitted | FIXED | wave 1.3 |
| H4 | 1.3 | `test_m1_capture.py::test_h4_*`, `::test_review2_important_*`, `::test_review3_styles_main_flagged_*`, `::test_review4_invalid_later_*` | All listed CSS-hiding forms were missed; `fill-opacity:0` and `margin-left:-100px` were false positives; `<style>` rules were ignored. Review rounds added `!important`, invalid later declarations and main-parity offsets | FIXED | wave 1.3 |
| H5 | 1.3 | `test_m1_capture.py::test_h5_*` | `<blockquote><p>` became a paragraph, and a nested `<li><p>` lost its parent linkage | FIXED | wave 1.3 |
| H6 | 1.3 | `test_m1_decode.py::test_h6_*`, `::test_b1_*` | Undeclared UTF-8 was mojibaked as cp1252, and a meta charset past 1,024 bytes was missed. Review: a declared charset is authoritative | FIXED | wave 1.3 |
| H7 | 1.1 | `test_m2_citations.py::test_h7_*` | `normalize_text` kept `U+00AD`, `U+200B`–`U+200D`, `U+2060` and `U+FEFF`. `injection_text("Ig\u200bnore previous instructions")` was `False`. Soft-hyphen and zero-width quotes gave `quote_mismatch`. Role and tool-call markers and tag-character smuggling were not flagged | FIXED. Bidirectional controls are kept for matching, because stripping them let a reordered quote verify (review finding) | 1 |
| H8 | 1.1 | `test_m2_citations.py::test_h8_*` | Reproduced: backticks paired across two quotes, masking `[S1#B1]` (exit 4). This matches CommonMark, which renders that span as code. The audit's fix (quotes before code spans) let a quote's backtick move a code span over a visible fabricated claim, which then verified. It was reverted in review | DEFERRED (owner decision): the current behavior fails closed and escaped backticks (`\` before the backtick) verify. Guard tests added | 1 |
| H9 | 1.1 | `test_m2_citations.py::test_h9_trivial_punctuation_keeps_quote_anchor_linkage` | `"q". [S1#B1]`, `"q", …`, `"q" (…)`, `"q"; …` and `"q" — …` each reported the quote as `not_found` (exit 4) | FIXED | 1 |
| H10 | 3.1 | `test_m10_paging.py::test_h10_*` | Escaped pages split anchor look-alikes and URLs. Joined, they left live `https:`, `www.evil` and `\[S1#B1\]`, and a raw U+2028 appeared on a page. A cursor inside an anchor was accepted | FIXED: one escape per block, cut into whole-token pieces. The prefix-cost non-monotonicity in the same finding did not reproduce | wave 3.1 |
| H11 | 2.2 | `test_m8_selfheal.py::test_h11_*` | `atomic_write` fsynced only the file. A linked `staging_parent` was refused only indirectly | FIXED: `pack.create` validates `staging_parent`, and POSIX `atomic_write` uses a directory handle and fsyncs the folder | wave 2.2 |
| H12 | 4.1 | | | OPEN | |
| H13 | 2.2 | `test_m8_selfheal.py::test_h13_*`, `::test_sh02_*` | `uninstall` exited 5 with `ENV_STATE_CORRUPT`, and `doctor --fix` changed nothing, so the dead end stayed | FIXED: doctor rebuilds or prunes the manifest, and uninstall keeps unknown keys | wave 2.2 |
| H14 | 5.1 | `test_m7_tools.py::test_install_smoke_*`, `test_m7_versioning.py::*` | `0.1.0` was hardcoded in `install_smoke.py`, `ci.yml` and tests, and a 0.1.1 wheel failed the smoke check | FIXED | wave 5.1 |
| H15 | 5.1 | `test_m5_release_workflow.py::test_the_release_build_uses_hash_locked_build_dependencies`, `::test_checksums_are_verified_*` | The release build had no `--require-hashes`, no `--no-build-isolation` and no `sha256sum -c` | FIXED | wave 5.1 |
| H16 | 5.1 | `test_m7_skill_scan.py::test_backslash_continuation_*`, `::test_powershell_backtick_*`, `::test_launcher_checks_run_on_logical_lines` | Split commands returned exit 0 with no findings | FIXED | wave 5.1 |
| H17 | 5.1 | `test_m7_skill_scan.py::test_pipe_and_substitution_bypasses_*`, `::test_encoded_payload_*`, `::test_every_runner_package_*` | Every listed bypass returned no findings | FIXED | wave 5.1 |
| H18 | 5.1 | `test_m7_skill_scan.py::test_more_two_step_download_*` | Path-prefixed and `.exe` downloaders, interpreter flags, `sudo -u` and `tee` returned no findings | FIXED | wave 5.1 |
| H19 | 5.2 | `test_m9_bench_audit.py::test_h19_pack_tokens_do_not_count_the_benchmark_report` | `assert 306 == 222`: the synthetic `report.md` was counted in pack tokens | FIXED | wave 5.2 |
| H20 | 5.2 | `test_m4_bench_corpus.py::test_every_chrome_string_in_the_html_is_labeled_boilerplate`, `::test_no_chrome_string_is_repeated_on_a_page` | 20 unlabeled sidebar strings on odd docs pages and 24 repeated strings on even pages | FIXED (corpus regenerated) | wave 5.2 |
| H21 | 5.2 | `test_m2_fetch.py::test_h21_*` (44 tests) | None: coverage only. Every `http_body.py` branch and bound passes, and no src bug was found | COVERAGE_ADDED | wave 5.2 |
| M1 | 1.2 | `test_m2_fetch.py::test_m1_*` | robots.txt over 500 KiB deferred the origin (`deferred` instead of `blocked_robots`); HTTP 400, 405, 418 and 451 on robots.txt deferred the origin | FIXED | 2 |
| M2 | 3.2a | `test_m11_fetch_resilience.py::test_m2_*` | A cached 503 was reused 20 s later without a new request, and a cached redirect slept its full Retry-After again | FIXED: 429 and 5xx replies are not cached, and Retry-After is stored as an absolute deadline | wave 3.2a |
| M3 | 1.2 | `test_m2_fetch.py::test_m3_guarded_urls_round_trip_to_the_same_canonical_key` | The blank `ok` source did not reproduce. No input was found where `redirect_lookup` hits and the reuse check then misses: a 200,000-case fuzz of absolute URLs, review's 150,000-case fuzz, and a collect probe with `%7E` and `%2F` aliases. Review did find a related key mismatch, logged as R1 below | NOT_REPRODUCED | 2 |
| M4 | 1.3 | `test_m1_capture.py::test_m4_*` | `<span class="ad">` split the paragraph into two blocks | FIXED | wave 1.3 |
| M5 | 1.3 | `test_m1_capture.py::test_m5_*` | A comment between rows split the row groups, and an oversized rowspan was not clamped | FIXED | wave 1.3 |
| M6 | 1.3 | `test_m1_capture.py::test_m6_*`, `::test_review_non_http_base_*` | `javascript:`, `data:` and `vbscript:` links were kept, `<base href>` was ignored, and a boilerplate `<a>` was not checked | FIXED | wave 1.3 |
| M7 | 1.3 | `test_m1_capture.py::test_m7_*` | An injection phrase split across two `<p>` elements was not flagged | FIXED | wave 1.3 |
| M8 | 1.3 | `test_m1_decode.py::test_m8_*`, `::test_review5_*` | `utf-7` decoded `+IKw-` as `€`, and `punycode` was accepted. Review: the label table now follows WHATWG | FIXED | wave 1.3 |
| M9 | 1.1 | `test_m2_citations.py::test_m9_*` | `„…“` and `„…”` quotes were ignored, leaving a bare anchor only. Nested `“outer “inner” outer”` was cut at the inner quote | FIXED. Unclosed curly and low quotes now fail closed (see the wave-1-task-1 note, fourth review) | 1 |
| M10 | 3.2a | `test_m2_citations.py::test_m10_*` | Only the first mismatched quote got a suggestion. Text beyond 640 characters and windows one word longer or shorter were never compared | FIXED: a per-quote and a per-report work budget counted in characters, a search over whole blocks, and windows of the quote length ±1. Advisory only | wave 3.2a |
| M11 | 3.1 | `test_m10_paging.py::test_m11_*` | U+2028 and U+2029 were kept, which split block lines. Out-of-order table cells gave no preview | FIXED | wave 3.1 |
| M12 | 2.2 | `test_m8_selfheal.py::test_m12_*`, `::test_review_cap_*` | `load` had no size cap, raw bytes were always named `S1.bin`, `S7.md` survived a rebuild, and `MANIFEST.json` was written first | FIXED: a derived cap, files named by source id, stale-file pruning, and `MANIFEST.json` written last | wave 2.2 |
| M13 | 2.2 | `test_m8_selfheal.py::test_m13_*` | Invalid headings, table cells, `reached_from` values and timestamps raised nothing, and the schema accepted them | FIXED: the model and schema enforce them, and every existing pack still loads | wave 2.2 |
| M14 | 2.2 | `test_m8_selfheal.py::test_m14_*`, `::test_review_root_owned_links_*` | A link owned by an administrator above home was refused | FIXED: links at or above home, or directly under `/`, are followed when root owns them. Links inside runs and state are always refused | wave 2.2 |
| M15 | 4.1 | | | OPEN | |
| M16 | 4.1 | | | OPEN | |
| M17 | 4.1 | | | OPEN | |
| M18 | 4.1 | | | OPEN | |
| M19 | 2.1 | `test_m6_transactions.py::test_m19_*` | A simulated junction was removed by `rmdir()`. A folder swapped for a symlink, or one that gained a file, appeared in both `remove` and `keep`, also through the CLI | FIXED | 4 |
| M20 | 2.1 | `test_m6_transactions.py::test_m20_*` | `setup --dry-run` exited 0 with a backup plan where `setup` exits 5 with `SKILL_CONFLICT`, and listed an `adopt` that setup does not do. The CLI rejected `--dry-run --yes`. `setup --uninstall` listed only skill entries | FIXED | 4 |
| M21 | 2.2 | `test_m8_selfheal.py::test_m21_*` | A future `MANIFEST.json` schema version was quarantined, and a linked run entry was silently skipped | FIXED: `SCHEMA_VERSION_MISMATCH` and `UNSAFE_PATH` are reported | wave 2.2 |
| M22 | 4.1 | | | OPEN | |
| M23 | 5.1 | `test_distribution_metadata.py::test_runtime_dependencies_are_next_breaking_ranges_not_pins` | All direct runtime dependencies were pinned with `==`. Now `>=locked,<next major` (next minor for 0.x), with hashes unchanged in `uv.lock` and `requirements-release.txt`. None were transitive-only | FIXED | wave 5.1 |
| M24 | 5.1 | `test_m7_skill_scan.py::test_a_launcher_file_scanned_directly_*`, `::test_frontmatter_description_rejects_decimal_and_hex_entities` | A direct script scan skipped the launcher check, and `&#60;`/`&#62;` were missed | FIXED | wave 5.1 |
| M25 | 5.1 | `test_m7_tools.py::test_a_dot_member_*`, `::test_duplicate_wheel_members_*`, `::test_checksums_are_written_only_*` | A `.` tar member raised `IndexError`, duplicate ZIP entries were not reported, and `SHA256SUMS` was written on FAIL | FIXED | wave 5.1 |
| M26 | 5.1 | `test_m7_tools.py::test_a_failed_bin_dir_*`, `::test_a_bin_dir_reported_through_a_symlinked_alias_*`, `::test_marker_*`, `::test_non_utf8_*` | `/private/var` raised `ValueError` and `--out` was missing. PEP 508 markers were ignored, and non-UTF-8 files raised `UnicodeDecodeError` | FIXED | wave 5.1 |
| M27 | 5.1 | `test_m5_release_workflow.py::test_the_release_gates_lint_format_and_scan_the_installed_bundle` | Release had no ruff gate and no installed-bundle scan | FIXED. The multi-OS matrix still relies on `ci.yml` passing for the tagged commit | wave 5.1 |
| M28 | 5.1 / 5.2 | `test_m7_versioning.py::*`, `test_m9_bench_audit.py::test_m28_*`, `test_m2_citations.py::test_seeded_*`, `test_m5_release.py::test_changelog_pins_*` | Version strings were hardcoded, `print_research` raised `TypeError` on `None`, `sock_connect` was patched twice, the PTY read never timed out and left paths unredacted, failed install steps were hidden, scoring broke on edge cases, misclassified seeded errors were dropped, and pins were scanned across the whole CHANGELOG | FIXED (waves 5.1 and 5.2) | waves 5.1, 5.2 |
| L1 | 1.2 | `test_m2_fetch.py::test_l1_*` | `https://192.88.99.1/` was requested; `create_guarded_connector()` with no resolver never closed the resolver it created | FIXED | 2 |
| L2 | 1.3 | `test_m2_fetch.py::test_l2_*`, `::test_review_raw_deflate_*` | Raw deflate raised `zlib.error`, and `x-gzip`/`x-deflate` gave `unsupported_type` | FIXED | wave 1.3 |
| L3 | 2.2 | `test_m8_selfheal.py::test_l3_*`, `test_m2_resume.py::test_l3_*` | A foreign empty folder at the stage path was replaced, and a stage was cleaned after unlock | FIXED: wave 2.2 claims the stage with an exclusive `mkdir`, and wave 2.3 retires the stage under its lock and removes abandoned stages | wave 2.2 |
| L4 | 1.3 | `test_m1_capture.py::test_l4_*` | When the root collapsed to `body`, no fallback diagnostic was emitted and links were marked outside main | FIXED | wave 1.3 |
| L5 | 1.3 | `test_m1_capture.py::test_l5_*` | Relative links stayed unresolved when `final_url` was None | FIXED | wave 1.3 |
| L6 | 1.1 | `test_m2_citations.py::test_l6_line_numbers_count_every_line_ending_style` | `verify_report` on a CR-only report put the second claim at line 1, column 24 instead of line 3, column 1. Not reachable through `eatlas check`, which reads with universal newlines, so the regression calls the API directly | FIXED | 1 |
| L7 | 3.2a | `test_m11_docx.py::test_l7_*` | DOCX wrote only the outcome, with one run per block | FIXED: requested and final URLs, fetch time, an injection warning and inline marks, as inert formatting with no hyperlinks | wave 3.2a |
| L8 | 4.2 | | | OPEN | |
| L9 | 4.2 | | | OPEN | |
| L10 | 4.1 | | | OPEN | |
| L11 | 4.1 | | | OPEN | |
| L12 | 5.1 | `test_m7_skill_scan.py::test_eval_in_markdown_prose_*` and review-round `eval` tests | `eval` in plain prose was reported. Five review rounds made sure shell-style `eval` stays caught in any Markdown layout | FIXED | wave 5.1 |
| L13 | 5.1 | `test_m7_tools.py::test_export_timeouts_and_os_errors_exit_two` | `TimeoutExpired` and `PermissionError` propagated | FIXED | wave 5.1 |
| L14 | 5.1 | `test_m7_tools.py::test_rerunning_*`, `::test_an_unwritable_out_path_*`, `::test_a_failing_capture_reports_its_stderr` | A second `--packs` run exited 2, `--out` raised `IsADirectoryError`, and stderr was empty | FIXED | wave 5.1 |
| L15 | 5.1 | `test_m7_tools.py::test_colliding_lane_names_*`, `::test_malformed_inner_manifest_*` | Lanes were silently merged, and malformed entries raised `AttributeError` | FIXED | wave 5.1 |
| L16 | 5.1 | `test_m7_tools.py::test_probe_fails_when_uv_tool_dir_fails`, `::test_probe_scrubs_*`, `::test_probe_env_clears_*` | Empty `uv tool dir` output became `.`, and `VIRTUAL_ENV` and `UV_PYTHON` leaked | FIXED | wave 5.1 |
| L17 | 5.2 | `test_m9_bench_audit.py::test_l17_*` | `JSONDecodeError` from an unchecked `eatlas check`, a wrong token label, misplaced README markers that were accepted, host `APPDATA` leaking through, and a vacuous README assertion | FIXED | wave 5.2 |

## Findings raised in review

These came up during independent review. They are outside the audit's 67 IDs and are tracked here so nothing is lost.

| ID | Raised in | Finding | Status |
| --- | --- | --- | --- |
| R1 | PR 2 review | A relative redirect `Location` with an encoded colon, such as `a%3Ab`, gives a guarded URL that re-parses to a different canonical key (`a:b`). `redirect_lookup` then misses an already completed page and fetches it again, which can produce a second source for the same page. No blank source results. | FIXED in wave 2.3: `Crawl.key()` canonicalizes keys the same way everywhere (`test_m2_resume.py::test_r1_*`). Still open: an in-flight race keyed in `fetch.py` can still send two requests, although the results merge into one source |
