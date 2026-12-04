"""Record a real CLI session as docs/assets/demo-transcript.txt.

The transcript holds the CLI's own output for the README example. Only the
notes and the report are written by hand, exactly as the README shows. The
pack's local path is replaced by demo-run.

    uv run --locked python bench/demo.py           # rewrites the transcript
    uv run --locked python tools/record_demos.py   # records docs/assets/hero.gif

The GIF is recorded by VHS from docs/assets/tapes/hero.tape and runs the same
commands; this transcript is its plain-text, testable copy.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
ASSETS = ROOT / "docs" / "assets"
CLOCK = "2025-05-11T12:30:00Z"
PTY_TIMEOUT = 120.0  # seconds a single step may take before it is killed
NOTES = "The field team counted 12 herons at dawn on the north marsh."
BAD = 'The team "counted 15 herons at dawn" [S1#B1].'
GOOD = 'The team "counted 12 herons at dawn" [S1#B1].'

# (displayed command, CLI arguments with {run} and {report}, report text to write first)
STEPS = [
    (
        "eatlas capture notes.txt --format text --out demo-run",
        ["capture", "notes.txt", "--format", "text", "--out", "{run}"],
        None,
    ),
    (
        "eatlas show demo-run --source S1 --block B1",
        ["show", "{run}", "--source", "S1", "--block", "B1"],
        None,
    ),
    (
        "eatlas check report.md --run demo-run",
        ["check", "{report}", "--run", "{run}"],
        BAD,
    ),
    (
        "eatlas check report.md --run demo-run",
        ["check", "{report}", "--run", "{run}"],
        GOOD,
    ),
]


def run_in_terminal(command: list[str], cwd: Path, env: dict) -> tuple[str, int]:
    """Run a command attached to a pseudo-terminal so the CLI prints its human output.

    Reads wait at most until PTY_TIMEOUT. A step that runs longer is killed and
    raises TimeoutError. Both terminal descriptors are always closed.
    """
    import pty
    import select

    deadline = time.monotonic() + PTY_TIMEOUT
    master, slave = pty.openpty()
    process = None
    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1
        chunks = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"{command[0]} gave no end of output in time")
            ready, _, _ = select.select([master], [], [], min(remaining, 1.0))
            if not ready:
                continue
            try:
                data = os.read(master, 4096)
            except OSError:  # Linux reports EIO when the child closes its side
                break
            if not data:
                break
            chunks.append(data)
        code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
    except BaseException:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        raise
    finally:
        if slave != -1:
            os.close(slave)
        os.close(master)
    return b"".join(chunks).decode("utf-8").replace("\r\n", "\n"), code


def redact(output: str, replacements: list[tuple[str, str]]) -> str:
    for secret, label in replacements:
        output = output.replace(secret, label)
    return output


def record_transcript(workdir: Path) -> str:
    if sys.platform == "win32":
        raise RuntimeError("recording needs a POSIX pseudo-terminal")
    workdir.mkdir(parents=True, exist_ok=True)
    run, report = workdir / "demo-run", workdir / "report.md"
    (workdir / "notes.txt").write_text(NOTES + "\n", encoding="utf-8", newline="\n")
    # Every spelling of the run, report and work paths, longest first, so
    # /private/tmp/... is replaced before its /tmp/... suffix and the run and
    # report paths are replaced before the work directory that holds them.
    labels = {}
    for path, label in ((run, "demo-run"), (report, "report.md"), (workdir, "WORK")):
        for spelling in (str(path), str(path.resolve())):
            labels.setdefault(spelling, label)
    hidden = sorted(labels.items(), key=lambda item: len(item[0]), reverse=True)
    env = {**os.environ, "EATLAS_FIXED_CLOCK": CLOCK}
    blocks = []
    for shown, arguments, report_text in STEPS:
        lines = [f"$ {shown}"]
        if report_text is not None:
            report.write_text(report_text + "\n", encoding="utf-8", newline="\n")
            lines = ["$ cat report.md", report_text, f"$ {shown}"]
        command = [
            sys.executable,
            "-m",
            "evidence_atlas",
            *(a.format(run=run, report=report) for a in arguments),
        ]
        output, code = run_in_terminal(command, workdir, env)
        output = redact(output, hidden)
        lines += output.rstrip("\n").split("\n") if output.strip() else []
        lines.append(f"[exit {code}]")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="eatlas-demo-") as directory:
        transcript = record_transcript(Path(directory) / "work")
    ASSETS.mkdir(parents=True, exist_ok=True)
    target = ASSETS / "demo-transcript.txt"
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_bytes(transcript.encode("utf-8"))
    os.replace(temporary, target)
    print(f"wrote {ASSETS / 'demo-transcript.txt'}")
    print("record the GIF with: uv run --locked python tools/record_demos.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
