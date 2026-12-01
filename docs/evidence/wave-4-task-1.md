# Wave 4 · Task 4.1 · CLI machine contract and prompt-injection fencing

Branch `fix/wave4-task1-cli-contract`, from `main` at `04fb943`. Findings H12, M15, M16, M17, M18, M22, L10 and L11, audit section 9.B items 1 to 5 and section 9.C item 4 from the [audit](../audit/evidence-atlas-audit.md), and the task 4.1 items in [docs/todo.md](../todo.md).

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Click 8.5.1, Claude Code 2.1.332 for `claude plugin validate`.

## Baseline

On `04fb943`, the offline suite gave 1462 passed and 14 skipped. The loopback suite gave 5 passed.

## Regressions first

The new tests are in `tests/test_m13_cli_contract.py` (106 cases). On unmodified `src/`, `schemas/` and skills, 98 failed and 8 passed.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| 9.B.1 | `test_problem_as_dict_carries_details_and_keeps_its_keys` | `TypeError: Problem.__init__() got an unexpected keyword argument 'details'`. |
| 9.B.1, M17 | `test_unknown_option_is_a_json_envelope_for_every_command[<command>-piped and -terminal]` (26 cases) | stderr was Click's `Usage: …` text: `JSONDecodeError: Expecting value`. `version` and `schema` did not exist (`No such command`). |
| 9.B.1 | `test_bad_option_value_and_missing_argument_name_the_parameter`, `test_unknown_command_is_a_json_envelope` | Plain-text usage errors (`JSONDecodeError`). |
| 9.B.1, M17 | `test_oserror_is_a_json_envelope_for_every_command[…]` (26 cases) | `capture`, `collect`, `read`, `show`, `check`, `cite`, `export` and `pack` printed `Error: [Errno 28] No space left on device` as text. `setup`, `doctor` and `uninstall` printed an object without `details`. |
| M16 | `test_m16_validation_error_lists_fields_and_empty_messages_do_not_crash` | A seeds `ValidationError` printed only its first line (`1 validation error for list[Seed]`) as text. |
| M17 | `test_m17_bad_pack_is_a_json_envelope[command0…5]` (`pack`, `read`, `show`, `export`, `cite`, `check`) | `Error: Evidence pack has no evidence.json: …` as text (`JSONDecodeError`). |
| 9.B.1 | `test_output_exists_carries_details` | `OUTPUT_EXISTS` had no `details` key. |
| todo: small escaped budgets | `test_token_budget_too_small_suggests_a_working_budget` | `Token budget is too small for one evidence entry` as text, with no code and no working budget. |
| 9.B.1 | `test_cursor_and_selector_errors_have_codes` | Plain-text errors, no codes. |
| 9.B.1 | `test_unexpected_exception_is_an_envelope_in_machine_mode` | A Python traceback instead of JSON. |
| H12 | `test_h12_piped_export_writes_content_not_metadata` | `export --to md` through a pipe printed `{"path": ".../evidence.md"}` and wrote `evidence.md`. |
| 9.B.5 | `test_export_json_metadata_has_path_kind_and_bytes` | `{"path": …}` only, no `kind` or `bytes`. |
| H12 | `test_export_docx_without_json_prints_the_path_in_every_mode` | A pipe printed a JSON object instead of the path. |
| M18 | `test_m18_empty_stdin_capture_exits_3`, `test_m18_size_capped_file_capture_exits_3` | Exit 0 for `empty` and `size_capped`. |
| 9.B.3 | `test_show_json_text_is_raw_and_round_trips_through_check` | `text` was `Prices &lt;rose&gt; …`, so the copied quote failed `check`. |
| 9.B.3 | `test_show_json_pages_join_to_raw_and_escaped_block` | `KeyError: 'display_text'`. |
| M15 | `test_m15_url_capture_max_bytes_matches_the_fetch_limit` | `--max-bytes 5000001` for a URL printed the truncated validation line `1 validation error for Settings` as text. |
| M22 | `test_m22_seeds_schema_matches_the_seed_model[seeds0, seeds1, seeds4, seeds6]` | The schema rejected `HTTPS://` and `Http://` and accepted an 8,193-character URL and a 4,001-character `why`. |
| L10 | `test_l10_check_refuses_a_symlinked_report` | A symlinked report was followed and verified (exit 0). |
| L10 | `test_l10_check_caps_report_size` | No cap (`_MAX_REPORT_BYTES` did not exist). |
| 9.B.5 | `test_check_reads_the_report_from_stdin` | `Path '-' does not exist.` |
| L11 | `test_l11_collect_out_existing_file_is_output_exists` | Click's `Directory '…' is a file.` as text. |
| 9.B.5 | `test_version_json_reports_package_and_format_versions`, `test_schema_prints_the_bundled_schema[…]`, `test_schema_cli_lists_every_command_option_and_exit_code` | `No such command 'version'` / `'schema'`. |
| 9.B.5 | `test_collect_dry_run_validates_and_plans_without_network` | `No such option: --dry-run`. |
| 9.B.5 | `test_capture_json_reports_flags_caps_and_warnings`, `test_collect_json_reports_flags_caps_and_warnings` | `KeyError: 'injection_suspected'`. |
| 9.C.4 | `test_index_starts_with_the_untrusted_notice` | The notice was line 17, after the topic and the table. |
| 9.C.4 | `test_read_page_reports_injection_flags` | `KeyError: 'injection_suspected'`. |
| 9.C.4 | `test_human_excerpts_are_fenced[read, show]`, `test_fence_markers_in_text_are_neutralized` | No `<<<BEGIN UNTRUSTED EVIDENCE DATA>>>` line; `fence_untrusted` did not exist. |
| todo: template rule | `test_pack_keeps_an_edited_report_template` | `eatlas pack` overwrote an edited `REPORT_TEMPLATE.md`. |
| todo: style_scan_capped | `test_manifest_warnings_list_style_scan_capped` | `warnings` was `[]`. |
| todo: cursor doc | `test_skill_schema_reference_does_not_bind_the_cursor_to_the_budget` | `references/schema.md` said to keep the same token budget. |

These passed before the fix and stay as guards (not reproduced):

- `test_usage_errors_stay_text_in_a_terminal_without_json`: plain-text errors in a terminal.
- `test_m15_file_capture_still_accepts_five_mebibytes`: file and stdin capture keep the 5 MiB bound.
- `test_m22_seeds_schema_matches_the_seed_model[seeds2, seeds3, seeds5, seeds7, seeds8, seeds9]`: `ftp://`, the 8,192-character URL, the 4,000-character `why`, and the 0, 25 and 26 seed counts already matched.

## Changes

- `errors.py`: `Problem` gains `details`, `exit_code` (5) and `envelope()`. `as_dict()` adds `details` only when set, so doctor checks keep their shape. New `InputProblem(Problem, ValueError)` with exit 2.
- `cli.py`: `_Main` (group) and `_Command` route every failure through `_report`; `_errors` is gone and `_profile_errors` only converts. `export` ignores the terminal. File and stdin capture use `exit_status`. URL `--max-bytes` above 5,000,000 is a `BadParameter`. `check` reads files with `storage.file_exists` and `O_NOFOLLOW`, or stdin, capped at 5 MiB. `collect --out` accepts any path so `directory_path(fresh=True)` reports `OUTPUT_EXISTS`. New `version`, `schema` and `collect --dry-run`; capture and collect results carry `injection_suspected`, `caps_applied` and `warnings`. `pack` passes `keep_template=True`. Plain-text `read` and `show` print fenced excerpts and an injection warning.
- `paging.py`: `display=True` mode for `show --json`; `injection_suspected` and `suspected_sources`; coded errors `UNKNOWN_SOURCE`, `UNKNOWN_BLOCK`, `INVALID_CURSOR`, `TOKEN_BUDGET_TOO_SMALL` with `details.minimum`. Raw and escaped cutting are unchanged.
- `render.py`: `evidence_warnings` (adds `style_scan_capped`), `fence_untrusted`, and the INDEX.md notice moved to the top.
- `schemas/seeds.schema.json`: case-insensitive scheme pattern, `url` 1–8,192 and `why` up to 4,000 characters, and a description of the depth-dependent seed count.
- Skills: `evidence-atlas/references/schema.md` (canonical `text`, `display_text`, flags, cursor scope without `--max-tokens`), `evidence-atlas/references/errors.md` (envelope and new codes), `eatlas-research/SKILL.md` (preview with `--dry-run`).

Decisions:

- `--json` is enough. `--format auto|json|text` was not added because `capture --format` already selects the parser.
- `details` is always present in the CLI envelope (null when empty) and absent from `as_dict()` when empty.
- URL capture keeps the true fetch limit, 5,000,000 bytes (`fetch.FetchLimits.max_bytes`, repeated in `crawl.Settings`). File and stdin keep 5,242,880 (`models.MAX_BYTES`), so file packs and the determinism manifest keep their bytes. The help text states both.
- Machine mode for errors follows the same rule as for results: `--json`, or stdout not a terminal.
- `show --json` shares the `escaped` cursor scope with plain-text `show` because its pages are cut at the same boundaries.

## Existing tests changed for intended contract changes

- `tests/test_m1_capture.py`: the `capture` helper expects exit 3 for outcomes other than `ok`; `test_show_resolves_selected_block_with_safe_excerpt` checks raw `text` and escaped `display_text`; `test_export_returns_deterministic_pack_bytes` expects content without `--json` and `{path, kind, bytes}` with it.
- `tests/test_m10_paging.py`: the fixture packs expect exit 3 for `empty.txt`; `_walk` ignores the new page keys and compares the first sentence of error messages; `test_h10_show_json_round_trip_reassembles_one_escape` reads `display_text` (budget 140, since both fields count) and also checks the raw join; `test_h10_human_read_lines_are_defanged` skips the fence lines.
- `tests/test_m1_docx.py` and `tests/test_m11_docx.py`: `export --to docx` without `--json` prints the path as text.
- `tests/test_m4_determinism.py`: `empty.txt` exits 3.
- `docs/assets/demo-transcript.txt`: regenerated with `uv run --locked python bench/demo.py`; the only change is the two fence lines around the `show` excerpt (`tests/test_m4_bench_demo.py` compares it with a fresh recording).

## Determinism

`tools/determinism_manifest.py` on this branch compared with a `git archive origin/main` copy, both with the locked environment: the same 24 cases and file sets. Two differences, both intended:

- `INDEX.md` has a new SHA-256 in all 24 cases and the same size. The `**Untrusted content.**` line moved from the end to just after the title.
- `empty.txt` exit code 0 → 3 (M18). The determinism tool prints `capture into run-007 exited 3: (no stderr)` for it.

`evidence.json`, `evidence.md`, `MANIFEST.json`, `sources/S1.md`, `REPORT_TEMPLATE.md` and `links.json` are unchanged in every case. No fixture has a `style_scan_capped` diagnostic, so no manifest changed. Existing packs on disk keep their old `INDEX.md` until rebuilt, so `doctor` reports `RUN_DERIVED_DRIFT` for them and `doctor --fix` or `eatlas pack` rebuilds it.

## Gates

All from the worktree root:

```sh
uv lock --check                                    # OK
uv run --locked ruff check .                       # All checks passed
uv run --locked ruff format --check .              # 148 files already formatted
uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider   # 1569 passed, 14 skipped (1462 + 106 new + 1 docs-link case for this note)
uv run --locked pytest -q -W error -p no:cacheprovider tests/test_m2_collect.py           # 5 passed
python3 tools/check_release_lock.py                # OK (36 pins)
python3 tools/skill_scan.py --format text          # 16 files, 0 findings, PASS
uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d41.json"   # 24 cases, compared above
uv build --out-dir "$TMPDIR/dist41" && python3 tools/check_artifacts.py "$TMPDIR/dist41"  # PASS
git diff --check                                   # clean
claude plugin validate .                           # Validation passed
```

`eatlas schema seeds` was also run from the unpacked wheel; it returned the bundled `evidence_atlas/schemas/seeds.schema.json`, byte-identical to `schemas/seeds.schema.json`. `pyproject.toml` already force-includes `schemas/`, so packaging did not change.

## Not tested

- Windows and Linux: only macOS ran locally. `O_NOFOLLOW` is absent on Windows, where `storage.file_exists` alone refuses reparse points; the symlink test is skipped there.
- A real interrupt (`INTERRUPTED`) and a real `EPIPE` on a closed pipe were not exercised.
- `collect --dry-run` against real DNS: by design it does none.
- No independent review yet.

## Review

The read-only `semantic_reviewer` returned **APPROVE** with no blocking findings.
- **Error output:** a probe ran 13 subcommands against 242 failure cases, covering bad options and values, missing arguments, nonexistent and unreadable runs, read-only paths, and `KeyboardInterrupt`, `RuntimeError`, `MemoryError` and `RecursionError` injection. Every case wrote exactly one envelope on stderr with no traceback. A real SIGINT gave `INTERRUPTED` and exit 1.
- **Exit codes:** none changed against `main`, apart from the intended change for capture.
- **Fences:** no attempt to forge or bypass the fence markers worked, including lookalikes, separators and entities.
- **`collect --dry-run`:** under a sandbox with no network and no writes it still returned the plan, and an audit hook saw no network or write events.
- **Report limits:** 5 MiB and larger stdin, symlinks, FIFOs and `/dev/stdin` were all handled correctly.
- **`show --json`:** walks at budgets from 1 to 4,000 joined correctly.
- **`eatlas schema`:** output from an installed wheel is byte-identical to the bundled schema files.

Notes applied by the coordinator, with regression tests that failed first:
- `COMMAND_FAILED` is now listed in `ERROR_CODES`, so it appears in `eatlas schema cli` (`test_review_schema_cli_lists_command_failed`).
- `collect --dry-run` without `--topic` no longer asks for `--out` (`test_review_dry_run_without_topic_names_only_topic`).
- The human dry-run line counts distinct seeds (`test_review_dry_run_human_line_counts_distinct_seeds`).
- The doctor half of M16: `doctor._first_line` replaces the four `str(exc).splitlines()[0]` calls, which raised `IndexError` on an empty message (`test_review_doctor_tolerates_empty_exception_messages`).
- `docs/security-model.md` no longer claims that envelopes never quote input. It now states what they echo.
- The CHANGELOG now covers the contract changes and the `RUN_DERIVED_DRIFT` that existing packs report until they are rebuilt.

Also updated: the `cli.py`, `errors.py`, `paging.py` and `render.py` rows in `docs/architecture.md`, the test table in `docs/development.md`, and the evidence index. The offline suite gave 1573 passed and 14 skipped.

## CI follow-up: determinism-compare

The first CI run failed `determinism-compare` on all 12 lanes with `BAD case=empty.txt: exit code 3`. The packs were byte-identical across lanes. The comparer, however, treats any nonzero exit as a capture failure, and `empty.txt` now exits 3 on purpose (M18).

`tools/determinism_manifest.py` now records `expected_exit` for cases that are meant to end nonzero (`EXPECTED_EXIT = {"empty.txt": 3}`). `tools/determinism_compare.py` accepts `exit_code == expected_exit`, defaulting to 0, and it also validates the field.

Three new tests:
- `test_an_expected_nonzero_exit_on_every_lane_passes` and `test_an_exit_that_differs_from_the_expected_one_fails` failed before the change.
- `test_the_manifest_declares_the_empty_fixture_exit` checks the manifest side.

The existing `test_every_lane_failing_the_same_way_is_not_a_pass` still passes: an undeclared exit 3 on every lane is still a failure.
