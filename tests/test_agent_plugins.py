"""Agent plugins: thin manifests around one copy of the skills, valid for each harness."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT
SKILLS = ("evidence-atlas", "eatlas-research")
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
KEBAB = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
AGENT_PLUGINS_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
ANTIGRAVITY_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
# Keys documented for plugin.json at https://antigravity.google/docs/build-plugins.
ANTIGRAVITY_KEYS = {
    "$schema",
    "name",
    "displayName",
    "description",
    "version",
    "disabled",
    "logo",
    "suggestedPrompts",
    "skills",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
# Components that run code or start servers. A wrapper ships none of them.
# contextFileName would make a Gemini or Qwen extension load a context file every session.
ACTIVE_KEYS = {
    "hooks",
    "mcpServers",
    "commands",
    "agents",
    "lspServers",
    "contextFileName",
}
ACTIVE_FILES = (
    "mcp.json",
    ".mcp.json",
    "mcp_config.json",
    "hooks.json",
    "hooks",
    "commands",
    "agents",
    "rules",
    "AGENTS.md",
    "GEMINI.md",
)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def tracked(*pathspec: str) -> list[str]:
    return subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", *pathspec],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()


MANIFESTS = {
    "agent-plugins": PLUGIN / "plugin.json",
    "claude": PLUGIN / ".claude-plugin" / "plugin.json",
    "codex": PLUGIN / ".codex-plugin" / "plugin.json",
    "antigravity": PLUGIN / ".antigravity-plugin" / "plugin.json",
    "gemini": PLUGIN / "gemini-extension.json",
}
MARKETPLACES = {
    "claude": ROOT / ".claude-plugin" / "marketplace.json",
    "codex": ROOT / ".agents" / "plugins" / "marketplace.json",
    "cursor": ROOT / ".cursor-plugin" / "marketplace.json",
}


def source_path(entry: dict) -> str:
    source = entry["source"]
    return source if isinstance(source, str) else source["path"]


def test_each_skill_exists_once_in_the_repository():
    found = sorted(path for path in tracked() if path.endswith("SKILL.md"))
    assert found == sorted(f"skills/{skill}/SKILL.md" for skill in SKILLS)


def test_no_tracked_file_is_a_symbolic_link():
    # Antigravity refuses plugins with outside links, and Windows checkouts break them.
    staged = subprocess.run(
        ["git", "ls-files", "-s"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert [line for line in staged if line.startswith("120000 ")] == []


def test_every_marketplace_points_at_the_one_plugin_folder():
    for host, path in MARKETPLACES.items():
        catalog = load(path)
        assert catalog["name"] == "evidence-atlas", host
        [entry] = catalog["plugins"]
        assert entry["name"] == "evidence-atlas", host
        relative = source_path(entry)
        assert ".." not in Path(relative).parts and not Path(relative).is_absolute()
        assert (ROOT / relative).resolve() == PLUGIN.resolve(), host


def test_every_manifest_agrees_and_adds_no_active_components():
    portable = load(MANIFESTS["agent-plugins"])
    for host, path in MANIFESTS.items():
        manifest = load(path)
        assert manifest["name"] == "evidence-atlas", host
        assert manifest["version"] == VERSION, host
        assert manifest["description"] == portable["description"], host
        if "keywords" in manifest:
            assert manifest["keywords"] == portable["keywords"], host
        assert not ACTIVE_KEYS & set(manifest), host
        assert manifest.get("skills", "./skills/") in ("./skills/", "skills"), host
    for name in ACTIVE_FILES:
        assert not (PLUGIN / name).exists(), name


def test_the_portable_manifest_matches_the_agent_plugins_schema():
    schema = load(
        ROOT
        / "tests"
        / "fixtures"
        / "schemas"
        / "agent-plugins-1.0.0-plugin.schema.json"
    )
    assert schema["$id"] == AGENT_PLUGINS_SCHEMA
    manifest = load(MANIFESTS["agent-plugins"])
    assert manifest["$schema"] == AGENT_PLUGINS_SCHEMA
    jsonschema.validate(manifest, schema, cls=jsonschema.Draft202012Validator)


def test_the_antigravity_manifest_uses_only_documented_keys():
    manifest = load(MANIFESTS["antigravity"])
    assert manifest["$schema"] == ANTIGRAVITY_SCHEMA
    assert set(manifest) <= ANTIGRAVITY_KEYS, set(manifest) - ANTIGRAVITY_KEYS
    assert KEBAB.fullmatch(manifest["name"])
    assert manifest["displayName"] == "Evidence Atlas"
    assert "skills" not in manifest  # the default skills/ folder holds both skills
    author = manifest["author"]
    assert isinstance(author, dict) and set(author) <= {"name", "email", "url"}
    assert all(word == word.lower() for word in manifest["keywords"])
    # Documented as at most three starter prompts, each with visible text.
    prompts = manifest["suggestedPrompts"]
    assert isinstance(prompts, list) and 1 <= len(prompts) <= 3
    assert all(isinstance(p, str) and p.strip() for p in prompts)
    assert not any(c in p for p in prompts for c in "<>")


# Publisher fields every host shows. Each manifest must carry the same values.
SHARED = ("author", "homepage", "repository", "license", "keywords")


def test_every_manifest_carries_the_same_publisher_metadata():
    portable = load(MANIFESTS["agent-plugins"])
    assert all(portable.get(key) for key in SHARED), portable
    for host, path in MANIFESTS.items():
        manifest = load(path)
        for key in SHARED:
            assert manifest.get(key) == portable[key], (host, key)
    [entry] = load(MARKETPLACES["cursor"])["plugins"]
    for key in SHARED:
        assert entry.get(key) == portable[key], ("cursor marketplace", key)


def test_the_cursor_marketplace_has_the_documented_fields():
    catalog = load(MARKETPLACES["cursor"])
    assert KEBAB.fullmatch(catalog["name"])
    assert catalog["owner"]["name"].strip()
    assert catalog["metadata"]["description"].strip()
    [entry] = catalog["plugins"]
    assert KEBAB.fullmatch(entry["name"])
    assert entry["version"] == VERSION
    portable = load(MANIFESTS["agent-plugins"])
    assert entry["description"] == portable["description"]
    assert entry["keywords"] == portable["keywords"]
    assert set(entry) <= {
        "name",
        "source",
        "description",
        "version",
        "author",
        "homepage",
        "repository",
        "license",
        "keywords",
        "logo",
        "category",
        "tags",
    }


def test_the_skill_scanner_covers_every_manifest_folder():
    import sys
    from importlib import util

    spec = util.spec_from_file_location("skill_scan", ROOT / "tools" / "skill_scan.py")
    module = util.module_from_spec(spec)
    sys.modules.setdefault("skill_scan", module)
    spec.loader.exec_module(module)
    roots = {Path(root).resolve() for root in module.DEFAULT_ROOTS}
    for path in [*MANIFESTS.values(), *MARKETPLACES.values()]:
        resolved = path.resolve()
        assert resolved in roots or any(r in resolved.parents for r in roots), path


def test_the_wheel_bundles_the_same_skill_folder():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    include = project["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert include["skills"] == "evidence_atlas/_bundled_skill"
