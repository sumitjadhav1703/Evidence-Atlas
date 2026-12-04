# Evidence Atlas benchmarks

These benchmarks measure what the v0.1 CLI does on controlled, synthetic input. They support claims about this tool on these inputs and no claims about arbitrary websites. Every number below comes from a result file in [results/](results/), and a test fails when this page and those files disagree. Each result file records the commit it was produced from and whether the tree was clean.

## Method

- **Corpus.** `python bench/make_corpus.py` writes 44 original pages to [corpus/](corpus/): 11 each of article, docs, table and card pages. Every third page uses plain `div` elements with opaque class names instead of landmark elements. The generator knows which text is page content and which is page chrome, so the labels in `labels.json` are exact for these pages. A test fails when the committed files differ from the generator output.
- **Block recall.** The share of labeled content strings found in the output after NFKC normalization and whitespace collapse. Matching is case-sensitive.
- **Boilerplate precision.** The share of retained units that contain no labeled chrome string. Units are evidence blocks for Evidence Atlas and non-blank Markdown lines for the baseline, so the two precision numbers are not like for like. "Labeled chrome strings kept" counts distinct labeled strings that appear in the output, summed over pages.
- **Baseline.** `trafilatura.extract(html, output_format="markdown", include_tables=True, include_comments=False, include_links=False, include_images=False)` at the version listed with each result. Of those options only `include_comments` differs from the Trafilatura defaults.
- **Tokens.** `cl100k_base` through `tiktoken`, labeled indicative. The data file is cached outside Git and checked by tiktoken against its published SHA-256. When it is unavailable the report says "not measured".
- **Golden tables.** Row, column, rowspan, colspan, header flag and text must match for every cell. Five of the 11 table pages use spans.
- **Performance.** The collection runs the production CLI, scheduler and network guard against loopback origins with fixed virtual hosts. It measures the tool, not a real network. Timing varies with the machine and its load.
- **Research flow.** Ten generated sites, one per topic, each with 8 seeds and 56 relevant pages. Relevance and one fact per page are labeled by construction. For each depth preset the run collects the same 8 seeds, finds the facts present in the pack, writes a report that cites them, and counts the claims `eatlas check` verifies. This measures coverage and traceability on synthetic sites, not research quality.
- **Install timing.** A temporary profile, with the uv tool directory off `PATH` and `eatlas` run by absolute path. The first run starts with an empty uv cache and has network access to PyPI. The second reuses the cache the first one filled.
- **Limits.** The pages are short and template-built, the chrome is easy for link-density heuristics, and each result comes from one machine. Re-running on another machine changes the `environment` block and the timings.

## Commands

```text
uv run --locked --group bench python bench/run.py quality
uv run --locked python bench/run.py citations
uv run --locked python bench/run.py perf
uv run --locked --group bench python bench/run.py research
uv run --locked python bench/run.py install --wheel dist/evidence_atlas-0.1.0-py3-none-any.whl
uv run --locked python bench/make_corpus.py
uv run --locked python bench/render.py
uv run --locked python bench/demo.py
uv run --locked python tools/record_demos.py
```

`python bench/run.py quality --per-kind 2 --no-tokens` and `perf --smoke`, `research --smoke --no-tokens` run the smallest sizes. The test suite uses those.

## Results

Changes in the audit fix run (task 5.2, see [docs/evidence/wave-5-task-2.md](../docs/evidence/wave-5-task-2.md)):

- The research report that `eatlas check` reads is now written outside the run directory, so pack tokens count only the evidence pack. Earlier pack token figures included that report.
- On every docs page the four sidebar links are now labeled as chrome, and even-numbered docs pages no longer repeat them in a related-stories aside. Block recall, boilerplate precision and units kept did not change for either system.
- The seeded citation summary now also counts injected errors reported with the wrong status.
- Peak memory and CLI wall time are now read from a file the measuring wrapper writes, and the wall time covers only the CLI process.
- Tokens were remeasured with `cl100k_base`. Research pack tokens dropped from 21,157 / 48,386 / 76,871 to 20,936 / 47,824 / 75,724 (quick / standard / deep), because the report is no longer counted.

<!-- results:begin -->
### Extraction quality and token cost

Source: [results/quality.json](results/quality.json). 44 synthetic pages, `trafilatura` 2.3.1, CPython 3.13.14, macOS-27.2.1-arm64-arm-64bit-Mach-O.

| System | Kind | Block recall | Boilerplate precision | Labeled chrome strings kept | Units kept |
| --- | --- | ---: | ---: | ---: | ---: |
| Evidence Atlas | all | 1.000 | 0.892 | 44 | 812 |
| Evidence Atlas | article | 1.000 | 1.000 | 0 | 88 |
| Evidence Atlas | card | 1.000 | 0.704 | 44 | 297 |
| Evidence Atlas | docs | 1.000 | 1.000 | 0 | 143 |
| Evidence Atlas | table | 1.000 | 1.000 | 0 | 284 |
| Trafilatura baseline | all | 0.795 | 0.813 | 33 | 470 |
| Trafilatura baseline | article | 1.000 | 1.000 | 0 | 88 |
| Trafilatura baseline | card | 0.684 | 0.111 | 33 | 99 |
| Trafilatura baseline | docs | 0.786 | 1.000 | 0 | 176 |
| Trafilatura baseline | table | 1.000 | 1.000 | 0 | 107 |

Golden tables: 11 of 11 exact, 240 of 240 cells matched (row, column, spans, header flag, text).

Tokens (cl100k_base, indicative): raw HTML 28,997; `evidence.md` 19,036 (0.656 of raw); Trafilatura Markdown 8,913 (0.307 of raw).

### Seeded citation errors

Source: [results/citations.json](results/citations.json). 100 seeded reports: 100 injected errors detected, 0 reported with the wrong status, 0 invalid claims marked verified, 100 valid controls verified, 0 false alarms, precision 100.0%, recall 100.0%.

### Performance

Source: [results/perf.json](results/perf.json). timings vary by machine and load; compare with the targets, not with other runs.

| Measure | Result | Target | Met |
| --- | --- | --- | --- |
| `eatlas --version` (20 runs after one warm-up) | median 62.1 ms, p95 64.4 ms | under 300 ms | True |
| Offline capture of 512,135 bytes, in process | 0.185 s (median of 5) | under 1.5 s | True |
| The same capture through the CLI | 0.357 s, peak 67.7 MiB | n/a | n/a |
| 20 URLs on 5 controlled origins (150 ms per response) | 1.243 s, 25 requests, peak 6 in flight overall and 2 per origin | limits 6 and 2 | n/a |
| Peak memory of that collection | 64.6 MiB | under 300 MiB | True |

### Research flow

Source: [results/research.json](results/research.json). synthetic: ten generated sites with relevance and facts labeled by construction; not live research.

| Depth | Topics | Sources collected | Relevance | Fact coverage | Claims verified | Mean seconds | Mean requests | INDEX tokens | Pack tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quick | 10 | 8.0 | 1.000 | 0.143 | 1.000 | 0.276 | 9.0 | 322 | 20936 |
| standard | 10 | 20.0 | 1.000 | 0.357 | 1.000 | 0.264 | 21.0 | 743 | 47824 |
| deep | 10 | 40.0 | 1.000 | 0.714 | 1.000 | 0.294 | 41.0 | 1477 | 75724 |

Tokens: measured.

### Clean-profile install timing

Source: [results/install.json](results/install.json). Path tested: uv tool install of a local wheel with network access to PyPI, in a temporary profile; eatlas is run by absolute path and its tool directory is not on PATH. uv 0.12.5.

| Step | cold cache (s) | warm cache (s) |
| --- | ---: | ---: |
| uv tool install | 11.654 | 0.063 |
| eatlas --version | 0.608 | 0.511 |
| setup --dry-run | 0.577 | 0.399 |
| setup --yes | 0.46 | 0.399 |
| doctor | 0.118 | 0.116 |
| setup --uninstall | 0.137 | 0.167 |
| **total** | 13.554 | 1.655 |

Untested install paths:

- uvx --from <wheel> eatlas setup
- pip install --user and pipx install
- offline installs (uv tool install --offline found no index metadata in a clean cache)
- hash-verified dependency installation through uv tool install (the wheel declares direct dependencies as version ranges, and versions and hashes are resolved at install time; the locked, hash-pinned set is requirements-release.txt)
- Windows, Linux and Intel macOS timings
- the Skills CLI path (npx skills add)
<!-- results:end -->
