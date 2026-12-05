"""Setup installs both skills for agents that read only their own folders.

Kiro, Cline, Hermes Agent, Letta Code and Qoder do not read ~/.agents/skills.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from test_m3_acceptance import cli, profile  # noqa: F401

SKILLS = ("evidence-atlas", "eatlas-research")
FOLDERS = {
    "kiro": Path(".kiro/skills"),
    "cline": Path(".cline/skills"),
    "hermes": Path(".hermes/skills"),
    "letta": Path(".letta/skills"),
    "qoder": Path(".qoder/skills"),
}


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
    ("agent", "binary"),
    [
        ("kiro", "kiro-cli"),
        ("cline", "cline"),
        ("hermes", "hermes"),
        ("letta", "letta"),
        ("qoder", "qodercli"),
        # Cursor's terminal app is now Grok Build; Antigravity CLI replaces Gemini CLI.
        ("cursor", "grok"),
        ("gemini", "agy"),
    ],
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


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_a1_5_skill_scripts_stay_executable_for_their_owner(profile):  # noqa: F811
    # Audit A1-5: setup wrote every skill file 0600, so run.sh lost its exec bit.
    import json
    import stat

    from click.testing import CliRunner

    from evidence_atlas.cli import main

    def doctor(*args):
        result = CliRunner().invoke(main, ["doctor", *args, "--json"])
        assert result.exit_code in (0, 5), (result.output, result.exception)
        return json.loads(result.stdout)

    home, _ = profile
    cli("setup", "--yes")
    launchers = [
        home / root / "evidence-atlas" / "scripts" / "run.sh"
        for root in (".claude/skills", ".agents/skills")
    ]
    for launcher in launchers:
        assert stat.S_IMODE(launcher.stat().st_mode) == 0o700, launcher
        skill = launcher.parents[1] / "SKILL.md"
        assert stat.S_IMODE(skill.stat().st_mode) == 0o600, skill
    result = doctor()
    drift = [c for c in result["checks"] if c["code"] == "SKILL_DRIFT"]
    assert drift == [], drift
    launchers[0].write_bytes(b"#!/bin/sh\nexit 1\n")
    launchers[0].chmod(0o600)
    doctor("--fix")
    assert stat.S_IMODE(launchers[0].stat().st_mode) == 0o700
