# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@docs/dev/contributor-rules.md

[docs/dev/contributor-rules.md](docs/dev/contributor-rules.md) (imported above) is the single source for the workflow, the full gate commands and the repository rules. This file adds only what it does not cover.

## Running tests

- One module or one test: `uv run --locked pytest -q -W error tests/test_mcp_server.py` or `uv run --locked pytest -q -W error "tests/test_m2_citations.py::<test_name>"`.
- `tests/test_m2_collect.py` is the loopback HTTP suite. It skips when it cannot bind locally. [docs/verification.md](docs/verification.md) runs it separately from the offline suite, and its skips are counted separately.
- Agent-host tests need `EATLAS_HOST_TESTS`. PowerShell launcher tests skip without `pwsh`, and Windows junction cases skip elsewhere, so skip counts differ by machine (for example, 19 on macOS without PowerShell and 13 on CI Linux). Report skips separately.
- Test module prefixes (`m1`…`m14`) name the milestone or audit wave that added them. [docs/development.md](docs/development.md) maps each one.
- `tests/test_docs_links.py` checks that every relative link and heading anchor in tracked Markdown resolves. A link to a file on another unmerged branch fails CI.

## Architecture

`eatlas` is a Click CLI (`src/evidence_atlas/cli.py`). It turns sources into evidence packs whose text is split into anchored blocks (`[S1#B4]`). It then checks that each quoted phrase in a Markdown report appears in the block it cites. Subcommands import their modules lazily.

- **Capture:** `capture.py` → `decode.py` (WHATWG charsets) → `html_capture.py` (main-content blocks, hidden-content exclusion) → `models.py` `Source`/`Block`.
- **Collection** (the only network path besides URL capture): `crawl.py` drives `frontier.py` (scope and relevance), `fetch.py` (retries, breaker, robots TTL), `robots.py`, `http_body.py` (byte caps, decompression) and `netguard.py` (connect-time IP policy). `collection_state.py` checkpoints runs for `--resume`.
- **Packs:** `pack.py` writes and reopens packs with atomic, contained writes from `storage.py`. `render.py` escapes and writes `INDEX.md`/`MANIFEST.json`. `paging.py` serves token-bounded `read`/`show` pages. `docx_export.py` writes inert DOCX.
- **Verification:** `check.py` (anchors, quotes, fuzzy suggestions) and `anchors.py` (`normalize_text`, citation regex). The deterministic anchors decision is in [ADR 0002](docs/adr/0002-deterministic-anchors-and-verification.md).
- **MCP:** `eatlas mcp` runs `mcp_server.py`, a stdlib JSON-RPC 2.0 STDIO server ([ADR 0003](docs/adr/0003-stdlib-mcp-server.md)). It reuses the CLI helpers in `cli.py`, so CLI and MCP behavior must stay equivalent. Change them together.
- **Profile:** `setup.py`, `doctor.py` and `uninstall.py` install, repair and remove the bundled skills in agent folders, transactionally and with an install manifest. `errors.py` defines the `{code, message, retryable, next_action, details}` envelope. Every machine-readable failure uses it.
- **Contracts:** `schemas/*.schema.json` ship in the wheel. `eatlas schema cli --json` prints the generated command, exit-code and error-code spec. Skills and `references/errors.md` are tested against it.

Captured text is untrusted everywhere. Keep `untrusted`/`injection_suspected` markers, fences and escaping intact when touching output paths.

## Skills and plugins

The repository root is the plugin, as in `obra/superpowers`: the canonical skills are in `skills/` and the manifests sit at the root. The wheel bundles them byte for byte as `evidence_atlas/_bundled_skill`. Treat them as product code: `tools/skill_scan.py` scans them, and tests pin their `allowed-tools`, exit-code and error-code tables. The plugin manifests (`.claude-plugin`, `.codex-plugin`, `.antigravity-plugin`, `plugin.json`, `gemini-extension.json`) and the marketplaces in `.claude-plugin/`, `.agents/` and `.cursor-plugin/` must keep the same version and metadata. Plugins define no active hooks ([ADR 0004](docs/adr/0004-zero-active-plugin-hooks.md)).

## Docs and tracking

- [docs/README.md](docs/README.md) is the handbook index. A PR that changes behavior, a CLI or MCP contract, or the architecture updates the affected handbook page in the same PR. Never describe unmerged work as current.
- [docs/plan.md](docs/plan.md) is the only to-do list: the critical maintainability phase, the planned features and every open follow-up. Tick items there in the PR that lands them. [docs/todo.md](docs/todo.md) is the record of the finished audit. [docs/evidence/audit-ledger.md](docs/evidence/audit-ledger.md) has the detail for each finding. Each PR adds a note under [docs/evidence/](docs/evidence/README.md) and a row in its index. Evidence notes are historical, so never rewrite them.
- [docs/roadmap.md](docs/roadmap.md) describes where v0.1 stands.
- The `.kiro/` folder holds a local, gitignored copy of the original spec.
