# Evidence Atlas roadmap

This page describes where v0.1 stands. The to-do list for everything after it is [docs/plan.md](plan.md). The audit remediation (Waves 1–5) is complete and recorded in [docs/todo.md](todo.md).

## Where v0.1 stands

The v0.1 line has the offline-first `eatlas` CLI, the `evidence-atlas` and `eatlas-research` skills, and two ways to install the skills:

- `eatlas setup` writes both skills to 11 agent folders when it finds the agent (`_AGENT_ROOTS` in `src/evidence_atlas/setup.py`: Claude Code, Codex, Cursor (now Grok Build), Gemini CLI and Antigravity CLI, GitHub Copilot CLI, OpenCode, Kiro, Cline, Hermes Agent, Letta Code and Qoder), and always to `~/.claude/skills` and `~/.agents/skills`. Windsurf, Goose, Amp, Factory Droid, OpenClaw, Qwen Code and the other agents in [docs/agents.md](agents.md) read the shared `~/.agents/skills` folder.
- Plugin manifests at the repository root and the marketplace files in `.claude-plugin/`, `.agents/` and `.cursor-plugin/` wrap the same skills folder.

[docs/agents.md](agents.md) gives the per-agent steps for all 20 agents it covers, and the README table records which installs were tested. Release history and unreleased changes are in [CHANGELOG.md](../CHANGELOG.md).

## More agents

Add a skill folder for another agent only where that agent's current documentation confirms it reads `SKILL.md` from a known folder. Each new folder gets setup, doctor and uninstall tests (see `tests/test_setup_agents.py`), a section in [docs/agents.md](agents.md), and a README row that says "Tested" only after a recorded run in [docs/evidence/agent-plugins.md](evidence/agent-plugins.md). Roo Code is listed as not supported because its extension was shut down.

## Local MCP server

`eatlas mcp` shipped in audit task 4.2a: an opt-in STDIO server built on the standard library, with no new runtime dependency ([ADR 0003](adr/0003-stdlib-mcp-server.md), [CLI reference](cli-and-mcp.md#mcp-server-eatlas-mcp)). What it does today:

- Nine tools over the same validated CLI code (`eatlas_capture`, `eatlas_collect`, `eatlas_read`, `eatlas_show`, `eatlas_check`, `eatlas_cite`, `eatlas_export`, `eatlas_doctor`, `eatlas_get_tool_prompt`), with strict input and output schemas, one paired prompt per tool, two workflow prompts and `eatlas://` resources confined to the profile's runs folder.
- A no-network plan: `eatlas_collect` with `dry_run: true` returns the seeds, request URLs, limits and deadline without DNS, requests or folders. The prompts tell the agent to show it and wait for approval.
- Network-derived strings stay untrusted (`_meta.untrusted`, `injection_suspected`, fenced page text).
- Registration with a host is manual and documented only.

The items still to build (a frozen preview with an ID, job status and cancellation, larger collections, opt-in registration and the 2026-07-28 protocol revision) are in [docs/plan.md](plan.md#mcp-server) and [Phase E](plan.md#phase-e-bigger-and-optional-work).

Synthetic tests for the shipped part cover missing input, invalid arguments, tools-only clients (`eatlas_get_tool_prompt`), paging and STDIO framing (`tests/test_mcp_server.py`). Approval denial, duplicate starts, stale IDs, cancellation and restart belong to the future items.

## Planned: Waves 6–8

Moved to [docs/plan.md](plan.md#phase-e-bigger-and-optional-work) on 2026-12-09, merged with the upgrade plan. Item 7.1 (root plugin layout) is done; the rest is listed there with W6.x, W7.x and W8.x IDs, or under the task that replaced it.
