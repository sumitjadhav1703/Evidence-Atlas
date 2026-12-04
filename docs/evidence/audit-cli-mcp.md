# Audit fixes: CLI, MCP and profile

Findings A2-1, A1-2, A3-4, A3-6, A2-3, A1-5, A1-4, A1-6 and A1-7 from the December 2026 audit of the CLI, the MCP server and the profile commands. Branch `fix/audit-cli-mcp` from `origin/main` at `93faf33`.

Environment: CPython 3.13.14, macOS 27.2 arm64 (Apple silicon, APFS), uv with the locked environment (urllib3 2.8.0, trafilatura 2.3.1, Click 8.5.1). Every command ran from the worktree root with `uv run --locked`. Manual CLI runs set `HOME`, `XDG_DATA_HOME`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`, `XDG_STATE_HOME`, `APPDATA` and `LOCALAPPDATA` to folders in a scratch directory. Nothing used the network beyond loopback.

## Findings and observed failures

Each regression test was written first and run on unmodified code. "Fixed" means the test failed before the change and passes after it.

| Finding | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| A2-1 MCP `out` in agent configuration folders | `tests/test_mcp_server.py::test_new_out_paths_refuse_agent_and_tool_config_folders` (native, Linux-style `.local/share` and Windows-style `AppData/Local` layouts) | `assert False is True`: `eatlas_capture` with `out` `~/.claude/rules/x` succeeded in all three layouts | Fixed |
| A1-2 PySocks `DependencyWarning` on stderr | `tests/test_m13_cli_contract.py::test_a1_2_optional_dependency_warning_keeps_stderr_one_json_object` | `json.decoder.JSONDecodeError`: stderr began with `urllib3/contrib/socks.py:…: DependencyWarning: SOCKS support in urllib3 requires …` before the envelope | Fixed |
| A3-4 `Sentinel.UNSET` defaults | `tests/test_m13_cli_contract.py::test_a3_4_schema_cli_has_no_click_sentinel_defaults` | `assert "Sentinel" not in output` failed; 46 options had `"default": "Sentinel.UNSET"` | Fixed |
| A3-6 empty `cite` quote | `tests/test_mcp_server.py::test_empty_cite_quote_is_invalid_arguments_in_cli_and_mcp` | `assert 4 == 2`: the CLI returned `not_found` while MCP returned `INVALID_ARGUMENTS` | Fixed |
| A2-3 terminal controls in paths | `tests/test_uninstall.py::test_a2_3_human_output_escapes_terminal_controls_in_paths` | `assert '\x1b' not in 'create /pri…'`: `setup --dry-run` echoed the raw ESC/OSC home path | Fixed |
| A1-5 launcher exec bit | `tests/test_setup_agents.py::test_a1_5_skill_scripts_stay_executable_for_their_owner` | `assert 384 == 448`: `scripts/run.sh` was 0600 | Fixed |
| A1-4, A1-6, A1-7 messages | `tests/test_uninstall.py::test_a1_4_6_7_human_messages_for_preview_fresh_doctor_and_empty_uninstall` | `assert 'create /priv…install-manifest.json' == 'Preview. Nothing was changed.'` | Fixed |

## Changes

- **A2-1** (`mcp_server.py`): `_run_path` calls `_config_folder` for a new `out` that is not a run ID. It refuses with `UNSAFE_PATH` and `details: {"param": "out"}` a path whose components below the resolved home include one that starts with `.`, a path inside a config or skills folder from `setup._AGENT_ROOTS`, or a path inside the resolved `APPDATA` or `LOCALAPPDATA`. Paths inside `Profile.runs` (not the folder itself) are exempt, so `~/.local/share/evidence-atlas/runs/x` on Linux and the `LOCALAPPDATA` runs folder on Windows still work. The `..`, relative and outside-home refusals are unchanged, and so is CLI `--out`. The check also covers `eatlas_collect` dry runs.
- **A1-2** (`cli.py`): the `main` group callback, which runs before every subcommand including `mcp`, installs `warnings.filterwarnings("ignore", "SOCKS support in urllib3 requires", module=r"urllib3\.contrib\.socks")`. It matches by module and message instead of `urllib3.exceptions.DependencyWarning`, because importing urllib3 costs about 57 ms on every command. Checked by hand against the real `urllib3/contrib/socks.py`: before the change, a failing `capture --json` that imported it printed the warning line before the envelope; after, stderr held only the envelope.
- **A3-4** (`cli.py`): `_param_spec` maps `click.core.UNSET` to `false` for flags and `null` otherwise. On a Click without `UNSET`, the comparison is with `None` and gives the same result.
- **A3-6** (`cli.py`): `cite` raises `_bad_parameter("quote", …)` for `""`, matching the MCP schema's `minLength: 1`. A whitespace-only quote stays `not_found` in both, as before.
- **A2-3** (`cli.py`, `render.py`): `render.CONTROL_CHARACTERS` holds the C0, C1, line-separator and bidi set that `escape_markdown` already used. `cli._shown` turns each such character into its Python escape (`\x1b`, `‮`). It is used for paths and messages in human `setup`, `doctor` and `uninstall` output. JSON keeps raw paths.
- **A1-5** (`setup.py`, `doctor.py`): `setup.keep_script_runnable` sets mode 0700 on a file whose parent folder is `scripts`, on POSIX only. Setup calls it after writing a skill file, and `doctor --fix` calls it after restoring one. Drift detection compares bytes only, so the mode never shows as drift.
- **A1-4, A1-6, A1-7** (`cli.py`): human output only. `setup --dry-run` prints `Preview. Nothing was changed.` first and `Preview. Nothing was changed. Run eatlas setup --yes to apply.` last. `doctor` prints a check's `path` on an indented line when the message does not contain it, and replaces `Run eatlas doctor --fix.` with `No install manifest found. Run eatlas setup --yes.` when the manifest file is absent. `uninstall` prints `Nothing to remove.` instead of an empty `Removed:` or `Would remove:` heading.

Handbook: [cli-and-mcp.md](../cli-and-mcp.md) (MCP paths, cite, setup, doctor and uninstall human output, launcher mode) and [security-model.md](../security-model.md) (the `out` rule and the remaining gap).

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages, pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 167 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1940 passed, 20 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/skill_scan.py --format text` | findings: 0, result: PASS |
| `git diff origin/main --check` | no output, pass |

The 20 skips are the usual macOS skips (no PowerShell, Windows-only junction cases, no agent-host tests, and the non-UTF-8 file name case that APFS refuses). None of the new tests skip on macOS; the A2-3 and A1-5 tests skip on Windows.

## Not tested

- A real trafilatura 2.4.0 environment: the lock has trafilatura 2.3.1, and no network was used to fetch a newer one. The test emits the same warning text from a module named `urllib3.contrib.socks`; the real urllib3 2.8.0 module was also imported by hand with the filter in place.
- A2-1 on real Windows: the Windows layout is simulated on macOS with `APPDATA` and `LOCALAPPDATA` under the test home and a profile whose data folder is `AppData/Local/evidence-atlas`. Windows Known Folder paths that differ from these variables are not checked.
- A2-3 on Windows: NTFS file names cannot hold C0 controls, so the test skips there.
- Human output of other commands that print a path the user typed (`capture`, `collect`, `export`) is not escaped; it was outside this finding.

## Review round 1

The independent reviewer found one blocker. On Windows, `storage._resolve` keeps each path part as typed, so the 8.3 alias `CLAUDE~1\rules\x` (for `.claude`) and `APPDAT~1\Roaming\x` passed `_config_folder`. A `PureWindowsPath` copy of the logic showed both allowed.

Fix: `_config_folder` refuses any part that contains `~` followed by a digit, and strips trailing dots and spaces from each part before the dot-folder and root comparisons, as Windows does when it opens a path. The rule applies on every platform, so it is tested on macOS. A POSIX folder named like `notes~1` under the home is refused too; a run ID or another folder name works.

- Failing first: `test_new_out_paths_refuse_agent_and_tool_config_folders` with `CLAUDE~1/rules/x`, `APPDAT~1/Roaming/x` and `AppData. /Roaming/x` failed in all three layouts before the change.
- After: `tests/test_mcp_server.py` 43 passed, 1 skipped.
- A `PureWindowsPath` simulation refuses `CLAUDE~1\rules\x`, `APPDAT~1\Roaming\x`, `appdata\ROAMING\x`, `AppData. \Roaming\x` and `AppData\Roaming \x`, and allows `research\run1` and `Documents\notes`.
- Still not run on real Windows.
