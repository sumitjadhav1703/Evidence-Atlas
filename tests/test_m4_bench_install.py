"""M4 install timing: step bookkeeping is tested here, the real install is run by hand."""

from __future__ import annotations

import pytest
from _tools import load_bench


@pytest.fixture(scope="module")
def install():
    return load_bench("install")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        self.now += 0.5
        return self.now


def test_steps_are_timed_in_order(install):
    seen = []

    def runner(command):
        seen.append(command)
        return 0

    steps = [("one", ["a"]), ("two", ["b", "c"])]
    results = install.run_steps(steps, runner, Clock())
    assert seen == [["a"], ["b", "c"]]
    assert results == [
        {"step": "one", "status": "ok", "exit_code": 0, "seconds": 0.5},
        {"step": "two", "status": "ok", "exit_code": 0, "seconds": 0.5},
    ]


def test_a_failing_step_stops_the_rest_and_says_so(install):
    codes = {"a": 0, "b": 5}
    results = install.run_steps(
        [("one", ["a"]), ("two", ["b"]), ("three", ["c"])],
        lambda command: codes.get(command[0], 0),
        Clock(),
    )
    assert [item["status"] for item in results] == ["ok", "failed", "not run"]
    assert results[1]["exit_code"] == 5
    assert results[2]["seconds"] is None and results[2]["exit_code"] is None


def test_profile_environment_is_isolated_and_excludes_the_tool_directory(
    install, tmp_path
):
    env = install.profile_env(
        tmp_path / "profile", {"PATH": "/usr/bin", "HOME": "/real"}, "/real/cache"
    )
    for key in (
        "HOME",
        "UV_TOOL_DIR",
        "UV_TOOL_BIN_DIR",
        "XDG_DATA_HOME",
        "XDG_CONFIG_HOME",
    ):
        assert str(tmp_path) in env[key]
    assert env["UV_CACHE_DIR"] == "/real/cache"
    assert env["PATH"] == "/usr/bin"
    assert not any(env["UV_TOOL_BIN_DIR"] in part for part in env["PATH"].split(":"))


def test_the_report_lists_what_was_not_tested(install):
    assert any("Windows" in item for item in install.UNTESTED)
    assert any("uvx" in item for item in install.UNTESTED)
    assert any("offline" in item for item in install.UNTESTED)
