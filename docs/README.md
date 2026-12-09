# Evidence Atlas documentation

This is the index of the project's documentation. The [README](../README.md) is for users installing the tool; the pages below are for people and agents working on it.

## Reading order

**New contributors**

1. [CONTRIBUTING.md](../CONTRIBUTING.md): workflow, checks and pull request checklist.
2. [docs/development.md](development.md): local setup, the verification gates and the test suite.
3. [docs/architecture.md](architecture.md), then [docs/data-flow.md](data-flow.md): how the parts fit together.
4. The doc for the area you are changing (see the table below).
5. [docs/verification.md](verification.md): the scenarios your change must cover.

**AI coding agents**

1. [docs/dev/contributor-rules.md](dev/contributor-rules.md): repository rules and commands.
2. This page.
3. [docs/architecture.md](architecture.md).
4. [docs/data-flow.md](data-flow.md).
5. The doc for the area you are changing, for example [docs/cli-and-mcp.md](cli-and-mcp.md), [docs/storage-and-schemas.md](storage-and-schemas.md) or [docs/security-model.md](security-model.md).
6. [docs/verification.md](verification.md), then record results under [docs/evidence/](evidence/README.md).

Check [docs/plan.md](plan.md) before starting work: it is the only to-do list and gives the order of work.

**Maintainers releasing**

1. [docs/dev/RELEASE.md](dev/RELEASE.md): the owner's release steps.
2. [CHANGELOG.md](../CHANGELOG.md): the section for the version being released.
3. [docs/verification.md](verification.md), release row, and [docs/development.md](development.md#verification-gates).
4. [docs/security-model.md](security-model.md#release-pipeline): what the workflows protect.

## All documents

| Document | Purpose | Who reads it |
| --- | --- | --- |
| [README.md](../README.md) | What the tool does, install, quick start, supported agents. Also the PyPI page, so it uses absolute links only. | Users |
| [dev/contributor-rules.md](dev/contributor-rules.md) | Rules and commands for coding agents. It is not called `AGENTS.md` because the repository root is also the plugin.  | AI agents, reviewers |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | Workflow, checks and pull request checklist. | Contributors |
| [SECURITY.md](../SECURITY.md) | How to report a vulnerability, supported versions. | Security reporters, users |
| [CHANGELOG.md](../CHANGELOG.md) | User-visible changes per version. | Users, maintainers |
| [docs/architecture.md](architecture.md) | Components, modules and core invariants. | Contributors, AI agents |
| [docs/data-flow.md](data-flow.md) | How capture, collect, check and export move data. | Contributors, AI agents |
| [docs/cli-and-mcp.md](cli-and-mcp.md) | CLI commands, flags, exit codes and error JSON; the `eatlas mcp` server, its tools, prompts and resources. | Contributors, skill authors, AI agents |
| [docs/storage-and-schemas.md](storage-and-schemas.md) | Evidence pack layout, JSON schemas and profile files. | Contributors, AI agents |
| [docs/security-model.md](security-model.md) | Threat model, implemented defenses with code locations, known gaps. | Contributors, reviewers |
| [docs/development.md](development.md) | Local setup, verification gates, test modules, fixtures, skips, benchmarks. | Contributors, AI agents |
| [docs/verification.md](verification.md) | Required checks and test scenarios per kind of change. | Contributors, reviewers |
| [docs/agents.md](agents.md) | Install, update and remove steps for each coding agent. | Users, contributors |
| [docs/adr/0001-http-stack.md](adr/0001-http-stack.md) | ADR: HTTP stack for guarded fetches. | Contributors |
| [docs/adr/0002-deterministic-anchors-and-verification.md](adr/0002-deterministic-anchors-and-verification.md) | ADR: deterministic anchors and citation verification. | Contributors |
| [docs/adr/0003-stdlib-mcp-server.md](adr/0003-stdlib-mcp-server.md) | ADR: standard-library MCP server (accepted, implemented in task 4.2a). | Contributors |
| [docs/adr/0004-zero-active-plugin-hooks.md](adr/0004-zero-active-plugin-hooks.md) | ADR: plugins define no active hooks. | Contributors, plugin reviewers |
| [docs/plan.md](plan.md) | The only to-do list: the maintainability phase, Beast mode and the other planned features, the security review gate, and every open follow-up and owner decision. | Everyone |
| [docs/roadmap.md](roadmap.md) | Where v0.1 stands: agents, plugin layout and the local MCP server. | Everyone |
| [docs/todo.md](todo.md) | Audit remediation record (Waves 1–5 complete) and the documentation rule. | Contributors, maintainers |
| [docs/dev/RELEASE.md](dev/RELEASE.md) | The owner's release guide. | Owner |
| [docs/dev/bugfix-workflow.md](dev/bugfix-workflow.md) | Tracker and resumable workflow for fixing the December 2026 bug-hunt findings. | Maintainers, agents fixing bugs |
| [docs/dev/TODO.md](dev/TODO.md) | Detailed notes for the pre-audit product follow-ups (Dependabot re-export, plugin icon). | Maintainers |
| [docs/dev/readme-research.md](dev/readme-research.md) | Notes from six reference READMEs that shaped the 0.1.0 README. | Maintainers |
| [docs/dev/release-notes-v0.1.0.md](dev/release-notes-v0.1.0.md) | Draft GitHub Release notes for 0.1.0. | Owner |
| [docs/audit/evidence-atlas-audit.md](audit/evidence-atlas-audit.md) | The line-by-line code audit that Waves 1–5 fix. | Contributors working on audit tasks |
| [docs/audit/bug-hunt-2026-12.md](audit/bug-hunt-2026-12.md) | Second line-by-line bug hunt on `main` after Waves 1–5: 25 reproduced findings, not yet fixed. | Contributors fixing bugs, maintainers |
| [docs/evidence/README.md](evidence/README.md) | Index of the evidence records for each milestone and PR. | Reviewers, maintainers |
| [bench/README.md](../bench/README.md) | Benchmark method, commands and results. | Contributors, users checking claims |
| [skills/evidence-atlas/SKILL.md](../skills/evidence-atlas/SKILL.md) | Skill: capture, check citations and export. References: [errors.md](../skills/evidence-atlas/references/errors.md), [schema.md](../skills/evidence-atlas/references/schema.md). | Agents using the tool, skill authors |
| [skills/eatlas-research/SKILL.md](../skills/eatlas-research/SKILL.md) | Skill: collect sources for a topic on explicit request. References: [workflow.md](../skills/eatlas-research/references/workflow.md), [source-selection.md](../skills/eatlas-research/references/source-selection.md). | Agents using the tool, skill authors |
| [tests/fixtures/m1/README.md](../tests/fixtures/m1/README.md), [tests/fixtures/schemas/README.md](../tests/fixtures/schemas/README.md) | What the test fixtures contain and where they come from. | Contributors writing tests |

The skill files are bundled into the wheel byte for byte and checked by `tools/skill_scan.py`. Edit them as product code, not as documentation.

## Keeping docs accurate

- Docs describe the code on `main`. Ground each statement in the code and name the file and function it comes from.
- Update the affected docs in the same pull request as any change to behavior, CLI or MCP contracts, or architecture. [docs/todo.md](todo.md#documentation-rule-applies-to-every-task-pr) lists which doc covers what.
- Never describe Wave 6–8 work or unmerged work as current. Put it in [docs/plan.md](plan.md), or label it "Planned".
- Evidence records under [docs/evidence/](evidence/README.md) are historical. Do not rewrite them to match later code; add a new note instead.
- Do not copy policy from docs/dev/contributor-rules.md, CONTRIBUTING.md or SECURITY.md into other pages. Link to it.
- Docs must pass `tests/test_docs_links.py` (every relative link and heading anchor resolves), `tests/test_repo_docs.py`, `uv run --locked ruff check .`, the full pytest suite and `python3 tools/skill_scan.py --format text`.
