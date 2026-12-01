# Wave 4 · Task 4.2a · Standard-library MCP server (`eatlas mcp`)

Branch `fix/wave4-task2a-mcp`, from `main` at `f609af6`. Audit section 9.A (tools, resources, `_meta` untrusted annotations, unified error envelope, opt-in registration) and section 14 (rich `tools/list` schemas, one paired prompt per tool plus workflow prompts, `eatlas_get_tool_prompt`, `call_template` and `prompt_ref` errors, `dry_run` preflight) of the [audit](../audit/evidence-atlas-audit.md), and [ADR 0003](../adr/0003-stdlib-mcp-server.md). Skills, plugins and launchers (task 4.2b) are a separate branch and are not touched here.

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Click 8.5.1, jsonschema 4.26.0 (dev group), Claude Code 2.1.332 for `claude plugin validate`. Protocol shapes follow the MCP specification revision 2025-11-25 (fetched from modelcontextprotocol.io during the task); the latest revision, 2026-07-28, drops the `initialize` handshake and is not implemented.

## Baseline

On `f609af6`, the offline suite gave 1599 passed and 14 skipped. The loopback suite gave 5 passed.

## Regressions first

The new tests are in `tests/test_mcp_server.py` (26 cases; 24 were written before any production change). On unmodified `src/`, 11 failed, 12 errored and 1 passed: `python -m evidence_atlas mcp` printed `Error: No such command 'mcp'.` and exited 2, so every subprocess session failed its first `initialize`, and `import evidence_atlas.mcp_server` raised `ModuleNotFoundError`. The one pass was `test_version_startup_does_not_import_the_mcp_module`, which holds trivially before the module exists and stays as a guard. `test_stray_library_output_goes_to_stderr_not_the_protocol_stream` and `test_sigint_from_the_host_is_a_clean_shutdown` were added after the first implementation; the second one drove the `KeyboardInterrupt` handling in `run_stdio`, after the Claude Code documentation showed that hosts stop stdio servers with `SIGINT`.

| Requirement | Tests |
| --- | --- |
| `eatlas mcp` exists; `schema cli` describes it | `test_mcp_is_a_listed_cli_command_and_schema_cli_describes_it` |
| `initialize`, version negotiation, `ping` before initialize, second initialize refused | `test_initialize_handshake_and_version_negotiation`, `test_initialize_requires_a_protocol_version` |
| EOF and SIGINT shutdown, exit 0 | `test_eof_shuts_the_server_down_cleanly` (also a final line without `\n`), `test_sigint_from_the_host_is_a_clean_shutdown` |
| Strict `tools/list` (additionalProperties false at every level, outputSchema, annotations, PURPOSE / WHEN TO USE / REQUIRED FORMAT / RECOVERY RULE, valid examples, bounds), no `eatlas_job_status` | `test_tools_list_schemas_are_strict` (checks every schema with `Draft202012Validator.check_schema`) |
| `prompts/list` 1:1 with tools plus `prompt_research_workflow` and `prompt_verify_report`; `prompts/get`; fallback tool returns the same text | `test_prompts_pair_every_tool_and_match_the_fallback_tool` |
| `tools/call` success: capture (inline text, inline HTML, file), read, show (raw text round-trips through check), check (inline, fuzzy), cite, export md/json/docx, doctor; every `structuredContent` validates against its `outputSchema` | `test_tool_calls_round_trip_capture_read_show_check_cite_export_doctor`, `test_capture_html_and_file_and_injection_flag` |
| Invalid arguments: `isError`, `INVALID_ARGUMENTS`, `details.call_template` valid against the input schema, `details.prompt_ref` (23 bad calls across all nine tools) | `test_invalid_arguments_return_a_call_template_and_prompt_ref` |
| CLI envelopes for tool failures (`UNKNOWN_SOURCE`, `OUTPUT_EXISTS`, `INVALID_INPUT`, `UNSAFE_PATH` outside home, relative path, `TOKEN_BUDGET_TOO_SMALL`, `REPORT_TOO_LARGE`) | `test_tool_failures_use_the_cli_envelope` |
| Unknown tool (`-32602` with `UNKNOWN_TOOL` data), unknown method, `server/discover` | `test_unknown_tool_and_unknown_method_are_protocol_errors` |
| Links refused by tools | `test_symlinked_run_is_refused_by_tools` (POSIX) |
| Resources list, templates, read; `_meta` on result and contents | `test_resources_list_templates_and_read` |
| Traversal refused (`..`, `%2e%2e`, `%2f`, `//`, `C:`, backslash, query, fragment, other scheme, case, `evidence.json`, `S0`, hidden names, newline), missing files `-32002` | `test_resource_traversal_and_unknown_names_are_rejected` |
| Symlinked run folder and symlinked `INDEX.md` refused with `UNSAFE_PATH`, not listed, file content never returned | `test_resource_symlinks_are_refused_and_not_listed` (POSIX) |
| stdout only JSON-RPC (18 malformed inputs: bad JSON, invalid UTF-8, batches, bad ids, missing `jsonrpc`, array params, notifications, client responses, blank lines, `NaN`, 100,000-deep nesting, CRLF) | `test_stdout_carries_only_json_rpc_lines` |
| Library writes to `print` and to fd 1 reach stderr | `test_stray_library_output_goes_to_stderr_not_the_protocol_stream` |
| Oversize line (8 MiB + 1) refused, server keeps serving | `test_oversize_message_is_rejected_and_the_server_keeps_serving`, `test_in_process_serve_handles_crlf_eof_and_size` |
| `collect` dry run with `socket.getaddrinfo`, `socket.socket.connect`, `socket.create_connection`, `Fetcher.__aenter__` and `GuardedResolver.resolve` forbidden; equals `collect --dry-run --json`; no folder created | `test_collect_dry_run_plans_without_network_and_matches_the_cli` |
| Refusal beyond today's presets: `max_urls` 41 (`INVALID_ARGUMENTS`, `param` `max_urls`), depth 0 with 20 URLs (`INVALID_INPUT`, `Depth 0 permits at most 8 seeds and 8 URLs`), 26 seeds | `test_collect_refuses_collections_beyond_todays_presets` |
| Real collect and URL capture through `crawl.collect` with a scripted request function (no sockets); results equal the CLI | `test_collect_and_url_capture_use_the_guarded_fetch_path_and_match_the_cli` |
| CLI equivalence: capture, read (three selections and the next cursor), show, check (inline and path, fuzzy), cite (hit and miss), export | `test_results_equal_the_cli_json_outputs` |
| Lazy import, light module | `test_version_startup_does_not_import_the_mcp_module`, `test_mcp_module_import_stays_light` (no `aiohttp`, `lxml`, `trafilatura`, `docx` or `pydantic` on import) |

Subprocess tests run `python -m evidence_atlas mcp` with `HOME`, `USERPROFILE`, the `XDG_*` folders, `APPDATA` and `LOCALAPPDATA` pointing inside a temporary home folder, set with `monkeypatch` for that test only, and `EATLAS_FIXED_CLOCK` fixed. No test makes a real network request.

## Changes

- New `src/evidence_atlas/mcp_server.py`: framing (`serve`, `_parse`, `_encode`), the session (`Server`), a JSON Schema subset validator (`validate`), nine tools (`TOOLS`, `call_tool`), prompts (`PROMPTS`, `tool_prompt`), resources (`_list_resources`, `_read_resource`) and `run_stdio`, which points fd 1 at stderr while it runs and writes protocol messages to a duplicate of the original stdout.
- `src/evidence_atlas/cli.py`: the `mcp` subcommand. Inline command logic moved into helpers that the CLI and the server share, with the same behavior: `_capture_bytes` (file and stdin capture), `_url_capture_settings`, `_run_collection`, `_collect_settings`, `_collect_result`, `_report_text` and `_export_content`. `_bad_parameter` returns an `INVALID_ARGUMENTS` problem when no Click parameter of that name is active. `_cli_spec` skips `mcp` under `commands` and describes it under a new `mcp` key, because `tests/test_m13_cli_contract.py::test_schema_cli_lists_every_command_option_and_exit_code` requires every listed command to have `--json`.
- Handbook: [cli-and-mcp.md](../cli-and-mcp.md#mcp-server-eatlas-mcp) (the MCP contract, path rule, errors, prompts, resources, manual registration and what is still planned), [data-flow.md](../data-flow.md#5-eatlas-mcp), [architecture.md](../architecture.md) (module row and diagram node), [security-model.md](../security-model.md#mcp-clients-and-tool-calls), [ADR 0003](../adr/0003-stdlib-mcp-server.md) (Accepted), [roadmap.md](../roadmap.md#local-mcp-server) and the [development.md](../development.md#test-suite) test table.

Decisions:

- **Protocol revision.** The `initialize`-based revisions 2024-11-05 to 2025-11-25, which current hosts use. Unknown requested versions get 2025-11-25. `server/discover` (2026-07-28) is `-32601`, which dual-era clients treat as a legacy server. Batches are refused with `-32600` (removed from the protocol in 2025-06-18).
- **Path rule.** A run ID (`^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$`) is a folder in `Profile.current().runs`. Anything else must be absolute and resolve inside `Profile.home` through `storage.directory_path`, which refuses links. Relative paths are refused because the server's working directory belongs to the host. This is stricter than the CLI, which accepts any path: the caller is a model that may follow injected instructions.
- **Tool errors versus protocol errors.** Argument problems are tool results (`isError: true`) so the model sees `call_template` and can retry, as revision 2025-11-25 recommends. An unknown tool stays a JSON-RPC `-32602`, as the specification's example shows, with an envelope listing the tools in `data`.
- **Output schemas.** Each `outputSchema` is `{"type": "object", "anyOf": [<success>, <error envelope>]}`, so a client that validates `structuredContent` also on `isError` results accepts the envelope.
- **`structuredContent`.** Equal to the CLI `--json` result, with `untrusted: true` added where the result comes from captured content. Tests compare the two with `untrusted` removed.
- **Text content.** `eatlas_read` and `eatlas_show` return the page escaped and fenced like plain-text `read` and `show`, not raw JSON, so raw captured text reaches the model only in `structuredContent`. Other tools return their JSON.
- **`eatlas_doctor` annotations.** MCP annotations are fixed per tool, so `readOnlyHint` is false even though `fix: false` only reads. The description says so.
- **No auto-registration.** Registration snippets for Claude Code, Cursor and Codex are documented only and marked opt-in; `setup` is unchanged.

## Results

| Gate | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages, no change. |
| `uv run --locked ruff check .` | All checks passed. |
| `uv run --locked ruff format --check .` | 152 files already formatted. |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1626 passed, 14 skipped (baseline 1599 passed, 14 skipped; +26 MCP cases, +1 docs-link case for this note). |
| `uv run --locked pytest -q -W error -p no:cacheprovider tests/test_m2_collect.py` | 5 passed. |
| `python3 tools/check_release_lock.py` | OK, 36 pins. |
| `python3 tools/skill_scan.py --format text` | 0 findings, PASS. |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d42a.json"`, and the same from a `git archive origin/main` copy | 24 cases each; `cmp` found the two files identical. |
| `uv build --out-dir "$TMPDIR/dist42a" && python3 tools/check_artifacts.py "$TMPDIR/dist42a"` | PASS. The wheel contains `evidence_atlas/mcp_server.py` (76,247 bytes). |
| `git diff --check` | Clean. |
| `claude plugin validate .` | Validation passed. |

Skips are the existing 14 (agent host tests without `EATLAS_HOST_TESTS`, PowerShell, Windows-only junction cases and similar). On Windows, `test_symlinked_run_is_refused_by_tools`, `test_resource_symlinks_are_refused_and_not_listed` and `test_sigint_from_the_host_is_a_clean_shutdown` will skip.

### Startup

`eatlas --version`, 40 alternating runs each, from two `git archive` copies with their own locked virtual environments: this branch median 57.3 ms (min 56.3), `main` median 57.3 ms (min 55.9). `python -X importtime -c "import evidence_atlas.cli"`, median of 10: 27.9 ms on this branch, 27.3 ms on `main`. `-X importtime` of `eatlas --version` lists only `evidence_atlas` and `evidence_atlas.cli` on both, so `mcp_server` is imported only by `eatlas mcp` and `eatlas schema cli`.

## Not tested

- Real agent hosts. No host was connected to `eatlas mcp`; the Claude Code, Cursor and Codex registration snippets follow each host's documentation and were not run.
- Windows. Binary stdio (`msvcrt.setmode`), the fd 1 redirect with `os.dup2` and path containment on Windows are untested here; CI's Windows lanes run the suite but not a Windows host session.
- Real network fetches through the server. URL capture and collection were driven through `crawl.collect` with a scripted request function; the loopback suite covers the fetcher itself.
- Protocol revisions other than the negotiated echo: no client of 2024-11-05 or 2025-03-26 was exercised against the 2025-06-18 fields (`outputSchema`, `structuredContent`, `title`).

## Open risks

- The host must ask the user before tool calls; annotations are hints. `eatlas_capture` with `source_type` `file` can copy any regular file inside the home folder into a pack that the agent can then read.
- Tool calls run one at a time and cannot be cancelled: a deep collection blocks the server for up to its 240-second deadline. Codex's default `tool_timeout_sec` is 60 s; the documented Codex snippet raises it to 300.
- `eatlas_read`'s fenced text escapes each raw entry on its own, so a token split across two pages is escaped in pieces; `structuredContent` and `eatlas_show` are unaffected.
- The project now maintains its own protocol code (see ADR 0003). The 2026-07-28 revision is stateless and drops `initialize`; hosts that move to it will need dual-era support.
- `tests/test_m13_cli_contract.py` was not edited, so `eatlas schema cli` lists `mcp` under its own key instead of `commands`.
- `docs/README.md` still calls the MCP server planned and ADR 0003 proposed, `docs/todo.md` and `docs/evidence/audit-ledger.md` are not updated, and this note has no row in [docs/evidence/README.md](README.md) yet. Those files were outside this task's ownership.

## Independent review fixes (2026-12-01)

The independent review, `semantic-review/2026-12-01-pr-wave4-task2a-mcp.md` (outside the repository), approved the branch and raised eight non-blocking issues. Three are fixed here, each with a regression test that failed first:

| Issue | Regression | Failure before the fix |
| --- | --- | --- |
| The fallback path in `run_stdio` (no real file descriptor) took `sys.stdout.buffer` inside `redirect_stdout(sys.stderr)`, so replies went to stderr | `test_fallback_stdio_without_a_file_descriptor_answers_on_stdout` | `IndexError: list index out of range` (stdout was empty) |
| `eatlas_doctor` was annotated `destructiveHint: false`, although `fix: true` prunes keys, sweeps staging folders and quarantines state | `test_tools_list_schemas_are_strict` | `assert False is True` |
| The run listing's `truncated` stayed false when the 10,000-entry scan cap stopped the loop | `test_run_listing_reports_truncation_when_the_scan_cap_stops_it` | `assert False is True` |

The remaining items are open and recorded in `docs/todo.md` by the final docs pass:
- Batches are refused although `2025-03-26` is negotiated.
- A line of exactly 8 MiB plus `\r\n` is refused.
- The error envelope uses `details.param` and nests `call_template` in `details`, where spec 3.2–3.3 says otherwise. `INVALID_INPUT` errors get no `call_template`.
- An absolute `out` can create a pack anywhere in home.
- The docs index is stale.

## CI flake fixed in this PR

In the first CI run for this PR, `test (windows-latest, 3.11)` failed on `tests/test_m5_launchers.py::test_powershell_launcher_reports_a_missing_cli` with `subprocess.TimeoutExpired`. This test is unchanged since M5 (#4), and it passed on the same commit in the other CI run.

What the log shows:
- `pwsh` exited with code 1, not 5.
- A child process kept its stdout open, so the read waited the full 120 s.

The cause: each PowerShell test started `pwsh` with only `HOME`, `USERPROFILE`, `PATH` and `SYSTEMROOT`.

The fix: all PowerShell launcher tests now go through `run_ps1`. It also sets `TEMP`/`TMP`, `APPDATA` and `LOCALAPPDATA` (all inside the test home), plus `PATHEXT` and `COMSPEC` on Windows, `POWERSHELL_TELEMETRY_OPTOUT=1` and `POWERSHELL_UPDATECHECK=Off`. The launcher itself is unchanged.

Not tested locally, because `pwsh` is not installed here; Windows CI is the check.
