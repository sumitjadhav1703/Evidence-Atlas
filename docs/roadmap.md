# Evidence Atlas roadmap

This page lists work beyond what `main` does today. Nothing here is current behavior. The audit remediation (Waves 1–5) is complete and recorded in [docs/todo.md](todo.md); this page covers what comes after it.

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

Still future, from the earlier design goals:

1. A frozen preview with an ID: today the plan is returned but not stored, and a real run takes its arguments again rather than a preview ID and an idempotency key. Approval is the host's and the user's, not a verified host confirmation.
2. Runs that return an opaque ID at once, with `eatlas_job_status`, progress, cancellation and resume by ID (Wave 6). Today a collection runs to completion inside one `tools/call`; an interrupted one resumes with `eatlas_collect` and `resume`.
3. Collections beyond today's presets (more than 40 URLs or depth 2), with sharding and a scale confirmation (Wave 6).
4. Opt-in registration from `eatlas setup` and the stateless 2026-07-28 protocol revision (Wave 7 and later).

Synthetic tests for the shipped part cover missing input, invalid arguments, tools-only clients (`eatlas_get_tool_prompt`), paging and STDIO framing (`tests/test_mcp_server.py`). Approval denial, duplicate starts, stale IDs, cancellation and restart belong to the future items.

## Planned: Waves 6–8

Nothing in this section is implemented. It is the future to-do list for the upgrade waves that follow the audit remediation. It is condensed from the original Kiro spec, a local file that is not in Git. Each task lands as its own reviewed PR, with a failing test first and an evidence note, following [the contributor rules](dev/contributor-rules.md). Before a task starts, its scope should be re-checked against `main`.

The open follow-ups from Waves 1–5 stay in [docs/todo.md](todo.md#follow-ups-raised-in-review) and are not repeated here. Examples: the in-flight redirect race, the POSIX no-replace restore, CSS hiding gaps, MCP batches and envelope drift, the Dependabot re-export and the plugin icon.

### Wave 6: HTML5 engine, sharded documents and scale

- [ ] **6.1 Iterative HTML5 capture with media and semantic tags.**
  - Files: `html_capture.py`, `models.py`, `render.py`, `docx_export.py`, `schemas/evidence.schema.json`.
  - Change: convert `DomBlocks.flow()` to an explicit stack that keeps the container hierarchy (`container_path`, `section_parent`), and link nested tables to the parent cell's block ID. Capture these:
    - `<img>`, `<picture>`, `<figure>` and `<figcaption>`
    - `<video>`, `<audio>` and `<track>`
    - `<svg>` title and description
    - safe `<iframe>` source links
    - `<time datetime>` and JSON-LD `datePublished` into `Source.published_at`
    - `<pre><code class="language-…">`
  - This covers the earlier "richer evidence" goal: a versioned schema extension that keeps v1 packs readable. It adds headings, nested marks, table captions and spans, figure metadata, and labeled header and footer content. Image retrieval uses the same destination and byte policy as pages.
  - Verify: fixtures with 50+ levels of nested cards, figures with `srcset`, nested tables, `<time datetime>` and fenced code, plus golden tests for order, stable anchors, merged cells and inert exports.
- [ ] **6.2 Streaming sharded document engine and `index.sqlite`.**
  - Files: new `sharding.py`; `pack.py`, `render.py`, `docx_export.py`, `check.py`, `paging.py`, `models.py`.
  - Change:
    - Replace the hard `MAX_SOURCES = 40` and depth-2 limits with a configurable job spec.
    - Build a streaming pipeline: fetch, then parse, then sharded writers, then `index.sqlite` with FTS5 and an anchor index.
    - Rotate `shards/evidence-NNNN.jsonl` and `parts/part-NNNN.md` by bytes, sources or tokens, with a hierarchical `INDEX.md` and multi-volume DOCX.
    - `check` and `read` query the index instead of loading the whole pack.
  - Verify: stream 5,000 synthetic pages with peak RSS under 500 MB and `eatlas check` under 100 ms.
- [ ] **6.3 Pluggable distributed frontier and self-healing workers.**
  - Files: new `frontier_store.py` and `worker.py`; `crawl.py`, `mcp_server.py`.
  - Change:
    - A `FrontierStore` interface: local SQLite, and optional Redis Streams behind an `evidence-atlas[distributed]` extra.
    - Exactly-once URL claims with a TTL lease, content-hash and SimHash deduplication, and per-origin consistent hashing.
    - Heartbeat renewal, a dead-worker reaper and a dead-letter queue, plus cycle and pagination-trap detection.
    - `since` freshness filtering (`If-Modified-Since`, sitemap `<lastmod>`, `published_at`).
    - Non-blocking `eatlas_job_status` with progress, cancellation and resume by run ID, completing the MCP future items above.
  - This covers the earlier "self-hosted collection" goal: a controller and workers with PostgreSQL for queue and run state and S3-compatible storage. Scale claims (1,000, then 100,000, then one million pages) need a measured run on controlled HTTP infrastructure, published with worker counts and limits.
  - Verify: a multi-worker test that kills a worker mid-crawl with `SIGKILL` and shows zero duplicate fetches and lease-expiry recovery within the TTL.

### Wave 7: root plugin layout and one-line connect

- [x] **7.1 Promote the plugin manifests and `skills/` to the repository root, and shorten the README.** Done in the root plugin layout PR (`feat/root-plugin-layout`), except duplicate-skill detection, which is open as 7.1b below.
  - Files: plugin manifests, the three marketplaces, `pyproject.toml`, `setup.py`, `tools/skill_scan.py`, `README.md`, the docs, and `tests/test_{agent_plugins,distribution_marketplace,distribution_readme}.py`.
  - Change:
    - Move the manifests and `skills/` from `plugins/evidence-atlas/` to the root (`"source": "./"`), keeping `ACTIVE_KEYS` empty ([ADR 0004](adr/0004-zero-active-plugin-hooks.md)).
    - Rewrite `README.md` to about 100 lines, with details moved into `docs/`.
    - Detect duplicate skills between `eatlas setup` and the native plugin caches.
  - Verify: pytest, `skill_scan.py`, the PyPI absolute-link test and wheel inspection.
- [ ] **7.1b Detect duplicate skills between `eatlas setup` and the native plugin caches.**
  - Files: `doctor.py`, `setup.py`.
  - Change: warn when both the setup copy and a plugin cache such as `~/.claude/plugins/cache/evidence-atlas` provide the skills, so the agent would list each skill twice.
  - Verify: a disposable-home test with both copies present.
- [ ] **7.2 `eatlas setup --yes --mcp` and checksum-verified installers.**
  - Files: `setup.py`, `uninstall.py`; new release-only assets `scripts/install.sh` and `scripts/install.ps1`; `.github/workflows/release.yml`.
  - Change: `eatlas setup --mcp` detects each supported agent and atomically registers both the skills and the `eatlas mcp` server entry, with backup, rollback and clean removal in `uninstall`. Ship `install.sh` and `install.ps1` as release assets next to `SHA256SUMS`, and end each install with a `doctor --json` summary. The installers are never bundled in a skill or run by an agent.
  - Verify: disposable-home install, register, doctor and uninstall smoke runs on Linux, macOS and Windows.

### Wave 8: differentiators

- [ ] **8.1 Core additions with no new dependencies.**
  - Change:
    - MCP Registry `server.json` and `glama.json`.
    - `llms.txt` and `.md` negotiation, with `capture_mode` tracking and `--strict-html`.
    - Immutable anchors: GitHub commit SHA (`[S1#L42-L58]`), JSON Pointer (`[S1#json:/path]`) and CSV (`[S1#csv:R14C3]`).
    - `check --format sarif`, and an offline `eatlas-check` GitHub Action that gates PR citations.
  - Verify: SARIF validation, negotiation tests and SHA permalink tests.
- [ ] **8.2 Optional extras.**
  - Change:
    - An always-on numeric, currency, date and negation consistency checker.
    - `[verify-nli]`, an optional entailment checker.
    - `[pdf]`, born-digital PDF capture with `[S1#P4-B2]` anchors and optional layout parsing.
    - `[browser]`, a conditional SPA fallback used only when a page needs rendering.
    - `eatlas diff`, cited-block diffs with `ETag`/`If-Modified-Since` and a Wayback/Memento fallback.
  - Verify: the core wheel imports with no extras installed, and each extra is tested on its own.
- [ ] **8.3 Compliance and a knowledge ledger.**
  - Change:
    - `[archive]` adds `eatlas pack --sign`: a Merkle block manifest, a WACZ 1.2 archive, an offline Ed25519 or Sigstore bundle, and an RFC 3161 timestamp.
    - `[media]` adds timestamped transcript anchors (`[S1#T04:12-04:45]`).
    - `eatlas audit --conflicts` flags numeric and date contradictions across sources.
  - Verify: offline signature checks, tamper detection, and conflict-flag tests.
