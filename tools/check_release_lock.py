"""Fail when requirements-release.txt differs from the locked runtime export.

Exit codes: 0 the files match, 1 they differ (a unified diff is printed),
2 the check could not run (missing uv, failed export, or unreadable file).
Bytes are compared as-is. Nothing is normalized.
"""

from __future__ import annotations

import argparse
import difflib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORT_ARGS = (
    "export",
    "--locked",
    "--no-dev",
    "--no-emit-project",
    "--no-header",
    "--quiet",
)
EXPORT_COMMAND = "uv export --locked --no-dev --no-emit-project --no-header"


class ExportError(RuntimeError):
    """The locked export could not be produced."""


def run_uv_export(root: Path) -> bytes:
    uv = shutil.which("uv")
    if uv is None:
        raise ExportError("uv is not installed or not on PATH")
    try:
        with tempfile.TemporaryDirectory(prefix="eatlas-lock-") as directory:
            target = Path(directory) / "export.txt"
            result = subprocess.run(
                [uv, *EXPORT_ARGS, "--output-file", str(target)],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                raise ExportError(f"`{EXPORT_COMMAND}` failed: {detail}")
            return target.read_bytes()
    except subprocess.TimeoutExpired as error:
        raise ExportError(
            f"`{EXPORT_COMMAND}` timed out after {error.timeout} seconds"
        ) from error
    except OSError as error:
        raise ExportError(f"`{EXPORT_COMMAND}` could not run: {error}") from error


def _decode(data: bytes) -> list[str]:
    # latin-1 maps every byte to one character, so any byte difference
    # (including CR and a missing final newline) stays visible in the diff.
    return data.decode("latin-1").splitlines(keepends=True)


def diff_release_lock(release: bytes, exported: bytes) -> str:
    """Return a unified diff, or an empty string when the bytes are equal."""
    if release == exported:
        return ""
    lines = difflib.unified_diff(
        _decode(release),
        _decode(exported),
        fromfile="requirements-release.txt",
        tofile="uv export",
    )
    text = "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for line in lines
    )
    return text.replace("\r", "\\r") or "(bytes differ without a line-level change)\n"


def main(
    argv: Sequence[str] | None = None,
    export: Callable[[Path], bytes] = run_uv_export,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument(
        "--release-file",
        type=Path,
        default=None,
        help="file to compare (default: <root>/requirements-release.txt)",
    )
    args = parser.parse_args(argv)
    release_file = args.release_file or args.root / "requirements-release.txt"
    try:
        release = release_file.read_bytes()
    except OSError as error:
        print(f"Cannot read {release_file}: {error}", file=sys.stderr)
        return 2
    try:
        exported = export(args.root)
    except ExportError as error:
        print(str(error), file=sys.stderr)
        return 2
    diff = diff_release_lock(release, exported)
    if not diff:
        pins = sum(
            1 for line in _decode(release) if "==" in line and not line[0].isspace()
        )
        print(f"OK {release_file.name} matches `{EXPORT_COMMAND}` ({pins} pins)")
        return 0
    sys.stdout.write(diff)
    print(
        f"{release_file.name} differs from `{EXPORT_COMMAND}`. "
        "Regenerate it with the command in docs/evidence/M4.md.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
