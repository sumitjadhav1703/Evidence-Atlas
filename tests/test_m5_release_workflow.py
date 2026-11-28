"""M5 trusted-publishing workflow: tag-only, least privilege, gated, and no GitHub Release."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
import yaml


@pytest.fixture(scope="module")
def flow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def triggers(flow):
    # PyYAML reads the bare key `on` as the boolean True.
    return flow.get("on", flow.get(True))


def test_runs_only_for_version_tags(flow):
    on = triggers(flow)
    assert set(on) == {"push"}
    assert set(on["push"]) == {"tags"}
    assert on["push"]["tags"] == ["v[0-9]+.[0-9]+.[0-9]+"]


def test_top_level_permissions_are_read_only(flow):
    assert flow["permissions"] == {"contents": "read"}


def test_only_publish_and_attest_hold_oidc_tokens(flow):
    jobs = flow["jobs"]
    for name, job in jobs.items():
        permissions = job.get("permissions", {})
        if name == "publish":
            assert permissions == {"id-token": "write"}
        elif name == "attest":
            assert permissions == {
                "id-token": "write",
                "attestations": "write",
                "contents": "read",
            }
        else:
            assert "id-token" not in permissions, name
        assert permissions.get("contents", "read") == "read", name


def test_publish_needs_every_gate_and_the_pypi_environment(flow):
    jobs = flow["jobs"]
    publish = jobs["publish"]
    assert set(publish["needs"]) == {"gates", "build", "attest"}
    assert publish["environment"] == {
        "name": "pypi",
        "url": "https://pypi.org/project/evidence-atlas/",
    }
    gate_steps = " ".join(step.get("run", "") for step in jobs["gates"]["steps"])
    for command in (
        "uv lock --check",
        "tools/check_release_lock.py",
        "tools/audit_report.py",
        "--requirements requirements-release.txt",
        "tools/skill_scan.py",
        "pytest",
    ):
        assert command in gate_steps, command
    build_steps = " ".join(step.get("run", "") for step in jobs["build"]["steps"])
    for command in (
        "SOURCE_DATE_EPOCH",
        "tools/check_artifacts.py",
        "twine check --strict",
        "tools/install_smoke.py dist/",
    ):
        assert command in build_steps + str(jobs["build"].get("env", {})), command


def test_the_tag_must_match_the_package_version(flow):
    gate_steps = " ".join(
        step.get("run", "") for step in flow["jobs"]["gates"]["steps"]
    )
    assert "GITHUB_REF_NAME" in gate_steps and "pyproject.toml" in gate_steps


def test_every_action_is_pinned_to_a_full_commit_sha(flow):
    for name, job in flow["jobs"].items():
        for step in job.get("steps", []):
            uses = step.get("uses")
            if uses:
                assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", uses), (name, uses)


def test_no_secrets_tokens_or_release_creation():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "secrets." not in text
    assert "password" not in text.lower()
    for forbidden in (
        "gh release",
        "softprops/action-gh-release",
        "actions/create-release",
        "ncipollo/release-action",
        "repository-url",
        "test.pypi.org",
    ):
        assert forbidden not in text, forbidden


def test_checkout_never_persists_credentials(flow):
    for name, job in flow["jobs"].items():
        for step in job.get("steps", []):
            if str(step.get("uses", "")).startswith("actions/checkout@"):
                assert step.get("with", {}).get("persist-credentials") is False, name


def test_publish_uploads_only_the_attested_build(flow):
    publish = flow["jobs"]["publish"]
    steps = publish["steps"]
    downloads = [
        s
        for s in steps
        if str(s.get("uses", "")).startswith("actions/download-artifact@")
    ]
    assert len(downloads) == 1 and downloads[0]["with"]["name"] == "dist"
    pypi = [
        s
        for s in steps
        if str(s.get("uses", "")).startswith("pypa/gh-action-pypi-publish@")
    ]
    assert len(pypi) == 1
    assert "checkout" not in " ".join(str(s.get("uses", "")) for s in steps)
