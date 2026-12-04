"""Every link in the project's Markdown to a repository file points at a file (and heading) that exists.

Relative links resolve against the file. Absolute github.com blob/tree and
raw.githubusercontent.com links to `main` resolve against this checkout, because
the README is also the PyPI page and must use them.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(
    r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[[^\]]*\]\(([^)\s]+)\)"
)
FENCE = re.compile(r"^(```|~~~)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
HTML_URL = re.compile(r'\b(?:src|srcset|href)="([^"\s]+)"')
ABSOLUTE = re.compile(
    r"https://(?:github\.com/sumitjadhav1703/Evidence-Atlas/(?:blob|tree)"
    r"|raw\.githubusercontent\.com/sumitjadhav1703/Evidence-Atlas)/main/([^#?]+)"
    r"(?:#(.*))?"
)
# Evidence notes and audit reports are historical records and are never
# rewritten, so they may link to files that later moved.
HISTORICAL = ("docs/evidence/", "docs/audit/")


def markdown_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return sorted(
        ROOT / name
        for name in listed
        if not name.startswith("tests/fixtures/") and (ROOT / name).is_file()
    )


def slug(text: str) -> str:
    """GitHub's heading anchor: lowercase, strip punctuation, spaces to hyphens."""
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.strip().lower()
    kept = "".join(
        ch for ch in text if ch in " -_" or unicodedata.category(ch)[0] in {"L", "N"}
    )
    return kept.replace(" ", "-")


@cache
def anchors(path: Path) -> frozenset[str]:
    seen: dict[str, int] = {}
    found = set()
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        match = None if fenced else HEADING.match(line)
        if match:
            base = slug(match.group(1))
            count = seen.get(base, 0)
            found.add(base if count == 0 else f"{base}-{count}")
            seen[base] = count + 1
    return frozenset(found)


def links(path: Path):
    fenced = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        stripped = re.sub(r"`[^`]*`", "", line)
        for match in LINK.finditer(stripped):
            yield number, match.group(1) or match.group(2)
        for match in HTML_URL.finditer(stripped):
            yield number, match.group(1)


FILES = markdown_files()


def test_there_are_documents_to_check():
    names = {path.relative_to(ROOT).as_posix() for path in FILES}
    assert {"README.md", "docs/dev/contributor-rules.md", "CONTRIBUTING.md"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_relative_links_resolve(path):
    broken = []
    for number, target in links(path):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("//"):
            continue
        file_part, _, fragment = target.partition("#")
        destination = (
            path if not file_part else (path.parent / unquote(file_part)).resolve()
        )
        if not destination.exists():
            broken.append(f"{number}: {target} (missing file)")
            continue
        if (
            fragment
            and destination.suffix == ".md"
            and fragment not in anchors(destination)
        ):
            broken.append(f"{number}: {target} (missing heading)")
    assert not broken, broken


CURRENT = [
    path
    for path in FILES
    if not path.relative_to(ROOT).as_posix().startswith(HISTORICAL)
]


@pytest.mark.parametrize("path", CURRENT, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_absolute_repository_links_resolve(path):
    broken = []
    for number, target in links(path):
        match = ABSOLUTE.fullmatch(target)
        if not match:
            continue
        destination = ROOT / unquote(match.group(1))
        if not destination.exists():
            broken.append(f"{number}: {target} (missing file)")
        elif (
            match.group(2)
            and destination.suffix == ".md"
            and match.group(2) not in anchors(destination)
        ):
            broken.append(f"{number}: {target} (missing heading)")
    assert not broken, broken


def test_the_readme_has_absolute_links_to_check():
    readme = ROOT / "README.md"
    hits = [t for _, t in links(readme) if ABSOLUTE.fullmatch(t)]
    assert len(hits) > 20
    raw = "https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/"
    assert any(t.startswith(raw) for t in hits)
