"""M4 demo: a transcript recorded from the real CLI and a GIF rendered from it."""

from __future__ import annotations

import ast
import importlib.util
import re
import struct
import sys
import tomllib

import pytest
from _tools import BENCH, ROOT, load_bench

needs_terminal = pytest.mark.skipif(
    sys.platform == "win32", reason="recording needs a POSIX pseudo-terminal"
)

ASSETS = ROOT / "docs" / "assets"
RENDER = BENCH / "render_gif.py"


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
    assert lines[0] == "$ eatlas capture article.html --out RUN"
    assert "RUN (ok)" in lines
    assert "[S1#B4] The median leaf width was 32 mm in week four." in lines
    bad = lines.index("1:1 quote_mismatch [S1#B4]")
    assert lines[bad + 1] == "[exit 4]"
    good = lines.index("1:1 verified [S1#B4]")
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


def test_committed_gif_is_a_valid_multi_frame_animation():
    data = (ASSETS / "demo.gif").read_bytes()
    assert len(data) < 300_000
    width, height, frames = gif_frames(data)
    transcript = (ASSETS / "demo-transcript.txt").read_text(encoding="utf-8")
    assert frames == transcript.count("\n\n") + 1
    assert width > 300 and height > 150


def test_gif_renderer_is_a_standalone_script_with_one_pinned_dependency():
    source = RENDER.read_text(encoding="utf-8")
    block = re.search(r"^# /// script\n(.*?)^# ///$", source, re.DOTALL | re.MULTILINE)
    assert block, "missing PEP 723 inline metadata"
    metadata = tomllib.loads(
        "\n".join(
            line.removeprefix("# ").removeprefix("#")
            for line in block.group(1).splitlines()
        )
    )
    assert metadata["dependencies"] == ["pillow==13.0.0"]
    assert metadata["requires-python"]
    imports = {
        node.module.split(".")[0]
        if isinstance(node, ast.ImportFrom)
        else alias.name.split(".")[0]
        for node in ast.walk(ast.parse(source))
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert imports <= {
        "__future__",
        "argparse",
        "os",
        "pathlib",
        "sys",
        "tempfile",
        "PIL",
    }, imports


def test_the_project_and_its_lock_no_longer_contain_pillow():
    assert "pillow" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert 'name = "pillow"' not in (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert "PIL" not in (ROOT / "bench" / "demo.py").read_text(encoding="utf-8")


def test_renderer_writes_one_frame_per_step(tmp_path):
    pytest.importorskip("PIL.Image")
    spec = importlib.util.spec_from_file_location("eatlas_render_gif", RENDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    transcript = (ASSETS / "demo-transcript.txt").read_text(encoding="utf-8")
    target = tmp_path / "demo.gif"
    module.render_gif(transcript, target)
    width, height, frames = gif_frames(target.read_bytes())
    assert frames == transcript.count("\n\n") + 1
    assert width > 300 and height > 150


def test_renderer_keeps_the_old_gif_when_the_save_fails(tmp_path, monkeypatch):
    # Bug hunt C7: a save that failed partway (ENOSPC) truncated the committed GIF.
    import errno
    import types

    class FailingImage:
        def save(self, fp, **_):
            if hasattr(fp, "write"):
                fp.write(b"GIF89a-partial")
            else:
                with open(fp, "wb") as stream:
                    stream.write(b"GIF89a-partial")
            raise OSError(errno.ENOSPC, "No space left on device")

    pil = types.ModuleType("PIL")
    pil.Image = types.SimpleNamespace(new=lambda *a, **k: FailingImage())
    pil.ImageDraw = types.SimpleNamespace(
        Draw=lambda image: types.SimpleNamespace(text=lambda *a, **k: None)
    )
    pil.ImageFont = types.SimpleNamespace(load_default=lambda size: None)
    monkeypatch.setitem(sys.modules, "PIL", pil)
    spec = importlib.util.spec_from_file_location("eatlas_render_gif_fail", RENDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    target = tmp_path / "demo.gif"
    target.write_bytes(b"GIF89a" + b"\0" * 5000)
    with pytest.raises(OSError, match="No space"):
        module.render_gif("$ eatlas\nok\n[exit 0]\n", target)
    assert target.read_bytes() == b"GIF89a" + b"\0" * 5000
    assert [path.name for path in tmp_path.iterdir()] == ["demo.gif"]
