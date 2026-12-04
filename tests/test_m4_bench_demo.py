"""M4 demo: a transcript recorded from the real CLI, and the VHS tape and GIF that show it."""

from __future__ import annotations

import importlib.util
import re
import struct
import sys

import pytest
from _tools import ROOT, load_bench

needs_terminal = pytest.mark.skipif(
    sys.platform == "win32", reason="recording needs a POSIX pseudo-terminal"
)

ASSETS = ROOT / "docs" / "assets"
TAPE = ASSETS / "tapes" / "hero.tape"


@pytest.fixture(scope="module")
def demo():
    return load_bench("demo")


@pytest.fixture(scope="module")
def transcript(demo, tmp_path_factory):
    if sys.platform == "win32":
        pytest.skip("recording needs a POSIX pseudo-terminal")
    return demo.record_transcript(tmp_path_factory.mktemp("demo") / "work dir")


@needs_terminal
def test_transcript_shows_the_reject_fix_verify_workflow(transcript):
    lines = transcript.splitlines()
    assert lines[0] == "$ eatlas capture notes.txt --format text --out demo-run"
    assert "demo-run (ok)" in lines
    assert (
        "[S1#B1] The field team counted 12 herons at dawn on the north marsh." in lines
    )
    bad = lines.index("1:10 quote_mismatch [S1#B1]")
    assert lines[bad + 1] == "[exit 4]"
    good = lines.index("1:10 verified [S1#B1]")
    assert lines[good + 1] == "[exit 0]"
    assert bad < good
    assert transcript.endswith("\n") and "\r" not in transcript


@needs_terminal
def test_transcript_is_repeatable_and_free_of_local_paths(demo, transcript, tmp_path):
    again = demo.record_transcript(tmp_path / "another place")
    assert again == transcript
    for leak in ("/private", "/tmp", "/var", "Users", "another place", "work dir"):
        assert leak not in transcript


@needs_terminal
def test_committed_transcript_matches_a_fresh_recording(transcript):
    committed = (ASSETS / "demo-transcript.txt").read_text(encoding="utf-8")
    assert committed == transcript


def gif_frames(data: bytes) -> tuple[int, int, int]:
    """Return (width, height, frame count) by walking GIF blocks with the stdlib."""
    assert data[:6] == b"GIF89a"
    width, height = struct.unpack("<HH", data[6:10])
    flags = data[10]
    position = 13
    if flags & 0x80:
        position += 3 * (2 ** ((flags & 0x07) + 1))

    def skip_sub_blocks(index: int) -> int:
        while data[index]:
            index += data[index] + 1
        return index + 1

    frames = 0
    while True:
        block = data[position]
        if block == 0x3B:
            return width, height, frames
        if block == 0x21:
            position = skip_sub_blocks(position + 2)
        elif block == 0x2C:
            frames += 1
            local = data[position + 9]
            position += 10
            if local & 0x80:
                position += 3 * (2 ** ((local & 0x07) + 1))
            position = skip_sub_blocks(position + 1)
        else:
            raise AssertionError(f"unexpected GIF block 0x{block:02x} at {position}")


def test_committed_gif_is_a_valid_animation_under_three_megabytes():
    data = (ASSETS / "hero.gif").read_bytes()
    assert len(data) < 3_000_000
    width, height, frames = gif_frames(data)
    assert (width, height) == (1100, 440)
    assert frames > 10


def typed(tape: str) -> list[str]:
    """The text of each visible Type command, in order (Hide to Show is skipped)."""
    shown, lines = True, []
    for line in tape.splitlines():
        if line == "Hide":
            shown = False
        elif line == "Show":
            shown = True
        elif shown and line.startswith("Type "):
            match = re.fullmatch(r'Type (?:"(.*)"|`(.*)`)(?: Enter)?', line)
            assert match, line
            lines.append(match.group(1) or match.group(2))
    return lines


def test_the_tape_runs_the_transcript_commands_on_the_same_files(demo):
    tape = TAPE.read_text(encoding="utf-8")
    assert "Output hero.gif" in tape and "Require eatlas" in tape
    # The hidden setup only writes the two input files, with the transcript's text.
    hidden = tape[tape.index("\nHide\n") : tape.index("\nShow\n")]
    assert f"'{demo.NOTES}' > notes.txt" in hidden
    assert f"'{demo.BAD}' > report.md" in hidden
    commands = typed(tape)
    shown = {step[0] for step in demo.STEPS}
    eatlas = [c.split(";")[0] for c in commands if c.startswith("eatlas ")]
    assert eatlas == [
        "eatlas capture notes.txt --format text --out demo-run",
        "eatlas check report.md --run demo-run",
        "eatlas check report.md --run demo-run",
    ]
    assert set(eatlas) <= shown
    assert f"echo '{demo.GOOD}' > report.md" in commands
    # The tape never types output; everything after a command comes from the CLI.
    assert all(c.split()[0] in {"cat", "eatlas", "echo"} for c in commands)


def test_the_recorder_refuses_oversized_gifs_and_bad_output_lines(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "record_demos", ROOT / "tools" / "record_demos.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.output_name(TAPE) == "hero.gif"
    gif = tmp_path / "big.gif"
    gif.write_bytes(b"x" * (module.MAX_BYTES + 1))
    with pytest.raises(SystemExit, match="over"):
        module.check_size(gif)
    bad = tmp_path / "bad.tape"
    bad.write_text("Output ../escape.gif\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="Output"):
        module.output_name(bad)


def test_the_pillow_renderer_and_old_gif_are_gone():
    assert not (ROOT / "bench" / "render_gif.py").exists()
    assert not (ASSETS / "demo.gif").exists()
    assert "pillow" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert 'name = "pillow"' not in (ROOT / "uv.lock").read_text(encoding="utf-8")
