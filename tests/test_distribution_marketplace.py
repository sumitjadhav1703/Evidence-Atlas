"""Distribution: both marketplaces publish the plugin under one name, `evidence-atlas`."""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
CLAUDE = json.loads(
    (ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
)
CODEX = json.loads(
    (ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8")
)
SCRIPTS = ROOT / "plugins" / "evidence-atlas" / "skills" / "evidence-atlas" / "scripts"
INSTALL = f"uv tool install evidence-atlas=={VERSION}"


def test_claude_marketplace_name_owner_and_plugin():
    assert CLAUDE["name"] == "evidence-atlas"
    assert CLAUDE["owner"]["name"].strip()
    assert (
        CLAUDE["description"].strip() and "local" not in CLAUDE["description"].lower()
    )
    assert CLAUDE["plugins"] == [
        {"name": "evidence-atlas", "source": "./plugins/evidence-atlas"}
    ]


def test_codex_marketplace_matches():
    assert CODEX["name"] == "evidence-atlas"
    assert CODEX["interface"]["displayName"] == "Evidence Atlas"
    [plugin] = CODEX["plugins"]
    assert plugin["name"] == "evidence-atlas"
    assert plugin["source"] == {"source": "local", "path": "./plugins/evidence-atlas"}


def test_old_marketplace_name_is_gone_from_live_files():
    # Dated evidence logs keep historical commands; everything else uses the new name.
    found = subprocess.run(
        [
            "git",
            "grep",
            "-l",
            "evidence-atlas-local",
            "--",
            ".",
            ":!docs/evidence",
            ":!tests",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.split()
    assert found == []


def test_launchers_name_the_pinned_cli_install_and_never_download():
    for name in ("run.sh", "run.ps1"):
        text = (SCRIPTS / name).read_text(encoding="utf-8")
        assert f"Install the CLI with {INSTALL}, then retry." in text, name
        assert ".whl" not in text, name
        assert "uvx" not in text, name
