"""M5 launchers find a uv-installed eatlas that is not on PATH.

The probe in docs/evidence/M5.md found that `uv tool install` puts the entry in
`uv tool dir --bin` (default `~/.local/bin` on every OS). On Linux and macOS
it is a symlink into the tool environment. On Windows it is a regular .exe.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
SCRIPTS = ROOT / "plugins" / "evidence-atlas" / "skills" / "evidence-atlas" / "scripts"
POSIX = pytest.mark.skipif(os.name == "nt", reason="POSIX launcher")
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


def stub(path: Path, label: str) -> Path:
    """A fake eatlas that reports which copy ran and its arguments."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/bin/sh\necho "{label} $*"\n', encoding="utf-8", newline="\n")
    path.chmod(0o755)
    return path


def fake_uv(bin_dir: Path, answer: Path) -> Path:
    """A fake uv that only answers `uv tool dir --bin`."""
    path = bin_dir / "uv"
    bin_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'#!/bin/sh\nif [ "$1 $2 $3" = "tool dir --bin" ]; then echo "{answer}"; exit 0; fi\nexit 9\n',
        encoding="utf-8",
        newline="\n",
    )
    path.chmod(0o755)
    return path


def run_sh(
    home: Path, path_dirs: list[Path], *args: str
) -> subprocess.CompletedProcess:
    env = {
        "HOME": str(home),
        "PATH": os.pathsep.join([*map(str, path_dirs), "/usr/bin", "/bin"]),
    }
    return subprocess.run(
        ["/bin/sh", str(SCRIPTS / "run.sh"), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@POSIX
def test_eatlas_on_path_wins(tmp_path):
    on_path = stub(tmp_path / "path" / "eatlas", "path")
    stub(tmp_path / "home" / ".local" / "bin" / "eatlas", "home")
    result = run_sh(tmp_path / "home", [on_path.parent], "--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "path --version"


@POSIX
def test_the_uv_tool_bin_directory_is_used_when_eatlas_is_not_on_path(tmp_path):
    tools = tmp_path / "custom-bin"
    target = tools / "eatlas-env" / "bin" / "eatlas"
    stub(target, "uv-bin")
    tools.mkdir(exist_ok=True)
    (tools / "eatlas").symlink_to(target)
    uv_dir = tmp_path / "uv"
    fake_uv(uv_dir, tools)
    result = run_sh(tmp_path / "home", [uv_dir], "check", "a b.md")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "uv-bin check a b.md"


@POSIX
def test_the_default_uv_location_is_used_without_uv_on_path(tmp_path):
    home = tmp_path / "home"
    stub(home / ".local" / "bin" / "eatlas", "default")
    result = run_sh(home, [], "--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "default --version"


@POSIX
def test_a_non_executable_candidate_is_skipped(tmp_path):
    home = tmp_path / "home"
    candidate = stub(home / ".local" / "bin" / "eatlas", "default")
    candidate.chmod(0o644)
    result = run_sh(home, [], "--version")
    assert result.returncode == 5
    error = json.loads(result.stderr)
    assert error["code"] == "CLI_MISSING"
    assert (
        error["next_action"]
        == f"Install the CLI with uv tool install evidence-atlas=={VERSION}, then retry."
    )


@POSIX
def test_missing_cli_returns_a_typed_error(tmp_path):
    result = run_sh(tmp_path / "home", [], "--version")
    assert result.returncode == 5
    assert json.loads(result.stderr)["code"] == "CLI_MISSING"
    assert result.stdout == ""


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell is not installed")
@pytest.mark.skipif(
    os.name == "nt",
    reason="a real eatlas.exe is exercised by tools/install_smoke.py in CI",
)
def test_powershell_launcher_uses_the_default_uv_location(tmp_path):
    home = tmp_path / "home"
    bin_dir = home / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    stub(bin_dir / "eatlas", "default")
    expected = "default --version"
    args = ["--version"]
    env = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": os.environ.get("SYSTEMROOT", "") + r"\System32"
        if os.name == "nt"
        else "/usr/bin:/bin",
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
    }
    result = subprocess.run(
        [
            POWERSHELL,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPTS / "run.ps1"),
            *args,
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert expected in result.stdout + result.stderr


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell is not installed")
def test_powershell_launcher_reports_a_missing_cli(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": os.environ.get("SYSTEMROOT", "") + r"\System32"
        if os.name == "nt"
        else "/usr/bin:/bin",
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
    }
    result = subprocess.run(
        [
            POWERSHELL,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPTS / "run.ps1"),
            "--version",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 5
    assert '"code":"CLI_MISSING"' in result.stderr.replace(" ", "")


def test_doctor_reports_eatlas_on_path(monkeypatch):
    from evidence_atlas import doctor

    monkeypatch.setattr(doctor.shutil, "which", lambda name: f"/opt/bin/{name}")
    check = doctor.cli_location()
    assert check["code"] == "CLI_PATH" and check["status"] == "ok"
    assert check["path"] == str(Path("/opt/bin/eatlas"))


def test_doctor_explains_how_to_reach_eatlas_off_path_without_failing(
    monkeypatch, tmp_path
):
    from evidence_atlas import doctor

    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    check = doctor.cli_location()
    assert check["code"] == "CLI_PATH"
    assert check["status"] == "info"
    assert "uv tool update-shell" in check["next_action"]
    assert "full path" in check["next_action"]
