"""M4 demo: a transcript recorded from the real CLI and a GIF rendered from it."""

from __future__ import annotations

import sys

import pytest
from _tools import ROOT, load_bench

needs_terminal = pytest.mark.skipif(
    sys.platform == "win32", reason="recording needs a POSIX pseudo-terminal"
)

ASSETS = ROOT / "docs" / "assets"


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


def test_committed_gif_is_a_valid_multi_frame_animation():
    image_module = pytest.importorskip("PIL.Image")
    path = ASSETS / "demo.gif"
    assert path.read_bytes()[:6] == b"GIF89a"
    assert path.stat().st_size < 300_000
    with image_module.open(path) as gif:
        assert gif.n_frames >= 4


def test_renderer_writes_one_frame_per_step(demo, tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    transcript = (ASSETS / "demo-transcript.txt").read_text(encoding="utf-8")
    target = tmp_path / "demo.gif"
    demo.render_gif(transcript, target)
    with image_module.open(target) as gif:
        assert gif.n_frames == transcript.count("\n\n") + 1
        assert gif.size[0] > 300 and gif.size[1] > 150
