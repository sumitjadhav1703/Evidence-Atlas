# Evidence Atlas

AI research agents invent quotes and citations. Evidence Atlas captures each source into anchored blocks and checks every double-quoted phrase in a report against the block it cites, so `eatlas check` fails with exit code 4 when the words are not in the source.

[![CI](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE)

```text
$ cat report.md
"The median leaf width was 99 mm in week four." [S1#B4]
$ eatlas check report.md --run RUN
1:1 quote_mismatch [S1#B4]
[exit 4]
```

The source says 32 mm, so the made-up quote is rejected. This is recorded CLI output (see [the transcript](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/assets/demo-transcript.txt)). A bare anchor without a quote is checked only for existence, so a paraphrase still needs a person or an agent to read the cited block.

Evidence Atlas is a command-line tool, `eatlas`, plus two agent skills that call it. It runs locally, makes no model or provider calls, and sends no telemetry.

## Install

Install the CLI with [uv](https://docs.astral.sh/uv/), then add the skills to your local agents:

```text
uv tool install evidence-atlas
eatlas setup --yes
```

If your shell cannot find `eatlas`, run `uv tool update-shell` and open a new terminal. Run `eatlas setup --dry-run` first to see every file setup would write, and `eatlas doctor --json` afterwards to check the installation.

In Claude Code you can add the skills as a plugin instead:

```text
/plugin marketplace add sumitjadhav1703/Evidence-Atlas
/plugin install evidence-atlas@evidence-atlas
```

In Codex the equivalent is `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas` followed by `codex plugin add evidence-atlas@evidence-atlas`. The plugin skills run the `eatlas` CLI, so install the CLI as well.

## Supported agents

`eatlas setup` installs both skills for every agent below that it finds in your home folder, and always for Claude Code and Codex. "Tested" means the check in the last column was run and recorded in [docs/evidence/production.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/evidence/production.md). "Documented, untested" means setup put the files where the agent's documentation says it reads skills, but the agent itself was not run.

| Agent | Skill folder used by setup | Plugin | Status | Check |
| --- | --- | --- | --- | --- |
| Claude Code | `~/.claude/skills` | Yes | Tested | Claude Code 2.1.332: plugin validation, install from GitHub, listing and removal in a disposable profile. No model session was run. |
| Codex | `~/.agents/skills` | Yes | Tested | Codex CLI 0.172.0: plugin install from GitHub with both skills in the plugin cache, then removal, in a disposable profile. No model session was run. |
| Cursor | `~/.cursor/skills` | No | Documented, untested | Setup placed both skills in this folder. Cursor was not run. |
| Gemini CLI | `~/.gemini/skills` | No | Documented, untested | Setup placed both skills in this folder. Gemini CLI was not run. |
| Copilot CLI | `~/.copilot/skills` | No | Documented, untested | Setup placed both skills in this folder. Copilot CLI was not run. |
| OpenCode | `~/.config/opencode/skills` | No | Documented, untested | Setup placed both skills in this folder. OpenCode was not run. |

[docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md) explains how to call and remove the skills in each agent, with links to each agent's documentation.

## Quick start

These commands use only the installed CLI. Save this line as `notes.txt`:

```text
The field team counted 12 herons at dawn on the north marsh.
```

Capture it into an evidence pack and look at the anchored block:

```text
eatlas capture notes.txt --format text --out demo-run
eatlas show demo-run --source S1 --block B1
```

Save a report with a wrong number as `report.md`:

```markdown
The team "counted 15 herons at dawn" [S1#B1].
```

`eatlas check report.md --run demo-run` prints `1:10 quote_mismatch [S1#B1]` and exits 4. Change 15 to 12 and run it again. It prints `1:10 verified [S1#B1]` and exits 0. To find the anchor for a phrase, run `eatlas cite demo-run "counted 12 herons"`. To share the pack, run `eatlas export demo-run --to docx` or `--to md`.

## How it works

`eatlas capture` reads HTML, plain text or standard input and writes an evidence pack. Each source becomes `sources/S<n>.md`, split into blocks with anchors such as `[S1#B2]`. The pack also holds `evidence.json`, a manifest with hashes, `INDEX.md` with the reading order and caveats, and a report template. The same input and parser version always give the same anchors. Captured text is marked as untrusted evidence, and the default capture keeps the text and hashes without the original bytes.

`eatlas check` reads a Markdown report. It confirms every anchor exists and that each double-quoted phrase next to an anchor appears in the cited block. Any failure exits with code 4. `--fuzzy 0.92` adds separate approximate suggestions without changing the result.

`eatlas collect` fetches approved public pages for a topic:

```text
eatlas collect --seeds seeds.json --topic "wetland bird surveys" --depth standard --out survey-run
eatlas collect --resume survey-run
```

The seed file lists a `url` and a `why` for each page, or you can repeat `--url`. By default collection follows relevant links within the seeds' registrable domains. `--scope seeds-only` keeps it to the seed pages. Collection uses HTTPS by default, checks robots.txt, caps response sizes, paces and limits requests to each origin, and records every link decision in `links.json`. Resume an interrupted run with its original `--out` path.

The `evidence-atlas` skill tells an agent how to capture, cite and check. The `eatlas-research` skill runs a bounded research collection and runs only when you ask for it.

## Uninstall

Preview what would be removed. This changes nothing:

```text
eatlas uninstall
```

Then remove it:

```text
eatlas uninstall --yes
```

This removes the skill files setup wrote, as long as you have not edited them, plus Evidence Atlas's own settings and cache. Every file it keeps is listed with the reason, for example "modified since setup" or "saved evidence; use --purge". Empty agent folders such as `~/.claude/skills` stay. If a skill or settings file it would remove has been replaced by a link, it stops with `UNSAFE_PATH` before deleting anything. `eatlas uninstall --purge --yes` also deletes saved evidence packs, backups of files you edited and quarantined data, and lists each one before deleting. Without `--yes`, `--purge` lists what it would delete and stops with exit code 2.

Plugins are removed by the agent. In Claude Code, run `/plugin uninstall evidence-atlas@evidence-atlas`. In Codex, run `codex plugin remove evidence-atlas@evidence-atlas`. Finally remove the CLI:

```text
uv tool uninstall evidence-atlas
```

## Security

- Collection validates every destination, redirect and robots.txt request at connect time and refuses private, loopback, link-local, CGNAT, multicast and cloud metadata addresses.
- Captured text is treated as untrusted. Anchor look-alikes are escaped, injection-style phrases are flagged, and exports are inert.
- The skills and plugin files are checked by a static scanner for hidden characters, download-and-execute patterns and unpinned runners. The skill launchers never download software.
- Runtime dependencies are pinned with hashes in `requirements-release.txt` and audited with `pip-audit` in CI.

Report vulnerabilities privately as described in [SECURITY.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/SECURITY.md).

## Evidence and benchmarks

The numbers on this page and in the benchmark report come from committed result files and dated logs:

- [bench/README.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/bench/README.md) has the method and results. On 44 synthetic pages, block recall was 1.000 against 0.795 for a Trafilatura baseline. In 100 seeded reports, all 100 injected citation errors were caught with 0 false alarms. These are synthetic pages measured on one macOS arm64 machine.
- [docs/evidence/](https://github.com/sumitjadhav1703/Evidence-Atlas/tree/main/docs/evidence) records the commands, environment and results behind each milestone, including the agent checks above.
- The installed wheel passed the hosted CI matrix on Windows, Linux, Apple Silicon and Intel macOS with Python 3.11 to 3.13, including a byte comparison of fixed-clock packs across all 12 test lanes ([CI run 46153352122](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46153352122)). The `uv tool install` smoke test passed on all four operating systems ([CI run 46169209058](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46169209058)).

## Development

### Run from a checkout

With Python 3.11–3.13 and `uv`, run these from the repository directory:

```text
uv run --locked eatlas --version
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The full list of release checks is in [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md).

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

These commands call `eatlas` by its full path, so they work before uv's tool directory is on `PATH`. `--constraints` pins versions, but `uv tool install` does not check the hashes in that file. For a hash-verified install, use a virtual environment:

```text
uv venv eatlas-env
uv pip install --python eatlas-env --only-binary :all: --require-hashes -r requirements-release.txt
uv pip install --python eatlas-env --no-index --no-deps ./dist/evidence_atlas-0.1.0-py3-none-any.whl
```

Releases follow [docs/dev/RELEASE.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/dev/RELEASE.md).

## Contributing

Read [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md) for the workflow and checks, [AGENTS.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/AGENTS.md) for coding-agent rules, and the [roadmap](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/roadmap.md) for what comes after v0.1.

## License

MIT. See [LICENSE](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE).
