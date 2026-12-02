# Final docs pass after Waves 1–5

Branch `docs/final-pass-wave4`. It was stacked on task 4.2a (`21e65ab`) and rebased onto `main` after PR #28 merged. Environment: macOS 27.2.1 (arm64), CPython 3.13.14 from `.python-version`, uv 0.12.5.

## What was checked

- **Handbook index and Planned labels:** every page in [docs/README.md](../README.md) was searched for "planned", "not implemented" and "on this branch".
  - The labels for `eatlas mcp`, ADR 0003, the 4.1 error envelope, the paging cache and the 4.2b skill updates were removed, because these items landed.
  - The remaining Planned items now point to the [Waves 6–8 to-do](../roadmap.md#planned-waves-68).
- **CLI reference:** a script loaded `eatlas schema cli --json` and confirmed that every command, option flag and error code appears in [cli-and-mcp.md](../cli-and-mcp.md). Nothing was missing, so the tables were not rewritten.
- **To-do:** [docs/todo.md](../todo.md) was updated from the [audit ledger](audit-ledger.md): 64 fixed, 1 coverage added, 1 not reproduced, 1 deferred, 0 open.
  - Each item in the code and doc mismatch list was checked against the code and closed only where the code or skill shows the fix:
    - `style_scan_capped` in `render.py`;
    - `keep_template` in `pack.py`;
    - the cursor binding in `references/schema.md`;
    - M15, M17 and M22 in the ledger.
  - These stay open: `UV_MISSING` `next_action` in `setup.py`, the doctor cache entries, `fetch.USER_AGENT` and `render_required`.
  - The non-blocking findings from the task 4.2a and 4.2b reviews were added as "Follow-ups from Wave 4".
- **Roadmap:** [docs/roadmap.md](../roadmap.md) gains the Waves 6–8 to-do list, condensed from the original local spec. The earlier "Richer evidence" and "Self-hosted collection" notes were folded into tasks 6.1 and 6.3.
- **New files:**
  - `CLAUDE.md`, for Claude Code. It imports `AGENTS.md` and adds only test-running notes, the architecture map and the docs map.
  - `.gitignore` now ignores `.kiro/`.
- **Not re-verified:** the Mermaid diagrams in `architecture.md` and `data-flow.md` were not redrawn. Task 4.2a already added the MCP module and flow to them.

## Gates

| Command | Result |
| --- | --- |
| `uv lock --check` | OK |
| `uv run --locked ruff check .` and `ruff format --check .` | clean |
| `uv run --locked pytest -q -W error --ignore=tests/test_m2_collect.py` | 1676 passed, 19 skipped |
| `uv run --locked pytest -q -W error tests/test_m2_collect.py` | 5 passed |
| `python3 tools/check_release_lock.py` | OK, 36 pins |
| `python3 tools/skill_scan.py --format text` | PASS |
| `git diff --check` | clean |

The 19 skips are agent-host tests without `EATLAS_HOST_TESTS`, the PowerShell launcher tests (no `pwsh` here) and Windows-only cases.
