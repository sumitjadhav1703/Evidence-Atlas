"""Opt-in host checks: each harness finds both skills in a disposable profile.

These start third-party agent CLIs, which may contact their vendors, so they run
only with EATLAS_HOST_TESTS=1. Put the CLIs on PATH, or list extra directories in
EATLAS_HOST_PATH. A harness that is not installed is skipped. Every source is a
local path, so the checks exercise this checkout rather than GitHub.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
PLUGIN = ROOT
SKILLS = ("evidence-atlas", "eatlas-research")

pytestmark = pytest.mark.skipif(
    os.environ.get("EATLAS_HOST_TESTS") != "1",
    reason="set EATLAS_HOST_TESTS=1 to run agent CLIs",
)


def search_path() -> str:
    extra = os.environ.get("EATLAS_HOST_PATH", "")
    return os.pathsep.join(p for p in (extra, os.environ.get("PATH", "")) if p)


def tool(*names: str) -> str:
    for name in names:
        found = shutil.which(name, path=search_path())
        if found:
            return found
    pytest.skip(f"{names[0]} is not installed")


class Host:
    """A throwaway home with a minimal environment and no inherited credentials."""

    def __init__(self, tmp_path: Path, **extra: str):
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.env = {
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "PATH": search_path(),
            "TERM": "dumb",
            "NO_COLOR": "1",
            **{key: str(self.home / value) for key, value in extra.items()},
        }
        for value in extra.values():
            (self.home / value).mkdir(parents=True, exist_ok=True)

    def run(self, *args: str, stdin: str = "", cwd: Path = ROOT) -> str:
        result = subprocess.run(
            list(args),
            check=False,
            cwd=cwd,
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=300,
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, (args, output)
        return output

    def skill_files(self) -> set[str]:
        return {
            path.parent.name
            for path in self.home.rglob("SKILL.md")
            if path.parent.name in SKILLS
        }


def assert_both(text: str) -> None:
    for skill in SKILLS:
        assert skill in text, (skill, text)


def local_marketplace(tmp_path: Path) -> Path:
    """A copy of the marketplace files in a folder named like the marketplace."""
    target = tmp_path / "src" / "evidence-atlas"
    for name in (
        ".claude-plugin",
        ".codex-plugin",
        ".antigravity-plugin",
        ".agents",
        ".cursor-plugin",
        "skills",
    ):
        shutil.copytree(ROOT / name, target / name)
    for name in ("plugin.json", "gemini-extension.json"):
        shutil.copy2(ROOT / name, target / name)
    return target


def test_claude_code_validates_installs_and_removes(tmp_path):
    claude = tool("claude")
    host = Host(tmp_path, CLAUDE_CONFIG_DIR=".claude")
    host.run(claude, "plugin", "validate", str(ROOT))
    host.run(claude, "plugin", "validate", str(PLUGIN))
    host.run(claude, "plugin", "marketplace", "add", str(ROOT))
    host.run(claude, "plugin", "install", "evidence-atlas@evidence-atlas")
    listing = host.run(claude, "plugin", "list")
    assert "evidence-atlas@evidence-atlas" in listing and VERSION in listing
    host.run(claude, "plugin", "uninstall", "evidence-atlas@evidence-atlas")
    assert "evidence-atlas@" not in host.run(claude, "plugin", "list")


def test_codex_installs_both_skills_and_removes_them(tmp_path):
    codex = tool("codex")
    host = Host(tmp_path, CODEX_HOME=".codex")
    host.run(codex, "plugin", "marketplace", "add", str(ROOT))
    host.run(codex, "plugin", "add", "evidence-atlas@evidence-atlas")
    assert host.skill_files() == set(SKILLS)
    host.run(codex, "plugin", "remove", "evidence-atlas@evidence-atlas")
    assert host.skill_files() == set()


def test_copilot_cli_installs_both_skills_and_removes_them(tmp_path):
    copilot = tool("copilot")
    host = Host(tmp_path, COPILOT_HOME=".copilot")
    host.env["COPILOT_AUTO_UPDATE"] = "false"
    source = local_marketplace(tmp_path)
    host.run(copilot, "plugin", "marketplace", "add", str(source))
    assert "Installed 2 skills" in host.run(
        copilot, "plugin", "install", "evidence-atlas@evidence-atlas"
    )
    assert_both(host.run(copilot, "skill", "list"))
    host.run(copilot, "plugin", "uninstall", "evidence-atlas")
    host.run(copilot, "plugin", "marketplace", "remove", "evidence-atlas")
    skills = host.run(copilot, "skill", "list")
    assert "evidence-atlas -" not in skills and "eatlas-research -" not in skills


def test_factory_droid_installs_both_skills_and_removes_them(tmp_path):
    droid = tool("droid")
    host = Host(tmp_path)
    source = local_marketplace(tmp_path)
    host.run(droid, "plugin", "marketplace", "add", str(source))
    host.run(
        droid, "plugin", "install", "evidence-atlas@evidence-atlas", "--scope", "user"
    )
    assert "evidence-atlas@evidence-atlas" in host.run(
        droid, "plugin", "list", "--scope", "user"
    )
    assert host.skill_files() == set(SKILLS)
    host.run(
        droid, "plugin", "uninstall", "evidence-atlas@evidence-atlas", "--scope", "user"
    )
    host.run(droid, "plugin", "marketplace", "remove", "evidence-atlas")
    assert host.skill_files() == set()


def test_antigravity_validates_installs_and_removes(tmp_path):
    agy = tool("agy", "antigravity")
    host = Host(tmp_path)
    # agy copies the whole plugin folder and refuses links that leave it, such as a
    # local .venv, so install the tracked plugin files as a clone would have them.
    plugin = local_marketplace(tmp_path)
    report = json.loads(host.run(agy, "plugin", "validate", "--json", str(plugin)))
    # The native manifest loads without the Agent Plugins feature flag.
    assert report["manifest"] == ".antigravity-plugin/plugin.json"
    assert report["agentPluginsSpec"] is False
    assert report["components"]["skills"] == 2
    assert sum(report["components"].values()) == 2
    # Strict mode minus the one multi-tool warning Google documents as expected:
    # the root plugin.json for other hosts is shadowed by the native manifest.
    expected = {
        ("plugin.json", "ignored: .antigravity-plugin/plugin.json takes precedence")
    }
    problems = {
        (finding["file"], finding["message"])
        for finding in report["findings"]
        if finding["severity"] in ("error", "warning")
    }
    assert problems <= expected, problems
    assert "evidence-atlas" in host.run(agy, "plugin", "install", str(plugin))
    [plugin] = [
        p
        for p in json.loads(host.run(agy, "plugin", "list", "--json"))
        if p.get("name") == "evidence-atlas"
    ]
    assert plugin.get("enabled") is True
    names = {s.get("name") if isinstance(s, dict) else s for s in plugin["skills"]}
    assert names == set(SKILLS)
    host.run(agy, "plugin", "uninstall", "evidence-atlas")
    assert host.skill_files() == set()


def setup_skills(host: Host) -> None:
    host.run(sys.executable, "-m", "evidence_atlas", "setup", "--yes", "--json")


def listed_once(names: list[str]) -> None:
    """Setup writes ~/.claude/skills and ~/.agents/skills; each skill must show once."""
    for skill in SKILLS:
        assert names.count(skill) == 1, (skill, names)


def first_words(text: str) -> list[str]:
    return [line.split()[0] for line in text.splitlines() if line.strip()]


def json_after(text: str, opener: str):
    """Parse the JSON a CLI prints after any log lines."""
    return json.loads(text[text.index(opener) :])


def git_copy(tmp_path: Path) -> Path:
    """The plugin files as a one-commit git repository, as a clone would have them."""
    source = local_marketplace(tmp_path)
    for args in (
        ("init", "-q"),
        ("add", "-A"),
        ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "plugin"),
    ):
        subprocess.run(["git", "-C", str(source), *args], check=True)
    return source


def test_goose_lists_each_skill_once_after_setup(tmp_path):
    goose = tool("goose")
    host = Host(tmp_path)
    setup_skills(host)
    listed_once(first_words(host.run(goose, "skills", "list", cwd=tmp_path)))


def test_goose_installs_the_root_plugin(tmp_path):
    goose = tool("goose")
    host = Host(tmp_path)
    source = git_copy(tmp_path)
    report = host.run(goose, "plugin", "install", source.as_uri(), cwd=tmp_path)
    assert "open-plugins plugin 'evidence-atlas'" in report, report
    names = first_words(host.run(goose, "skills", "list", cwd=tmp_path))
    for skill in SKILLS:
        assert names.count(f"evidence-atlas:{skill}") == 1, (skill, names)
    assert host.skill_files() == set(SKILLS)


def test_gemini_cli_lists_each_skill_once_after_setup(tmp_path):
    gemini = tool("gemini")
    host = Host(tmp_path)
    (host.home / ".gemini").mkdir()
    setup_skills(host)
    listing = host.run(gemini, "skills", "list", cwd=tmp_path)
    listed_once([w for w in first_words(listing) if w in SKILLS])


def test_gemini_cli_installs_the_extension(tmp_path):
    gemini = tool("gemini")
    host = Host(tmp_path)
    source = local_marketplace(tmp_path)
    # Gemini asks to trust a local source folder before it reads the manifest.
    host.run(gemini, "extensions", "install", str(source), "--consent", stdin="y\n")
    assert_both(host.run(gemini, "extensions", "list", cwd=tmp_path))
    assert host.skill_files() == set(SKILLS)
    host.run(gemini, "extensions", "uninstall", "evidence-atlas", cwd=tmp_path)
    assert host.skill_files() == set()


def test_qwen_code_installs_the_extension(tmp_path):
    qwen = tool("qwen")
    host = Host(tmp_path)
    source = local_marketplace(tmp_path)
    host.run(qwen, "extensions", "install", f"{source}:evidence-atlas", "--consent")
    listing = host.run(qwen, "extensions", "list", cwd=tmp_path)
    assert "evidence-atlas" in listing
    assert_both(listing.split("Skills:", 1)[1])


def test_copilot_cli_lists_each_skill_once_after_setup(tmp_path):
    copilot = tool("copilot")
    host = Host(tmp_path)
    host.env["COPILOT_AUTO_UPDATE"] = "false"
    (host.home / ".copilot").mkdir()
    setup_skills(host)
    listing = host.run(copilot, "skill", "list", cwd=tmp_path)
    personal = listing.split("Personal skills:", 1)[1].split("\n\n", 1)[0]
    listed_once(first_words(personal))


def test_opencode_lists_each_skill_once_after_setup(tmp_path):
    opencode = tool("opencode")
    host = Host(tmp_path)
    (host.home / ".config" / "opencode").mkdir(parents=True)
    setup_skills(host)
    skills = json_after(host.run(opencode, "debug", "skill", cwd=tmp_path), "[")
    listed_once([skill["name"] for skill in skills])


def test_amp_lists_each_skill_once_after_setup(tmp_path):
    amp = tool("amp")
    host = Host(tmp_path)
    setup_skills(host)
    listing = json_after(host.run(amp, "skills", "list", "--json", cwd=tmp_path), "{")
    listed_once([skill["name"] for skill in listing["skills"]])


def test_openclaw_lists_each_skill_once_after_setup(tmp_path):
    openclaw = tool("openclaw")
    host = Host(tmp_path)
    setup_skills(host)
    listing = host.run(openclaw, "skills", "list", "--json", cwd=tmp_path)
    skills = json_after(listing, "{")["skills"]
    listed_once([skill["name"] for skill in skills])
    assert all(s["eligible"] for s in skills if s["name"] in SKILLS)


def test_openclaw_installs_the_plugin_bundle(tmp_path):
    openclaw = tool("openclaw")
    host = Host(tmp_path)
    source = local_marketplace(tmp_path)
    # A local path is outside ClawHub review, so OpenClaw asks for --force; the
    # only capability it reports for this bundle is skills.
    host.run(
        openclaw, "plugins", "install", str(source), "--force", "--accept-capabilities"
    )
    report = host.run(openclaw, "plugins", "inspect", "evidence-atlas", cwd=tmp_path)
    assert "Bundle capabilities: skills" in report, report
    assert "Status: enabled" in report, report
    assert host.skill_files() == set(SKILLS)


def test_hermes_agent_lists_each_skill_once_after_setup(tmp_path):
    hermes = tool("hermes")
    host = Host(tmp_path)
    (host.home / ".hermes").mkdir()
    setup_skills(host)
    listing = host.run(hermes, "skills", "list", cwd=tmp_path)
    rows = [line.strip("│ ").split()[0] for line in listing.splitlines() if "│" in line]
    listed_once(rows)
