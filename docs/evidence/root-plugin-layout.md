# Root plugin layout and shorter README (roadmap 7.1)

Branch `feat/root-plugin-layout`, stacked on `fix/release-prep` (from `main` at `93faf33`), 2026-12-03. macOS arm64, uv-managed CPython 3.13.14, Claude Code 2.1.332, Codex CLI and Antigravity CLI (`agy`) from the local install.

## What changed

- The repository root is the plugin, as in `obra/superpowers`. `skills/`, `plugin.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json` and `.antigravity-plugin/plugin.json` moved out of `plugins/evidence-atlas/` with `git mv` (100% renames). The three marketplaces point at `./`.
- `pyproject.toml` force-includes `skills` as `evidence_atlas/_bundled_skill`. `setup.py` falls back to `<checkout>/skills`. `tools/skill_scan.py` scans `skills/`, the four manifests and the marketplaces, never the whole repository. `tools/check_artifacts.py` and the CI bundle comparison use the new paths.
- `AGENTS.md` moved to `docs/dev/contributor-rules.md`, and `CLAUDE.md` imports it. ADR 0004 forbids `AGENTS.md` in the plugin folder because some hosts load it into user sessions, and the plugin folder is now the root. ADR 0004 records the change and the cost: a plugin install copies the whole repository (about 3.8 MB).
- The README follows the superpowers order: pitch and recorded demo, How it works, Installation with one block per main harness, The basic workflow, What's inside (now naming `eatlas mcp`), Updating, Uninstall, Security, Evidence and benchmarks, Documentation, Contributing, License. The per-agent table moved to `docs/agents.md`, and the local-wheel steps to `docs/development.md`. All links stay absolute for PyPI.
- `docs/agents.md` install commands use the bare repository for Antigravity (`agy plugin install ./Evidence-Atlas`), Kiro and Devin. Goose and Gemini stay as they were rated: no run has confirmed them on the root layout.

## Commands and results

| Command | Result |
| --- | --- |
| `uv run --locked pytest -q -W error` | 1939 passed, 20 skipped (before the rebase onto the release-prep fixes) |
| `EATLAS_HOST_TESTS=1 uv run --locked pytest -q -W error tests/test_agent_hosts.py` | 3 passed (Claude Code validate, marketplace add, install and remove; Codex install and remove; Antigravity validate, install and remove), 4 skipped (Copilot, Droid, Goose and Gemini not installed) |
| `agy plugin validate --json <clean export>` | manifest `.antigravity-plugin/plugin.json`, skills 2, agents, hooks, MCP servers, rules and sidecars 0; one expected warning that root `plugin.json` is shadowed |
| `agy plugin install <repository checkout with .venv>` | refused: `.venv/bin/python` links outside the folder. A clone has no `.venv`, and the test now installs from a clean copy |
| `claude plugin validate .` | passed; warnings: root `CLAUDE.md` is not loaded as project context (intended, see ADR 0004) and the known missing icon |
| `python3 tools/skill_scan.py --format text` | 17 files, 0 findings, PASS |
| `uv build` then `tools/check_artifacts.py` | PASS |
| Wheel `_bundled_skill` before and after the move | 10 files, byte-identical |

## Not tested here

- Copilot CLI and Factory Droid on the root layout. Their earlier passing runs in [agent-plugins.md](agent-plugins.md) used the nested layout. They read the same `.claude-plugin/marketplace.json` that Claude Code installed from in this run.
- `agy plugin install https://github.com/sumitjadhav1703/Evidence-Atlas` from the URL, Cursor, Kiro, Devin and Goose.

## Review round 1

The independent reviewer approved the code, packaging and gates. The reviewer ran 1943 passed and 20 skipped on `f306808`, compared the wheel's `_bundled_skill` byte for byte with release-prep, and ran `claude plugin validate .`, which passed with the `ICON_MISSING` and root `CLAUDE.md` warnings. One blocker was found: `docs/agents.md` still listed the GitHub Copilot CLI and Factory Droid plugins as Tested, but their only passing runs used the nested layout.

Fixes after the review:

- Both plugin cells are now "Documented, untested", with a note under the table that links the nested-layout runs. `test_every_tested_cell_has_a_recorded_passing_host_check` now accepts those two historical PASS rows by name (`NESTED_LAYOUT_ONLY`).
- `docs/development.md` links the contributor rules instead of AGENTS.md, and documents the expected root `CLAUDE.md` warning from `claude plugin validate .`.
- README: the older CI run is labeled as being from before Python 3.14 support. The contributor command uses `pytest -q -W error`. Double blank lines are removed, and "agent checks above" is reworded now that the table lives in `docs/agents.md`.
- The roadmap names this PR correctly.
