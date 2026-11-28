"""M5 install smoke: the disposable profile hides every existing eatlas."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from _tools import load_tool


@pytest.fixture(scope="module")
def smoke():
    return load_tool("install_smoke")


def test_profile_environment_points_every_user_directory_into_the_profile(
    smoke, tmp_path
):
    uv = tmp_path / "uvbin" / ("uv.exe" if os.name == "nt" else "uv")
    env = smoke.profile_env(
        tmp_path / "p", uv, {"PATH": "/somewhere", "SYSTEMROOT": r"C:\Windows"}
    )
    home = tmp_path / "p" / "home"
    for key in (
        "HOME",
        "USERPROFILE",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
    ):
        assert Path(env[key]).is_relative_to(home), key
    assert Path(env["UV_TOOL_BIN_DIR"]) == tmp_path / "p" / "bin"
    assert Path(env["UV_TOOL_DIR"]) == tmp_path / "p" / "tools"
    assert "XDG_BIN_HOME" not in env


def test_path_keeps_uv_and_the_system_but_not_the_caller_or_the_tool_bin(
    smoke, tmp_path
):
    uv = tmp_path / "uvbin" / ("uv.exe" if os.name == "nt" else "uv")
    env = smoke.profile_env(
        tmp_path / "p",
        uv,
        {"PATH": os.pathsep.join(["/venv/bin", "/home/x/.local/bin"])},
    )
    parts = env["PATH"].split(os.pathsep)
    assert parts[0] == str(uv.parent)
    assert "/venv/bin" not in parts and "/home/x/.local/bin" not in parts
    assert str(tmp_path / "p" / "bin") not in parts


def test_caller_variables_that_could_leak_state_are_dropped(smoke, tmp_path):
    base = {
        "PATH": "/x",
        "VIRTUAL_ENV": "/venv",
        "UV_TOOL_BIN_DIR": "/elsewhere",
        "UV_PROJECT_ENVIRONMENT": "/env",
        "PYTHONPATH": "/src",
        "XDG_BIN_HOME": "/bin2",
        "CODEX_HOME": "/codex",
        "CLAUDE_CONFIG_DIR": "/claude",
        "EATLAS_FIXED_CLOCK": "2025-01-01T00:00:00Z",
        "UV_CACHE_DIR": "/cache",
    }
    env = smoke.profile_env(tmp_path / "p", tmp_path / "uv", base)
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "XDG_BIN_HOME"):
        assert key not in env, key
    assert "CODEX_HOME" not in env and "CLAUDE_CONFIG_DIR" not in env
    assert env["UV_TOOL_BIN_DIR"] != "/elsewhere"
    assert env["UV_CACHE_DIR"] == "/cache"
    assert smoke.profile_env(tmp_path / "p", tmp_path / "uv", {"PATH": "/x"})[
        "UV_CACHE_DIR"
    ] == str(tmp_path / "p" / "uv-cache")


def test_failed_steps_make_the_report_fail(smoke):
    report = smoke.Report()
    report.step("one", True, "fine")
    assert report.ok
    report.step("two", False, "broken")
    assert not report.ok
    assert [item["name"] for item in report.steps] == ["one", "two"]
    assert report.steps[1] == {"name": "two", "ok": False, "detail": "broken"}


def test_leftover_files_lists_every_file_left_in_the_profile(smoke, tmp_path):
    home = tmp_path / "home"
    (home / ".agents" / "skills").mkdir(parents=True)
    assert smoke.leftover_files(home) == []
    (home / "Library" / "x").mkdir(parents=True)
    (home / "Library" / "x" / "config.json").write_text("{}", encoding="utf-8")
    assert smoke.leftover_files(home) == ["Library/x/config.json"]


def test_powershell_startup_cache_is_not_counted_as_a_leftover(smoke, tmp_path):
    # Running run.ps1 makes PowerShell cache its startup data in the profile home.
    home = tmp_path / "home"
    cache = home / "AppData" / "Local" / "Microsoft" / "PowerShell"
    cache.mkdir(parents=True)
    (cache / "StartupProfileData-NonInteractive").write_bytes(b"\0")
    assert smoke.leftover_files(home) == []
    (home / "AppData" / "Local" / "evidence-atlas").mkdir(parents=True)
    (home / "AppData" / "Local" / "evidence-atlas" / "config.json").write_text("{}")
    assert smoke.leftover_files(home) == ["AppData/Local/evidence-atlas/config.json"]
    assert smoke.foreign_files(home) == [
        "AppData/Local/Microsoft/PowerShell/StartupProfileData-NonInteractive"
    ]
