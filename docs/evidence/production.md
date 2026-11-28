# Production-readiness evidence (`feat/production-readiness`)

This work prepares the v0.1.0 release: it fixes the open Dependabot alerts, uses the `Evidence-Atlas` repository name everywhere, removes stale handoff documents, adds `eatlas uninstall`, documents the six agents setup supports, and rewrites the README. It ran on `feat/production-readiness`, branched from `main` at `e18cb8a`. Nothing was uploaded, tagged or released, and no alert was dismissed.

Environment: macOS 27.2.1 arm64, CPython 3.13.14, uv 0.12.5, gh 2.103.3, Claude Code 2.1.332, Codex CLI 0.172.0, Node v24. `pwsh` is not installed, and Cursor, Gemini CLI, Copilot CLI and OpenCode are not installed. The baseline on the new branch was `uv lock --check`, ruff, and `pytest -q -W error` with 567 passed and 2 skipped.

## Dependabot alerts

`gh api "repos/sumitjadhav1703/Evidence-Atlas/dependabot/alerts?state=open&per_page=100" --paginate` returned 44 open alerts on 2026-11-29. All are in `uv.lock`, all are direct dependencies, and all are in development scope. None affects the runtime pins in `requirements-release.txt`.

| Package | Locked version | Alerts | Critical | High | Medium | Fixed in |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Pillow (`bench` group) | 12.3.0 | 43 | 5 | 24 | 14 | 13.0.0 |
| pytest (`dev` group) | 8.4.2 | 1 | 0 | 0 | 1 | 9.0.3 |

| # | Package | Severity | GHSA | CVE | Vulnerable range | First patched |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | pytest | medium | GHSA-6w46-j5rx-g56g | CVE-2025-71176 | < 9.0.3 | 9.0.3 |
| 2 | Pillow | critical | GHSA-8g5g-8vmr-9782 | CVE-2026-112403 | <= 12.3.0 | 13.0.0 |
| 3 | Pillow | high | GHSA-c6hw-5grf-ff96 | CVE-2026-112404 | >= 8.1.0, < 13.0.0 | 13.0.0 |
| 4 | Pillow | medium | GHSA-462x-pgg6-55fp | CVE-2026-112395 | >= 8.2.0, < 13.0.0 | 13.0.0 |
| 5 | Pillow | high | GHSA-p4wg-p73j-c528 | CVE-2026-112895 | >= 5.1.0, < 13.0.0 | 13.0.0 |
| 6 | Pillow | high | GHSA-pchr-8j38-3x4p | CVE-2026-112896 | <= 12.3.0 | 13.0.0 |
| 7 | Pillow | high | GHSA-q45j-58j2-45rg | CVE-2026-112897 | >= 5.3.0, < 13.0.0 | 13.0.0 |
| 8 | Pillow | medium | GHSA-vx6w-vv9f-6gvg | CVE-2026-112899 | >= 2.3.0, <= 12.3.0 | 13.0.0 |
| 9 | Pillow | high | GHSA-65qm-jvmh-6pqg | CVE-2026-112400 | >= 9.2.0, < 13.0.0 | 13.0.0 |
| 10 | Pillow | high | GHSA-58r4-6rv3-gfh8 | CVE-2026-112397 | <= 12.3.0 | 13.0.0 |
| 11 | Pillow | critical | GHSA-w889-685w-c8fh | CVE-2026-112900 | >= 2.6.0, < 13.0.0 | 13.0.0 |
| 12 | Pillow | medium | GHSA-4558-3h8r-v8xp | CVE-2026-112394 | <= 12.3.0 | 13.0.0 |
| 13 | Pillow | high | GHSA-7mwm-ghpf-9vrm | CVE-2026-112402 | <= 12.3.0 | 13.0.0 |
| 14 | Pillow | high | GHSA-j4m9-6w36-pw47 | CVE-2026-112893 | >= 10.0.0, < 13.0.0 | 13.0.0 |
| 15 | Pillow | high | GHSA-cp9v-662q-vvx9 | CVE-2026-112405 | >= 12.0.0, < 13.0.0 | 13.0.0 |
| 16 | Pillow | high | GHSA-27h8-gf7j-v5hc | CVE-2026-112392 | <= 12.3.0 | 13.0.0 |
| 17 | Pillow | medium | GHSA-fc9g-5qg7-mf45 | CVE-2026-112891 | >= 9.2.0, < 13.0.0 | 13.0.0 |
| 18 | Pillow | high | GHSA-22hg-r758-rrw9 | CVE-2026-112390 | >= 7.2.0, < 13.0.0 | 13.0.0 |
| 19 | Pillow | medium | GHSA-74r2-7ff9-mjj2 | CVE-2026-112401 | >= 5.4.0, < 13.0.0 | 13.0.0 |
| 20 | Pillow | medium | GHSA-rfgq-q3w2-pmv2 | CVE-2026-112898 | >= 9.1.0, < 13.0.0 | 13.0.0 |
| 21 | Pillow | medium | GHSA-xgh8-jp6q-p5x8 | CVE-2026-112901 | <= 12.3.0 | 13.0.0 |
| 22 | Pillow | medium | GHSA-254f-3936-288h | CVE-2026-112391 | >= 5.1.0, < 13.0.0 | 13.0.0 |
| 23 | Pillow | high | GHSA-jg86-v3jv-hrpm | CVE-2026-112894 | >= 5.1.0, < 13.0.0 | 13.0.0 |
| 24 | Pillow | high | GHSA-gg2r-wvfm-q9rx | CVE-2026-112892 | >= 4.1.0, < 13.0.0 | 13.0.0 |
| 25 | Pillow | high | GHSA-5xm2-6676-qcp9 | CVE-2026-112399 | >= 8.1.0, < 13.0.0 | 13.0.0 |
| 26 | Pillow | high | GHSA-f2g6-542v-9j58 | CVE-2026-112406 | >= 5.1.0, < 13.0.0 | 13.0.0 |
| 27 | Pillow | medium | GHSA-4rr5-89j8-mwwm | CVE-2026-112396 | >= 11.3.0, < 13.0.0 | 13.0.0 |
| 28 | Pillow | critical | GHSA-332p-7hrc-92wf | CVE-2026-112393 | >= 2.0.0, < 13.0.0 | 13.0.0 |
| 29 | Pillow | medium | GHSA-p8hx-v2p6-rp84 | CVE-2026-96636 | < 13.0.0 | 13.0.0 |
| 30 | Pillow | high | GHSA-g842-9rc4-69pw | CVE-2026-96637 | < 13.0.0 | 13.0.0 |
| 31 | Pillow | medium | GHSA-24rc-8hj2-v98c | CVE-2026-96638 | >= 9.1.0, < 13.0.0 | 13.0.0 |
| 32 | Pillow | critical | GHSA-v9pv-5gc8-w2m6 | CVE-2026-96639 | >= 11.0.0, < 13.0.0 | 13.0.0 |
| 33 | Pillow | high | GHSA-mrfp-p49p-3hf2 | CVE-2026-96640 | >= 5.1.0, < 13.0.0 | 13.0.0 |
| 34 | Pillow | medium | GHSA-4rm8-3hmm-39fg | CVE-2026-96641 | < 13.0.0 | 13.0.0 |
| 35 | Pillow | high | GHSA-3j72-p6qg-6xp7 | CVE-2026-96642 | < 13.0.0 | 13.0.0 |
| 36 | Pillow | high | GHSA-g4qv-2jxx-769h | CVE-2026-96643 | >= 11.0.0, < 13.0.0 | 13.0.0 |
| 37 | Pillow | high | GHSA-9v9v-9qvf-h2hj | CVE-2026-96644 | < 13.0.0 | 13.0.0 |
| 38 | Pillow | high | GHSA-g7cr-3p24-7wf7 | CVE-2026-96778 | >= 9.4.0, < 13.0.0 | 13.0.0 |
| 39 | Pillow | high | GHSA-78g4-xqwv-q3g8 | none | >= 11.1.0, < 13.0.0 | 13.0.0 |
| 40 | Pillow | medium | GHSA-654x-cwwv-5j9c | CVE-2026-114501 | >= 11.2.1, < 13.0.0 | 13.0.0 |
| 41 | Pillow | critical | GHSA-5x8w-8jj5-q52h | CVE-2026-112398 | <= 12.3.0 | 13.0.0 |
| 42 | Pillow | high | GHSA-xvh5-g6gv-559v | CVE-2026-112902 | >= 5.4.0, <= 12.3.0 | 13.0.0 |
| 43 | Pillow | high | GHSA-xcvg-w56q-r89m | CVE-2026-128067 | <= 12.3.0 | 13.0.0 |
| 44 | Pillow | medium | GHSA-wqgw-9xfh-qf2g | CVE-2026-128066 | <= 12.3.0 | 13.0.0 |

### Fixes

- **Pillow.** Pillow was used only to render `docs/assets/demo.gif`. It is removed from every dependency group and from `uv.lock`. The renderer moved to `bench/render_gif.py`, a standalone script whose inline metadata (PEP 723) declares `dependencies = ["pillow==13.0.0"]`, run with `uv run --script bench/render_gif.py`. Re-rendering the committed transcript gave a byte-identical GIF of 33991 bytes. Upgrading Pillow inside the lock was rejected because the project does not need it.
- **pytest.** Bumped from 8.4.2 to 9.0.3, the lowest version that fixes alert 1.
- **Release age.** Pillow 13.0.0 was released on 2026-10-16 and pytest 9.0.3 on 2026-04-07. Both are older than 14 days, so no per-package exception was needed.
- The alerts close when GitHub rescans `main` after the merge. The count can only be confirmed then.

### Open Dependabot pull requests

None of these is part of this branch, so none is superseded. They stay open for the owner.

- #6 bumps `astral-sh/setup-uv` from 9.0.0 to 10.3.3 in `ci.yml` and `release.yml`.
- #7 bumps pytest to 9.2.0. This branch uses 9.0.3, the lowest fixing version, so #7 becomes a plain upgrade from 9.0.3 after the merge.
- #8 bumps ruff from 0.17.4 to 0.17.5.

## Tests written first

Each commit's new and changed tests were run against its parent tree in a temporary worktree (`git worktree add --detach /tmp/wt-<commit> <commit>^`, then `git checkout <commit> -- <tests>` and `uv run --locked pytest -q`):

| Commit | Change | Tests on the parent tree |
| --- | --- | --- |
| `431bc19` | Pillow removed, pytest 9.0.3 | 2 failed, 4 passed, 1 skipped (`tests/test_m4_bench_demo.py`) |
| `96462d6` | rename, deleted handoff docs, standalone `AGENTS.md` and `CONTRIBUTING.md`, release order | 11 failed, 27 passed (5 files) |
| `ef221dd` | `eatlas uninstall` | 16 failed, 3 passed (`tests/test_uninstall.py`, `tests/test_m5_install_smoke.py`) |

For the README and agents guide, the new tests in `tests/test_distribution_readme.py` and the dated-changelog test failed before the docs were written: 8 failed, 16 passed.

## Agent documentation

Each agent's skill folder was checked against its documentation on 2026-11-29. All six match the folders in `_AGENT_ROOTS` in `src/evidence_atlas/setup.py`, so setup was not changed.

| Agent | Personal skill folder in the docs | Setup folder | Source |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills` | `~/.claude/skills` | <https://code.claude.com/docs/en/skills> |
| Codex | `$HOME/.agents/skills` | `~/.agents/skills` | <https://learn.chatgpt.com/docs/build-skills> |
| Cursor | `~/.cursor/skills/` or `~/.agents/skills/` | `~/.cursor/skills` | <https://cursor.com/docs/skills> |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/` | `~/.gemini/skills` | <https://geminicli.com/docs/cli/skills/> |
| Copilot CLI | `~/.copilot/skills` or `~/.agents/skills` | `~/.copilot/skills` | <https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills> |
| OpenCode | `~/.config/opencode/skills` | `~/.config/opencode/skills` | <https://opencode.ai/docs/skills/> |

Cursor, Gemini CLI, Copilot CLI and OpenCode also read `~/.agents/skills`, and Cursor and OpenCode read `~/.claude/skills`. Setup always fills both, so these agents can list each skill twice with identical content. `docs/agents.md` says so. Setup was not changed.

## Host checks

Each check used a new temporary profile: `CLAUDE_CONFIG_DIR=$(mktemp -d)` for Claude Code, `CODEX_HOME=$(mktemp -d)` for Codex, and `HOME=$(mktemp -d)` for setup. No model session was started.

| Agent | Version | Check | Result |
| --- | --- | --- | --- |
| Claude Code | 2.1.332 | `claude plugin validate .` and `claude plugin validate ./plugins/evidence-atlas` | PASS. The plugin check gave one warning, `ICON_MISSING`, which is tracked in `docs/dev/TODO.md`. |
| Claude Code | 2.1.332 | `claude plugin marketplace add ./`, `claude plugin install evidence-atlas@evidence-atlas`, `claude plugin list`, `claude plugin uninstall evidence-atlas@evidence-atlas` | PASS. The list showed version 0.1.0, enabled. After uninstall only the built-in plugins were listed. |
| Claude Code | 2.1.332 | The same with `claude plugin marketplace add sumitjadhav1703/Evidence-Atlas` (cloned from GitHub `main`), then `claude plugin marketplace remove evidence-atlas` | PASS. After removal `installed_plugins.json` listed no plugins and `known_marketplaces.json` was empty. Claude Code kept an inactive copy under `plugins/cache/evidence-atlas/`, which `docs/agents.md` mentions. |
| Codex | 0.172.0 | `codex plugin marketplace add ./`, `codex plugin add evidence-atlas@evidence-atlas`, `codex plugin list`, `codex plugin remove evidence-atlas@evidence-atlas` | PASS. Both `SKILL.md` files were in the plugin cache, the list showed "installed, enabled" at 0.1.0, and no `SKILL.md` remained after removal. |
| Codex | 0.172.0 | The same with `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin marketplace remove evidence-atlas` | PASS. `plugin remove` left the cloned marketplace with 2 `SKILL.md` files. `marketplace remove` deleted it, leaving 0. |
| Setup, all six folders | eatlas 0.1.0 | `eatlas setup --yes` in a temporary home with `.cursor`, `.gemini`, `.copilot` and `.config/opencode` folders, then `eatlas uninstall --yes` | PASS. Setup wrote both skills (9 files) into each of the six folders and its offline self-check passed. Uninstall removed every file and every skill folder it created, and no files were left. Empty parent folders were left in place: the six `skills` folders, `~/.agents` and `~/.claude` (which setup had created in this home), and `~/Library/Application Support` and `~/Library/Caches`. |

The quick start in the README was also run with the installed CLI: capture of a one-line `notes.txt` gave `ok`, the wrong quote gave `1:10 quote_mismatch [S1#B1]` with exit 4, the corrected quote gave `1:10 verified [S1#B1]` with exit 0, `cite` returned `[S1#B1]`, and the DOCX export succeeded.

## Release checks

First run on commit `2b63a10`, then run again on 2026-11-29 after the review fixes below. The table shows the second run. The commands in the tool shell cleared inherited `XDG_*` variables for the temporary-home checks; with them set to another home, setup and uninstall correctly refused with `UNSAFE_PATH`.

| Check | Result |
| --- | --- |
| `uv lock --check` | Resolved 95 packages, no drift |
| `uv run --locked ruff check .` and `ruff format --check .` | All checks passed; 106 files already formatted |
| `uv run --locked pytest -q -W error` (offline, loopback only) | 600 passed, 4 skipped. The skips are 2 PowerShell tests (no `pwsh`), the Windows junction test, and the Pillow render test, which runs only when Pillow is importable. |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `pip-audit` on `requirements-release.txt` with `--require-hashes` and a fresh cache, then `tools/audit_report.py` | 36 packages audited, 0 skipped, 0 vulnerabilities, 0 exceptions, PASS |
| `python3 tools/skill_scan.py --format text` | 14 files scanned, 0 findings, PASS |
| `claude plugin validate .` and `./plugins/evidence-atlas` | Validation passed; the plugin check warned `ICON_MISSING` |
| `git diff --check main...HEAD` | No whitespace errors |
| `uv build`, `tools/check_artifacts.py`, `twine check --strict` | PASS. Wheel SHA-256 `d7b8d1d2…06fb56`, sdist `a6673830…18eda0` |
| Clean venv: hash-locked dependencies, then the wheel with `--no-index --no-deps` | `eatlas, version 0.1.0`. The fixture capture gave `ok`, the `99 mm` quote gave `quote_mismatch` with exit 4, the `32 mm` quote gave `verified` with exit 0, and `cite` returned `[S1#B4]`. |
| The same venv in a temporary home | `uninstall` preview created no files. `setup --yes` wrote 21 files. `uninstall --purge` without `--yes` listed every path and exited 2. `uninstall --yes` left no files. |
| `tools/install_smoke.py` with the wheel and `--constraints` | 14 of 14 steps PASS. After `uninstall --yes` the only file left was the backup of the edited skill, reported as kept. `uninstall --purge --yes` left no files. |

## Review

One read-only review of `git diff main...HEAD` returned four blocking findings. Each fix started with a test that failed on the unfixed code.

- **Windows junctions.** `os.walk` enters junctions even with `followlinks=False`, so a junction in the cache, quarantine or backups could lead uninstall to delete files outside the profile. `_tree` now prunes linked folders, every folder check uses `_linked`, which detects reparse points, and `_delete` rechecks the parent folders right before each deletion. Tests: a simulated junction in the cache and in quarantine (both failed first), a real junction test that runs only on Windows CI, and a run folder swapped for a symlink after planning. Without the parent recheck, uninstall did not refuse in that last test and went on to delete through the link.
- **Demo folders.** Uninstall removed any cache folder whose name started with `demo-`, including a user's `demo-mine`. It now matches only the names setup creates, `demo-` plus 8 characters. The new test failed first.
- **Evidence wording.** This file said uninstall removed every folder it created. Empty parent folders remain, and the host-check row now lists them.
- **Release commit.** `RELEASE.md` now records `RELEASE_SHA` from `origin/main` after the merge, watches CI for that commit, builds TestPyPI from a detached checkout of it, checks it is still on `origin/main`, and tags it by hash. The alert count command now counts lines after pagination instead of printing one count per page. With 44 open alerts both forms printed 44; with more than one page the old form would print several numbers. The new tests failed first.

A non-blocking finding was also fixed: on Windows the cache folder is inside the data folder, so cache files were reported both as kept and as removed. A test with that layout failed first and now passes. The other non-blocking notes were left as they are: planning happens before the install lock is taken, `setup --uninstall` prints less detail than `eatlas uninstall`, and `bench/render_gif.py` pins Pillow without hashes.

## Hosted CI

The first run on pull request #9 ([run 46186009358](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46186009358), commit `82bde2d`) passed 44 checks and failed `install-smoke (windows-latest)`. Uninstall itself was right: the only extra file was `AppData/Local/Microsoft/PowerShell/StartupProfileData-NonInteractive`, which PowerShell writes into the profile when the smoke runs `run.ps1`. `tools/install_smoke.py` now leaves files under `AppData/Local/Microsoft/PowerShell/` out of the leftover count and reports them separately. Its new test failed first. [Run 46191849585](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46191849585) on commit `c0d8288` passed all 21 jobs. The Windows test lanes report 592 passed and 13 skipped without naming the skips, so it is not confirmed that the Windows-only junction test in `tests/test_uninstall.py` ran.

## Not tested

- Cursor, Gemini CLI, Copilot CLI and OpenCode were not installed, so no agent loaded the skills. The README marks them "Documented, untested".
- No authenticated model session was run in Claude Code or Codex.
- PowerShell launchers outside CI, and Windows PowerShell 5.1.
- TestPyPI and PyPI uploads, the tag-triggered release workflow, and the Dependabot alert count after the merge.
