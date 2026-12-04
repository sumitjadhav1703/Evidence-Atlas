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

## How it works

1. **Capture.** `eatlas capture` (one page or file) or `eatlas collect` (a bounded crawl of approved public pages) writes an evidence pack. Each source is split into blocks with stable anchors such as `[S1#B4]`, and captured text is marked as untrusted.
2. **Draft.** The agent writes the report with verbatim quotes, each followed by the anchor it came from: `"counted 12 herons at dawn" [S1#B1]`.
3. **Verify.** `eatlas check` confirms every anchor exists and every quoted phrase appears in the block it cites. Any failure exits with code 4, so the agent fixes the report before you read it.

The `evidence-atlas` skill teaches an agent this loop and loads on its own. The `eatlas-research` skill runs a bounded multi-source collection and runs only when you ask for it.

## Installation

Install the CLI with [uv](https://docs.astral.sh/uv/), then give your agents the skills. Every plugin below wraps the same two skills, and the skills call the CLI, so install the CLI first. No plugin downloads the CLI, runs a hook or starts a server.

```text
uv tool install evidence-atlas
eatlas setup --yes
```

`eatlas setup --yes` copies both skills into every agent folder it finds, and always into `~/.claude/skills` and `~/.agents/skills`. Run `eatlas setup --dry-run` first to see every file it would write, and `eatlas doctor --json` afterwards to check the result. If your shell cannot find `eatlas`, run `uv tool update-shell` and open a new terminal.

Agents with a plugin system can install the plugin instead. Use one way per agent, or the agent lists each skill twice.

### Claude Code

```text
/plugin marketplace add sumitjadhav1703/Evidence-Atlas
/plugin install evidence-atlas@evidence-atlas
```

### Codex

```text
codex plugin marketplace add sumitjadhav1703/Evidence-Atlas
codex plugin add evidence-atlas@evidence-atlas
```

### GitHub Copilot CLI

```text
copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas
copilot plugin install evidence-atlas@evidence-atlas
```

### Antigravity CLI

```text
git clone https://github.com/sumitjadhav1703/Evidence-Atlas.git
agy plugin install ./Evidence-Atlas
```

### Cursor, Kiro, Windsurf, Factory Droid and others

[docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md) has the install, update and remove steps for every supported agent, which ones were tested, and why some agents can only use the skill install.

## The basic workflow

Save this line as `notes.txt`:

```text
The field team counted 12 herons at dawn on the north marsh.
```

Capture it and look at the anchored block:

```text
eatlas capture notes.txt --format text --out demo-run
eatlas show demo-run --source S1 --block B1
```

Save a report with a wrong number as `report.md`:

```markdown
The team "counted 15 herons at dawn" [S1#B1].
```

`eatlas check report.md --run demo-run` prints `1:10 quote_mismatch [S1#B1]` and exits 4. Change 15 to 12 and run it again. It prints `1:10 verified [S1#B1]` and exits 0. To find the anchor for a phrase, run `eatlas cite demo-run "counted 12 herons"`. To share the pack, run `eatlas export demo-run --to docx` or `--to md`.

## What's inside

- **`eatlas` CLI:** `capture`, `collect` (with `--resume`), `read`, `show`, `cite`, `check`, `export`, `setup`, `doctor` and `uninstall`. The [CLI reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md) lists every option, exit code and error code.
- **`evidence-atlas` skill:** capture, cite, check and export. It pre-approves only offline commands.
- **`eatlas-research` skill:** collect sources for a topic, on explicit request only.
- **`eatlas mcp`:** an MCP server over standard input and output for agents that connect to tools through MCP. Nothing registers it automatically; the [MCP section](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md#mcp-server-eatlas-mcp) shows the one-line registration.

## Updating

```text
uv tool upgrade evidence-atlas
eatlas setup --yes
```

Plugins update through the agent, for example `claude plugin marketplace update evidence-atlas` and then `claude plugin update evidence-atlas@evidence-atlas` in Claude Code.

## Uninstall

`eatlas uninstall` previews what it would remove and changes nothing. `eatlas uninstall --yes` removes the skill files setup wrote, unless you edited them, plus Evidence Atlas's own settings and cache, and lists every file it keeps with the reason. `eatlas uninstall --purge --yes` also deletes saved evidence packs, backups and quarantined data. Remove a plugin with the agent's own command, such as `/plugin uninstall evidence-atlas@evidence-atlas` in Claude Code or `codex plugin remove evidence-atlas@evidence-atlas` in Codex. Finally:

```text
uv tool uninstall evidence-atlas
```

The [uninstall reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md#uninstall) covers edited files, links and interrupted runs.

## Security

- Collection validates every destination, redirect and robots.txt request at connect time and refuses private, loopback, link-local, CGNAT, multicast and cloud metadata addresses.
- Captured text is treated as untrusted. Anchor look-alikes are escaped, injection-style phrases are flagged, and exports are inert.
- The plugin ships skills only: no hooks, MCP registration, commands or rules. A static scanner checks the skills and manifests for hidden characters, download-and-execute patterns and unpinned runners, and the skill launchers never download software.
- Runtime dependencies are pinned with hashes in `requirements-release.txt` and audited with `pip-audit` in CI.

Report vulnerabilities privately as described in [SECURITY.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/SECURITY.md). The [security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md) has the details.

## Evidence and benchmarks

The numbers on this page and in the benchmark report come from committed result files and dated logs:

- [bench/README.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/bench/README.md) has the method and results. On 44 synthetic pages, block recall was 1.000 against 0.795 for a Trafilatura baseline. In 100 seeded reports, all 100 injected citation errors were caught with 0 false alarms. These are synthetic pages measured on one macOS arm64 machine.
- [docs/evidence/](https://github.com/sumitjadhav1703/Evidence-Atlas/tree/main/docs/evidence) records the commands, environment and results behind each milestone, including the agent install checks.
- Before Python 3.14 support was added, the installed wheel passed the hosted CI matrix on Windows, Linux, Apple Silicon and Intel macOS with Python 3.11 to 3.13, including a byte comparison of fixed-clock packs across all 12 test lanes ([CI run 46153352122](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46153352122)). The `uv tool install` smoke test passed on all four operating systems ([CI run 46169209058](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/46169209058)).

## Documentation

- [Agent setup](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md): install, update and remove for each agent.
- [CLI and MCP reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md).
- [Security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md) and [architecture](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/architecture.md).
- [Development](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/development.md): running from a checkout, local wheels and the test suite.
- [Documentation index](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/README.md) and [roadmap](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/roadmap.md).

## Contributing

Read [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md) for the workflow and checks, and the [contributor rules](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/dev/contributor-rules.md) for coding agents. Run from a checkout with `uv run --locked eatlas --version` and `uv run --locked pytest -q -W error`.

## License

MIT. See [LICENSE](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE).
