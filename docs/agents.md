# Connect Evidence Atlas to your coding agent

Evidence Atlas ships two skills. `evidence-atlas` captures sources, checks citations and exports packs, and the agent may load it on its own. `eatlas-research` collects web sources for a topic and runs only when you ask for it. Both skills call the `eatlas` CLI, so install the CLI first:

```text
uv tool install evidence-atlas
```

Then add the skills to your agents in one step. `eatlas setup` copies both skills into each agent folder it finds in your home directory, and always into the Claude Code and Codex folders. It records every file it writes, so `eatlas uninstall` can remove exactly those files later.

```text
eatlas setup --dry-run
eatlas setup --yes
```

Each section below gives the folder setup uses, how to call the skills, how to remove them, and the agent's own documentation. The folders were checked against each agent's documentation on 2026-11-29. Agents marked "Documented, untested" in the [README](https://github.com/sumitjadhav1703/Evidence-Atlas/blob/main/README.md#supported-agents) have not been run with these skills. The checks that were run are recorded in [docs/evidence/production.md](evidence/production.md).

Several agents also read the shared `~/.agents/skills` folder or `~/.claude/skills`, and setup always fills both. Those agents can list each skill twice. The copies are identical, and each agent's documentation explains which copy it loads.

## Claude Code

- **Install as a plugin:** in Claude Code, run `/plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `/plugin install evidence-atlas@evidence-atlas`. Plugin skills are named `evidence-atlas:evidence-atlas` and `evidence-atlas:eatlas-research`.
- **Or install with setup:** `eatlas setup --yes` writes the skills to `~/.claude/skills`. Use the plugin or setup, not both, so the skills are listed once.
- **Use:** type `/evidence-atlas` or `/eatlas-research <topic>`. With the plugin, type `/evidence-atlas:eatlas-research <topic>`.
- **Remove:** `/plugin uninstall evidence-atlas@evidence-atlas` and `/plugin marketplace remove evidence-atlas` for the plugin. Claude Code keeps an inactive copy under `~/.claude/plugins/cache/evidence-atlas`, which you can delete by hand. Run `eatlas uninstall --yes` for the setup copy.
- **Docs:** [Extend Claude with skills](https://code.claude.com/docs/en/skills).

## Codex

- **Install as a plugin:** `codex plugin marketplace add sumitjadhav1703/Evidence-Atlas`, then `codex plugin add evidence-atlas@evidence-atlas`.
- **Or install with setup:** `eatlas setup --yes` writes the skills to `~/.agents/skills`, the user folder Codex reads.
- **Use:** run `/skills`, or type `$evidence-atlas` or `$eatlas-research` in the prompt.
- **Remove:** `codex plugin remove evidence-atlas@evidence-atlas`, then `codex plugin marketplace remove evidence-atlas` to delete the cloned marketplace. Run `eatlas uninstall --yes` for the setup copy.
- **Docs:** [Build skills](https://learn.chatgpt.com/docs/build-skills).

## Cursor

- **Install:** `eatlas setup --yes` writes the skills to `~/.cursor/skills` when a `~/.cursor` folder exists or `cursor` or `cursor-agent` is on `PATH`.
- **Use:** type `/` in Agent chat and pick `evidence-atlas` or `eatlas-research`. Installed skills are listed under **Customize**, then **Skills**.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Agent Skills](https://cursor.com/docs/skills).

## Gemini CLI

- **Install:** `eatlas setup --yes` writes the skills to `~/.gemini/skills` when a `~/.gemini` folder exists or `gemini` is on `PATH`.
- **Use:** ask for the skill by name. Gemini CLI asks for your consent before it activates a skill. Run `/skills list` to check that both are found, and `/skills reload` after installing.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Agent Skills](https://geminicli.com/docs/cli/skills/).

## Copilot CLI

- **Install:** `eatlas setup --yes` writes the skills to `~/.copilot/skills` when a `~/.copilot` folder exists or `copilot` is on `PATH`.
- **Use:** include `/evidence-atlas` or `/eatlas-research` in your prompt. Run `/skills reload` in an open session, then `/skills list`.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Adding agent skills for GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills).

## OpenCode

- **Install:** `eatlas setup --yes` writes the skills to `~/.config/opencode/skills` when a `~/.config/opencode` folder exists or `opencode` is on `PATH`.
- **Use:** mention `@evidence-atlas` or `@eatlas-research` in your prompt.
- **Remove:** `eatlas uninstall --yes`.
- **Docs:** [Agent Skills](https://opencode.ai/docs/skills/).

## Remove everything

`eatlas uninstall` shows what it would remove and changes nothing. `eatlas uninstall --yes` removes the skill files setup wrote, unless you edited them, and Evidence Atlas's own settings and cache. It lists every file it keeps and why. `eatlas uninstall --purge --yes` also removes saved evidence packs, backups and quarantined data, and lists them before deleting. Remove plugins with the agent's own command above, then remove the CLI with `uv tool uninstall evidence-atlas`.
