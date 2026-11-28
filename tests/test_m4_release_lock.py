"""M4 lock drift gate: requirements-release.txt must equal the uv.lock export."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _tools import ROOT, TOOLS, load_tool

SAMPLE = (
    b"aiohttp==3.14.5 \\\n"
    b"    --hash=sha256:" + b"a" * 64 + b" \\\n"
    b"    --hash=sha256:" + b"b" * 64 + b"\n"
    b"    # via evidence-atlas\n"
    b"click==8.5.1 \\\n"
    b"    --hash=sha256:" + b"c" * 64 + b"\n"
)


@pytest.fixture(scope="module")
def tool():
    return load_tool("check_release_lock")


def test_matching_bytes_report_no_difference(tool):
    assert tool.diff_release_lock(SAMPLE, SAMPLE) == ""


def test_changed_hash_yields_readable_unified_diff(tool):
    changed = SAMPLE.replace(b"a" * 64, b"d" * 64)
    diff = tool.diff_release_lock(SAMPLE, changed)
    assert diff.startswith("--- requirements-release.txt")
    assert "+++ uv export" in diff
    assert "-    --hash=sha256:" + "a" * 64 in diff
    assert "+    --hash=sha256:" + "d" * 64 in diff


def test_changed_pin_is_reported(tool):
    changed = SAMPLE.replace(b"click==8.5.1", b"click==8.5.2")
    diff = tool.diff_release_lock(SAMPLE, changed)
    assert "-click==8.5.1" in diff and "+click==8.5.2" in diff


def test_line_endings_are_not_silently_normalized(tool):
    crlf = SAMPLE.replace(b"\n", b"\r\n")
    diff = tool.diff_release_lock(SAMPLE, crlf)
    assert diff, "CRLF bytes must not compare equal to LF bytes"


def test_trailing_newline_difference_is_reported(tool):
    assert tool.diff_release_lock(SAMPLE, SAMPLE.rstrip(b"\n"))


def test_main_returns_zero_when_files_match(tool, tmp_path, capsys):
    release = tmp_path / "requirements-release.txt"
    release.write_bytes(SAMPLE)
    code = tool.main(["--release-file", str(release)], export=lambda root: SAMPLE)
    assert code == 0
    assert "OK" in capsys.readouterr().out


def test_main_returns_one_and_prints_diff_on_drift(tool, tmp_path, capsys):
    release = tmp_path / "requirements-release.txt"
    release.write_bytes(SAMPLE.replace(b"a" * 64, b"d" * 64))
    code = tool.main(["--release-file", str(release)], export=lambda root: SAMPLE)
    out = capsys.readouterr()
    assert code == 1
    assert "-    --hash=sha256:" + "d" * 64 in out.out
    assert "uv export" in out.err


def test_main_returns_two_when_export_fails(tool, tmp_path, capsys):
    release = tmp_path / "requirements-release.txt"
    release.write_bytes(SAMPLE)

    def fail(root):
        raise tool.ExportError("uv is not installed")

    assert tool.main(["--release-file", str(release)], export=fail) == 2
    assert "uv is not installed" in capsys.readouterr().err


def test_main_returns_two_when_release_file_is_missing(tool, tmp_path, capsys):
    code = tool.main(
        ["--release-file", str(tmp_path / "missing.txt")], export=lambda root: SAMPLE
    )
    assert code == 2
    assert "missing.txt" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_live_release_file_matches_locked_export():
    result = subprocess.run(
        [sys.executable, str(TOOLS / "check_release_lock.py")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.strip().startswith("OK")


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_live_check_fails_for_an_edited_copy(tmp_path: Path):
    copy = tmp_path / "requirements-release.txt"
    text = (ROOT / "requirements-release.txt").read_bytes()
    copy.write_bytes(text.replace(b"click==", b"click==9", 1))
    result = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "check_release_lock.py"),
            "--release-file",
            str(copy),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 1
    assert "-click==9" in result.stdout
    assert "+click==8" in result.stdout
