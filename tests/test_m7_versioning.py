"""Audit H14 and M28: release tooling and tests derive the version, never hardcode it."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]

DERIVED = [
    "tools/install_smoke.py",
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    ".github/workflows/testpypi.yml",
    "tests/test_testpypi_workflow.py",
    "tests/test_agent_hosts.py",
    "tests/test_distribution_metadata.py",
    *sorted(
        p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("test_m5_*.py")
    ),
]


@pytest.mark.parametrize("name", DERIVED)
def test_no_hardcoded_project_version(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert VERSION not in text, f"{name} hardcodes {VERSION}; derive it instead"


def test_install_smoke_has_no_fixed_skill_file_count():
    text = (ROOT / "tools" / "install_smoke.py").read_text(encoding="utf-8")
    assert "SKILL_FILES = " not in text
