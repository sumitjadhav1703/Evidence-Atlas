<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/logo-dark.svg">
    <img alt="Evidence Atlas" src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/logo-light.svg" width="400">
  </picture>
</h1>

<p align="center"><strong>Spellcheck for made-up quotes.</strong></p>

<div align="center">

[![CI](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE) [![PyPI](https://img.shields.io/pypi/v/evidence-atlas.svg)](https://pypi.org/project/evidence-atlas/) [![Python versions](https://img.shields.io/pypi/pyversions/evidence-atlas.svg)](https://pypi.org/project/evidence-atlas/)

</div>

AI research agents invent quotes and citations. Evidence Atlas captures each source into anchored blocks and checks every double-quoted phrase in a report against the block it cites, so `eatlas check` fails with exit code 4 when the words are not in the source.

<p align="center">
  <img alt="Terminal recording. The source note says the team counted 12 herons. A report that quotes &quot;counted 15 herons at dawn&quot; fails eatlas check with quote_mismatch and exit code 4. After the report is changed to 12, the check prints verified and exits 0." src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/hero.gif" width="880">
</p>

<p align="center"><sub>Real <code>eatlas</code> output, recorded by <a href="https://github.com/charmbracelet/vhs">VHS</a> from <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/assets/tapes/hero.tape">a committed tape</a>. The heron count is the only thing made up, on purpose. <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/assets/demo-transcript.txt">Plain-text transcript</a>.</sub></p>

<table>
<tr>
<td width="33%" valign="top"><h3>🎯 Strict</h3><p>Every quoted phrase must appear in the block it cites. One missing quote makes the check exit with code <code>4</code>.</p></td>
<td width="33%" valign="top"><h3>🔒 Local</h3><p>No AI model calls and no telemetry. Only capturing a URL and <code>collect</code> use the network.</p></td>
<td width="33%" valign="top"><h3>🤖 Agent-ready</h3><p>Two skills, plugins for the main coding agents, and an opt-in MCP server.</p></td>
</tr>
</table>

```text
uv tool install evidence-atlas
eatlas setup --yes
```

That installs the `eatlas` CLI and gives your agents the two skills that call it. Then [try it](#try-it) by hand, or read on.

## Why

A research agent can write a clean report with a confident quote, a bracketed source and a number that is slightly wrong. Reading every source again to find that number is slow, and asking the model that wrote the report to check it gives no guarantee.

Evidence Atlas gives the agent a deterministic test to run before you read anything: the same report and the same evidence pack always give the same result.

| ✓ What it does | ✗ What it does not do |
| --- | --- |
| ✓ Checks that quoted words are really in the source | ✗ Judge whether the claim around the quote is true |
| ✓ Runs locally, with the same result every time | ✗ Make model or provider calls |
| ✓ Works offline after capture | ✗ Send telemetry |

See [Limitations](#limitations) for the details.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/how-it-works-dark.svg">
  <img alt="Diagram. Step 1, Capture: eatlas capture or collect splits each source into anchored blocks such as S1#B1. Step 2, Draft: the agent quotes the blocks, each quote followed by its anchor. Step 3, Verify: eatlas check compares every quote with the block it cites. Exit code 0 means the report is ready; exit code 4 sends it back to fix the quote." src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/how-it-works-light.svg">
</picture>

1. **Capture.** `eatlas capture` (one page or file) or `eatlas collect` (a bounded crawl of approved public pages) writes an evidence pack. Each source is split into blocks with stable anchors such as `[S1#B4]`, and captured text is marked as untrusted.
2. **Draft.** The agent writes the report with verbatim quotes, each followed by the anchor it came from: `"counted 12 herons at dawn" [S1#B1]`.
3. **Verify.** `eatlas check` confirms every anchor exists and every quoted phrase appears in the block it cites. Any failure exits with code 4, so the agent fixes the report before you read it.

Two skills run this loop. The `evidence-atlas` skill teaches an agent the loop and loads on its own. The `eatlas-research` skill runs a bounded multi-source collection and runs only when you ask for it.

## Try it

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

Check it:

```text
$ eatlas check report.md --run demo-run
1:10 quote_mismatch [S1#B1]
```

It exits with code 4, because the quote is not in the source. Change 15 to 12 and run it again. It prints `1:10 verified [S1#B1]` and exits 0.

Useful extras:

| To do this | Run this |
| --- | --- |
| Get machine-readable output for an agent | Add `--json`, or pipe the output |
| Find the anchor for a phrase | `eatlas cite demo-run "counted 12 herons"` |
| Share the evidence pack | `eatlas export demo-run --to docx` or `--to md` |

## Works with

`eatlas setup --yes` copies both skills into every agent folder it finds, and always into `~/.claude/skills` and `~/.agents/skills`. Run `eatlas setup --dry-run` first to see every file it would write, and `eatlas doctor --json` afterwards to check the result. If your shell cannot find `eatlas`, run `uv tool update-shell` and open a new terminal.

Agents with a plugin system can install the plugin instead. Every plugin wraps the same two skills, and the skills call the CLI, so install the CLI first. No plugin downloads the CLI, runs a hook or starts a server. Use one way per agent, or the agent lists each skill twice.

| Agent | Plugin | Skill install |
| --- | --- | --- |
| Claude Code, Codex, Antigravity CLI, Qwen Code, Factory Droid | Tested | Documented, untested |
| GitHub Copilot CLI, Gemini CLI, Goose, OpenClaw | Tested | Tested |
| Hermes Agent, OpenCode, Amp | Not supported | Tested |
| Grok Build, Kiro, Windsurf, Mistral Vibe | Documented, untested | Documented, untested |
| Cline, Letta Code, Qoder | Not supported | Documented, untested |

Augment Auggie, Crush, Junie, Kilo Code, Kimi Code, OpenHands, pi, Warp and Zed read `~/.agents/skills`, which setup always fills; none of them was run.

"Tested" means the install ran in a disposable profile and the agent listed both skills; no model session was run. "Documented, untested" means the files are where the agent's documentation says it reads them. [docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md) has the install, update and remove steps for every agent and the reason behind each "Not supported".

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
agy plugin install https://github.com/sumitjadhav1703/Evidence-Atlas
```

## What's inside

| Part | What it does |
| --- | --- |
| **`eatlas` CLI** | `capture`, `collect` (with `--resume`), `pack`, `read`, `show`, `cite`, `check`, `export`, `setup`, `doctor`, `uninstall`, `schema` and `version`. The [CLI reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md) lists every option, exit code and error code. |
| **`evidence-atlas` skill** | Capture, cite, check and export. It pre-approves only offline commands. |
| **`eatlas-research` skill** | Collects sources for a topic, on explicit request only. |
| **`eatlas mcp`** | An MCP server over standard input and output for agents that connect to tools through MCP. Nothing registers it automatically; the [MCP section](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md#mcp-server-eatlas-mcp) shows the one-line registration. |

## Security and privacy

- No model or provider calls and no telemetry. Only `capture` of a URL and `collect` use the network.
- Collection validates every destination, redirect and robots.txt request at connect time and refuses private, loopback, link-local, CGNAT, multicast and cloud metadata addresses.
- Captured text is treated as untrusted. Anchor look-alikes are escaped, injection-style phrases are flagged, and exports are inert.
- The plugin ships skills only: no hooks, MCP registration, commands or rules. A static scanner checks the skills and manifests for hidden characters, download-and-execute patterns and unpinned runners, and the skill launchers never download software.
- Runtime dependencies are pinned with hashes in `requirements-release.txt` and audited with `pip-audit` in CI.

Report vulnerabilities privately as described in [SECURITY.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/SECURITY.md). The [security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md) has the details.

## Limitations

- **A found quote is not a true claim.** `eatlas check` confirms that the quoted words appear in the cited block. It does not check that the sentence around the quote reads the source correctly or keeps its context, or that the source itself is right.
- **Paraphrases are not checked.** A bare anchor without a quote is checked only for existence, so a paraphrase still needs a person or an agent to read the cited block.
- **The benchmarks are synthetic.** The numbers below come from generated pages and seeded reports measured on one macOS arm64 machine, not from real research.
- **Some agent integrations are untested.** The [Works with](#works-with) table shows which installs were run.

## FAQ

**Does it call an AI model?** No. Capture, check and export are plain local code. The agent you already use writes the report.

**Does it send my data anywhere?** No telemetry. The only network requests are the pages, and their robots.txt files, that you ask `capture` or `collect` to fetch.

**Does it catch paraphrased claims without quotes?** No. Only double-quoted phrases are compared with the source. See [Limitations](#limitations).

**What do the exit codes mean?** For `eatlas check`:

| Exit code | Meaning |
| --- | --- |
| `0` | Every anchor and quote was found |
| `4` | At least one anchor or quote was not found |
| `2` | Bad arguments or input |
| `5` | An environment problem, such as an unreadable file |

The [CLI reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md) lists every exit code.

**How do I remove it?** See [Uninstall](#uninstall).

## Evidence and benchmarks

The numbers on this page and in the benchmark report come from committed result files and dated logs:

- [bench/README.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/bench/README.md) has the method and results. On 44 synthetic pages, block recall was 1.000 against 0.795 for a Trafilatura baseline. In 100 seeded reports, all 100 injected citation errors were caught with 0 false alarms.
- [docs/evidence/](https://github.com/sumitjadhav1703/Evidence-Atlas/tree/main/docs/evidence) records the commands, environment and results behind each milestone, including the agent install checks.
- The hosted CI matrix runs on Windows, Linux, Apple Silicon and Intel macOS with Python 3.11 to 3.14. It compares fixed-clock packs byte for byte across all 16 test lanes and installs the built wheel with `uv tool install` on all four operating systems ([a passing run on main](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/47400814747)).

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

## Documentation

- [Agent setup](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md): install, update and remove for each agent.
- [CLI and MCP reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md).
- [Security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md) and [architecture](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/architecture.md).
- [Development](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/development.md): running from a checkout, local wheels, the test suite and re-recording the demo.
- [Documentation index](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/README.md) and [roadmap](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/roadmap.md).

## Contributing

Read [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md) for the workflow and checks, and the [contributor rules](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/dev/contributor-rules.md) for coding agents. Run from a checkout with `uv run --locked eatlas --version` and `uv run --locked pytest -q -W error`.

## License

MIT. See [LICENSE](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE).

---

<p align="center"><sub><a href="https://pypi.org/project/evidence-atlas/">PyPI</a> · <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/releases">Releases</a> · <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CHANGELOG.md">Changelog</a> · <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/issues">Issues</a> · <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/SECURITY.md">Security</a></sub></p>
