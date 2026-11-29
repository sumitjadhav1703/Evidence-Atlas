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
    # The checksums artifact is downloaded only to verify dist/; it lands outside
    # dist/, the only directory the publish action uploads.
    by_name = {s["with"]["name"]: s["with"]["path"] for s in downloads}
    assert by_name == {"dist": "dist", "checksums": "checksums"}
    pypi = [
        s
        for s in steps
        if str(s.get("uses", "")).startswith("pypa/gh-action-pypi-publish@")
    ]
    assert len(pypi) == 1
    assert pypi[0].get("with", {}).get("packages-dir", "dist/") in {"dist", "dist/"}
    assert "checkout" not in " ".join(str(s.get("uses", "")) for s in steps)


# --- Audit H15 and M27 -----------------------------------------------------------


def _runs(job) -> str:
    return "\n".join(step.get("run", "") for step in job.get("steps", []))


def test_the_release_build_uses_hash_locked_build_dependencies(flow):
    script = _runs(flow["jobs"]["build"])
    assert "--require-hashes" in script and "--only-binary :all:" in script
    builds = [line for line in script.splitlines() if re.search(r"\buv build\b", line)]
    assert builds, "the build job must build the artifacts"
    for line in builds:
        assert "--no-build-isolation" in line and "--python" in line, line
    # Build inputs stay outside the checkout so the sdist cannot pick them up.
    assert "RUNNER_TEMP" in script


def test_the_release_gates_lint_format_and_scan_the_installed_bundle(flow):
    gates = _runs(flow["jobs"]["gates"])
    assert "ruff check ." in gates and "ruff format --check ." in gates
    build = _runs(flow["jobs"]["build"])
    assert "tools/skill_scan.py --installed" in build
    # The installed scan must run on the built wheel before it is uploaded.
    steps = flow["jobs"]["build"]["steps"]
    scan = next(i for i, s in enumerate(steps) if "--installed" in s.get("run", ""))
    upload = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("actions/upload-artifact@")
    )
    assert scan < upload


@pytest.mark.parametrize(
    ("job", "action"),
    [
        ("attest", "actions/attest-build-provenance@"),
        ("publish", "pypa/gh-action-pypi-publish@"),
    ],
)
def test_checksums_are_verified_before_attest_and_publish(flow, job, action):
    steps = flow["jobs"][job]["steps"]
    names = [
        s["with"]["name"]
        for s in steps
        if str(s.get("uses", "")).startswith("actions/download-artifact@")
    ]
    assert sorted(names) == ["checksums", "dist"], job
    verify = next(i for i, s in enumerate(steps) if "sha256sum -c" in s.get("run", ""))
    target = next(
        i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith(action)
    )
    assert verify < target, job
    assert "--strict" in steps[verify]["run"]


def test_release_setup_uv_never_uses_a_shared_cache(flow):
    for name, job in flow["jobs"].items():
        for step in job.get("steps", []):
            if str(step.get("uses", "")).startswith("astral-sh/setup-uv@"):
                assert step["with"]["enable-cache"] is False, name


def test_release_scripts_never_interpolate_expressions(flow):
    for name, job in flow["jobs"].items():
        for step in job.get("steps", []):
            assert "${{" not in step.get("run", ""), name
