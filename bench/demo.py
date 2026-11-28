"""Record a real CLI session and render it as a short GIF.

The transcript holds the CLI's own output. Only the report text is written by
hand, exactly as the README shows. Local paths are replaced by RUN.

    python bench/demo.py          # rewrites docs/assets/demo-transcript.txt and demo.gif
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


def render_gif(transcript: str, target: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    steps = transcript.rstrip("\n").split("\n\n")
    lines = [line for step in steps for line in [*step.split("\n"), ""]][:-1]
    font = ImageFont.load_default(size=11)
    cell_width, cell_height, pad = 10, 21, 16
    columns = max(len(line) for line in lines) + 2
    height = (len(lines) + 1) * cell_height + 2 * pad
    size = (columns * cell_width + 2 * pad, height)
    colors = {"prompt": (130, 220, 130), "bad": (240, 120, 120), "dim": (140, 140, 150)}

    def color(line: str) -> tuple[int, int, int]:
        if line.startswith("$ "):
            return colors["prompt"]
        if line.startswith("[exit"):
            return colors["dim"] if line == "[exit 0]" else colors["bad"]
        if "quote_mismatch" in line:
            return colors["bad"]
        return (225, 225, 230)

    def frame(count: int) -> Image.Image:
        image = Image.new("RGB", size, (24, 26, 32))
        draw = ImageDraw.Draw(image)
        for row, line in enumerate(lines[:count]):
            for column, char in enumerate(line):
                if char != " ":
                    draw.text(
                        (pad + column * cell_width, pad + row * cell_height),
                        char,
                        font=font,
                        fill=color(line),
                    )
        return image

    counts, seen = [], 0
    for step in steps:
        seen += len(step.split("\n")) + 1
        counts.append(min(seen - 1, len(lines)))
    frames = [frame(count) for count in counts]
    durations = [1600] * (len(counts) - 1) + [4000]
    target.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        target,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=False,
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="eatlas-demo-") as directory:
        transcript = record_transcript(Path(directory) / "work")
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "demo-transcript.txt").write_bytes(transcript.encode("utf-8"))
    render_gif(transcript, ASSETS / "demo.gif")
    print(f"wrote {ASSETS / 'demo-transcript.txt'} and {ASSETS / 'demo.gif'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
