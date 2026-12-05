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

Each agent's documentation was checked on 2026-12-05. "Tested" in the [table below](#supported-agents) means the check was run in a disposable profile. The commands and results are in [docs/evidence/agent-compat.md](evidence/agent-compat.md), and the earlier runs in [docs/evidence/agent-plugins.md](evidence/agent-plugins.md).

## Supported agents

"Skill install" is `eatlas setup --yes`, which writes both skills to the folder shown. Setup fills the agent folders it finds in your home folder, and always `~/.claude/skills` and `~/.agents/skills`. "Plugin install" uses the agent's own plugin or extension system. Use one or the other for each agent, or the agent may list each skill twice.

"Tested" means the install was run in a disposable profile and the agent listed both skills. For a skill install it also means each skill was listed once, even though setup writes both `~/.claude/skills` and `~/.agents/skills`. No model session was run in any agent. "Documented, untested" means the files are where the agent's documentation says it reads them, but the agent was not run.

| Harness | Skill install | Plugin install | Status |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills` | `/plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `/plugin install evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Codex | `~/.agents/skills` | `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin add evidence-atlas@evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| GitHub Copilot CLI | `~/.copilot/skills` | `copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `copilot plugin install evidence-atlas@evidence-atlas` | Skills: Tested. Plugin: Tested. |
| Gemini CLI | `~/.gemini/skills` and `~/.agents/skills` | `gemini extensions install https://github.com/sumitjadhav1703/Evidence-Atlas`, or from a clone, `gemini extensions install ./Evidence-Atlas` | Skills: Tested. Plugin: Tested. |
| Antigravity CLI | `~/.gemini/skills` | `agy plugin install https://github.com/sumitjadhav1703/Evidence-Atlas` | Skills: Documented, untested. Plugin: Tested. |
| Goose | `~/.agents/skills` | `goose plugin install https://github.com/sumitjadhav1703/Evidence-Atlas.git` | Skills: Tested. Plugin: Tested. |
| OpenClaw | `~/.agents/skills` | `openclaw plugins install evidence-atlas --marketplace sumitjadhav1703/Evidence-Atlas --force --accept-capabilities` | Skills: Tested. Plugin: Tested. |
| Hermes Agent | `~/.hermes/skills` | Not supported: Hermes plugins are Python packages that run code, and Evidence Atlas ships no code plugins. | Skills: Tested. Plugin: Not supported. |
| Qwen Code | `~/.agents/skills` | `qwen extensions install https://github.com/sumitjadhav1703/Evidence-Atlas:evidence-atlas`, or from a clone, `qwen extensions install ./Evidence-Atlas:evidence-atlas` | Skills: Documented, untested. Plugin: Tested. |
| Factory Droid | `~/.agents/skills` | `droid plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `droid plugin install evidence-atlas@Evidence-Atlas --scope user` | Skills: Documented, untested. Plugin: Tested. |
| OpenCode | `~/.config/opencode/skills` | Not supported: OpenCode plugins add skills only through JavaScript or TypeScript code, and Evidence Atlas ships no code plugins. | Skills: Tested. Plugin: Not supported. |
| Amp | `~/.agents/skills` | Not supported: Amp plugins add skills only through TypeScript or JavaScript code, and Evidence Atlas ships no code plugins. | Skills: Tested. Plugin: Not supported. |
| Grok Build (formerly Cursor) | `~/.cursor/skills` and `~/.agents/skills` | An admin imports `https://github.com/sumitjadhav1703/Evidence-Atlas` as a team marketplace, then users install `evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Kiro | `~/.kiro/skills` | In the Powers panel, import the power from `https://github.com/sumitjadhav1703/Evidence-Atlas`, or `kiro-cli powers install ./Evidence-Atlas` from a clone | Skills: Documented, untested. Plugin: Documented, untested. |
| Windsurf (Devin Desktop) | `~/.agents/skills` | `devin plugins install sumitjadhav1703/Evidence-Atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Mistral Vibe | `~/.agents/skills` | Copy a clone of the repository to `~/.vibe/plugins/evidence-atlas` | Skills: Documented, untested. Plugin: Documented, untested. |
| Cline | `~/.cline/skills` | Not supported: Cline plugins are TypeScript modules that add tools and hooks to its CLI and SDK, not skills. | Skills: Documented, untested. Plugin: Not supported. |
| Letta Code | `~/.letta/skills` | Not supported: Letta Code installs single skill folders and documents no plugin format. | Skills: Documented, untested. Plugin: Not supported. |
| Qoder | `~/.qoder/skills` | Not supported: Qoder documents skill folders but no plugin format that carries skills. | Skills: Documented, untested. Plugin: Not supported. |
| Roo Code | Not supported: the Roo Code extension was shut down, according to its documentation site. | Not supported: the Roo Code extension was shut down, according to its documentation site. | Skills: Not supported. Plugin: Not supported. |

### Other agents that read `~/.agents/skills`

These agents read the shared `~/.agents/skills` folder, which `eatlas setup --yes` always fills, so they need nothing else. None was run. Update with `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`, and remove with `eatlas uninstall --yes`.

| Agent | Docs |
| --- | --- |
| Augment Auggie CLI | [Skills](https://docs.augmentcode.com/cli/skills) |
| Charm Crush | [Skills](https://crush.charm.land/integrations/skills) |
| JetBrains Junie | [Agent skills](https://junie.jetbrains.com/docs/agent-skills.html) |
| Kilo Code | [Skills](https://kilo.ai/docs/customize/skills) |
| Kimi Code CLI | [Skills](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/skills.html) |
| OpenHands | [Skills](https://docs.openhands.dev/overview/skills) |
| pi coding agent | [Skills](https://docs.pi.dev/latest/skills) |
| Warp | [Skills](https://docs.warp.dev/agents/capabilities/skills) |
| Zed | [Skills](https://zed.dev/docs/ai/skills) |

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

## GitHub Copilot CLI

- **Install:** `copilot plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `copilot plugin install evidence-atlas@evidence-atlas`. Copilot CLI reads the `.claude-plugin/marketplace.json` catalog and the Agent Plugins manifest `plugin.json` at the repository root. `copilot plugin install sumitjadhav1703/Evidence-Atlas` also works, but Copilot CLI 1.0.121 warns that direct installs are deprecated. Without the plugin, `eatlas setup --yes` writes the skills to `~/.copilot/skills` when a `~/.copilot` folder exists or `copilot` is on `PATH`. Copilot CLI also reads `~/.agents/skills`, and lists each skill once.
- **Use:** include `/evidence-atlas` or `/eatlas-research` in your prompt. `copilot skill list` shows both.
- **Update:** `copilot plugin marketplace update evidence-atlas`, then `copilot plugin update evidence-atlas`.
- **Remove:** `copilot plugin uninstall evidence-atlas`, then `copilot plugin marketplace remove evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Copilot CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) and [Adding agent skills for Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills).

## Gemini CLI

Gemini CLI remains available on paid and enterprise plans; Google points other users to Antigravity CLI.

- **Install:** `gemini extensions install https://github.com/sumitjadhav1703/Evidence-Atlas`. Gemini reads `gemini-extension.json` and the `skills/` folder at the repository root, and asks you to trust the source first. Gemini CLI 0.70.0 and 0.71.1 failed every install from a git URL with `Use of "GIT_CONFIG_SYSTEM" is not permitted`; if that happens, clone the repository and run `gemini extensions install ./Evidence-Atlas`. Without the extension, `eatlas setup --yes` writes the skills to `~/.gemini/skills` when a `~/.gemini` folder exists or `gemini` or `agy` is on `PATH`. Gemini also reads `~/.agents/skills`; when both folders have a skill, it reports a conflict and keeps the `~/.agents/skills` copy, so each skill is listed once.
- **Use:** describe the task, or type `/evidence-atlas` or `/eatlas-research`. `gemini skills list` shows both.
- **Update:** `gemini extensions update evidence-atlas`.
- **Remove:** `gemini extensions uninstall evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Extensions reference](https://geminicli.com/docs/extensions/reference/) and [Gemini CLI skills](https://geminicli.com/docs/cli/skills/).

## Antigravity CLI

Google is replacing Gemini CLI with Antigravity CLI (`agy`), and Gemini extensions become Antigravity plugins.

- **Install:** `agy plugin install https://github.com/sumitjadhav1703/Evidence-Atlas`. Antigravity reads `.antigravity-plugin/plugin.json` at the repository root. A local clone works too: `agy plugin install ./Evidence-Atlas`. If the Claude Code plugin is already installed, `agy plugin import claude` copies it into Antigravity instead. Without the plugin, `eatlas setup --yes` writes the skills to `~/.gemini/skills`, which Antigravity CLI reads. The Antigravity app reads `~/.gemini/config/skills` instead, which setup does not write.
- **Use:** describe the task, type `/evidence-atlas` or `/eatlas-research`, or pick one of the plugin's three starter prompts.
- **Update:** run the same `agy plugin install` command again. It replaces the installed copy.
- **Remove:** `agy plugin uninstall evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Antigravity plugins](https://antigravity.google/docs/plugins), [Antigravity skills](https://antigravity.google/docs/skills/) and [Gemini CLI to Antigravity CLI](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/).

## Goose

- **Install:** `goose plugin install https://github.com/sumitjadhav1703/Evidence-Atlas.git`. Goose reads the Agent Plugins manifest `plugin.json` at the repository root, installs to `~/.agents/plugins/evidence-atlas`, and names the skills `evidence-atlas:evidence-atlas` and `evidence-atlas:eatlas-research`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Goose reads as global skills. Goose also reads `~/.claude/skills` and lists each skill once. With both the plugin and the setup copy, Goose lists each skill under both names.
- **Use:** describe the task. `goose skills list` shows both skills.
- **Update:** `goose plugin update evidence-atlas`.
- **Remove:** Goose 1.61.1 has no command to remove a plugin, so delete `~/.agents/plugins/evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://goose-docs.ai/docs/guides/context-engineering/plugins) and [Skills](https://goose-docs.ai/docs/guides/context-engineering/using-skills).

## OpenClaw

- **Install:** `openclaw plugins install evidence-atlas --marketplace sumitjadhav1703/Evidence-Atlas --force --accept-capabilities`. OpenClaw reads the Claude Code marketplace and loads the plugin as a bundle whose only capability is skills. `--force` is needed because the source is outside ClawHub review, and `--accept-capabilities` confirms the one capability, skills. `openclaw plugins install git:github.com/sumitjadhav1703/Evidence-Atlas` failed in 2026.12.3 with `extracted package missing package.json`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which OpenClaw reads unless `OPENCLAW_STATE_DIR` points to a folder other than the default.
- **Use:** describe the task. `openclaw skills list` shows both skills.
- **Update:** `openclaw plugins update evidence-atlas`.
- **Remove:** `openclaw plugins uninstall evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.openclaw.ai/skills) and [Plugin bundles](https://docs.openclaw.ai/plugins/bundles).

## Hermes Agent

- **Install:** `eatlas setup --yes` writes the skills to `~/.hermes/skills` when a `~/.hermes` folder exists or `hermes` is on `PATH`. Hermes does not read `~/.agents/skills` unless you add it under `skills: external_dirs` in `~/.hermes/config.yaml`. There is no plugin: Hermes plugins are Python packages that run code. `hermes skills install sumitjadhav1703/Evidence-Atlas/skills/evidence-atlas` is documented, but it failed with `Could not download` in a disposable profile without GitHub credentials.
- **Use:** describe the task. `hermes skills list` shows both skills.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills) and [Plugins](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins).

## Qwen Code

- **Install:** `qwen extensions install https://github.com/sumitjadhav1703/Evidence-Atlas:evidence-atlas`. Qwen Code reads the repository's marketplace, installs the `evidence-atlas` extension and lists both skills. Without the extension, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Qwen Code reads. Qwen Code reads `allowedTools`, not the skills' `allowed-tools`, so the skills pre-approve no commands there.
- **Use:** describe the task, or type `/skills`.
- **Update:** `qwen extensions update evidence-atlas`.
- **Remove:** `qwen extensions uninstall evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Skills](https://qwenlm.github.io/qwen-code-docs/en/users/features/skills/) and [Extensions](https://qwenlm.github.io/qwen-code-docs/en/users/extension/introduction/).

## Factory Droid

- **Install:** `droid plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `droid plugin install evidence-atlas@Evidence-Atlas --scope user`. Droid names the marketplace after the repository, so the plugin ID ends in `@Evidence-Atlas`. It reads the `.claude-plugin` marketplace and plugin files. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Droid reads as personal skills.
- **Use:** run `/skills`, or describe the task.
- **Update:** `droid plugin marketplace update Evidence-Atlas`, then `droid plugin update evidence-atlas@Evidence-Atlas --scope user`.
- **Remove:** `droid plugin uninstall evidence-atlas@Evidence-Atlas --scope user`, then `droid plugin marketplace remove Evidence-Atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://docs.factory.com/harness/plugins) and [Skills](https://docs.factory.com/cli/configuration/skills).

## OpenCode

- **Install:** `eatlas setup --yes` writes the skills to `~/.config/opencode/skills` when a `~/.config/opencode` folder exists or `opencode` is on `PATH`. OpenCode also reads `~/.claude/skills` and `~/.agents/skills`, and lists each skill once. There is no plugin: OpenCode plugins can add skills only through JavaScript or TypeScript code that runs inside OpenCode.
- **Use:** mention `@evidence-atlas` or `@eatlas-research` in your prompt.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Agent Skills](https://opencode.ai/docs/skills/) and [Plugins](https://opencode.ai/docs/plugins/).

## Amp

- **Install:** `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Amp reads, and Amp lists each skill once. Amp also documents `amp skill add <repository>` for skills from a repository; it was not run. There is no plugin: Amp plugins add skills only through TypeScript or JavaScript code that calls `amp.registerSkill`.
- **Use:** describe the task. `amp skills list` shows both skills.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://ampcode.com/docs/customize/skills) and [Plugins](https://ampcode.com/docs/customize/plugins).

## Grok Build (formerly Cursor)

Cursor is now Grok Build, and the Cursor documentation redirects to docs.grok.com.

- **Install:** an admin adds the repository as a team marketplace (Dashboard, **Plugins & MCPs**, **New marketplace**, **Import from a repository**) with `https://github.com/sumitjadhav1703/Evidence-Atlas`, then users install `evidence-atlas` from it. Grok Build reads the catalog from `.cursor-plugin/marketplace.json` and the plugin from the root `plugin.json`. Without the plugin, `eatlas setup --yes` writes the skills to `~/.cursor/skills` when a `~/.cursor` folder exists or `cursor`, `cursor-agent` or `grok` is on `PATH`. The Agents Window reads `~/.cursor/skills` and `~/.agents/skills`, and the terminal app `grok` reads `~/.grok/skills` and `~/.agents/skills`.
- **Use:** type `/` in Agent chat and pick `evidence-atlas` or `eatlas-research`.
- **Update:** refresh the marketplace in the dashboard.
- **Remove:** uninstall the plugin where you installed it. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Plugins](https://docs.grok.com/build/agents-window/plugins) and [Skills](https://docs.grok.com/build/agents-window/skills).

## Kiro

- **Install:** in Kiro IDE, open the Powers panel, choose **Add Custom Power**, then **Import power from a repository URL**, and enter `https://github.com/sumitjadhav1703/Evidence-Atlas`. Kiro reads the Agent Plugins manifest `plugin.json` at the repository root. In Kiro CLI 2.25 or later, clone the repository and run `kiro-cli powers install ./Evidence-Atlas`, or `/powers install ./Evidence-Atlas` in a session. Without the power, `eatlas setup --yes` writes the skills to `~/.kiro/skills`, which the IDE and CLI share, when a `~/.kiro` folder exists or `kiro` or `kiro-cli` is on `PATH`. Kiro CLI 3.7.1 or later also reads `~/.agents/skills`, and the `~/.kiro/skills` copy wins.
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

## Mistral Vibe

- **Install:** clone the repository to `~/.vibe/plugins/evidence-atlas`. Vibe loads Agent Plugins from that folder, and the root `plugin.json` uses the schema Vibe expects. Vibe has no install command. Without the plugin, `eatlas setup --yes` writes the skills to `~/.agents/skills`, which Vibe reads.
- **Use:** describe the task, or type `/skills`.
- **Update:** `git -C ~/.vibe/plugins/evidence-atlas pull`.
- **Remove:** delete `~/.vibe/plugins/evidence-atlas`. For the setup copy, run `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.mistral.ai/vibe/code/cli/skills) and [Plugins](https://docs.mistral.ai/vibe/code/cli/plugins).

## Cline

- **Install:** `eatlas setup --yes` writes the skills to `~/.cline/skills` when a `~/.cline` folder exists or `cline` is on `PATH`. There is no plugin: Cline plugins are TypeScript or JavaScript modules that add tools and hooks to the Cline CLI and SDK, and the VS Code and JetBrains extensions do not load them. Cline 3.0.76's `cline skill list` runs `npx add-skill`, which downloads another package, so it was not used to check the install.
- **Use:** type `/` in chat and pick a skill, or manage them in the Skills tab.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.cline.bot/customization/skills) and [Plugins](https://docs.cline.bot/customization/plugins).

## Letta Code

- **Install:** `eatlas setup --yes` writes the skills to `~/.letta/skills` when a `~/.letta` folder exists or `letta` is on `PATH`. Letta Code does not document `~/.agents/skills`. There is no plugin.
- **Use:** describe the task.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.letta.com/letta-code/skills).

## Qoder

- **Install:** `eatlas setup --yes` writes the skills to `~/.qoder/skills` when a `~/.qoder` folder exists or `qodercli` is on `PATH`. Qoder does not document `~/.agents/skills`. There is no plugin.
- **Use:** type `/skills`, or describe the task.
- **Update:** `uv tool upgrade evidence-atlas`, then `eatlas setup --yes`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Skills](https://docs.qoder.com/cli/Skills).

## Roo Code

- **Install:** not available. The Roo Code extension shut down on May 15, 2026, according to its documentation site. The site suggests Cline or ZooCode, a community fork, instead.
- **Update:** not available.
- **Remove:** if you used `eatlas setup` for other agents, `eatlas uninstall` still removes those copies.
- **Docs:** [Roo Code documentation](https://roocodeinc.github.io/Roo-Code/).

## Remove everything

`eatlas uninstall` shows what it would remove and changes nothing. `eatlas uninstall --yes` removes the skill files setup wrote, unless you edited them, and Evidence Atlas's own settings and cache. It lists every file it keeps and why. `eatlas uninstall --purge --yes` also removes saved evidence packs, backups and quarantined data, and lists them before deleting. Remove each plugin with the agent's own command above, then remove the CLI with `uv tool uninstall evidence-atlas`.
