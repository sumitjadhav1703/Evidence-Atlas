# Bug-hunt fix workflow

This page tracks the fixes for the 25 findings in [docs/audit/bug-hunt-2026-12.md](../audit/bug-hunt-2026-12.md). It also explains how to resume the work after an interruption. A maintainer or a new agent session should be able to continue from this page alone.

The goal is a solid `main` to publish before the Waves 6–8 work in [docs/roadmap.md](../roadmap.md) starts. Publishing is the owner's job and is not part of this workflow.

## Decisions

These were made by the owner on 2026-12-02.

- **B4:** quotes must match at word boundaries. ADR 0002 is updated in the same PR.
- **B5:** superscript and subscript digits are mapped inside `anchors.normalize_text` before NFKC, and `PARSER_VERSION` goes from "2" to "3". Anchor hashes change for blocks that contain them.
- **Merging:** each PR is squash-merged once every GitHub check passes, with no extra approval step.

## Tracker

Each group owns its files, so groups don't conflict in code. Each group's PR updates its own row here. On `main`, this table shows what has merged.

| Group | Branch | Owns | Findings | Status |
|---|---|---|---|---|
| G0 | `docs/bugfix-workflow` | this page, `docs/todo.md` | workflow and tracker | merged |
| G1 | `fix/bughunt-ci-bench` | `.github/workflows/ci.yml`, `bench/render_gif.py`, `bench/install.py`, `bench/results/install.json`, `bench/README.md` | C3, C4, C7, C8 | merged |
| G2 | `fix/bughunt-skill-scan` | `tools/skill_scan.py` | A5, A6, A10 | merged |
| G3 | `fix/bughunt-collection` | `robots.py`, `frontier.py`, `http_body.py` | A4, A7, A9 | merged |
| G4 | `fix/bughunt-mcp-cli-profile` | `mcp_server.py`, `cli.py`, `doctor.py`, `uninstall.py` | C2, C5, C6, B7 | merged |
| G5 | `fix/bughunt-capture` | `html_capture.py`, `crawl.py` (link text only), `PARSER_VERSION` in `capture.py` | A1, A2, A3, A8 | merged |
| G6 | `fix/bughunt-check` | `check.py`, `anchors.py`, ADR 0002, quote-matching docs | B1, B2, B3, B4, B5, B6 | merged |

The status values are `todo`, `coding`, `review`, `PR #N` and `merged`. Merge order is G0, then G1 to G6. G1 goes first among the fixes, because C3 and C4 make CI fail on errors and warnings it now ignores. G5 and G6 both need `PARSER_VERSION` "3": the first of them to merge bumps it, and the other keeps "3" when it rebases.

### Release prep, December 2026

A pre-publish audit of `93faf33` (three read-only agents: runnable and clear, security, correctness) and the root plugin layout run through the same loop. The plan and triage are in each PR's evidence note.

| Group | Branch | Owns | Findings | Status |
|---|---|---|---|---|
| R1 | `fix/release-prep` | `pyproject.toml`, `uv.lock`, `requirements-release.txt`, CI, `CHANGELOG.md`, `tools/check_artifacts.py`, `tools/determinism_manifest.py`, `frontier.py` (tld warning), `check.py` (`_UNSPACED` only) | Python 3.14, 0.1.0 changelog, local-state guards, A1-3, CodeQL alerts #1 and #2 | merged (#39) |
| R2 | `feat/root-plugin-layout` | plugin manifests, `skills/`, marketplaces, README, `docs/agents.md`, contributor rules | roadmap 7.1 | merged (#40) |
| R3 | `fix/audit-capture` | `html_capture.py`, `decode.py` | A3-1, A3-2, A3-3, A2-2 | merged (#41) |
| R4 | `fix/audit-cli-mcp` | `mcp_server.py`, `cli.py`, `setup.py`, `doctor.py`, `uninstall.py` | A2-1, A1-2, A3-4, A3-6, A2-3, A1-4 to A1-7 | merged (#42) |
| R5 | `release/v0.1.0-prep` | README, `docs/assets/`, `bench/demo.py`, `tools/record_demos.py`, `.github/workflows/testpypi.yml`, `docs/dev/RELEASE.md`, release docs | release audit A1 to A7, README overhaul, TestPyPI dry run | in progress |

Merge order is R1, R2, R3, R4, R5. A3-5 (select and ruby text joining) and A3-7 (INDEX.md reading order) are deferred to [docs/todo.md](../todo.md).

## The loop for each group

1. **Worktree.** Create it from the latest `main`: `git worktree add -b <branch> ../wt-bughunt-<name> origin/main`. Skip this if the branch already exists; then use `git worktree add ../wt-bughunt-<name> <branch>`.
2. **Coder.** One agent per group. It works only in its worktree and on the files its group owns, using the coder rules below. It commits and pushes after each finding.
3. **Reviewer.** A fresh, read-only agent, using the reviewer rules below. It returns APPROVE or a list of blockers.
4. **Blockers.** The blockers go back to the coder, and the reviewer runs again. After three rounds, the orchestrating session fixes the branch itself.
5. **PR.** Rebase on `origin/main`, run the gates, push with `--force-with-lease` and open the PR. Once every check passes, squash-merge with a `(#N)` subject and delete the branch.
6. **Conflicts.** `CHANGELOG.md`, `docs/evidence/README.md`, `docs/todo.md` and this page change in every group. Keep both sides, in merge order.

No more than three agents run at the same time ([the contributor rules](contributor-rules.md)). A new bug found during a fix is fixed in that group if it is small and inside the group's files. Otherwise it is added to the follow-ups in [docs/todo.md](../todo.md).

## Gates

Run these from the worktree root:

```sh
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py
uv run --locked pytest -q -W error tests/test_m2_collect.py
python3 tools/skill_scan.py --format text
git diff origin/main --check
```

## Coder rules

- Read `docs/dev/contributor-rules.md`, `CLAUDE.md` and the group's findings in the bug-hunt report. Each finding's Trigger is the test input, and its Fix line is the intended approach.
- Work only in the group's worktree and on the files the group owns. Never change `main`, switch branches or touch another worktree.
- For each finding:
  1. Write the regression test, run it and record the failure.
  2. Fix the root cause with the smallest complete change.
  3. Rerun the tests.
  4. Commit (`<area>: fix <ID> <short>`) and push.
- Keep escaping, untrusted and injection markers, atomic writes and cross-platform paths intact. CLI and MCP behavior must stay the same as each other.
- When everything is fixed:
  - Run the gates.
  - Add `docs/evidence/bughunt-<name>.md` with the environment, each finding's failing and passing result, the gate results, the skips and what was not tested.
  - Add its row at the end of the index in `docs/evidence/README.md`.
  - Add one CHANGELOG "Unreleased" bullet per finding.
  - Update any handbook page that describes the changed behavior.
- Leave `docs/todo.md` and this page to the orchestrating session.
- Finish with a report: the branch and commit, each finding's test and result, the gate counts, new bugs found, and anything left undone.

## Reviewer rules

- Stay read-only: don't edit, commit or push. Scratch files go outside the repository.
- In the group's worktree:
  - For each finding, rerun the report's Trigger against the branch and confirm the Expected result.
  - Confirm the new tests fail on `origin/main`. For example, run `git worktree add --detach <tmp> origin/main`, copy the new test file there and run it, then remove that worktree.
  - Read `git diff origin/main` for logic errors, behavior regressions, CLI and MCP parity, escaping and untrusted markers, portability, and docs that now describe the behavior wrongly.
  - Run the gates.
- Reply `APPROVE`, or list blockers as `file:line`, problem and expected fix. List any new bugs separately as non-blocking.

## Resuming after an interruption

1. Run `git fetch --prune`, then `gh pr list --state all --search bughunt` and `git branch -r | grep -E 'bughunt|bugfix'`.
2. A group whose PR has merged is done. Update its row here in the next group's PR.
3. A group with an open PR: check `gh pr checks <n>`. Fix any failure on the branch, or merge if every check passes.
4. A group with a pushed branch but no PR: read the commits, finish the remaining findings using the coder rules, then run the review.
5. A group with no branch: start at step 1 of the loop.
6. When every group has merged, run the full gate list in [the contributor rules](contributor-rules.md) on `main`, along with `uv build --out-dir dist`, `python3 tools/check_artifacts.py dist` and `uv run --locked python tools/determinism_manifest.py --out determinism.json`. Tick the bug-hunt items in [docs/todo.md](../todo.md), then remove the worktrees.
