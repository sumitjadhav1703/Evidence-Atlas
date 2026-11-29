# Wave 5, task 5.2: benchmarks and missing tests

Audit findings: H19, H20, H21 (coverage), L17, the bench and test items of M28, and the benchmark bullet of Section 10. Branch `fix/wave5-task2-bench` from `main` at `ffc3c7e`.

Environment: CPython 3.13.14, macOS-27.2.1-arm64 (Apple silicon), uv 0.12.5. Every command ran from the worktree root with `uv run --locked`. Nothing used the network beyond loopback.

## Findings and observed failures

Each regression test was written first and run on unmodified code. "Fixed" means the test failed before the change and passes after it. "Coverage added" means the test passed on the old code. "Tightened" means the old test was too weak to catch the problem, and the stronger version also passes on the old code.

| Finding | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| H19 report counted as pack tokens | `tests/test_m9_bench_audit.py::test_h19_pack_tokens_do_not_count_the_benchmark_report` | `assert 306 == 222`: the pack measured 84 characters more than the files `collect` wrote, which is the size of `report.md` | Fixed |
| H20 odd docs pages miss sidebar labels | `tests/test_m4_bench_corpus.py::test_every_chrome_string_in_the_html_is_labeled_boilerplate` | 20 unlabeled chrome strings, the first `('docs-02.html', 'Getting started with tarnbuild')`. That is 4 links on each of 5 pages | Fixed |
| H20 even docs pages repeat the sidebar | `tests/test_m4_bench_corpus.py::test_no_chrome_string_is_repeated_on_a_page` | 24 repeated strings, the first `('docs-01.html', 'Getting started with quillcheck')`. That is 4 links on each of 6 pages | Fixed |
| H21 `http_body.py` branches | 44 tests named `tests/test_m2_fetch.py::test_h21_*` | None. All passed on the old code, so `src/` has no bug here | Coverage added |
| L17 unchecked `eatlas check` exit | `test_m9_bench_audit.py::test_l17_a_failed_check_is_reported_before_its_output_is_parsed` | `json.decoder.JSONDecodeError: Expecting value` | Fixed |
| L17 wrong research token label | `test_m9_bench_audit.py::test_l17_research_report_labels_its_own_token_counts` | The label said "raw HTML, evidence.md and a Trafilatura Markdown baseline" | Fixed |
| L17 marker order in `render.py` | `test_m9_bench_audit.py::test_l17_render_refuses_misplaced_result_markers[reversed,missing,duplicated]` | reversed and duplicated: `DID NOT RAISE` and README rewritten; missing: `ValueError: substring not found` | Fixed |
| L17 Windows profile dirs | `test_m9_bench_audit.py::test_l17_profile_env_isolates_windows_dirs_and_scrubs_host_settings` | `APPDATA` kept the host value `C:\Users\real\AppData\Roaming` | Fixed |
| L17 vacuous README assertion | `tests/test_m4_bench_readme.py::test_rendered_tables_quote_the_result_files` | None. The old `or` could not fail | Tightened |
| M28 `print_research` and `None` means | `test_m9_bench_audit.py::test_m28_print_research_tolerates_missing_means` | `TypeError: unsupported format string passed to NoneType.__format__` | Fixed |
| M28 `sock_connect` patched twice (bench) | `test_m9_bench_audit.py::test_m28_a_second_connector_does_not_stack_the_dial_redirect[bench]` | `AssertionError: attempted a connection to ('127.0.0.1', 40123)` | Fixed |
| M28 `sock_connect` patched twice (test fixture) | `...::test_m28_a_second_connector_does_not_stack_the_dial_redirect[fixture]` | `AssertionError: Fixture attempted a connection to ('127.0.0.1', 40123)` | Fixed |
| M28 egress guard untested | `...::test_m28_bench_collect_guard_rejects_egress[dns,dial,sendto,other-address,resolve-unlisted]`, `...::test_m28_bench_collect_guard_allows_loopback_and_listed_hosts[loopback,resolve-listed]` | None | Coverage added |
| M28 unbounded PTY read | `test_m9_bench_audit.py::test_m28_demo_read_is_bounded_and_closes_its_terminal` | `run_in_terminal did not return within 8 s` | Fixed |
| M28 demo path leaks | `test_m9_bench_audit.py::test_m28_demo_redacts_report_and_workdir_paths` | The full temporary path of `work dir/report.md` and `work dir/other.txt` appeared in the transcript | Fixed |
| M28 hidden failed install steps | `test_m9_bench_audit.py::test_m28_install_table_shows_failed_and_skipped_steps` | `assert 'failed' in '\| eatlas --version \| 0.4 \|'` | Fixed |
| M28 empty needles | `test_m9_bench_audit.py::test_m28_empty_needles_are_ignored` | `assert (0, 2) == (2, 2)` | Fixed |
| M28 multi-source `table_id` | `test_m9_bench_audit.py::test_m28_table_ids_are_scoped_to_their_source` | Cells from S1 and S2 merged into one table | Fixed |
| M28 extra tables | `test_m9_bench_audit.py::test_m28_extra_captured_tables_are_counted` | `KeyError: 'tables_extra'` | Fixed |
| M28 misclassified seeded errors | `tests/test_m2_citations.py::test_seeded_fake_citation_detection_precision_and_recall`, `test_m9_bench_audit.py::test_m28_citation_summary_records_misclassified_errors` | Seeded test: none (0 misclassified on current code). Parser: `ValueError: no seeded-citation summary line` | Tightened (seeded), Fixed (parser) |
| M28 install execution untested | `test_m9_bench_audit.py::test_m28_install_runs_every_step_twice_in_a_fresh_profile`, `...::test_m28_install_failure_stops_the_run_and_is_reported` | None | Coverage added |
| M28 full `CHANGELOG.md` scans | `tests/test_m5_release.py::test_changelog_pins_are_checked_only_in_the_current_sections` | `NameError` (no helper yet) | Fixed in the coordinator follow-up |
| Section 10 shared origin | `test_m9_bench_audit.py::test_section10_one_origin_serves_all_three_depths_of_a_topic` | `assert 3 == 1` origins created | Fixed |
| Section 10 `disallowed_special=()` | `test_m9_bench_audit.py::test_section10_token_counts_accept_special_token_text` | `assert {} == {'disallowed_special': ()}` | Fixed |
| Section 10 atomic writes | `test_m9_bench_audit.py::test_section10_benchmark_reports_are_written_atomically` | No `os.replace` call | Fixed |
| Section 10 listen backlog | `test_m9_bench_audit.py::test_section10_origin_accepts_a_deep_listen_backlog` | `AttributeError: ... no attribute 'OriginServer'` | Fixed |
| Section 10 RSS through a temp file | `test_m9_bench_audit.py::test_section10_peak_rss_survives_child_stderr_without_a_newline` | `assert 'EATLAS_RSS=1' == 'EATLAS_RSS=1\n'`: a line in the child's stderr was mixed into the measurement channel | Fixed |
| Section 10 compiled needle regex | `test_m9_bench_audit.py::test_section10_clean_units_matches_the_plain_substring_rule` | None | Equivalence guard |
| Section 10 parallel quality | `test_m9_bench_audit.py::test_section10_quality_is_deterministic_when_parallel` | None | Determinism guard |

## H21 coverage

The `test_h21_*` tests in `tests/test_m2_fetch.py` cover the following cases:

- gzip, zlib-wrapped deflate and raw deflate, each read whole and one byte at a time;
- three concatenated gzip members;
- truncated streams, cut by 1, 4 or 9 bytes, which hit the `not decoder.eof` path;
- corrupt gzip and zlib streams, and a raw block of the reserved type 11;
- trailing bytes after a zlib or raw deflate end, and garbage after a gzip member;
- 32 MiB zero bombs under a 4 KiB decoded limit, where the output is exactly the limit;
- wire-padding bombs of about 100 KB of empty stored blocks, stopped by the wire bound of limit plus 64 KiB, where the output stays at or under the limit;
- identity caps;
- `br`, `zstd`, `compress` and stacked encodings, which return `unsupported_type`;
- corrupt bodies through the fetcher, which return `HTTP request failed (error)`.

One test records a format limit: RFC 1951 has no checksum, so a corrupted raw deflate stream that still parses decodes to different bytes without an error. That is how the format works, not a bug in `http_body.py`.

## Changes

- `bench/research.py`: `report-{index}-{depth}.md` is written in the work directory, outside `run/`, and the pack is measured before the report exists. A failing `eatlas check` exit code (anything but 0 or 4) raises before the JSON is parsed. One `Origin` serves all three depths of a topic, and requests are counted per depth. The module has its own `TOKEN_LABEL`.
- `bench/make_corpus.py`: `doc()` passes `related=()` and always labels the four sidebar links. The corpus was regenerated: six even docs pages lose the duplicate aside, and `labels.json` gains the odd pages' sidebar labels. Files are written atomically.
- `bench/scoring.py`: empty needles are ignored, table keys include the source position, `tables_extra` is reported, units are matched against one compiled alternation, and tiktoken gets `disallowed_special=()`.
- `bench/run.py`: CLI captures run in a `ThreadPoolExecutor` (at most 8 workers) and `map` keeps their order. Trafilatura and scoring stay sequential. Result files are written atomically. `print_research` shows `n/a` for missing values. The summary parser reads the misclassified count when it is present.
- `bench/render.py`: failed and skipped install steps show their status. The results markers must each occur exactly once, in order. The README is written atomically. The citation line shows the misclassified count.
- `bench/install.py`: only an allowlist of host variables is passed through: PATH, Windows system variables, temp, locale, proxy and CA settings. `APPDATA`, `LOCALAPPDATA`, `XDG_STATE_HOME` and `XDG_BIN_HOME` point into the profile.
- `bench/collect_cli.py` and `tests/fixtures/m2/collect_cli.py`: `sock_connect` is patched at most once per loop, using a marker attribute.
- `bench/demo.py`: reads wait on `select` with a deadline (`PTY_TIMEOUT`, 120 s). A step that runs too long is killed and raises `TimeoutError`, and both terminal descriptors are always closed. Every spelling of the run, report and work paths is redacted, and the transcript is written atomically.
- `bench/perf.py`: `OriginServer` sets `request_queue_size = 64`. The wrapper writes peak RSS and the CLI's own wall time to a temporary file instead of the child's stderr.
- `tests/test_m2_citations.py`: the seeded test counts misclassified errors and asserts that each injected error got its expected status (`detected_errors == 100`, `misclassified == []`).

## Benchmark numbers

These numbers are from commit `cd6d0e7` with a clean tree. Before means `bench/results/` at `ffc3c7e`.

| Measure | Before | After |
| --- | --- | --- |
| Quality, both systems, all kinds (recall, precision, chrome kept, units) | EA 1.000 / 0.892 / 44 / 812; Trafilatura 0.795 / 0.813 / 33 / 470 | unchanged |
| Quality, docs pages | EA 1.000 / 1.000 / 0 / 143; Trafilatura 0.786 / 1.000 / 0 / 176 | unchanged. Neither system kept the newly labeled sidebar links |
| Golden tables | 11/11 exact, 240/240 cells | unchanged, `tables_extra` 0 |
| Quality tokens | raw HTML 29,703; evidence.md 19,036; Trafilatura 8,913 | raw HTML 28,997; evidence.md 19,036; Trafilatura 8,913 (coordinator rerun) |
| Seeded citations | 100 detected, 0 false verifications, precision and recall 100% | the same, plus 0 misclassified |
| Research sources, coverage, verified, requests (quick/standard/deep) | 8/20/40; 0.143/0.357/0.714; 1.000; 9/21/41 | unchanged |
| Research mean seconds | 0.255 / 0.278 / 0.314 | 0.290 / 0.301 / 0.340 (timing noise) |
| Research INDEX and pack tokens | 322/743/1477 and 21157/48386/76871, with report.md counted in the pack | 322/743/1477 and 20936/47824/75724 (coordinator rerun) |
| Perf startup median, p95 | 60.4 ms, 63.3 ms | 62.1 ms, 64.4 ms |
| Perf 500 KB capture, in process; through the CLI | 0.148 s; 0.335 s, 67.1 MiB | 0.185 s; 0.357 s, 67.7 MiB (CLI wall time now measured inside the wrapper) |
| Perf 20-URL collection | 1.288 s, 25 requests, peaks 6 and 2, 63.7 MiB | 1.243 s, 25 requests, peaks 6 and 2, 64.6 MiB |
| `python bench/run.py quality --no-tokens`, wall time | 8.56 s (old runner at `ffc3c7e`, sequential) | 2.34 s (parallel captures). Apart from `environment` and the new `tables_extra`, the output JSON is identical |

*Superseded by the coordinator follow-up below, which measured tokens.* At first, tokens were not measured. The `cl100k_base` data file was not in the tiktoken cache, and downloading it would break the loopback-only rule for this task. `quality` and `research` therefore ran with `--no-tokens`, and the README now says "not measured". To restore the token rows and measure the corrected pack tokens, rerun these two commands on a machine with the cached tokenizer file, then run `python bench/render.py`:

```text
uv run --locked --group bench python bench/run.py quality
uv run --locked --group bench python bench/run.py research
```

`install` was not rerun because it needs PyPI. `bench/results/install.json` is unchanged, and it still renders the same because every recorded step is `ok`.

## Gates

| Gate | Result |
| --- | --- |
| `uv lock --check` | pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 126 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1209 passed, 12 skipped (baseline 1127 passed, 12 skipped; 81 new tests plus one docs-link case for this note) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py -p no:cacheprovider` | 5 passed |
| `python3 tools/check_release_lock.py` | pass |
| `python3 tools/skill_scan.py --format text` | pass |
| `uv run --locked python tools/determinism_manifest.py --out "$TMPDIR/d52.json"` | pass |
| `uv build --out-dir "$TMPDIR/dist52" && python3 tools/check_artifacts.py "$TMPDIR/dist52"` | pass |
| `git diff --check` | clean |

## Not tested

- Token counts after the H19 fix, for the reason given under Benchmark numbers.
- The real `uv tool install` path in `bench/install.py`. Only the fake-subprocess execution path is tested. The new environment allowlist has not run against a real Windows profile.
- The `select`-based PTY reader on Linux. The EIO path is unchanged, but this run was macOS only. The demo is POSIX only, as before.
- The `CHANGELOG.md` scan in `tests/test_m5_release.py:60` still reads the whole file. That file is outside this task's ownership.
- Parallel `run_quality` on Windows.

## Coordinator follow-up

- **M28, CHANGELOG scan:** `test_every_package_pin_in_skills_launchers_and_docs_matches` in `tests/test_m5_release.py` read all of `CHANGELOG.md`. On a version bump, older release sections would fail it. It now reads only the `[Unreleased]` section and the section for the current version. `test_changelog_pins_are_checked_only_in_the_current_sections` failed with `NameError` before the helper existed and passes now.
- **Tokens:** `quality` and `research` were rerun with tokens enabled. That run downloaded the `cl100k_base` data file once, and tiktoken checked its SHA-256. `bench/render.py` regenerated the README tables.
  - Research pack tokens went from 21,157 / 48,386 / 76,871 to 20,936 / 47,824 / 75,724 (quick / standard / deep), because `report.md` is no longer counted.
  - INDEX tokens are 322 / 743 / 1,477.
  - Quality tokens: raw HTML 28,997, `evidence.md` 19,036, Trafilatura Markdown 8,913.
