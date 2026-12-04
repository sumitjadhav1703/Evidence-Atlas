# Releasing Evidence Atlas 0.1.0

The owner runs every step here. No agent uploads packages, pushes tags or creates releases. No step needs an API token: both uploads use trusted publishing. Never paste a token into a chat, an issue or a file.

## Why the order matters

PyPI is published by [release.yml](../../.github/workflows/release.yml) through trusted publishing, from the commit the tag points at. The `pyproject.toml` and `README.md` on that commit become the permanent PyPI page for 0.1.0. So the release branch must be **merged before** anything is uploaded or tagged, and TestPyPI is built from that same merged commit. TestPyPI and PyPI never accept the same version twice, so check each step before moving on.

There is no twine upload and no stored token anywhere in this process. [testpypi.yml](../../.github/workflows/testpypi.yml) publishes the rehearsal to TestPyPI and `release.yml` publishes to PyPI, both through trusted publishing.

Before merging, confirm on the branch that `CHANGELOG.md` has the dated heading `## [0.1.0] - YYYY-MM-DD` with the date you want, and that every CI job on the pull request is green.

## One-time setup

### PyPI pending publisher

On pypi.org: Account settings → Publishing → Add a new pending publisher → GitHub. Enter exactly these values, read from `release.yml`:

| Field | Value |
| --- | --- |
| PyPI project name | `evidence-atlas` |
| Owner | `sumitjadhav1703` |
| Repository name | `Evidence-Atlas` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

Fill in the environment. PyPI treats it as optional, but without it any job in the workflow with an OIDC token could publish. A pending publisher does not reserve the name until the first upload, and it cannot be edited later, only removed and added again.

### TestPyPI pending publisher

On test.pypi.org (a separate account from pypi.org): Account settings → Publishing → Add a new pending publisher → GitHub. Enter exactly these values, read from `testpypi.yml`:

| Field | Value |
| --- | --- |
| PyPI project name | `evidence-atlas` |
| Owner | `sumitjadhav1703` |
| Repository name | `Evidence-Atlas` |
| Workflow name | `testpypi.yml` |
| Environment name | `testpypi` |

### GitHub `pypi` environment

On GitHub: Settings → Environments → New environment → `pypi`.

- Required reviewers: add yourself, so every publish waits for your approval.
- Leave "Prevent self-review" OFF. You are the only reviewer, so you must be able to approve your own deployment.
- Deployment branches and tags: Selected branches and tags → add the tag rule `v*`.

Create a second environment, `testpypi`. Under Deployment branches and tags choose Selected branches and tags and add the branch rule `main`. Required reviewers are optional here, because TestPyPI is only a rehearsal.

Also protect `main` (require the CI checks and a pull request) and the `v*` tag pattern (Settings → Rules → New tag ruleset). For tags, enable "Restrict updates" and keep yourself on the bypass list. If you also enable "Restrict deletions", the tag rollback at the end of this guide needs that bypass.

## 1. Merge the pull request

Merge the pull request into `main` on GitHub. Then record the merged commit, check out exactly that commit, and wait for its CI run to finish green:

```sh
git fetch origin main
RELEASE_SHA="$(git rev-parse origin/main)"
echo "$RELEASE_SHA"
git switch --detach "$RELEASE_SHA"
git status --short
gh run watch "$(gh run list --commit "$RELEASE_SHA" --workflow ci.yml --limit 1 --json databaseId --jq '.[0].databaseId')" --exit-status
```

Check that the printed commit is your merge on the pull request page, and write it down. Every later step builds, tags and checks this one commit, even if something else is merged into `main` in the meantime. `git status --short` must print nothing. If `gh run list` prints nothing, the CI run has not started yet; wait a minute and run the last line again. Keep this terminal open. In a new terminal, set `RELEASE_SHA` to the commit you wrote down.

## 2. Confirm there are no open Dependabot alerts

GitHub rechecks alerts on `main` after the merge. This must print `0`:

```sh
gh api "repos/sumitjadhav1703/Evidence-Atlas/dependabot/alerts?state=open&per_page=100" --paginate --jq '.[].number' | wc -l | tr -d ' '
```

If it is not `0`, stop. List the open alerts with `gh api "repos/sumitjadhav1703/Evidence-Atlas/dependabot/alerts?state=open&per_page=100" --paginate --jq '.[] | [.number, .dependency.package.name, .security_vulnerability.severity, .security_advisory.summary] | @tsv'`, fix them on a branch, merge again, and restart from step 1. Do not dismiss alerts by hand.

## 3. Upload to TestPyPI from the merged commit

Start the rehearsal from `main`, then check that the run built the recorded commit and wait for it to finish:

```sh
test "$(git rev-parse HEAD)" = "$RELEASE_SHA" && echo "rehearsing $RELEASE_SHA"
STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
gh workflow run testpypi.yml --ref main
TESTPYPI_RUN="$(gh run list --workflow testpypi.yml --branch main --event workflow_dispatch --limit 5 --json databaseId,createdAt --jq "[.[] | select(.createdAt >= \"$STARTED\")][0].databaseId")"
test "$(gh run view "$TESTPYPI_RUN" --json headSha --jq .headSha)" = "$RELEASE_SHA"
gh run watch "$TESTPYPI_RUN" --exit-status
```

The workflow runs the same gates, build, `twine check --strict` and install smoke test as `release.yml`, then publishes to TestPyPI. `STARTED` keeps an older rehearsal from being picked up. If `TESTPYPI_RUN` is empty or `null`, the run has not been created yet; wait a few seconds and run that line again. If the `headSha` test fails, something else was merged into `main` after step 1: stop and restart from step 1.

Check the TestPyPI package in a fresh environment. The dependencies come from PyPI with hashes checked. Only `evidence-atlas` comes from TestPyPI: `--no-deps` stops dependencies and `--no-build` stops build tools from being pulled from it.

```sh
cd "$(mktemp -d)"
uv venv --python 3.13 check-env
uv pip install --python check-env --only-binary :all: --require-hashes -r "$OLDPWD/requirements-release.txt"
uv pip install --python check-env --no-deps --no-build --index-url https://test.pypi.org/simple/ evidence-atlas==0.1.0
check-env/bin/eatlas --version
cd "$OLDPWD"
```

On Windows the executable is `check-env\Scripts\eatlas.exe`. Also look at https://test.pypi.org/project/evidence-atlas/ and check the description, links and classifiers.

## 4. Tag the same commit

Tag the commit you built from, not whatever `main` points at now. The first two lines must succeed: the checkout is still the recorded commit, and that commit is on `origin/main`.

```sh
test "$(git rev-parse HEAD)" = "$RELEASE_SHA"
git fetch origin main && git merge-base --is-ancestor "$RELEASE_SHA" origin/main
git tag -a v0.1.0 "$RELEASE_SHA" -m "Evidence Atlas 0.1.0"
git push origin v0.1.0
```

The tag push starts `release.yml`. It checks that the tag equals the package version, reruns the gates, builds, smoke-tests the exact wheel and attests the artifacts.

## 5. Approve the deployment

The `publish` job waits for you: Actions → the Release run → Review deployments → `pypi` → Approve and deploy. After approval it publishes to PyPI.

## 6. Create the GitHub Release

`release.yml` does not create a GitHub Release. A test keeps it that way. Check anyway:

```sh
gh release view v0.1.0
```

If it says "release not found", attach the files the workflow built and attested, so the GitHub Release and PyPI hold the same bytes:

```sh
RUN=$(gh run list --commit "$RELEASE_SHA" --workflow release.yml --limit 1 --json databaseId --jq '.[0].databaseId')
rm -rf dist checksums
gh run download "$RUN" -n dist -D dist
gh run download "$RUN" -n checksums -D checksums
gh attestation verify dist/evidence_atlas-0.1.0-py3-none-any.whl -R sumitjadhav1703/Evidence-Atlas
gh attestation verify dist/evidence_atlas-0.1.0.tar.gz -R sumitjadhav1703/Evidence-Atlas
gh release create v0.1.0 dist/* --generate-notes
gh release upload v0.1.0 checksums/SHA256SUMS
```

If `gh release view` shows a release already exists, skip `gh release create` and upload the files to it with `gh release upload v0.1.0 dist/*`.

## 7. Check the published package

In a new terminal:

```sh
uv tool install evidence-atlas
eatlas --version
eatlas setup --yes
```

Then in Claude Code:

```text
/plugin marketplace add sumitjadhav1703/Evidence-Atlas
/plugin install evidence-atlas@evidence-atlas
```

## If something goes wrong

- **A tag you have not pushed yet:** `git tag -d v0.1.0`.
- **A pushed tag whose workflow failed before publishing:** fix the problem on a branch, merge it, then `git push origin :refs/tags/v0.1.0` (needs the ruleset bypass if tag deletions are restricted), `git tag -d v0.1.0`, and restart from step 1 so `RELEASE_SHA` records the fixed commit.
- **A bad release on PyPI:** yank it (project → Manage → Releases → Options → Yank) and release `0.1.1`. PyPI never lets you upload `0.1.0` again.
- **A bad TestPyPI upload:** TestPyPI is only a rehearsal and is separate from PyPI, so you can still publish `0.1.0` to PyPI. Fix the problem first. TestPyPI will reject a second `0.1.0` upload, so a rerun of `testpypi.yml` fails at the publish step. Check the fix by confirming that its gates and build jobs pass.
