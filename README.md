<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/logo-dark.svg">
    <img alt="Evidence Atlas" src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/logo-light.svg" width="400">
  </picture>
</h1>

<p align="center"><strong>Spellcheck for made-up quotes.</strong></p>

<p align="center">
  <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <a href="https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/pyproject.toml"><img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20%E2%80%93%203.14-blue.svg"></a>
</p>

> **In one sentence:** AI research agents sometimes invent quotes. Evidence Atlas checks that every quoted phrase in a report really appears in the source it cites, and fails loudly (exit code `4`) when it doesn't.

<img alt="Terminal recording. The source note says the team counted 12 herons. A report that quotes &quot;counted 15 herons at dawn&quot; fails eatlas check with quote_mismatch and exit code 4. After the report is changed to 12, the check prints verified and exits 0." src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/hero.gif">

*Real `eatlas` output, recorded with [VHS](https://github.com/charmbracelet/vhs) from [a committed tape](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/assets/tapes/hero.tape). The heron count is the only thing made up, on purpose. [Plain-text transcript](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/assets/demo-transcript.txt).*

---

## Contents

- [Quick start](#quick-start)
- [Why it exists](#why-it-exists)
- [How it works](#how-it-works)
- [Try it in 2 minutes](#try-it-in-2-minutes)
- [Use it with your AI agent](#use-it-with-your-ai-agent)
- [What's inside](#whats-inside)
- [Security and privacy](#security-and-privacy)
- [Limitations](#limitations)
- [FAQ](#faq)
- [Evidence and benchmarks](#evidence-and-benchmarks)
- [Update and uninstall](#update-and-uninstall)
- [Documentation and contributing](#documentation-and-contributing)

---

## Quick start

```bash
uv tool install evidence-atlas
eatlas setup --yes
```

This installs the `eatlas` command-line tool and gives your AI agents the two skills that use it. Then [try it by hand](#try-it-in-2-minutes) or keep reading.

---

## Why it exists

A research agent can write a clean report with a confident quote, a bracketed source, and a number that is slightly wrong. Re-reading every source to find that number is slow. Asking the same model to check its own work gives no guarantee.

Evidence Atlas gives the agent a **deterministic test** to run *before* you read anything: the same report and the same evidence always give the same result.

| It does | It does not |
| --- | --- |
| Check that quoted words really appear in the source | Judge whether the claim around the quote is true |
| Run locally | Call any AI model or provider |
| Give repeatable results | Send telemetry |

See [Limitations](#limitations) for the details.

---

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/how-it-works-dark.svg">
  <img alt="Diagram. Step 1, Capture: eatlas capture or collect splits each source into anchored blocks such as S1#B1. Step 2, Draft: the agent quotes the blocks, each quote followed by its anchor. Step 3, Verify: eatlas check compares every quote with the block it cites. Exit code 0 means the report is ready; exit code 4 sends it back to fix the quote." src="https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/docs/assets/how-it-works-light.svg">
</picture>

| Step | What happens | Command |
| --- | --- | --- |
| **1. Capture** | Each source is split into blocks with stable anchors like `[S1#B4]`. Captured text is marked as untrusted. | `eatlas capture` (one page or file) or `eatlas collect` (a bounded crawl of approved public pages) |
| **2. Draft** | The agent writes the report with verbatim quotes, each followed by its anchor: `"counted 12 herons at dawn" [S1#B1]` | *(done by your agent)* |
| **3. Verify** | Every anchor must exist, and every quoted phrase must appear in the block it cites. Any failure exits with code `4`, so the agent fixes the report before you read it. | `eatlas check` |

**Two skills drive this loop:**

- `evidence-atlas` teaches an agent the capture → cite → check loop. It loads on its own.
- `eatlas-research` runs a bounded multi-source collection. It runs **only when you ask for it**.

---

## Try it in 2 minutes

**1. Create a source note.** Save this line as `notes.txt`:

```text
The field team counted 12 herons at dawn on the north marsh.
```

**2. Capture it and look at the anchored block:**

```bash
eatlas capture notes.txt --format text --out demo-run
eatlas show demo-run --source S1 --block B1
```

**3. Write a report with a wrong number.** Save as `report.md`:

```markdown
The team "counted 15 herons at dawn" [S1#B1].
```

**4. Check it:**

```text
$ eatlas check report.md --run demo-run
1:10 quote_mismatch [S1#B1]
```

It exits with code `4`, which means the quote is not in the source.

**5. Fix it.** Change `15` to `12` and run the check again. You'll see `1:10 verified [S1#B1]` and exit code `0`.

**Handy extras**

| Goal | Command |
| --- | --- |
| Get machine-readable output for an agent | add `--json`, or pipe the output |
| Find the anchor for a phrase | `eatlas cite demo-run "counted 12 herons"` |
| Share the evidence pack | `eatlas export demo-run --to docx` (or `--to md`) |

---

## Use it with your AI agent

`eatlas setup --yes` copies both skills into every agent folder it finds, and always into `~/.claude/skills` and `~/.agents/skills`.

- Preview first: `eatlas setup --dry-run` lists every file it would write.
- Verify afterwards: `eatlas doctor --json`
- If your shell can't find `eatlas`: run `uv tool update-shell`, then open a new terminal.

**Prefer plugins?** Agents with a plugin system can install the plugin instead. Every plugin wraps the same two skills, and the skills call the CLI, so **install the CLI first**. No plugin downloads the CLI, runs a hook, or starts a server.

> Use **one** method per agent (plugin *or* skill install), or the agent will list each skill twice.

### Support at a glance

| Agent | Plugin | Skill install |
| --- | --- | --- |
| Claude Code | ✅ Tested | 📄 Documented, untested |
| Codex | ✅ Tested | 📄 Documented, untested |
| Antigravity CLI | ✅ Tested | 📄 Documented, untested |
| GitHub Copilot CLI | 📄 Documented, untested | ✅ Tested |
| Goose | ❌ Not supported | ✅ Tested |
| Cursor, Kiro, Windsurf, Factory Droid | 📄 Documented, untested | 📄 Documented, untested |
| OpenCode, Amp, Cline | ❌ Not supported | 📄 Documented, untested |

- **Tested:** the install ran in a disposable profile and the agent listed both skills. No model session was run.
- **Documented, untested:** the files are where the agent's documentation says it reads them.

Full install, update, and remove steps for every agent (and the reason behind each "Not supported") are in [docs/agents.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md).

### Plugin install commands

<details open>
<summary><strong>Claude Code</strong></summary>

```text
/plugin marketplace add sumitjadhav1703/Evidence-Atlas
/plugin install evidence-atlas@evidence-atlas
```
</details>

<details>
<summary><strong>Codex</strong></summary>

```text
codex plugin marketplace add sumitjadhav1703/Evidence-Atlas
codex plugin add evidence-atlas@evidence-atlas
```
</details>

<details>
<summary><strong>GitHub Copilot CLI</strong></summary>

```text
copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas
copilot plugin install evidence-atlas@evidence-atlas
```
</details>

<details>
<summary><strong>Antigravity CLI</strong></summary>

```text
git clone https://github.com/sumitjadhav1703/Evidence-Atlas.git
agy plugin install ./Evidence-Atlas
```
</details>

---

## What's inside

| Part | What it is |
| --- | --- |
| **`eatlas` CLI** | `capture`, `collect` (with `--resume`), `pack`, `read`, `show`, `cite`, `check`, `export`, `setup`, `doctor`, `uninstall`, `schema`, `version`. The [CLI reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md) lists every option, exit code, and error code. |
| **`evidence-atlas` skill** | Capture, cite, check, and export. Pre-approves only offline commands. |
| **`eatlas-research` skill** | Collects sources for a topic, on explicit request only. |
| **`eatlas mcp`** | An MCP server over standard input/output for agents that connect to tools through MCP. Nothing registers it automatically; the [MCP section](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md#mcp-server-eatlas-mcp) shows the one-line registration. |

---

## Security and privacy

- **No AI calls, no telemetry.** Only `capture` of a URL and `collect` touch the network.
- **Safe crawling.** Collection validates every destination, redirect, and `robots.txt` request at connect time. It refuses private, loopback, link-local, CGNAT, multicast, and cloud-metadata addresses.
- **Captured text is untrusted.** Anchor look-alikes are escaped, injection-style phrases are flagged, and exports are inert.
- **Skills only.** The plugin ships no hooks, MCP registration, commands, or rules. A static scanner checks skills and manifests for hidden characters, download-and-execute patterns, and unpinned runners. The skill launchers never download software.
- **Pinned dependencies.** Runtime dependencies are pinned with hashes in `requirements-release.txt` and audited with `pip-audit` in CI.

Report vulnerabilities privately as described in [SECURITY.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/SECURITY.md). More detail in the [security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md).

---

## Limitations

Please read these before relying on the tool:

1. **A found quote is not a true claim.** `eatlas check` confirms the quoted words appear in the cited block. It does not check that the surrounding sentence reads the source correctly or keeps its context, or that the source itself is right.
2. **Paraphrases are not checked.** A bare anchor with no quote is checked only for existence. A person or an agent still needs to read the cited block.
3. **The benchmarks are synthetic.** The numbers come from generated pages and seeded reports on one macOS arm64 machine, not from real research.
4. **Most agent integrations are untested.** See the [support table](#support-at-a-glance) for which installs were actually run.

---

## FAQ

**Does it call an AI model?**
No. Capture, check, and export are plain local code. The agent you already use writes the report.

**Does it send my data anywhere?**
No telemetry. The only network requests are the pages (and their `robots.txt`) that you ask `capture` or `collect` to fetch.

**Does it catch paraphrased claims without quotes?**
No. Only double-quoted phrases are compared with the source. See [Limitations](#limitations).

**What do the exit codes mean?**

| Code | Meaning for `eatlas check` |
| --- | --- |
| `0` | Every anchor and quote was found |
| `4` | At least one anchor or quote was not found |
| `2` | Bad arguments or input |
| `5` | Environment problem, such as an unreadable file |

The [CLI reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md) lists every exit code.

**How do I remove it?**
See [Uninstall](#uninstall).

---

## Evidence and benchmarks

Every number on this page comes from committed result files and dated logs.

| Result | Value |
| --- | --- |
| Block recall on 44 synthetic pages | **1.000** (Trafilatura baseline: 0.795) |
| Injected citation errors caught in 100 seeded reports | **100 of 100**, with 0 false alarms |
| CI coverage | Windows, Linux, Apple Silicon and Intel macOS; Python 3.11 to 3.14 |

- Method and full results: [bench/README.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/bench/README.md)
- Commands, environment, and results behind each milestone (including agent install checks): [docs/evidence/](https://github.com/sumitjadhav1703/Evidence-Atlas/tree/main/docs/evidence)
- CI compares fixed-clock packs byte for byte across all 16 test lanes and installs the built wheel with `uv tool install` on all four operating systems. [See a passing run on main](https://github.com/sumitjadhav1703/Evidence-Atlas/actions/runs/47400814747).

---

## Update and uninstall

### Update

```bash
uv tool upgrade evidence-atlas
eatlas setup --yes
```

Plugins update through the agent. In Claude Code:

```text
claude plugin marketplace update evidence-atlas
claude plugin update evidence-atlas@evidence-atlas
```

### Uninstall

| Command | What it does |
| --- | --- |
| `eatlas uninstall` | Previews what would be removed. Changes nothing. |
| `eatlas uninstall --yes` | Removes the skill files setup wrote (unless you edited them), plus Evidence Atlas's own settings and cache. Lists every file it keeps, with the reason. |
| `eatlas uninstall --purge --yes` | Also deletes saved evidence packs, backups, and quarantined data. |

Then remove any plugin with the agent's own command:

- Claude Code: `/plugin uninstall evidence-atlas@evidence-atlas`
- Codex: `codex plugin remove evidence-atlas@evidence-atlas`

Finally, remove the CLI:

```bash
uv tool uninstall evidence-atlas
```

The [uninstall reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md#uninstall) covers edited files, links, and interrupted runs.

---

## Documentation and contributing

**Docs**

- [Agent setup](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/agents.md): install, update, and remove for each agent
- [CLI and MCP reference](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/cli-and-mcp.md)
- [Security model](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/security-model.md) and [architecture](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/architecture.md)
- [Development](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/development.md): running from a checkout, local wheels, the test suite, re-recording the demo
- [Documentation index](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/README.md) and [roadmap](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/roadmap.md)

**Contributing**

Read [CONTRIBUTING.md](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/CONTRIBUTING.md) for the workflow and checks, and the [contributor rules](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/docs/dev/contributor-rules.md) for coding agents. To run from a checkout:

```bash
uv run --locked eatlas --version
uv run --locked pytest -q -W error
```

---

## License

MIT. See [LICENSE](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/LICENSE).
