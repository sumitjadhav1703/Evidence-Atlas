"""Inspect release artifacts and print their SHA-256 checksums.

Usage: python tools/check_artifacts.py DIST_DIR [--checksums FILE]

The wheel must contain exactly the package sources, the schemas, the canonical
skill bytes and the standard dist-info files, and each runtime file must equal
its source. The sdist must contain the files needed to rebuild and test the
release and no local state.

Exit codes: 0 both artifacts pass, 1 a problem was found, 2 an artifact is missing.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import tarfile
import tempfile
import zipfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DIST_INFO_FILES = {
    "METADATA",
    "WHEEL",
    "RECORD",
    "entry_points.txt",
    "licenses/LICENSE",
}
SDIST_REQUIRED = (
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
)
# Local state that must never ship. Matched against each path component or the whole path.
SDIST_FORBIDDEN_PARTS = {
    ".venv",
    "dist",
    "build",
    "artifacts",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".code-review-graph",
    ".superpowers",
    ".kiro",
    ".impeccable",
    ".claude",
    ".DS_Store",
    ".git",
    "packs",
    "lanes",
}
SDIST_FORBIDDEN_NAMES = re.compile(
    r"(?:^|/)(?:audit\.json|audit-report\.txt|determinism\.json|SHA256SUMS|\.env(?:\..*)?)$"
    r"|\.py[cod]$|\.whl$|\.tar\.gz$"
)


def expected_wheel_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    package = root / "src" / "evidence_atlas"
    for path in sorted(package.rglob("*")):
        if (
            path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix not in {".pyc", ".pyo"}
        ):
            files[f"evidence_atlas/{path.relative_to(package).as_posix()}"] = path
    for source, target in (
        (root / "schemas", "evidence_atlas/schemas"),
        (
            root / "plugins" / "evidence-atlas" / "skills",
            "evidence_atlas/_bundled_skill",
        ),
    ):
        for path in sorted(source.rglob("*")):
            if path.is_file():
                files[f"{target}/{path.relative_to(source).as_posix()}"] = path
    return files


def check_wheel(wheel: Path, root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    expected = expected_wheel_files(root)
    with zipfile.ZipFile(wheel) as archive:
        listed = archive.namelist()
        # A repeated name means two different bytes for one path; installers pick one.
        counts = Counter(listed)
        for name in sorted(n for n, count in counts.items() if count > 1):
            problems.append(f"duplicate {name}")
        names = sorted({name for name in listed if not name.endswith("/")})
        dist_info = {name.split("/", 1)[0] for name in names if ".dist-info/" in name}
        if len(dist_info) != 1:
            problems.append(
                f"expected one dist-info directory, found {sorted(dist_info)}"
            )
        info = next(iter(dist_info), "")
        for name in sorted(set(expected) - set(names)):
            problems.append(f"missing {name}")
        for meta in sorted(DIST_INFO_FILES):
            if f"{info}/{meta}" not in names:
                problems.append(f"missing {info}/{meta}")
        for name in sorted(names):
            if name in expected:
                if archive.read(name) != expected[name].read_bytes():
                    problems.append(f"differs {name}")
            elif not (
                name.startswith(f"{info}/") and name[len(info) + 1 :] in DIST_INFO_FILES
            ):
                problems.append(f"unexpected {name}")
    return problems


def check_sdist(sdist: Path) -> list[str]:
    problems: list[str] = []
    with tarfile.open(sdist) as archive:
        members = archive.getmembers()
    tops = set()
    relative: set[str] = set()
    for member in members:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts:
            problems.append(f"unsafe path {member.name}")
            continue
        if not path.parts:
            # "." (or "./") names the archive root itself and holds no file.
            if not member.isdir():
                problems.append(f"unexpected root entry {member.name!r}")
            continue
        if member.issym() or member.islnk():
            problems.append(f"link {member.name}")
        tops.add(path.parts[0])
        if len(path.parts) > 1 and member.isfile():
            relative.add(PurePosixPath(*path.parts[1:]).as_posix())
    if len(tops - {""}) != 1:
        problems.append(f"expected one top-level folder, found {sorted(tops)}")
    for name in SDIST_REQUIRED:
        if name not in relative:
            problems.append(f"missing {name}")
    for name in sorted(relative):
        parts = set(PurePosixPath(name).parts)
        if parts & SDIST_FORBIDDEN_PARTS or SDIST_FORBIDDEN_NAMES.search(name):
            problems.append(f"local state {name}")
    return problems


def sha256(path: Path) -> str:
    """Stream the file, so a large artifact is never read into memory at once."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def checksums(paths: Sequence[Path]) -> str:
    lines = [
        f"{sha256(path)}  {path.name}"
        for path in sorted(paths, key=lambda item: item.name)
    ]
    return "\n".join(lines) + "\n"


def write_atomic(path: Path, data: bytes) -> None:
    """Write next to the target and rename, so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, staged = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(staged, 0o644)  # mkstemp creates 0600; checksums are public
        os.replace(staged, path)
    except BaseException:
        Path(staged).unlink(missing_ok=True)
        raise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "dist", type=Path, help="directory with one wheel and one sdist"
    )
    parser.add_argument("--checksums", type=Path, help="also write SHA256SUMS here")
    args = parser.parse_args(argv)
    wheels = sorted(args.dist.glob("*.whl"))
    sdists = sorted(args.dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        print(f"expected one wheel and one sdist in {args.dist}", file=sys.stderr)
        return 2
    problems = [f"wheel: {p}" for p in check_wheel(wheels[0])]
    problems += [f"sdist: {p}" for p in check_sdist(sdists[0])]
    for problem in problems:
        print(problem)
    text = checksums([wheels[0], sdists[0]])
    sys.stdout.write(text)
    if args.checksums and not problems:
        # Checksums are a release input, so they exist only for passing artifacts.
        try:
            write_atomic(args.checksums, text.encode("ascii"))
        except OSError as error:
            print(f"cannot write {args.checksums}: {error}", file=sys.stderr)
            return 2
    elif args.checksums:
        print(f"not writing {args.checksums}: the artifacts failed", file=sys.stderr)
    print("result: FAIL" if problems else "result: PASS")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
