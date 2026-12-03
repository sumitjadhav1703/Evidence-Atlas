"""M5 release metadata: one version everywhere, a changelog, and a Kiro-ready manifest."""

from __future__ import annotations

import json
import re
import tomllib
from importlib.metadata import version
from pathlib import Path

from click.testing import CliRunner

from evidence_atlas.cli import main

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT
# What a plugin install exposes; scanning PLUGIN itself would walk the whole repository.
PLUGIN_FILES = (
    ROOT / "skills",
    ROOT / ".claude-plugin",
    ROOT / ".codex-plugin",
    ROOT / ".antigravity-plugin",
)
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
VERSION = PROJECT["project"]["version"]
# A version is digits, letters, dots, plus and hyphen, ending in a letter or digit.
PIN = re.compile(r"evidence-atlas==([0-9][0-9A-Za-z.+-]*[0-9A-Za-z])")
TEXT_SUFFIXES = {".md", ".json", ".yaml", ".yml", ".sh", ".ps1", ".toml", ".txt"}


def text_files(*roots: Path):
    for root in roots:
        for path in [root] if root.is_file() else sorted(root.rglob("*")):
            if path.is_file() and path.suffix in TEXT_SUFFIXES:
                yield path


def test_installed_metadata_and_cli_report_the_project_version():
    assert version("evidence-atlas") == VERSION
    result = CliRunner().invoke(main, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip().endswith(VERSION)


def test_every_plugin_manifest_carries_the_project_version():
    manifests = [
        PLUGIN / "plugin.json",
        PLUGIN / ".claude-plugin" / "plugin.json",
        PLUGIN / ".codex-plugin" / "plugin.json",
    ]
    for path in manifests:
        assert json.loads(path.read_text(encoding="utf-8"))["version"] == VERSION, path


def test_both_skills_declare_the_project_version():
    for skill in ("evidence-atlas", "eatlas-research"):
        text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        match = re.search(r'^\s+version:\s*"([^"]+)"', text, re.MULTILINE)
        assert match and match.group(1) == VERSION, skill


def changelog_current_sections(text: str) -> str:
    """The Unreleased and current-version sections; older releases keep old pins."""
    keep = []
    current = True
    for section in re.split(r"(?m)^(?=## \[)", text):
        heading = section.split("\n", 1)[0]
        if heading.startswith("## ["):
            current = heading.startswith(("## [Unreleased]", f"## [{VERSION}]"))
        if current:
            keep.append(section)
    return "".join(keep)


def test_every_package_pin_in_skills_launchers_and_docs_matches():
    pins = {}
    for path in text_files(*PLUGIN_FILES, ROOT / "plugin.json", ROOT / "docs"):
        for found in PIN.findall(path.read_text(encoding="utf-8")):
            pins.setdefault(found, []).append(path.relative_to(ROOT).as_posix())
    for name in ("README.md", "CHANGELOG.md", "docs/dev/RELEASE.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        if name == "CHANGELOG.md":
            text = changelog_current_sections(text)
        for found in PIN.findall(text):
            pins.setdefault(found, []).append(name)
    assert pins, "expected at least one pinned launcher command"
    assert set(pins) == {VERSION}, pins
    launchers = [
        PLUGIN / "skills" / "evidence-atlas" / "scripts" / n
        for n in ("run.sh", "run.ps1")
    ]
    for path in launchers:
        assert f"evidence-atlas=={VERSION}" in path.read_text(encoding="utf-8"), path


def test_nothing_is_pinned_to_latest():
    for path in text_files(
        *PLUGIN_FILES, ROOT / "plugin.json", ROOT / ".agents", ROOT / ".github"
    ):
        assert "@latest" not in path.read_text(encoding="utf-8"), path
    for name in ("README.md", "pyproject.toml"):
        assert "@latest" not in (ROOT / name).read_text(encoding="utf-8"), name


def test_changelog_has_a_dated_section_for_this_version():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert text.startswith("# Changelog\n")
    heading = re.search(rf"^## \[{re.escape(VERSION)}\] - (\S+)$", text, re.MULTILINE)
    assert heading, "missing '## [VERSION] - YYYY-MM-DD' heading"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", heading.group(1)), heading.group(1)
    section = text[heading.end() :].split("\n## ", 1)[0]
    for part in ("### Added", "### Security", "### Known limitations"):
        assert part in section, part
    assert "\r" not in text


def test_portable_plugin_manifest_has_the_fields_kiro_requires():
    manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    assert (
        manifest["$schema"]
        == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    )
    assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", manifest["name"])
    assert manifest["description"].strip()
    author = manifest["author"]
    assert isinstance(author, dict) and isinstance(author.get("name"), str)
    assert author["name"].strip()
    keywords = manifest["keywords"]
    assert isinstance(keywords, list) and keywords
    assert all(isinstance(word, str) and word.strip() for word in keywords)
    assert len(keywords) == len(set(keywords))
    assert manifest.get("license") == PROJECT["project"]["license"]


def test_plugin_manifests_agree_on_name_and_description():
    portable = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    for other in (".claude-plugin", ".codex-plugin"):
        data = json.loads((PLUGIN / other / "plugin.json").read_text(encoding="utf-8"))
        assert data["name"] == portable["name"]
        assert data["description"] == portable["description"]


def test_changelog_pins_are_checked_only_in_the_current_sections():
    # M28: scanning the whole CHANGELOG would fail on the first version bump,
    # because older release sections legitimately name older pins.
    text = changelog_current_sections(
        "# Changelog\n\n## [Unreleased]\n\nevidence-atlas==9.9.9\n\n"
        f"## [{VERSION}] - 2026-01-01\n\nuse evidence-atlas=={VERSION}\n\n"
        "## [0.0.1] - 2025-01-01\n\nuse evidence-atlas==0.0.1\n"
    )
    assert "0.0.1" not in text
    assert f"evidence-atlas=={VERSION}" in text and "9.9.9" in text
