# Contributing to Evidence Atlas

Start with the current gate in [HANDOFF.md](docs/dev/HANDOFF.md). Use a linked issue or an owner-approved task for substantive changes. Include the expected behavior and a minimal synthetic or licensed fixture for bugs involving captured content.

## Work on a task branch

1. Update local `main` with `git pull --ff-only`, confirm a clean worktree, and create a short-lived branch.
2. Run the affected baseline tests. Agree on acceptance criteria and file ownership. Amend the acceptance test before changing production behavior, and record the expected failure.
3. Run the [verification gates](docs/verification.md). Add reproducible evidence to the milestone log and request independent review.
4. Open a pull request into `main` with the problem, change, exact checks, results, and uncovered scenarios. Keep unresolved findings visible. After approval and passing required checks, merge and remove the task branch. The owner controls release publication.

| Role | Ownership and sign-off |
| --- | --- |
| Coordinator | Establish the baseline and scope, assign disjoint files, review the evidence, and close the milestone only after approval. |
| Verifier | Own regression tests, fixtures, and benchmark harnesses. Record expected failures, targeted and cumulative results, and the installed-wheel checks. |
| Core engineer | Own runtime code and preserve the CLI, citations, guarded collection, concurrency, and recovery contracts. |
| Packager | Own packaging, CI, installer and Doctor integration, manifests, and release artifacts. Verify clean-profile install, repair, upgrade, and uninstall when those paths change. |
| Independent reviewer | Read the integrated diff and evidence without editing. Report blockers with reproduction and expected behavior. Ask the engineer and verifier to address them before approval. |

When your agent host supports delegation, keep up to three subagents active and reuse the documented baseline. Apply the same separate implementer and reviewer checks when working across agents or sessions. Keep the project isolated from the assessment repository and legacy checkouts.
