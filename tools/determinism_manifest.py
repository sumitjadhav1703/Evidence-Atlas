"""Hash fixed-clock Evidence Atlas packs so CI lanes can compare their bytes.

Every case runs the installed CLI (`python -m evidence_atlas capture`) with
EATLAS_FIXED_CLOCK set. The manifest lists the SHA-256 and size of each pack
file, keyed by forward-slash paths. It holds no lane, OS, Python, or path
information, so identical manifests mean identical bytes.

Usage: python tools/determinism_manifest.py [--out FILE] [--fixtures DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "m1"
CLOCK = "2025-05-11T12:30:00Z"
SCHEMA = "determinism-manifest/1"
SUFFIXES = {".html", ".txt"}
WORKDIR_NAME = "path with spaces \u092a\u0941\u0923\u0947"

# Cases that read standard input. CRLF bytes catch newline translation.
STDIN_CASES = {
    "stdin:text-crlf": (
        ("--format", "text"),
        "Line one\r\nLine two\r\n\u00dcn\u00efcode \u092a\u0941\u0923\u0947\r\n".encode(),
    ),
    # Broken nesting makes libxml2 report recoveries, a path the valid fixtures never reach.
    "stdin:html-malformed": (
        ("--format", "html"),
        b"<p><b>bold</p></b><div><span>text</div><table><tr><td>cell</table><p>end",
    ),
    "stdin:html-crlf": (
        ("--format", "html"),
        "<h1>Title</h1>\r\n<p>w\u00f6rld</p>\r\n".encode(),
    ),
}
HIGH_RECALL_CASE = ("hidden-instruction.html", "hidden-instruction.html#high-recall")


class CaptureError(RuntimeError):
    """A capture command could not run."""


def _run_capture(
    arguments: Sequence[str], run: Path, clock: str, stdin: bytes | None
) -> int:
    command = [
        sys.executable,
        "-m",
        "evidence_atlas",
        "capture",
        *arguments,
        "--out",
        str(run),
        "--json",
    ]
    env = {**os.environ, "EATLAS_FIXED_CLOCK": clock}
    try:
        result = subprocess.run(
            command,
            input=stdin,
            env=env,
            capture_output=True,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CaptureError(f"cannot run {' '.join(command[:4])}: {error}") from error
    if result.returncode != 0:
        # The manifest records only the exit code; the reason goes to stderr.
        detail = (result.stderr or b"").decode("utf-8", "replace").strip()[-2000:]
        print(
            f"capture into {run.name} exited {result.returncode}: {detail or '(no stderr)'}",
            file=sys.stderr,
        )
    return result.returncode


# Cases whose capture is meant to end with a nonzero status. An empty input
# writes an empty pack and exits 3, like URL capture (audit M18).
EXPECTED_EXIT = {"empty.txt": 3}


def capture_cases(
    workdir: Path,
    fixtures: Path = FIXTURES,
    clock: str = CLOCK,
    extras: bool = True,
) -> dict[str, tuple[int, Path]]:
    """Capture each fixture (and the extra cases) and return exit code and run directory."""
    workdir.mkdir(parents=True, exist_ok=True)
    names = sorted(p.name for p in fixtures.iterdir() if p.suffix in SUFFIXES)
    if not names:
        raise CaptureError(f"no .html or .txt fixtures in {fixtures}")
    cases: dict[str, tuple[int, Path]] = {}

    def run_case(
        name: str, arguments: Sequence[str], stdin: bytes | None = None
    ) -> None:
        run = workdir / f"run-{len(cases) + 1:03d}"
        cases[name] = (_run_capture(arguments, run, clock, stdin), run)

    for name in names:
        run_case(name, [str(fixtures / name)])
    if extras:
        source, label = HIGH_RECALL_CASE
        if source in names:
            run_case(label, [str(fixtures / source), "--high-recall"])
        for label, (options, payload) in STDIN_CASES.items():
            run_case(label, ["-", *options], stdin=payload)
    return cases


def hash_runs(cases: dict[str, tuple[int, Path]], clock: str) -> dict[str, object]:
    result: dict[str, object] = {}
    for name in sorted(cases):
        exit_code, run = cases[name]
        files: dict[str, dict[str, object]] = {}
        if run.is_dir():
            for path in sorted(p for p in run.rglob("*") if p.is_file()):
                data = path.read_bytes()
                files[path.relative_to(run).as_posix()] = {
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                }
        entry: dict[str, object] = {"exit_code": exit_code, "files": files}
        if name in EXPECTED_EXIT:
            entry["expected_exit"] = EXPECTED_EXIT[name]
        result[name] = entry
    return {"schema": SCHEMA, "clock": clock, "cases": result}


def serialize(manifest: dict[str, object]) -> bytes:
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_manifest(
    workdir: Path,
    fixtures: Path = FIXTURES,
    clock: str = CLOCK,
    extras: bool = True,
) -> dict[str, object]:
    return hash_runs(capture_cases(workdir, fixtures, clock, extras), clock)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out", type=Path, help="write the manifest here (default: stdout)"
    )
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--clock", default=CLOCK)
    parser.add_argument(
        "--packs",
        type=Path,
        help="also copy every pack here, one folder per case, for diagnosing a difference",
    )
    parser.add_argument(
        "--no-extras", action="store_true", help="skip stdin and high-recall cases"
    )
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="eatlas-det-") as parent:
            cases = capture_cases(
                Path(parent) / WORKDIR_NAME,
                args.fixtures,
                args.clock,
                not args.no_extras,
            )
            manifest = hash_runs(cases, args.clock)
            if args.packs:
                for name, (_, run) in cases.items():
                    if run.is_dir():
                        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
                        copy_pack(run, args.packs / safe)
        data = serialize(manifest)
        if args.out:
            write_atomic(args.out, data)
            print(f"wrote {args.out} ({len(manifest['cases'])} cases)")
        else:
            sys.stdout.buffer.write(data)
    except (CaptureError, OSError) as error:
        print(f"determinism manifest failed: {error}", file=sys.stderr)
        return 2
    # A capture that exited unexpectedly hashed nothing, so the manifest proves nothing.
    unexpected = sorted(
        name
        for name, (code, _) in cases.items()
        if code != EXPECTED_EXIT.get(name.split("#", 1)[0], 0)
    )
    if unexpected:
        print(
            "determinism manifest failed: unexpected exit code for "
            + ", ".join(unexpected),
            file=sys.stderr,
        )
        return 1
    return 0


def copy_pack(run: Path, target: Path) -> None:
    """Replace this case's previous copy, so a rerun never mixes old and new files."""
    if target.is_symlink() or target.is_file():
        raise CaptureError(f"{target} exists and is not a pack directory")
    if target.is_dir():
        shutil.rmtree(target)
    shutil.copytree(run, target)


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise IsADirectoryError(f"{path} is a directory")
    staged = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        staged.write_bytes(data)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
