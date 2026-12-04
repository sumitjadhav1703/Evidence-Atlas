"""Task 4.2b: skill frontmatter, skill parity with the CLI contract, and host parity.

Audit section 9.C items 1 to 3. The skills must describe the CLI as `eatlas schema cli`
reports it, so the error table and the exit codes are compared with the CLI itself.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from evidence_atlas import cli

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT
SKILLS = PLUGIN / "skills"
CORE = SKILLS / "evidence-atlas"
RESEARCH = SKILLS / "eatlas-research"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
UV_PAGE = "https://docs.astral.sh/uv/getting-started/installation/"

# Commands that read a pack or report, or print versions and schemas. None of them
# writes outside its own output, fetches anything or changes the profile.
OFFLINE = {
    "Bash(eatlas --version)",
    "Bash(eatlas version *)",
    "Bash(eatlas schema *)",
    "Bash(eatlas read *)",
    "Bash(eatlas show *)",
    "Bash(eatlas check *)",
    "Bash(eatlas cite *)",
}
ALLOWED_TOOLS = {
    "evidence-atlas": {"Read", *OFFLINE},
    "eatlas-research": {
        "Read",
        "WebSearch",
        "Bash(eatlas collect --dry-run *)",
        *OFFLINE,
    },
}
# Subcommands that fetch, write packs or exports, or change the profile.
GATED = ("capture", "collect", "export", "pack", "setup", "doctor", "uninstall")


def frontmatter(skill: str) -> tuple[dict, str]:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    _, head, body = text.split("---\n", 2)
    return yaml.safe_load(head), body


def tools(value: str) -> list[str]:
    """Split a space-separated allowed-tools string, keeping `Tool(args)` whole."""
    return re.findall(r"[A-Za-z]+\([^)]*\)|[A-Za-z]+", value)


def schema_cli(tmp_path) -> dict:
    home = tmp_path / "home"
    home.mkdir()
    result = CliRunner().invoke(
        cli.main, ["schema", "cli"], env={"HOME": str(home), "USERPROFILE": str(home)}
    )
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def skill_files() -> list[Path]:
    return sorted(path for path in SKILLS.rglob("*") if path.is_file())


# --- 9.C.1 allowed-tools ---------------------------------------------------


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_allowed_tools_pre_approve_only_offline_commands(skill):
    fields, _ = frontmatter(skill)
    value = fields["allowed-tools"]
    assert isinstance(value, str), value  # one string, as the Agent Skills spec has it
    granted = tools(value)
    assert len(granted) == len(set(granted)), granted
    assert set(granted) == ALLOWED_TOOLS[skill]


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_allowed_tools_never_grant_network_writes_or_launchers(skill):
    fields, _ = frontmatter(skill)
    granted = tools(fields["allowed-tools"])
    assert not {"Write", "Edit", "WebFetch", "Bash", "PowerShell"} & set(granted)
    for rule in granted:
        if not rule.startswith("Bash("):
            continue
        command = rule[len("Bash(") : -1]
        words = command.split()
        assert words[0] == "eatlas", rule  # no sh, powershell, python or uvx grant
        # A `*` only at the end, after the subcommand, as Claude Code requires.
        assert "*" not in command[:-1], rule
        assert command != "eatlas *", rule
        if words[1] in GATED:
            assert command == "eatlas collect --dry-run *", rule


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_skill_body_explains_the_approval_gate(skill):
    _, body = frontmatter(skill)
    assert "`allowed-tools` pre-approves only" in body
    assert "still ask" in body


# --- 9.C.2 parity with the CLI contract ------------------------------------


def exit_rows(body: str) -> dict[str, str]:
    return dict(re.findall(r"(?m)^\| (\d) \| (.+?) \|$", body))


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_exit_code_table_lists_every_cli_exit_code(skill, tmp_path):
    _, body = frontmatter(skill)
    assert sorted(exit_rows(body)) == sorted(schema_cli(tmp_path)["exit_codes"])
    assert sorted(cli.EXIT_CODES) == [str(n) for n in range(7)]


@pytest.mark.parametrize(
    ("skill", "launcher"),
    [
        ("evidence-atlas", "scripts/run"),
        ("eatlas-research", "../evidence-atlas/scripts/run"),
    ],
)
def test_both_skills_name_the_launchers_relative_to_the_skill_directory(
    skill, launcher
):
    _, body = frontmatter(skill)
    assert f"sh {launcher}.sh --version" in body
    assert (
        f"powershell -NoProfile -ExecutionPolicy Bypass -File {launcher}.ps1 --version"
        in body
    )
    assert "relative to this skill's directory" in body
    assert "python -m evidence_atlas" in body
    for target in (launcher + ".sh", launcher + ".ps1"):
        assert (SKILLS / skill / target).resolve().is_file(), target


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_both_skills_cover_cite_fuzzy_and_stdin_check(skill):
    _, body = frontmatter(skill)
    assert 'eatlas cite RUN "' in body
    assert "--fuzzy" in body
    assert "eatlas check - --run RUN --json" in body
    assert "display_text" in body


def test_research_previews_with_dry_run_before_collecting():
    _, body = frontmatter("eatlas-research")
    preview = body.index("eatlas collect --dry-run --seeds seeds.json")
    real = body.index("eatlas collect --seeds seeds.json")
    assert preview < real
    workflow = (RESEARCH / "references" / "workflow.md").read_text(encoding="utf-8")
    assert "--dry-run" in workflow


def test_research_links_resolve_to_shared_references():
    _, body = frontmatter("eatlas-research")
    for target in re.findall(r"\]\(([^)]+\.md)\)", body):
        assert (RESEARCH / target).resolve().is_file(), target
    assert "../evidence-atlas/references/errors.md" in body
    assert "../evidence-atlas/references/schema.md" in body


def test_schema_reference_binds_the_cursor_to_evidence_selectors_and_mode():
    text = (CORE / "references" / "schema.md").read_text(encoding="utf-8")
    for phrase in (
        "SHA-256 of `evidence.json`",
        "`--source`",
        "`--block`",
        "`raw`",
        "`escaped`",
        "`INVALID_CURSOR`",
        "`--max-tokens` is not part of the cursor",
        "UTF-8 bytes",
    ):
        assert phrase in text, phrase
    assert "same token budget" not in text


def error_rows(text: str) -> list[tuple[str, list[int], str]]:
    rows = re.findall(r"(?m)^\| `([A-Z_]+)` \| ([0-9, ]+) \| (.+?) \|$", text)
    return [
        (code, [int(n) for n in exits.split(",")], meaning)
        for code, exits, meaning in rows
    ]


def test_error_reference_table_equals_the_cli_error_codes(tmp_path):
    text = (CORE / "references" / "errors.md").read_text(encoding="utf-8")
    expected = [
        (entry["code"], entry["exit_codes"], entry["meaning"])
        for entry in schema_cli(tmp_path)["error_codes"]
    ]
    assert error_rows(text) == expected
    assert [code for code, _, _ in expected] == [code for code, *_ in cli.ERROR_CODES]


def test_error_reference_covers_the_envelope_and_the_launcher_error(tmp_path):
    text = (CORE / "references" / "errors.md").read_text(encoding="utf-8")
    for field in schema_cli(tmp_path)["error_envelope"]:
        assert f"`{field}`" in text, field
    assert "`CLI_MISSING`" in text


def test_uv_missing_guidance_shows_the_install_page_and_runs_nothing():
    errors = (CORE / "references" / "errors.md").read_text(encoding="utf-8")
    [line] = [
        line for line in errors.splitlines() if line.startswith("- On `UV_MISSING`")
    ]
    assert UV_PAGE in line
    assert "Do not run" in line
    for skill in ALLOWED_TOOLS:
        _, body = frontmatter(skill)
        assert UV_PAGE in body
        assert "Never run an installer yourself." in body


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_exit_5_row_never_follows_next_action_unconditionally(skill):
    # doctor --json can return the uv installer as next_action (UV_MISSING), so the
    # exit-5 row must scope next_action and route UV_MISSING to the install page.
    _, body = frontmatter(skill)
    row = exit_rows(body)["5"]
    assert not re.search(r"(?i)^follow `next_action`", row), row
    assert "installs nothing" in row, row
    assert "`UV_MISSING`" in row and UV_PAGE in row, row


PIPE_TO_SHELL = re.compile(r"\|\s*(?:sudo\s+)?(?:sh|bash|zsh|iex|Invoke-Expression)\b")


@pytest.mark.parametrize(
    "path", skill_files(), ids=lambda p: p.relative_to(SKILLS).as_posix()
)
def test_no_skill_file_pipes_a_download_into_a_shell(path):
    text = path.read_text(encoding="utf-8")
    assert not PIPE_TO_SHELL.search(text), path
    assert "install.sh" not in text and "install.ps1" not in text, path


@pytest.mark.parametrize("skill", sorted(ALLOWED_TOOLS))
def test_skills_stay_concise(skill):
    # A loaded skill stays in context; keep each one small.
    data = (SKILLS / skill / "SKILL.md").read_bytes()
    assert len(data) <= 6000, len(data)


# --- 9.C.3 cross-host parity -----------------------------------------------


def openai_yaml(skill: str) -> dict:
    return yaml.safe_load(
        (SKILLS / skill / "agents" / "openai.yaml").read_text(encoding="utf-8")
    )


def test_both_skills_ship_matching_codex_metadata():
    core, research = openai_yaml("evidence-atlas"), openai_yaml("eatlas-research")
    assert set(core) == set(research) == {"interface", "policy"}
    assert set(core["interface"]) == set(research["interface"])
    assert core["interface"]["display_name"] == "Evidence Atlas"
    assert "$evidence-atlas" in core["interface"]["default_prompt"]
    assert "$eatlas-research" in research["interface"]["default_prompt"]
    # The core skill may load on its own; research runs only when asked.
    assert core["policy"] == {"allow_implicit_invocation": True}
    assert research["policy"] == {"allow_implicit_invocation": False}
    research_fields, _ = frontmatter("eatlas-research")
    core_fields, _ = frontmatter("evidence-atlas")
    assert research_fields["disable-model-invocation"] is True
    assert "disable-model-invocation" not in core_fields


def test_skill_agents_folders_hold_only_codex_metadata():
    found = sorted(
        path.relative_to(SKILLS).as_posix() for path in SKILLS.glob("*/agents/*")
    )
    assert found == [
        "eatlas-research/agents/openai.yaml",
        "evidence-atlas/agents/openai.yaml",
    ]


def test_codex_marketplace_policy_uses_documented_values():
    catalog = json.loads(
        (ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8")
    )
    [entry] = catalog["plugins"]
    # https://developers.openai.com/codex/plugins/build#marketplace-metadata
    assert entry["policy"]["installation"] in {
        "AVAILABLE",
        "INSTALLED_BY_DEFAULT",
        "NOT_AVAILABLE",
    }
    assert entry["policy"]["authentication"] in {"ON_INSTALL", "ON_USE"}
    assert entry["category"].strip()


def test_uninstall_names_the_documented_claude_code_removal():
    from evidence_atlas import uninstall

    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    command = "/plugin uninstall evidence-atlas@evidence-atlas"
    assert command in uninstall.PLUGIN_STEP
    claude = agents.split("## Claude Code", 1)[1].split("\n## ", 1)[0]
    assert f"`{command}`" in claude


def test_roadmap_counts_match_setup_and_the_agents_page():
    from evidence_atlas.setup import _AGENT_ROOTS

    roadmap = (ROOT / "docs" / "roadmap.md").read_text(encoding="utf-8")
    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    words = {8: "eight", 13: "13"}
    assert f"writes both skills to {words[len(_AGENT_ROOTS)]} agent folders" in roadmap
    sections = [line for line in agents.splitlines() if line.startswith("## ")]
    hosts = [
        line
        for line in sections
        if line not in ("## Remove everything", "## Supported agents")
    ]
    assert f"all {words[len(hosts)]} agents it covers" in roadmap
    marketplaces = ["`.claude-plugin/`", "`.agents/`", "`.cursor-plugin/`"]
    assert all(name in roadmap for name in marketplaces)
