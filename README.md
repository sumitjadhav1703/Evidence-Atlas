# Evidence Atlas

Evidence Atlas captures source text with stable citation anchors and checks quotes in agent-written reports against that evidence.

The `eatlas` CLI captures local HTML, plain text, and approved public URLs into source-linked evidence packs.

## Try an offline evidence pack

Run these commands from the repository with Python 3.11–3.13 and `uv`. Use a fresh path for each capture.

```text
uv run --locked eatlas capture tests/fixtures/m1/article.html --format html --out artifacts/demo-run
uv run --locked eatlas read artifacts/demo-run --source S1 --json
uv run --locked eatlas export artifacts/demo-run --to md --json
uv run --locked eatlas export artifacts/demo-run --to docx --json
```

Open `artifacts/demo-run/INDEX.md` for the reading order and caveats. Each source document provides anchors such as `[S1#B2]` that identify blocks in `evidence.json`. The pack includes a manifest, a report template, and a combined Markdown export. Captured text is untrusted evidence. The default capture keeps the evidence and hashes without retaining the original bytes.

## Verify a report

Save this line to `artifacts/demo-run/report.md` after running the offline example.

```markdown
"The median leaf width was 32 mm in week four." [S1#B4]
```

```text
uv run --locked eatlas check artifacts/demo-run/report.md --run artifacts/demo-run
uv run --locked eatlas cite artifacts/demo-run "The median leaf width was 32 mm in week four."
```

`check` resolves bare anchors and matches adjacent double-quoted phrases against the cited block. It returns exit code 4 when verification fails. Use `--fuzzy 0.92` for separate approximate suggestions. Bare-anchor resolution checks that a block exists. Establishing whether that block supports a paraphrase requires reading the evidence.

## Collect approved URLs

Supply a seed file containing `url` and `why` for each approved page, or repeat `--url` for individual URLs.

```text
uv run --locked eatlas collect --seeds seeds.json --topic "wetland bird surveys" --depth standard --out artifacts/survey-run
uv run --locked eatlas collect --resume artifacts/survey-run
```

The default scope follows relevant links within the registrable domains in the seeds. Use `--scope seeds-only` to collect only seed pages and their guarded redirects. Collection enforces HTTPS by default, checks robots policy, and records link decisions in `links.json`. When a run is interrupted, use its original `--out` path with `--resume`.

## Install the skills from a local wheel

Build the wheel from this checkout or use a wheel supplied by the project owner. With `uv` available, run these commands from the directory containing `dist/`.

```text
uv tool install ./dist/evidence_atlas-0.1.0-py3-none-any.whl
eatlas setup --dry-run
eatlas setup --yes
eatlas doctor --json
```

Open a new terminal if `uv` asks you to update `PATH`. Setup installs both skills for detected local agents and verifies an offline capture and citation. A generated `capture` run goes into the managed runs directory. Supply `--out` when you want another location. Doctor repairs owned profile data and managed runs. Use `eatlas pack RUN` to rebuild derived files for a pack you created outside that directory.

On macOS or Linux, the installed shell fallback can run as `sh ~/.agents/skills/evidence-atlas/scripts/run.sh --help`. Use `eatlas setup --uninstall` to remove files created by setup that still match their tracked bytes.

## Run from a checkout

With Python 3.11–3.13 and `uv` installed, run these commands from the repository directory in macOS Terminal, Windows PowerShell, or Linux.

```text
uv run --locked eatlas --version
uv run --locked python -m evidence_atlas --help
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Local verification used Apple Silicon macOS. Claude Code and Codex both discovered the plugin skills in disposable profiles. The M3 hosted matrix passed 12 jobs across Windows, Linux, Apple Silicon, and Intel macOS on Python 3.11–3.13. PowerShell launcher execution and authenticated research sessions remain unverified. [M3 CI results](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/actions/runs/46114562858)

## Project guide

Open this checkout directly in Kiro or another editor. [HANDOFF.md](HANDOFF.md) maps the code, lists the remaining milestones, and gives exact verification commands. The [implementation plan](CODEX_PLAN.md), [agent instructions](AGENTS.md), and [milestone evidence](docs/evidence/) travel with the repository.
