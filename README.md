# Evidence Atlas

Evidence Atlas is an evidence layer for AI agents. The project aims to capture source text with stable citation anchors and verify quotes in agent-written reports against that evidence.

The `eatlas` CLI captures local HTML and plain text into a source-linked evidence pack.

## Try an offline evidence pack

Run these commands from the repository with Python 3.11–3.13 and `uv`. Use a fresh path for each capture.

```text
uv run --locked eatlas capture tests/fixtures/m1/article.html --format html --out artifacts/demo-run
uv run --locked eatlas read artifacts/demo-run --source S1 --json
uv run --locked eatlas export artifacts/demo-run --to md --json
uv run --locked eatlas export artifacts/demo-run --to docx --json
```

Open `artifacts/demo-run/INDEX.md` for the reading order and caveats. Each source document provides anchors such as `[S1#B2]` that identify blocks in `evidence.json`. The pack includes a manifest, a report template, and a combined Markdown export. Captured text is untrusted evidence. The default capture keeps the evidence and hashes without retaining the original bytes.

## Run from a checkout

With Python 3.11–3.13 and `uv` installed, run these commands from the repository directory in macOS Terminal, Windows PowerShell, or Linux.

```text
uv run --locked eatlas --version
uv run --locked python -m evidence_atlas --help
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The hosted workflow is configured for Windows, Linux, and Apple Silicon and Intel macOS. Hosted runs and agent integrations are untested.
