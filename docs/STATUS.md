# Evidence Atlas status and handoff

| Milestone | Status | Evidence |
| --- | --- | --- |
| M0 · Scaffold and transport | Approved locally at `d7bd144` | [M0 evidence](evidence/M0.md) |
| M1 · Offline evidence and exports | Approved locally at `53877e3` and `3a5a903` | [M1 evidence](evidence/M1.md) |
| M2 · Citations and guarded collection | Approved locally at `b281876`, final wheel evidence at `9f00bc7` | [M2 evidence](evidence/M2.md) |
| M3 · Skills, setup and repair | Merged in PR #1 at `2bb4952`. All 12 hosted jobs passed. | [M3 evidence](evidence/M3.md) |
| M4 · Security and performance | Merged in PR #3 at `34d6039` (owner-approved squash merge). | [M4 evidence](evidence/M4.md) |
| M5 · Release preparation | Implemented on `work/m5-release`. Release artifacts are tested locally. Publication, tags and releases remain with the owner. | [M5 evidence](evidence/M5.md) |

`main` is the default and sole long-lived branch in [Frontier-Atlas-Skill](https://github.com/sumitjadhav1703/Frontier-Atlas-Skill). Start new work from `main` on a short-lived task branch. Open a pull request into `main` and remove the task branch after merge.

Use the [handoff and Kiro prompt](dev/HANDOFF.md#prompt-for-kiro) to resume work. The [verification gates](verification.md) define sign-off, and the [roadmap](roadmap.md) covers post-v0.1. Authenticated research sessions and live public collection remain untested. PDF input and keyless discovery are deferred.
