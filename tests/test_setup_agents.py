"""Setup installs both skills for Kiro and Cline, which read only their own folders."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from test_m3_acceptance import cli, profile  # noqa: F401

SKILLS = ("evidence-atlas", "eatlas-research")
FOLDERS = {"kiro": Path(".kiro/skills"), "cline": Path(".cline/skills")}


@pytest.mark.parametrize("agent", sorted(FOLDERS))
def test_a_detected_agent_gets_both_skills_and_loses_them_on_uninstall(
    profile,  # noqa: F811
    agent,
):
    home, _ = profile
    (home / f".{agent}").mkdir()
    preview = cli("setup", "--dry-run")
    [found] = [entry for entry in preview["agents"] if entry["id"] == agent]
    assert found["detected"] is True
    assert Path(found["path"]) == home / FOLDERS[agent]
    cli("setup", "--yes")
    for skill in SKILLS:
        assert (home / FOLDERS[agent] / skill / "SKILL.md").is_file()
    cli("uninstall", "--yes")
    for skill in SKILLS:
        assert not (home / FOLDERS[agent] / skill).exists()


@pytest.mark.parametrize(
    ("agent", "binary"), [("kiro", "kiro-cli"), ("cline", "cline")]
)
def test_the_agent_cli_on_path_counts_as_detected(profile, agent, binary):  # noqa: F811
    _home, uv = profile
    command = uv.parent / (f"{binary}.exe" if os.name == "nt" else binary)
    command.touch()
    if os.name != "nt":
        command.chmod(0o700)
    [found] = [
        entry for entry in cli("setup", "--dry-run")["agents"] if entry["id"] == agent
    ]
    assert found["detected"] is True


def test_agents_that_are_absent_get_nothing(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    for folder in FOLDERS.values():
        assert not (home / folder).exists()
