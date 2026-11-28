# Renaming the GitHub repository to `evidence-atlas`

The product, the PyPI package, both marketplaces and the plugin are all called `evidence-atlas`. The GitHub repository is still `sumitjadhav1703/Frontier-Atlas-Skill`. This guide lists what a rename would change. Nothing has been renamed. Only the owner can rename the repository (Settings → General → Repository name).

## Naming today

| Thing | Name |
| --- | --- |
| GitHub repository | `Frontier-Atlas-Skill` |
| Local checkout folder | `Frontier Atlas/evidence-atlas` (the space in the parent folder breaks `uv tool install --constraints <path>`, which splits the path) |
| PyPI distribution | `evidence-atlas` |
| Python module | `evidence_atlas` |
| CLI command | `eatlas` |
| Claude Code and Codex marketplaces | `evidence-atlas` |
| Plugin | `evidence-atlas` |
| Skills | `evidence-atlas` and `eatlas-research` |
| Author in `pyproject.toml` | `Sumit Jadhav` |
| Author in the plugin manifests, marketplace owners and `SKILL.md` metadata | `Evidence Atlas contributors` |

## Do it before the first PyPI release

The PyPI trusted publisher is tied to the repository name. If you rename the repository after adding the pending publisher, remove that publisher on pypi.org and add a new one with the new name. Publishers cannot be edited. Otherwise `release.yml` cannot publish. The PyPI project page also shows the project URLs from the tagged commit permanently for that version, so renaming first keeps the 0.1.0 links canonical.

Recommended order:

1. Rename the repository on GitHub.
2. Run `git remote set-url origin git@github.com:sumitjadhav1703/evidence-atlas.git` in every checkout.
3. On a branch, replace `Frontier-Atlas-Skill` with `evidence-atlas` in the files below. Update the README marketplace command to `/plugin marketplace add sumitjadhav1703/evidence-atlas`, then run the full checks and merge.
4. Add the PyPI pending publisher with repository name `evidence-atlas` (see [RELEASE.md](RELEASE.md)).
5. Tag and release.

## What GitHub redirects

After a rename, GitHub redirects web pages, `git clone`, `git fetch` and `git push`, and REST API calls for the old name. Issue, pull request and Actions run links keep working. The redirect stops if someone later creates a new repository called `Frontier-Atlas-Skill` under the same account. Whether `/plugin marketplace add sumitjadhav1703/Frontier-Atlas-Skill` follows the redirect depends on the Claude Code version, so update the README command rather than rely on it.

## Files that name the repository

Live files, which should change:

- `pyproject.toml`: the `Homepage`, `Issues` and `Source` URLs.
- `tests/test_distribution_metadata.py`: the expected URLs (`REPO`).
- `plugins/evidence-atlas/plugin.json`: `repository`.
- `SECURITY.md`: the private vulnerability reporting link.
- `README.md`: the marketplace command and the CI run links in the support table.
- `AGENTS.md`: the project link. Change only the link, not the rules.
- `docs/STATUS.md` and `docs/dev/HANDOFF.md`: project links and CI run links.
- `docs/dev/RELEASE.md`: the publisher values and `gh attestation verify -R`.

Historical files, which can stay. Their links redirect, and they record what ran at the time:

- `docs/evidence/M3.md`, `M4.md`, `M5.md` and `distribution.md`: CI run URLs and old commands.
- `docs/dev/CODEX_PLAN.md`: the original plan text.

`.github/workflows/*.yml` take the repository from the GitHub context and need no change. Find any remaining references with `git grep -n "Frontier-Atlas-Skill"`.
