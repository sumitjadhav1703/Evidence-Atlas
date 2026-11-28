# Releasing Evidence Atlas 0.1.0

The owner runs every step here. No agent uploads packages, pushes tags or creates releases. Never paste a token into a chat, an issue or a file. Read it into an environment variable in your own terminal.

## 0. Why the order matters

PyPI is published by [release.yml](../../.github/workflows/release.yml) through trusted publishing, from the commit the tag points at. The `pyproject.toml` and `README.md` on that commit become the permanent PyPI page for 0.1.0. So the `feat/distribution` branch must be **merged before** the tag is pushed. TestPyPI and PyPI never accept the same version twice, even after a file is deleted, so check each step before moving on.

There is no twine upload to the real PyPI anywhere in this process. The workflow does that.

## 1. Finish the branch

1. In `CHANGELOG.md`, replace `## [0.1.0] - Unreleased` with today's date, for example `## [0.1.0] - 2026-12-01`.
2. Commit on `feat/distribution`, push, and wait until every CI job on the pull request is green.

```sh
git switch feat/distribution
git commit -am "docs: set the 0.1.0 release date"
git push
gh pr checks --watch
```

## 2. One-time: add the PyPI pending publisher

On pypi.org: Account settings → Publishing → Add a new pending publisher → GitHub. Enter exactly these values, read from `release.yml`:

| Field | Value |
| --- | --- |
| PyPI project name | `evidence-atlas` |
| Owner | `sumitjadhav1703` |
| Repository name | `Frontier-Atlas-Skill` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

Fill in the environment. PyPI treats it as optional, but without it any job in the workflow with an OIDC token could publish. A pending publisher does not reserve the name until the first upload. If you rename the repository (see [RENAME.md](RENAME.md)), do it before this step or edit the repository field afterwards.

## 3. One-time: create the GitHub `pypi` environment

On GitHub: Settings → Environments → New environment → `pypi`.

- Required reviewers: add yourself, so every publish waits for your approval.
- Deployment branches and tags: Selected branches and tags → add the tag rule `v*`.

Also protect `main` (require the CI checks and a pull request) and the `v*` tag pattern (Settings → Rules).

## 4. Upload to TestPyPI by hand

Create an API token on test.pypi.org (Account settings → API tokens). Its scope is the whole account until the project exists, so scope a new one to the project after the first upload. Then, in your own terminal, from the final branch head:

```sh
git switch feat/distribution && git pull --ff-only
read -rs TEST_PYPI_TOKEN && export TEST_PYPI_TOKEN
rm -rf dist
SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" uv build --out-dir dist
python3 tools/check_artifacts.py dist
uv run --locked --only-group release twine check --strict dist/*
TWINE_USERNAME=__token__ TWINE_PASSWORD="$TEST_PYPI_TOKEN" uv run --locked --only-group release twine upload --repository testpypi dist/*
unset TEST_PYPI_TOKEN
```

`read -rs` waits for you to paste the token and does not echo it or store it in your shell history.

Check the TestPyPI package in a fresh environment. The dependencies come from PyPI with hashes checked. Only `evidence-atlas` comes from TestPyPI, and `--no-deps` keeps anything else from being pulled from it.

```sh
cd "$(mktemp -d)"
uv venv check-env
uv pip install --python check-env --only-binary :all: --require-hashes -r "$OLDPWD/requirements-release.txt"
uv pip install --python check-env --no-deps --index-url https://test.pypi.org/simple/ evidence-atlas==0.1.0
check-env/bin/eatlas --version
cd "$OLDPWD"
```

On Windows the executable is `check-env\Scripts\eatlas.exe`. Also look at https://test.pypi.org/project/evidence-atlas/ and check the description, links and classifiers.

## 5. Merge the pull request, then tag

Merge the pull request into `main` on GitHub. Then:

```sh
git switch main
git pull --ff-only origin main
gh run list --branch main --limit 1
git tag -a v0.1.0 -m "Evidence Atlas 0.1.0"
git push origin v0.1.0
```

Wait for the run on `main` to finish green before you tag. The tag push starts `release.yml`. It checks that the tag equals the package version, reruns the gates, builds, smoke-tests the exact wheel, attests the artifacts, then waits for your approval of the `pypi` deployment (Actions → the run → Review deployments). After approval it publishes to PyPI.

## 6. Create the GitHub Release

`release.yml` does not create a GitHub Release. A test keeps it that way. Check anyway:

```sh
gh release view v0.1.0
```

If it says "release not found", attach the files the workflow built and attested, so the GitHub Release and PyPI hold the same bytes:

```sh
RUN=$(gh run list --workflow release.yml --limit 1 --json databaseId --jq '.[0].databaseId')
rm -rf dist checksums
gh run download "$RUN" -n dist -D dist
gh run download "$RUN" -n checksums -D checksums
gh attestation verify dist/evidence_atlas-0.1.0-py3-none-any.whl -R sumitjadhav1703/Frontier-Atlas-Skill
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
/plugin marketplace add sumitjadhav1703/Frontier-Atlas-Skill
/plugin install evidence-atlas@evidence-atlas
```

## If something goes wrong

- **A tag you have not pushed yet:** `git tag -d v0.1.0`.
- **A pushed tag whose workflow failed before publishing:** fix the problem on a branch, merge it, then `git push origin :refs/tags/v0.1.0`, `git tag -d v0.1.0`, and tag again.
- **A bad release on PyPI:** yank it (project → Manage → Releases → Options → Yank) and release `0.1.1`. PyPI never lets you upload `0.1.0` again.
- **A bad TestPyPI upload:** TestPyPI is only a rehearsal and is separate from PyPI, so you can still publish `0.1.0` to PyPI. Fix the problem on the branch first. TestPyPI will reject a second `0.1.0` upload, so check the fix with the local steps in step 4 instead.
