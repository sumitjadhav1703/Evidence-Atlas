# Wave 4 · Task 4.2b · Skills, plugin manifests and launcher parity

Branch `fix/wave4-task2b-skills`, from `main` at `f609af6`. Findings L8 and L9 and audit section 9.C items 1 to 3 from the [audit](../audit/evidence-atlas-audit.md). The MCP server (task 4.2a) is a separate branch; this branch adds no MCP manifest and no hook.

Environment: macOS 27.2.1 arm64, CPython 3.13.14 (locked `.venv`), uv 0.12.5, Click 8.5.1, Claude Code 2.1.332 (`claude plugin validate`), Antigravity CLI 1.5.19 (`agy plugin validate`). PowerShell is not installed on this machine, so the PowerShell launcher tests were skipped here; they run on the CI lanes that have `pwsh` or Windows PowerShell.

## Baseline

On `f609af6`, the offline suite gave 1599 passed and 14 skipped. The loopback suite gave 5 passed.

## Host documentation checked (2026-12-01)

- Claude Code [skills](https://code.claude.com/docs/en/skills#pre-approve-tools-for-a-skill): `allowed-tools` pre-approves the listed tools for the turn that invokes the skill. It does not restrict which tools exist, and the grant clears with the user's next message. It accepts a space-separated string. [Permissions](https://code.claude.com/docs/en/permissions#wildcard-patterns): `Bash(git log *)` matches `git log` and `git log …`, and a rule never approves a compound command such as `a && b` unless each part is allowed. [Tools reference](https://code.claude.com/docs/en/tools-reference): `Read` needs no permission; `Bash`, `Write`, `WebFetch` and `WebSearch` do. So `allowed-tools: Read` pre-approved nothing.
- Codex [Package your plugin](https://developers.openai.com/codex/plugins/build#marketplace-metadata): every marketplace entry must include `policy.installation`, `policy.authentication` and `category`. The documented examples use `"authentication": "ON_INSTALL"`, and the page says `policy.authentication` decides whether authentication happens on install or on first use. The value in `.agents/plugins/marketplace.json` is therefore valid and was left unchanged.
- Codex [Build skills](https://learn.chatgpt.com/docs/build-skills): `agents/openai.yaml` holds `interface` (`display_name`, `short_description`, `default_prompt`, …) and `policy.allow_implicit_invocation` (default true).
- Antigravity [Build plugins](https://antigravity.google/docs/build-plugins): `suggestedPrompts` is a documented `string[]` with at most 3 items, each with non-space text. It was already in `ANTIGRAVITY_KEYS` in `tests/test_agent_plugins.py`.

## Decision for 9.C.1 (`allowed-tools`)

Both skills now pre-approve only offline commands. Everything that fetches, writes a pack or export, or changes the profile still goes through the host's normal permission prompt.

| Skill | `allowed-tools` |
| --- | --- |
| `evidence-atlas` | `Read Bash(eatlas --version) Bash(eatlas version *) Bash(eatlas schema *) Bash(eatlas read *) Bash(eatlas show *) Bash(eatlas check *) Bash(eatlas cite *)` |
| `eatlas-research` | the same, plus `WebSearch` and `Bash(eatlas collect --dry-run *)` |

Reasons:

- `Bash(eatlas *)`, the audit's suggestion, would pre-approve `collect`, URL `capture`, `export`, `setup`, `doctor --fix` and `uninstall --purge --yes` while untrusted captured text is in context. A prompt injection could then fetch an attacker's URL or delete saved evidence without a prompt. The listed commands only read a pack or a report and print to stdout. That is no more than `Read` already allows.
- In Claude Code the grant lasts only for the invoking turn. In `eatlas-research`, that turn searches, writes `seeds.json`, runs the dry run and presents the plan. The real `collect` happens after the user approves, in a later turn, so it prompts in any case. Pre-approving it would only matter before approval, which is when it must not run.
- `Write` is not pre-approved. Search snippets are untrusted, and a pre-approved `Write` could overwrite any file without a prompt. The report and `seeds.json` writes prompt once or follow the user's edit mode.
- The launchers (`sh scripts/run.sh`, `powershell … run.ps1`) and `python -m evidence_atlas` are not pre-approved, because a launcher grant would cover every subcommand.
- Each skill body states this gate in one sentence (`` `allowed-tools` pre-approves only … still ask the host for approval``).

## Test updates

No existing test asserted the `allowed-tools` value. `tests/test_m4_skill_scan.py` builds synthetic skills and checks only the scanner's `name`, `description` and body rules. `tests/test_agent_plugins.py` checks manifests and the plugin folder, not frontmatter. Neither file needed a change for 9.C.1. The intentional test updates are:

- `tests/test_agent_plugins.py::test_the_antigravity_manifest_uses_only_documented_keys` now also requires `suggestedPrompts`: 1 to 3 non-blank strings without angle brackets. This adds checks and loosens nothing.
- New `tests/test_agent_plugins.py::test_every_manifest_carries_the_same_publisher_metadata`: `author`, `homepage`, `repository`, `license` and `keywords` are equal in all four manifests and in the Cursor marketplace entry.
- `tests/test_m5_launchers.py` and the new `tests/test_m14_skills.py` only add tests. `ACTIVE_KEYS` and `ACTIVE_FILES` are unchanged, and the plugin still has none of those keys or files.

## Regressions first

All new tests were run on unmodified skills, launchers and manifests first. For the launchers that was `f609af6`. For the skills and manifests it was commit `0e92710`, the launcher fix, which does not touch them.

| Finding | Test | Observed failure before the fix |
| --- | --- | --- |
| L9 | `test_l9_a_failing_uv_tool_dir_is_not_used` | uv printed a directory and exited 1. `run.sh` still ran that directory's `eatlas` (`uv-bin --version`, exit 0, expected `CLI_MISSING` exit 5). |
| L9 | `test_l9_a_failing_uv_falls_through_to_the_default_location` | `'uv-bin --version' == 'default --version'` failed: the failed uv answer won over `~/.local/bin`. |
| L9 | `test_l9_run_sh_checks_the_uv_exit_status_structurally` (runs on Windows too) | `run.sh` assigned `bin=$(uv tool dir --bin …)` without checking its status. |
| L8 | `test_l8_run_ps1_trims_bin_before_testing_it` | `$Bin = … [string]$Output[0] …` had no `.Trim()`, so a whitespace answer passed the `-and $Bin` test before `Join-Path $Bin.Trim()` made it empty. |
| L8 | `test_l8_run_ps1_uses_only_eatlas_exe_on_windows` | `$Names = @('eatlas.exe', 'eatlas')` tried an extensionless `eatlas` on Windows. |
| 9.C.1 | `test_allowed_tools_pre_approve_only_offline_commands[both]` | `{'Read'}` instead of the offline set. |
| 9.C.1 | `test_skill_body_explains_the_approval_gate[both]` | No statement of the approval gate. |
| 9.C.2 | `test_exit_code_table_lists_every_cli_exit_code[both]` | `evidence-atlas` listed `0, 2, 3, 4, 5, 6` (no 1). `eatlas-research` had no table. |
| 9.C.2 | `test_both_skills_name_the_launchers_relative_to_the_skill_directory[both]` | `evidence-atlas` did not say the paths are relative to the skill directory. `eatlas-research` had no launcher fallback. |
| 9.C.2 | `test_both_skills_cover_cite_fuzzy_and_stdin_check[both]` | No `--fuzzy`, no `check -`, and `eatlas-research` had no `cite` or `display_text`. |
| 9.C.2 | `test_research_previews_with_dry_run_before_collecting` | `ValueError: substring not found`: the dry run was only mentioned in prose, not as a command before `collect`. |
| 9.C.2 | `test_research_links_resolve_to_shared_references` | No link to the error or pack-field references. |
| 9.C.2 | `test_schema_reference_binds_the_cursor_to_evidence_selectors_and_mode` | `references/schema.md` did not say what the cursor is bound to (evidence hash, selectors, `raw`/`escaped` mode) or that the budget is UTF-8 bytes. |
| 9.C.2 | `test_error_reference_table_equals_the_cli_error_codes` | `references/errors.md` had no table (`[] == [('INVALID_ARGUMENTS', …), …]`). |
| 9.C.2 | `test_error_reference_covers_the_envelope_and_the_launcher_error` | No `CLI_MISSING`. |
| 9.C.2 | `test_uv_missing_guidance_shows_the_install_page_and_runs_nothing` | No `UV_MISSING` guidance line. |
| 9.C.3 | `test_both_skills_ship_matching_codex_metadata`, `test_skill_agents_folders_hold_only_codex_metadata` | `skills/evidence-atlas/agents/openai.yaml` did not exist. |
| 9.C.3 | `test_the_antigravity_manifest_uses_only_documented_keys` | `KeyError: 'suggestedPrompts'`. |
| 9.C.3 | `test_every_manifest_carries_the_same_publisher_metadata` | The Agent Plugins manifest had no `homepage`. The Claude Code manifest lacked `homepage`, `repository` and `keywords`, and the Codex manifest lacked every publisher field. |

Totals before the fix: `tests/test_m5_launchers.py` 5 failed, 10 passed, 7 skipped. `tests/test_m14_skills.py` with `tests/test_agent_plugins.py` 20 failed, 24 passed.

These passed before the fix and stay as guards (not reproduced):

- `test_l9_blank_uv_output_never_resolves_to_a_root_eatlas["", "\n", "   \n"]`: `run.sh` already required a non-empty `$bin`, so blank output never resolved to `/eatlas`. Only the ignored exit status (above) reproduced L9.
- `test_l8_whitespace_uv_bin_is_not_a_path` (3 cases), `test_l8_a_failing_uv_tool_dir_is_not_used_by_powershell` and `test_l8_windows_never_runs_an_extensionless_eatlas`: skipped here (no PowerShell). The structural L8 tests above cover the same lines on every OS.
- `test_allowed_tools_never_grant_network_writes_or_launchers[both]`, `test_no_skill_file_pipes_a_download_into_a_shell[…]` (9 files), `test_skills_stay_concise[both]`, `test_codex_marketplace_policy_uses_documented_values`, `test_uninstall_names_the_documented_claude_code_removal` and `test_roadmap_counts_match_setup_and_the_agents_page`.

## Changes

- `scripts/run.sh` (L9): uses `uv tool dir --bin` only when the command succeeds and prints a directory that holds an executable `eatlas`. Otherwise it falls through to `XDG_BIN_HOME` and `~/.local/bin`.
- `scripts/run.ps1` (L8): picks one name, `eatlas.exe` on Windows (`[System.Environment]::OSVersion.Platform -eq 'Win32NT'`, which also works in Windows PowerShell 5.1) and `eatlas` elsewhere, and uses it for `Get-Command`, the uv bin folder and the default folders. `$Bin` and `XDG_BIN_HOME` are trimmed before they are tested. The launchers still make no network call and print `CLI_MISSING` with exit 5.
- `evidence-atlas/SKILL.md`: offline `allowed-tools` and the gate sentence. Launcher paths are stated as relative to the skill directory. Adds a uv install page link for a missing uv, `check -`, `--fuzzy`, the `text` and `display_text` fields, the `export` output rules after task 4.1, and exit 1 in the table.
- `eatlas-research/SKILL.md`: the same gate, the launcher fallback through `../evidence-atlas/scripts/run.*` and `python -m evidence_atlas`, the uv install page, and `collect --dry-run` as a command before the real `collect`. Also adds `show`, `display_text`, `check -`, `cite`, `--fuzzy`, the 0 to 6 exit table, and links to the shared `errors.md` and `schema.md`. 4,717 bytes, compared with 4,392 for `evidence-atlas`.
- `references/schema.md`: the cursor is bound to the SHA-256 of `evidence.json`, `--source`, `--block` and the `raw` or `escaped` mode, and fails with `INVALID_CURSOR` otherwise. `--max-tokens` is not part of the cursor. The budget counts UTF-8 bytes.
- `references/errors.md`: the envelope and its terminal rule, guidance for each code family, the `UV_MISSING` rule (do not run `next_action`; show <https://docs.astral.sh/uv/getting-started/installation/>), `CLI_MISSING`, and a 28-row table generated from `eatlas schema cli` and compared with it by a test. It was generated with `HOME="$(mktemp -d)" uv run --locked eatlas schema cli` and a short Python formatter: `| \`CODE\` | exits | meaning |`.
- `eatlas-research/references/workflow.md`: one paragraph on the dry run.
- New `evidence-atlas/agents/openai.yaml`, mirroring the research skill's file with `allow_implicit_invocation: true`, because Claude Code may also load this skill on its own.
- Manifests: all four `plugin.json` files and the Cursor catalog entry carry the same `author`, `homepage`, `repository`, `license` and `keywords`. The version stays `0.1.0`, equal to `pyproject.toml`. `.antigravity-plugin/plugin.json` gains three `suggestedPrompts`.
- `docs/agents.md`: one paragraph on the approval gate and the launcher fallback, the Codex `openai.yaml` behavior, and the Antigravity starter prompts.

Checked and left unchanged:

- `"authentication": "ON_INSTALL"` is the documented Codex form (see above).
- `uninstall.PLUGIN_STEP` names `/plugin uninstall evidence-atlas@evidence-atlas`, which is the Claude Code command in `docs/agents.md`.
- The `docs/roadmap.md` counts are correct: eight setup agents (`_AGENT_ROOTS`), 13 agents in `docs/agents.md`, and three marketplace folders. A test now guards them.

## Gates (worktree root, final commit)

| Gate | Result |
| --- | --- |
| `uv lock --check` | OK |
| `uv run --locked ruff check .`, `ruff format --check .` | passed, 152 files formatted |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py -p no:cacheprovider` | 1644 passed, 19 skipped (baseline 1599 and 14; the 5 new skips are PowerShell tests) |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | 17 files, 0 findings, PASS |
| `uv run --locked python tools/determinism_manifest.py` | 24 cases, SHA-256 `2b4a025f…3b32`, byte-identical to the same run on an `origin/main` export |
| `uv build` and `python3 tools/check_artifacts.py` | PASS. The wheel's `_bundled_skill` has the same 10 files and bytes as `plugins/evidence-atlas/skills` |
| `skill_scan.py --installed` in a fresh venv with the built wheel | 27 files, 0 findings, PASS |
| `git diff --check` | clean |
| `claude plugin validate .` and `./plugins/evidence-atlas` | passed. The only warning is the known `ICON_MISSING` |
| `agy plugin validate ./plugins/evidence-atlas` | passed with the same warning as `main` (`plugin.json` shadowed by `.antigravity-plugin/plugin.json`) and no new one. It reports `skills 2 · agents 0`, so the skill-level `agents/openai.yaml` is not read as an Antigravity agent |

## Not tested

- The PowerShell launcher, both behaviorally and on Windows, because no PowerShell is installed here. CI runs the 5 PowerShell tests.
- End-to-end skill use in any host. Whether Claude Code applies the new `allowed-tools` grants was checked against its documentation only.
- Codex handling of the new `openai.yaml` and of the extra `.codex-plugin/plugin.json` fields (`codex` was not run).

## Independent review fixes (2026-12-01)

The independent review is in `semantic-review/2026-12-01-pr-wave4-task2b-skills.md`, outside the repository. It requested changes for one blocking item:

- **Blocking: exit 5 row.** Both skills said "Follow `next_action` or run `eatlas doctor --json`". On a machine without uv, `doctor --json` returns the uv installer piped into a shell as `next_action`, which contradicts "Never run an installer yourself". The new regression `test_exit_5_row_never_follows_next_action_unconditionally[both]` failed first with `AssertionError: Follow \`next_action\` or run \`eatlas doctor --json\`.` The row now runs `doctor --json`, runs a `next_action` only if it stays within the user's request and installs nothing, and sends `UV_MISSING` to the uv installation page.
- **Non-blocking, fixed:**
  - Both launchers' `CLI_MISSING` object now carries `"details":null`, matching the CLI envelope in `references/errors.md`. `test_a_non_executable_candidate_is_skipped` failed first with `KeyError: 'details'`.
  - The Antigravity starter prompt now begins `/eatlas-research`, because the skill sets `disable-model-invocation: true`.
- **Non-blocking, kept:** on Windows, `run.ps1` looks up only `eatlas.exe` on PATH, so an `eatlas.cmd` shim is not found. uv tool installs `eatlas.exe`, and `test_l8_run_ps1_uses_only_eatlas_exe_on_windows` pins this choice.
- **Non-blocking, deferred:**
  - The stale `docs/cli-and-mcp.md` "Planned" bullet and the `docs/todo.md` rows move to the final docs pass, so this PR doesn't conflict with task 4.2a's edits to those files.
  - The second review left the Antigravity prompt-loading behavior untested (`agy` was not run).

Gates after the fixes: ruff check and ruff format clean, offline suite 1646 passed and 19 skipped, `skill_scan` PASS, and `git diff --check` clean.
