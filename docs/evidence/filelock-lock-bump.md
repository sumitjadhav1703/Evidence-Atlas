# filelock lock bump for Dependabot alerts

Branch `chore/filelock-4.3.1`, from `main` at `ad5e6b1`, 2026-12-09.

## Why

GitHub listed 30 open Dependabot alerts, all for `filelock` 4.2.10 in `uv.lock`. Each one is fixed in 4.3.0 or later.

`filelock` is not a dependency of Evidence Atlas. The lock has it only for the `audit` dependency group: `pip-audit` needs `cachecontrol`, and its file cache needs `filelock`. It is not in `pyproject.toml` dependencies or `requirements-release.txt`, so the published wheel never installs it. Dependabot reads `uv.lock` and reports the alerts as runtime.

Removing it would mean dropping `pip-audit`, which runs the audit gate in `docs/dev/contributor-rules.md`. So the lock is upgraded instead.

## Change

`uv lock --upgrade-package filelock` moved `filelock` from 4.2.10 to 4.3.1. The newest release on PyPI was 4.4.1, but the project's `exclude-newer = "14 days"` cooldown leaves it out. No other package changed.

## Checks

| Check | Result |
| --- | --- |
| `uv lock --check` | PASS |
| `python3 tools/check_release_lock.py` | PASS, 36 pins, unchanged |
| `uv sync --locked --all-groups`, then `filelock.__version__` | 4.3.1 |
| `uv run --locked --only-group audit pip-audit --version` | pip-audit 2.10.1 |
| `uv run --locked pytest -q -W error` | 2049 passed, 28 skipped |

## Not checked

- That GitHub closes the alerts. Dependabot rescans after the merge.
