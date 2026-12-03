# Evidence Atlas contributor rules

Evidence Atlas is a Python CLI (`eatlas`) and two agent skills. It captures sources into anchored evidence packs and checks every quoted phrase in a report against the block it cites. The repository is [sumitjadhav1703/Evidence-Atlas](https://github.com/sumitjadhav1703/Evidence-Atlas). The owner publishes releases; agents never upload packages, push tags or create releases.

## Workflow

Start a session with `git status --short --branch` and `git log -5 --oneline`. Work on a short-lived branch from updated `main` and land it through a reviewed pull request. Follow [CONTRIBUTING.md](../../CONTRIBUTING.md) and the [verification gates](../verification.md).

Assign disjoint ownership to at most three active subagents. The verifier writes a failing regression before production changes to observable behavior. The reviewer stays read-only. A change needs targeted and cumulative results plus independent approval. Record commands, environment, results, and untested cases under `docs/evidence/`. Green cross-platform CI is a release gate. Stop and report any task blocked for 30 minutes. Keep reviews focused on acceptance and blocking findings.

## Commands

Run these from the repository root with Python 3.11–3.14 and `uv`:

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

Audit the runtime pins with a fresh cache:

```sh
uv run --locked --only-group audit pip-audit -r requirements-release.txt --require-hashes --no-deps --disable-pip --cache-dir "$(mktemp -d)" --format json -o audit.json
python3 tools/audit_report.py --report audit.json --requirements requirements-release.txt --tool-version "pip-audit 2.10.1" --source "PyPI JSON API"
```

When a runtime dependency changes, re-export the hash-pinned file with `uv export --locked --no-dev --no-emit-project --no-header --output-file requirements-release.txt`.

## Rules

Use synthetic or licensed fixtures. Keep provider calls, telemetry and credentials out of the tool and its test suite. Verify defaults, async bounds, connect-time destination policy, inert export and atomic writes. Never auto-download and execute software. Keep Windows, macOS and Linux paths and line endings portable.

Keep the CLI, skills, setup and release files in this repository. The canonical skills live in `skills/` and are bundled into the wheel byte for byte.

This file is not named `AGENTS.md` on purpose. The repository root is also the agent plugin, and some agent hosts load a plugin's `AGENTS.md` into every user session ([ADR 0004](../adr/0004-zero-active-plugin-hooks.md)). `CLAUDE.md` imports this file, and other agents should be pointed at it.
