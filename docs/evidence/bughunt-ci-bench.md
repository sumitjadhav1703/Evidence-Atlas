# Bug hunt 2026-12, group G1: CI and benchmarks

Findings C3, C4, C7 and C8 from [the bug hunt report](../audit/bug-hunt-2026-12.md). Branch `fix/bughunt-ci-bench` from `main` at `e02b733`.

Environment: CPython 3.13.14, macOS 27.2.1 arm64 (Apple silicon), uv 0.12.5. Every command ran from the worktree root. Nothing used the network.

## Findings

Each regression test was written first and run on unmodified code.

| Finding | Test | Failure before the change | Status |
| --- | --- | --- | --- |
| C3 Windows steps ignore a failing command that is not last | `tests/test_m7_workflows.py::test_ci_steps_default_to_bash_so_any_failing_command_fails_the_step` | `KeyError: 'defaults'` | Fixed |
| C4 CI test lanes run without `-W error` | `tests/test_m7_workflows.py::test_every_ci_pytest_run_turns_warnings_into_errors` | `AssertionError: uv run --no-sync pytest -q` | Fixed |
| C7 `render_gif.py` overwrites the GIF in place | `tests/test_m4_bench_demo.py::test_renderer_keeps_the_old_gif_when_the_save_fails` | `AssertionError: assert b'GIF89a-partial' == b'GIF89a\x00\...0\x00\x00\x00'` | Fixed |
| C8 install report says direct dependencies are pinned exactly | `tests/test_m4_bench_install.py::test_the_report_describes_the_dependency_pins_as_they_are` | `AssertionError: assert 'exactly' not in 'hash-verifi...nstall time)'` | Fixed |

## Changes

- **C3:** `.github/workflows/ci.yml` sets workflow-level `defaults: run: shell: bash`. GitHub runs this as `bash --noprofile --norc -eo pipefail`, so any failing command fails its step on every OS. The test also asserts that no job or step overrides the shell with anything other than bash. The only multi-line steps that used the `pwsh` default are in the `test` job. They contain no PowerShell syntax: the two `python -c` strings are double-quoted and contain no `$`, backtick or backslash, so bash passes them unchanged. Steps that already had `shell: bash` keep it.
- **C4:** the matrix pytest line is now `uv run --no-sync pytest -q -W error`. The whole suite in one run with `-W error`, as CI runs it, passed locally: 1692 passed, 19 skipped.
- **C7:** `render_gif` saves through `tempfile.mkstemp` in the target directory with `format="GIF"`, sets a normal file mode and calls `os.replace`. On any failure it removes the temporary file and re-raises. This is the same pattern as `write_atomic` in `bench/render.py`, written inline because the script runs standalone under `uv run --script`. The import allowlist in `test_renderer_declares_its_pillow_pin_inline` now includes `os` and `tempfile`. The regression test uses a stub `PIL` whose `save` writes partial bytes and raises `ENOSPC`, so it runs without Pillow. With Pillow 13.0.0 from the local uv cache (`uv run --offline --script`), the old and new renderers produced byte-identical GIFs from the committed transcript.
- **C8:** the `UNTESTED` entry in `bench/install.py` now says the wheel declares direct dependencies as version ranges, with versions and hashes resolved at install time, and that the locked, hash-pinned set is `requirements-release.txt`. `bench/results/install.json` was edited by hand to the same string, because re-running `bench/install.py` needs network access and would change the timings. The `bench/README.md` block was regenerated with `uv run --locked python bench/render.py`, which changed only that line. The test checks that the module, the result file and the README carry the same string.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | Pass |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 159 files already formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1689 passed, 19 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed, 0 skipped |
| `python3 tools/skill_scan.py --format text` | findings: 0, PASS |
| `git diff origin/main --check` | Clean |

The 19 offline skips are the usual macOS ones: no `pwsh`, no agent-host tests, Windows-only junction cases, and the Pillow-dependent `test_renderer_writes_one_frame_per_step`.

## Not tested

- The workflow changes cannot run locally. They are checked only by parsing `ci.yml` with PyYAML in `tests/test_m7_workflows.py`. Whether the `test` job passes under bash on `windows-latest`, and with `-W error` on Windows, Linux, Intel macOS and Python 3.11 and 3.12, is known only after the CI run on this branch.
- The C7 failure path was tested with a stub, not with a real Pillow save that runs out of disk space.
- The committed `docs/assets/demo.gif` differs from what Pillow 13.0.0 renders here, with both the old and the new script. This predates the branch and was left unchanged.

## Independent review

The read-only review approved the branch with no blockers. Its own gate run on the same commit: `ruff format --check` 160 files already formatted; `pytest -q -W error --ignore=tests/test_m2_collect.py` 1690 passed, 19 skipped; `tests/test_m2_collect.py` 5 passed. The counts above came from the coder's earlier run. All four new tests fail on `origin/main`. GitHub CI on PR #33 passed all 48 checks, including bash on the Windows lanes and `-W error` on every lane.
