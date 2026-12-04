# Audit remediation to-do

This page tracks progress on the [code audit](audit/evidence-atlas-audit.md), Waves 1–5. The [audit ledger](evidence/audit-ledger.md) has the per-finding detail, including the regression test and the failure observed before each fix. Each PR's evidence note is under [docs/evidence/](evidence/) (index: [docs/evidence/README.md](evidence/README.md)). Waves 1–5 are complete. The follow-ups below stay open, and the Waves 6–8 upgrade tasks are listed in [docs/roadmap.md](roadmap.md#planned-waves-68).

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

Every Wave 1–5 task has landed. What remains:

- the owner decisions and follow-ups below;
- the upgrade work for Waves 6–8, whose to-do list is in [docs/roadmap.md](roadmap.md#planned-waves-68).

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

- [ ] **H8**: two quotes that each contain one backtick fail closed, matching CommonMark. Escaped backticks verify. Choose (a) accept this as resolved, or (b) add a hint to the check output.
- [ ] **Branch protection**: add the new `lint` CI job as a required status check. Ruff no longer runs in the 16 test lanes.

## Follow-ups raised in review

- [x] **R1** (task 2.3, PR #19): a relative redirect `Location` with an encoded colon (`a%3Ab`) caused an already-collected page to be fetched again. Fixed: `Crawl.key()` canonicalizes keys the same way everywhere.
- [ ] **R1 remainder**: an in-flight race keyed in `fetch.py` can still send two requests for one page, although the results merge into one source (see the [ledger](evidence/audit-ledger.md#findings-raised-in-review)).
- [x] Task 2.2 (PR #20): `.eatlas-uninstall-*` staging folders keep an `index.json` of original paths, and `doctor` and `uninstall` report leftover staging folders.
- [ ] Still open after task 2.2: on POSIX, restore staged files with a no-replace move (`os.link` plus `unlink`). `_Staging.restore` in `uninstall.py` still checks for an existing file and then calls `os.rename`. Planning still runs before the install lock is taken.
- [x] Task 4.1 (PR #26): `style_scan_capped` is listed in the MANIFEST warnings (`render.py`).
- [x] `<dialog>` without `open` (and a `<title>` inside `<body>`) is hidden text (audit A3-1, branch `fix/audit-capture`). `color:#0000` and `hsla(…, 0)` were fixed in bug hunt A2 review round 1 (`test_a2_review_more_hiding_forms_are_excluded_and_flagged`).
- [ ] HTML hiding that is still not detected:
  - compound, descendant, tag and attribute `<style>` selectors;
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
- [ ] **Plugin icon**: `claude plugin validate .` warns `ICON_MISSING`. Add a square PNG (512 to 2048 px, under 2 MB) at `.claude-plugin/icon.png` before submitting to a plugin directory.

## Code and doc mismatches found while writing the handbook

Writing the handbook against `main` at `059639c` turned up these mismatches. Each is listed under the task that should fix it. The handbook describes current behavior and links here.

- [x] **Task 4.1 (M15):** `capture --max-bytes` accepts up to 5,242,880, but URL capture and `collect` are capped at 5,000,000 by `crawl.Settings`.
- [x] **Task 4.1:** `show --json` returns escaped text and `read --json` returns raw text. The `evidence-atlas` skill tells agents to copy quotes from `show --json`.
- [x] **Task 4.1 (M17):** `pack`, `read`, `show` and `export` never emit JSON errors, even with `--json`.
- [x] **Task 4.1 (M22):** schema drift in `schemas/seeds.schema.json`:
  - The URL pattern is case-sensitive, while the model is case-insensitive.
  - There are no length limits for `url` (8,192 in the model) or `why` (4,000).
  - Up to 25 seeds are allowed at any depth, while the code allows 25 only at depth 2.
  - `evidence.schema.json` requires `schema_version` and `untrusted`, which the model defaults. Some model-only rules have no schema form.
- [x] **Task 4.1 or 4.2:** the cursor does not encode `--max-tokens`, but the skill reference `references/schema.md` says to keep the same token budget. A `read --json` cursor fails in human-mode `read` and in `show`.
- [ ] **Task 4.2 (partly done in PR #27):** setup's `UV_MISSING` `next_action` is still a `curl … | sh` installer command (`_uv_missing` in `setup.py`). Both skills and `references/errors.md` now tell agents to show the uv install page and never run it. Changing `next_action` itself to a link is still open.
- [x] **Task 4.1:** `eatlas pack` overwrites `REPORT_TEMPLATE.md`, while `doctor --fix` keeps an existing one. Decide on one rule.
- [ ] **Doctor:** doctor and uninstall recognize `<64 hex>.json` cache entries, but nothing writes them.
- [ ] **Fetch:** `fetch.USER_AGENT` hardcodes version `/0.1` and a lowercase repository URL.
- [ ] **Models:** `render_required` is declared in `models.Outcome` but never produced.

The checked items above were closed by PR #26 (task 4.1) and PR #27 (task 4.2b): M15, M17 and M22 are FIXED in the [ledger](evidence/audit-ledger.md); `show --json` returns raw `text` plus `display_text`; `references/schema.md` documents that the cursor is bound to the pack digest, selectors and cutting mode and that `--max-tokens` may change between pages; and `pack` keeps an edited `REPORT_TEMPLATE.md`.

## Follow-ups from Wave 4

Raised by the independent reviews of tasks 4.2a and 4.2b (see [wave-4-task-2a.md](evidence/wave-4-task-2a.md#independent-review-fixes-2026-12-01) and [wave-4-task-2b.md](evidence/wave-4-task-2b.md#independent-review-fixes-2026-12-01)). None blocks use.

- [ ] **MCP batches:** `2025-03-26` is negotiated, and that revision requires servers to accept JSON-RPC batches, but `mcp_server.py` refuses every batch with `-32600`, including a batch of only notifications. Either process each element and reply with an array, or stop negotiating `2025-03-26`.
- [ ] **MCP line limit:** a line of exactly 8 MiB is accepted with `\n` but refused with `\r\n`, while `docs/cli-and-mcp.md` says the line ending does not count.
- [ ] **MCP error envelope and the spec:** the server uses `details.param`, where the original spec names `details.field`, and nests `call_template` under `details`. `INVALID_INPUT` errors (for example `Depth 0 permits at most 8 seeds`) get no `call_template`. Record the choice in ADR 0003, or align the code.
- [ ] **MCP `out` paths:** an absolute `out` can create a pack folder anywhere in home (for example `~/.ssh` when it does not exist). The pack files are inert. Consider limiting absolute `out` to the runs folder, and checking containment before resolving links so `UNSAFE_PATH` messages don't show resolved link targets.
- [ ] **`eatlas_job_status`:** not implemented. Collection runs to completion inside one `tools/call`. Planned with Wave 6.3.
- [ ] **`run.ps1` shims:** on Windows the PATH lookup finds only `eatlas.exe`, so an `eatlas.cmd` or `eatlas.bat` shim is not found. uv installs `eatlas.exe`; revisit if another installer ships a shim.
- [ ] **Antigravity starter prompt:** `/eatlas-research …` was not tried in a real Antigravity session.
- [ ] **Flaky timing test:** `test_m2_citations.py::test_c1_many_unclosed_comments_stay_linear` allows 5 s and took 5.3 s on a `macos-15-intel` CI runner (PR #27). Make the bound relative to a baseline, or raise it.
- [ ] **CI capacity:** `macos-latest` (arm64) jobs were cancelled with "The job was not acquired by Runner of type hosted" during PR #27. Rerun the failed jobs when this happens; it is not a test failure.

## Bug hunt, December 2026

A second line-by-line review of `main` at `9b6c38c` found 25 reproduced defects: 6 high, 7 medium and 12 low. Each one has a trigger, the observed and expected results, and a suggested fix in [docs/audit/bug-hunt-2026-12.md](audit/bug-hunt-2026-12.md). All 25 are fixed, test first, with an independent review, in PRs #33 to #38. [docs/dev/bugfix-workflow.md](dev/bugfix-workflow.md) has the tracker and the workflow used.

- [x] **High, citation checks:** B1, B2, B3 and B4 (PR #38).
- [x] **High, capture:** A1 and A3 (PR #37).
- [x] **Medium:** A2 and A8 (#37), A4 and A7 (#35), A5 (#34), B5 and B6 (#38).
- [x] **Low:** A6 and A10 (#34), A9 (#35), B7, C2, C5 and C6 (#36), C3, C4, C7 and C8 (#33).
- [x] **Owner decisions:** B4 uses word boundaries, except in scripts written without spaces. B5 maps superscripts and subscripts inside `normalize_text`, and `PARSER_VERSION` is now "3". Both are recorded in [ADR 0002](adr/0002-deterministic-anchors-and-verification.md).

## Follow-ups from the bug-hunt fixes

Found by the coders and reviewers while fixing the bug hunt. None blocks use. Each group's evidence note under [docs/evidence/](evidence/README.md) has the detail.

- [ ] **Dependency cooldown override:** remove the `exclude-newer-package` entry for `lxml-html-clean` from `pyproject.toml` once 0.4.7 is older than 14 days (after 2026-12-10), then re-lock.
- [ ] **CI load:** `ci.yml` runs the full matrix on every push to every branch as well as on pull requests, so a branch with an open PR queues each macOS job twice. Consider limiting `push` to `main`. On PRs #40 and #41, macOS arm64 jobs also waited for a runner and were cancelled ("The job was not acquired by Runner of type hosted even after multiple attempts"); the duplicate push runs double that queue.
- [ ] **Skill scanner:** `$s = irm …; iex $s` and the same split across statements are not caught. Launchers using `socat`, `telnet` or `openssl s_client` pass the network rule. An image whose first bytes match its extension is not checked past the signature.
- [ ] **Capture CSS:** the `font: 0/0` shorthand, `matrix()` with a zero determinant, `inset()` given in lengths, large positive off-screen shifts, an unterminated `clip-path:inset(50%` and an inherited `color: transparent` that a child resets are not handled. `color-mix()` with a transparent operand hides as a false positive.
- [ ] **Citation checks:** `<q>…</q>`, `‘…’`, `‚…‘` and `″…″` before an anchor are not checked as quotes. Nor are `*"quote"*` and link-definition titles. In scripts written without spaces, a quote can still cut a word (安全 inside 不安全), because telling those apart needs word segmentation. A Korean quote that drops a particle fails. `A » B » C [S1#B1]` breadcrumbs fail closed.
- [ ] **Check speed:** `eatlas check` parses the report with markdown-it, which costs about 10 µs a byte on hostile input: 52.6 s for a 5 MiB crafted report, against 1.3 s before. Ordinary prose costs about 1.7 times as much as before.
- [ ] **Uninstall:** `--purge` still removes an unreadable file inside an otherwise valid run, as before the fixes.

## Release prep audit, December 2026

A read-only audit before the 0.1.0 release ([docs/dev/bugfix-workflow.md](dev/bugfix-workflow.md) has the tracker). The high and medium findings and the cheap low ones are fixed in the release-prep PRs. These stay open:

- [ ] **A3-5, capture:** `<select>` options and ruby annotations are joined to the neighbouring text with no separator. `<option>Low dose</option><option>High dose</option>` becomes `Low doseHigh dose`, so a correct quote of `Low dose` is not found.
- [ ] **A3-7, `INDEX.md`:** "Read in order" sorts by relevance score. Seeds always score 0, so the seed pages the user approved come last, and sources with no text (`network_error`, `blocked`) are listed too.
- [ ] **Capture:** a footnote marker now reads as a Unicode superscript (`sharply[³]`), so a quote that copies it as `[3]` fails. Document this. A `<title>` inside `<math>` is flagged hidden with no test for it.
- [ ] **Link text relevance:** block text writes `<sup>`/`<sub>` as Unicode script characters, but the link text that `collect` scores for relevance is still plain (`H2O` where the block reads `H₂O`). This affects only crawl order, not verification (Codex review on #41).
- [ ] **MCP `out`:** `%USERPROFILE%\AppData\LocalLow` is not refused. `resume` can still write into a pack the user already placed inside a dot folder.
- [ ] **Setup:** an install whose launcher bytes are unchanged keeps mode 0600, because `doctor` compares bytes only, so upgraded users get the 0700 launcher mode only when the file changes.
- [ ] **Output escaping:** `render.CONTROL_CHARACTERS` leaves out U+200E, U+200F and U+061C. The human output of `capture`, `collect` and `export` still prints paths unescaped.
- [ ] **CI:** the artifact uploads after the determinism step have no `if: always()`, so a lane that fails that step uploads no manifest.
- [ ] **Python cap:** `uv` ignores the `<3.15` upper bound in `requires-python`; only pip enforces it.
- [ ] **Agent hosts:** re-run the GitHub Copilot CLI and Factory Droid plugin installs on the root plugin layout.
- [ ] **Injection scan gaps (older than 0.1.0):** a subscript right after a trigger word (`instructions₁`) is not flagged, because `_` is a word character. Nor is a script character between the trigger words (`Ignore² previous instructions`, `you⁺ are now`), because `\s+` fails. One option is a third scan form with script characters replaced by a space.
- [ ] **Uninstall, empty agent folders:** setup creates `~/.claude/skills` and `~/.agents/skills` when they are missing, but the install manifest does not record that, so `eatlas uninstall --yes` leaves them behind empty. Record the folders setup created and remove them when empty. The [uninstall reference](cli-and-mcp.md#uninstall) describes the current behavior.
- [ ] **MCP `out` with `~`:** `eatlas_capture` refuses `out: "~/runs/x"` with `INVALID_ARGUMENTS` ("out must be a run ID … or an absolute path"). An agent that copies a shell-style path gets one wasted call. Consider expanding a leading `~` to the home folder, or naming the two accepted forms in the tool's input schema.
- [ ] **Flaky test:** `test_m2_collect.py::test_collect_resumes_after_termination_without_revisiting_finished_pages[first-followed]` failed once on CI (macOS, Python 3.12, PR #40) with one extra `/wetlands-station-a` request counted for the resumed run. Every other request count matched. It passed 30 out of 30 local runs, and no earlier CI run had failed on it. Likely causes: a request from the terminated first process that the fixture records after the `before_resume` snapshot, or a retry after a refused connection on a loaded runner. Make the fixture wait until no handler is active before the snapshot.
