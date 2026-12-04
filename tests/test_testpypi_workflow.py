"""The TestPyPI rehearsal: manual, main only, trusted publishing, same gates and build as the release."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
TEXT = (WORKFLOWS / "testpypi.yml").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def flow():
    return yaml.safe_load(TEXT)


@pytest.fixture(scope="module")
def release():
    return yaml.safe_load((WORKFLOWS / "release.yml").read_text(encoding="utf-8"))


def test_runs_only_when_started_by_hand(flow):
    # PyYAML reads the bare key `on` as the boolean True.
    on = flow.get("on", flow.get(True))
    assert set(on) == {"workflow_dispatch"}
    assert not on["workflow_dispatch"], "no inputs: nothing to interpolate"


def test_refuses_any_ref_but_main(flow):
    first = flow["jobs"]["gates"]["steps"]
    guard = [s for s in first if "GITHUB_REF" in s.get("run", "")]
    assert len(guard) == 1
    assert 'test "$GITHUB_REF" = "refs/heads/main"' in guard[0]["run"]


def test_least_privilege_and_only_publish_holds_an_oidc_token(flow):
    assert flow["permissions"] == {"contents": "read"}
    for name, job in flow["jobs"].items():
        permissions = job.get("permissions", {})
        if name == "publish":
            assert permissions == {"id-token": "write"}
        else:
            assert "id-token" not in permissions, name


def test_publishes_only_to_testpypi_through_its_own_environment(flow):
    publish = flow["jobs"]["publish"]
    assert set(publish["needs"]) == {"gates", "build"}
    assert publish["environment"] == {
        "name": "testpypi",
        "url": "https://test.pypi.org/project/evidence-atlas/",
    }
    [step] = [
        s
        for s in publish["steps"]
        if str(s.get("uses", "")).startswith("pypa/gh-action-pypi-publish@")
    ]
    assert step["with"] == {"repository-url": "https://test.pypi.org/legacy/"}
    assert "upload.pypi.org" not in TEXT


def test_gates_and_build_match_the_release_workflow(flow, release):
    # The rehearsal proves the release path only while it runs the same steps.
    tag_check = "The tag must equal the package version"
    release_gates = [
        s for s in release["jobs"]["gates"]["steps"] if s.get("name") != tag_check
    ]
    gates = [
        s
        for s in flow["jobs"]["gates"]["steps"]
        if s.get("name") != "The rehearsal must run from main"
    ]
    assert gates == release_gates

    def build_steps(job):
        return [
            {**s, "run": re.sub(r"(?m)^\s*#.*\n", "", s["run"])} if "run" in s else s
            for s in job["steps"]
        ]

    assert build_steps(flow["jobs"]["build"]) == build_steps(release["jobs"]["build"])
    assert (
        flow["jobs"]["publish"]["steps"][:-1]
        == release["jobs"]["publish"]["steps"][:-1]
    )


def test_actions_pinned_no_secrets_no_release_or_tag(flow):
    for name, job in flow["jobs"].items():
        for step in job.get("steps", []):
            uses = step.get("uses")
            if uses:
                assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", uses), (name, uses)
            if str(uses).startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False, name
            assert "${{" not in step.get("run", ""), name
    assert "secrets." not in TEXT and "password" not in TEXT.lower()
    for forbidden in ("gh release", "git tag", "git push", "create-release"):
        assert forbidden not in TEXT, forbidden
