# Evidence Atlas

Evidence Atlas is an evidence layer for AI agents. The project aims to capture source text with stable citation anchors and verify quotes in agent-written reports against that evidence.

The M0 development package provides the `eatlas` command and Python module entry point.

## Run from a checkout

With Python 3.11–3.13 and `uv` installed, run these commands from the repository directory in macOS Terminal, Windows PowerShell, or Linux.

```text
uv run --locked eatlas --version
uv run --locked python -m evidence_atlas --help
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The hosted workflow is configured for Windows, Linux, and Apple Silicon and Intel macOS. Hosted runs and agent integrations are untested at M0.
