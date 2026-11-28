"""Record a real CLI session as docs/assets/demo-transcript.txt.

The transcript holds the CLI's own output. Only the report text is written by
hand, exactly as the README shows. Local paths are replaced by RUN.

    uv run --locked python bench/demo.py        # rewrites the transcript
    uv run --script bench/render_gif.py         # renders docs/assets/demo.gif from it
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
FIXTURES = ROOT / "tests" / "fixtures" / "m1"
ASSETS = ROOT / "docs" / "assets"
CLOCK = "2025-05-11T12:30:00Z"
BAD = '"The median leaf width was 99 mm in week four." [S1#B4]'
GOOD = '"The median leaf width was 32 mm in week four." [S1#B4]'

# (displayed command, CLI arguments with {run} and {report}, report text to write first)
STEPS = [
    (
        "eatlas capture article.html --out RUN",
        ["capture", "article.html", "--out", "{run}"],
        None,
    ),
    (
        "eatlas show RUN --source S1 --block B4",
        ["show", "{run}", "--source", "S1", "--block", "B4"],
        None,
    ),
    (
        "eatlas check report.md --run RUN",
        ["check", "{report}", "--run", "{run}"],
        BAD,
    ),
    (
        "eatlas check report.md --run RUN",
        ["check", "{report}", "--run", "{run}"],
        GOOD,
    ),
]


def run_in_terminal(command: list[str], cwd: Path, env: dict) -> tuple[str, int]:
    """Run a command attached to a pseudo-terminal so the CLI prints its human output."""
    import pty

    master, slave = pty.openpty()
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
    chunks = []
    while True:
        try:
            data = os.read(master, 4096)
        except OSError:  # Linux reports EIO when the child closes its side
            break
        if not data:
            break
        chunks.append(data)
    code = process.wait(timeout=120)
    os.close(master)
    return b"".join(chunks).decode("utf-8").replace("\r\n", "\n"), code


def record_transcript(workdir: Path) -> str:
    if sys.platform == "win32":
        raise RuntimeError("recording needs a POSIX pseudo-terminal")
    workdir.mkdir(parents=True, exist_ok=True)
    run, report = workdir / "run", workdir / "report.md"
    # Longest path first, so /private/tmp/... is replaced before its /tmp/... suffix.
    hidden = sorted({str(run), str(run.resolve())}, key=len, reverse=True)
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
        output, code = run_in_terminal(command, FIXTURES, env)
        for secret in hidden:
            output = output.replace(secret, "RUN")
        lines += output.rstrip("\n").split("\n") if output.strip() else []
        lines.append(f"[exit {code}]")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="eatlas-demo-") as directory:
        transcript = record_transcript(Path(directory) / "work")
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "demo-transcript.txt").write_bytes(transcript.encode("utf-8"))
    print(f"wrote {ASSETS / 'demo-transcript.txt'}")
    print("render the GIF with: uv run --script bench/render_gif.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
