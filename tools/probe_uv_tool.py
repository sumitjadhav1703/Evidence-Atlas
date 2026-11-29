"""Report what `uv tool install <wheel>` puts on disk, in disposable profiles.

Usage: python tools/probe_uv_tool.py WHEEL [--out FILE]

The probe runs two installs: one with only HOME (and USERPROFILE/APPDATA on
Windows) redirected, so uv picks its default directories, and one with
UV_TOOL_DIR and UV_TOOL_BIN_DIR set. For each it records the bin entry and
the entry script inside the tool environment: path, symlink or hardlink,
Windows reparse point, extension and the result of running `--version`.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path


def describe(path: Path) -> dict:
    info: dict = {
        "path_name": path.name,
        "exists": path.exists(),
        "is_symlink": path.is_symlink(),
    }
    try:
        status = path.lstat()
    except OSError as error:
        info["lstat_error"] = str(error)
        return info
    info["regular_file"] = stat.S_ISREG(status.st_mode)
    info["nlink"] = status.st_nlink
    info["size"] = status.st_size
    info["executable_bit"] = bool(status.st_mode & stat.S_IXUSR)
    attributes = getattr(status, "st_file_attributes", None)
    if attributes is not None:
        info["reparse_point"] = bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    if path.is_symlink():
        target = os.readlink(path)
        info["link_target_is_absolute"] = os.path.isabs(target)
        info["resolves_inside_tool_dir"] = None  # filled by the caller
    return info


def run(command: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        command, env=env, capture_output=True, text=True, timeout=600, check=False
    )


class ProbeError(RuntimeError):
    """uv could not report its tool directories."""


# Variables that would change which directories or interpreter uv picks: an
# active virtual environment (SCRUB), uv's tool directory settings (UV_TOOL*),
# uv's interpreter selection (UV_PYTHON, UV_PYTHON_PREFERENCE and the other
# UV_PYTHON* settings) and the interpreter's own PYTHON* variables.
SCRUB = frozenset({"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "CONDA_PREFIX"})
SCRUB_PREFIXES = ("UV_TOOL", "UV_PYTHON", "PYTHON")


def probe_env(environ: dict, home: Path, base: Path, explicit: bool) -> dict:
    env = {
        key: value
        for key, value in environ.items()
        if not key.startswith(SCRUB_PREFIXES) and key not in SCRUB
    }
    env.pop("XDG_BIN_HOME", None)
    env.pop("XDG_DATA_HOME", None)
    env["HOME"] = str(home)
    if os.name == "nt":
        env["USERPROFILE"] = str(home)
        env["APPDATA"] = str(home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
    if explicit:
        env["UV_TOOL_DIR"] = str(base / "tools")
        env["UV_TOOL_BIN_DIR"] = str(base / "bin")
    return env


def uv_dir(uv: str, env: dict, *extra: str) -> Path:
    """The directory `uv tool dir [extra]` prints. Empty output never becomes '.'."""
    command = [uv, "tool", "dir", *extra]
    result = run(command, env)
    reported = result.stdout.strip()
    if result.returncode != 0 or not reported:
        detail = (result.stderr or "").strip()[-300:] or "no output"
        label = " ".join(["uv", "tool", "dir", *extra])
        raise ProbeError(f"`{label}` exited {result.returncode}: {detail}")
    return Path(reported)


def probe(wheel: Path, explicit: bool, uv: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="eatlas-probe-") as directory:
        base = Path(directory)
        home = base / "home"
        home.mkdir()
        env = probe_env(dict(os.environ), home, base, explicit)
        tool_dir = uv_dir(uv, env)
        bin_dir = uv_dir(uv, env, "--bin")
        installed = run(
            [uv, "tool", "install", "--python", sys.executable, str(wheel)], env
        )
        name = "eatlas.exe" if os.name == "nt" else "eatlas"
        entry = bin_dir / name
        scripts = (
            tool_dir
            / "evidence-atlas"
            / ("Scripts" if os.name == "nt" else "bin")
            / name
        )
        report = {
            "mode": "UV_TOOL_DIR and UV_TOOL_BIN_DIR set"
            if explicit
            else "uv defaults under HOME",
            "install_exit": installed.returncode,
            "bin_dir_relative_to_home": _relative(bin_dir, home, base),
            "tool_dir_relative_to_home": _relative(tool_dir, home, base),
            "bin_dir_on_path": str(bin_dir)
            in os.environ.get("PATH", "").split(os.pathsep),
            "bin_entry": describe(entry),
            "tool_env_entry": describe(scripts),
            "bin_listing": sorted(p.name for p in bin_dir.iterdir())
            if bin_dir.is_dir()
            else None,
        }
        if entry.is_symlink():
            report["bin_entry"]["resolves_inside_tool_dir"] = (
                entry.resolve().is_relative_to(tool_dir.resolve())
            )
        for key, path in (("bin_entry", entry), ("tool_env_entry", scripts)):
            if path.exists():
                done = run(
                    [str(path), "--version"],
                    {
                        "PATH": "",
                        "HOME": str(home),
                        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                    },
                )
                report[key]["version_exit"] = done.returncode
                report[key]["version_output"] = done.stdout.strip()
        if installed.returncode != 0:
            report["install_stderr"] = installed.stderr.strip()[-500:]
        return report


def _relative(path: Path, home: Path, base: Path) -> str:
    for root, label in ((home, "~"), (base, "<profile>")):
        try:
            return f"{label}/{path.relative_to(root).as_posix()}"
        except ValueError:
            continue
    return f"outside the profile: {path.name}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    uv = shutil.which("uv")
    if uv is None:
        print("uv is not on PATH", file=sys.stderr)
        return 2
    try:
        report = {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "uv": run([uv, "--version"], dict(os.environ)).stdout.strip(),
            "probes": [
                probe(args.wheel.resolve(), False, uv),
                probe(args.wheel.resolve(), True, uv),
            ],
        }
    except (ProbeError, OSError, subprocess.SubprocessError) as error:
        print(f"probe failed: {error}", file=sys.stderr)
        return 2
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
