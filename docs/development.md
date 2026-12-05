# Development guide

This page explains how to set up a checkout, run the checks and find your way around the test suite. The contribution workflow and pull request rules are in [CONTRIBUTING.md](../CONTRIBUTING.md). Rules for coding agents are in [the contributor rules](dev/contributor-rules.md). The scenarios each kind of change must cover are in [docs/verification.md](verification.md).

## Local setup

- **Python.** `pyproject.toml` sets `requires-python = ">=3.11,<3.15"`, and `.python-version` pins 3.13 for local work. CI tests 3.11, 3.12, 3.13 and 3.14.
- **uv.** All commands go through `uv` with the committed `uv.lock`. CI pins uv `0.12.5` in `.github/workflows/ci.yml`.
- **Install.** Follow [CONTRIBUTING.md, Setting up](../CONTRIBUTING.md#setting-up): `uv sync --locked`, then `uv run --locked eatlas --version`.
- **Dependency groups** (`[dependency-groups]` in `pyproject.toml`): `dev` (pytest, ruff, jsonschema, pyyaml, hatchling) is installed by default. `audit` (pip-audit), `bench` (tiktoken) and `release` (twine) are installed only when a command asks for them with `--group` or `--only-group`. None of them is part of the wheel or `requirements-release.txt`.
- **Network.** The tool and its tests make no provider calls and send no telemetry. The only real HTTP in the default suite is to a loopback fixture.

## Install a locally built wheel

Build with `uv build`, then run these commands from the directory containing `dist/`. `--constraints` installs the exact dependency versions in `requirements-release.txt`.

macOS or Linux:

```text
uv tool install --constraints requirements-release.txt ./dist/evidence_atlas-0.1.0-py3-none-any.whl
"$(uv tool dir --bin)/eatlas" setup --dry-run
"$(uv tool dir --bin)/eatlas" setup --yes
"$(uv tool dir --bin)/eatlas" doctor --json
```

Windows PowerShell:

```text
uv tool install --constraints requirements-release.txt .\dist\evidence_atlas-0.1.0-py3-none-any.whl
& "$(uv tool dir --bin)\eatlas.exe" setup --dry-run
& "$(uv tool dir --bin)\eatlas.exe" setup --yes
& "$(uv tool dir --bin)\eatlas.exe" doctor --json
```

These commands call `eatlas` by its full path, so they work before uv's tool directory is on `PATH`. `--constraints` pins versions, but `uv tool install` does not check the hashes in that file. For a hash-verified install, use a virtual environment:

```text
uv venv eatlas-env
uv pip install --python eatlas-env --only-binary :all: --require-hashes -r requirements-release.txt
uv pip install --python eatlas-env --no-index --no-deps ./dist/evidence_atlas-0.1.0-py3-none-any.whl
```

Releases follow [docs/dev/RELEASE.md](dev/RELEASE.md).

## Verification gates

The commands themselves are defined in [the contributor rules](dev/contributor-rules.md#commands) and [docs/verification.md](verification.md); if this list and those files ever disagree, those files win.

[the contributor rules](dev/contributor-rules.md#commands) and [CONTRIBUTING.md](../CONTRIBUTING.md#checks) list nine commands plus the two-step dependency audit. [docs/verification.md](verification.md) runs pytest as two separate runs (offline and loopback) and adds `git diff --check`. Together that gives twelve gates. Run them from the repository root.

1. `uv lock --check`: `uv.lock` matches `pyproject.toml`.
2. `uv run --locked ruff check .`: lint, including import order (`extend-select = ["I"]`).
3. `uv run --locked ruff format --check .`: formatting.
4. `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py`: the offline suite, with warnings as errors.
5. `uv run --locked pytest -q -W error tests/test_m2_collect.py`: end-to-end collection against the loopback HTTP fixture. Run it separately so its skips are counted separately ([docs/verification.md](verification.md)). Plain `uv run --locked pytest -q -W error`, as listed in [the contributor rules](dev/contributor-rules.md#commands), runs gates 4 and 5 together.
6. `python3 tools/check_release_lock.py`: `requirements-release.txt` equals the `uv.lock` export. When a runtime dependency changes, re-export it with the command in [the contributor rules](dev/contributor-rules.md#commands).
7. `python3 tools/skill_scan.py --format text`: the static scan of skills, launchers and plugin manifests ([security model](security-model.md#malicious-skill-or-plugin-content)).
8. `uv run --locked python tools/determinism_manifest.py --out determinism.json`: hashes of fixed-clock packs, used to compare bytes across OS lanes.
9. `uv build --out-dir dist && python3 tools/check_artifacts.py dist`: the wheel and sdist contain exactly the expected files.
10. `claude plugin validate .`: the Claude Code marketplace and plugin manifests are valid. Needs Claude Code installed; the known `ICON_MISSING` warning is tracked in [docs/dev/TODO.md](dev/TODO.md), and the warning that a `CLAUDE.md` at the plugin root is not loaded as project context is expected ([ADR 0004](adr/0004-zero-active-plugin-hooks.md)).
11. The dependency audit: `pip-audit` over `requirements-release.txt` with a fresh cache, then `tools/audit_report.py` to interpret the JSON. The exact two commands are in [the contributor rules](dev/contributor-rules.md#commands).
12. `git diff --check`: no whitespace errors or conflict markers.

CONTRIBUTING.md requires all checks to pass before a pull request, and CI must be green on all 12 OS and Python lanes. CI (`.github/workflows/ci.yml`) runs the same checks in its `lint`, `release-lock`, `artifacts`, `install-smoke`, `skill-scan`, `audit`, `test` and `determinism-compare` jobs. The `test` job installs the built wheel and runs pytest against the installed package. Which scenarios a change must add tests for depends on what it touches; see the table in [docs/verification.md](verification.md).

Generated files such as `determinism.json`, `audit.json`, `dist/` and `packs/` are listed in `.gitignore`. Do not commit them.

## Test suite

All tests live in `tests/` (`testpaths = ["tests"]` in `pyproject.toml`). There is no `conftest.py`. `tests/_tools.py` provides `load_tool(name)` and `load_bench(name)`, which import scripts from `tools/` and `bench/` by path because those folders are not in the wheel.

The prefix gives the milestone or audit wave that added the module.

| Group | Module | What it tests |
| --- | --- | --- |
| m1 capture | `test_m1_capture.py` | Offline capture over `tests/fixtures/m1`: anchors, excerpt order, tables and spans, inline marks, boilerplate and hidden-content exclusion, injection warnings, look-alike escaping, inert links, pack symlink safety. |
| m1 capture | `test_m1_decode.py` | `decode.decode`: BOM, HTTP and `<meta>` precedence, the WHATWG label table, refusal of UTF-7 and punycode, fallbacks. |
| m1 capture | `test_m1_docx.py` | DOCX export (`export --to docx`) of captured packs: merged cells, wide-table fallback, XML-forbidden characters. |
| m2 citations and collection | `test_m2_citations.py` | `check.verify_report` and `eatlas cite`/`check`: quote-at-anchor verification, normalization, adjacency, masked code and comments, the seeded-error metric. |
| m2 citations and collection | `test_m2_collect.py` | End-to-end `collect` and `capture url` through `tests/fixtures/m2/collect_cli.py` against a loopback server, with an audit hook that forbids other egress; resume without refetching. |
| m2 citations and collection | `test_m2_fetch.py` | `fetch`, `crawl` and `netguard` policy: HTTPS default, limits, reserved addresses, redirects, robots, scope, multi-origin order, `http_body` branches (H21). |
| m2 citations and collection | `test_m2_frontier.py` | `frontier.SeedScope`: offline suffix list, `seeds-only` with HTTPS upgrade, `same-domain`. |
| m2 citations and collection | `test_m2_resume.py` | Audit task 2.3: per-URL wave isolation, self-healing resume, corrupt or missing observations, symlinked checkpoints, redirect keys (R1). |
| m3 acceptance | `test_m3_acceptance.py` | Setup preview, install, demo and idempotence, doctor repair, uninstall keeping user files, missing-uv error, a scripted reader verifying anchors. |
| m4 audit report | `test_m4_audit_report.py` | `tools/audit_report.py` reading pip-audit JSON offline: findings, exceptions with expiry, missing or malformed reports. |
| m4 bench | `test_m4_bench_corpus.py` | `bench/make_corpus.py`: at least 40 labeled synthetic pages that match the committed corpus. |
| m4 bench | `test_m4_bench_demo.py` | `bench/demo.py` transcript from the real CLI, and the GIF renderer. |
| m4 bench | `test_m4_bench_install.py` | `bench/install.py` step timing and profile isolation (the real install is run by hand). |
| m4 bench | `test_m4_bench_perf.py` | `bench/perf.py` percentiles, counters, loopback origin, a smoke run. |
| m4 bench | `test_m4_bench_readme.py` | Every number in `bench/README.md` comes from a committed result file. |
| m4 bench | `test_m4_bench_research.py` | `bench/research.py` deterministic research sites and a loopback smoke run. |
| m4 bench | `test_m4_bench_run.py` | `bench/run.py` quality report, seeded-citation summary and subcommands. |
| m4 bench | `test_m4_bench_scoring.py` | `bench/scoring.py` metric functions. |
| m4 determinism | `test_m4_determinism.py` | `tools/determinism_manifest.py` and `determinism_compare.py`: portable fixed-clock pack bytes and lane comparison. |
| m4 parser diagnostics | `test_m4_parser_diagnostics.py` | `html_capture._parser_diagnostics` does not depend on the libxml2 build bundled with lxml. |
| m4 release lock | `test_m4_release_lock.py` | `tools/check_release_lock.py` diff and exit codes. |
| m4 skill scan | `test_m4_skill_scan.py` | `tools/skill_scan.py`: hidden characters, encodings, download-and-execute, unpinned runners, launcher network use, frontmatter. |
| m5 release | `test_m5_artifacts.py` | `tools/check_artifacts.py`: exact wheel and sdist contents, checksums, reproducible builds. |
| m5 release | `test_m5_install_smoke.py` | `tools/install_smoke.py`: disposable profile environment, PATH filtering, reported failures. |
| m5 release | `test_m5_launchers.py` | The skill launchers find a uv-installed `eatlas` off PATH, POSIX and PowerShell. |
| m5 release | `test_m5_release.py` | One version everywhere: package, CLI, manifests, skills, pins in docs, changelog. |
| m5 release | `test_m5_release_workflow.py` | `release.yml`: tag-only, least privilege, SHA-pinned, checksums verified, no GitHub Release. |
| m6 transactions | `test_m6_transactions.py` | Setup rollback (SH-01) and uninstall verify-stage-commit (M19, M20), including changes made after planning. |
| m7 audit wave 5.1 | `test_m7_skill_scan.py` | Skill scanner bypasses and false positives (H16, H17, H18, M24, L12). |
| m7 audit wave 5.1 | `test_m7_tools.py` | Release tool robustness (H14, M25, M26, L13–L16). |
| m7 audit wave 5.1 | `test_m7_versioning.py` | Tools and tests derive the version instead of hardcoding it (H14, M28). |
| m7 audit wave 5.1 | `test_m7_workflows.py` | CI and Dependabot properties: no expression interpolation, pinned uv, hash-locked builds, 16 lanes. |
| m8 self-heal | `test_m8_selfheal.py` | Audit task 2.2: doctor manifest rebuild, quarantine, pack hygiene, storage links and junctions, directory fsync. |
| m9 bench audit | `test_m9_bench_audit.py` | Audit task 5.2: benchmark harness regressions (H19, L17, M28) with no network beyond loopback. |
| m10 paging | `test_m10_paging.py` | Audit task 3.1: page escaping across boundaries (H10), separators and table order (M11), the paging cache and linear fitting, and characterization against the previous output. |
| m11 fetch resilience | `test_m11_fetch_resilience.py` | Audit task 3.2a: retries with jittered backoff, the per-origin circuit breaker, the robots.txt failure TTL and the reply cache (M2, F-05), using scripted requests only. |
| m12 perf | `test_m12_perf.py` | Audit task 3.2b: differential tests against copies of the previous implementations, plus complexity guards for each performance refactor. |
| m14 skills | `test_m14_skills.py` | Audit task 4.2b: skill allowed-tools, exit-code table, error-code table, launcher edge cases, manifest metadata and plugin parity. |
| m13 CLI contract | `test_m13_cli_contract.py` | Audit task 4.1: the error envelope on every command, export output, exit statuses, raw `show --json` text, limits, the seeds schema, `check -`, `version`, `schema`, `collect --dry-run` and untrusted-content fencing. |
| MCP server | `test_mcp_server.py` | Audit task 4.2a: `eatlas mcp` end to end over STDIO with a temporary home per subprocess: `initialize` and version negotiation, schema strictness, paired prompts, tool round trips, `call_template` errors, resources and traversal or link refusal, `_meta.untrusted`, stdout purity, oversize lines, EOF and SIGINT shutdown, `collect` dry run with sockets and the fetcher forbidden, scripted fetches, CLI equivalence and lazy import. POSIX-only symlink and SIGINT cases skip on Windows. |
| m11 DOCX | `test_m11_docx.py` | Audit task 3.2a: DOCX table and style fallbacks (F-06), and source metadata and inline marks as inert formatting (L7). |
| Distribution | `test_distribution_marketplace.py` | Claude Code and Codex marketplaces publish one plugin named `evidence-atlas`. |
| Distribution | `test_distribution_metadata.py` | PyPI metadata and dependency ranges in `pyproject.toml`. |
| Distribution | `test_distribution_readme.py` | README contracts: pitch, recorded example, install paths, agent table against `setup._AGENT_ROOTS`, sourced numbers, PyPI-safe links. |
| Docs and repo | `test_docs_links.py` | Every relative Markdown link and heading anchor resolves. |
| Docs and repo | `test_repo_docs.py` | One repository name, removed handoff docs stay unreferenced, docs/dev/contributor-rules.md and CONTRIBUTING.md carry the real commands and rules. |
| Docs and repo | `test_release_doc.py` | `docs/dev/RELEASE.md` matches the workflow and handles tokens safely. |
| Agents | `test_agent_plugins.py` | Plugin manifests wrap one copy of the skills and validate against `tests/fixtures/schemas`. |
| Agents | `test_agent_hosts.py` | Opt-in: real agent CLIs find, install and remove both skills in a disposable profile. |
| Setup and uninstall | `test_setup_agents.py` | Setup installs for Kiro, Cline, Hermes Agent, Letta Code and Qoder only when the agent is detected. |
| Setup and uninstall | `test_uninstall.py` | `eatlas uninstall`: preview, owned-only removal, `--purge`, symlink and junction refusal. |
| CLI | `test_cli_smoke.py` | The installed `eatlas` script reports the version and `python -m evidence_atlas` shows help. |

### Fixtures

- `tests/fixtures/m1/`: 20 synthetic HTML and text inputs for capture, plus `labels.json` with expected excerpts and exclusions. Its `README.md` explains the labels. `.gitattributes` there keeps four files byte-exact (non-UTF-8, BOM, CRLF, invalid UTF-8).
- `tests/fixtures/m2/collect_cli.py`: runs the installed CLI with an audit hook that rejects DNS and any connection except to `127.0.0.1`.
- `tests/fixtures/schemas/`: a vendored copy of the agent-plugins JSON schema; its `README.md` records the source and checksum.

Use only synthetic or licensed fixtures ([the contributor rules](dev/contributor-rules.md#rules)).

### Skips

The offline suite reports a few skips on every platform. Count them and report them with your results.

- **Agent host tests.** `test_agent_hosts.py` skips unless `EATLAS_HOST_TESTS=1` is set for that command, and skips each agent whose CLI is not installed. `EATLAS_HOST_PATH` adds search folders. Set both inline on the command line rather than exporting them.
- **Loopback.** `test_m2_collect.py` skips when binding `127.0.0.1` fails with `EACCES` or `EPERM`, but only outside CI (`CI` unset); in CI it fails. The bench perf and research tests and `test_m9_bench_audit.py` skip the same way.
- **PowerShell.** `test_m5_launchers.py` skips its PowerShell tests when neither `pwsh` nor `powershell` is on PATH.
- **POSIX-only.** Symlink, directory-fsync and pseudo-terminal tests skip on Windows (for example in `test_m8_selfheal.py`, `test_m6_transactions.py`, `test_uninstall.py`, `test_m4_bench_demo.py`).
- **Windows-only.** Junction tests in `test_m6_transactions.py`, `test_uninstall.py` and `test_m8_selfheal.py` skip elsewhere.
- **Tools.** Some tests skip when `git` or `uv` is missing.

## Benchmarks

`bench/` holds the benchmark harness. Method and results are in [bench/README.md](../bench/README.md). Its commands:

```text
uv run --locked --group bench python bench/run.py quality
uv run --locked python bench/run.py citations
uv run --locked python bench/run.py perf
uv run --locked --group bench python bench/run.py research
uv run --locked python bench/run.py install --wheel dist/<wheel file>
uv run --locked python bench/make_corpus.py
uv run --locked python bench/render.py
uv run --locked python bench/demo.py
uv run --locked python tools/record_demos.py
```

`bench/demo.py` records the README example as `docs/assets/demo-transcript.txt`. `tools/record_demos.py` records `docs/assets/hero.gif` with [VHS](https://github.com/charmbracelet/vhs) from `docs/assets/tapes/hero.tape`; install VHS first (`brew install vhs`), the script never downloads it. `bench/README.md` gives the exact wheel file name. The test suite runs the smallest sizes (`quality --per-kind 2 --no-tokens`, `perf --smoke`, `research --smoke --no-tokens`). Every number in `bench/README.md` must come from a committed result file; `tests/test_m4_bench_readme.py` checks this.

## Parallel work

[the contributor rules](dev/contributor-rules.md#workflow) allows at most three active subagents with disjoint file ownership. A separate `git worktree` per branch keeps their checkouts apart. [docs/todo.md](todo.md) lists which remaining audit tasks own which files and which can run together. Each worktree has its own `.venv`, so run `uv sync --locked` in each.
