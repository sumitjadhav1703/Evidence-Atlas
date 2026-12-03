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

If your shell cannot find `eatlas`, run `uv tool update-shell` and open a new terminal. Run `eatlas setup --dry-run` first to see every file setup would write (add `--yes` to preview replacing skill files you edited), and `eatlas doctor --json` afterwards to check the installation.

Agents with their own plugin system can install Evidence Atlas as a plugin instead. In Claude Code:

```text
/plugin marketplace add sumitjadhav1703/Evidence-Atlas
/plugin install evidence-atlas@evidence-atlas
```

The table below gives the command for every agent. Each plugin wraps the same two skills, and the skills run the `eatlas` CLI, so install the CLI as well. No plugin downloads the CLI. If it is missing, the skill prints `uv tool install evidence-atlas==0.1.0`.

## Supported agents

"Skill install" is `eatlas setup --yes`, which writes both skills to the folder shown. Setup fills the agent folders it finds in your home folder, and always `~/.claude/skills` and `~/.agents/skills`. "Plugin install" uses the agent's own plugin system. Use one or the other for each agent, or the agent lists each skill twice.

"Tested" means the install was run in a disposable profile and the agent listed both skills. The commands and results are in [docs/evidence/agent-plugins.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/evidence/agent-plugins.md). No model session was run in any agent. "Documented, untested" means the files are where the agent's documentation says it reads them, but the agent was not run.

| Harness | Skill install | Plugin install | Status |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills` | `/plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `/plugin install evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Codex | `~/.agents/skills` | `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin add evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Cursor | `~/.cursor/skills` | In Customize, import `https://github.com/sumitjadhav1703/Evidence-Atlas` with From GitHub Repository, then install `evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Antigravity CLI (formerly Gemini CLI) | `~/.gemini/skills` and `~/.agents/skills` | From a clone, `agy plugin install ./Evidence-Atlas/plugins/evidence-atlas`, or `agy plugin import claude` after the Claude Code plugin | Skills: Documented, untested. Plugin: Tested. |
| GitHub Copilot CLI | `~/.copilot/skills` | `copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `copilot plugin install evidence-atlas@evidence-atlas` | Skills: Tested. Plugin: Tested. |
| OpenCode | `~/.config/opencode/skills` | Not supported: OpenCode plugins are JavaScript or TypeScript code packages, and its docs describe no way to ship skills in one. | Skills: Documented, untested. Plugin: Not supported. |
| Kiro | `~/.kiro/skills` | In the Powers panel, import the power from `https://github.com/sumitjadhav1703/Evidence-Atlas/tree/main/plugins/evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Windsurf (Devin Desktop) | `~/.agents/skills` | `devin plugins install sumitjadhav1703/Evidence-Atlas#plugins/evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Goose | `~/.agents/skills` | Not supported: `goose plugin install` reads a plugin only at the repository root, and this repository keeps it in `plugins/evidence-atlas`. | Skills: Tested. Plugin: Not supported. |
| Amp | `~/.agents/skills` | Not supported: Amp plugins are TypeScript modules, and its one-command install takes a single file that cannot carry the skill folders. | Skills: Documented, untested. Plugin: Not supported. |
| Cline | `~/.cline/skills` | Not supported: Cline plugins are TypeScript modules that add tools and hooks to its CLI and SDK, not skills. | Skills: Documented, untested. Plugin: Not supported. |
| Roo Code | Not supported: the Roo Code extension was shut down, according to its documentation site. | Not supported: the Roo Code extension was shut down, according to its documentation site. | Skills: Not supported. Plugin: Not supported. |
| Factory Droid | `~/.agents/skills` | `droid plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `droid plugin install evidence-atlas@Evidence-Atlas --scope user` | Skills: Documented, untested. Plugin: Tested. |

[docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md) gives the install, update and remove steps for each agent, with links to each agent's documentation.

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

The seed file lists a `url` and a `why` for each page, or you can repeat `--url`. By default collection follows relevant links within the seeds' registrable domains. `--scope seeds-only` keeps it to the seed pages. Collection uses HTTPS by default, checks robots.txt, caps response sizes, paces and limits requests to each origin, and records every link decision in `links.json`. A page whose capture fails unexpectedly is recorded as `network_error` with a `capture_exception` diagnostic, and the other pages continue. Resume an interrupted run with its original `--out` path. Resume reuses every saved page, fetches again only pages whose saved record is missing or damaged, and recovers from a damaged checkpoint using its backup. If a crash left a staging directory with no checkpoint and no saved pages, a new `collect` with the same `--out` replaces it, and `--resume` removes it and says so.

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

This removes the skill files setup wrote, as long as you have not edited them, plus Evidence Atlas's own settings and cache. Every file it keeps is listed with the reason, for example "modified since setup" or "saved evidence; use --purge". Empty agent folders such as `~/.claude/skills` stay. If a skill or settings file it would remove has been replaced by a link, it stops with `UNSAFE_PATH` before deleting anything. `eatlas uninstall --purge --yes` also deletes saved evidence packs, backups of files you edited and quarantined data, and lists each one before deleting. Without `--yes`, `--purge` lists what it would delete and stops with exit code 2. If uninstall is interrupted, the files it had moved aside stay in an `.eatlas-uninstall-*` folder next to them, with an `index.json` that gives each file's original path. `eatlas doctor` and `eatlas uninstall` report such a folder and never delete it.

Plugins are removed by the agent. In Claude Code, run `/plugin uninstall evidence-atlas@evidence-atlas`. In Codex, run `codex plugin remove evidence-atlas@evidence-atlas`. In Copilot CLI, run `copilot plugin uninstall evidence-atlas`. In Antigravity CLI, run `agy plugin uninstall evidence-atlas`. [docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md) has the command for every other agent. Finally remove the CLI:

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

With Python 3.11–3.14 and `uv`, run these from the repository directory:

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

Read [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md) for the workflow and checks, [AGENTS.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/AGENTS.md) for coding-agent rules, and the [roadmap](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/roadmap.md) for what comes after v0.1. The [documentation index](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/README.md) lists the architecture, CLI, security and development guides.

## License

MIT. See [LICENSE](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE).
