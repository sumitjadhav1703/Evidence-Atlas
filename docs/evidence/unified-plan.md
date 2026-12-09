# One plan document

Branch `docs/unified-plan`, from `main` at `f5eedd2`, 2026-12-09. Documentation only; no code changed.

## Why

The owner asked for one structured to-do document covering every plan, with a critical first plan to make the codebase easy to maintain as it grows. Open work was spread over [docs/todo.md](../todo.md), [docs/roadmap.md](../roadmap.md) and two planning documents the owner wrote outside the repository (the Beast mode upgrade plan with its agent prompt, and a dual-worker security reviewer design).

## What changed

- **New [docs/plan.md](../plan.md):** the only to-do list.
  - Phase A (critical, first): maintainability.
  - Phase B: quick wins.
  - Phase C: Beast mode and the main upgrades.
  - Phase D: the security review gate.
  - Phase E: bigger and optional work, including the remaining Waves 6–8 items.
  - Then every open follow-up grouped by area, the owner decisions, and what is skipped on purpose.
  - The owner's task IDs (P0-1 and so on) and the old wave IDs are kept in brackets, so earlier references still trace.
  - Roadmap items that the owner's plan replaced point to their new task: SARIF to C10, `[browser]` to C3, the numeric checker to C4, `[pdf]` to E3, `eatlas diff` to C9 and `[verify-nli]` to E5.
- **[docs/todo.md](../todo.md)** is now the audit record only. Its open items moved to the plan. Headings that other pages link to stay, each with a one-line pointer.
- **[docs/roadmap.md](../roadmap.md)** keeps "Where v0.1 stands", "More agents" and the shipped MCP server. Its Waves 6–8 list and the MCP future items moved to the plan.
- **Links updated** in `CLAUDE.md`, `README.md`, `docs/README.md`, `docs/architecture.md`, `docs/data-flow.md`, `docs/cli-and-mcp.md`, `docs/security-model.md` and `docs/development.md`.

## How Phase A was written

- A read-only review of `src/evidence_atlas/` on `f5eedd2`. Spot checks confirmed:
  - `mcp_server.py` imports `cli` and calls its private helpers 31 times.
  - `doctor.py` resets any `config.json` other than `{"schema_version": 1}`.
  - `extract_html` returns a 6-item tuple.
  - `capture.py` reads `EATLAS_FIXED_CLOCK`.
  - There is no `tests/conftest.py`.
  - `pyproject.toml` selects only ruff's defaults plus `I`.
- A web search on layering checks (Import Linter), the Scientific Python development guide (ruff, pre-commit, type checking) and the functional-core, imperative-shell pattern. The sources are listed at the end of the plan.
- Facts in the owner's documents about Scrapling, MCP client support and the MCP spec were not re-checked here. Tasks B3 and C2 re-check them before building.

## Checks

| Check | Result |
| --- | --- |
| `uv run --locked pytest -q -W error tests/test_docs_links.py tests/test_distribution_readme.py tests/test_m14_skills.py` | 170 passed |
| `uv run --locked pytest -q -W error` | 2052 passed, 28 skipped |
