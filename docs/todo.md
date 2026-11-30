# Audit remediation to-do

This page tracks progress on the [code audit](audit/evidence-atlas-audit.md), Waves 1–5. The [audit ledger](evidence/audit-ledger.md) has the per-finding detail, including the regression test and the failure observed before each fix. Each PR's evidence note is under [docs/evidence/](evidence/) (index: [docs/evidence/README.md](evidence/README.md)). Waves 6–8 (HTML5 engine, sharding and scaling, distributed crawl, installer and root plugin, market features) will get a fresh spec after Wave 5 lands; see [docs/roadmap.md](roadmap.md).

Last updated after PR #23 (`main` at `ebc39f3`): 1,462 offline tests passed, 14 skipped. The loopback suite passed 5.

## Progress

The audit lists 67 findings. Counts come from the Status column of the [audit ledger](evidence/audit-ledger.md):

| Status | Count |
| --- | --- |
| Fixed | 54 |
| Coverage added | 1 (H21) |
| Not reproduced | 1 (M3) |
| Deferred | 1 (H8) |
| Partial | 0 (M28 is now fixed) |
| Open | 10 (H12, M15–M18, M22, L8–L11) |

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

## Still to do

Tasks that own different files can run in parallel.

| Spec task | Findings | Main files | Can run with |
| --- | --- | --- | --- |
| 3.2b Pure performance refactors | Remaining perf P0 items 3–6, P1 and P2 | `check.py`, `html_capture.py`, `crawl.py`, `pack.py`, `robots.py`, `frontier.py`, `anchors.py`, `docx_export.py`, `fetch.py`, `decode.py` | 4.1, if 3.2b leaves `render.py` and `paging.py` alone |
| 4.1 CLI machine contract and injection fencing | H12, M15, M16, M17, M18, M22, L10, L11 | `cli.py`, `errors.py`, `render.py`, `paging.py`, `schemas/` | 3.2b |
| 4.2 Stdlib MCP server, skills and plugin parity | L8, L9, MCP server | new `mcp_server.py`, skills, launchers, manifests | after 4.1 |
| Final docs pass (after Wave 5 is green) | None: documentation | `docs/` handbook, `README.md` | after every task above |

Next batch: 3.2b and 4.1 together. 4.2 follows 4.1.

The final docs pass re-verifies every handbook doc listed in [docs/README.md](README.md) against `main`, regenerates the CLI command and flag tables in [docs/cli-and-mcp.md](cli-and-mcp.md) from `src/evidence_atlas/cli.py`, updates the diagrams in [docs/architecture.md](architecture.md) and [docs/data-flow.md](data-flow.md), removes "Planned" labels for features that landed (and adds them for anything that did not), and runs the doc gates: `tests/test_docs_links.py`, `tests/test_repo_docs.py`, ruff, the full pytest suite and `tools/skill_scan.py`.

## Documentation rule (applies to every remaining Wave 1–5 task)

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

- [ ] **H8**: two quotes that each contain one backtick fail closed, matching CommonMark. Escaped backticks verify. Choose (a) accept this as resolved, or (b) add a hint to the check output.
- [ ] **Branch protection**: add the new `lint` CI job as a required status check. Ruff no longer runs in the 12 test lanes.

## Follow-ups raised in review

- [x] **R1** (task 2.3, PR #19): a relative redirect `Location` with an encoded colon (`a%3Ab`) caused an already-collected page to be fetched again. Fixed: `Crawl.key()` canonicalizes keys the same way everywhere.
- [ ] **R1 remainder**: an in-flight race keyed in `fetch.py` can still send two requests for one page, although the results merge into one source (see the [ledger](evidence/audit-ledger.md#findings-raised-in-review)).
- [x] Task 2.2 (PR #20): `.eatlas-uninstall-*` staging folders keep an `index.json` of original paths, and `doctor` and `uninstall` report leftover staging folders.
- [ ] Still open after task 2.2: on POSIX, restore staged files with a no-replace move (`os.link` plus `unlink`). `_Staging.restore` in `uninstall.py` still checks for an existing file and then calls `os.rename`. Planning still runs before the install lock is taken.
- [ ] Task 4.1: list `style_scan_capped` in the MANIFEST warnings (`render.py`).
- [ ] HTML hiding that is still not detected:
  - compound, descendant, tag and attribute `<style>` selectors;
  - `<dialog>` without `open`;
  - `color:#0000` and `hsla(…, 0)`;
  - `height:0;overflow:hidden`;
  - CSS escapes;
  - `<col>` with `visibility:collapse`;
  - `@media` and `@supports` rules;
  - invalid later values on `color`, `clip` and `transform`.
- [ ] Skill scanner gaps that are accepted for now: `eval` followed only by literal words, ``eval echo `cat ./local` `` in prose, and `| nice sh`, `| stdbuf sh` and `| busybox sh`.
- [ ] Install smoke fails when the `--constraints` path contains a space. This happens on `main` too.
- [ ] gb18030 decoding has small differences from the WHATWG decoder on malformed four-byte prefixes.

## Follow-ups from waves 3.1 and 3.2a

- [ ] **Paging cache tests:** nothing yet covers threaded access or the 128 MiB byte bound (`paging.py`). A single CLI call gains only about 13%, because each process starts with an empty cache. The planned MCP server is the long-lived caller that benefits.
- [ ] **Small escaped budgets:** an escaped page must hold a whole anchor look-alike. Budgets from about 77 to 99 now fail with `Token budget is too small for one evidence entry` instead of showing half an anchor. Task 4.1 could raise the minimum for `--max-tokens` in escaped mode.
- [ ] **Fetch retry load:** an origin that alternates failures and successes never trips the breaker. It can receive up to 18 page requests per URL (6 hops × 3 attempts), and robots.txt can add the same again.
- [ ] **Fuzzy report cap:** on adversarial reports, later quotes may get no approximate suggestion once the per-report work budget is spent. This is documented in `docs/data-flow.md`.
- [ ] **In-flight redirect race (from R1):** still open in `fetch.py`. Shared hops are keyed by the URL object, so `a%3Ab` and `a:b` can each send a request.

## Product follow-ups (pre-audit)

These predate the audit. The full notes, with the exact commands and file paths, are in [docs/dev/TODO.md](dev/TODO.md), which `tests/test_distribution_readme.py` requires to exist.

- [ ] **Demo GIF**: record a 20-second GIF of the caught-quote demo (`quote_mismatch` with exit code 4, then `verified` with exit code 0) with `bench/demo.py` and `bench/render_gif.py`, keep it under 300 KB, embed it in `README.md` and update `tests/test_distribution_readme.py`, which currently rejects a GIF in the README.
- [ ] **Dependabot re-export**: Dependabot uv PRs update `uv.lock` but not `requirements-release.txt`, so each fails `tools/check_release_lock.py` until someone re-exports the file on the PR branch. A workflow could automate this.
- [ ] **Plugin icon**: `claude plugin validate ./plugins/evidence-atlas` warns `ICON_MISSING`. Add a square PNG (512 to 2048 px, under 2 MB) at `plugins/evidence-atlas/.claude-plugin/icon.png` before submitting to a plugin directory.

## Code and doc mismatches found while writing the handbook

Writing the handbook against `main` at `059639c` turned up these mismatches. Each is listed under the task that should fix it. The handbook describes current behavior and links here.

- [ ] **Task 4.1 (M15):** `capture --max-bytes` accepts up to 5,242,880, but URL capture and `collect` are capped at 5,000,000 by `crawl.Settings`.
- [ ] **Task 4.1:** `show --json` returns escaped text and `read --json` returns raw text. The `evidence-atlas` skill tells agents to copy quotes from `show --json`.
- [ ] **Task 4.1 (M17):** `pack`, `read`, `show` and `export` never emit JSON errors, even with `--json`.
- [ ] **Task 4.1 (M22):** schema drift in `schemas/seeds.schema.json`:
  - The URL pattern is case-sensitive, while the model is case-insensitive.
  - There are no length limits for `url` (8,192 in the model) or `why` (4,000).
  - Up to 25 seeds are allowed at any depth, while the code allows 25 only at depth 2.
  - `evidence.schema.json` requires `schema_version` and `untrusted`, which the model defaults. Some model-only rules have no schema form.
- [ ] **Task 4.1 or 4.2:** the cursor does not encode `--max-tokens`, but the skill reference `references/schema.md` says to keep the same token budget. A `read --json` cursor fails in human-mode `read` and in `show`.
- [ ] **Task 4.2:** setup's `UV_MISSING` `next_action` is a `curl … | sh` installer command. Agents must show it to the user and never run it. Consider wording it as a link to the uv install page.
- [ ] **Task 4.1:** `eatlas pack` overwrites `REPORT_TEMPLATE.md`, while `doctor --fix` keeps an existing one. Decide on one rule.
- [ ] **Doctor:** doctor and uninstall recognize `<64 hex>.json` cache entries, but nothing writes them.
- [ ] **Fetch:** `fetch.USER_AGENT` hardcodes version `/0.1` and a lowercase repository URL.
- [ ] **Models:** `render_required` is declared in `models.Outcome` but never produced.
