# Contributing to Evidence Atlas

Thanks for helping. Open an issue before a substantive change so the expected behavior is agreed first. Report security problems privately as described in [SECURITY.md](SECURITY.md), not in an issue.

## Reporting a bug

Include the `eatlas --version` output, your OS and Python version, the exact command, the expected and observed behavior, and the JSON error if there is one. For bugs in captured content, attach a minimal synthetic or licensed HTML or text fixture. Never attach real private pages, tokens or account data.

## Setting up

```sh
git clone https://github.com/sumitjadhav1703/Evidence-Atlas.git
cd Evidence-Atlas
uv sync --locked
uv run --locked eatlas --version
```

## Making a change

1. Update `main` with `git pull --ff-only` and create a short-lived branch.
2. Write a failing test first for any change in observable behavior, and note the failure in the pull request.
3. Make the change, keeping paths and line endings portable across Windows, macOS and Linux.
4. Run the checks below. Add a `docs/evidence/` note for changes to security, packaging or measured behavior.
5. Open a pull request into `main` that states the problem, the change, the exact checks you ran with their results, and anything you could not test.

## Checks

```sh
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q -W error
python3 tools/check_release_lock.py
python3 tools/skill_scan.py --format text
uv run --locked python tools/determinism_manifest.py --out determinism.json
uv build --out-dir dist && python3 tools/check_artifacts.py dist
claude plugin validate .
```

Dependency audit, with a fresh cache:

```sh
uv run --locked --only-group audit pip-audit -r requirements-release.txt --require-hashes --no-deps --disable-pip --cache-dir "$(mktemp -d)" --format json -o audit.json
python3 tools/audit_report.py --report audit.json --requirements requirements-release.txt --tool-version "pip-audit 2.10.1" --source "PyPI JSON API"
```

If you change a runtime dependency, re-export `requirements-release.txt` with `uv export --locked --no-dev --no-emit-project --no-header --output-file requirements-release.txt`. Dependabot updates `uv.lock` but not this file. [docs/verification.md](docs/verification.md) lists the scenarios each kind of change must cover.

## Pull request checklist

- [ ] A test failed before the change and passes after it.
- [ ] All checks above pass locally, and CI is green on all 12 OS and Python lanes.
- [ ] No provider calls, telemetry, credentials or real private data in code, tests or fixtures.
- [ ] Nothing downloads and runs software automatically.
- [ ] Docs and `CHANGELOG.md` describe user-visible changes.
- [ ] Docs under `docs/` (see [docs/README.md](docs/README.md)) describe any changed behavior, contract or architecture.

Maintainers merge after review and passing checks. Only the owner publishes releases.
