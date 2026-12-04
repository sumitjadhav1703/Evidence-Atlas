# ADR 0003 — Standard-library MCP server for `eatlas mcp`

**Status** Accepted. Implemented by spec task 4.2a on branch `fix/wave4-task2a-mcp` (pull request to be linked when it is opened; evidence in [wave-4-task-2a.md](../evidence/wave-4-task-2a.md)): `src/evidence_atlas/mcp_server.py` and the `eatlas mcp` subcommand in `src/evidence_atlas/cli.py`. The contract is in [docs/cli-and-mcp.md](../cli-and-mcp.md#mcp-server-eatlas-mcp).

## Context

Some agents connect to tools only through MCP servers. Evidence Atlas reaches agents today through the CLI and two skills (`skills/`), which call `eatlas` through the launchers `scripts/run.sh` and `scripts/run.ps1`.

[docs/roadmap.md](../roadmap.md#local-mcp-server) plans an opt-in local STDIO MCP adapter over the same validated CLI services. An earlier roadmap said to pick an MCP SDK from host tests. The project spec for task 4.2, which is kept outside the repository, asks for a JSON-RPC 2.0 STDIO server with zero new dependencies, and this record adopts that.

Constraints from the code on this branch:

- Runtime dependencies must equal the package's direct third-party imports (`tests/test_distribution_metadata.py::test_runtime_dependencies_are_exactly_the_direct_imports`). Every runtime dependency is hash-pinned in `requirements-release.txt` and audited with `pip-audit` (see [the contributor rules](../dev/contributor-rules.md)). An MCP SDK would add a dependency and its transitive packages to that list.
- The supported Python range is 3.11 to 3.14 (`requires-python` in `pyproject.toml`). Its standard library has `json`, `asyncio` and `sys` streams, which cover JSON-RPC message handling over standard input and output.
- The CLI's commands are thin wrappers over plain functions that return models, dicts or strings: `capture.capture_source`, `crawl.collect`, `paging.read_page`, `check.verify_report`, `check.find_anchors`, `render.evidence_markdown`, `doctor.diagnose`. A server can call them without new business logic.
- Captured text is untrusted (`untrusted: true` in `MANIFEST.json`, `Evidence` and `read_page` results).

## Decision

Implement `eatlas mcp` as a JSON-RPC 2.0 server over STDIO in a new module, `src/evidence_atlas/mcp_server.py`, using only the standard library. It:

- Calls the same functions the CLI calls, so validation, limits, network policy and storage containment stay in one place. Where a command's logic sat inline in `cli.py`, it moved into small helpers that both use (`_capture_bytes`, `_url_capture_settings`, `_collect_settings`, `_collect_result`, `_run_collection`, `_report_text`, `_export_content`).
- Exposes nine tools with strict input and output schemas in `tools/list`, one paired prompt per tool plus two workflow prompts through `prompts/list` and `prompts/get`, and a fallback tool, `eatlas_get_tool_prompt`, that returns a tool's prompt.
- Exposes pack files as resources under `eatlas://run/{id}/...`, confined to `setup.Profile.current().runs`, and rejects path traversal and links.
- Marks results that carry captured text as untrusted (`_meta.untrusted`, `structuredContent.untrusted`).
- Adds no runtime dependency.

Task 4.2a also settled the rest of the design: `INVALID_ARGUMENTS` tool errors carry `details.call_template` and `details.prompt_ref`, `eatlas_collect` has a `dry_run` preflight built on the CLI's `collect --dry-run` plan, and the server implements the `initialize`-based protocol revisions 2024-11-05 to 2025-11-25. `eatlas_job_status`, asynchronous runs and the stateless 2026-07-28 revision are left for later waves.

## Consequences

As built:

- The dependency list, `requirements-release.txt` and the audit scope do not grow. The wheel stays installable wherever it is today.
- The project owns its protocol code: message framing, `initialize`, capability negotiation, error codes and protocol version updates. Without an SDK, protocol changes must be tracked by hand, and the end-to-end STDIO tests in `tests/test_mcp_server.py` (`initialize`, `tools/list`, `prompts/list`, `prompts/get`, `tools/call`, `resources/read`) are the main defense against drift. The 2026-07-28 revision drops the `initialize` handshake; supporting it is future work, and clients that probe with `server/discover` fall back to `initialize`.
- This choice departs from the roadmap's "choose the SDK version from real host tests". If host testing shows that a hand-written server cannot interoperate with a supported host, this ADR should be revisited before release.
- The server is a long-running local process started by the user's agent configuration. The plugin manifests still declare no `mcpServers` (enforced by `tests/test_agent_plugins.py`, see [ADR 0004](0004-zero-active-plugin-hooks.md)). Registering the server through a plugin manifest would require changing that decision first.
- The data flow is in [data-flow.md](../data-flow.md#5-eatlas-mcp). Registration with a host stays manual and opt-in; `eatlas setup` does not write host MCP configuration.
