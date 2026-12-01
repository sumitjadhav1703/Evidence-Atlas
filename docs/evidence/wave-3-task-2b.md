# Wave 3 · Task 3.2b · Pure performance refactors

Branch `fix/wave3-task2b-perf`, from `main` at `04fb943`. Scope: performance items P0 3–6, P1-1 to P1-8 and the P2 list in section 7 of the [audit](../audit/evidence-atlas-audit.md). P0 1 and 2 (paging) landed in task 3.1. Every change here must keep every output byte for byte. `render.py`, `paging.py`, `cli.py`, `errors.py` and `schemas/` were not touched, so task 4.1 can edit them at the same time.

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5. Timings are from this one machine under normal desktop load. Treat them as before/after ratios, not as absolute numbers.

## Baseline

On `04fb943`: offline suite 1462 passed and 14 skipped, loopback suite 5 passed.

## How behavior was pinned

- **Reference copies.** `tests/test_m12_perf.py` holds verbatim copies of each replaced function from `04fb943` (`_reference_*`). Each test compares the new code with its copy on seeded random inputs plus every HTML and text fixture in `tests/fixtures/m1` and `bench/corpus` (59 HTML and 5 text files). The inputs cover all of Unicode for the whitespace rules, 5,000 random strings for normalization and injection, 4,000 text-buffer part lists, 600 random DOM trees, 400 robots files × 60 paths, 5,000 frontier links, 20,000 table grids and 21,938 decode cases.
- **Whole-pipeline checks.** Capture of every fixture, with and without `--high-recall`, is compared with a run that has the reference helpers patched in. `verify_report` runs over 120 seeded reports (60% mutated quotes, wrong and missing anchors) at fuzzy thresholds `None`, 0.5, 0.75 and 0.9 against a 40-source corpus pack, and is compared with a run that uses the old block map, normalization and `suggest`. These reports produce more than 50 approximate suggestions. DOCX bytes for every corpus source and 30 random tables are compared with the old save-then-rezip path.
- **Complexity guards** count the work that each refactor removed:
  - a verified report normalizes only the blocks it cites;
  - `SequenceMatcher.set_seq2` runs once per `ratio()`, not once per window;
  - robots tests fewer than 50 of 2,000 rules for a path;
  - a readability probe with a missing interior word does no substring search;
  - the DOCX archive is written once.
- **Resume compatibility.** A stage interrupted with indented observation files, written exactly as `main` wrote them, resumes without refetching and publishes the same files as a stage with compact files. `run.json` is compared with its random `collection_id` removed.
- **Differential harness (local, not committed).** A script dumped 7,267 outputs: captures, decodes, check and find results, robots decisions, frontier scores, canonical URLs, DOCX hashes and grid sizes. It ran under `PYTHONPATH` set to a `git archive origin/main` copy and under this branch. The two JSON dumps were byte-identical after every group.
- **Determinism.** `tools/determinism_manifest.py` was run on this branch and on the `origin/main` copy, through `python -m evidence_atlas` with `PYTHONPATH` pointing at each tree. The two manifests are byte-identical (SHA-256 prefix `2fff1eb0f1c22cad`) after every commit.

Each reference test was checked to fail on a deliberate one-line fault. These faults were injected and reverted: dropping the pending space after a whitespace-only part, reversing the readability root insertion order, using `<=` in the quick-ratio pre-check, and not advancing the joined-text cursor.

## Items

| Item | Status | Evidence (median, before → after) |
| --- | --- | --- |
| P0-1, P0-2 paging | ALREADY_DONE | Task 3.1 (PR #22). |
| P0-3 fuzzy `SequenceMatcher` | DONE, adapted | The audit's `set_seq1` swap is not behavior-preserving, because `ratio()` is not symmetric in its arguments. Instead, `real_quick_ratio()` and `quick_ratio()` are computed from lengths and a `Counter` with the same float expressions, and `set_seq2` runs only for windows that reach `ratio()`. The character work budget from 3.2a is charged exactly as before. 30 failing quotes with `--fuzzy 0.8` over 23,912 blocks: 223 → 78 ms. The token inverted index for fuzzy candidates was not added, because candidates are capped at 64 blocks per quote. |
| P0-4 ancestor walks in `html_capture` | ALREADY_DONE (links), DONE (blocks) | Link ancestry has used the memoized `_any_up` since Wave 1.3 (`8c7727e`). The per-block `_in_roots` walk now uses the same memo. A 3,000-paragraph page nested 200 `<div>`s deep: 469 → 293 ms. |
| P0-5 blocking writes on the event loop | PARTLY DONE | Observation files (private staging) use `model_dump_json()`. For a 500 KB page: serialization 4.7 → 1.5 ms, file 1,426,246 → 1,115,238 bytes, which cuts both event-loop blocking and disk use. `asyncio.to_thread` was DROPPED, as explained below. |
| P0-6 `_trafilatura_roots` substring scans | DONE | `_selected_drafts` rejects a probe with an interior word missing from the extract's word set, and searches from the last match before wrapping around. `_content_weights` pushes text sums up the tree once per touched element instead of walking every ancestor of every match, and keeps the old key order and tie-breaking. A 500 KB page without `<main>`: 488 → 295 ms of capture (most of the remainder is in trafilatura). |
| P1-1 `pack.create` rendering and fsync | NOT_APPLICABLE / DROPPED | Rendering twice and `_estimate` live in `render.py`, which belongs to 4.1. Composing `evidence.md` in `pack.py` would copy `evidence_markdown`'s format while 4.1 changes it. For 40 sources, `evidence_markdown` takes 36 of 100 ms, so this is the largest remaining create cost. Recommended after 4.1: let `evidence_markdown` accept the rendered sources. The per-file `atomic_write` calls (46 calls, 17 ms on APFS) keep the containment checks and file fsync that the H11 review asked for. `replace_path` does not fsync the parent folder, so dropping file fsyncs would allow empty published files after a crash. |
| P1-2 eager block normalization, linear `_matches` | DONE | `_Blocks` normalizes on first use, so a verified report reads only the blocks it cites. The first search tests block by block, which keeps `find_anchors` a single pass. Later searches use one newline-joined text, which neither normalized text nor phrase can contain, with `str.find` and `bisect`. 50 verified quotes: 74 → 3.7 ms. 30 failing quotes: 164 → 58 ms. `find_anchors`: 75 → 24 ms (most of that gain comes from P1-7). |
| P1-3 hidden and boilerplate checks | ALREADY_DONE / DROPPED | `skip()` already evaluates `_is_boilerplate` once per node, and `_hidden` is memoized per element. Replacing `text_content()` with `itertext()` in `hide()` could change which comments count as text, and hidden subtrees are rare. Dropped. |
| P1-4 robots rule scan | DONE | Rules are indexed by literal prefix and only the distinct prefix lengths of a path are probed. Candidates are tested in priority order, so the first match and the allow tie-break are unchanged. Rule validation uses one compiled regex instead of a per-character loop. The `_normalize` closure is hoisted, and `_PERCENT.sub` is skipped when `quote()` left no `%`. 20,000 literal rules (589 KB): parse 68 → 38 ms, `allows()` 559 → 1.2 µs. 12,193 mixed wildcard rules: parse 59 → 33 ms, `allows()` 441 → 116 µs. |
| P1-5 title tokenized per link | DONE | `_title_words` is an LRU cache of 64 titles. With no topic terms, the function returns `0.0` at once, the value the old loop produced. `relevance()` 5.1 → 3.6 µs; with no terms 4.7 → 0.06 µs. The public signature is unchanged. |
| P1-6 DOCX compress, inflate and recompress | DONE | `_stable_zip` runs python-docx's own `PackageWriter` steps with a writer that stamps each member the way the old rewrite did. If those private steps are missing in a future python-docx, it falls back to the old two-pass `_rezip`. Output bytes are identical (tested). 1,200-block export: 60.1 → 54.4 ms. |
| P1-7 repeated normalization, NFKC on ASCII | DONE | `normalize_text` returns `" ".join(text.split())` for ASCII. NFKC, the invisible-character filter and the punctuation map leave ASCII unchanged, and `\s`, `str.isspace` and `str.split` agree on every code point (tested over all of Unicode). `injection_text` skips the case-insensitive regex for ASCII text that contains none of the literals that every alternative starts with. A test parses the pattern to keep that list sound. Per 150-character block: normalize 2.75 → 0.68 µs, injection scan 9.4 → 1.05 µs. |
| P1-8 `model_dump_json` | PARTLY DONE | Applied to private observation files only (see P0-5). `evidence.json` and `MANIFEST.json` keep `json_bytes(model_dump())`. Pydantic's indented output is not byte-equal to `json.dumps` on a 40-source pack (an int `0` left in the float field `relevance_score` prints as `0.0`, and float formatting rules differ in general), and `evidence.json` takes 7.9 ms against 100 ms for `create`. The stage `run.json` is under 1 ms and stays as it was. |
| P2 check report scans (fuse 7 scans) | DROPPED | A 209 KB report with 3,000 claims: 82 ms, of which markdown-it takes 49 ms and `_Quotes` 34 ms. The regex scans take under 10 ms. Fusing them would touch the C1/H8 masking logic for a few milliseconds. |
| P2 `_grid_size` | DONE | Each column keeps the last row it covers. Cells arrive in increasing (row, col) order, so an overlap exists exactly when that row is at or after the new cell's first row. A 256×8 grid with rowspans: 616 → 459 µs. |
| P2 fetch: lock-free robots, charset regex, header copy | DROPPED | `_content_type` costs 2.8 µs and an uncontended `asyncio.Lock` 0.34 µs, for at most about 45 responses per run. A regex would also have to copy `email.message`'s RFC 2231 and quoting rules. A lock-free fast path changes waiter order with no measurable gain. |
| P2 decode single strict pass | DONE, adapted | The surrogate scan is skipped for UTF-8 (strict UTF-8 refuses encoded surrogates) and for ASCII results (`str.isascii` is O(1)). The CR fold is skipped when no `\r` is present. The lossy second decode runs only for invalid input, as before. 500 KB ASCII page: 4.65 → 0.04 ms. UTF-8: 4.08 → 0.07 ms. CRLF: 4.45 → 1.07 ms. cp1252 fallback: 4.18 → 3.63 ms. |
| P2 frontier URL round-trip, `PurePosixPath` | DONE (suffix) / DROPPED (round-trip) | `PurePosixPath` is built only for paths that contain `.`: `unsuitable_page` 1.54 → 0.33 µs. Skipping the `canonical()` re-parse saves at most 0.4 µs per link. Proving yarl's re-parse is the identity for every input (dot segments, IPv6, userinfo) was not worth that. |
| P2 crawl `missing.remove`, re-sorting the frontier | DROPPED | A wave has at most 40 URLs and the frontier at most 225 candidates (`Checkpoint` limits), so both are microseconds. |
| Not in the audit: `TextBuffer.take` | DONE | Profiling showed this per-token regex loop was the largest capture cost. Each part is now split once with `str.split`, which uses the same whitespace definition as the old `\s+|\S+` tokenizer, and mark ranges and pending spaces follow the old rules. |

**Why `asyncio.to_thread` was dropped.** A write running in a worker thread outlives a cancelled task. `collect()` releases the stage lock before `asyncio.run` waits for the executor, so a late observation write could land after another process took the lock. The resume tests also replace `crawl.atomic_write` with hooks that set `asyncio.Event`s, and those are not thread-safe. Compact serialization removed most of the blocking time without either risk: for a 500 KB page, serialization plus `atomic_write` went from 6.3 ms (4.7 + 1.6) to 2.8 ms (1.4 + 1.4).

## End-to-end numbers

`uv run --locked python bench/run.py perf`, written to `$TMPDIR`, not to `bench/results/`. Both runs on the same machine, back to back:

| Measurement | `main` (`04fb943`) | This branch |
| --- | --- | --- |
| Startup (`eatlas --version`, median) | 60.7 ms | 60.4 ms |
| 500 KB capture and pack, in process | 0.181 s | 0.095 s |
| 500 KB capture through the CLI (wall) | 0.357 s | 0.264 s |
| 20-URL collection on 5 loopback origins | 1.327 s | 1.265 s (within noise; bound by the 150 ms origin delay) |
| Peak RSS, collection | 66.8 MiB | 65.0 MiB |

The very first baseline run (cold caches) gave 0.191 s, 0.371 s and 1.822 s.

## Gates

Run from the worktree root on the final commit:

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 148 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1485 passed, 14 skipped (baseline 1462, plus 22 in `tests/test_m12_perf.py` and the link check for this note) |
| `uv run --locked pytest -q -W error -p no:cacheprovider tests/test_m2_collect.py` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | 16 files, 0 findings, PASS |
| `tools/determinism_manifest.py`, this branch against an `origin/main` archive | byte-identical |
| `uv build --out-dir "$TMPDIR/dist32b" && python3 tools/check_artifacts.py "$TMPDIR/dist32b"` | PASS |
| `git diff --check` | clean |

## Not tested and open points

- Only one OS and one Python version (macOS, 3.13) were run locally. The reference tests are portable, but other lanes are covered only by CI. Windows takes the non-`dir_fd` path in `atomic_write`, which this task did not change.
- `_stable_zip` calls python-docx's private `PackageWriter` steps (python-docx ≥1.2,<2 is allowed). A test compares it with the two-pass path on every run, and missing steps fall back to that path.
- A finding that predates this task and is unchanged here: a resumed collection writes `"relevance_score": 0.0` for seed sources where a fresh run writes `0`. `Candidate.score` defaults to the int `0`, `model_copy` does not validate it, and the strict float field reads it back as `0.0`. On this branch a resume publishes the same bytes from either observation format (tested). Fixing it would change published bytes, so it is left for a behavior task.
- `docs/evidence/README.md` needs a row for this note. That file is outside this task's ownership.
