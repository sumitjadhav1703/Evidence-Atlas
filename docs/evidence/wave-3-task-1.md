# Wave 3 · Task 3.1 · Paging cache, linear page fitting and boundary-safe escaping

Branch `fix/wave3-task1-paging`, from `main` at `d27efa0`. Findings H10 and M11, and audit section 7 P0 performance items 1 (pack reload on every page) and 2 (binary search per block), from the [audit](../audit/evidence-atlas-audit.md).

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5.

## Baseline

On `d27efa0`, the offline suite gave 1357 passed and 14 skipped. The loopback suite gave 5 passed.

## Regressions first

The new tests are in `tests/test_m10_paging.py` (36 cases). On unmodified `src/`, 22 failed and 14 passed. The characterization tests compare `read_page` with `_legacy_read_page`, a copy of the paging algorithm from `d27efa0` kept in the test file.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| H10 | `test_h10_fixture_packs_page_defanged_at_every_budget` | On a fixture pack, the escaped pages of `S1#B1` did not join to one escape of the block (`AssertionError: ('S1', 'B1')`). |
| H10 | `test_h10_token_split_across_pages_stays_defanged[…]` (9 of 10 cases) | For `https://evil.example/path`, `HTTP://evil.example`, `www.evil.example`, `WWW.evil.example`, `user@evil.example`, `[S1#B1]`, `[s12#b345]` and `\[S1#B1]`, a budget that ended a page inside the token left it live after joining, for example `https://` instead of `https&#58;//`, `www.evil` instead of `www&#46;evil`, and `\[S1#B1\]` instead of `\[S1#B1]`. For `a\u2028b`, a page held a raw U+2028. |
| H10 | `test_h10_random_blocks_and_budgets_are_defanged_and_reassemble` | A page of `S2#B1` held a raw U+2028. |
| H10 | `test_h10_cursor_inside_an_anchor_lookalike_is_rejected_when_escaped` | An escaped cursor pointing inside `[S12#B34]` was accepted (`DID NOT RAISE`). |
| H10 | `test_h10_show_json_round_trip_reassembles_one_escape` | `show --json --max-tokens 90` pages joined to `Go to https:…` instead of `Go to https&#58;…`. |
| H10 | `test_h10_human_read_lines_are_defanged` | Human-mode `read --max-tokens 95` lines did not join to one escape of the block. |
| M11 | `test_m11_line_and_paragraph_separators_are_escaped` | `escape_markdown("one\u2028two\u2029three")` kept both separators. |
| M11 | `test_m11_source_markdown_keeps_each_block_on_one_line` | The block line in `sources/S1.md` was split at U+2028; the last line was `third`. |
| M11 | `test_m11_simple_table_preview_orders_rows_and_cells_by_span` | Cells stored out of document order produced no preview (`{}`), because the first row in insertion order was not the header row. |
| P0 1 | `test_p0_unchanged_pack_is_validated_once_across_pages` | Paging one unchanged pack validated `evidence.json` 21 times, once per page. |
| P0 1 | `test_p0_racy_entry_is_rehashed_even_when_stat_cannot_see_a_change` | `paging` had no `_stat_key` (no cache). |
| P0 1 | `test_p0_settled_entry_is_served_without_reading_the_file` | `paging` had no `_now_ns` (no cache). |
| P0 1 | `test_p0_cache_is_bounded` | `paging` had no `_CACHE`. |
| P0 2 | `test_p0_blocks_that_fit_cost_one_serialization_each` | A page of 40 short blocks called `json_bytes` 200 times; the bound is 42. |

These cases passed before the fix and stay as guards:

- `test_characterization_raw_pages_match_main_on_fixture_packs` and `test_characterization_escaped_pages_match_main_unless_main_split_a_token`.
- `test_h10_token_split_across_pages_stays_defanged[<img src=x>]`: `<` and `>` are single-character escapes, so main never split them.
- `test_h10_escaped_prefix_cost_is_monotone`: the escaped JSON cost of a growing prefix never shrank, so the audit's claim that the binary search was ill-defined did not reproduce. The defanging bypass did.
- `test_m11_table_preview_in_document_order_is_unchanged`.
- `test_p0_cache_invalidated_when_size_changes`, `…_when_mtime_changes`, `test_p0_same_size_and_mtime_rewrite_is_not_served_stale`, `test_p0_a_cached_pack_whose_evidence_becomes_a_link_is_refused`, `test_p0_missing_evidence_after_caching_is_an_error` and `test_p0_invalid_evidence_is_never_cached`: main had no cache, so it could not serve stale data. They guard the new cache.
- `test_p0_split_block_page_is_as_full_as_the_budget_allows`, `test_cursor_format_is_unchanged` and `test_selected_source_and_block_errors_are_unchanged`.

No test was changed after the regressions were written.

## Change

- `render.py`
  - M11: U+2028 and U+2029 join the numeric-entity class of `_MARKDOWN`, so they become `&#8232;` and `&#8233;` and a block stays on one line.
  - M11: `_simple_tables` orders rows by `spans.row` and cells by `spans.col`. The preview stays keyed to the last cell in document order, where `source_markdown` inserts it.
  - H10: the replacement function moved to module level (`_replace`). New `escape_pieces(text, start)` yields `(source end, escaped piece)` pairs for one escape of the whole text: each piece is one character or one whole escapable token, escaped with its full context (lookbehinds see text before `start`). New `escape_boundary(text, offset)` is false only inside an anchor look-alike, the only escapable token longer than one character. `escape_markdown` output is unchanged except for M11.
- `paging.py`
  - P0 1: `_load` replaces `pack.load`. It runs `storage.directory_path` and `storage._inspect` on every call, so links, non-regular files, hard links and a missing `evidence.json` fail as before. Validated packs are kept in `_CACHE`, an LRU of at most 8 packs and 128 MiB of file bytes, keyed by the resolved path. A hit needs the same `_stat_key` (device, inode, size, `st_mtime_ns`, and `st_ctime_ns` on POSIX). An entry read less than 2 seconds (`_RACY_NS`) after the file's last modification or status change is racy: each hit reads the file again with `_read_capped` and reuses the parse only when the SHA-256 matches, the rule Git applies to racily clean index entries. A failed validation is never cached, and bytes are cached only when the stat key after the read equals the key before it. Cache access holds a lock.
  - P0 2: each block costs one `json_bytes` call when its rest fits. A rest with more characters than the bytes left skips the full serialization. The split block is filled in one pass over characters (raw) or escape pieces (escaped), priced with `_json_size`, a per-character table of compact JSON byte costs. The selected page is the longest prefix that fits, as before.
  - H10: escaped entries are cut only between `escape_pieces`, and an escaped cursor that fails `escape_boundary` is rejected with the existing invalid-cursor message. The cursor format, the offsets (source characters) and all error messages are unchanged.
- Handbook: `docs/data-flow.md` section 3 (load and cache, budget, escaping, cursor rule, tests; the task 3.1 bullet removed from "Planned"), `docs/cli-and-mcp.md` `read` and `show`, and the escaping bullets of `docs/security-model.md`.

## Characterization

Both tests walk every fixture in `tests/fixtures/m1` plus 12 bench pages, with every selector (whole pack, each source, the first three blocks of each source) and 12 budgets from 61 to 4,000: 1,656 walks per mode.

- Raw (`read --json`): all 1,656 walks are byte-identical to main, including errors.
- Escaped: 1,646 walks are byte-identical to main. In the other 10, main had split an escapable token across a page (`_legacy_is_consistent` is false), and `test_h10_fixture_packs_page_defanged_at_every_budget` checks that the new pages are defanged and join to one escape of each block.

Intended output differences:

- Escaped pages (`show`, human-mode `read`) end before a token that main would have split, so such a page is shorter and later pages and cursors move. Example: the 40-source benchmark below has 1,211 escaped pages instead of 1,210.
- An escaped cursor pointing inside an anchor look-alike is refused. `eatlas` never issued one before or after; only a hand-made or main-issued cursor that split a token is affected.
- U+2028 and U+2029 render as `&#8232;` and `&#8233;` in `show`, human `read`, `sources/*.md`, `evidence.md` and `INDEX.md`.
- A simple table whose cells are stored out of order now gets a preview.

`tools/determinism_manifest.py` output is byte-identical to a `git archive origin/main` copy (24 cases): no determinism case contains U+2028, U+2029 or an out-of-order table.

## Latency

Script: a synthetic offline pack of 40 sources × 60 paragraph blocks (10–400 words each, with URLs, `www.`, emails, anchor look-alikes, `<b>`, `&` and CJK), `evidence.json` 4,147,507 bytes, written and left for 3 seconds so the cache entry is settled. Each walk pages the whole selection at the default 4,000 budget by calling `paging.read_page` in one process. No network.

| Walk | Pages | main `d27efa0` total | main median/page | branch total | branch median/page |
| --- | ---: | ---: | ---: | ---: | ---: |
| All sources, raw | 979 | 11,638 ms | 11.73 ms | 415 ms | 0.38 ms |
| All sources, escaped | 1,210 / 1,211 | 16,257 ms | 13.22 ms | 929 ms | 0.70 ms |
| `S20`, escaped | 28 | 367 ms | 12.96 ms | 18 ms | 0.57 ms |
| All sources, escaped, cache cleared before each page | 1,210 / 1,211 | 16,382 ms | 13.33 ms | 14,275 ms | 11.62 ms |

The last row is what one `eatlas read` or `eatlas show` process per page sees: the cache lives in the process, so the CLI gains only from linear fitting (about 13 %). Validation of the 4 MB file dominates that cost. Long-lived callers, such as the planned MCP server, gain from the cache. A parsed pack held about 8.6 MB for a 4.0 MB file (`tracemalloc`), which sets the 128 MiB byte bound at roughly 280 MB of memory.

## Gates

Run from the worktree root on the final commit:

| Gate | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (143 files, including this note) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1394 passed, 14 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | pass (36 pins) |
| `python3 tools/skill_scan.py --format text` | pass, 16 files, 0 findings |
| `uv run --locked python tools/determinism_manifest.py` vs `git archive origin/main` | byte-identical, 24 cases |
| `uv build` and `python3 tools/check_artifacts.py` | pass |
| `git diff --check` | pass |

The 14 skips are the same platform skips as on main. `tests/test_m10_paging.py` adds 36 passing cases, and `test_docs_links.py` adds one case for this note (1357 + 36 + 1 = 1394).

## Untested

- Windows and Linux: not run here. On Windows `st_ctime` is the creation time, so the stat key omits it and a same-size, same-mtime rewrite outside the racy window would be served from the cache. NTFS keeps 100 ns modification times, so this needs a deliberate `utime` reset.
- File systems with timestamps coarser than 2 seconds, or a file server whose clock runs more than 2 seconds behind the client, can let a rewrite keep a settled stat key. Not exercised.
- Concurrent `read_page` calls from several threads: the cache operations hold a lock, but no test runs threads.
- A pack larger than the 128 MiB byte bound is never cached; only the entry-count bound has a test.
- The CLI is one process per page, so no CLI test shows the cache; the cache tests call `paging.read_page` directly.
- `docs/development.md` does not list `tests/test_m10_paging.py` yet (outside this task's file ownership).

## Review

The read-only `semantic_reviewer` returned **APPROVE** with no blocking findings. Its probes:
- 20,000 random texts, checked at every offset;
- 2,700 `read_page` walks in both modes, with budgets from 1 to 4,000;
- stale-cache probes: in-place rewrites, rename-over, hard links and symlinks, and several spellings of the same path;
- 16 reader threads with 1 writer.

None found a live token, a page over budget, a loop, or a stale cache paired with a new cursor. Raw mode matched `main` on every walk.

Notes applied:
- **Windows rehash.** On Windows, `st_ctime` is the creation time, so a same-size rewrite that restored the modification time was served from the cache. Without a change time, every cache hit now re-hashes the bytes and reuses only the parse. `test_review_without_ctime_every_hit_is_rehashed` patches `os.name` to `nt`; it failed before the change and passes now.
- **Small escaped budgets.** An anchor look-alike is never split, so an escaped page must have room for the whole escaped anchor. On main, a budget of 77–99 split the anchor and emitted a bare `\[`. Now it fails cleanly with `Token budget is too small for one evidence entry`, and a larger `--max-tokens` continues from the same cursor. This is intended, and `test_review_escaped_budget_too_small_for_an_anchor_is_a_clean_error` pins it. In the reviewer's random walks, 133 of 2,700 escaped walks hit this error.
- **Handbook wording.** `docs/cli-and-mcp.md` no longer says a page never ends inside a URL or email. The text is defanged before it is cut, so a page can end inside one but never shows it live.

Still open: no test covers threaded access or the 128 MiB byte bound.
