"""M5 artifact contents: the wheel and sdist hold exactly what a release should."""

from __future__ import annotations

import io
import shutil
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest
from _tools import ROOT, load_tool

VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
WHEEL = f"evidence_atlas-{VERSION}-py3-none-any.whl"
SDIST = f"evidence_atlas-{VERSION}.tar.gz"
DIST_INFO = f"evidence_atlas-{VERSION}.dist-info"


@pytest.fixture(scope="module")
def tool():
    return load_tool("check_artifacts")


def canonical_wheel_files() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted((ROOT / "src" / "evidence_atlas").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files[
                f"evidence_atlas/{path.relative_to(ROOT / 'src' / 'evidence_atlas').as_posix()}"
            ] = path.read_bytes()
    for source, target in (
        (ROOT / "schemas", "evidence_atlas/schemas"),
        (
            ROOT / "plugins" / "evidence-atlas" / "skills",
            "evidence_atlas/_bundled_skill",
        ),
    ):
        for path in sorted(source.rglob("*")):
            if path.is_file():
                files[f"{target}/{path.relative_to(source).as_posix()}"] = (
                    path.read_bytes()
                )
    for name in ("METADATA", "WHEEL", "RECORD", "entry_points.txt", "licenses/LICENSE"):
        files[f"{DIST_INFO}/{name}"] = b"metadata\n"
    return files


def write_wheel(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def write_sdist(path: Path, names: list[str]) -> Path:
    prefix = f"evidence_atlas-{VERSION}"
    with tarfile.open(path, "w:gz") as archive:
        for name in names:
            data = (ROOT / name).read_bytes() if (ROOT / name).is_file() else b"x\n"
            info = tarfile.TarInfo(f"{prefix}/{name}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


REQUIRED_SDIST = [
    "PKG-INFO",
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "uv.lock",
    "requirements-release.txt",
    "src/evidence_atlas/__init__.py",
    "src/evidence_atlas/cli.py",
    "schemas/manifest.schema.json",
    "plugins/evidence-atlas/plugin.json",
    "tests/test_m5_release.py",
]


def test_a_wheel_matching_the_sources_passes(tool, tmp_path):
    wheel = write_wheel(tmp_path / WHEEL, canonical_wheel_files())
    assert tool.check_wheel(wheel, ROOT) == []


def test_extra_files_in_the_wheel_are_reported(tool, tmp_path):
    files = canonical_wheel_files()
    files["evidence_atlas/__pycache__/cli.cpython-313.pyc"] = b"\x00"
    files["tests/test_cli_smoke.py"] = b"x"
    files["evidence_atlas/.DS_Store"] = b"x"
    problems = tool.check_wheel(write_wheel(tmp_path / WHEEL, files), ROOT)
    joined = "\n".join(problems)
    assert "evidence_atlas/__pycache__/cli.cpython-313.pyc" in joined
    assert "tests/test_cli_smoke.py" in joined
    assert "evidence_atlas/.DS_Store" in joined


def test_a_missing_or_changed_runtime_file_is_reported(tool, tmp_path):
    files = canonical_wheel_files()
    del files["evidence_atlas/netguard.py"]
    files["evidence_atlas/_bundled_skill/evidence-atlas/SKILL.md"] += b"tampered\n"
    del files[f"{DIST_INFO}/licenses/LICENSE"]
    joined = "\n".join(tool.check_wheel(write_wheel(tmp_path / WHEEL, files), ROOT))
    assert "missing evidence_atlas/netguard.py" in joined
    assert "differs evidence_atlas/_bundled_skill/evidence-atlas/SKILL.md" in joined
    assert f"missing {DIST_INFO}/licenses/LICENSE" in joined


def test_a_complete_sdist_passes(tool, tmp_path):
    sdist = write_sdist(tmp_path / SDIST, REQUIRED_SDIST + ["docs/verification.md"])
    assert tool.check_sdist(sdist) == []


@pytest.mark.parametrize(
    "extra",
    [
        ".venv/bin/python",
        "dist/old.whl",
        "artifacts/run/MANIFEST.json",
        "src/evidence_atlas/__pycache__/cli.cpython-313.pyc",
        ".DS_Store",
        ".code-review-graph/graph.db",
        ".superpowers/sdd/notes.md",
        ".kiro/specs/requirements.md",
        ".impeccable/config.json",
        ".claude/settings.local.json",
        ".pytest_cache/v/cache",
        "audit.json",
        "packs/article.html/INDEX.md",
        ".env",
        f"first/{WHEEL}",
        f"out/{SDIST}",
        "SHA256SUMS",
    ],
)
def test_local_state_in_the_sdist_is_reported(tool, tmp_path, extra):
    sdist = write_sdist(tmp_path / SDIST, REQUIRED_SDIST + [extra])
    assert any(extra in problem for problem in tool.check_sdist(sdist)), extra


def test_a_missing_required_sdist_file_is_reported(tool, tmp_path):
    sdist = write_sdist(tmp_path / SDIST, [n for n in REQUIRED_SDIST if n != "uv.lock"])
    assert any("missing uv.lock" in problem for problem in tool.check_sdist(sdist))


def test_an_sdist_entry_outside_its_top_folder_is_reported(tool, tmp_path):
    sdist = tmp_path / SDIST
    with tarfile.open(sdist, "w:gz") as archive:
        for name in [f"evidence_atlas-{VERSION}/PKG-INFO", "../escape.txt", "/abs.txt"]:
            info = tarfile.TarInfo(name)
            info.size = 1
            archive.addfile(info, io.BytesIO(b"x"))
    problems = "\n".join(tool.check_sdist(sdist))
    assert "../escape.txt" in problems and "/abs.txt" in problems


def test_checksums_are_listed_in_sorted_sha256sum_format(tool, tmp_path):
    (tmp_path / "b.whl").write_bytes(b"b")
    (tmp_path / "a.tar.gz").write_bytes(b"a")
    text = tool.checksums([tmp_path / "b.whl", tmp_path / "a.tar.gz"])
    lines = text.splitlines()
    assert lines[0].endswith("  a.tar.gz") and lines[1].endswith("  b.whl")
    assert (
        lines[0].split()[0]
        == "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"
    )
    assert text.endswith("\n") and "\r" not in text


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_two_fixed_epoch_builds_are_identical_and_pass_the_checks(tool, tmp_path):
    hashes = []
    for name in ("one", "two"):
        out = tmp_path / name
        result = subprocess.run(
            [
                "uv",
                "build",
                "--no-build-isolation",
                "--python",
                str(_python()),
                "--out-dir",
                str(out),
            ],
            cwd=ROOT,
            env={**_env(), "SOURCE_DATE_EPOCH": "1577836800"},
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        assert result.returncode == 0, result.stderr
        hashes.append(tool.checksums(sorted(out.iterdir())))
        assert tool.check_wheel(out / WHEEL, ROOT) == []
        assert tool.check_sdist(out / SDIST) == []
    assert hashes[0] == hashes[1]


def _python() -> Path:
    import sys

    return Path(sys.executable)


def _env() -> dict:
    import os

    return dict(os.environ)
