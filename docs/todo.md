# Audit remediation history

**Open work is no longer tracked here.** Every open item from this page, together with the roadmap and the upgrade plans, is in [docs/plan.md](plan.md). This page keeps the record of what Waves 1–5 and the bug hunt fixed.

This page tracks progress on the [code audit](audit/evidence-atlas-audit.md), Waves 1–5. The [audit ledger](evidence/audit-ledger.md) has the per-finding detail, including the regression test and the failure observed before each fix. Each PR's evidence note is under [docs/evidence/](evidence/) (index: [docs/evidence/README.md](evidence/README.md)). Waves 1–5 are complete.

Last updated after PR #28 (task 4.2a): 1,675 offline tests passed and 19 skipped on macOS without PowerShell. The loopback suite passed 5.

## Progress

The audit lists 67 findings. Counts come from the Status column of the [audit ledger](evidence/audit-ledger.md):

| Status | Count |
| --- | --- |
| Fixed | 64 |
| Coverage added | 1 (H21) |
| Not reproduced | 1 (M3) |
| Deferred | 1 (H8) |
| Partial | 0 (M28 is now fixed) |
| Open | 0 |

## Done

| PR | Spec task | Findings |
| --- | --- | --- |
| #11 | 1.1 Citation verification | C1, H7, H9, M9, L6 fixed. H8 deferred |
| #12 | 1.2 Robots, scope, netguard | H1, H2, M1, L1 fixed. M3 not reproduced |
| #13 | 2.1 Transactional setup and uninstall | M19, M20, SH-01 |
| #14 | 1.3 HTML capture, decoding, decompression | H3, H4, H5, H6, M4, M5, M6, M7, M8, L2, L4, L5, F-02 |
| #15 | 5.1 Release, skill scanner, CI | H14–H18, M23–M27, L12–L16, and the version items of M28 |
| #18 | 5.2 Benchmarks and missing tests | H19, H20, L17, the bench and test items of M28 fixed. H21 coverage added |
| #19 | 2.3 Crawl wave isolation and self-healing resume | F-01, SH-03, review item R1 (except the in-flight race below), and the L3 stage race |
| #20 | 2.2 Self-healing doctor, pack, storage, models | H11, H13, M12, M13, M14, M21, L3, SH-02, SH-04, orphan clean-up, and the uninstall staging index |
| #22 | 3.1 Paging performance and boundary-safe escaping | H10, M11, perf P0 items 1–2 (paging cache, linear page fitting) |
| #23 | 3.2a Fetch, fuzzy and DOCX behavior | M2, M10, L7, F-05 (retries, circuit breaker, robots TTL), F-06 (DOCX fallback) |
| #25 | 3.2b Pure performance refactors | Perf P0 items 3–6, P1 and P2, behavior-preserving |
| #26 | 4.1 CLI machine contract and injection fencing | H12, M15, M16, M17, M18, M22, L10, L11 |
| #27 | 4.2b Skills, plugin manifests and launchers | L8, L9, Section 9.C items 1–3 |
| #28 | 4.2a Stdlib MCP server (`eatlas mcp`) | Section 9.B MCP server, REQ-5 |
| This page | Final docs pass | Handbook re-verified against `main`, Waves 6–8 to-do added to the roadmap |

## Still to do

Moved to [docs/plan.md](plan.md), the single to-do list, on 2026-12-09.

## Documentation rule (applies to every task PR)

Each PR that changes behavior, a CLI or MCP contract, or the architecture updates the affected handbook docs in the same PR. Reviewers check that the docs match the code before approving. Describe only merged behavior as current; anything not yet on `main` is labeled "Planned" or stays in [docs/roadmap.md](roadmap.md).

| Doc | Covers | Update when a task changes |
| --- | --- | --- |
| [docs/architecture.md](architecture.md) | Components, modules, core invariants | Module boundaries, invariants, new modules such as `mcp_server.py` (4.2) |
| [docs/data-flow.md](data-flow.md) | Capture, collect, check and export flows | Paging (3.1), fetch behavior (3.2a), any pipeline step |
| [docs/cli-and-mcp.md](cli-and-mcp.md) | Commands, flags, exit codes, error JSON, MCP tools | Any CLI flag, output or error code (4.1), MCP tools (4.2) |
| [docs/storage-and-schemas.md](storage-and-schemas.md) | Pack layout, schemas, profile files | `schemas/`, pack files, manifest fields (4.1) |
| [docs/security-model.md](security-model.md) | Threats, defenses, known gaps | Network policy, escaping and fencing (3.1, 4.1), scanner rules, any follow-up below that closes |
| [docs/development.md](development.md) | Setup, gates, test modules, skips | New test modules, gates or skip conditions |
| [docs/adr/](adr/) | Design decisions | A new or reversed decision gets an ADR |
| [docs/agents.md](agents.md) | Per-agent install steps | Skills, launchers or manifests (4.2) |

## Decisions for the owner

Moved to [docs/plan.md](plan.md#decisions-for-the-owner), the single to-do list, on 2026-12-09.

## Follow-ups raised in review

Moved to [docs/plan.md](plan.md#open-follow-ups), the single to-do list, on 2026-12-09.

## Product follow-ups (pre-audit)

Moved to [docs/plan.md](plan.md#tests-ci-and-release), the single to-do list, on 2026-12-09. The detailed notes stay in [docs/dev/TODO.md](dev/TODO.md).

## Follow-ups from Wave 4

Moved to [docs/plan.md](plan.md#mcp-server), the single to-do list, on 2026-12-09.

## Bug hunt, December 2026

A second line-by-line review of `main` at `9b6c38c` found 25 reproduced defects: 6 high, 7 medium and 12 low. Each one has a trigger, the observed and expected results, and a suggested fix in [docs/audit/bug-hunt-2026-12.md](audit/bug-hunt-2026-12.md). All 25 are fixed, test first, with an independent review, in PRs #33 to #38. [docs/dev/bugfix-workflow.md](dev/bugfix-workflow.md) has the tracker and the workflow used.

- [x] **High, citation checks:** B1, B2, B3 and B4 (PR #38).
- [x] **High, capture:** A1 and A3 (PR #37).
- [x] **Medium:** A2 and A8 (#37), A4 and A7 (#35), A5 (#34), B5 and B6 (#38).
- [x] **Low:** A6 and A10 (#34), A9 (#35), B7, C2, C5 and C6 (#36), C3, C4, C7 and C8 (#33).
- [x] **Owner decisions:** B4 uses word boundaries, except in scripts written without spaces. B5 maps superscripts and subscripts inside `normalize_text`, and `PARSER_VERSION` is now "3". Both are recorded in [ADR 0002](adr/0002-deterministic-anchors-and-verification.md).
