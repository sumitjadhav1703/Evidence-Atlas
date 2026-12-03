# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow==13.0.0"]
# ///
"""Render docs/assets/demo-transcript.txt as docs/assets/demo.gif.

Pillow is not a project dependency. This script declares it inline, so run it with:

    uv run --script bench/render_gif.py

Record a fresh transcript first with `uv run --locked python bench/demo.py`.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "docs" / "assets"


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

    def frame(count: int):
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
    # Save beside the target and replace it, so a failed save keeps the old GIF.
    handle, temporary = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            frames[0].save(
                stream,
                format="GIF",
                save_all=True,
                append_images=frames[1:],
                duration=durations,
                loop=0,
                optimize=False,
            )
        # mkstemp creates 0600; keep the readable mode of a normal file.
        os.chmod(temporary, target.stat().st_mode & 0o777 if target.exists() else 0o644)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--transcript", type=Path, default=ASSETS / "demo-transcript.txt"
    )
    parser.add_argument("--out", type=Path, default=ASSETS / "demo.gif")
    args = parser.parse_args()
    render_gif(args.transcript.read_text(encoding="utf-8"), args.out)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
