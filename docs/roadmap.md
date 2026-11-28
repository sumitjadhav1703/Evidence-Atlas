# Evidence Atlas roadmap

v0.1 ships the offline-first CLI, the `evidence-atlas` and `eatlas-research` skills, setup and uninstall for six agents, and the Claude Code and Codex marketplaces. Later releases add features only after they are tested on the hosts they claim to support.

## More agents

Add skill install locations for further agents (for example Kiro, Windsurf, Goose, Amp, Cline, Roo Code and Factory) only where the agent's current documentation confirms it reads `SKILL.md` from a known directory. Each new location gets setup, doctor and uninstall tests, and the README marks it "Tested" only after a recorded run.

## v0.2: opt-in local MCP server

Add a STDIO MCP adapter over the same validated CLI services, so agents that accept only MCP servers can connect. Choose the protocol and SDK version from real host tests. [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)

1. `plan_collection` takes partial intent, does no network I/O, and returns missing fields or a frozen preview: seed URLs, scope, limits, deadline, byte caps and defaults.
2. Approval of that exact preview happens outside MCP or through a verified host confirmation. `start_collection` takes its ID and an idempotency key, and keeps the 8/20/40 depth presets.
3. Runs return an opaque ID at once, and support status and evidence paging, `check`, exports, cancellation and resume. Network-derived strings stay untrusted.

Synthetic tests cover missing input, invalid arguments, tools-only clients, approval denial, duplicate starts, stale IDs, paging, cancellation, restart and STDIO framing.

## Richer evidence

A versioned schema extension that keeps v1 readable: headings, nested marks, table captions and spans, figure metadata (URL, alt text, caption, dimensions) and labeled header and footer content. Image retrieval uses the same destination and byte policy as pages. Golden tests cover order, stable anchors, missing data, merged cells and inert exports.

## Self-hosted collection

An optional controller and workers with PostgreSQL for queue and run state and S3-compatible storage for artifacts. Central budgets and per-origin pacing, fenced leases, one result per run and canonical URL, bounded retries, quarantine, and resume after failure. Scale claims (1,000, then 100,000, then one million pages) require a measured run on controlled HTTP infrastructure, published with worker counts, infrastructure and limits.
