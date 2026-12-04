# Connect Evidence Atlas to your coding agent

Evidence Atlas ships two skills. `evidence-atlas` captures sources, checks citations and exports packs, and the agent may load it on its own. `eatlas-research` collects web sources for a topic and runs only when you ask for it. Both skills call the `eatlas` CLI, so install the CLI first:

```text
uv tool install evidence-atlas
```

There are two ways to give an agent the skills.

- **Skills:** `eatlas setup --yes` copies both skills into each agent folder it finds in your home directory, and always into `~/.claude/skills` and `~/.agents/skills`. Many agents read `~/.agents/skills`. Setup records every file it writes, so `eatlas uninstall --yes` removes exactly those files later. Run `eatlas setup --dry-run` first to see the list.
- **Plugin:** where an agent has its own plugin system, install the `evidence-atlas` plugin from this repository. Every plugin is a thin manifest around the same `skills/` folder. The repository root is the plugin, as in `obra/superpowers`, so every host takes the bare repository. No plugin downloads the CLI, runs a hook or starts a server. If the CLI is missing, the skill prints the exact command to install it, `uv tool install evidence-atlas==0.1.0`.

Both skills pre-approve only offline commands in their `allowed-tools` frontmatter, which Claude Code honors for the turn that loads the skill: `eatlas --version`, `version`, `schema`, `read`, `show`, `check` and `cite`, plus web search and `collect --dry-run` for `eatlas-research`. `capture`, the real `collect`, `export`, `setup`, `doctor`, `uninstall`, file writes and the launcher scripts still ask for your approval. If `eatlas` is not on `PATH`, the skills fall back to `scripts/run.sh` or `scripts/run.ps1` in the `evidence-atlas` skill folder, then to `python -m evidence_atlas`.

Use one way per agent. With both, the agent lists each skill twice. The copies are identical.

To update the skills from setup, run `uv tool upgrade evidence-atlas` and then `eatlas setup --yes`. Each section below gives the agent's own plugin update command.

Each agent's documentation was checked on 2026-11-29. "Tested" in the [table below](#supported-agents) means the check was run in a disposable profile. The commands and results are in [docs/evidence/agent-plugins.md](evidence/agent-plugins.md).

## Supported agents

"Skill install" is `eatlas setup --yes`, which writes both skills to the folder shown. Setup fills the agent folders it finds in your home folder, and always `~/.claude/skills` and `~/.agents/skills`. "Plugin install" uses the agent's own plugin system. Use one or the other for each agent, or the agent lists each skill twice.

"Tested" means the install was run in a disposable profile and the agent listed both skills. The commands and results are in [docs/evidence/agent-plugins.md](evidence/agent-plugins.md). No model session was run in any agent. "Documented, untested" means the files are where the agent's documentation says it reads them, but the agent was not run.

| Harness | Skill install | Plugin install | Status |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills` | `/plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `/plugin install evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Codex | `~/.agents/skills` | `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin add evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Cursor | `~/.cursor/skills` | In Customize, import `https://github.com/sumitjadhav1703/Evidence-Atlas` with From GitHub Repository, then install `evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Antigravity CLI (formerly Gemini CLI) | `~/.gemini/skills` and `~/.agents/skills` | From a clone, `agy plugin install ./Evidence-Atlas`, or `agy plugin import claude` after the Claude Code plugin | Skills: Documented, untested. Plugin: Tested. |
| GitHub Copilot CLI | `~/.copilot/skills` | `copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `copilot plugin install evidence-atlas@evidence-atlas` | Skills: Tested. Plugin: Documented, untested. |
| OpenCode | `~/.config/opencode/skills` | Not supported: OpenCode plugins are JavaScript or TypeScript code packages, and its docs describe no way to ship skills in one. | Skills: Documented, untested. Plugin: Not supported. |
| Kiro | `~/.kiro/skills` | In the Powers panel, import the power from `https://github.com/sumitjadhav1703/Evidence-Atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Windsurf (Devin Desktop) | `~/.agents/skills` | `devin plugins install sumitjadhav1703/Evidence-Atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Goose | `~/.agents/skills` | Not supported: no Goose run has confirmed the root plugin yet, so use the skill install. | Skills: Tested. Plugin: Not supported. |
| Amp | `~/.agents/skills` | Not supported: Amp plugins are TypeScript modules, and its one-command install takes a single file that cannot carry the skill folders. | Skills: Documented, untested. Plugin: Not supported. |
| Cline | `~/.cline/skills` | Not supported: Cline plugins are TypeScript modules that add tools and hooks to its CLI and SDK, not skills. | Skills: Documented, untested. Plugin: Not supported. |
| Roo Code | Not supported: the Roo Code extension was shut down, according to its documentation site. | Not supported: the Roo Code extension was shut down, according to its documentation site. | Skills: Not supported. Plugin: Not supported. |
| Factory Droid | `~/.agents/skills` | `droid plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `droid plugin install evidence-atlas@Evidence-Atlas --scope user` | Skills: Documented, untested. Plugin: Documented, untested. |

The GitHub Copilot CLI and Factory Droid plugin installs passed when the plugin lived in `plugins/evidence-atlas/` ([host checks](evidence/agent-plugins.md#host-checks)). Neither has been run since the plugin moved to the repository root, so both are listed as untested.

## Claude Code

- **Install:** in Claude Code, run `/plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `/plugin install evidence-atlas@evidence-atlas`. The skills are named `evidence-atlas:evidence-atlas` and `evidence-atlas:eatlas-research`. Without the plugin, `eatlas setup --yes` writes them to `~/.claude/skills`.
- **Use:** type `/evidence-atlas:eatlas-research <topic>` for the plugin, or `/eatlas-research <topic>` for the setup copy.
- **Update:** `claude plugin marketplace update evidence-atlas`, then `claude plugin update evidence-atlas@evidence-atlas`.
- **Remove:** `/plugin uninstall evidence-atlas@evidence-atlas` and `/plugin marketplace remove evidence-atlas`. Claude Code keeps an inactive copy under `~/.claude/plugins/cache/evidence-atlas`, which you can delete. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Extend Claude with skills](https://code.claude.com/docs/en/skills).

## Codex

- **Install:** `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin add evidence-atlas@evidence-atlas`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, the user folder Codex reads.
- **Use:** run `/skills`, or type `$evidence-atlas` or `$eatlas-research` in the prompt. Each skill's `agents/openai.yaml` lets Codex pick `evidence-atlas` on its own and keeps `eatlas-research` to explicit mentions.
- **Update:** `codex plugin marketplace upgrade evidence-atlas`.
- **Remove:** `codex plugin remove evidence-atlas@evidence-atlas`, then `codex plugin marketplace remove evidence-atlas` to delete the cloned marketplace. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Build skills](https://learn.chatgpt.com/docs/build-skills).

## Cursor

- **Install:** open **Customize**, import the repository `https://github.com/sumitjadhav1703/Evidence-Atlas` with **From GitHub Repository**, then select **Install** on `evidence-atlas` and choose user scope. Cursor reads the catalog from `.cursor-plugin/marketplace.json` and the plugin from the root `plugin.json`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.cursor/skills` when a `~/.cursor` folder exists or `cursor` or `cursor-agent` is on `PATH`.
- **Use:** type `/` in Agent chat and pick `evidence-atlas` or `eatlas-research`.
- **Update:** refresh the imported repository in **Customize**.
- **Remove:** uninstall the plugin in **Customize**. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://cursor.com/docs/plugins) and [Agent Skills](https://cursor.com/docs/skills).

## Antigravity CLI (formerly Gemini CLI)

Google is replacing Gemini CLI with Antigravity CLI (`agy`), and Gemini extensions become Antigravity plugins.

- **Install:** `agy plugin install` takes a local folder, so clone the repository first:

  ```text
  git clone https://github.com/sumitjadhav1703/Evidence-Atlas.git
  agy plugin install ./Evidence-Atlas
  ```

  If the Claude Code plugin is already installed, `agy plugin import claude` copies it into Antigravity instead. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Antigravity CLI reads from version 1.5.16, and to `~/.gemini/skills` for Gemini CLI.
- **Use:** describe the task, type `/evidence-atlas` or `/eatlas-research`, or pick one of the plugin's three starter prompts.
- **Update:** `git -C Evidence-Atlas pull`, then run `agy plugin install ./Evidence-Atlas` again. It replaces the installed copy.
- **Remove:** `agy plugin uninstall evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Gemini CLI:** Gemini CLI remains available on paid and enterprise plans. There is no Gemini extension, because the repository ships no `gemini-extension.json`. Use `eatlas setup --yes`, or `gemini skills install https://github.com/sumitjadhav1703/Evidence-Atlas.git --path skills --consent`. The same command with the earlier `plugins/evidence-atlas/skills` path worked in Gemini CLI 0.68.0; the root path has not been run. In 0.70.0 and 0.71.1, every install from a git URL failed with `Use of "GIT_CONFIG_SYSTEM" is not permitted`.
- **Docs:** [Antigravity plugins](https://antigravity.google/docs/plugins), [Gemini CLI to Antigravity CLI](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/) and [Gemini CLI skills](https://geminicli.com/docs/cli/skills/).

## GitHub Copilot CLI

- **Install:** `copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `copilot plugin install evidence-atlas@evidence-atlas`. Copilot CLI reads the `.claude-plugin/marketplace.json` catalog and the Agent Plugins manifest `plugin.json` at the repository root. Without the plugin, `eatlas setup --yes` writes the skills to `~/.copilot/skills` when a `~/.copilot` folder exists or `copilot` is on `PATH`.
- **Use:** include `/evidence-atlas` or `/eatlas-research` in your prompt. `copilot skill list` shows both.
- **Update:** `copilot plugin marketplace update evidence-atlas`, then `copilot plugin update evidence-atlas`.
- **Remove:** `copilot plugin uninstall evidence-atlas`, then `copilot plugin marketplace remove evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Copilot CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) and [Adding agent skills for Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills).

## OpenCode

- **Install:** `eatlas setup --yes` writes the skills to `~/.config/opencode/skills` when a `~/.config/opencode` folder exists or `opencode` is on `PATH`. There is no plugin: OpenCode plugins are JavaScript or TypeScript packages that add tools, hooks and commands, and the docs describe no way to ship skills in one.
- **Use:** mention `@evidence-atlas` or `@eatlas-research` in your prompt.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Agent Skills](https://opencode.ai/docs/skills/) and [Plugins](https://opencode.ai/docs/plugins/).

## Kiro

- **Install:** in Kiro IDE, open the Powers panel, choose **Add Custom Power**, then **Import power from a repository URL**, and enter `https://github.com/sumitjadhav1703/Evidence-Atlas`. Kiro reads the Agent Plugins manifest `plugin.json` at the repository root. In Kiro CLI 2.25 or later, clone the repository and run `/powers install ./Evidence-Atlas` in a session. Without the power, `eatlas setup --yes` writes the skills to `~/.kiro/skills`, which the IDE and CLI share, when a `~/.kiro` folder exists or `kiro` or `kiro-cli` is on `PATH`.
- **Use:** type `/` in chat and pick a skill, or describe the task.
- **Update:** Powers panel, select the power, then **Check for updates** and **Install updates**.
- **Remove:** in Kiro CLI, `/powers uninstall evidence-atlas`. In the IDE, remove the power from the Powers panel. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Install powers](https://kiro.dev/docs/powers/installation), [Agent Skills](https://kiro.dev/docs/skills/) and [Kiro CLI 2.25 changelog](https://kiro.dev/changelog/cli/2-25/).

## Windsurf (Devin Desktop)

The Windsurf documentation at docs.windsurf.com now redirects to Devin Desktop, whose agent shares the Devin CLI plugin format.

- **Install:** sign in with `devin auth login`, then run `devin plugins install sumitjadhav1703/Evidence-Atlas`. Devin reads `.claude-plugin/plugin.json` at the repository root, and the skills appear as `/evidence-atlas:evidence-atlas` and `/evidence-atlas:eatlas-research`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Devin reads as global skills.
- **Use:** type `/evidence-atlas:eatlas-research <topic>`, or `/eatlas-research <topic>` for the setup copy.
- **Update:** `devin plugins update evidence-atlas`.
- **Remove:** `devin plugins remove evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Devin CLI plugins](https://docs.devin.ai/cli/extensibility/plugins/overview) and [Devin Local customizations](https://docs.devin.ai/desktop/cascade/skills).

## Goose

- **Install:** `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Goose reads as global skills. The plugin route is not supported yet: `goose plugin install` reads a plugin at the repository root, where Evidence Atlas now keeps it, but no Goose run has confirmed it.
- **Use:** describe the task. `goose skills list` shows both skills.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://goose-docs.ai/docs/guides/context-engineering/plugins) and [Skills](https://goose-docs.ai/docs/guides/context-engineering/using-skills).

## Amp

- **Install:** `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Amp reads. There is no plugin: Amp plugins are TypeScript or JavaScript modules, `amp plugins add` installs a single file, and a single-file plugin can register only skills it downloads or generates at run time.
- **Use:** ask Amp to list the skills in the thread, or describe the task.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://ampcode.com/docs/customize/skills) and [Plugins](https://ampcode.com/docs/customize/plugins).

## Cline

- **Install:** `eatlas setup --yes` writes the skills to `~/.cline/skills` when a `~/.cline` folder exists or `cline` is on `PATH`. There is no plugin: Cline plugins are TypeScript or JavaScript modules that add tools and hooks to the Cline CLI and SDK, and the VS Code and JetBrains extensions do not load them.
- **Use:** type `/` in chat and pick a skill, or manage them in the Skills tab.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.cline.bot/customization/skills) and [Plugins](https://docs.cline.bot/customization/plugins).

## Roo Code

- **Install:** not available. The Roo Code extension shut down on May 15, 2026, according to its documentation site. The site suggests Cline or ZooCode, a community fork, instead.
- **Update:** not available.
- **Remove:** if you used `eatlas setup` for other agents, `eatlas uninstall` still removes those copies.
- **Docs:** [Roo Code documentation](https://roocodeinc.github.io/Roo-Code/).

## Factory Droid

- **Install:** `droid plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `droid plugin install evidence-atlas@Evidence-Atlas --scope user`. Droid names the marketplace after the repository, so the plugin ID ends in `@Evidence-Atlas`. It reads the `.claude-plugin` marketplace and plugin files. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Droid reads as personal skills.
- **Use:** run `/skills`, or describe the task.
- **Update:** `droid plugin marketplace update Evidence-Atlas`, then `droid plugin update evidence-atlas@Evidence-Atlas --scope user`.
- **Remove:** `droid plugin uninstall evidence-atlas@Evidence-Atlas --scope user`, then `droid plugin marketplace remove Evidence-Atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://docs.factory.com/harness/plugins) and [Skills](https://docs.factory.com/cli/configuration/skills).

## Remove everything

`eatlas uninstall` shows what it would remove and changes nothing. `eatlas uninstall --yes` removes the skill files setup wrote, unless you edited them, and Evidence Atlas's own settings and cache. It lists every file it keeps and why. `eatlas uninstall --purge --yes` also removes saved evidence packs, backups and quarantined data, and lists them before deleting. Remove each plugin with the agent's own command above, then remove the CLI with `uv tool uninstall evidence-atlas`.
