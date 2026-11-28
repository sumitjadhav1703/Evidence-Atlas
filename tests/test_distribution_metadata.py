"""Distribution: the PyPI page metadata is complete and correct."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]
REPO = "https://github.com/sumitjadhav1703/Frontier-Atlas-Skill"


def test_identity_and_license():
    assert PROJECT["name"] == "evidence-atlas"
    assert PROJECT["version"] == "0.1.0"
    assert PROJECT["description"].strip()
    assert PROJECT["readme"] == "README.md"
    assert PROJECT["license"] == "MIT"


def test_python_range_has_an_upper_bound():
    assert PROJECT["requires-python"] == ">=3.11,<3.14"


def test_author_is_named_without_an_email():
    assert PROJECT["authors"] == [{"name": "Sumit Jadhav"}]
    assert all("email" not in author for author in PROJECT["authors"])


def test_keywords_and_classifiers():
    keywords = PROJECT["keywords"]
    assert keywords and len(keywords) == len(set(keywords))
    classifiers = PROJECT["classifiers"]
    for version in ("3.11", "3.12", "3.13"):
        assert f"Programming Language :: Python :: {version}" in classifiers
    assert "Programming Language :: Python :: 3.14" not in classifiers
    # PEP 639: the license expression replaces License classifiers.
    assert not [c for c in classifiers if c.startswith("License ::")]
    assert classifiers == sorted(set(classifiers))


def test_project_urls():
    assert PROJECT["urls"] == {
        "Homepage": REPO,
        "Issues": f"{REPO}/issues",
        "Source": REPO,
    }


def test_console_entry_point():
    assert PROJECT["scripts"] == {"eatlas": "evidence_atlas.cli:main"}
