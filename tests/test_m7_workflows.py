"""Audit H14, H15 and Section 10: CI workflow and Dependabot properties.

GitHub Actions can only run these in CI. The tests pin the properties that the
audit asked for so a later edit cannot drop them silently.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
TESTPYPI = ROOT / ".github" / "workflows" / "testpypi.yml"
DEPENDABOT = ROOT / ".github" / "dependabot.yml"
SETUP_UV = "astral-sh/setup-uv@c771a70e6277c0a99b617c7a806ffedaca235ff9"


@pytest.fixture(scope="module")
def ci():
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def runs(job) -> str:
    return "\n".join(step.get("run", "") for step in job.get("steps", []))


def test_workflows_parse_and_never_interpolate_expressions_into_scripts():
    for path in (CI, RELEASE, TESTPYPI, DEPENDABOT):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), path
    for path in (CI, RELEASE, TESTPYPI):
        flow = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in flow["jobs"].items():
            for step in job.get("steps", []):
                assert "${{" not in step.get("run", ""), (path.name, name)


def test_pull_request_runs_cancel_superseded_runs(ci):
    concurrency = ci["concurrency"]
    assert "github.ref" in concurrency["group"]
    assert "pull_request" in str(concurrency["cancel-in-progress"])


def test_every_setup_uv_keeps_its_pin_and_caches_on_the_lock(ci):
    found = 0
    for name, job in ci["jobs"].items():
        for step in job.get("steps", []):
            uses = str(step.get("uses", ""))
            if uses.startswith("astral-sh/setup-uv@"):
                found += 1
                assert uses == SETUP_UV, name
                assert step["with"]["enable-cache"] is True, name
                assert step["with"]["cache-dependency-glob"] == "uv.lock", name
    assert found >= 5


def test_ruff_runs_once_and_not_in_every_test_lane(ci):
    assert "ruff" not in runs(ci["jobs"]["test"])
    lint = [name for name, job in ci["jobs"].items() if "ruff check" in runs(job)]
    assert len(lint) == 1
    job = ci["jobs"][lint[0]]
    assert "runs-on" in job and "matrix" not in str(job.get("strategy", {}))
    assert "ruff format --check" in runs(job)


def test_the_sixteen_test_lanes_are_unchanged(ci):
    matrix = ci["jobs"]["test"]["strategy"]["matrix"]
    assert matrix["os"] == [
        "ubuntu-latest",
        "windows-latest",
        "macos-latest",
        "macos-15-intel",
    ]
    assert matrix["python"] == ["3.11", "3.12", "3.13", "3.14"]
    assert ci["jobs"]["test"]["strategy"]["fail-fast"] is False
    # Every lane uploads one determinism manifest, and the compare job expects all of them.
    assert "--expect 16" in runs(ci["jobs"]["determinism-compare"])


def test_install_smoke_resolves_the_wheel_by_pattern(ci):
    script = runs(ci["jobs"]["install-smoke"])
    assert "evidence_atlas-*.whl" in script
    assert not re.search(r"evidence_atlas-\d", script)


@pytest.mark.parametrize("job", ["artifacts", "install-smoke"])
def test_ci_builds_use_hash_locked_build_dependencies(ci, job):
    script = runs(ci["jobs"][job])
    assert "--require-hashes" in script
    assert "--no-build-isolation" in script
    for line in script.splitlines():
        if re.search(r"\buv build\b", line):
            assert "--no-build-isolation" in line, line


def test_pip_audit_retries_only_when_the_audit_is_unavailable(ci):
    for flow in (ci, yaml.safe_load(RELEASE.read_text(encoding="utf-8"))):
        jobs = flow["jobs"]
        script = runs(jobs["audit"] if "audit" in jobs else jobs["gates"])
        assert re.search(r"for attempt in 1 2 3", script)
        assert re.search(r'"\$status" -ne 2', script)
        assert 'exit "$status"' in script


def test_dependabot_groups_minor_and_patch_updates():
    config = yaml.safe_load(DEPENDABOT.read_text(encoding="utf-8"))
    for update in config["updates"]:
        groups = update.get("groups")
        assert groups, update["package-ecosystem"]
        kinds = [set(group.get("update-types", [])) for group in groups.values()]
        assert {"minor", "patch"} in kinds, update["package-ecosystem"]
        assert update["cooldown"]["default-days"] == 14


def test_package_installs_from_dist_never_reuse_a_cached_wheel():
    # CI found that with the uv cache enabled, a same-version wheel cached by
    # an earlier run was installed instead of the one just built in dist/.
    for path in (CI, RELEASE):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "uv pip install" in line and "--find-links dist" in line:
                assert "--reinstall" in line and "--no-cache" in line, (path, line)


def test_ci_checks_the_installed_modules_match_the_source(ci):
    assert "Installed package modules differ from src" in runs(ci["jobs"]["test"])


def test_ci_steps_default_to_bash_so_any_failing_command_fails_the_step(ci):
    # Bug hunt C3: on Windows the default pwsh checks only the last command's
    # exit code, so an earlier failing command in a multi-line step was ignored.
    assert ci["defaults"]["run"]["shell"] == "bash"
    for name, job in ci["jobs"].items():
        assert "shell" not in job.get("defaults", {}).get("run", {}), name
        for step in job.get("steps", []):
            assert step.get("shell", "bash") == "bash", (name, step.get("name"))


def test_every_ci_pytest_run_turns_warnings_into_errors(ci):
    # Bug hunt C4: the matrix lanes are the only ones on Windows, macOS and
    # Python 3.11 and 3.13, so they must fail on a warning like the release gate.
    lines = [line for line in runs(ci["jobs"]["test"]).splitlines() if "pytest" in line]
    assert lines
    for line in lines:
        assert "-W error" in line, line
