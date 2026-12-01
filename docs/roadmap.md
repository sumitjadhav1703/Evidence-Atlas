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

`eatlas mcp` shipped in audit task 4.2a: an opt-in STDIO server built on the standard library, with no new runtime dependency ([ADR 0003](adr/0003-stdlib-mcp-server.md), [CLI reference](cli-and-mcp.md#mcp-server-eatlas-mcp)). What it does today:

- Nine tools over the same validated CLI code (`eatlas_capture`, `eatlas_collect`, `eatlas_read`, `eatlas_show`, `eatlas_check`, `eatlas_cite`, `eatlas_export`, `eatlas_doctor`, `eatlas_get_tool_prompt`), with strict input and output schemas, one paired prompt per tool, two workflow prompts and `eatlas://` resources confined to the profile's runs folder.
- A no-network plan: `eatlas_collect` with `dry_run: true` returns the seeds, request URLs, limits and deadline without DNS, requests or folders. The prompts tell the agent to show it and wait for approval.
- Network-derived strings stay untrusted (`_meta.untrusted`, `injection_suspected`, fenced page text).
- Registration with a host is manual and documented only.

Still future, from the earlier design goals:

1. A frozen preview with an ID: today the plan is returned but not stored, and a real run takes its arguments again rather than a preview ID and an idempotency key. Approval is the host's and the user's, not a verified host confirmation.
2. Runs that return an opaque ID at once, with `eatlas_job_status`, progress, cancellation and resume by ID (Wave 6). Today a collection runs to completion inside one `tools/call`; an interrupted one resumes with `eatlas_collect` and `resume`.
3. Collections beyond today's presets (more than 40 URLs or depth 2), with sharding and a scale confirmation (Wave 6).
4. Opt-in registration from `eatlas setup` and the stateless 2026-07-28 protocol revision (Wave 7 and later).

Synthetic tests for the shipped part cover missing input, invalid arguments, tools-only clients (`eatlas_get_tool_prompt`), paging and STDIO framing (`tests/test_mcp_server.py`). Approval denial, duplicate starts, stale IDs, cancellation and restart belong to the future items.

## After the audit: Waves 6–8

[docs/todo.md](todo.md) names these for a fresh spec after Wave 5 lands: an HTML5 parsing engine, sharding and scaling, distributed crawl, an installer and root plugin, and market features. None has a spec yet. The two sections below describe the longer-term intent for some of them.

### Richer evidence

A versioned schema extension that keeps v1 packs readable: headings, nested marks, table captions and spans, figure metadata (URL, alt text, caption, dimensions) and labeled header and footer content. Image retrieval would use the same destination and byte policy as pages. Golden tests would cover order, stable anchors, missing data, merged cells and inert exports.

### Self-hosted collection

An optional controller and workers with PostgreSQL for queue and run state and S3-compatible storage for artifacts. Central budgets and per-origin pacing, fenced leases, one result per run and canonical URL, bounded retries, quarantine, and resume after failure. Scale claims (1,000, then 100,000, then one million pages) require a measured run on controlled HTTP infrastructure, published with worker counts, infrastructure and limits.
