# Evidence records

[the contributor rules](../dev/contributor-rules.md) requires every change to record its commands, environment, results and untested cases in this folder. Each note describes the branch it was written on, at the time it was written. Historical notes are never rewritten to match later code; read the code on `main`, or the handbook in [docs/README.md](../README.md), for current behavior.

"Historical" means the note is a closed record of one milestone or pull request. "Living" means the file is updated as work continues.

| File | What it records | Commit or date stated inside | Kind |
| --- | --- | --- | --- |
| [M0.md](M0.md) | Milestone M0: repository preflight and the HTTP transport decision (see [ADR 0001](../adr/0001-http-stack.md)). | Branch `feat/evidence-atlas-v0.1` | Historical |
| [M1.md](M1.md) | Milestone M1: offline evidence packs, capture P0 verification with a socket-blocking audit hook. | Fixed clock `1577836800` | Historical |
| [M2.md](M2.md) | Milestone M2: the `check` and `cite` citation gate and guarded collection. | `b281876`, 2026-11-27 | Historical |
| [M3.md](M3.md) | Milestone M3: skills, `setup` and `doctor` repair (PR #1). | `c8660a6`, 2026-11-28 | Historical |
| [M4.md](M4.md) | Milestone M4: security and performance evidence, independent review and hosted CI (PR #3). | `073140f`, `107cd2c`, 2026-11-28 | Historical |
| [M5.md](M5.md) | Milestone M5: release preparation; artifacts built and tested locally, nothing published. | Branched from `34d6039` | Historical |
| [production.md](production.md) | `feat/production-readiness`: Dependabot alert fixes, repository rename, `eatlas uninstall`, README rewrite. | Branched from `e18cb8a`, 2026-11-29 | Historical |
| [distribution.md](distribution.md) | `feat/distribution`: PyPI and Claude Code marketplace distribution. | Branched from `f4311cf`, 2026-11-28 | Historical |
| [agent-plugins.md](agent-plugins.md) | `feat/agent-plugins`: native plugin manifests and host checks per agent. | Branched from `82bde2d`, 2026-11-29 | Historical |
| [audit-ledger.md](audit-ledger.md) | Status of all 67 audit findings plus review findings (R1), with the regression test and observed failure for each. | Audit verified at `8e81b30` | Living |
| [wave-1-task-1.md](wave-1-task-1.md) | Audit task 1.1, citation verification (PR #11). | Branched from `8e81b30` | Historical |
| [wave-1-task-2.md](wave-1-task-2.md) | Audit task 1.2, robots groups, seeds-only scope, robots limits, netguard (PR #12). | Branched from `53596be` | Historical |
| [wave-1-task-3.md](wave-1-task-3.md) | Audit task 1.3, HTML capture, charset and decompression hardening (PR #14). | Branched from `fc47009` | Historical |
| [wave-2-task-1.md](wave-2-task-1.md) | Audit task 2.1, transactional setup and staged uninstall (PR #13). | Branched from `fc47009` | Historical |
| [wave-2-task-2.md](wave-2-task-2.md) | Audit task 2.2, self-healing doctor, packs, storage and models (PR #20). | Branched from `ffc3c7e` | Historical |
| [wave-2-task-3.md](wave-2-task-3.md) | Audit task 2.3, crawl wave isolation, self-healing resume, redirect keys (PR #19). | Branched from `ffc3c7e` | Historical |
| [wave-3-task-1.md](wave-3-task-1.md) | Audit task 3.1, paging escaping, separators, paging cache and linear fitting (PR #22). | Branched from `d27efa0` | Historical |
| [wave-3-task-2a.md](wave-3-task-2a.md) | Audit task 3.2a, fetch retries, circuit breaker, fuzzy budgets, DOCX fallback and metadata (PR #23). | Branched from `d27efa0` | Historical |
| [wave-3-task-2b.md](wave-3-task-2b.md) | Audit task 3.2b, behavior-preserving performance refactors in capture, check, robots, frontier, decode, DOCX and crawl staging (PR #25). | Branched from `04fb943` | Historical |
| [wave-4-task-1.md](wave-4-task-1.md) | Audit task 4.1, CLI machine contract, error envelope, export, show raw text, limits, schemas and untrusted-content fencing. | Branched from `04fb943` | Historical |
| [wave-4-task-2a.md](wave-4-task-2a.md) | Audit task 4.2a, the stdlib MCP STDIO server `eatlas mcp`. | Branched from `f609af6` | Historical |
| [wave-4-task-2b.md](wave-4-task-2b.md) | Audit task 4.2b, skills, manifests, launcher L8/L9 fixes. | Branched from `f609af6` | Historical |
| [mcp-sigint-race.md](mcp-sigint-race.md) | `eatlas mcp` could miss a SIGINT that landed just before a blocking read and hang (CI on PR #29). | Branched from `ad0d6dc` | Historical |
| [final-docs-pass.md](final-docs-pass.md) | Final docs pass after Waves 1–5: handbook re-check, to-do and ledger counts, Waves 6–8 roadmap, CLAUDE.md. | Stacked on task 4.2a | Historical |
| [wave-5-task-1.md](wave-5-task-1.md) | Audit task 5.1, release tooling, CI and skill scanner (PR #15). | Branched from `fc47009` | Historical |
| [wave-5-task-2.md](wave-5-task-2.md) | Audit task 5.2, benchmarks and missing tests (PR #18). | Branched from `ffc3c7e` | Historical |
| [bughunt-ci-bench.md](bughunt-ci-bench.md) | Bug hunt 2026-12, group G1: CI shell and warnings, bench GIF write and install report (C3, C4, C7, C8). | Branched from `e02b733` | Historical |
| [bughunt-skill-scan.md](bughunt-skill-scan.md) | Bug hunt group G2, skill scanner: A5, A6, A10. | Branched from `e02b733` | Historical |
| [bughunt-collection.md](bughunt-collection.md) | Bug hunt 2026-12, collection: robots.txt group bleed and spaces (A4), `same-origin` HTTPS upgrade (A7), empty and NUL-padded gzip bodies (A9). | Branched from `e02b733` | Historical |
| [bughunt-mcp-cli-profile.md](bughunt-mcp-cli-profile.md) | Bug hunt 2026-12 group G4: MCP whole-number integers (C2), `prompts/get` arguments (C5), CLI JSON with lone surrogates (C6), unreadable run folders in `doctor` and `uninstall` (B7). | Branched from `e02b733` | Historical |
| [bughunt-capture.md](bughunt-capture.md) | Bug hunt 2026-12 group G5, HTML capture fixes A1, A2, A3 and A8. | Branched from `e02b733` | Historical |
| [bughunt-check.md](bughunt-check.md) | Bug hunt B1–B6: citation checks mask only parsed literals, read every visible quotation mark, match at word boundaries, keep superscripts distinct (parser version 3) and strip container prefixes. | Branched from `e02b733` | Historical |
| [bughunt-check.md](bughunt-check.md) | Bug hunt B1–B6 and review round 1: citation checks mask only parsed literals and end HTML constructs where browsers do, read entity, fullwidth, guillemet, corner-bracket and escaped quotation marks, match at word boundaries in spaced scripts, keep superscripts distinct (parser version 3) and strip container prefixes. | Branched from `e02b733` | Historical |
| [release-prep.md](release-prep.md) | Release prep before 0.1.0: Python 3.14 support, 0.1.0 changelog, local-state guards, the determinism gate (audit A1-3) and CodeQL alerts #1 and #2. | Branched from `93faf33` | Historical |
| [root-plugin-layout.md](root-plugin-layout.md) | Roadmap 7.1: the repository root is the plugin (superpowers layout), contributor rules moved out of `AGENTS.md`, shorter README; host checks for Claude Code, Codex and Antigravity. | Stacked on `fix/release-prep` | Historical |
| [audit-capture.md](audit-capture.md) | Audit A3-1, A3-2, A3-3 and A2-2: closed dialogs and body titles are hidden text, `<sup>`/`<sub>` text uses Unicode script forms (parser version 3, unreleased), the `<meta>` charset prescan follows WHATWG, and invalid charset labels are not echoed. | Branched from `93faf33` | Historical |
| [audit-cli-mcp.md](audit-cli-mcp.md) | Audit fixes for the CLI, MCP and profile: MCP `out` refused in agent and tool configuration folders (A2-1), PySocks warning kept off stderr (A1-2), no Click sentinel in `schema cli` (A3-4), empty `cite` quote (A3-6), escaped terminal controls in paths (A2-3), executable skill launchers (A1-5) and clearer setup, doctor and uninstall messages (A1-4, A1-6, A1-7). | Branched from `93faf33` | Historical |
| [release-v0.1.0-prep.md](release-v0.1.0-prep.md) | Release audit A1 to A7 with evidence, the TestPyPI trusted-publishing rehearsal, the VHS-recorded README demo, the README rewrite and absolute-link checks. | Branched from `c8ed765` | Historical |
| [readme-team-update.md](readme-team-update.md) | PyPI badges and README polish after two README pushes to `main` (PR #46). | Rebuilt on `adf9224`, 2026-12-05 | Historical |
| [agent-compat.md](agent-compat.md) | Agent statuses re-checked with host checks in disposable profiles, new agents (OpenClaw, Hermes Agent, Qwen Code and others) and the Gemini extension manifest. | Branched from `adf9224`, 2026-12-05 | Historical |
| [filelock-lock-bump.md](filelock-lock-bump.md) | `filelock` 4.2.10 to 4.3.1 in `uv.lock` for 30 Dependabot alerts; it is only in the `audit` group, not in the wheel. | Branched from `ad5e6b1`, 2026-12-09 | Historical |
| [unified-plan.md](unified-plan.md) | One to-do list in `docs/plan.md`: a critical maintainability phase first, then the Beast mode plan, the security review gate, Waves 6–8 and every open follow-up. | Branched from `f5eedd2`, 2026-12-09 | Historical |

PR numbers for the wave notes come from the merge commits on `main` (`git log --oneline`). Progress across the audit is summarized in [docs/todo.md](../todo.md).

## Adding a note

Name the file after the milestone or audit task, state the branch and base commit, the environment (OS, Python, uv and host versions), each command with its result, the skips, and what was not tested. Add a row to the table above in the same pull request. Keep local profile contents and private data out of the note.
