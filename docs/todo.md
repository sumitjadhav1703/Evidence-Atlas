# Audit remediation to-do

This page tracks progress on the [code audit](audit/evidence-atlas-audit.md), Waves 1–5. The [audit ledger](evidence/audit-ledger.md) has the per-finding detail, including the regression test and the failure observed before each fix. Each PR's evidence note is under [docs/evidence/](evidence/). Waves 6–8 (HTML5 engine, sharding and scaling, distributed crawl, installer and root plugin, market features) will get a fresh spec after Wave 5 lands.

Last updated after PR #15 (`main` at `03d85c3`): 1,127 offline tests passed, 12 skipped. The loopback suite passed 5. The skill scan passed.

## Progress

The audit lists 67 findings:

| Status | Count |
| --- | --- |
| Fixed | 38 |
| Not reproduced | 1 (M3) |
| Deferred | 1 (H8) |
| Partial | 1 (M28) |
| Open | 26 |

## Done

| PR | Spec task | Findings |
| --- | --- | --- |
| #11 | 1.1 Citation verification | C1, H7, H9, M9, L6 fixed. H8 deferred |
| #12 | 1.2 Robots, scope, netguard | H1, H2, M1, L1 fixed. M3 not reproduced |
| #13 | 2.1 Transactional setup and uninstall | M19, M20, SH-01 |
| #14 | 1.3 HTML capture, decoding, decompression | H3, H4, H5, H6, M4, M5, M6, M7, M8, L2, L4, L5, F-02 |
| #15 | 5.1 Release, skill scanner, CI | H14–H18, M23–M27, L12–L16, and the version items of M28 |

## Still to do

Tasks that own different files can run in parallel.

| Spec task | Findings | Main files | Can run with |
| --- | --- | --- | --- |
| 2.2 Self-healing doctor, pack, storage, models | H11, H13, M12, M13, M14, M21, L3, SH-02, SH-04, orphan GC | `doctor.py`, `pack.py`, `storage.py`, `collection_state.py`, `models.py`, `errors.py` | 2.3, 5.2 |
| 2.3 Crawl wave isolation and self-healing resume | F-01, SH-03, review item R1 | `crawl.py` | 2.2, 5.2 |
| 3.1 Paging performance and boundary-safe escaping | H10, M11, perf P0 items 1–2 | `paging.py`, `render.py` | 3.2a after 2.2 |
| 3.2a Fetch, fuzzy and DOCX behavior | M2, M10, L7, F-05, F-06 | `fetch.py`, `check.py`, `docx_export.py` | 3.1 |
| 3.2b Pure performance refactors | Remaining perf P0, P1 and P2 items | many hot paths | after 3.1 and 3.2a |
| 4.1 CLI machine contract and injection fencing | H12, M15, M16, M17, M18, M22, L10, L11 | `cli.py`, `errors.py`, `render.py`, `paging.py`, `schemas/` | after 3.1 |
| 4.2 Stdlib MCP server, skills and plugin parity | L8, L9, MCP server | new `mcp_server.py`, skills, launchers, manifests | after 4.1 |
| 5.2 Benchmarks and missing tests | H19, H20, H21 (coverage), L17, and the bench and test items of M28 | `bench/`, `tests/test_m4_bench_*`, `tests/test_m2_fetch.py` | 2.2, 2.3 |

Next batch: 2.2, 2.3 and 5.2 together.

## Decisions for the owner

- [ ] **H8**: two quotes that each contain one backtick fail closed, matching CommonMark. Escaped backticks verify. Choose (a) accept this as resolved, or (b) add a hint to the check output.
- [ ] **Branch protection**: add the new `lint` CI job as a required status check. Ruff no longer runs in the 12 test lanes.

## Follow-ups raised in review

- [ ] **R1** (task 2.3): a relative redirect `Location` with an encoded colon (`a%3Ab`) causes an already-collected page to be fetched again.
- [ ] Task 2.2: add an index of original paths inside `.eatlas-uninstall-*` staging folders. Have `doctor` and `uninstall` report any leftover staging folders.
- [ ] Task 2.2 or later: on POSIX, restore staged files with a no-replace move (`os.link` plus `unlink`). Planning still runs before the install lock is taken.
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
