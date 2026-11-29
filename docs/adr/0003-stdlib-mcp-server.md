# ADR 0003 — Standard-library MCP server for `eatlas mcp`

**Status** Proposed. Not implemented. This decision is for spec task 4.2 in [docs/todo.md](../todo.md#still-to-do), which runs after task 4.1. There is no `eatlas mcp` subcommand in `src/evidence_atlas/cli.py` and no `mcp_server.py` on this branch.

## Context

Some agents connect to tools only through MCP servers. Evidence Atlas reaches agents today through the CLI and two skills (`plugins/evidence-atlas/skills/`), which call `eatlas` through the launchers `scripts/run.sh` and `scripts/run.ps1`.

[docs/roadmap.md](../roadmap.md#local-mcp-server) plans an opt-in local STDIO MCP adapter over the same validated CLI services. An earlier roadmap said to pick an MCP SDK from host tests. The project spec for task 4.2, which is kept outside the repository, asks for a JSON-RPC 2.0 STDIO server with zero new dependencies, and this record adopts that.

Constraints from the code on this branch:

- Runtime dependencies must equal the package's direct third-party imports (`tests/test_distribution_metadata.py::test_runtime_dependencies_are_exactly_the_direct_imports`). Every runtime dependency is hash-pinned in `requirements-release.txt` and audited with `pip-audit` (see [AGENTS.md](../../AGENTS.md)). An MCP SDK would add a dependency and its transitive packages to that list.
- The supported Python range is 3.11 to 3.13 (`requires-python` in `pyproject.toml`). Its standard library has `json`, `asyncio` and `sys` streams, which cover JSON-RPC message handling over standard input and output.
- The CLI's commands are thin wrappers over plain functions that return models, dicts or strings: `capture.capture_source`, `crawl.collect`, `paging.read_page`, `check.verify_report`, `check.find_anchors`, `render.evidence_markdown`, `doctor.diagnose`. A server can call them without new business logic.
- Captured text is untrusted (`untrusted: true` in `MANIFEST.json`, `Evidence` and `read_page` results).

## Decision

Proposed: implement `eatlas mcp` as a JSON-RPC 2.0 server over STDIO in a new module, `src/evidence_atlas/mcp_server.py`, using only the standard library. It would:

- Call the same functions the CLI calls, so validation, limits, network policy and storage containment stay in one place.
- Expose tools for the core commands with full input schemas in `tools/list`, one paired prompt per tool through `prompts/list` and `prompts/get`, and a fallback tool that returns a tool's prompt.
- Expose pack files as resources under `eatlas://run/{id}/...`, confined to `setup.Profile.current().runs`, and reject path traversal.
- Mark results that carry captured text as untrusted.
- Add no runtime dependency.

The rest of the task 4.2 design (call templates in errors, dry-run preflight, the exact tool list) is left to the task itself.

## Consequences

If accepted and built:

- The dependency list, `requirements-release.txt` and the audit scope do not grow. The wheel stays installable wherever it is today.
- The project owns its protocol code: message framing, `initialize`, capability negotiation, error codes and protocol version updates. Without an SDK, protocol changes must be tracked by hand, and the end-to-end STDIO tests planned for task 4.2 (`initialize`, `tools/list`, `prompts/list`, `prompts/get`, `tools/call`, `resources/read`) become the main defense against drift.
- This choice departs from the roadmap's "choose the SDK version from real host tests". If host testing shows that a hand-written server cannot interoperate with a supported host, this ADR should be revisited before release.
- The server is a long-running local process started by the user's agent configuration. The plugin manifests still declare no `mcpServers` (enforced by `tests/test_agent_plugins.py`, see [ADR 0004](0004-zero-active-plugin-hooks.md)). Registering the server through a plugin manifest would require changing that decision first.
- Until task 4.2 lands, the documentation describes `eatlas mcp` only as planned, as in [data-flow.md](../data-flow.md#5-eatlas-mcp-planned-only).
