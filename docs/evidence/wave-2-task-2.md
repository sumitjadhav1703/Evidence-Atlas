# Wave 2 · Task 2.2 · Self-healing doctor, packs, storage and models

Branch `fix/wave2-task2-selfheal`, from `main` at `ffc3c7e`. Findings H11, H13, M12, M13, M14, M21 and L3, plus audit section 8.B items 8 (SH-02), 10 (SH-04) and 11 (orphan clean-up, lock bounds, error mapping), from the [audit](../audit/evidence-atlas-audit.md). It also covers the review follow-up from [task 2.1](wave-2-task-1.md): an index inside each `.eatlas-uninstall-*` folder, and reports of leftover staging folders.

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Claude Code 2.1.332.

## Baseline

On `ffc3c7e`, the offline suite gave 1128 passed and 12 skipped. The loopback suite gave 5 passed.

## Regressions first

The new tests are in `tests/test_m8_selfheal.py`. They reuse the temporary HOME and profile fixture from `tests/test_m3_acceptance.py`. On unmodified `src/`, 40 of the 60 runnable cases failed. The 20 that passed are kept as guards. Two cases run only on Windows.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| H13 | `test_h13_uninstall_keeps_files_of_unknown_manifest_keys` | `uninstall --yes` exited 5 with `ENV_STATE_CORRUPT` ("Install manifest references an unknown skill file"). |
| H13 | `test_h13_doctor_fix_prunes_unknown_keys_and_repairs_version_skew` | Each unknown key got its own check with next action "Review the install ownership manifest". `--fix` changed nothing, so the version skew was never repaired. |
| SH-02 | `test_sh02_corrupt_manifest_is_rebuilt_from_bundle_files_then_uninstall_works`, `test_sh02_reconstruction_keeps_created_flags_whose_hash_still_matches`, `test_sh02_reconstruction_never_claims_an_edited_skill` | After `doctor --fix`, `install-manifest.json` did not exist (`FileNotFoundError`). The damaged file was only quarantined. |
| SH-04 | `test_sh04_derived_drift_is_rebuilt_and_never_quarantined` | No `RUN_DERIVED_DRIFT` check. A run with a valid `evidence.json` and a missing `MANIFEST.json` was reported as `ENV_STATE_CORRUPT`, and `--fix` quarantined the whole run. |
| M21 | `test_m21_future_manifest_schema_is_reported_and_left_in_place` | A `MANIFEST.json` with `schema_version: 2` raised `ValueError`, and `--fix` quarantined the run. |
| M21 | `test_m21_a_linked_run_entry_is_reported_as_unsafe_and_never_moved` | `doctor` exited 0. The symlink in `runs/` was skipped silently. |
| 8.B.11 | `test_gc_doctor_fix_never_moves_a_collection_that_holds_its_lock` | `doctor --fix` quarantined a collection stage while its lock was held, because its `run.json` failed validation. |
| H11 | `test_h11_atomic_write_fsyncs_the_parent_directory` | Only the temporary file's descriptor was fsynced (`[False]`). |
| M12 | `test_m12_load_refuses_an_oversized_evidence_file`, `test_m12_evidence_read_cap_is_bounded` | `load()` read the file whole: `DID NOT RAISE`, and `pack` had no `MAX_EVIDENCE_BYTES`. |
| M12 | `test_m12_raw_bytes_are_named_after_the_source_id` | A pack whose source is `S2` stored `raw/S1.bin`. |
| M12 | `test_m12_rebuild_prunes_only_stale_source_files` | `sources/S7.md` survived `rebuild()`. |
| M12 | `test_m12_rebuild_writes_the_manifest_last` | The write order was `MANIFEST.json`, `INDEX.md`, `evidence.md`, `REPORT_TEMPLATE.md`, `S1.md`. |
| M13 | `test_m13_models_reject_invalid_structure[…]` (9 cases) | A heading without a level, a heading at level 7, a paragraph with a level, a table cell without `table_id`, `reached_from` naming a missing source or the source itself, `created_at` of `yesterday` or without a zone, and `fetched_at` with month 13 all validated (`DID NOT RAISE`). |
| M13 | `test_m13_schema_mirrors_the_model_invariants[…]` (7 cases) | `schemas/evidence.schema.json` accepted the same instances. JSON Schema cannot express the two `reached_from` cases, so the model checks them alone. |
| M14 | `test_m14_an_administrator_link_above_the_run_is_followed` | `ValueError: Symbolic links and reparse points are forbidden in run paths: …/os/home`, for a link the test marks as owned by an administrator. |
| M14 | `test_m14_a_cloud_placeholder_is_not_a_link` | A folder whose reparse tag is `0x9000001A` (OneDrive placeholder) was refused. |
| L3 | `test_l3_initialize_never_replaces_a_folder_that_appears_at_the_stage` | An empty folder created at the stage after the check was replaced without error (`DID NOT RAISE`). |
| 8.B.11 | `test_gc_doctor_fix_removes_only_stale_unlocked_temporaries` | `doctor` exited 0 and reported no stale temporaries. |
| 8.B.11 | `test_gc_skips_temporaries_inside_a_locked_collection` | A temporary file over a day old stayed in the stage after the lock was released (no `STALE_TEMP`). |
| 8.B.11 | `test_gc_never_follows_a_link_inside_a_stale_temporary` | `doctor` exited 0 with no `UNSAFE_PATH` report. |
| 8.B.11 | `test_errors_map_filesystem_codes[30-READ_ONLY_FILESYSTEM]` | `EROFS` mapped to `FILESYSTEM_ERROR`. |
| 2.1 follow-up | `test_staging_folder_keeps_an_index_of_original_paths` | The staging folder had no `index.json` (`FileNotFoundError`). |
| 2.1 follow-up | `test_doctor_and_uninstall_report_leftover_staging_folders` | `doctor` exited 0 and did not mention either leftover folder. |

These cases passed before the fix and stay as guards (NOT_REPRODUCED):

- `test_h11_create_refuses_a_linked_staging_parent`. A linked `staging_parent` was already refused indirectly, because `atomic_write` checks every ancestor of the staged files. `create()` now checks it directly. This matters more now that M14 follows some ancestor links.
- `test_h11_unsupported_directory_fsync_is_ignored` (3 cases) and `test_h11_a_parent_swapped_after_the_check_never_receives_the_write`. The old code never fsynced folders. A parent swapped for a link after the check made the old code fail, not write elsewhere, because the staged file moved with the folder.
- `test_m12_an_existing_pack_with_raw_s1_still_loads_and_rebuilds`, `test_m13_valid_structures_still_validate` and `test_m13_every_fixture_and_determinism_pack_still_loads`. The compatibility test captures every fixture and every determinism case, then loads each pack and validates it against both schemas. It also checks that `rebuild()` leaves every pack byte-identical.
- `test_m14_links_inside_user_folders_are_still_refused`, `test_m14_a_user_link_in_an_administrator_folder_is_refused`, `test_m14_a_trusted_link_that_points_into_a_user_link_is_refused` and `test_m14_macos_tmp_alias_still_resolves`.
- `test_l3_initialize_claims_a_private_stage_with_lock_and_state` and `test_l3_a_failed_initialize_leaves_nothing_behind`.
- `test_lock_doctor_fix_fails_fast_when_another_command_holds_the_lock` and `test_lock_a_busy_collection_fails_fast`. Both locks were already non-blocking (`LOCK_NB` or `LK_NBLCK`). A busy install lock returns `INSTALL_BUSY` at once, and a busy collection raises "already in progress" at once. Neither waits, so no timeout was added.
- `test_errors_map_filesystem_codes` for `ENAMETOOLONG` (`PATH_TOO_LONG`), `EACCES` and `EPERM` (`PATH_UNAVAILABLE`).

## Change

- `storage.py`
  - M14: `directory_path` walks the path from the file system root. It follows a link only while every folder above the link is owned by root and not writable by group or others, the link itself is owned by root, and the link is the home folder, one of its ancestors, or (POSIX) an entry directly under `/` outside the home folder. The last condition was added after review; see [Review](#review). The walk then restarts at the link's target, so the target's ancestors pass the same test. The first folder a user can change ends the trusted part, and every link at or below it raises `UnsafePath`. A user therefore cannot create a link the walk follows. On Windows a link is followed only if it is the profile folder or one of its ancestors. Reparse points that do not redirect a path, such as OneDrive placeholders, are no longer links. Name-surrogate tags (symlinks, junctions) and unknown tags still are. The old macOS `/tmp` and `/var` special case is now a case of the general rule.
  - New `UnsafePath(ValueError)` for link and entry-type errors, and a shared `is_link()`.
  - H11: on POSIX, `atomic_write` opens the checked folder once and checks that the handle is the same folder. It creates the temporary file (`O_EXCL | O_NOFOLLOW`), checks the target, renames and fsyncs the folder, all relative to that handle (`dir_fd`). A folder swapped after the check cannot redirect the write. The rename replaces a target entry and never follows it. Folder fsync errors `EINVAL`, `ENOTSUP`, `EOPNOTSUPP`, `EBADF` and `EISDIR` are ignored. Windows keeps the path-based write with a recheck just before the replace. The docstring records that window.
- `pack.py`
  - M12: `load()` refuses an `evidence.json` larger than `MAX_EVIDENCE_BYTES` before reading it, with `EvidenceTooLarge`. The cap is derived from the record count of the largest pack eatlas can write (about 45 GiB). The first version of this change used 256 MiB, which refused packs eatlas writes; see [Review](#review).
  - The raw file is named after the source whose `sha256_raw` matches, or the first source. Existing `raw/S1.bin` packs are unchanged.
  - `rebuild()` removes `sources/S<n>.md` files whose source is gone. Other files and links are left alone. `MANIFEST.json` is written last.
  - H11: `create()` checks `staging_parent` with `directory_path`. New helpers `derived_files()` and `stale_sources()` are shared with doctor.
- `models.py` and `schemas/evidence.schema.json` (M13)
  - A heading needs a level from 1 to 6. Paragraphs, table cells, code and quotes must not have a level. List items keep their level, because capture stores list depth there (up to 7 and beyond in existing packs).
  - A table cell needs `table_id`.
  - `reached_from` must name another source in the same pack.
  - `created_at` and `fetched_at` must be RFC 3339 date-times with a zone. They are checked by pattern and by `datetime.fromisoformat`.
  - The schema mirrors these rules with `allOf`/`if`/`then`, a `pattern` and `format: date-time`. The cross-reference is described in the schema but checked only by the model.
- `doctor.py`
  - SH-02: on a damaged manifest, `--fix` quarantines it, then tracks every installed file whose bytes equal the bundle. `created` comes from the damaged manifest when it names that file with the same hash. Otherwise it is False, and uninstall keeps the file. An edited or linked file is never claimed.
  - H13: unknown manifest keys are reported once, with next action `eatlas doctor --fix`. `--fix` copies the manifest to `quarantine/install-manifest-<uuid>`, removes the keys and lists any of their files that are still present. Those files are left in place. Version-skew repair then runs.
  - SH-04: `_validate_run` checks only canonical files: `run.json` and `evidence.json`. A missing, stale or extra rendered file (`MANIFEST.json`, apart from its `tool_version`, `INDEX.md`, `evidence.md`, `sources/*.md`) is `RUN_DERIVED_DRIFT`. `--fix` copies each file it will replace or remove to `quarantine/run-<uuid>/`, then runs `pack.rebuild(keep_template=True)`. `evidence.json`, `run.json`, `links.json`, `raw/` and an existing `REPORT_TEMPLATE.md` are never written.
  - M21: a `MANIFEST.json` with another integer schema version raises `SCHEMA_VERSION_MISMATCH` and is left alone. Links in `runs/` and `cache/` are reported as `UNSAFE_PATH` through `is_link()`, which also catches junctions. Any `UnsafePath` raised while checking an entry is reported, never quarantined.
  - With `--fix`, a `.eatlas-collect-*` stage is checked only while doctor holds its lock. When a collection holds the lock, the stage is reported as `COLLECTION_IN_PROGRESS` (info) and left alone. Plain `doctor` takes no stage lock (see [Review](#review)).
  - 8.B.11: doctor finds temporary entries named `.eatlas-<8>` or `.eatlas-init-<8>` in the data, config and cache folders and in the skill folders. The walk stops after 20,000 entries. It does not enter quarantine, uninstall staging folders or links. An entry whose newest mtime is over 24 hours old is reported as `STALE_TEMP`. With `--fix` it is removed. A temporary inside a collection stage is removed only while doctor holds that stage's lock. An entry that is or contains a link is reported as `UNSAFE_PATH` and kept. Live stages (`.eatlas-collect-*`) and `.eatlas-uninstall-*` folders never match the pattern.
  - Leftover `.eatlas-uninstall-*` folders in agent skill roots and state roots are reported as `UNINSTALL_STAGING_LEFT`, with up to 20 `name -> original path` pairs from `index.json`. Doctor never changes them.
- `uninstall.py`
  - H13: an unknown manifest key is skipped. A file it names inside a skill folder is kept as "not created by Evidence Atlas".
  - Before each move, the staging folder's `index.json` is rewritten. It lists every staged name with its original path. It is removed with the folder after a full restore or after the commit. The `UNINSTALL_INCOMPLETE` message and next action point to it.
  - A leftover staging folder found while planning is kept with the reason "left by an interrupted uninstall; index.json inside lists each file's original path".
  - New helpers `staging_folders()` and `read_staging_index()`. The index read is capped at 1 MiB.
- `collection_state.py` (L3): `initialize` claims the stage with `os.mkdir(stage, 0o700)`. If anything is already there, it raises `OutputExists`. It then writes `observations/`, `lock` and finally `run.json`. On any failure it removes the folder it created.
- `errors.py`: `EROFS` maps to `READ_ONLY_FILESYSTEM`.
- `README.md`: the Uninstall section explains staging folders and `index.json`.

### Intentional changes to existing tests

- `tests/test_m3_acceptance.py::test_doctor_repairs_owned_state_and_uninstall_preserves_user_files`: the run with a truncated `sources/S1.md` is now rebuilt in place, not quarantined. The test now checks the rebuilt bytes. The truncated bytes are still found in quarantine.
- `tests/test_m3_acceptance.py::test_setup_recovers_tracking_without_claiming_files_for_uninstall`: after `doctor --fix` the manifest exists again, rebuilt with every `created` False. Before, it was absent. The rest of the test is unchanged and passes: setup does not claim the file, and uninstall keeps it.
- `tests/test_m6_transactions.py::test_staged_restore_never_overwrites_a_file_that_took_the_original_place`: `index.json` is left out when the staged file bytes are compared.
- Review follow-up: `test_m12_evidence_read_cap_is_bounded` now asserts a finite cap below 1 TiB instead of at most 256 MiB. The `os_layout` fixture sets `HOME` to the fake home below its administrator link, because trusted links are now followed only at or above the home folder.

## Review

The read-only review of `f902c73` returned REQUEST_CHANGES with two blocking findings and three notes. Each regression below was written first and run on `f902c73`. All 23 new cases failed there. They are in `tests/test_m8_selfheal.py`, section "Review follow-up".

### Blocking 1: the 256 MiB cap refused packs eatlas writes

`pack.MAX_EVIDENCE_BYTES` was 256 MiB, and `_validate_run` let the `ValueError` reach the quarantine branch. JSON size follows the block count, not the text size: every block carries an id, a 64-character hash and null fields, about 340 bytes of indented JSON.

Repro, run on macOS with a temporary `HOME` set per command: a 5,242,878-byte file of `"a\n\n" * 1747626` captured with `eatlas capture in.txt --format text --out run-big` wrote a 593,082,699-byte `evidence.json` (12.6 s, 2.9 GB peak RSS). After it was moved into the profile's `runs/`, `doctor --fix` from `f902c73` exited 0 and reported `ENV_STATE_CORRUPT` "fixed": "evidence.json is larger than the 256 MiB limit … Quarantined at …/quarantine/run-cf64…". The fixed build loaded the same run, reported status `ok` and left it in `runs/` (15.8 s, 5.0 GB peak RSS).

Fix in `pack.py`:

- `evidence_cap(max_sources, max_bytes)` derives the cap from the record count. Each block, inline mark or link record takes at least 3 input bytes (`a\n\n` in text, `<p>` or `<b>` in HTML). The largest record, a table cell with 7-digit ids and spans, is 514 bytes of indented JSON; the bound uses 640. Text appears at most three times (block, link text, title), at most 6 bytes per input byte when a control character becomes `\u0001`. Each source adds 1 MiB for URLs and diagnostics. Measured worst cases make about 117 bytes of JSON per input byte (empty `<td>` cells); the bound allows about 231.
- `MAX_EVIDENCE_BYTES = evidence_cap(max_sources=40, max_bytes=5 MiB)` = 48,557,116,416 bytes (about 45 GiB). The cap does not make large packs cheap to open. It refuses, without reading, only a file no eatlas run could have written; writing a pack that large needs the same memory.
- `_read_capped` checks `fstat` before reading and raises `EvidenceTooLarge(ValueError)`, so the CLI commands that call `load()` (`pack`, `check`, `cite`, `export` and the paging commands, all through the same `ValueError` handler; `pack` is tested) exit 2 with "evidence.json is larger than the 48,557,116,416-byte limit, above any pack Evidence Atlas writes, so it was not opened: <path>".
- `doctor` catches `EvidenceTooLarge` before the quarantine branch and reports `EVIDENCE_TOO_LARGE` (problem, with a next action), with and without `--fix`. The run is never moved.

| Test | Observed failure on `f902c73` |
| --- | --- |
| `test_review_cap_admits_the_largest_text_pack_eatlas_writes` | `assert 268435456 >= ((40 * 5242880) * 112.3…)` |
| `test_review_cap_derivation_covers_adversarial_sources[…]` (11 cases: text blocks, control characters, empty and header cells, cells and list items with marks, nested marks, links, control entities) | `AttributeError: module 'evidence_atlas.pack' has no attribute 'evidence_cap'` |
| `test_review_cap_record_bound_covers_the_largest_block` | no attribute `MAX_RECORD_JSON_BYTES` |
| `test_review_cap_is_derived_from_the_model_limits` | no attribute `evidence_cap` |
| `test_review_an_oversized_pack_gets_a_clear_error` | no attribute `EvidenceTooLarge` |
| `test_review_doctor_fix_never_moves_an_oversized_valid_run` (cap patched to the pack size minus 1) | plain `doctor` reported `ENV_STATE_CORRUPT` "evidence.json is larger than the 0 MiB limit", whose next action is `--fix`, which quarantines (shown by the repro above) |

### Blocking 2: root-owned links inside run and state folders

When eatlas runs as uid 0, every folder and link it or another root process makes is root-owned, so the M14 rule followed links inside runs. `run/sources -> outside/` let `pack.rebuild` write outside, and `doctor --fix` reached it through `_heal_run`.

Fix in `storage.py`: `_resolve` follows a link only if `_layout_link` also allows its position. That is the home folder or one of its ancestors (a strict ancestor of every state and skill root, which all sit inside home), or on POSIX an entry directly under `/` outside home, such as `/tmp` and `/var` on macOS or `/home` on Linux. The second case keeps the macOS aliases that `main` handled as a special case. Every link at or below a run, state or skill root is refused whoever owns it. The check sits in `_resolve`, not in `_trusted_link`, so it holds even when the ownership tests pass for everything. Windows keeps its rule (at or above the profile folder).

| Test | Observed failure on `f902c73` |
| --- | --- |
| `test_review_root_owned_links_inside_a_run_are_refused` (runs inside and outside home, ownership checks patched to trust everything as for uid 0) | `DID NOT RAISE <class 'evidence_atlas.storage.UnsafePath'>` |
| `test_review_root_owned_links_in_state_roots_are_refused` (`~/.local/share` linked outside; a link at home itself is still followed) | `DID NOT RAISE <class 'evidence_atlas.storage.UnsafePath'>` |
| `test_review_doctor_fix_never_heals_through_a_root_owned_link` | `doctor --fix` wrote `outside/S1.md` (`assert [PosixPath('…/outside/S1.md')] == []`) |

The existing M14 tests pass. `test_m14_an_administrator_link_above_the_run_is_followed` still follows the administrator link above home, and the macOS `/tmp` alias still resolves for real.

### Notes

- (a) Plain `doctor` no longer takes stage locks. A collection takes its lock with `LOCK_NB` and fails at once with "already in progress", so even a probe that releases at once could fail a collection that starts in that instant. Read-only checks need no lock: stage files are replaced atomically, so a check sees whole files, and a report that races a collection is only stale. The cost is that plain `doctor` no longer reports `COLLECTION_IN_PROGRESS`; `--fix` still does, and still holds the lock while it changes anything. Test `test_review_plain_doctor_never_holds_a_collection_lock` starts a collection while doctor checks the stage. On `f902c73` the collection failed (`assert [] == [PosixPath('…/.eatlas-collect-…')]`).
- (b) `_heal_run` calls `rebuild(path, keep_template=True)`. An existing `REPORT_TEMPLATE.md` is user content and is not written; a missing one is recreated. `eatlas pack` keeps its behavior. Test `test_review_heal_keeps_an_edited_report_template`; on `f902c73` the edit was replaced by the bundled template (`assert b'# Evidence … citations.\n' == b'# My report…user wrote.\n'`).
- (c) Task 2.3 names. `.eatlas-retired-<32 hex>` folders (the name the 2.3 branch uses) are skipped by the run checks and swept as stale temporaries: reported when over a day old, and removed by `--fix` only after a non-blocking probe of their lock succeeds. The probe is released before removal, which Windows needs to delete the lock file; no process locks a retired stage again. A `.eatlas-collect-*` stage whose `run.json` is invalid but whose `run.json.bak` has the checkpoint shape (schema 1, `collection_id`, `settings`, `created_at`, `status`, and list fields) is reported as `COLLECTION_RESUMABLE` (info) and left alone. `Checkpoint` lives in `crawl.py`, so doctor checks the shape instead of importing it. Tests `test_review_retired_stages_are_swept_only_when_stale_and_unlocked` (on `f902c73`: `ENV_STATE_CORRUPT`, "Quarantined at …" for a fresh retired folder) and `test_review_a_stage_with_a_valid_backup_is_resumable` (on `f902c73`: no `COLLECTION_RESUMABLE` check; the stage was reported corrupt).

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | pass |
| `uv run --locked ruff format --check .` | pass (126 files) |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1212 passed, 14 skipped. Against the baseline, the 84 new passes are 60 cases from the first round, 23 review cases and 1 docs-link case for this note. The 2 new skips are the Windows-only junction cases. |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `uv run --locked python tools/determinism_manifest.py` | 24 cases. SHA-256 `2fff1eb0…f047`, byte-identical to the output on `origin/main` (unpacked with `git archive`). |
| `uv build` + `python3 tools/check_artifacts.py` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | pass |

End-to-end probe with a temporary `HOME`, set per command, using the worktree's `.venv/bin/eatlas` on macOS. The steps were setup, then a manifest overwritten with `garbage`. `uninstall --yes` exited 5. `doctor --fix` exited 0. `uninstall --yes` then exited 0 with status `uninstalled`, keeping the skills as "existed before setup". With an unknown manifest key, `uninstall --yes` exited 0.

## Untested

- Windows and Linux run only in CI. `test_m21_a_junction_in_runs_is_reported_as_unsafe_and_never_moved` and `test_m14_a_junction_at_or_above_home_is_followed_but_not_below` run only on Windows. No real OneDrive placeholder was available. The reparse-tag rule is covered with a fake `lstat` result.
- No real administrator-owned link such as Linux `/home -> /mnt/home` was available, and eatlas was not run as root. The tests mark entries as trusted, or simulate uid 0, by patching `_trusted_parent` and `_trusted_link`. The macOS `/tmp` alias runs for real.
- The full 40-source worst case (about 23 GB of JSON at the measured rate) was not written. The single-source 593 MB repro was run for real; the cap derivation is checked against small adversarial inputs.
- Doctor reads a large `evidence.json` twice (once to validate, once to compare rendered files), which is why its peak RSS on the 593 MB repro was 5.0 GB.
- Rootless containers or systems where `/` is not owned by uid 0 fall back to the old strict rule. On macOS this would also turn off the `/tmp` alias.
- A file system that refuses `open(O_DIRECTORY)` with `EACCES` falls back to the path-based write. That path is covered only by the Windows lanes.
- A crash between `os.mkdir(stage)` and the write of `run.json` leaves a stage without `run.json`. Doctor does not remove it, and crawl does not yet recover from it (see the task 2.3 notes in the PR).
- `rebuild()` writes `MANIFEST.json` last but does not remove the old one first. After an interrupted rebuild, an older manifest can sit beside newer files. Doctor reports and heals that as drift.

### Second review

The second review confirmed both fixes. It found that `_read_capped` still called `stream.read(MAX_EVIDENCE_BYTES + 1)`, which asks for a buffer of about 45 GiB up front. Linux, with default overcommit, refuses that with `MemoryError`, and `tracemalloc` on macOS showed a 48.5 GB peak for a 1.3 KB pack. The read now asks for `min(size, cap) + 1` bytes. `test_review2_load_does_not_allocate_the_whole_cap` failed before the change and now checks a peak under 64 MiB.

`_checkpoint_shape` now validates `run.json.bak` with the real `Checkpoint` model, not a field-shape check. `test_review2_backup_must_validate_as_a_checkpoint` rejects `settings: {}`. The offline suite gave 1214 passed and 14 skipped.
