# Evidence Atlas status and handoff

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 · Scaffold and transport | Approved locally at `d7bd144` | [M0 evidence](evidence/M0.md) |
| M1 · Offline evidence and exports | Approved locally at `53877e3` and `3a5a903` | [M1 evidence](evidence/M1.md) |
| M2 · Citations and guarded collection | Approved locally at `b281876`, final wheel evidence at `9f00bc7` | [M2 evidence](evidence/M2.md) |
| M3 · Skills, setup and repair | In progress. Plugin assets are present. Setup and doctor are unfinished. | [M3 checkpoint](evidence/M3.md) |
| M4 · Security and performance | Pending M3 approval | [Plan](../CODEX_PLAN.md) |
| M5 · Release preparation | Pending M4 approval. No release tag. | [Plan](../CODEX_PLAN.md) |

Resume `feat/evidence-atlas-v0.1` from this checkout. Its [implementation plan](../CODEX_PLAN.md) and [agent instructions](../AGENTS.md) are self-contained. The similarly named sibling checkouts belong to earlier work and are outside this project.

The owner approved [Frontier-Atlas-Skill](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill) as the public GitHub repository for this handoff. The Evidence Atlas CLI, plugin, and skills share a single history on `feat/evidence-atlas-v0.1` for development and on `main` for teammate collaboration. The repository had no `main` before this handoff. The prior default branch `feat/frontier-atlas-agent-skill` belongs to earlier work. Only source and handoff notes are in the upload. The assessment repository and release uploads remain outside its scope.

The next M3 check is `python -m pytest -q tests/test_m3_acceptance.py` after the packager finishes the CLI integration and regenerates `uv.lock`. The verifier and an independent reviewer close the milestone. Hosted CI, the Windows and Intel Mac runtimes, live public collection, and authenticated research sessions remain untested. Green hosted CI remains a release gate. PDF input and keyless discovery are deferred.
