"""End-to-end install check of a local wheel with `uv tool install`, off PATH.

Usage: python tools/install_smoke.py WHEEL [--constraints FILE] [--out FILE]

Runs in a disposable profile whose PATH holds only uv and the system
directories. eatlas is called by the absolute path uv reports. Steps:

  install, --version, setup --dry-run (writes no skill files), setup --yes,
  doctor, the skill launcher, an edited skill repaired by doctor --fix,
  a reinstall over the existing install, uninstall (preview changes nothing),
  uninstall --yes (leaves no files in the profile), uv tool uninstall.

Exit codes: 0 every step passed, 1 a step failed, 2 the check could not start.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

DROP = {
    "VIRTUAL_ENV",
    "UV_PROJECT_ENVIRONMENT",
    "PYTHONPATH",
    "PYTHONHOME",
    "XDG_BIN_HOME",
    "CODEX_HOME",
    "CLAUDE_CONFIG_DIR",
    "EATLAS_FIXED_CLOCK",
}
SKILL_FILES = 9


@dataclass
class Report:
    steps: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(item["ok"] for item in self.steps)

    def step(self, name: str, ok: bool, detail: str) -> bool:
        self.steps.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
        return bool(ok)


# Files other programs write into the profile during the smoke. Running run.ps1
# makes PowerShell cache its startup data here; Evidence Atlas never owns it.
FOREIGN = ("AppData/Local/Microsoft/PowerShell/",)


def _files(home: Path) -> list[str]:
    return sorted(
        p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file()
    )


def leftover_files(home: Path) -> list[str]:
    """Files still under the profile home, minus those other programs wrote."""
    return [path for path in _files(home) if not path.startswith(FOREIGN)]


def foreign_files(home: Path) -> list[str]:
    """Files under the profile home that other programs wrote."""
    return [path for path in _files(home) if path.startswith(FOREIGN)]


def system_path() -> list[str]:
    if os.name == "nt":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        return [
            str(Path(root) / "System32"),
            root,
            str(Path(root) / "System32" / "WindowsPowerShell" / "v1.0"),
        ]
    return ["/usr/bin", "/bin"]


def profile_env(profile: Path, uv: Path, base: dict) -> dict:
    env = {
        key: value
        for key, value in base.items()
        if key not in DROP and not key.startswith(("UV_TOOL", "XDG_"))
    }
    home = profile / "home"
    env.update(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "UV_TOOL_DIR": str(profile / "tools"),
            "UV_TOOL_BIN_DIR": str(profile / "bin"),
            # uv's own download cache stays outside the home that uninstall must clean.
            "UV_CACHE_DIR": base.get("UV_CACHE_DIR") or str(profile / "uv-cache"),
            "PATH": os.pathsep.join([str(uv.parent), *system_path()]),
        }
    )
    if os.name == "nt":
        env["APPDATA"] = str(home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
        env["WIN_PD_OVERRIDE_APPDATA"] = env["APPDATA"]
        env["WIN_PD_OVERRIDE_LOCAL_APPDATA"] = env["LOCALAPPDATA"]
    return env


def run(command: Sequence[str], env: dict, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        list(command),
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )


def payload(result: subprocess.CompletedProcess) -> dict:
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def tail(result: subprocess.CompletedProcess) -> str:
    return (result.stderr or result.stdout).strip()[-300:]


def launcher_command(home: Path) -> list[str] | None:
    scripts = home / ".agents" / "skills" / "evidence-atlas" / "scripts"
    if os.name == "nt":
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell is None:
            return None
        return [
            shell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(scripts / "run.ps1"),
        ]
    return ["/bin/sh", str(scripts / "run.sh")]


def smoke(wheel: Path, constraints: Path | None, report: Report) -> None:
    uv_found = shutil.which("uv")
    if uv_found is None:
        raise FileNotFoundError("uv is not on PATH")
    uv = Path(uv_found)
    with tempfile.TemporaryDirectory(prefix="eatlas-smoke-") as directory:
        profile = Path(directory)
        home = profile / "home"
        home.mkdir()
        for agent in (".claude", ".codex"):
            (home / agent).mkdir()
        env = profile_env(profile, uv, os.environ)

        report.step(
            "eatlas absent from PATH",
            shutil.which("eatlas", path=env["PATH"]) is None,
            "no eatlas on the profile PATH",
        )
        install = [str(uv), "tool", "install", "--python", sys.executable]
        if constraints is not None:
            install += ["--constraints", str(constraints)]
        result = run([*install, str(wheel)], env, profile)
        if not report.step("uv tool install", result.returncode == 0, tail(result)):
            return
        bin_dir = Path(
            run([str(uv), "tool", "dir", "--bin"], env, profile).stdout.strip()
        )
        exe = bin_dir / ("eatlas.exe" if os.name == "nt" else "eatlas")
        report.step(
            "entry point",
            exe.exists() and bin_dir == profile / "bin",
            f"{exe.relative_to(profile).as_posix()} exists={exe.exists()} symlink={exe.is_symlink()}",
        )

        result = run([str(exe), "--version"], env, profile)
        report.step(
            "--version",
            result.returncode == 0 and "0.1.0" in result.stdout,
            result.stdout.strip(),
        )

        def skill_files() -> list[Path]:
            return [p for p in (home / ".agents").rglob("*") if p.is_file()] + [
                p for p in (home / ".claude").rglob("*") if p.is_file()
            ]

        result = run([str(exe), "setup", "--dry-run", "--json"], env, profile)
        report.step(
            "setup --dry-run",
            result.returncode == 0
            and payload(result).get("status") == "dry_run"
            and not skill_files(),
            f"status={payload(result).get('status')} skill files={len(skill_files())}",
        )
        result = run([str(exe), "setup", "--yes", "--json"], env, profile)
        data = payload(result)
        report.step(
            "setup --yes",
            result.returncode == 0
            and data.get("status") == "ok"
            and data.get("demo") == {"capture": "ok", "check": "verified"}
            and len(skill_files()) == 2 * SKILL_FILES,
            f"status={data.get('status')} demo={data.get('demo')} skill files={len(skill_files())}",
        )
        result = run([str(exe), "doctor", "--json"], env, profile)
        data = payload(result)
        cli_check = next(
            (c for c in data.get("checks", []) if c.get("code") == "CLI_PATH"), {}
        )
        report.step(
            "doctor",
            result.returncode == 0
            and data.get("status") == "ok"
            and cli_check.get("status") == "info",
            f"status={data.get('status')} CLI_PATH={cli_check.get('status')}",
        )

        command = launcher_command(home)
        if command is None:
            report.step("skill launcher", False, "no PowerShell found")
        else:
            result = run([*command, "--version"], env, profile)
            ok = result.returncode == 0 and "0.1.0" in result.stdout
            detail = f"{Path(command[-1]).name}: exit {result.returncode} {result.stdout.strip() or tail(result)}"
            if not ok:
                detail += f" | shell={Path(command[0]).name} uv tool dir --bin={bin_dir} entry exists={exe.exists()}"
            report.step("skill launcher", ok, detail)

        skill = home / ".agents" / "skills" / "evidence-atlas" / "SKILL.md"
        original = skill.read_bytes()
        skill.write_bytes(original + b"\nlocal edit\n")
        result = run([str(exe), "doctor", "--json"], env, profile)
        drift = any(
            c.get("code") == "SKILL_DRIFT" for c in payload(result).get("checks", [])
        )
        result = run([str(exe), "doctor", "--fix", "--json"], env, profile)
        report.step(
            "edited skill repaired",
            drift
            and skill.read_bytes() == original
            and payload(result).get("status") == "ok",
            f"drift reported={drift} restored={skill.read_bytes() == original}",
        )

        result = run([*install, "--reinstall", str(wheel)], env, profile)
        after = run([str(exe), "doctor", "--json"], env, profile)
        report.step(
            "reinstall over an existing install",
            result.returncode == 0 and payload(after).get("status") == "ok",
            f"reinstall exit {result.returncode}, doctor {payload(after).get('status')}",
        )

        before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        result = run([str(exe), "uninstall", "--json"], env, profile)
        after = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        report.step(
            "uninstall preview",
            result.returncode == 0
            and payload(result).get("status") == "preview"
            and before == after,
            f"status={payload(result).get('status')} files unchanged={before == after}",
        )
        result = run([str(exe), "uninstall", "--yes", "--json"], env, profile)
        left = leftover_files(home)
        kept = {
            Path(entry["path"]).resolve().relative_to(home.resolve()).as_posix()
            for entry in payload(result).get("keep", [])
        }
        report.step(
            "uninstall --yes",
            result.returncode == 0
            and payload(result).get("status") == "uninstalled"
            and set(left) == kept,
            f"status={payload(result).get('status')} left={left} (each one reported as kept)",
        )
        result = run(
            [str(exe), "uninstall", "--purge", "--yes", "--json"], env, profile
        )
        left = leftover_files(home)
        report.step(
            "uninstall --purge --yes",
            result.returncode == 0 and not left,
            f"exit {result.returncode} files left={left}"
            f" (not counted, written by other programs: {foreign_files(home)})",
        )
        result = run([str(uv), "tool", "uninstall", "evidence-atlas"], env, profile)
        report.step(
            "uv tool uninstall",
            result.returncode == 0 and not exe.exists() and not exe.is_symlink(),
            f"exit {result.returncode}, entry removed={not exe.exists()}",
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--constraints", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    report = Report()
    try:
        smoke(
            args.wheel.resolve(),
            args.constraints.resolve() if args.constraints else None,
            report,
        )
    except (OSError, subprocess.SubprocessError) as error:
        print(f"install smoke could not run: {error}", file=sys.stderr)
        return 2
    result = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "constraints": args.constraints.name if args.constraints else None,
        "ok": report.ok,
        "steps": report.steps,
    }
    if args.out:
        args.out.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print("result: PASS" if report.ok else "result: FAIL")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
