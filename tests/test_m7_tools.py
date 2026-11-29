"""Audit H14, M25, M26, L13, L14, L15, L16: release tool robustness."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
import warnings
import zipfile
from pathlib import Path

import pytest
from _tools import ROOT, load_tool

# --- H14: version and skill count come from the wheel --------------------------


def synthetic_wheel(path: Path, version: str, skill_files: int) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            f"evidence_atlas-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: evidence-atlas\nVersion: {version}\n\nbody\n",
        )
        archive.writestr("evidence_atlas/__init__.py", "")
        archive.writestr("evidence_atlas/_bundled_skill/", "")
        for index in range(skill_files):
            archive.writestr(f"evidence_atlas/_bundled_skill/s/f{index}.md", "x\n")
    return path


@pytest.fixture(scope="module")
def smoke():
    return load_tool("install_smoke")


def test_install_smoke_reads_version_and_skill_count_from_the_wheel(smoke, tmp_path):
    wheel = synthetic_wheel(
        tmp_path / "evidence_atlas-9.8.7-py3-none-any.whl", "9.8.7", 4
    )
    assert smoke.wheel_version(wheel) == "9.8.7"
    assert smoke.bundled_skill_count(wheel) == 4


def test_install_smoke_version_check_matches_the_whole_version(smoke):
    assert smoke.reports_version("eatlas, version 0.1.1\n", "0.1.1")
    assert not smoke.reports_version("eatlas, version 0.1.10\n", "0.1.1")
    assert not smoke.reports_version("eatlas, version 0.1.0\n", "0.1.1")


def test_install_smoke_real_wheel_metadata_matches_pyproject(smoke, tmp_path):
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    skills = [
        p
        for p in (ROOT / "plugins" / "evidence-atlas" / "skills").rglob("*")
        if p.is_file()
    ]
    wheel = synthetic_wheel(tmp_path / "w.whl", version, len(skills))
    assert smoke.wheel_version(wheel) == version
    assert smoke.bundled_skill_count(wheel) == len(skills)


# --- M26: install_smoke never crashes and always writes --out ------------------


class FakeUv:
    """Answers the commands smoke() runs. `bin_output` is what `uv tool dir --bin` prints."""

    def __init__(self, bin_output, bin_code=0):
        self.bin_output = bin_output
        self.bin_code = bin_code

    def __call__(self, command, env, cwd):
        command = list(command)
        if command[1:3] == ["tool", "install"]:
            (cwd / "bin").mkdir(exist_ok=True)
            (cwd / "bin" / ("eatlas.exe" if os.name == "nt" else "eatlas")).write_text(
                ""
            )
            return subprocess.CompletedProcess(command, 0, "", "")
        if command[1:4] == ["tool", "dir", "--bin"]:
            output = (
                self.bin_output(cwd) if callable(self.bin_output) else self.bin_output
            )
            return subprocess.CompletedProcess(command, self.bin_code, output, "")
        return subprocess.CompletedProcess(command, 1, "", "not available in the fake")


def run_smoke(smoke, monkeypatch, tmp_path, fake):
    wheel = synthetic_wheel(
        tmp_path / "evidence_atlas-0.0.1-py3-none-any.whl", "0.0.1", 1
    )
    monkeypatch.setattr(smoke, "run", fake)
    monkeypatch.setattr(
        smoke.shutil,
        "which",
        lambda name, path=None: "/fake/uv" if name == "uv" else None,
    )
    out = tmp_path / "smoke.json"
    code = smoke.main([str(wheel), "--out", str(out)])
    return code, out


def test_a_failed_bin_dir_lookup_is_a_failed_step_not_a_crash(
    smoke, monkeypatch, tmp_path, capsys
):
    code, out = run_smoke(smoke, monkeypatch, tmp_path, FakeUv("", bin_code=2))
    assert code == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    entry = next(s for s in data["steps"] if s["name"] == "entry point")
    assert entry["ok"] is False


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges")
def test_a_bin_dir_reported_through_a_symlinked_alias_is_accepted(
    smoke, monkeypatch, tmp_path, capsys
):
    # macOS reports /private/var/... for a temp directory created as /var/...
    alias = tmp_path / "alias"

    def through_alias(profile):
        if alias.is_symlink():
            alias.unlink()
        alias.symlink_to(profile, target_is_directory=True)
        return str(alias / "bin") + "\n"

    code, out = run_smoke(smoke, monkeypatch, tmp_path, FakeUv(through_alias))
    assert out.is_file()
    data = json.loads(out.read_text(encoding="utf-8"))
    entry = next(s for s in data["steps"] if s["name"] == "entry point")
    assert entry["ok"] is True, entry
    assert code == 1  # later steps fail in the fake, without crashing


def test_an_unexpected_error_still_writes_the_report(
    smoke, monkeypatch, tmp_path, capsys
):
    def explode(*args):
        raise ValueError("boom")

    monkeypatch.setattr(smoke, "smoke", explode)
    wheel = synthetic_wheel(tmp_path / "w.whl", "0.0.1", 1)
    out = tmp_path / "smoke.json"
    assert smoke.main([str(wheel), "--out", str(out)]) == 2
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["ok"] is False and "boom" in json.dumps(data)


def test_an_os_error_still_writes_the_report(smoke, monkeypatch, tmp_path, capsys):
    def missing(*args):
        raise FileNotFoundError("uv is not on PATH")

    monkeypatch.setattr(smoke, "smoke", missing)
    wheel = synthetic_wheel(tmp_path / "w.whl", "0.0.1", 1)
    out = tmp_path / "smoke.json"
    assert smoke.main([str(wheel), "--out", str(out)]) == 2
    assert json.loads(out.read_text(encoding="utf-8"))["ok"] is False


# --- M25: check_artifacts -----------------------------------------------------


@pytest.fixture(scope="module")
def artifacts():
    return load_tool("check_artifacts")


def test_a_dot_member_in_the_sdist_does_not_crash(artifacts, tmp_path):
    sdist = tmp_path / "evidence_atlas-0.0.1.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        info = tarfile.TarInfo(".")
        info.type = tarfile.DIRTYPE
        archive.addfile(info)
        data = b"x\n"
        info = tarfile.TarInfo("evidence_atlas-0.0.1/PKG-INFO")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    problems = artifacts.check_sdist(sdist)
    assert any("missing pyproject.toml" in p for p in problems)


def test_duplicate_wheel_members_are_reported(artifacts, tmp_path):
    from test_m5_artifacts import WHEEL, canonical_wheel_files

    wheel = tmp_path / WHEEL
    files = canonical_wheel_files()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(wheel, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
            archive.writestr("evidence_atlas/cli.py", b"print('shadow')\n")
    problems = artifacts.check_wheel(wheel, ROOT)
    assert any("duplicate evidence_atlas/cli.py" in p for p in problems), problems


def test_checksums_are_written_only_when_the_artifacts_pass(
    artifacts, tmp_path, capsys
):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "evidence_atlas-0.0.1-py3-none-any.whl").write_bytes(b"not a zip")
    with zipfile.ZipFile(dist / "evidence_atlas-0.0.1-py3-none-any.whl", "w") as zf:
        zf.writestr("unexpected.txt", "x")
    with tarfile.open(dist / "evidence_atlas-0.0.1.tar.gz", "w:gz"):
        pass
    sums = tmp_path / "SHA256SUMS"
    assert artifacts.main([str(dist), "--checksums", str(sums)]) == 1
    assert not sums.exists()
    assert "result: FAIL" in capsys.readouterr().out


def test_checksums_stream_large_files(artifacts, tmp_path):
    big = tmp_path / "big.whl"
    with big.open("wb") as handle:
        handle.write(b"\0" * (3 * 1024 * 1024 + 7))
    import hashlib

    expected = hashlib.sha256(big.read_bytes()).hexdigest()
    assert artifacts.checksums([big]) == f"{expected}  big.whl\n"


# --- M26: audit_report markers and encodings ----------------------------------


@pytest.fixture(scope="module")
def audit():
    return load_tool("audit_report")


BASE = ["--tool-version", "pip-audit 2.10.1", "--source", "PyPI JSON API"]


def audit_run(
    audit, tmp_path, capsys, requirements: bytes, report: bytes | None = None
):
    report_path = tmp_path / "audit.json"
    report_path.write_bytes(
        report
        if report is not None
        else json.dumps(
            {"dependencies": [{"name": "click", "version": "8.5.1", "vulns": []}]}
        ).encode()
    )
    req = tmp_path / "req.txt"
    req.write_bytes(requirements)
    code = audit.main(["--report", str(report_path), *BASE, "--requirements", str(req)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_a_pin_whose_marker_does_not_apply_is_not_required(audit, tmp_path, capsys):
    requirements = (
        b"click==8.5.1 \\\n    --hash=sha256:" + b"a" * 64 + b"\n"
        b"colorama==0.4.6 ; sys_platform == 'never-a-platform' \\\n"
        b"    --hash=sha256:" + b"b" * 64 + b"\n"
    )
    code, out, err = audit_run(audit, tmp_path, capsys, requirements)
    assert code == 0, err
    assert "pinned packages covered: 1" in out


def test_a_pin_whose_marker_applies_is_still_required(audit, tmp_path, capsys):
    requirements = (
        b"click==8.5.1\n"
        b"colorama==0.4.6 ; python_version >= '3' and os_name != 'never'\n"
    )
    code, _, err = audit_run(audit, tmp_path, capsys, requirements)
    assert code == 2 and "colorama==0.4.6" in err


def test_an_unparseable_marker_makes_the_audit_unavailable(audit, tmp_path, capsys):
    code, _, err = audit_run(
        audit, tmp_path, capsys, b"click==8.5.1 ; __import__('os') == 'x'\n"
    )
    assert code == 2 and "marker" in err


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("python_version >= '3.11'", True),
        ("python_version < '3.10'", False),
        ("python_full_version >= '3.11.0'", True),
        ("sys_platform == 'never' or (os_name != 'never' and extra == '')", True),
        ("'linux' in 'never'", False),
        ("platform_machine not in 'never-a-machine'", True),
        ('implementation_name == "cpython" or implementation_name != "cpython"', True),
    ],
)
def test_marker_evaluation(audit, marker, expected):
    assert audit.evaluate_marker(marker) is expected


def test_a_non_utf8_report_is_audit_unavailable(audit, tmp_path, capsys):
    code, _, err = audit_run(audit, tmp_path, capsys, b"click==8.5.1\n", b"\xff\xfe{")
    assert code == 2 and "audit unavailable" in err


def test_non_utf8_requirements_are_audit_unavailable(audit, tmp_path, capsys):
    code, _, err = audit_run(audit, tmp_path, capsys, b"click==8.5.1 \xff\n")
    assert code == 2 and "audit unavailable" in err


# --- L13: check_release_lock ----------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [subprocess.TimeoutExpired(["uv"], 300), PermissionError("not executable")],
)
def test_export_timeouts_and_os_errors_exit_two(tmp_path, monkeypatch, capsys, error):
    tool = load_tool("check_release_lock")
    release = tmp_path / "requirements-release.txt"
    release.write_bytes(b"click==8.5.1\n")

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(tool.shutil, "which", lambda name: "/fake/uv")
    monkeypatch.setattr(tool.subprocess, "run", fail)
    assert tool.main(["--release-file", str(release)]) == 2
    assert "uv export" in capsys.readouterr().err


# --- L14: determinism_manifest -------------------------------------------------


@pytest.fixture()
def one_fixture(tmp_path):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    (fixtures / "a.txt").write_text("Hello determinism.\n", encoding="utf-8")
    return fixtures


def test_rerunning_with_the_same_packs_directory_succeeds(
    tmp_path, one_fixture, capsys
):
    tool = load_tool("determinism_manifest")
    packs = tmp_path / "packs"
    args = ["--fixtures", str(one_fixture), "--no-extras", "--packs", str(packs)]
    assert tool.main([*args, "--out", str(tmp_path / "one.json")]) == 0
    stale = packs / "a.txt" / "stale-file"
    stale.write_text("old\n")
    assert tool.main([*args, "--out", str(tmp_path / "two.json")]) == 0
    assert not stale.exists()
    assert (tmp_path / "one.json").read_bytes() == (tmp_path / "two.json").read_bytes()


def test_an_unwritable_out_path_exits_two(tmp_path, one_fixture, capsys):
    tool = load_tool("determinism_manifest")
    out = tmp_path / "is-a-directory"
    out.mkdir()
    code = tool.main(["--fixtures", str(one_fixture), "--no-extras", "--out", str(out)])
    assert code == 2
    assert "determinism manifest failed" in capsys.readouterr().err


def test_a_failing_capture_reports_its_stderr(
    tmp_path, one_fixture, monkeypatch, capsys
):
    tool = load_tool("determinism_manifest")

    def failing(command, **kwargs):
        return subprocess.CompletedProcess(command, 3, b"", b"capture exploded here")

    monkeypatch.setattr(tool.subprocess, "run", failing)
    tool.main(
        [
            "--fixtures",
            str(one_fixture),
            "--no-extras",
            "--out",
            str(tmp_path / "m.json"),
        ]
    )
    assert "capture exploded here" in capsys.readouterr().err


# --- L15: determinism_compare ---------------------------------------------------


def lane(sha="a" * 64):
    return {
        "schema": "determinism-manifest/1",
        "clock": "2025-05-11T12:30:00Z",
        "cases": {
            "a.txt": {
                "exit_code": 0,
                "files": {"INDEX.md": {"sha256": sha, "bytes": 3}},
            }
        },
    }


def write_lane(root: Path, name: str, manifest) -> None:
    (root / name).mkdir(parents=True)
    (root / name / "determinism.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


def test_colliding_lane_names_are_an_error(tmp_path, capsys):
    tool = load_tool("determinism_compare")
    for name in ("determinism-foo", "foo", "determinism-bar"):
        write_lane(tmp_path, name, lane())
    assert tool.main([str(tmp_path)]) == 2
    assert "foo" in capsys.readouterr().err


@pytest.mark.parametrize(
    "cases",
    [
        {"a.txt": "not an object"},
        {"a.txt": {"exit_code": "0", "files": {}}},
        {"a.txt": {"exit_code": 0, "files": []}},
        {"a.txt": {"exit_code": 0, "files": {"INDEX.md": "x"}}},
        {
            "a.txt": {
                "exit_code": 0,
                "files": {"INDEX.md": {"sha256": "zz", "bytes": 3}},
            }
        },
        {"a.txt": {"exit_code": 0, "files": {"INDEX.md": {"sha256": "a" * 64}}}},
    ],
)
def test_malformed_inner_manifest_entries_are_errors(tmp_path, capsys, cases):
    tool = load_tool("determinism_compare")
    write_lane(tmp_path, "determinism-one", lane())
    bad = lane()
    bad["cases"] = cases
    write_lane(tmp_path, "determinism-two", bad)
    assert tool.main([str(tmp_path)]) == 2
    assert "determinism-two" in capsys.readouterr().err


# --- L16: probe_uv_tool ---------------------------------------------------------


def test_probe_fails_when_uv_tool_dir_fails(tmp_path, monkeypatch):
    tool = load_tool("probe_uv_tool")
    seen = []

    def fake(command, env):
        seen.append((command, env))
        return subprocess.CompletedProcess(command, 2, "", "error: no tool dir")

    monkeypatch.setattr(tool, "run", fake)
    with pytest.raises(tool.ProbeError, match="uv tool dir"):
        tool.probe(tmp_path / "w.whl", False, "/fake/uv")
    assert not any(command[1:3] == ["tool", "install"] for command, _ in seen)


def test_probe_scrubs_virtualenv_and_python_variables(tmp_path, monkeypatch):
    tool = load_tool("probe_uv_tool")
    for key in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT_ENVIRONMENT"):
        monkeypatch.setenv(key, "/leak")
    envs = []

    def fake(command, env):
        envs.append(env)
        return subprocess.CompletedProcess(command, 2, "", "stop")

    monkeypatch.setattr(tool, "run", fake)
    with pytest.raises(tool.ProbeError):
        tool.probe(tmp_path / "w.whl", True, "/fake/uv")
    assert envs
    for env in envs:
        leaked = [
            k
            for k in env
            if k in {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"} or k.startswith("PYTHON")
        ]
        assert leaked == [], leaked


# --- probe_uv_tool: the disposable profile ignores interpreter overrides -------


@pytest.mark.parametrize("explicit", [False, True])
def test_probe_env_clears_python_and_environment_overrides(tmp_path, explicit):
    probe = load_tool("probe_uv_tool")
    environ = {
        "PATH": "/usr/bin",
        "UV_PYTHON": "3.11",
        "UV_PYTHON_PREFERENCE": "only-system",
        "UV_PYTHON_INSTALL_DIR": "/elsewhere",
        "UV_TOOL_DIR": "/elsewhere/tools",
        "UV_TOOL_BIN_DIR": "/elsewhere/bin",
        "PYTHONPATH": "/elsewhere/lib",
        "VIRTUAL_ENV": "/elsewhere/venv",
        "UV_PROJECT_ENVIRONMENT": "/elsewhere/env",
        "CONDA_PREFIX": "/elsewhere/conda",
        "XDG_BIN_HOME": "/elsewhere/xdg-bin",
        "XDG_DATA_HOME": "/elsewhere/xdg-data",
    }
    env = probe.probe_env(environ, tmp_path / "home", tmp_path / "base", explicit)
    assert env["PATH"] == "/usr/bin"
    assert env["HOME"] == str(tmp_path / "home")
    leaked = {key for key in environ if key != "PATH"} & set(env)
    expected = {"UV_TOOL_DIR", "UV_TOOL_BIN_DIR"} if explicit else set()
    assert leaked == expected
    if explicit:
        assert env["UV_TOOL_DIR"] == str(tmp_path / "base" / "tools")
        assert env["UV_TOOL_BIN_DIR"] == str(tmp_path / "base" / "bin")
