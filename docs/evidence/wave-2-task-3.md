# Wave 2 · Task 2.3 · Crawl wave isolation, self-healing resume, redirect keys

Branch `fix/wave2-task3-crawl-resume`, from `main` at `ffc3c7e`. Findings F-01 (audit section 8.A item 1), SH-03 (section 8.B item 9) and review follow-up R1 from [todo.md](../todo.md). Audit: [evidence-atlas-audit.md](../audit/evidence-atlas-audit.md).

Environment: macOS arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5.

## Baseline

On `ffc3c7e` the offline suite gave 1128 passed and 12 skipped on this machine, and the loopback suite gave 5 passed.

## Regressions first

The new tests are in `tests/test_m2_resume.py`. They ran against the unmodified `crawl.py` before the change. 12 of the 20 cases failed. The 8 that passed are kept as guards.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| F-01 | `test_f01_unexpected_error_for_one_url_is_isolated` | A `RuntimeError` from capturing URL 2 of a 4-URL wave aborted the whole collect. |
| F-01 | `test_f01_policy_error_is_isolated_but_never_recorded_as_ok` | A `PolicyBlocked` from capture aborted the collect. |
| F-01 guard | `test_f01_fatal_errors_still_abort_the_wave[cancelled, memory, enospc]` | Passed before and after: these errors abort. |
| SH-03 | `test_sh03_checkpoint_keeps_a_backup_generation` | `stage/run.json.bak` did not exist. |
| SH-03 | `test_sh03_corrupt_run_json_falls_back_to_backup_without_refetching[empty, truncated]` | `--resume` raised `ValidationError` for `Checkpoint` (invalid JSON). |
| SH-03 | `test_sh03_reading_a_corrupt_checkpoint_repairs_it_from_backup` | `_read_checkpoint()` had no backup path (`TypeError` on `backup=`). |
| SH-03 | `test_sh03_corrupt_observation_is_refetched_and_valid_ones_are_not[empty, truncated]` | `--resume` raised `ValidationError` for `Observation`. |
| SH-03 | `test_sh03_missing_finished_observation_truncates_and_refetches_the_tail` | `ValueError: Collection staging is missing a completed observation`. |
| SH-03 | `test_sh03_refetched_page_with_new_links_replaces_stale_later_observations` | `ValidationError` for `Observation` on the damaged record. |
| SH-03 | `test_sh03_orphan_stage_of_a_published_run_is_cleaned_despite_corruption` | The leftover stage of a published run stayed, because its corrupt `run.json` could not be read. |
| SH-03 guards | `test_sh03_symlinked_checkpoint_is_refused_not_repaired`, `test_sh03_valid_but_mismatched_observation_still_fails_closed`, `test_sh03_resume_never_refetches_a_completed_observation`, `test_sh03_locked_orphan_stage_is_left_alone`, `test_sh03_stage_of_another_collection_is_left_alone` | Passed before and after. |
| R1 | `test_r1_relative_redirect_with_encoded_colon_reuses_the_completed_page` | With seeds `/dir/page` (302 to `a%3Ab`) and `/dir/a:b`, the target was requested twice (`{'/dir/a:b': 2}`) after it had already completed. |

## Change

All production changes are in `src/evidence_atlas/crawl.py`.

- **F-01.** `save()` now runs the fetch and parse step inside `try/except Exception`. An unexpected error produces an observation with outcome `network_error`, or `blocked_policy` for a `PolicyBlocked`. The observation has a `capture_exception` diagnostic with the message `Capture failed unexpectedly (<ExceptionType>)`, and no text, blocks or links. The other URLs in the wave continue. `MemoryError` and `OSError` with `errno.ENOSPC` are re-raised. `asyncio.CancelledError` and `KeyboardInterrupt` are not `Exception` subclasses, so they still abort. Writes of the observation and `raw.bin` stay outside the guard, so containment and disk failures still abort. No new outcome is needed. Diagnostic codes are free-form strings in `models.py` and the schema.
- **SH-03 checkpoint.** Before each checkpoint write, the current `run.json` is copied to `run.json.bak` if it validates. `_read_checkpoint(path, backup=True)` falls back to the backup when `run.json` is missing or invalid, and restores `run.json` from it. Both the stage read in `collect()` and the orphan check in `_resume_published()` use the fallback. The published pack's `run.json` is never read with the fallback. Any generation is safe to resume from, because resume replays the frontier from the saved observations. A symlinked or hardlinked checkpoint still fails the containment check and is not repaired.
- **SH-03 observations.** An `observations/{i}.json` that fails to parse is unlinked and fetched again. If a missing or damaged record falls inside the checkpoint's `finished` list, that list is cut to the longest valid prefix. The tail is then handled as unfinished: valid records after the gap are reused, and only the missing ones are fetched. A schema-valid record that does not match the frontier still raises `Saved observation does not match the resumed frontier`. The one exception is a record past the cut after a repair, where the refetched page may have changed the frontier. Such a stale record is replaced.
- **SH-03 orphans.** A leftover stage is removed only when the published pack is complete and loads, the stage lock is free, and the stage checkpoint (or its backup) carries the published `collection_id`. This is the existing rule. It now also works when `run.json` is damaged.
- **R1.** `Crawl.key()` derives every alias-table key from the string form through `target_url()`. `redirect_lookup`, the `reused` lookup and `observed_urls` all use it. `same_result()` compares final URLs by that key, both for alias reuse and for dedupe in `observe()`. A relative `Location: a%3Ab` now hits the completed `/dir/a:b` page. That page is fetched once and yields one source. Wire requests are unchanged.
- `README.md` describes the per-page failure record and the self-healing resume.

## Self-review

- **Can isolation mask a security failure?** A `PolicyBlocked` stays `blocked_policy`. Every other unexpected error becomes `network_error`. A failed capture is never recorded as `ok`, keeps no content or links, and so queues nothing. The run's exit status is 3, or 6 when every source is a policy outcome. Destination policy is enforced inside `Fetcher` and is not affected. A storage containment error raises outside the guard.
- **Can repair discard a valid observation?** Only a file that fails to parse is unlinked. A valid record that mismatches the frontier inside the checkpointed prefix still fails closed. Outside that prefix it is replaced only after an earlier repair refetched a page. Cutting `finished` deletes no files.
- **Can repair publish a partial pack?** No. Publication still needs every reserved observation in each wave, and the final `finished` prefix check still runs.
- **Determinism and ordering.** Wave order, ID assignment and the event-loop scheduling are unchanged. The determinism manifest (24 cases) is byte-identical to `origin/main`.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (125 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1148 passed, 12 skipped (baseline 1128 + 20 new; same 12 skips) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv run --locked python tools/determinism_manifest.py` | 24 cases, byte-identical to `origin/main` |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |

`tests/test_m2_resume.py` and `tests/test_m2_fetch.py` passed 15 repeated runs.

## Untested and open

- A redirect to `a%3Ab` while `/dir/a:b` is still in flight still makes two requests. The shared-hop table in `fetch.py` is keyed by the URL object, and `a%3Ab` and `a:b` are different keys there. `observe()` now merges the two results into one source. Removing the second request needs the request URL normalized in `fetch.py`, which this task does not own.
- `KeyboardInterrupt` is not injected. It is a `BaseException` and is never caught.
- `doctor` (task 2.2) validates only `run.json` in a stage. A stage with a damaged `run.json` and a valid `run.json.bak` is resumable, but `doctor` still reports it as invalid.
- Windows file locking and the symlink guard were not run here. CI covers the other lanes.
