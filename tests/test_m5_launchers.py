"""M5 launchers find a uv-installed eatlas that is not on PATH.

The probe in docs/evidence/M5.md found that `uv tool install` puts the entry in
`uv tool dir --bin` (default `~/.local/bin` on every OS). On Linux and macOS
it is a symlink into the tool environment. On Windows it is a regular .exe.
"""

from __future__ import annotations

import json
import os
import re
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
    assert error["details"] is None  # same envelope keys as the CLI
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


# --- Audit L8 and L9: a failed or blank `uv tool dir --bin` is not a path ----


def answering_uv(bin_dir: Path, answer: str, status: int) -> Path:
    """A fake uv whose `tool dir --bin` prints `answer` verbatim and exits `status`.

    The answer is read from a file so blank and whitespace answers survive the
    shell. On Windows the stub is a .cmd file, which Get-Command finds as an
    application through PATHEXT.
    """
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / "answer.txt").write_text(answer, encoding="utf-8", newline="\n")
    if os.name == "nt":
        path = bin_dir / "uv.cmd"
        path.write_text(
            "@echo off\r\n"
            'if not "%1 %2 %3"=="tool dir --bin" exit /b 9\r\n'
            'type "%~dp0answer.txt"\r\n'
            f"exit /b {status}\r\n",
            encoding="utf-8",
            newline="",
        )
        return path
    path = bin_dir / "uv"
    path.write_text(
        '#!/bin/sh\n[ "$1 $2 $3" = "tool dir --bin" ] || exit 9\n'
        f'cat "$(dirname "$0")/answer.txt"\nexit {status}\n',
        encoding="utf-8",
        newline="\n",
    )
    path.chmod(0o755)
    return path


def tool_bin_with_eatlas(root: Path) -> Path:
    tools = root / "tool-bin"
    stub(tools / "eatlas", "uv-bin")
    return tools


@POSIX
def test_l9_a_failing_uv_tool_dir_is_not_used(tmp_path):
    # uv printed a directory but failed: the launcher must not trust the output.
    tools = tool_bin_with_eatlas(tmp_path)
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, f"{tools}\n", status=1)
    result = run_sh(tmp_path / "home", [uv_dir], "--version")
    assert result.returncode == 5, (result.stdout, result.stderr)
    assert json.loads(result.stderr)["code"] == "CLI_MISSING"
    assert result.stdout == ""


@POSIX
def test_l9_a_failing_uv_falls_through_to_the_default_location(tmp_path):
    tools = tool_bin_with_eatlas(tmp_path)
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, f"{tools}\n", status=2)
    home = tmp_path / "home"
    stub(home / ".local" / "bin" / "eatlas", "default")
    result = run_sh(home, [uv_dir], "--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "default --version"


@POSIX
@pytest.mark.parametrize("answer", ["", "\n", "   \n"])
def test_l9_blank_uv_output_never_resolves_to_a_root_eatlas(tmp_path, answer):
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, answer, status=0)
    result = run_sh(tmp_path / "home", [uv_dir], "--version")
    assert result.returncode == 5, (result.stdout, result.stderr)
    assert json.loads(result.stderr)["code"] == "CLI_MISSING"


def test_l9_run_sh_checks_the_uv_exit_status_structurally():
    # Runs on every OS, so Windows CI also guards the POSIX launcher text.
    text = (SCRIPTS / "run.sh").read_text(encoding="utf-8")
    assert 'if bin=$(uv tool dir --bin 2>/dev/null) && [ -n "$bin" ]' in text


def run_ps1(home: Path, path_dirs: list[Path], *args: str):
    system = os.environ.get("SYSTEMROOT", "")
    base = system + r"\System32" if os.name == "nt" else "/usr/bin:/bin"
    env = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": os.pathsep.join([*map(str, path_dirs), base]),
        "SYSTEMROOT": system,
    }
    if os.name == "nt":
        env["PATHEXT"] = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD")
        env["COMSPEC"] = os.environ.get("COMSPEC", system + r"\System32\cmd.exe")
    return subprocess.run(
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


def assert_only_cli_missing(result) -> None:
    # Strict parse: a PowerShell error about an empty or rooted path fails here.
    assert result.returncode == 5, (result.stdout, result.stderr)
    assert json.loads(result.stderr.strip())["code"] == "CLI_MISSING", result.stderr
    assert result.stdout.strip() == ""


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell is not installed")
@pytest.mark.parametrize("answer", ["   \r\n", "\t\n", "\n"])
def test_l8_whitespace_uv_bin_is_not_a_path(tmp_path, answer):
    home = tmp_path / "home"
    home.mkdir()
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, answer, status=0)
    assert_only_cli_missing(run_ps1(home, [uv_dir], "--version"))


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell is not installed")
def test_l8_a_failing_uv_tool_dir_is_not_used_by_powershell(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    tools = tool_bin_with_eatlas(tmp_path)
    (tools / "eatlas.exe").write_bytes(b"not a program")
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, f"{tools}\n", status=1)
    assert_only_cli_missing(run_ps1(home, [uv_dir], "--version"))


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell is not installed")
@pytest.mark.skipif(os.name != "nt", reason="extensionless names are valid on POSIX")
def test_l8_windows_never_runs_an_extensionless_eatlas(tmp_path):
    home = tmp_path / "home"
    stub(home / ".local" / "bin" / "eatlas", "default")
    tools = tool_bin_with_eatlas(tmp_path)
    uv_dir = tmp_path / "uv"
    answering_uv(uv_dir, f"{tools}\r\n", status=0)
    assert_only_cli_missing(run_ps1(home, [uv_dir], "--version"))


def ps1_lines() -> list[str]:
    return (SCRIPTS / "run.ps1").read_text(encoding="utf-8").splitlines()


def test_l8_run_ps1_trims_bin_before_testing_it():
    lines = ps1_lines()
    [assign] = [i for i, line in enumerate(lines) if line.strip().startswith("$Bin =")]
    assert ".Trim()" in lines[assign], lines[assign]
    tests = [i for i, line in enumerate(lines) if re.search(r"-and \$Bin\b", line)]
    assert tests and all(i > assign for i in tests)
    assert not any("$Bin.Trim()" in line for line in lines[assign + 1 :])


def test_l8_run_ps1_uses_only_eatlas_exe_on_windows():
    text = "\n".join(ps1_lines())
    assert "@('eatlas.exe', 'eatlas')" not in text
    assert "$OnWindows = [System.Environment]::OSVersion.Platform -eq 'Win32NT'" in text
    assert "$Name = if ($OnWindows) { 'eatlas.exe' } else { 'eatlas' }" in text
    # Every lookup uses $Name, never a literal extensionless name.
    assert "Get-Command $Name -CommandType Application" in text
    assert "Get-Command eatlas " not in text
    assert text.count("Join-Path $Bin $Name") == 1
    assert text.count("Join-Path $Dir $Name") == 1
