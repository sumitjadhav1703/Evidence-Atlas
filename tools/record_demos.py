"""Record the README GIFs from docs/assets/tapes/*.tape with VHS.

    uv run --locked python tools/record_demos.py

It builds the wheel from this checkout, installs it with the hash-pinned
runtime dependencies into a scratch venv, puts that `eatlas` first on PATH and
runs `vhs` on each tape in an empty /tmp/eatlas-demo folder, with HOME and the
XDG folders pointed at a scratch directory. Each GIF is copied to
docs/assets/ and must stay under MAX_BYTES.

VHS (with ttyd and ffmpeg) must already be installed, for example with
`brew install vhs`. This script never downloads or installs it.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
TAPES = ASSETS / "tapes"
# A fixed, neutral folder: `eatlas capture` prints the pack's absolute path.
STAGE = Path("/tmp/eatlas-demo")
MAX_BYTES = 3_000_000


def output_name(tape: Path) -> str:
    """The GIF file name from the tape's single `Output` line."""
    names = re.findall(r"(?m)^Output\s+(\S+\.gif)\s*$", tape.read_text("utf-8"))
    if len(names) != 1 or "/" in names[0]:
        raise SystemExit(f"{tape.name}: needs exactly one `Output <name>.gif` line")
    return names[0]


def check_size(gif: Path) -> None:
    size = gif.stat().st_size
    if size > MAX_BYTES:
        raise SystemExit(f"{gif.name} is {size:,} bytes, over {MAX_BYTES:,}")


def fresh_stage() -> None:
    if STAGE.is_symlink() or (STAGE.exists() and not STAGE.is_dir()):
        raise SystemExit(f"{STAGE} exists and is not a plain folder; remove it")
    shutil.rmtree(STAGE, ignore_errors=True)
    STAGE.mkdir(mode=0o700)


def run(*args: str) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def install_wheel(scratch: Path) -> Path:
    dist, venv = scratch / "dist", scratch / "venv"
    run("uv", "build", "--wheel", "--out-dir", str(dist))
    run("uv", "venv", "--no-python-downloads", "--python", "3.13", str(venv))
    python = str(venv / "bin" / "python")
    run("uv", "pip", "install", "--python", python, "--only-binary", ":all:",
        "--require-hashes", "-r", "requirements-release.txt")  # fmt: skip
    [wheel] = dist.glob("evidence_atlas-*.whl")
    run("uv", "pip", "install", "--python", python, "--no-deps", str(wheel))
    return venv / "bin"


def main() -> int:
    if sys.platform == "win32":
        raise SystemExit("VHS recording needs a POSIX shell")
    vhs = shutil.which("vhs")
    if vhs is None:
        raise SystemExit("vhs not found; install it first (brew install vhs)")
    tapes = sorted(TAPES.glob("*.tape"))
    with tempfile.TemporaryDirectory(prefix="eatlas-record-") as directory:
        scratch = Path(directory)
        bin_dir = install_wheel(scratch)
        home = scratch / "home"
        home.mkdir()
        env = {
            **os.environ,
            "PATH": os.pathsep.join([str(bin_dir), os.environ.get("PATH", "")]),
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_STATE_HOME": str(home / ".local" / "state"),
        }
        for tape in tapes:
            name = output_name(tape)
            fresh_stage()
            subprocess.run([vhs, str(tape)], cwd=STAGE, env=env, check=True)
            gif = STAGE / name
            check_size(gif)
            shutil.copyfile(gif, ASSETS / name)
            print(f"wrote {ASSETS / name} ({gif.stat().st_size:,} bytes)")
        shutil.rmtree(STAGE, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
