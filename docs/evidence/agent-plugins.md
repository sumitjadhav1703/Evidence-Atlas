# Agent plugins evidence (`feat/agent-plugins`)

This work adds native plugin packages for the agents that have a plugin, extension or marketplace system, and two more setup folders. It ran on `feat/agent-plugins`, branched from `feat/production-readiness` at `82bde2d`. Nothing was merged, uploaded, tagged or released.

Environment: macOS 27.2.1 arm64, CPython 3.13.14, uv 0.12.5, Node v24.14.0, Claude Code 2.1.332, Codex CLI 0.172.0. Other agent CLIs were installed only into temporary folders for these checks:

- `@google/gemini-cli@0.71.1`, `@github/copilot@1.0.117` and `@factory/cli@1.23.0` with `npm install --prefix /tmp/harness`. Gemini CLI 0.70.0 and 0.68.0 went into their own prefixes.
- Goose 1.61.1 from `goose-aarch64-apple-darwin.tar.gz` on its GitHub release, checked against the published SHA-256 `e9e69750…73f6c8`.
- Antigravity CLI 1.5.19 from `agy_cli_mac_arm64.tar.gz` on its GitHub release, checked against the published SHA-256 `4f1603c9…d1ff50`.

Cursor, Kiro, Devin Desktop, OpenCode, Amp and Cline were not installed. Roo Code no longer exists.

## Documentation checked

Each source was read on 2026-11-29.

| Harness | Plugin, extension or marketplace format | Decision | Source |
| --- | --- | --- | --- |
| Claude Code | Plugins and marketplaces | Existing `.claude-plugin` files | <https://code.claude.com/docs/en/skills> |
| Codex | Plugins and marketplaces | Existing `.codex-plugin` and `.agents/plugins` files | <https://learn.chatgpt.com/docs/build-skills> |
| Cursor | Agent Plugins `plugin.json`, Cursor plugins, `.cursor-plugin/marketplace.json` for repository import | New `.cursor-plugin/marketplace.json` | <https://cursor.com/docs/plugins>, <https://cursor.com/docs/reference/plugins> |
| Antigravity CLI (formerly Gemini CLI) | Antigravity plugins: `plugin.json` or `.antigravity-plugin/plugin.json`, `skills/`; `agy plugin install` takes a folder or `plugin@marketplace` | New `.antigravity-plugin/plugin.json` | <https://antigravity.google/docs/plugins>, <https://antigravity.google/docs/build-plugins>, <https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/> |
| Gemini CLI | Extensions: `gemini-extension.json` and `skills/` at the extension root | No package; see below | <https://geminicli.com/docs/extensions/reference/>, <https://geminicli.com/docs/extensions/releasing/> |
| GitHub Copilot CLI | Plugins and marketplaces; reads `.claude-plugin/marketplace.json` and Agent Plugins `plugin.json` | Existing files | <https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference> |
| OpenCode | Plugins are JavaScript or TypeScript packages that add tools, hooks, commands and agents | Skills only | <https://opencode.ai/docs/plugins/>, <https://opencode.ai/docs/build/plugins/> |
| Kiro | Powers accept an Agent Plugins `plugin.json` and install from a repository folder URL | Existing `plugin.json` | <https://kiro.dev/docs/powers/installation>, <https://kiro.dev/docs/skills/> |
| Windsurf (Devin Desktop) | docs.windsurf.com redirects to Devin Desktop, which loads Devin, Claude and Agent Plugins layouts from `owner/repo#path` | Existing `.claude-plugin/plugin.json` | <https://docs.devin.ai/cli/extensibility/plugins/overview>, <https://docs.devin.ai/desktop/cascade/skills> |
| Goose | Plugins: Open Plugins `plugin.json` or `gemini-extension.json` at the root of a git repository | Skills only | <https://goose-docs.ai/docs/guides/context-engineering/plugins> |
| Amp | Plugins are TypeScript or JavaScript modules; `amp plugins add` installs a single file | Skills only | <https://ampcode.com/docs/customize/plugins>, <https://ampcode.com/docs/customize/skills> |
| Cline | Plugins are TypeScript or JavaScript modules for the Cline CLI and SDK | Skills only | <https://docs.cline.bot/customization/plugins>, <https://docs.cline.bot/customization/skills> |
| Roo Code | The extension shut down on May 15, 2026 | Nothing | <https://roocodeinc.github.io/Roo-Code/> |
| Factory Droid | Plugins and marketplaces; falls back to `.claude-plugin/marketplace.json` | Existing files | <https://docs.factory.com/harness/plugins>, <https://docs.factory.com/cli/configuration/skills> |

Global skill folders that setup needed to learn: Kiro reads `~/.kiro/skills` and Cline reads `~/.cline/skills`. Devin Desktop, Goose, Amp, Factory Droid and Antigravity CLI from 1.5.16 also read `~/.agents/skills`, which setup always fills, so they needed no new folder.

### Why there is no Gemini extension and no Goose plugin

Both read the manifest and the `skills/` folder only at the root of the repository they clone. `goose plugin install https://github.com/sumitjadhav1703/Evidence-Atlas.git` failed with `No supported plugin format found`. The skills stay in `plugins/evidence-atlas/skills`, because every other plugin and the wheel use that folder.

A prototype added a root `gemini-extension.json` and a root `skills` symbolic link to `plugins/evidence-atlas/skills` in a temporary clone:

- Goose imported both skills from it.
- Gemini CLI 0.71.1 validated and installed it from a local folder, but its copy turned the link into an absolute link to the source folder. After the source was deleted, Gemini listed no skills. A git install would probably break the same way once its temporary clone is removed; that was not run, because git installs fail in 0.70.0 and 0.71.1.
- Antigravity CLI refuses plugins with links that point outside the plugin, and Windows checkouts often turn links into plain files.

So the prototype was dropped, and a test now fails on any tracked symbolic link. Moving the canonical skills to a root `skills/` folder would make both installs possible. That would change the wheel, the scanner and every manifest, so it is left as a decision for the owner.

Gemini CLI 0.70.0 and 0.71.1 also failed every install from a git URL, including `gemini skills install`, with `Use of "GIT_CONFIG_SYSTEM" is not permitted without enabling allowUnsafeConfigPaths`. The bundled code sets `GIT_CONFIG_SYSTEM` and its own git library then rejects it. Gemini CLI 0.68.0 installed both skills with `gemini skills install https://github.com/sumitjadhav1703/Evidence-Atlas.git --path plugins/evidence-atlas/skills --consent`.

## Changes

- `plugins/evidence-atlas/.antigravity-plugin/plugin.json`: the native Antigravity manifest. Antigravity reads it before the root `plugin.json`, so the plugin loads without the Agent Plugins feature flag.
- `.cursor-plugin/marketplace.json`: the catalog Cursor needs to import the repository.
- `src/evidence_atlas/setup.py`: two setup folders, `~/.kiro/skills` (detected by `~/.kiro`, `kiro` or `kiro-cli`) and `~/.cline/skills` (detected by `~/.cline` or `cline`).
- `tools/skill_scan.py`: also scans `.cursor-plugin`.
- `tests/fixtures/schemas/agent-plugins-1.0.0-plugin.schema.json`: the Agent Plugins schema, copied unchanged under its Apache-2.0 license.
- No manifest declares hooks, MCP servers, commands, agents or rules, and none downloads the CLI. The launchers still print `uv tool install evidence-atlas==0.1.0` when the CLI is missing.

## Tests written first

| Test file | Before the change |
| --- | --- |
| `tests/test_agent_plugins.py` and the new checks in `tests/test_distribution_readme.py` | 9 failed, 17 passed: no Antigravity manifest, no Cursor catalog, scanner root missing, README and agents guide not rewritten. |
| `tests/test_setup_agents.py` | 4 failed, 1 passed: setup had no Kiro or Cline folder. |
| `tests/test_agent_hosts.py` with `EATLAS_HOST_TESTS=1` | 6 passed, 1 failed: the existing packages already worked in Claude Code, Codex, Copilot CLI and Factory Droid, and setup's skills were found by Goose and Gemini CLI. Antigravity loaded the plugin only through the Agent Plugins manifest. |

Two test-harness bugs were fixed during the first host run: Codex needs `CODEX_HOME` to exist, and the scanner module has to be registered in `sys.modules` before it is imported by path.

The drift checks are `test_each_skill_exists_once_in_the_repository` (exactly two `SKILL.md` files are tracked), `test_no_tracked_file_is_a_symbolic_link`, `test_every_marketplace_points_at_the_one_plugin_folder`, `test_every_manifest_agrees_and_adds_no_active_components` (name, version, description and keywords) and `test_the_wheel_bundles_the_same_skill_folder`. `tools/check_artifacts.py` in CI still compares the wheel's bundled skills byte for byte with the source.

## Host checks

Every check used a new temporary home with no inherited credentials, run through `tests/test_agent_hosts.py` or the same commands by hand. No model session was started.

| Harness | Kind | Version | Check | Result |
| --- | --- | --- | --- | --- |
| Claude Code | Plugin | 2.1.332 | `claude plugin validate` on the repository and the plugin folder, marketplace add from the checkout and from GitHub, install, list, `marketplace update`, `plugin update`, uninstall | PASS |
| Codex | Plugin | 0.172.0 | Marketplace add from the checkout and from GitHub, `plugin add` with both `SKILL.md` files in the plugin cache, `marketplace upgrade`, remove, no `SKILL.md` left | PASS |
| GitHub Copilot CLI | Plugin | 1.0.117 | Marketplace add from a local copy and from GitHub, install reported `Installed 2 skills`, `copilot skill list` showed both, `marketplace update`, `plugin update`, uninstall and marketplace remove, no `SKILL.md` left | PASS |
| GitHub Copilot CLI | Skills | 1.0.117 | `eatlas setup --yes`, then `copilot skill list` showed both skills | PASS |
| Factory Droid | Plugin | 1.23.0 | Marketplace add from a local copy and from GitHub, install `--scope user` with both `SKILL.md` files in the cache, `marketplace update`, `plugin update`, uninstall and marketplace remove, no `SKILL.md` left | PASS |
| Antigravity CLI (formerly Gemini CLI) | Plugin | 1.5.19 | `agy plugin validate --json` read `.antigravity-plugin/plugin.json` with 2 skills and only the documented multi-tool warning; install from the folder, list showed both skills enabled, a second install replaced the first, uninstall left no `SKILL.md` | PASS |
| Antigravity CLI (formerly Gemini CLI) | Plugin | 1.5.19 | `agy plugin import claude` after installing the Claude Code plugin in the same home: 2 skills imported | PASS |
| GitHub Copilot CLI | Plugin | 1.0.117 | After the push, from GitHub at this branch: `copilot plugin marketplace add 'sumitjadhav1703/Evidence-Atlas#feat/agent-plugins'`, install reported `Installed 2 skills`, `copilot skill list` showed both | PASS |
| Factory Droid | Plugin | 1.23.0 | After the push, `droid plugin marketplace add 'sumitjadhav1703/Evidence-Atlas#feat/agent-plugins'` registered `Evidence-Atlas@feat-agent-plugins`; install at `ba457c3` put both `SKILL.md` files in the cache | PASS |
| Antigravity CLI (formerly Gemini CLI) | Plugin | 1.5.19 | After the push, `agy plugin validate https://github.com/sumitjadhav1703/Evidence-Atlas/tree/feat/agent-plugins/plugins/evidence-atlas` read `.antigravity-plugin/plugin.json` with 2 skills and only the documented multi-tool warning | PASS |
| Goose | Skills | 1.61.1 | `eatlas setup --yes`, then `goose skills list` showed both skills from `~/.agents/skills` | PASS |
| Goose | Plugin | 1.61.1 | `goose plugin install https://github.com/sumitjadhav1703/Evidence-Atlas.git` | FAIL: `No supported plugin format found` |
| Gemini CLI | Skills | 0.71.1 | `eatlas setup --yes` with `~/.gemini` present, then `gemini skills list` showed both skills from `~/.agents/skills` | PASS |
| Gemini CLI | Skills | 0.68.0 | `gemini skills install … --path plugins/evidence-atlas/skills --consent` installed both skills | PASS |
| Gemini CLI | Skills | 0.70.0 and 0.71.1 | The same command | FAIL: `GIT_CONFIG_SYSTEM` rejected |

## Not tested

- Cursor, Kiro, Devin Desktop, OpenCode, Amp and Cline were not run. Their rows say "Documented, untested", or "Not supported" with the reason.
- Antigravity CLI's discovery of setup's skills in `~/.agents/skills`. `agy` has no command that lists skills without a session.
- Skill discovery from setup in Claude Code and Codex. Neither lists skills without a session.
- The Cursor repository import and the Kiro power import from GitHub, which need their apps.
- Installs from GitHub `main` cover only the files `main` already has. Copilot CLI, Factory Droid and the Antigravity validator were also run against this branch on GitHub. Claude Code and Codex were not, because their files did not change.
- Antigravity CLI cannot install from GitHub in one command: `agy plugin install` accepts a folder or `plugin@marketplace`, and `evidence-atlas@sumitjadhav1703/Evidence-Atlas` was rejected with `install target must be a directory`. One-command install needs a listing in the Antigravity Marketplace, which takes a partner submission.
- Windows and Linux runs of the host checks.
