"""M4 cross-OS determinism: fixed-clock pack bytes must be portable and comparable."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _tools import ROOT, TOOLS, load_tool

FIXTURES = ROOT / "tests" / "fixtures" / "m1"
PACK_FILES = {
    "INDEX.md",
    "MANIFEST.json",
    "REPORT_TEMPLATE.md",
    "evidence.json",
    "evidence.md",
    "links.json",
    "sources/S1.md",
}


@pytest.fixture(scope="module")
def maker():
    return load_tool("determinism_manifest")


@pytest.fixture(scope="module")
def comparer():
    return load_tool("determinism_compare")


@pytest.fixture(scope="module")
def runs(maker, tmp_path_factory):
    """Capture every case once into a path with spaces and non-ASCII text."""
    workdir = tmp_path_factory.mktemp("det") / "path with spaces पुणे"
    workdir.mkdir()
    return workdir, maker.capture_cases(workdir)


@pytest.fixture(scope="module")
def manifest(maker, runs):
    return maker.hash_runs(runs[1], maker.CLOCK)


def test_every_fixture_and_the_stdin_cases_are_covered(manifest):
    names = set(manifest["cases"])
    assert {"article.html", "multilingual.txt", "crlf.txt", "empty.txt"} <= names
    assert "hidden-instruction.html#high-recall" in names
    assert {"stdin:text-crlf", "stdin:html-crlf", "stdin:html-malformed"} <= names
    fixtures = {p.name for p in FIXTURES.iterdir() if p.suffix in {".html", ".txt"}}
    assert fixtures <= names


def test_every_case_hashes_the_pack_files(manifest):
    for name, case in manifest["cases"].items():
        # An empty capture exits 3 like URL capture (audit M18).
        assert case["exit_code"] == (3 if name == "empty.txt" else 0), name
        assert set(case["files"]) == PACK_FILES, name
        for entry in case["files"].values():
            assert len(entry["sha256"]) == 64 and entry["bytes"] > 0


def test_pack_bytes_are_utf8_lf_without_bom(runs):
    cases = runs[1]
    for name, (_, run) in cases.items():
        for path in run.rglob("*"):
            if not path.is_file():
                continue
            data = path.read_bytes()
            assert not data.startswith(b"\xef\xbb\xbf"), (name, path.name)
            assert b"\r" not in data, (name, path.name)
            data.decode("utf-8")


def test_pack_bytes_do_not_embed_the_working_directory(runs):
    workdir, cases = runs
    needles = {
        str(workdir),
        str(workdir.resolve()),
        workdir.as_posix(),
        workdir.resolve().as_posix(),
        str(workdir).replace("\\", "\\\\"),
        workdir.name,
    }
    for name, (_, run) in cases.items():
        for path in run.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                for needle in needles:
                    assert needle not in text, (name, path.name, needle)


def test_manifest_keys_use_forward_slashes_and_sorted_order(maker, manifest):
    data = maker.serialize(manifest)
    assert data.endswith(b"\n") and b"\r" not in data
    assert not data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8")
    assert "\\\\" not in text
    loaded = json.loads(text)
    assert text == json.dumps(loaded, indent=2, sort_keys=True) + "\n"
    for case in loaded["cases"].values():
        assert all("\\" not in key for key in case["files"])


def test_a_second_run_in_another_directory_has_identical_bytes(
    maker, manifest, tmp_path
):
    other = tmp_path / "another run"
    other.mkdir()
    again = maker.hash_runs(maker.capture_cases(other), maker.CLOCK)
    assert maker.serialize(again) == maker.serialize(manifest)


def test_a_changed_fixture_changes_only_its_own_case(maker, tmp_path):
    for name in ("article.html", "multilingual.txt"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    base = maker.build_manifest(tmp_path / "w1", fixtures=tmp_path, extras=False)
    (tmp_path / "article.html").write_bytes(
        (tmp_path / "article.html").read_bytes().replace(b"leaf", b"leaves", 1)
    )
    changed = maker.build_manifest(tmp_path / "w2", fixtures=tmp_path, extras=False)
    assert base["cases"]["multilingual.txt"] == changed["cases"]["multilingual.txt"]
    assert base["cases"]["article.html"] != changed["cases"]["article.html"]


def test_the_clock_is_part_of_the_manifest_and_changes_the_bytes(maker, tmp_path):
    shutil.copy(FIXTURES / "article.html", tmp_path / "article.html")
    one = maker.build_manifest(tmp_path / "w1", fixtures=tmp_path, extras=False)
    two = maker.build_manifest(
        tmp_path / "w2",
        fixtures=tmp_path,
        extras=False,
        clock="2026-01-02T03:04:05Z",
    )
    assert one["clock"] != two["clock"]
    assert one["cases"]["article.html"] != two["cases"]["article.html"]


def test_command_line_writes_the_manifest_file(tmp_path):
    shutil.copy(FIXTURES / "article.html", tmp_path / "article.html")
    target = tmp_path / "out" / "determinism.json"
    result = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "determinism_manifest.py"),
            "--fixtures",
            str(tmp_path),
            "--no-extras",
            "--out",
            str(target),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    loaded = json.loads(target.read_bytes())
    assert list(loaded["cases"]) == ["article.html"]
    assert b"\r" not in target.read_bytes()


def test_packs_option_copies_every_pack_for_diagnosis(tmp_path):
    shutil.copy(FIXTURES / "article.html", tmp_path / "article.html")
    target = tmp_path / "out" / "determinism.json"
    packs = tmp_path / "packs"
    result = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "determinism_manifest.py"),
            "--fixtures",
            str(tmp_path),
            "--out",
            str(target),
            "--packs",
            str(packs),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    names = sorted(path.name for path in packs.iterdir())
    assert "article.html" in names
    assert (
        "stdin_text-crlf" in names
        and "hidden-instruction.html_high-recall" not in names
    )
    copied = {
        p.relative_to(packs / "article.html").as_posix()
        for p in (packs / "article.html").rglob("*")
        if p.is_file()
    }
    assert copied == PACK_FILES


# --- comparer -------------------------------------------------------------


def lane_manifest(sha="a" * 64, exit_code=0, extra=None):
    files = {
        "INDEX.md": {"sha256": sha, "bytes": 10},
        "evidence.json": {"sha256": "b" * 64, "bytes": 20},
    }
    files.update(extra or {})
    return {
        "schema": "determinism-manifest/1",
        "clock": "2025-05-11T12:30:00Z",
        "cases": {"article.html": {"exit_code": exit_code, "files": files}},
    }


def write_lanes(root: Path, lanes: dict[str, dict]) -> Path:
    for lane, manifest in lanes.items():
        directory = root / f"determinism-{lane}"
        directory.mkdir(parents=True)
        (directory / "determinism.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return root


LANES = ["ubuntu-latest-py3.11", "windows-latest-py3.12", "macos-latest-py3.13"]


def test_identical_lanes_pass(comparer, tmp_path, capsys):
    write_lanes(tmp_path, {lane: lane_manifest() for lane in LANES})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 0
    out = capsys.readouterr().out
    assert "3 lanes identical" in out and "OK" in out


def test_one_differing_hash_fails_and_names_file_and_lanes(comparer, tmp_path, capsys):
    lanes = {lane: lane_manifest() for lane in LANES}
    lanes["windows-latest-py3.12"] = lane_manifest(sha="c" * 64)
    write_lanes(tmp_path, lanes)
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    out = capsys.readouterr().out
    assert "article.html" in out and "INDEX.md" in out
    assert "c" * 64 in out and "a" * 64 in out
    assert "windows-latest-py3.12" in out
    assert "ubuntu-latest-py3.11" in out
    assert "evidence.json" not in out


def test_a_missing_lane_fails_when_the_expected_count_is_known(
    comparer, tmp_path, capsys
):
    write_lanes(tmp_path, {lane: lane_manifest() for lane in LANES[:2]})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    assert "expected 3 lanes, found 2" in capsys.readouterr().err


def test_a_file_present_in_only_some_lanes_is_reported(comparer, tmp_path, capsys):
    lanes = {lane: lane_manifest() for lane in LANES}
    lanes[LANES[0]] = lane_manifest(
        extra={"links.json": {"sha256": "d" * 64, "bytes": 2}}
    )
    write_lanes(tmp_path, lanes)
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    out = capsys.readouterr().out
    assert "links.json" in out and "(absent)" in out


def test_a_differing_exit_code_is_reported(comparer, tmp_path, capsys):
    lanes = {lane: lane_manifest() for lane in LANES}
    lanes[LANES[1]] = lane_manifest(exit_code=3)
    write_lanes(tmp_path, lanes)
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    assert "exit_code" in capsys.readouterr().out


def test_a_differing_clock_or_case_set_is_reported(comparer, tmp_path, capsys):
    lanes = {lane: lane_manifest() for lane in LANES}
    other = lane_manifest()
    other["clock"] = "2030-01-01T00:00:00Z"
    other["cases"]["extra.html"] = other["cases"]["article.html"]
    lanes[LANES[2]] = other
    write_lanes(tmp_path, lanes)
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    out = capsys.readouterr().out
    assert "clock" in out and "extra.html" in out


def test_no_lanes_or_unreadable_manifests_are_errors(comparer, tmp_path, capsys):
    assert comparer.main([str(tmp_path)]) == 2
    assert "no lane manifests" in capsys.readouterr().err
    bad = tmp_path / "determinism-broken"
    bad.mkdir()
    (bad / "determinism.json").write_text("{not json", encoding="utf-8")
    assert comparer.main([str(tmp_path)]) == 2
    assert "determinism-broken" in capsys.readouterr().err


def test_a_single_lane_is_not_a_comparison(comparer, tmp_path, capsys):
    write_lanes(tmp_path, {LANES[0]: lane_manifest()})
    assert comparer.main([str(tmp_path)]) == 2
    assert "at least two lanes" in capsys.readouterr().err


def test_every_lane_failing_the_same_way_is_not_a_pass(comparer, tmp_path, capsys):
    write_lanes(tmp_path, {lane: lane_manifest(exit_code=3) for lane in LANES})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    out = capsys.readouterr().out
    assert "article.html" in out and "exit code 3" in out


def test_a_case_without_pack_files_is_not_a_pass(comparer, tmp_path, capsys):
    empty = lane_manifest()
    empty["cases"]["article.html"]["files"] = {}
    write_lanes(tmp_path, {lane: empty for lane in LANES})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    assert "no pack files" in capsys.readouterr().out


def test_the_malformed_html_case_exercises_the_recovery_diagnostic(runs):
    _, cases = runs
    code, run = cases["stdin:html-malformed"]
    assert code == 0
    manifest = json.loads((run / "MANIFEST.json").read_bytes())
    assert any("Recovered imperfect HTML" in item for item in manifest["warnings"])


def test_an_expected_nonzero_exit_on_every_lane_passes(comparer, tmp_path, capsys):
    # empty.txt captures an empty pack and exits 3 by design (audit M18).
    manifest = lane_manifest(exit_code=3)
    manifest["cases"]["article.html"]["expected_exit"] = 3
    write_lanes(tmp_path, {lane: manifest for lane in LANES})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 0, capsys.readouterr()


def test_an_exit_that_differs_from_the_expected_one_fails(comparer, tmp_path, capsys):
    manifest = lane_manifest(exit_code=0)
    manifest["cases"]["article.html"]["expected_exit"] = 3
    write_lanes(tmp_path, {lane: manifest for lane in LANES})
    assert comparer.main([str(tmp_path), "--expect", "3"]) == 1
    assert "expected 3" in capsys.readouterr().out


def test_the_manifest_declares_the_empty_fixture_exit(manifest):
    assert manifest["cases"]["empty.txt"]["expected_exit"] == 3
    assert "expected_exit" not in manifest["cases"]["article.html"]


def test_a_case_that_exits_unexpectedly_fails_the_gate(maker, tmp_path, monkeypatch):
    # Audit A1-3: run with an interpreter that cannot import evidence_atlas, every
    # capture exited 1 and the gate still wrote the manifest and exited 0.
    def broken(workdir, fixtures, clock, extras):
        run = workdir / "run-001"
        run.mkdir(parents=True)
        return {"article.html": (1, run), "empty.txt": (3, workdir / "run-002")}

    monkeypatch.setattr(maker, "capture_cases", broken)
    out = tmp_path / "determinism.json"
    assert maker.main(["--out", str(out)]) == 1
    assert out.exists()  # still written, so the failing lane can be diagnosed
