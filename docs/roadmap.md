# Evidence Atlas roadmap

This page lists work beyond what `main` does today. Nothing here is current behavior. The audit remediation in progress (Waves 1–5) is tracked in [docs/todo.md](todo.md); this page covers what comes after it and longer-term ideas.

## Where v0.1 stands

The v0.1 line has the offline-first `eatlas` CLI, the `evidence-atlas` and `eatlas-research` skills, and two ways to install the skills:

- `eatlas setup` writes both skills to eight agent folders when it finds the agent (`_AGENT_ROOTS` in `src/evidence_atlas/setup.py`: Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot CLI, OpenCode, Kiro and Cline), and always to `~/.claude/skills` and `~/.agents/skills`. Windsurf, Goose, Amp and Factory Droid read the shared `~/.agents/skills` folder.
- Plugin manifests in `plugins/evidence-atlas/` and the marketplace files in `.claude-plugin/`, `.agents/` and `.cursor-plugin/` wrap the same skills folder.

[docs/agents.md](agents.md) gives the per-agent steps for all 13 agents it covers, and the README table records which installs were tested. Release history and unreleased changes are in [CHANGELOG.md](../CHANGELOG.md).

## More agents

Add a skill folder for another agent only where that agent's current documentation confirms it reads `SKILL.md` from a known folder. Each new folder gets setup, doctor and uninstall tests (see `tests/test_setup_agents.py`), a section in [docs/agents.md](agents.md), and a README row that says "Tested" only after a recorded run in [docs/evidence/agent-plugins.md](evidence/agent-plugins.md). Roo Code is listed as not supported because its extension was shut down.

## Local MCP server

Planned as audit task 4.2 in [docs/todo.md](todo.md#still-to-do), after task 4.1. The decision record is [ADR 0003](adr/0003-stdlib-mcp-server.md): a STDIO server built on the standard library, with no new runtime dependency. There is no `eatlas mcp` command today. The design goals carried over from the earlier roadmap:

1. A planning tool takes partial intent, does no network I/O, and returns missing fields or a frozen preview: seed URLs, scope, limits, deadline, byte caps and defaults.
2. Collection starts only after approval of that exact preview, outside MCP or through a verified host confirmation. Starting takes the preview ID and an idempotency key, and keeps the depth presets.
3. Runs return an opaque ID at once and support status and evidence paging, `check`, exports, cancellation and resume. Network-derived strings stay untrusted.

Synthetic tests would cover missing input, invalid arguments, tools-only clients, approval denial, duplicate starts, stale IDs, paging, cancellation, restart and STDIO framing.

## After the audit: Waves 6–8

[docs/todo.md](todo.md) names these for a fresh spec after Wave 5 lands: an HTML5 parsing engine, sharding and scaling, distributed crawl, an installer and root plugin, and market features. None has a spec yet. The two sections below describe the longer-term intent for some of them.

### Richer evidence

A versioned schema extension that keeps v1 packs readable: headings, nested marks, table captions and spans, figure metadata (URL, alt text, caption, dimensions) and labeled header and footer content. Image retrieval would use the same destination and byte policy as pages. Golden tests would cover order, stable anchors, missing data, merged cells and inert exports.

### Self-hosted collection

An optional controller and workers with PostgreSQL for queue and run state and S3-compatible storage for artifacts. Central budgets and per-origin pacing, fenced leases, one result per run and canonical URL, bounded retries, quarantine, and resume after failure. Scale claims (1,000, then 100,000, then one million pages) require a measured run on controlled HTTP infrastructure, published with worker counts, infrastructure and limits.
