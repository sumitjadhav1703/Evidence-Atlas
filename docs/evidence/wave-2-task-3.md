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
## Coordinator follow-up · L3 staging race
Two needs reported by task 2.2 for audit finding L3. Task 2.2's code was not copied. The changes are in `src/evidence_atlas/crawl.py`. `collection_state.py` is unchanged.
### Regressions first
The new tests are at the end of `tests/test_m2_resume.py`. They ran against `crawl.py` at `22e9ded`. 11 of the 17 new cases failed there. The 6 that passed are kept as guards.
| Need | Test | Observed failure before the fix |
| --- | --- | --- |
| 1 | `test_l3_resume_in_the_publish_window_never_republishes[allowed, refused]` | A second `--resume` that had checked for a manifest before publication took the lock between unlock and `clean_stage`. It read the `complete` stage as resumable, replayed it and tried to publish again: `OutputExists: Output path already exists: …/publish window`. |
| 1 | `test_l3_orphan_cleanup_never_removes_a_newer_stage` | `_resume_published` released the lock and then removed the stage path. A newer stage created at that path in the window was deleted: `FileNotFoundError` for its `run.json`. |
| 2 | `test_l3_new_collect_replaces_an_abandoned_stage[bare, lock-only, lock-and-empty-observations, partial-first-write]` | `OutputExists: A collection is already staged for …`. |
| 2 | `test_l3_resume_reports_and_removes_an_abandoned_stage[same 4 layouts]` | `No resumable collection state was found at …` for 3 layouts and `Collection staging has no lock file` for `bare`. The stage stayed. |
| 2 guards | `test_l3_stage_with_any_saved_state_is_never_removed[observation, partial-observation, backup-checkpoint, raw, unknown]`, `test_l3_locked_abandoned_stage_is_left_alone` | Passed before and after. A stage with any of these files is kept, and a new collect still says `already staged`. |

The `_published_with_orphan` fixture now also stubs `crawl._retire` to simulate a crash after publication. Against `22e9ded` that attribute does not exist, so the 3 orphan tests that use the fixture also error there. That is a fixture artifact, not a behavior change.
### Change
- **Retire under the lock.** `_retire(stage)` runs while the stage lock is held. It renames the stage to a unique sibling `.eatlas-retired-<uuid>` and returns that path. `clean_stage` then removes only the retired path after unlock. `collect()` retires after `create()`, and `_resume_published` retires an orphan whose `collection_id` matches. A later process can no longer see the published stage at its path, and cleanup can no longer hit a stage created at that path in the window.
- **Windows fallback.** Windows refuses to rename a directory that holds the open lock file. If the rename fails, `_retire` unlinks `run.json.bak` and then `run.json` under the lock, and the stage path is removed after unlock. The `refused` case simulates this on macOS.
- **Late lock in `--resume`.** After `_resume_published` returns `None`, the resume takes the lock. If the lock file is gone, or the lock is free but `MANIFEST.json` now exists, another process published the run in the meantime. The resume returns the published evidence through `_resume_published` and fetches nothing.
- **Abandoned stage.** `_abandoned(stage)` is true only when the stage holds nothing but a `lock` file, an empty `observations/` directory and top-level `.eatlas-*` partial-write files. Any symlink, any entry in `observations/`, `run.json`, `run.json.bak`, `raw.bin` or any other file keeps the stage. `_discard_abandoned` checks this under the stage lock (or with no lock when the stage has no lock file), retires the stage and removes it.
  - A new `collect` that finds the stage path taken discards an abandoned stage and initializes again. Otherwise, or if the stage is locked, it still raises `A collection is already staged for <run>`.
  - `collect --resume` with no `run.json` and no `run.json.bak` discards an abandoned stage and raises `The collection staged at <stage> was abandoned before its first checkpoint and has been removed. Start a new collection.` A locked stage still gives `This collection is already in progress`.
- `README.md` states that a new `collect` replaces such a stage and that `--resume` removes it and reports it.
### Self-review
- **Can a stage with saved work be removed?** No. The content check runs under the lock, and a retired directory is no longer at any path a writer uses. All writers address the stage by path.
- **How can a stage with no `run.json` arise?** `initialize()` builds the stage in a temporary directory and renames it into place, so this tree does not produce one by crashing between `mkdir` and the first write. A stage like that can come from an interrupted `clean_stage` (`rmtree` with `ignore_errors`), from the Windows fallback above, or from a layout written by an older or parallel `initialize`. The check handles all of these.
- **Determinism.** Wave order and IDs are unchanged. The manifest is byte-identical to `origin/main`.
### Gates (follow-up)
| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (126 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1166 passed, 12 skipped (17 new cases; same 12 skips). Without the new cases, 1161 tests are collected, which gives 1149 passed. The "1148 passed" figure above is one lower than that, and the difference does not come from this follow-up. |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d23b.json"` | 24 cases, byte-identical to `origin/main` (run from a `git archive` export) |
| `uv build` + `python3 tools/check_artifacts.py dist` | PASS |
| `git diff --check` | clean |

`tests/test_m2_resume.py` passed 10 repeated runs (37 passed each time).
### Still open
- **In-flight redirect race (`fetch.py` keys).** A redirect to `a%3Ab` while `/dir/a:b` is still in flight still makes two requests. The shared-hop table in `fetch.py` is keyed by the URL object, and the two spellings are different keys there. `observe()` merges the results into one source. Removing the second request needs the request URL normalized in `fetch.py`, which this task does not own.
- **Windows fallback window.** On Windows the stage keeps its path until `clean_stage` runs after unlock. A resume in that window finds no checkpoint and returns the published pack, so it cannot republish. But a newer stage created at the same path in that window could still be removed. That needs the stage deleted while it is locked, and Windows does not allow that with the lock file open. `test_l3_orphan_cleanup_never_removes_a_newer_stage` is skipped on Windows.
- **`doctor` (task 2.2).** `doctor` may need to ignore `.eatlas-retired-*` siblings left by a crash after retirement, and to report an abandoned stage. Its stage pattern is `\.eatlas-collect-[a-f0-9]{24}`, so it does not match retired directories.
## Review
The read-only review of `8ec4bef` approved the branch with three notes. Each note got a regression test first, run against the unmodified `crawl.py` at `8ec4bef`. All changes are in `src/evidence_atlas/crawl.py` and `tests/test_m2_resume.py`. 11 new cases: 8 failed on `8ec4bef` and 3 are guards that passed before and after.
### Regressions first
| Note | Test | Observed behavior on `8ec4bef` |
| --- | --- | --- |
| 1 | `test_sh03_well_formed_observation_failing_the_schema_fails_closed[extra-field, missing-field]` | A saved ALPHA observation with an extra field, or without `source`, was deleted. The resume fetched ALPHA again (`calls[ALPHA] == 2`) and published (`DID NOT RAISE ValueError`). |
| 1 guards | `test_sh03_observation_that_is_not_a_json_object_is_refetched[array, json-null, not-utf8]` | Passed before and after. A file holding `["alpha"]`, `null` or invalid UTF-8 is deleted and its page fetched again. |
| 2 | `test_l3_unlocked_discard_never_removes_a_stage_created_in_the_window[free]` | A stage with no lock file was found abandoned. Process B then staged a new collection at the path before A's rename. A renamed and deleted B's stage, then staged and published its own collect (`DID NOT RAISE OutputExists`; B's `run.json` gone). |
| 2 | `test_l3_unlocked_discard_never_removes_a_stage_created_in_the_window[taken]` | Same race, and a process C then staged at the freed path. A deleted B's moved stage and raised only the generic `A collection is already staged for …`. |
| 3 | `test_l3_resume_after_publication_reports_the_pack_not_an_abandoned_stage[bare, lock-only, lock-and-empty-observations, partial-first-write]` | A `--resume` whose manifest check ran before publication found the partly removed stage and raised `… was abandoned before its first checkpoint and has been removed. Start a new collection.` although `MANIFEST.json` existed. |
### Change
- **Note 1.** `_saved_observation` parses the bytes with `json.loads` first. It deletes the file and refetches only when the bytes are not valid JSON (empty, truncated, invalid UTF-8) or are not a JSON object. A parseable JSON object is validated with `Observation.model_validate_json`, and a failure raises the `ValidationError` (a `ValueError`) as before the SH-03 change. The file is kept and nothing is fetched.
- **Note 2.** For a stage without a lock file, `_discard_abandoned` renames the stage to `.eatlas-retired-<uuid>` and runs `_abandoned()` again on the renamed directory, which no writer addresses. If it is no longer abandoned, it is moved back when the original path is free, and the new collect then says `A collection is already staged for <run>`. If the path is taken, it is left in place and `OutputExists` reports `A collection staged at <stage> while an abandoned stage was being removed was kept at <retired path>`. `_stage_new` lets that report through instead of replacing it with the generic message. The unlocked branch renames directly and does not use the `_retire` Windows fallback, because that fallback would unlink `run.json` in a directory that may belong to another process. The locked branch is unchanged.
- **Note 3.** `_refuse_abandoned(run, stage)` checks `run/MANIFEST.json` after removing the stage. If the manifest exists, it does not raise. The following lock attempt in `collect()` finds the stage gone and returns the published pack through `_resume_published`, with no fetch.
### Gates (review)
| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (126 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1177 passed, 12 skipped (1166 + 11 new; same 12 skips) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv run --locked python tools/determinism_manifest.py --out …` | 24 cases, byte-identical to `origin/main` (both run from exports) |
| `uv build` + `python3 tools/check_artifacts.py dist` | PASS |
| `git diff --check` | clean |

`tests/test_m2_resume.py` passed 10 repeated runs (48 passed each time).
### Still open after review
- The unlocked re-check narrows the race but does not close it. A process can still stage at the path between the free-path check and the move back. The rename back then fails, and the moved stage is kept under its `.eatlas-retired-*` name, never deleted. The user sees the generic `already staged` message without the retired path. Not tested.
- A deeply nested JSON observation raises `RecursionError` from `json.loads` and aborts the resume. Nothing is deleted.
