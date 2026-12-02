# Bug hunt 2026-12, group G4: MCP, CLI and profile

Findings C2, C5, C6 and B7 from the [December 2026 bug hunt](../audit/bug-hunt-2026-12.md). Branch `fix/bughunt-mcp-cli-profile` from `origin/main` at `e02b733`.

Environment: CPython 3.13.14, macOS 27.2.1 arm64 (Apple silicon, APFS), uv 0.12.5. Every command ran from the worktree root with `uv run --locked`. Nothing used the network beyond loopback.

## Findings and observed failures

Each regression test was written first and run on unmodified code. "Fixed" means the test failed before the change and passes after it.

| Finding | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| C2 whole-number floats refused | `tests/test_mcp_server.py::test_whole_number_floats_are_integers_and_reach_tools_as_int` | `"code": "INVALID_ARGUMENTS", "message": "max_tokens must be an integer, not number"` | Fixed |
| C5 falsy non-object prompt arguments | `tests/test_mcp_server.py::test_prompts_get_rejects_every_non_object_arguments` | `KeyError: 'error'` at `reply["error"]["code"] == -32602` for `arguments: []` | Fixed |
| C6 CLI JSON with a lone surrogate | `tests/test_mcp_server.py::test_cli_cite_with_a_lone_surrogate_matches_mcp` | `assert 2 == 4`, stderr `"code": "INVALID_INPUT", "message": "'utf-8' codec can't encode character '\\udcff' …surrogates not allowed"` | Fixed |
| C6 file title that is not UTF-8 | `tests/test_mcp_server.py::test_capture_title_of_a_file_name_that_is_not_utf8` | `AssertionError: assert 'n\udcffme.txt' == 'n�me.txt'` | Fixed |
| B7 unreadable run folder | `tests/test_uninstall.py::test_an_unreadable_run_folder_is_reported_and_kept` | `doctor --json` exit 5 with only `{"code": "PATH_UNAVAILABLE", "message": "[Errno 13] Permission denied: …"}` | Fixed |

## Changes

- **C2** (`mcp_server.py`): `_is_type("integer")` accepts a float whose `is_integer()` is true, which excludes NaN, infinity and `2.5`; booleans stay excluded. `_same` compares two numbers by value, so `depth: 1.0` matches `enum: [0, 1, 2]`, and still never equates `true` with `1`. After validation, `call_tool` converts those floats to `int` (`_whole`, guided by the input schema), so the handlers receive exactly what the CLI passes. The test drives `eatlas_read` (`max_tokens: 2000.0`) and `eatlas_collect` dry run (`depth: 1.0`; `eatlas_read` has no `depth`) through `Server.handle`, the JSON-RPC dispatch used by the in-process MCP tests.
- **C5** (`mcp_server.py`): `prompts/get` treats only a missing or `null` `arguments` as `{}`; every other non-object is `-32602`.
- **C6** (`cli.py`, `capture.py`): `_write_json` retries with `ensure_ascii=True` on `UnicodeEncodeError`, the same fallback as `mcp_server._encode`, so CLI and MCP give the same `not_found` result and the CLI keeps its exit 4. The text path of `cite` prints no input and was tested not to crash. `capture_source` replaces lone surrogates in the title with U+FFFD (the `errors="replace"` result), which covers the CLI and MCP file capture paths in one place. `PARSER_VERSION` is unchanged: titles that were valid before are unchanged, and the others used to fail.
- **B7** (`doctor.py`, `uninstall.py`): `_state_entries` reports an `OSError` for one entry as that entry's `filesystem_problem` check (`PATH_UNAVAILABLE` for a permission error) and goes on. `uninstall` keeps an unreadable run with the reason `cannot be read; left in place`. Beyond the report's fix line: `_collect_directories` treats a folder it cannot list as not empty (it raised before), and `_plan_folder` keeps a run or quarantine entry whole when any folder inside it cannot be listed. Without that second change, `--purge` would have deleted the readable files of such a run and left the rest, which the test also covers. Uninstall never plans to remove a folder it cannot list, or a run whose canonical files (`run.json`, `evidence.json`) it cannot read. With `--purge`, an unreadable file elsewhere inside an otherwise valid run is still removed, as on `main`, because moving a file needs no read permission. The staging and manifest steps are untouched.

Handbook: [cli-and-mcp.md](../cli-and-mcp.md) now describes the integer rule, the `prompts/get` arguments rule, the ASCII fallback, the U+FFFD title, the new uninstall reason and the doctor `PATH_UNAVAILABLE` entry case.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages, pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 160 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1690 passed, 20 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/skill_scan.py --format text` | findings: 0, result: PASS |
| `git diff origin/main --check` | no output, pass |

The 20 skips are the usual macOS skips (no PowerShell, Windows-only junction cases, no agent-host tests) plus the non-UTF-8 file name case of the C6 title test.

## Not tested

- Creating a file whose name is not valid UTF-8: APFS refuses it (`[Errno 92] Illegal byte sequence`), so that half of `test_capture_title_of_a_file_name_that_is_not_utf8` skipped here; the title function itself was tested. Linux CI runs the file-name half.
- The B7 test skips on Windows and as root, where mode 000 does not block access. No Windows ACL denial was tried.
- The C6 subprocess half (raw `b"rose \xff"` in argv) runs only on POSIX; Windows argv is UTF-16, so the CliRunner half covers it there.

## Review round 1 fixes

An independent review found two blockers and asked for two more fixes. Each new test was run on the code before its fix.

| Item | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| 1. The non-UTF-8 file was created outside the home folder, so the MCP half failed on Linux with `UNSAFE_PATH` | `tests/test_mcp_server.py::test_capture_title_of_a_file_name_that_is_not_utf8` | It skips on macOS (APFS), so it could not fail here. The file is now created under the `profile` home, and the test also checks the MCP title. With the name temporarily changed to a valid one (`n\xef\xbf\xbdme.txt`), the part after the skip passed on macOS, including the MCP capture | Fixed |
| 2. The B7 wording in this note was too broad | (wording) | The note said nothing unreadable is planned for removal, but `--purge` still removes an unreadable file inside an otherwise valid run, as on `main` | Fixed above |
| 3. `runs/` itself at mode 000 | `tests/test_uninstall.py::test_an_unreadable_runs_folder_is_reported_and_kept` | `doctor --json`: `KeyError: 'status'` (only a `PATH_UNAVAILABLE` envelope). After the doctor fix, `uninstall`: exit 5, `"code": "PATH_UNAVAILABLE"` | Fixed |
| 4a. MCP `fuzzy: NaN` and other non-finite numbers | `tests/test_mcp_server.py::test_non_finite_numbers_are_invalid_arguments` | `assert 'INVALID_INPUT' == 'INVALID_ARGUMENTS'` for `nan` | Fixed |
| 4b. CLI `--fuzzy nan`, to stay equal to MCP | `tests/test_mcp_server.py::test_cli_fuzzy_nan_is_an_argument_error_like_mcp` | `assert 'INVALID_INPUT' == 'INVALID_ARGUMENTS'`: `click.FloatRange` lets NaN through | Fixed |

Changes:

- **Item 3** (`doctor.py`, `uninstall.py`): `_state_entries` turns an `OSError` from listing `runs/` or the cache into one `PATH_UNAVAILABLE` check for that folder (`_unavailable`), and the rest of doctor still runs. Uninstall lists `runs/` and the quarantine through `_listed`, which keeps a folder it cannot list with the reason `cannot be read; left in place`. Nothing in that folder is planned, and the folder is reported once.
- **Item 4** (`mcp_server.py`, `cli.py`): `validate` refuses a float that is not finite before the bound checks, with the message `<name> must be a finite number`. This is `INVALID_ARGUMENTS` with `param`. A JSON `1e400` parses as infinity and is refused the same way, and a huge int such as `10**400` is still refused by `maximum`, with no `OverflowError`. `fuzzy` is the only numeric float input in MCP and the CLI. The CLI `--fuzzy` callback refuses NaN as a Click usage error. Infinity was already outside `FloatRange(0, 1)`.

| Command | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages, pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 160 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1693 passed, 20 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/skill_scan.py --format text` | findings: 0, result: PASS |
| `git diff origin/main --check` | no output, pass |

The skips are the same 20 as above. Not tested here: the Linux file-name half of the C6 test still skips on macOS, so CI ubuntu is the first real run of it, and the runs-folder test skips on Windows and as root.
