# Agent compatibility re-check and new agents

Branch `feat/agent-compat`, from `main` at `adf9224`, 2026-12-05. macOS 27.2.1 arm64, uv 0.13.12, uv-managed CPython 3.13.14, Node v24.23.0, Claude Code 2.1.335, Codex CLI 0.173.0 and Antigravity CLI 1.5.23 from the local install.

## Why

The owner asked for every agent claim to be re-checked and for more agents, by name Hermes Agent and OpenClaw. Official docs were read again on 2026-12-05. They showed four changes:

- Cursor is now Grok Build, and its docs moved to docs.grok.com.
- Antigravity CLI installs plugins from a GitHub URL.
- OpenCode and Amp plugins add skills only through code.
- Goose reads a root Agent Plugins `plugin.json`, which the repository has had since the root layout change.

The GitHub Copilot CLI and Factory Droid plugins had not been run on the root layout.

## Installs

Every agent CLI that was not already on this Mac went into a temporary folder. Each run used a new temporary home with no credentials. No agent was signed in, and no model session was started.

| CLI | Version | Source and check |
| --- | --- | --- |
| GitHub Copilot CLI | 1.0.121 | npm `@github/copilot`, integrity `sha512-nvgRx4Er…HD5aPw==` |
| Factory Droid | 1.28.0 | npm `@factory/cli`, integrity `sha512-7j037KcG…VQbTdQ==` |
| Gemini CLI | 0.72.0 | npm `@google/gemini-cli`, integrity `sha512-xPmxRGr5…/yl5ww==` |
| Qwen Code | 0.29.4 | npm `@qwen-code/qwen-code`, integrity `sha512-lwBlF8c7…GgHvg==` |
| OpenCode | 1.19.6 | npm `opencode-ai` with its `opencode-darwin-arm64` binary, integrity `sha512-x0yTvlq3…uGwA==` |
| Amp | 0.0.1796457636-g5feeb5 | npm `@sourcegraph/amp`, which now depends on `@ampcode/cli`; integrity `sha512-9848ZFp+…G0WA==` |
| Cline | 3.0.76 | npm `cline`, integrity `sha512-gDi+WV2r…7MLAaQ==` |
| Letta Code | 0.34.90 | npm `@letta-ai/letta-code`, integrity `sha512-lYjXwzJv…BhkBUA==` |
| OpenClaw | 2026.12.3 | npm `openclaw`, integrity `sha512-ZEgIm5Bg…N3DTgA==` |
| Goose | 1.61.1 | `goose-aarch64-apple-darwin.tar.gz` from the `aaif-goose/goose` release, SHA-256 `e9e69750…a373f6c8`, equal to the published digest |
| Hermes Agent | 0.23.6 | tag `v0.23.6` of `NousResearch/hermes-agent` (commit `a6d60eda`), installed with its own `uv.lock` |

- npm installs ran with `--ignore-scripts`.
- The OpenCode and Amp entry points need a postinstall step that only links the platform binary. That step was read, and the binary was linked by hand instead.
- OpenClaw ran without its postinstall script.
- One early Hermes run did not get the temporary home and created a default `~/.hermes` state folder in the real home, with an empty `skills/` folder. It was found during cleanup and moved to the Trash. No skill folder in the real home changed.
- Hermes publishes no release files, so the tag commit stands in for a checksum. Installing the package from git without its lock file failed on conflicting `pillow` pins.

## Code changes

- **`gemini-extension.json`:** new, at the repository root. It holds only name, version, description and the shared publisher fields. Gemini CLI and Qwen Code install it as an extension.
  - `tests/test_agent_plugins.py` adds it to `MANIFESTS` and adds `contextFileName` to the forbidden keys.
  - `tools/skill_scan.py` scans it.
  - The Antigravity validator reports no new warning.
- **`src/evidence_atlas/setup.py`:** setup also fills three folders, each when the folder exists or the agent's CLI is on `PATH`:
  - `~/.hermes/skills` (`hermes`)
  - `~/.letta/skills` (`letta`)
  - `~/.qoder/skills` (`qodercli`)

  These agents do not document `~/.agents/skills`. `grok` now counts as Cursor, and `agy` as Gemini. `tests/test_setup_agents.py` failed for all 8 new cases before the change: 3 folders and 5 CLI names.
- **`tests/test_agent_hosts.py`:** 9 new host checks. Every listing check after `eatlas setup --yes` also asserts that each skill is listed once, because setup writes both `~/.claude/skills` and `~/.agents/skills`.

## Host checks

`EATLAS_HOST_TESTS=1 EATLAS_HOST_PATH=<temporary bins> uv run --locked pytest -q -W error tests/test_agent_hosts.py`: 16 passed. Each row is one of those tests, or one manual run where the row says so.

| Harness | Kind | Version | Check | Result |
| --- | --- | --- | --- | --- |
| Claude Code | Plugin | 2.1.335 | `claude plugin validate`, marketplace add from the checkout, install, list, uninstall | PASS |
| Codex | Plugin | 0.173.0 | Marketplace add from the checkout, `plugin add` with both `SKILL.md` files in the cache, remove | PASS |
| GitHub Copilot CLI | Plugin | 1.0.121 | Root layout: marketplace add from a copy, install reported `Installed 2 skills`, `copilot skill list` showed both, uninstall. By hand: `copilot plugin install sumitjadhav1703/Evidence-Atlas` from GitHub installed 2 skills, with a warning that direct installs are deprecated | PASS |
| GitHub Copilot CLI | Skills | 1.0.121 | `eatlas setup --yes`, then `copilot skill list` showed each skill once under Personal skills | PASS |
| Gemini CLI | Plugin | 0.72.0 | `gemini extensions install <copy> --consent`, answering the folder-trust prompt; `extensions list` showed both skills; uninstall left no `SKILL.md` | PASS |
| Gemini CLI | Skills | 0.72.0 | `eatlas setup --yes`, then `gemini skills list` showed each skill once; it reported a conflict between `~/.gemini/skills` and `~/.agents/skills` and kept the `~/.agents/skills` copy | PASS |
| Antigravity CLI | Plugin | 1.5.23 | `agy plugin validate --json` with only the known shadowed `plugin.json` warning, install from a copy, list showed both skills enabled, uninstall. By hand: `agy plugin install https://github.com/sumitjadhav1703/Evidence-Atlas` cloned `main` and installed both skills | PASS |
| Goose | Plugin | 1.61.1 | `goose plugin install file://<git copy>` reported `open-plugins plugin 'evidence-atlas'`; `goose skills list` showed `evidence-atlas:evidence-atlas` and `evidence-atlas:eatlas-research` once each. By hand: the same install from `https://github.com/sumitjadhav1703/Evidence-Atlas.git` | PASS |
| Goose | Skills | 1.61.1 | `eatlas setup --yes`, then `goose skills list` showed each skill once | PASS |
| OpenClaw | Plugin | 2026.12.3 | `openclaw plugins install <copy> --force --accept-capabilities`; `plugins inspect` showed `Status: enabled`, `Bundle format: codex`, `Bundle capabilities: skills`. By hand: `openclaw plugins install evidence-atlas --marketplace sumitjadhav1703/Evidence-Atlas --force --accept-capabilities` from GitHub, same result | PASS |
| OpenClaw | Skills | 2026.12.3 | `eatlas setup --yes`, then `openclaw skills list --json` showed each skill once, both eligible | PASS |
| Hermes Agent | Skills | 0.23.6 | With `~/.hermes` present, `eatlas setup --yes`, then `hermes skills list` showed each skill once, enabled | PASS |
| Qwen Code | Plugin | 0.29.4 | `qwen extensions install <copy>:evidence-atlas --consent`; `extensions list` showed the extension with both skills | PASS |
| Factory Droid | Plugin | 1.28.0 | Root layout: marketplace add from a copy, install `--scope user` with both `SKILL.md` files in the cache, uninstall and marketplace remove | PASS |
| OpenCode | Skills | 1.19.6 | `eatlas setup --yes`, then `opencode debug skill` listed each skill once | PASS |
| Amp | Skills | 0.0.1796457636-g5feeb5 | `eatlas setup --yes`, then `amp skills list --json` listed each skill once | PASS |

## Other results

| Check | Result |
| --- | --- |
| `openclaw plugins install git:github.com/sumitjadhav1703/Evidence-Atlas --force --accept-capabilities` | FAIL: `extracted package missing package.json`. The docs use the marketplace form instead |
| `hermes skills install sumitjadhav1703/Evidence-Atlas/skills/evidence-atlas --yes` in a temporary home without GitHub credentials | FAIL: `Could not download`. The docs use `eatlas setup` for Hermes |
| `cline skill list` | Not used: in Cline 3.0.76 it runs `npx add-skill list`, which downloads and runs another package. Cline stays untested |
| `goose plugin` subcommands | `install`, `update` and `import-server` only; the docs tell users to delete `~/.agents/plugins/evidence-atlas` to remove it |
| `openclaw plugins uninstall evidence-atlas --force`, `qwen extensions uninstall evidence-atlas` | Both removed the plugin |
| After the push, `gemini extensions install https://github.com/sumitjadhav1703/Evidence-Atlas --ref feat/agent-compat --consent` | PASS: installed `evidence-atlas (0.1.0)` from git; `extensions list` showed both skills |
| After the push, `qwen extensions install https://github.com/sumitjadhav1703/Evidence-Atlas:evidence-atlas --ref feat/agent-compat --consent` | PASS: installed at commit `c15ac75`; `extensions list` showed both skills. Without `:evidence-atlas` it stops at an interactive plugin picker |
| `amp` run from a folder inside the real home | It found project skills in parent folders of the working directory. The host checks run from a temporary folder |

## Docs changes

- **`docs/agents.md`:** the check date is 2026-12-05, and the status table follows the host checks above.
  - Gemini CLI gets its own row.
  - Cursor becomes "Grok Build (formerly Cursor)".
  - New rows: OpenClaw, Hermes Agent, Qwen Code, Mistral Vibe, Letta Code and Qoder.
  - A short table lists nine more agents that read `~/.agents/skills`.
  - The note about the nested-layout runs is gone.
- **README "Works with" table:** follows the same statuses. The Antigravity block uses the GitHub URL install.
- **`tests/test_distribution_readme.py`:** now checks every "Tested" cell against this note.

## Gates

The commands in `docs/dev/contributor-rules.md`, run on this branch on 2026-12-05:

| Gate | Result |
| --- | --- |
| `uv lock --check` | PASS |
| `uv run --locked ruff check .`, `ruff format --check .` | PASS |
| `uv run --locked pytest -q -W error` | 2047 passed, 28 skipped |
| `python3 tools/check_release_lock.py` | PASS, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS, 0 findings |
| `tools/determinism_manifest.py` | 24 cases written |
| `uv build` and `tools/check_artifacts.py` | PASS |
| `claude plugin validate .` | Passed with the two known warnings: root `CLAUDE.md` is not loaded as plugin context, and the plugin has no icon |
| Host checks, above | 16 passed |
| `eatlas setup --dry-run`, `setup --yes` and `uninstall --yes` in a temporary home with `.hermes`, `.letta` and `.qoder` | Planned and wrote both skills in each new folder; uninstall left them empty |

CI results are on the pull request.

## Not tested here

- **Not run:** Grok Build, Kiro, Devin Desktop, Mistral Vibe, Letta Code, Qoder and the nine agents in the short table. Grok Build, Kiro and Devin install only through `curl | bash` scripts with no published checksum. Letta lists skills only for an agent ID, which needs an account. Mistral Vibe and Qoder list skills only inside a session.
- **GitHub `main`:** the Gemini CLI and Qwen Code installs from a GitHub URL ran only against this branch (see Other results). `main` has no `gemini-extension.json` until this branch merges.
- **Skill discovery from setup:** not checked for Claude Code, Codex, Antigravity, Qwen Code and Factory Droid, which list skills only in a session.
- **Platforms:** Windows and Linux.
