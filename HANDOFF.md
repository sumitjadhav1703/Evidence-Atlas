# Evidence Atlas handoff

Evidence Atlas is an offline-first Python CLI and two agent skills in one repository. It captures evidence, collects approved public pages, and checks citations against stable source blocks. Open this repository root in Kiro. Kiro reads [AGENTS.md](AGENTS.md) from the workspace root. [Kiro steering documentation](https://kiro.dev/docs/steering/)

## Start here

1. Read [AGENTS.md](AGENTS.md), [the technical plan](CODEX_PLAN.md), and [the milestone status](docs/STATUS.md). The earlier Frontier Atlas Local project is separate.
2. Confirm the repository and start a task branch from current `main`. The only long-lived branch is `main` in [Frontier-Atlas-Skill](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill).

   ```sh
   git remote -v
   git status --short --branch
   git switch main
   git pull --ff-only origin main
   git switch -c work/m4-security
   ```

3. Reproduce the baseline. Use Python 3.11–3.13 with `uv`. Each CI job builds and tests an installed wheel with binary-only, hash-locked dependencies.

   ```sh
   uv lock --check
   uv run --locked ruff check .
   uv run --locked ruff format --check .
   uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py
   uv run --locked pytest -q -W error tests/test_m2_collect.py
   ```

   The second pytest command starts a loopback-only fixture. Record skips if the sandbox forbids local binds. Exercise the setup commands in disposable user profiles, as covered by the tests.

## Verified state

- M0–M3 are complete at the locally reviewed and hosted CI level. PR #1 merged at `2bb4952` after all 12 jobs passed across the four supported OS targets and Python 3.11–3.13.
- The handoff verifier reran 147 offline tests, Ruff, formatting, and lock validation. The five loopback cases ran in the earlier hosted matrix. The isolated wheel demo captured offline evidence and verified a citation. Claude Code, Codex, and the Skills CLI discovered both skills locally.
- M4 is open. The prior session stopped during packaging and benchmark work. `requirements-release.txt` is the only code-adjacent artifact recovered from that attempt. It exactly matches the runtime-only lock export. Private vulnerability reporting is enabled. [M4 checkpoint](docs/evidence/M4.md)
- M5 is pending. Version `0.1.0` already agrees in the package, skill metadata, and launchers. There is no release tag.

## Code map

| Area | Entry points and tests |
| --- | --- |
| Commands and errors | `src/evidence_atlas/cli.py`, `errors.py`. `python -m evidence_atlas` uses the same Click CLI as `eatlas`. |
| Offline capture and export | `capture.py` routes bytes through `decode.py` and `html_capture.py`. `models.py` and `schemas/` define the evidence contract. `pack.py`, `render.py`, and `docx_export.py` use those same blocks. See `tests/test_m1_*.py`. |
| Collection | `crawl.py` schedules bounded waves via `frontier.py`. `fetch.py`, `netguard.py`, `http_body.py`, and `robots.py` enforce network policy. `collection_state.py` and `storage.py` persist observations and publish a complete pack. See `tests/test_m2_fetch.py` and `tests/test_m2_collect.py`. |
| Citations and bounded reads | `anchors.py`, `check.py`, and `paging.py`. `tests/test_m2_citations.py` includes 100 seeded errors and valid controls. |
| Install and repair | `setup.py` and `doctor.py` manage profile data, install ownership, backups, and quarantine. `tests/test_m3_acceptance.py` exercises fresh profiles, repair, and uninstall. |
| Canonical plugin | `plugins/evidence-atlas/` holds both skill sources and three plugin manifests. The two marketplace manifests point to that tree. Hatchling packages the canonical skill bytes via `pyproject.toml`. |
| CI | `.github/workflows/ci.yml` runs the installed-wheel matrix and compares wheel skill bytes to the canonical tree. |

## M4 · Security and benchmarks

1. **Audit the runtime lock.** Regenerate `requirements-release.txt` with the exact command in [the M4 checkpoint](docs/evidence/M4.md). Add a CI drift check and a pinned dependency audit. Record the advisory source, tool version, date, and exact results. Address applicable findings, update and validate the lock, and rerun the affected tests.
2. **Add a skill security gate.** Scan the canonical skill files for hidden Unicode and high-risk behavior, including unreviewed download-and-execute paths. Use a reproducible scanner with no model calls. Test clean and intentionally invalid synthetic inputs. Keep wheel bundle parity in CI. [Security reporting policy](SECURITY.md)
3. **Check cross-OS bytes.** Run the same fixed-clock fixture in each hosted matrix lane. Compare hashes for the manifest, canonical JSON, index, and source Markdown across jobs. Existing tests check repeatability within one job. Preserve UTC, UTF-8, deterministic order, and LF bytes. Rerun guarded network, inert export, injection-flag, and path containment tests.
4. **Measure performance.** Add `bench/` with at least 40 labeled synthetic or licensed article, docs, table, and card fixtures. Report block recall, boilerplate precision, golden table behavior, and indicative cl100k token counts for raw HTML, the evidence output, and a simple Trafilatura baseline. Rerun the seeded citation test. Measure CLI startup, a 500 KB offline capture, and a 20-URL workload with actual observed global and per-origin concurrency, timing, and peak memory. Use controlled transport for repeatability.
5. **Measure the research workflow.** For ten fixed topics, exercise all three depth presets. Record source relevance, verified claims, index and pack tokens, elapsed time, and request counts. Label synthetic measurements. Record clean-profile install timing for the tested paths. Add a short demo GIF from verified CLI output and a README support matrix with exact host, OS, and validation method.
6. **Finish host acceptance where available.** Clean-profile discovery already passed locally. Authenticated Claude Code and Codex research runs are still unverified. For each approved host run, record the invocation, pack, cited report, and check result. Keep unavailable checks explicit. The CLI and its CI tests must stay free of paid or model-provider calls.

Use the security checklist and thresholds in [plan sections 10–11](CODEX_PLAN.md#10-security-checklist-release-blockers). Close M4 only after cumulative and targeted checks pass and a read-only reviewer approves. Record commands and outputs in `docs/evidence/M4.md`.

## M5 · Release preparation

1. Finish the changelog and verify that launcher and skill pins agree with the package version. Preserve the wheel's bundle parity.
2. Build a wheel from the locked environment with a fixed `SOURCE_DATE_EPOCH`. Install it with binary-only, hash-verified dependencies in a fresh environment. Rerun offline capture, citation check, setup, doctor, and uninstall against the built artifact. Record SHA-256 checksums and inspect the package contents.
3. Prepare and validate the PyPI trusted-publishing workflow locally. Scope permissions and configure explicit release gates. Publication, any TestPyPI upload, and marketplace submissions require the owner. [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/)
4. Record the release blockers and actual results in `docs/evidence/M5.md`. Create the local `v0.1.0` tag only after the release gates clear. Keep release artifacts local until the owner handles publication.

## Avoid repeating these failures

- Linux uv installs can hardlink read-only bundled skill files. Keep that exception scoped to wheel inputs. Profile destinations must still reject hardlinks, symlinks, and reparse points.
- Libxml2 depth behavior varies by platform. Keep the application DOM depth cap and its typed `parser_limit` diagnostic.
- A developer environment and an installed wheel are separate verification paths. Test both, including Windows profile paths and the macOS `/var` alias.
- Persist completed crawl observations before waiting for earlier URLs. Keep replay order stable, and retain per-request robots, redirect, and destination checks when sharing a hop.
- Keep synthetic captures, tokens, account data, and private archives out of Git. PDF input, keyless discovery, browser rendering, and MCP are deferred.
