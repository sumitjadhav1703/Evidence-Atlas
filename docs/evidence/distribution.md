# Distribution evidence (`feat/distribution`)

This work makes Evidence Atlas installable from PyPI and the Claude Code marketplace. It ran on `feat/distribution`, branched from `main` at `f4311cf`. Nothing was uploaded, tagged or released. The owner's release steps are in [docs/dev/RELEASE.md](../dev/RELEASE.md).

Environment: macOS 27.2.1 arm64, CPython 3.13.14, uv 0.12.5, Claude Code 2.1.332, gh 2.103.3. The baseline on the new branch was `uv lock --check`, ruff, and `pytest -q -W error` with 511 passed and 2 skipped.

## Name

`https://pypi.org/pypi/evidence-atlas/json` and `https://test.pypi.org/pypi/evidence-atlas/json` both returned 404 on 2026-11-28, so the name was free. Nothing reserves it before the first upload.

## Task 1 · PyPI metadata

- Test first: `tests/test_distribution_metadata.py` ran with 4 of 6 failing (no upper bound, no authors, no keywords or classifiers, no URLs).
- `pyproject.toml` gained:
  - `requires-python = ">=3.11,<3.14"`
  - `authors = [{ name = "Sumit Jadhav" }]`, with no email
  - eight keywords
  - sorted classifiers: Alpha, Console, Developers, Science/Research, Windows, macOS, Linux, Python 3, 3.11, 3.12 and 3.13, and two Topic classifiers. There is no License classifier, because PEP 639's `license = "MIT"` replaces it.
  - `Homepage`, `Issues` and `Source` URLs
- The upper bound dropped Python 3.14+ wheels from `uv.lock`. All 36 pinned runtime versions stayed the same. 596 of 1,193 hashes, all for CPython 3.14 and 3.15 wheels (`cp314`, `cp314t`, `cp315`, `cp315t`), left the export. I regenerated `requirements-release.txt` with the documented `uv export` command, and its new SHA-256 is `ef7e589b…62ebc7`. `tools/check_release_lock.py` reports OK.
- `uv build`, `check_artifacts.py` and `twine check --strict` all passed. The wheel METADATA shows the new Author, Keywords, Project-URL, Classifier and `Requires-Python: <3.14,>=3.11` fields.
- In a fresh venv I installed the hash-locked dependencies and then the wheel. `eatlas --version` printed 0.1.0. The README demo then ran: capture `ok`, the fake `99 mm` quote gave `quote_mismatch` with exit 4, the corrected quote gave `verified` with exit 0, and `cite` returned `[S1#B4]`.

## Task 2 · Marketplaces and the launcher message

- Test first: `tests/test_distribution_marketplace.py` (4 tests) and the tightened assertion in `tests/test_m5_launchers.py` failed, 5 in all.
- Both `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` are now named `evidence-atlas`. The descriptions and the Codex `displayName` no longer say "Local". The install command is `/plugin install evidence-atlas@evidence-atlas`. The historical commands in `docs/evidence/M3.md` keep the old name, with a dated note.
- The launchers' `CLI_MISSING` `next_action` is now "Install the CLI with uv tool install evidence-atlas==0.1.0, then retry." It is pinned because the skill scanner rejects unpinned runners in plugin files. There is no `uvx` fallback and no download. A test asserts that `run.sh` and `run.ps1` contain no `uvx` and no wheel path.
- `env CLAUDE_CONFIG_DIR=<temp> claude plugin validate .` reported "Validation passed". The first run also gave advice that the README had no install line, which the README rewrite fixed. `claude plugin validate ./plugins/evidence-atlas` also passed, with one warning: no listing icon (`ICON_MISSING`).
- A test in the suite failed after the first commit: `tests/test_m5_release.py`'s pin regex captured the trailing comma in `evidence-atlas==0.1.0,`. I tightened the regex and amended the commit.

## Task 3 · Repository cleanup

- Test first: `tests/test_docs_links.py` checks every relative Markdown link and heading anchor in tracked files, excluding the test fixtures. It passed on the old tree, which shows its slug rules handle the existing anchors. After `git mv CODEX_PLAN.md HANDOFF.md docs/dev/`, 6 files failed. A script rewrote the links from their resolved targets, and I reverted one normalization in `bench/README.md` that changed nothing. Everything passes now.
- `AGENTS.md` changed only in its three links. A diff check confirmed the rule text, including "Never auto-download and execute software", is unchanged.
- I updated the plain-text paths in the Kiro prompt, the CODEX_PLAN header note and `tests/test_m5_release.py`. Dated evidence logs keep their historical mentions.
- `docs/dev/RENAME.md` lists every file that names `Frontier-Atlas-Skill`, what GitHub redirects after a rename, the trusted-publisher dependency, and the recommended order. Nothing was renamed.

## Task 4 · README

- Test first: `tests/test_distribution_readme.py`, 6 of 8 failing. It checks the three-line pitch, that the caught-quote example appears verbatim in `docs/assets/demo-transcript.txt`, that there is no GIF, placeholder or TODO, the two install paths, that wheel and hash instructions appear only under Development, that the usage sections are kept, that there is no "30 seconds" claim, and that `docs/dev/TODO.md` exists.
- The pitch was checked against `src/evidence_atlas/check.py`. `verify_report` compares each double-quoted phrase that sits next to an anchor with the normalized text of the cited block, and returns `quote_mismatch` when the phrase isn't in it. The CLI then exits 4. A bare anchor is only checked for existence. The README says so.
- `docs/dev/TODO.md` tracks the 20-second GIF.

## Task 5 · Release guide

- Test first: `tests/test_release_doc.py` failed because the file was missing. Its 5 checks cover: the publisher values read from `release.yml`; every `twine upload` uses `--repository testpypi` with `TWINE_PASSWORD="$TEST_PYPI_TOKEN"`; `read -rs` and `unset` appear; there is no `upload.pypi.org` and no literal `pypi-` token; the order is TestPyPI, then merge, then tag, then `gh release create`; and the release files come from the attested run.
- Publisher values, from the `publish` job in `release.yml`: project `evidence-atlas`, owner `sumitjadhav1703`, repository `Frontier-Atlas-Skill`, workflow `release.yml`, environment `pypi`.
- I ran the build commands in step 4 of `RELEASE.md` locally, with `SOURCE_DATE_EPOCH` set from the commit time, into a temp directory. `check_artifacts.py` and `twine check` passed. The upload command itself was not run.

## Task 6 · Dependabot and live GitHub settings

`.github/dependabot.yml` covers `uv` and `github-actions` with a weekly schedule, `cooldown.default-days: 14` and at most 5 open pull requests. It passed `check-jsonschema --builtin-schema vendor.dependabot`, and takes effect from the default branch after merge.

I recorded each live setting before changing it and read it back afterwards:

| Setting | Before | After | Undo |
| --- | --- | --- | --- |
| About description | empty | "Catches invented quotes in AI-written research: checks every cited quote against its captured source and fails (exit 4) when the words aren't there. CLI plus Claude Code and Codex skills." | `gh repo edit sumitjadhav1703/Frontier-Atlas-Skill --description ""` |
| Topics | none | agent-skills, ai-agents, citations, claude-code, cli, evidence, fact-checking, llm, python, research-tools | `gh repo edit sumitjadhav1703/Frontier-Atlas-Skill --remove-topic <name>` for each |
| Dependabot alerts | off (404) | on (204) | `gh api -X DELETE repos/sumitjadhav1703/Frontier-Atlas-Skill/vulnerability-alerts` |
| Secret scanning | enabled | enabled (no change) | `PATCH security_and_analysis.secret_scanning.status=disabled` |
| Push protection | enabled | enabled (no change) | `PATCH security_and_analysis.secret_scanning_push_protection.status=disabled` |
| CodeQL default setup | `not-configured` | `configured`, default suite, `actions` and `python`, weekly schedule (first run 46176732002) | `gh api -X PATCH repos/sumitjadhav1703/Frontier-Atlas-Skill/code-scanning/default-setup -f state=not-configured` |

I made no Projects board and no wiki changes. Dependabot security update pull requests (`dependabot_security_updates`) stay disabled, because they were not requested.

## Independent review

One read-only pass returned `VERDICT: APPROVE` with no blocking findings. I fixed these non-blocking items before the PR, with 3 tests failing first:
- The README's 10 relative links would 404 on the permanent PyPI page, so they are now absolute GitHub URLs, and a test checks they point at real paths.
- `RELEASE.md` step 5 put the tag commands in the same block as the CI check. Now `gh run watch --workflow ci.yml --exit-status` comes first, in its own block.
- The TestPyPI token is no longer exported. The TestPyPI install adds `--no-build`, and the check venv uses Python 3.13.
- Both the wheel and sdist attestations are verified.
- The tag-ruleset deletion bypass is noted next to the rollback step.
- Publishers are described as remove-and-re-add, not editable.
- Both `SKILL.md` files now name `uv tool install evidence-atlas==0.1.0` instead of a "supplied wheel".
- The README says "double-quoted phrase".

Dependabot uv pull requests will need `requirements-release.txt` re-exported by hand. That note is in `.github/dependabot.yml` and `docs/dev/TODO.md`.

## Final local checks

At `277f5ee` plus this log (re-run after the review fixes at `6616efe`: 567 passed, 2 skipped; plugin validate passed; clean-venv demo exits 0, 4, 0):

- `uv lock --check` passed (96 packages).
- `pytest -q -W error` gave 562 passed and 2 skipped. The skips are the PowerShell launcher tests, because this Mac has no PowerShell.
- `ruff check .` and `ruff format --check .` passed (103 files).
- `claude plugin validate .` and `claude plugin validate ./plugins/evidence-atlas` both reported "Validation passed", the latter with the icon warning.
- Skill scan: 0 findings. `check_release_lock.py`: OK. `git diff --check main...HEAD`: clean.
- `uv build`, `check_artifacts.py` and `twine check --strict` all passed.
- In a clean venv: `--version` printed 0.1.0, the fake quote exited 4, the fix exited 0, and `cite` returned `S1#B4`. `run.sh` with no CLI exited 5 with the pinned install command.

Hosted CI results are in the pull request.

## Not verified

- Uploads to TestPyPI and PyPI, the tag-triggered `release.yml` run, the PyPI pending publisher and the `pypi` environment. These are owner steps.
- `/plugin marketplace add sumitjadhav1703/Frontier-Atlas-Skill` from GitHub. Only local `claude plugin validate` ran, because GitHub serves `main`, and the renamed marketplace exists there only after merge.
- PowerShell launcher tests locally. They run in the Windows CI smoke, on `pwsh` 7, not Windows PowerShell 5.1.
- Dependabot pull requests, which start after merge, and the first CodeQL results.
- `uv tool install evidence-atlas` from PyPI, until it is published.
