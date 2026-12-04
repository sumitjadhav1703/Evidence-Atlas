# Open follow-ups

## Re-export `requirements-release.txt` on Dependabot uv pull requests

Dependabot updates `uv.lock` but not the hash-pinned `requirements-release.txt`, so each uv update PR fails `tools/check_release_lock.py` until someone runs `uv export --locked --no-dev --no-emit-project --no-header --output-file requirements-release.txt` on the PR branch and pushes the result. A small workflow could do this automatically later.

## Add a plugin listing icon

`claude plugin validate .` warns `ICON_MISSING`. Add a square PNG (512 to 2048 px, under 2 MB) at `.claude-plugin/icon.png` before submitting to a plugin directory. The first icon saved there becomes the listing icon permanently.
