# Evidence Atlas roadmap

Finish the offline-first v0.1 CLI and two skills before adding an opt-in MCP server. The developer workflow to measure is capture → inspect an anchor → reject an inaccurate quote → fix it → verify → share the evidence pack. Use reproducible examples and installation measurements to evaluate adoption.

## Distribution and contribution patterns

- Superpowers composes focused skills, documents host entry points, and separates planning, implementation, and review. Apply that structure to capture, research, and verification. [Superpowers workflow](https://github.com/obra/superpowers#the-basic-workflow)
- Playwright keeps its CLI help useful without a skill, offers multiple host entry points, and has contributor triage. Sentry keeps separate test playbooks for local and remote MCP. Keep one canonical skill tree and one tested runtime. [Playwright CLI](https://github.com/microsoft/playwright-cli) · [Playwright MCP contributing](https://github.com/microsoft/playwright-mcp/blob/main/CONTRIBUTING.md) · [Sentry Toolkit](https://github.com/getsentry/toolkit#local-development)
- Use the wheel for the Python runtime and `uv` for the primary installation path. The Skills CLI is a skills-only path. Validate the portable plugin on Kiro, using the same canonical skills. Publish host support only for exercised paths. Document how to install from a local wheel before publishing a pinned registry command. [uv tools](https://docs.astral.sh/uv/guides/tools/) · [Skills CLI](https://github.com/vercel-labs/skills) · [Kiro Powers](https://kiro.dev/docs/powers/create/)
- Firecrawl already supports recursive collection and structured results. Evaluate Evidence Atlas on the accuracy and portability of its verification workflow, evidence provenance, documented coverage, and reproducibility. [Firecrawl crawl](https://docs.firecrawl.dev/features/crawl)

## M4 and M5

Finish the security, benchmark, and release gates in [HANDOFF.md](dev/HANDOFF.md). A version-pinned installation must produce a usable persistent CLI and discoverable skills in a fresh profile. Check recovery from reinstall failures, changed files, and version skew. Keep release and registry publication with the owner.

The portable `plugin.json` currently lacks Kiro's documented `author.name` and `keywords` fields. Add these to the existing plugin manifest, test the schema, and import the plugin in a disposable Kiro profile. Use a local wheel and an explicit install command that finds the stable `eatlas` executable when its tools directory is absent from `PATH`. Record whether each host check covered install, discovery, or a complete workflow. [Kiro manifest requirements](https://kiro.dev/docs/powers/create/#creating-pluginjson)

## Opt-in local MCP

After v0.1, add a STDIO adapter over shared validated CLI services. Define the negotiated protocol and SDK version from actual host tests, starting with Kiro and Codex. Test a tool-only client. Keep descriptions and schemas compact. Include result schemas and a text fallback for structured results. Optional prompts guide planning and review. Resources expose bounded evidence; optional features depend on verified host support. [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) · [Prompts](https://modelcontextprotocol.io/specification/2026-07-28/server/prompts) · [Resources](https://modelcontextprotocol.io/specification/2026-07-28/server/resources) · [Extensions](https://modelcontextprotocol.io/extensions/overview)

1. `plan_collection` takes partial intent. It performs zero network I/O and returns missing fields or a frozen preview with explicit seed URLs, scope, domain and page limits, deadline, byte caps, and effective defaults. A requested date range resolves to a fixed UTC cutoff. Undated sources receive an explicit outcome when filtering.
2. A verified host confirmation or local command outside MCP approves the exact preview. `start_collection` takes its ID and an idempotency key. The adapter enforces approval and preserves local 8/20/40 presets.
3. Return an opaque run ID promptly. Page status and evidence, support check and managed exports, and allow cancellation and resume by run ID. Preserve durable completed observations through restart. Treat network-derived strings as untrusted data.

Gate missing input, invalid arguments, tools-only operation, approval denial and invalidation, duplicate starts, stale IDs, paging, cancellation, restart, and STDIO message framing with synthetic tests.

## Structured evidence

Use a versioned schema extension that retains v1 readability. Keep headings, nested marks, table captions and spans, source-linked figure metadata, and labeled secondary header/footer content. Preserve image URL, alt text, caption, and dimensions when available. Approved image retrieval uses the same destination and byte policy as pages. Represent simple grids as GFM tables, keep exact supported spans in JSON, merge representable cells in Word, and report degraded output. Golden tests cover source order, stable anchors, missing data, merged cells, figure metadata, and inert exports. [GFM tables](https://github.github.com/gfm/#tables-extension-)

## Self-hosted collection

Add an optional controller and worker deployment using PostgreSQL for durable queue and run state, and S3-compatible storage for content-addressed artifacts. Stream approved manifests and results. Allocate global budgets and per-origin pacing centrally. Use expiring fenced leases, logical results unique per run and canonical URL, bounded retries, and quarantine. Resume unfinished work and preserve completed evidence on cancellation or dependency failure. [PostgreSQL queue locking](https://www.postgresql.org/docs/current/sql-select.html)

Prove 1,000, then 100,000, then one million distinct pages on controlled HTTP infrastructure. Each gate checks coverage, one logical result per key, crash recovery, policy bounds, and stable citations. Record single- and multi-worker throughput, p95 latency, memory, storage, and retries. A million-page claim requires a measured run through fetching, parsing, and durable result storage. List the exact worker count, infrastructure, and origin limits with the result.
