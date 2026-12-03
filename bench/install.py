"""Time a clean-profile install of a local wheel with uv.

Only the path that was run is reported. The profile is a temporary directory,
the tool bin directory is not on PATH, and uv has network access. The install
runs once on a cold uv cache and once on the cache the first run filled.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path

PATH_TESTED = (
    "uv tool install of a local wheel with network access to PyPI, in a temporary profile; "
    "eatlas is run by absolute path and its tool directory is not on PATH"
)
UNTESTED = [
    "uvx --from <wheel> eatlas setup",
    "pip install --user and pipx install",
    "offline installs (uv tool install --offline found no index metadata in a clean cache)",
    (
        "hash-verified dependency installation through uv tool install (the wheel declares "
        "direct dependencies as version ranges, and versions and hashes are resolved at install "
        "time; the locked, hash-pinned set is requirements-release.txt)"
    ),
    "Windows, Linux and Intel macOS timings",
    "the Skills CLI path (npx skills add)",
]


def run_steps(
    steps: Sequence[tuple[str, list[str]]],
    runner: Callable[[list[str]], int],
    clock: Callable[[], float] = time.perf_counter,
) -> list[dict]:
    results: list[dict] = []
    failed = False
    for name, command in steps:
        if failed:
            results.append(
                {"step": name, "status": "not run", "exit_code": None, "seconds": None}
            )
            continue
        started = clock()
        code = runner(command)
        elapsed = clock() - started
        results.append(
            {
                "step": name,
                "status": "ok" if code == 0 else "failed",
                "exit_code": code,
                "seconds": round(elapsed, 3),
            }
        )
        failed = code != 0
    return results


# Host variables passed through to the install. Everything else, such as
# UV_*, PIP_*, VIRTUAL_ENV, PYTHONPATH, CONDA_*, tokens and EATLAS_*, is dropped
# so host configuration cannot change what the clean profile measures.
PASSTHROUGH = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LANGUAGE",
        "LC_ALL",
        "LC_CTYPE",
        "TERM",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        "all_proxy",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
    }
)


def profile_env(profile: Path, base: dict, uv_cache: str) -> dict:
    home = profile / "home"
    env = {key: value for key, value in base.items() if key in PASSTHROUGH}
    env.update(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_STATE_HOME": str(home / ".local" / "state"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_BIN_HOME": str(profile / "bin"),
            "UV_TOOL_DIR": str(profile / "tools"),
            "UV_TOOL_BIN_DIR": str(profile / "bin"),
            "UV_CACHE_DIR": uv_cache,
            "EATLAS_FIXED_CLOCK": "2025-05-11T12:30:00Z",
        }
    )
    return env


def one_install(wheel: Path, python: str, cache: str) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix="eatlas-install-") as directory:
        profile = Path(directory)
        (profile / "home").mkdir()
        env = profile_env(profile, os.environ, cache)
        exe = profile / "bin" / ("eatlas.exe" if os.name == "nt" else "eatlas")

        def runner(command: list[str]) -> int:
            done = subprocess.run(
                command,
                cwd=profile,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=900,
            )
            if done.returncode != 0:
                print(
                    f"{' '.join(command[:3])}: {done.stderr.strip()[-400:]}",
                    file=sys.stderr,
                )
            return done.returncode

        steps = [
            (
                "uv tool install",
                ["uv", "tool", "install", "--python", python, str(wheel)],
            ),
            ("eatlas --version", [str(exe), "--version"]),
            ("setup --dry-run", [str(exe), "setup", "--dry-run", "--json"]),
            ("setup --yes", [str(exe), "setup", "--yes", "--json"]),
            ("doctor", [str(exe), "doctor", "--json"]),
            ("setup --uninstall", [str(exe), "setup", "--uninstall", "--json"]),
        ]
        return run_steps(steps, runner)


def run_install(wheel: Path, environment: dict) -> dict:
    version = subprocess.run(
        ["uv", "--version"], capture_output=True, text=True, check=True, timeout=60
    ).stdout.strip()
    python = getattr(sys, "_base_executable", sys.executable)
    runs = []
    with tempfile.TemporaryDirectory(prefix="eatlas-uv-cache-") as cache:
        for label in ("cold cache", "warm cache"):
            steps = one_install(wheel, python, cache)
            runs.append(
                {
                    "cache": label,
                    "steps": steps,
                    "total_seconds": round(
                        sum(item["seconds"] or 0 for item in steps), 3
                    ),
                    "all_ok": all(item["status"] == "ok" for item in steps),
                }
            )
    return {
        "schema": "bench-install/1",
        "environment": {**environment, "uv": version},
        "path_tested": PATH_TESTED,
        "wheel": wheel.name,
        "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "runs": runs,
        "all_ok": all(run["all_ok"] for run in runs),
        "untested": UNTESTED,
    }
