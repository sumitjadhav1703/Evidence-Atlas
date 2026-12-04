# Release prep for 0.1.0: audit, TestPyPI rehearsal and README

Branch `release/v0.1.0-prep`, from `main` at `c8ed765`, 2026-12-05. macOS 27.2.1 arm64, uv 0.13.12, uv-managed CPython 3.13.14, VHS 0.12.1 with ttyd 1.7.7 and ffmpeg 9.1 (Homebrew), Google Chrome 158 for the PNG export, Claude Code 2.1.335, gh 2.106.0.

Every setup, doctor, uninstall and MCP run below used a scratch `HOME` with `XDG_*`, `APPDATA` and `LOCALAPPDATA` under it. Paths are shown as `<S>` for the session scratch folder.

## Audit results

| Item | Status | Evidence |
| --- | --- | --- |
| A1 wheel and README commands | PASS | `uv build` gave a 168,263-byte wheel and a 1,025,959-byte sdist. The wheel lists every module, the schemas, `_demo.txt` and `_bundled_skill`; `diff -r` of `_bundled_skill` against `skills/` reported 10 identical files. The sdist has no `.venv`, `.kiro`, `.impeccable` or `.claude`. In a fresh Python 3.13 venv outside the repository (hash-pinned dependencies, then the wheel with `--no-deps`), `eatlas --version` printed `eatlas, version 0.1.0`. `setup --dry-run` exited 0, and `doctor --json` reported `needs_attention` before setup and `ok` after `setup --yes`. The README example run exactly as written: `capture` and `show` exited 0; on a terminal `check` printed `1:10 quote_mismatch [S1#B1]` and exited 4, then `1:10 verified [S1#B1]` and exited 0 after the fix; `cite` returned `S1#B1`; `export --to md` and `--to docx` exited 0. |
| A2 Python 3.11 to 3.14 | PASS | PR #42 run 47391948483 and `main` run 47400814747 (on `c8ed765`) passed 26 of 26 jobs, including the 16 test lanes (4 OSes × 4 Pythons), `determinism-compare` and `install-smoke` on 4 OSes. The README now links the `main` run instead of the older 12-lane run. |
| A3 versions agree | PASS | Covered by `tests/test_agent_plugins.py`, `tests/test_m5_release.py` and `tests/test_m7_versioning.py`; no new test was needed. |
| A4 release workflow | PASS, changed | `release.yml` is tag-only, least privilege, gated, builds once, runs `twine check --strict` and the install smoke test, attests, and publishes through OIDC from the `pypi` environment. Added `testpypi.yml` for a manual TestPyPI rehearsal from `main` (see below). |
| A5 metadata | PASS | `twine check --strict` PASSED for the wheel and sdist. There is no License classifier on purpose: PEP 639 `license = "MIT"` forbids one. `evidence-atlas` returns 404 on PyPI and TestPyPI, so the name is free. |
| A6 security | PASS | pip-audit: 36 pinned packages, 0 vulnerabilities. `tools/check_release_lock.py`: matches (36 pins). `tools/skill_scan.py`: 17 files, 0 findings. Open Dependabot, code scanning and secret scanning alerts: 0, 0 and 0 (`gh api …/alerts?state=open`). No tokens or personal email addresses in tracked files. The extracted wheel has no `/Users/` paths. The sdist carries two historical evidence lines that quote a local uv error with the public GitHub username (`docs/evidence/M5.md:75`, `docs/evidence/wave-5-task-1.md:149`); evidence notes are never rewritten, so they stay. |
| A7 tests and gates | PASS | See [Gates](#gates). No type checker is configured, so type checks are not applicable. |

## Changes

- **Carry-over doc fixes.** The determinism manifest bullet in the changelog is tagged A1-3. The bug-fix tracker marks R4 merged (#42) and adds R5 for this branch. The uninstall reference now says exactly which folders are removed when empty: the agent `skills` folders that setup created stay. This was checked against the installed wheel: after `uninstall --yes`, `<S>/home/.claude/skills` and `<S>/home/.agents/skills` remained, empty. `docs/todo.md` tracks removing them, and tracks that MCP `eatlas_capture` refuses `out: "~/runs/tilde"` with `INVALID_ARGUMENTS` ("out must be a run ID … or an absolute path"), also checked against the installed wheel.
- **TestPyPI rehearsal.** `.github/workflows/testpypi.yml` runs on `workflow_dispatch`, refuses any ref but `main`, and publishes to `https://test.pypi.org/legacy/` from the `testpypi` environment with `id-token: write` on the publish job only. `tests/test_testpypi_workflow.py` checks that its gates, build and publish download steps equal `release.yml`'s. A mutation that deleted the install smoke line from `testpypi.yml` made that test fail. `docs/dev/RELEASE.md` step 3 now starts the workflow and checks that the run built the recorded commit; the token-based twine upload is gone.
- **Demo.** `docs/assets/tapes/hero.tape` is recorded by VHS through `tools/record_demos.py`, which builds the wheel, installs it in a scratch venv with the hash-pinned dependencies, and runs the tape in an empty `/tmp/eatlas-demo` folder. The hidden part of the tape only writes `notes.txt` and `report.md`; everything on screen is typed commands and real output. `docs/assets/hero.gif` is 1100×440, 15.0 s and 117,111 bytes. `bench/demo.py` now records the same heron example into `docs/assets/demo-transcript.txt`, and a test checks that the tape types the transcript's commands and texts. The Pillow renderer (`bench/render_gif.py`) and `docs/assets/demo.gif` are removed.
- **Assets.** Hand-written SVG logo and How it works diagram, each in light and dark, with titles and text descriptions. `docs/assets/social-preview.png` (1280×640) was exported from its SVG with headless Chrome.
- **README.** Rewritten from 152 to 197 lines. Notes on six reference READMEs are in [docs/dev/readme-research.md](../dev/readme-research.md). The "Works with" table is checked against `docs/agents.md` by a test, and mutating one cell made it fail.
- **Link checks.** `tests/test_docs_links.py` also resolves absolute `github.com/…/blob|tree/main/` and `raw.githubusercontent.com/…/main/` links, and HTML `src`, `srcset` and `href`, in every current Markdown file against the checkout. Evidence notes and audit reports are skipped because they are historical.
- **Release notes.** Draft at [docs/dev/release-notes-v0.1.0.md](../dev/release-notes-v0.1.0.md).

## Rendering checks

| Check | Result |
| --- | --- |
| `readme_renderer` 46.0 with `[md]`, GFM variant (what PyPI uses) | `<picture>` kept with its light `<img>` fallback, `<source>` stripped as expected; 6 images, 1 table, centered heading and footer kept. The four per-agent install blocks were `<details>` in this check; at the owner's request they became plain `###` headings afterwards |
| `gh api markdown -f mode=gfm` rendered in the browser pane at 375×812 (mobile) | page scroll width 375, no element outside the viewport except scrollable code and tables; every image scaled to the 343-pixel content width |
| `curl -L` on every external link in the README and the research note, once | all 200, except the six links to files that exist only on this branch until merge (`hero.gif`, `hero.tape`, the logo and diagram SVGs) |

## Gates

Run on a clean detached checkout of the final content (`d715f3a`, before the review section of this note was added), macOS arm64, Python 3.13.14:

| Command | Result |
| --- | --- |
| `uv lock --check` | passed |
| `uv run --locked ruff check .` and `ruff format --check .` | passed; 174 files formatted |
| `uv run --locked pytest -q -W error` | 2038 passed, 19 skipped (PowerShell, Windows-only and agent-host tests) |
| `python3 tools/check_release_lock.py` | matches, 36 pins |
| `python3 tools/skill_scan.py --format text` | 17 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py` | 24 cases written |
| `uv build` then `tools/check_artifacts.py` | PASS; wheel 169,514 bytes, sdist 1,163,861 bytes |
| `uv run --locked --only-group release twine check --strict` | PASSED for both files |
| `claude plugin validate .` | passed with the known warnings (no icon; root `CLAUDE.md` is not plugin context) |
| pip-audit with a fresh cache on `requirements-release.txt` | 36 packages, 0 vulnerabilities (run at the start of the branch; the runtime pins did not change) |

An earlier full run, before the redaction test was updated, had 1 failure: `test_m9_bench_audit.py::test_m28_demo_redacts_report_and_workdir_paths` still expected the old `RUN` label. That fix is now part of the demo commit.

## Review round 1

An independent read-only reviewer ran the eight targeted test modules (193 passed), repeated the README example in a scratch profile, checked the README claims against `eatlas schema cli --json`, `docs/agents.md`, the network code and `bench/README.md`, looked at the last GIF frame, and checked `testpypi.yml` against `release.yml`. Verdict: request changes, with two blockers.

- **Footer claim.** "No quotes were invented in the making of this README" was false, because the README invents the 15-heron quote on purpose. The footer is removed.
- **Drawn terminal in the social preview.** The preview showed a hand-drawn terminal box. Its strings were real output, but a drawn terminal is mocked output. The box is removed; the preview now has only the logo, tagline, description and repository address.

Non-blocking fixes taken: the redaction test update was squashed into the demo commit so every commit passes; the tape comment says only the `eatlas` output lines match the transcript; `record_demos.py` passes `--no-python-downloads` to `uv venv`; RELEASE.md step 3 picks only a rehearsal run created after the dispatch; the FAQ names exit codes 2 and 5; the CLI list adds `pack`, `schema` and `version`. Left as is: the README number test accepts any number found anywhere in the evidence notes, so it catches new large numbers but not small ones.

Separately, at the owner's request, the four per-agent plugin install blocks are plain headings instead of collapsible `<details>` blocks.

## Not tested here

- The `testpypi.yml` and `release.yml` runs themselves. They need the pending publishers and environments that only the owner can create.
- The README images on GitHub and PyPI. They point at `main` and load only after merge.
- A model session in any agent.
