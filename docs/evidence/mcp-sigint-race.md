# MCP server: SIGINT lost-wakeup race

Branch `fix/mcp-sigint-race`, from `main` at `ad0d6dc`. Environment: macOS 27.2.1 (arm64), CPython 3.13.14, uv 0.12.5.

## Problem

CI for PR #29 failed `tests/test_mcp_server.py::test_sigint_from_the_host_is_a_clean_shutdown` on `test (ubuntu-latest, 3.13)` with `subprocess.TimeoutExpired: ... timed out after 30 seconds`. PR #29 changes only docs, so the race is in `eatlas mcp` as merged in #28.

A local loop reproduced it. Each iteration started the server, sent `initialize` and `notifications/initialized`, then SIGINT. 3 of 200 runs hung, and stderr was empty.

A `faulthandler` dump of a hung server showed `serve` blocked in `reader.readline` (`mcp_server.py`). CPython runs signal handlers only between bytecodes. A SIGINT that lands after a message is handled and before the next blocking `read()` starts only sets the pending flag. `readline()` then blocks until more input arrives, so `KeyboardInterrupt` is never raised. A real host whose SIGINT hits the same window would also leave the server running.

## Fix

On POSIX, `run_stdio` reads standard input through `_PollingReader`, which waits in `select()` for at most `_POLL_SECONDS` (0.5 s) before each `os.read`. Each timeout returns control to the interpreter, which then raises the pending `KeyboardInterrupt`. `readline(limit)` keeps the `BufferedReader.readline` semantics that `serve` relies on.

Windows is unchanged, because `select()` does not accept pipes there and hosts on Windows close stdin. The SIGINT test already skips on Windows.

## Regressions first

| Test | Before the fix |
| --- | --- |
| `test_stdin_reader_never_blocks_without_a_timeout` | `AttributeError: ... has no attribute '_POLL_SECONDS'` |
| `test_stdin_reader_matches_buffered_readline[1, 5, 9, 64, 65536]` | `AttributeError: module 'evidence_atlas.mcp_server' has no attribute '_PollingReader'` |

The race cannot be triggered deterministically from Python. The first test therefore pins the property that removes it: every wait has a finite timeout.

## Results

| Command | Result |
| --- | --- |
| SIGINT stress loop (server start, `initialize`, `notifications/initialized`, SIGINT, wait 10 s) | Before: 3 of 200 hung. After: 0 of 600 hung, all exit 0 |
| `uv run --locked pytest -q -W error tests/test_mcp_server.py` | 34 passed |

The full gate results are in the PR description.

## Not tested

Windows hosts, and real agent hosts sending SIGINT.
