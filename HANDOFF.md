# Evidence Atlas handoff

Evidence Atlas is an offline-first Python CLI and two agent skills in one repository. It captures evidence, collects approved public pages, and checks citations against stable source blocks. Open this repository root in Kiro. Kiro reads [AGENTS.md](AGENTS.md) from the workspace root. [Kiro steering documentation](https://kiro.dev/docs/steering/)

## Start here

1. Read [AGENTS.md](AGENTS.md), [the v0.1 contract](CODEX_PLAN.md), and [the milestone status](docs/STATUS.md). Use [verification gates](docs/verification.md) for change acceptance and [the roadmap](docs/roadmap.md) for work after v0.1. The earlier Frontier Atlas Local project is separate.
2. Check the active branch and working tree. If this checkout is already on `work/v01-release-readiness` with handoff documentation changes, stay on that branch and preserve the documentation. For a fresh checkout, start a task branch from current `main`. The only long-lived branch is `main` in [Frontier-Atlas-Skill](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill).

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
- On the verified `db86657` source baseline, 147 offline tests and five loopback tests passed on Apple Silicon macOS. The freshly built wheel passed the 147 offline tests. Ruff, formatting, lock validation, and all 12 jobs in the handoff PR passed. Claude Code, Codex, and the Skills CLI discovered both skills locally. Full authenticated host research remains untested. [Hosted handoff run](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/actions/runs/46140915678)
- M4 is implemented on `work/v01-release-readiness` and awaits independent review and owner merge ([PR #3](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/pull/3)). The security gates, benchmarks and their results are in [docs/evidence/M4.md](docs/evidence/M4.md) and [bench/README.md](bench/README.md). The stash named `Unreviewed M4 drafts before Kiro planning handoff` was read as a reference only (it suggested the `pip-audit` pin) and is untouched.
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

## Prompt for Kiro

```text
Continue Evidence Atlas from this checkout. Read AGENTS.md, CONTRIBUTING.md,
HANDOFF.md, docs/verification.md, CODEX_PLAN.md, and docs/roadmap.md. Check Git
status first and preserve the documentation-only handoff. If already on
work/v01-release-readiness, use that branch. Otherwise branch from current main.
Use only sumitjadhav1703/Frontier-Atlas-Skill and the Evidence Atlas checkout.

Finish M4 one gate at a time. Verify the baseline, add test-first coverage,
finish the lock audit, skill scan, cross-OS determinism, benchmarks and support
evidence. Record exact commands, outcomes, and untested checks. Get independent
review before moving to M5. Use only synthetic or approved fixtures and keep
provider calls and credentials out of the tool and tests.

After M4 approval, finish M5 and verify one-command, version-pinned installation
from a local wheel. Test setup, Doctor, uninstall, and the installed CLI without
relying on an existing PATH entry. Prepare and test release artifacts without
publishing them. Leave unresolved release blockers explicit.

After stable v0.1, implement the roadmap in sequence. Add opt-in local MCP,
then richer evidence, then self-hosted workers. Verify every scale tier before
claiming support. Use reviewed pull requests into main for completed work and
keep main as the sole long-lived branch.
```
