"""Distribution: the PyPI page metadata is complete and correct."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]
REPO = "https://github.com/sumitjadhav1703/Evidence-Atlas"


def test_identity_and_license():
    assert PROJECT["name"] == "evidence-atlas"
    # The version is checked for parity across manifests in test_m5_release.py.
    assert re.fullmatch(r"\d+\.\d+\.\d+", PROJECT["version"]), PROJECT["version"]
    assert PROJECT["description"].strip()
    assert PROJECT["readme"] == "README.md"
    assert PROJECT["license"] == "MIT"


def test_python_range_has_an_upper_bound():
    assert PROJECT["requires-python"] == ">=3.11,<3.15"


def test_author_is_named_without_an_email():
    assert PROJECT["authors"] == [{"name": "Sumit Jadhav"}]
    assert all("email" not in author for author in PROJECT["authors"])


def test_keywords_and_classifiers():
    keywords = PROJECT["keywords"]
    assert keywords and len(keywords) == len(set(keywords))
    classifiers = PROJECT["classifiers"]
    for version in ("3.11", "3.12", "3.13", "3.14"):
        assert f"Programming Language :: Python :: {version}" in classifiers
    assert "Programming Language :: Python :: 3.15" not in classifiers
    # PEP 639: the license expression replaces License classifiers.
    assert not [c for c in classifiers if c.startswith("License ::")]
    assert classifiers == sorted(set(classifiers))


def test_project_urls():
    assert PROJECT["urls"] == {
        "Homepage": REPO,
        "Issues": f"{REPO}/issues",
        "Source": REPO,
        "Changelog": f"{REPO}/blob/main/CHANGELOG.md",
        "Documentation": f"{REPO}/blob/main/docs/README.md",
    }


def test_console_entry_point():
    assert PROJECT["scripts"] == {"eatlas": "evidence_atlas.cli:main"}


# Audit M23. Runtime dependencies are ranges from the locked version up to the
# next breaking release: the next major for 1.x and later, the next minor for
# 0.x (where a minor release may break). Exact versions and hashes live in
# uv.lock and requirements-release.txt, not in the published metadata.
RANGE = re.compile(
    r"(?P<name>[a-z0-9][a-z0-9.-]*)>=(?P<low>\d+(?:\.\d+)*),<(?P<high>\d+(?:\.\d+)?)"
)
# Import name to distribution name, for imports whose names differ.
DISTRIBUTION = {"docx": "python-docx", "markdown_it": "markdown-it-py"}


def _direct_imports() -> set[str]:
    names: set[str] = set()
    for path in (ROOT / "src" / "evidence_atlas").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    third_party = names - set(sys.stdlib_module_names) - {"evidence_atlas"}
    return {DISTRIBUTION.get(name, name).replace("_", "-") for name in third_party}


def _locked_versions() -> dict[str, str]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    return {item["name"]: item["version"] for item in lock["package"]}


def next_breaking(version: str) -> str:
    """The exclusive upper bound: next major, or next minor for 0.x."""
    major, minor = (int(part) for part in [*version.split("."), "0"][:2])
    return f"0.{minor + 1}" if major == 0 else str(major + 1)


@pytest.mark.parametrize(
    ("version", "bound"),
    [("2.7.1", "3"), ("1.25.1", "2"), ("0.13.2", "0.14"), ("0.9", "0.10")],
)
def test_next_breaking_bound(version, bound):
    assert next_breaking(version) == bound


def test_runtime_dependencies_are_next_breaking_ranges_not_pins():
    locked = _locked_versions()
    for requirement in PROJECT["dependencies"]:
        match = RANGE.fullmatch(requirement)
        assert match, f"{requirement} must be '>=<locked>,<<next breaking>'"
        assert "==" not in requirement and "~=" not in requirement
        low = match.group("low")
        assert low == locked[match.group("name")], (requirement, "lower bound")
        assert match.group("high") == next_breaking(low), requirement


def test_runtime_dependencies_are_exactly_the_direct_imports():
    declared = {RANGE.fullmatch(r).group("name") for r in PROJECT["dependencies"]}
    assert declared == _direct_imports()
