# Evidence Atlas

AI research agents invent quotes and citations. Evidence Atlas captures each source into anchored blocks and checks every double-quoted phrase in a report against the block it cites, so `eatlas check` fails with exit code 4 when the words are not in the source.

```text
$ cat report.md
"The median leaf width was 99 mm in week four." [S1#B4]
$ eatlas check report.md --run RUN
1:1 quote_mismatch [S1#B4]
[exit 4]
```

The source says 32 mm, so the made-up quote is rejected. This is recorded CLI output (see [the transcript](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/assets/demo-transcript.txt)). A bare anchor without a quote is checked only for existence, so paraphrases still need a human or agent to read the cited block.

## Install

Install the CLI with [uv](https://docs.astral.sh/uv/), then let it add the skills to your local agents:

```text
uv tool install evidence-atlas
eatlas setup --yes
```

If your shell cannot find `eatlas`, run `uv tool update-shell` and open a new terminal.

In Claude Code, add the plugin from this repository:

```text
/plugin marketplace add sumitjadhav1703/Frontier-Atlas-Skill
/plugin install evidence-atlas@evidence-atlas
```

The plugin's skills run the `eatlas` CLI, so install it with the first two commands as well. Run `eatlas doctor --json` to check the installation, and `eatlas setup --uninstall` followed by `uv tool uninstall evidence-atlas` to remove it.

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

First inspect the source block.

```text
uv run --locked eatlas show artifacts/demo-run --source S1 --block B4 --json
```

Save this deliberate mismatch to `artifacts/demo-run/report.md`.

```markdown
"The median leaf width was 99 mm in week four." [S1#B4]
```

Run `uv run --locked eatlas check artifacts/demo-run/report.md --run artifacts/demo-run`. It reports `quote_mismatch` and exits 4. Replace the report text with the captured quote.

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

## Release checks and benchmarks

These checks run in CI and locally. Each one fails with a readable message.

```text
python tools/check_release_lock.py
uv run --locked --only-group audit pip-audit -r requirements-release.txt --require-hashes --no-deps --disable-pip --cache-dir <fresh directory> --format json -o audit.json
python tools/audit_report.py --report audit.json --requirements requirements-release.txt --tool-version "pip-audit 2.10.1" --source "PyPI JSON API"
python tools/skill_scan.py --format text
python tools/determinism_manifest.py --out determinism.json
```

`check_release_lock.py` compares `requirements-release.txt` with the locked export. `audit_report.py` fails on any advisory without a dated exception in `tools/audit-exceptions.json`, and on an audit that could not run or that does not cover every pin at its version. `skill_scan.py` checks the skill and plugin files for hidden characters, download-and-execute patterns, unpinned runners and launcher network use. CI compares the determinism manifest from all 12 test lanes. Measured benchmark results and their method are in [bench/README.md](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/bench/README.md).

## Development

### Run from a checkout

With Python 3.11–3.13 and `uv` installed, run these commands from the repository directory in macOS Terminal, Windows PowerShell, or Linux.

```text
uv run --locked eatlas --version
uv run --locked python -m evidence_atlas --help
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

### Install a locally built wheel

Build with `uv build`, then run these commands from the directory containing `dist/`. `--constraints` installs the exact dependency versions in `requirements-release.txt`.

macOS or Linux:

```text
uv tool install --constraints requirements-release.txt ./dist/evidence_atlas-0.1.0-py3-none-any.whl
"$(uv tool dir --bin)/eatlas" setup --dry-run
"$(uv tool dir --bin)/eatlas" setup --yes
"$(uv tool dir --bin)/eatlas" doctor --json
```

Windows PowerShell:

```text
uv tool install --constraints requirements-release.txt .\dist\evidence_atlas-0.1.0-py3-none-any.whl
& "$(uv tool dir --bin)\eatlas.exe" setup --dry-run
& "$(uv tool dir --bin)\eatlas.exe" setup --yes
& "$(uv tool dir --bin)\eatlas.exe" doctor --json
```

The commands call `eatlas` by its full path, so they work before uv's tool directory is on `PATH`. Doctor reports `CLI_PATH` as `info` until it is. Setup installs both skills for detected local agents and verifies an offline capture and citation. The skill launchers (`scripts/run.sh` and `scripts/run.ps1`) find the CLI on `PATH`, in `uv tool dir --bin`, or in `~/.local/bin`, and print the install command when it is missing.

`--constraints` pins versions, but `uv tool install` does not check the hashes in that file. For a hash-verified install, use a virtual environment:

```text
uv venv eatlas-env
uv pip install --python eatlas-env --only-binary :all: --require-hashes -r requirements-release.txt
uv pip install --python eatlas-env --no-index --no-deps ./dist/evidence_atlas-0.1.0-py3-none-any.whl
```

A generated `capture` run goes into the managed runs directory. Supply `--out` when you want another location. Doctor repairs owned profile data and managed runs. Use `eatlas pack RUN` to rebuild derived files for a pack you created outside that directory. Releases follow [docs/dev/RELEASE.md](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/dev/RELEASE.md).

## Verified support

| Surface | Platform and version | Verification |
| --- | --- | --- |
| Installed CLI wheel | Windows and Linux x64, Apple Silicon and Intel macOS. Python 3.11–3.13. | The 12-job hosted matrix passed the installed-package tests, a scan of the skill bundle in the installed wheel, and a byte comparison of fixed-clock packs across all 12 lanes. Commit `1dd8dca`, [CI run 46153352122](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/actions/runs/46153352122). |
| `uv tool install` of the wheel, off PATH | Ubuntu, Windows Server 2025, macOS arm64 and Intel, uv 0.12.5, Python 3.12 | `tools/install_smoke.py` in CI: install, setup preview and install, doctor, skill launcher (`run.sh` or `run.ps1`), repair of an edited skill, reinstall and uninstall. [CI run 46169209058](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/actions/runs/46169209058). |
| Claude Code plugin | Apple Silicon macOS, Claude Code 2.1.317 | Disposable-profile marketplace install and discovery of both skills. |
| Codex plugin | Apple Silicon macOS, Codex CLI 0.166.0 | Disposable-profile marketplace install and a model-free App Server `plugin/read` enumeration of both skills. Standalone `skills/list` did not list the plugin skills. |
| Skills CLI | Apple Silicon macOS, Skills CLI 1.8.1 | Offline listing in a disposable profile. |
| Kiro Power and authenticated host sessions | Pending | A Kiro Power import and authenticated research sessions are unverified. `plugin.json` validates against the Agent Plugins 1.0.0 schema. |

See [M3 evidence](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/evidence/M3.md) for exact commands and coverage.

## Project guide

Open this checkout directly in Kiro or another editor. [HANDOFF.md](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/dev/HANDOFF.md) maps the code and current milestone. Use the [agent instructions](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/AGENTS.md), [contribution guide](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/CONTRIBUTING.md), and [verification gates](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/verification.md) when making changes. The [v0.1 contract](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/dev/CODEX_PLAN.md) and [roadmap](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/blob/main/docs/roadmap.md) describe the release order.
