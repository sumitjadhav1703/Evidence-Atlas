# ADR 0004 — Plugins ship skills only, with zero active components

**Status** Accepted. Enforced since the agent plugins work (PR #10, commit `8e81b30`, 2026-11-29).

## Context

Evidence Atlas ships one plugin folder, the repository root (since the root layout change of 2026-12, modeled on `obra/superpowers`; it was `plugins/evidence-atlas/` before), with five manifests: `plugin.json` (Agent Plugins), `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.antigravity-plugin/plugin.json` and, since 2026-12-05, `gemini-extension.json` for Gemini CLI and Qwen Code. A Gemini extension's `contextFileName` would load a context file into every session, so it counts as an active key. Three marketplace catalogs point at it: `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json` and `.cursor-plugin/marketplace.json`.

Agent plugin systems can do more than add skills. A plugin can declare hooks, MCP servers, commands, sub-agents, LSP servers or rules. A Claude Code plugin, for example, can ship `hooks/hooks.json` with a `SessionStart` hook that runs a shell command every time a session starts, before the user asks for anything. Such a command runs with the user's permissions, can reach the network, and changes with every plugin update.

Evidence Atlas handles untrusted web content and its rules forbid automatic downloads ("Never auto-download and execute software" in [the contributor rules](../dev/contributor-rules.md)). Its skills only need to tell an agent how to call the `eatlas` CLI, which the user installs on purpose.

## Decision

- Every manifest declares only metadata and skills. No manifest has a `hooks`, `mcpServers`, `commands`, `agents` or `lspServers` key.
- The plugin folder contains none of `mcp.json`, `.mcp.json`, `mcp_config.json`, `hooks.json`, `hooks`, `commands`, `agents`, `rules`, `AGENTS.md` or `GEMINI.md`. Because the plugin folder is the repository root, the contributor rules live in `docs/dev/contributor-rules.md`, not in a root `AGENTS.md`, so hosts that load a plugin's `AGENTS.md` never put contributor instructions into a user's session. The root `CLAUDE.md` stays: Claude Code reads `CLAUDE.md` from the project a user works in, not from an installed plugin.
- The launchers `skills/evidence-atlas/scripts/run.sh` and `run.ps1` stay offline. They look for `eatlas` on `PATH`, then in `uv tool dir --bin`, then in the default uv locations, and run it. If none is found they print a `CLI_MISSING` JSON error with the install command as text and exit 5. They never download or install anything.

### Enforcement

- `tests/test_agent_plugins.py::test_every_manifest_agrees_and_adds_no_active_components` fails if any manifest in `MANIFESTS` has a key in `ACTIVE_KEYS` or if any name in `ACTIVE_FILES` exists in the plugin folder.
- `tools/skill_scan.py` checks every file under a skill's `scripts/` folder with `LAUNCHER_NETWORK` (`_launcher_findings`), on physical lines and on lines joined across continuations. It reports `launcher_network` for an `http://` or `https://` URL, `curl`, `wget`, `Invoke-WebRequest`, `Invoke-RestMethod`, `iwr`, `irm`, a network library name such as `urllib`, `requests`, `httpx`, `aiohttp` or `socket`, a raw socket (`/dev/tcp/`, `/dev/udp/`, `nc`, `ncat`, `netcat`) or a .NET client (`TcpClient`, `HttpClient`, `Net.WebClient`).
- `tests/test_m5_launchers.py` checks the launcher search order and the `CLI_MISSING` error (`test_missing_cli_returns_a_typed_error`, `test_powershell_launcher_reports_a_missing_cli`).
- `tests/test_agent_plugins.py::test_no_tracked_file_is_a_symbolic_link` and `::test_the_wheel_bundles_the_same_skill_folder` keep one copy of the skills, so the scanned files are the shipped files.

## Consequences

- A plugin install copies the whole repository (source, tests and docs, a few MB) into the host's plugin cache. Only `skills/` and the manifests are read; nothing else runs.
- Installing the plugin runs no code. Nothing happens until the user or agent invokes a skill, and the skill then runs only the locally installed `eatlas`.
- Users must install the CLI separately (`uv tool install evidence-atlas`). A missing CLI gives a typed error instead of an automatic install.
- Features that need an active component, such as registering a future MCP server ([ADR 0003](0003-stdlib-mcp-server.md)) or a session-start check, cannot be shipped through the plugin without first replacing this ADR and changing the tests above.
- Hosts whose plugins are code modules (OpenCode, Amp and Cline, per [docs/agents.md](../agents.md)) get no Evidence Atlas plugin. They use the skill folders that `eatlas setup` writes.
