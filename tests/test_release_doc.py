"""docs/dev/RELEASE.md: correct publisher values, safe token handling, no real-PyPI twine upload."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
# One line per open alert, counted after pagination, so several pages still give one number.
ALERTS = (
    'gh api "repos/sumitjadhav1703/Evidence-Atlas/dependabot/alerts?state=open&per_page=100" '
    "--paginate --jq '.[].number' | wc -l | tr -d ' '"
)
PIN = 'RELEASE_SHA="$(git rev-parse origin/main)"'
DOC = (ROOT / "docs" / "dev" / "RELEASE.md").read_text(encoding="utf-8")
FLOW = yaml.safe_load(
    (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
)


def commands(text: str) -> list[str]:
    """Shell lines inside fenced blocks, with backslash continuations joined."""
    lines, fenced, current = [], False, ""
    for raw in text.splitlines():
        if raw.startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            continue
        current += raw.rstrip("\\").strip() + " "
        if not raw.rstrip().endswith("\\"):
            lines.append(current.strip())
            current = ""
    return lines


def test_publisher_values_match_the_workflow():
    environment = FLOW["jobs"]["publish"]["environment"]["name"]
    for label, value in (
        ("PyPI project name", "evidence-atlas"),
        ("Owner", "sumitjadhav1703"),
        ("Repository name", "Evidence-Atlas"),
        ("Workflow name", "release.yml"),
        ("Environment name", environment),
    ):
        assert re.search(rf"\| {re.escape(label)} \| `{re.escape(value)}` \|", DOC), (
            label
        )
    assert environment == "pypi"


def test_testpypi_upload_uses_a_token_from_the_environment():
    uploads = [line for line in commands(DOC) if "twine upload" in line]
    assert uploads, "expected one TestPyPI upload"
    for line in uploads:
        assert "--repository testpypi" in line, line
        assert 'TWINE_PASSWORD="$TEST_PYPI_TOKEN"' in line, line
        assert "TWINE_USERNAME=__token__" in line, line
    assert "read -rs TEST_PYPI_TOKEN" in DOC
    assert "unset TEST_PYPI_TOKEN" in DOC


def test_no_real_pypi_upload_and_no_literal_token():
    assert "upload.pypi.org" not in DOC
    assert not re.search(r"\bpypi-[A-Za-z0-9_-]{8,}", DOC)
    for line in commands(DOC):
        if "twine" in line and "upload" in line:
            assert "testpypi" in line, line


def test_order_merge_alerts_testpypi_tag_approve_release():
    steps = [
        DOC.index("Merge the pull request"),
        DOC.index(ALERTS),
        DOC.index("--repository testpypi"),
        DOC.index(f"git tag -a v{VERSION}"),
        DOC.index("Review deployments"),
        DOC.index(f"gh release create v{VERSION} dist/* --generate-notes"),
    ]
    assert steps == sorted(steps)
    assert f"gh release view v{VERSION}" in DOC
    # TestPyPI is built from the merged main, the same commit that gets the tag.
    upload = DOC.index("--repository testpypi")
    switch = DOC.rfind('git switch --detach "$RELEASE_SHA"', 0, upload)
    assert switch > DOC.index(PIN) > DOC.index("Merge the pull request")


def test_one_recorded_commit_is_watched_built_and_tagged():
    pinned = DOC.index(PIN)
    assert DOC.index("git fetch origin main") < pinned
    tag = DOC.index(f'git tag -a v{VERSION} "$RELEASE_SHA"')
    assert 'gh run list --commit "$RELEASE_SHA" --workflow ci.yml' in DOC
    assert 'test "$(git rev-parse HEAD)" = "$RELEASE_SHA"' in DOC[pinned:tag]
    assert 'git merge-base --is-ancestor "$RELEASE_SHA" origin/main' in DOC[pinned:tag]
    # Nothing between recording the commit and tagging it moves the checkout.
    assert "git pull" not in DOC[pinned:tag]
    assert 'gh run list --commit "$RELEASE_SHA" --workflow release.yml' in DOC


def test_alert_count_must_be_zero_before_release():
    assert ALERTS in DOC
    assert "stop" in DOC[DOC.index(ALERTS) : DOC.index(ALERTS) + 600].lower()


def test_prevent_self_review_is_left_off():
    assert 'Leave "Prevent self-review" OFF' in DOC


def test_no_rename_guide_is_referenced():
    assert "RENAME" not in DOC


def test_release_files_come_from_the_attested_run():
    assert "gh run download" in DOC and "-n dist" in DOC
    assert "gh attestation verify" in DOC


def test_token_is_not_exported_and_testpypi_cannot_supply_builds():
    assert "export TEST_PYPI_TOKEN" not in DOC
    [install] = [line for line in commands(DOC) if "test.pypi.org/simple" in line]
    assert "--no-deps" in install and "--no-build" in install
    assert any(line.startswith("uv venv --python 3.13") for line in commands(DOC))


def test_ci_is_checked_before_the_tag_is_created():
    watch = DOC.index("gh run watch")
    assert "--workflow ci.yml" in DOC
    assert watch < DOC.index(f"git tag -a v{VERSION}")
    assert DOC.index("--repository testpypi") < DOC.index(f"git tag -a v{VERSION}")
