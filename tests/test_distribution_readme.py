"""Distribution: the README states the problem, shows a caught quote, and installs in two lines.

The README follows the obra/superpowers order. The per-agent table lives in docs/agents.md.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from evidence_atlas.setup import _AGENT_ROOTS

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
README = (ROOT / "README.md").read_text(encoding="utf-8")
LINES = README.splitlines()
TRANSCRIPT = (ROOT / "docs" / "assets" / "demo-transcript.txt").read_text(
    encoding="utf-8"
)
MARKETPLACE = json.loads(
    (ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
)
AGENTS_DOC_PATH = ROOT / "docs" / "agents.md"
AGENTS_DOC = (
    AGENTS_DOC_PATH.read_text(encoding="utf-8") if AGENTS_DOC_PATH.exists() else ""
)
HOSTS_PATH = ROOT / "docs" / "evidence" / "agent-plugins.md"
HOSTS = HOSTS_PATH.read_text(encoding="utf-8") if HOSTS_PATH.exists() else ""
HARNESSES = (
    "Claude Code",
    "Codex",
    "Cursor",
    "Antigravity CLI (formerly Gemini CLI)",
    "GitHub Copilot CLI",
    "OpenCode",
    "Kiro",
    "Windsurf (Devin Desktop)",
    "Goose",
    "Amp",
    "Cline",
    "Roo Code",
    "Factory Droid",
)
SETUP_NAMES = {
    "claude": "Claude Code",
    "codex": "Codex",
    "cursor": "Cursor",
    "gemini": "Antigravity CLI (formerly Gemini CLI)",
    "copilot": "GitHub Copilot CLI",
    "opencode": "OpenCode",
    "kiro": "Kiro",
    "cline": "Cline",
}
# Folder each harness reads from setup: its own, or the shared ~/.agents/skills.
FOLDERS = {SETUP_NAMES[key]: folder.as_posix() for key, _, _, folder in _AGENT_ROOTS}
FOLDERS |= {
    name: ".agents/skills" for name in ("Windsurf (Devin Desktop)", "Goose", "Amp")
}
FOLDERS["Factory Droid"] = ".agents/skills"
STATUSES = ("Tested", "Documented, untested", "Not supported")
STATUS = re.compile(
    r"Skills: (Tested|Documented, untested|Not supported)\. "
    r"Plugin: (Tested|Documented, untested|Not supported)\."
)
# The command that removes each native package.
PLUGIN_REMOVAL = {
    "Claude Code": "/plugin uninstall evidence-atlas@evidence-atlas",
    "Codex": "codex plugin remove evidence-atlas@evidence-atlas",
    "Antigravity CLI (formerly Gemini CLI)": "agy plugin uninstall evidence-atlas",
    "GitHub Copilot CLI": "copilot plugin uninstall evidence-atlas",
    "Kiro": "/powers uninstall evidence-atlas",
    "Windsurf (Devin Desktop)": "devin plugins remove evidence-atlas",
    "Factory Droid": "droid plugin uninstall evidence-atlas@Evidence-Atlas",
}
NUMBER = r"\d+(?:[.,]\d+)*"
# Result files: dated evidence logs, the benchmark page and its data, the demo transcript.
EVIDENCE = set(
    re.findall(
        NUMBER,
        "\n".join(
            path.read_text(encoding="utf-8")
            for path in [
                *sorted((ROOT / "docs" / "evidence").glob("*.md")),
                ROOT / "bench" / "README.md",
                *sorted((ROOT / "bench" / "results").glob("*.json")),
                ROOT / "docs" / "assets" / "demo-transcript.txt",
            ]
        ),
    )
)


def section(title: str, text: str = README) -> str:
    start = text.index(f"\n## {title}\n")
    end = text.find("\n## ", start + 1)
    return text[start : end if end != -1 else len(text)]


def test_first_three_lines_state_the_problem_and_the_fix():
    assert LINES[0] == "# Evidence Atlas"
    assert LINES[1] == ""
    pitch = LINES[2].lower()
    assert "invent" in pitch and "quote" in pitch and "citation" in pitch
    assert "exit code 4" in pitch or "fails" in pitch


def test_the_caught_quote_example_is_real_recorded_output():
    top = README[: README.index("\n## How it works\n")]
    for line in (
        '"The median leaf width was 99 mm in week four." [S1#B4]',
        "$ eatlas check report.md --run RUN",
        "1:1 quote_mismatch [S1#B4]",
        "[exit 4]",
    ):
        assert line in top, line
        assert line in TRANSCRIPT, line


def test_no_gif_or_placeholder_ships():
    assert "demo.gif" not in README
    assert "placeholder" not in README.lower()
    assert "TODO" not in README


def test_install_section_has_the_two_paths():
    install = section("Installation")
    assert "uv tool install evidence-atlas\n" in install
    assert "eatlas setup --yes" in install
    assert "uv tool update-shell" in install
    assert "/plugin marketplace add sumitjadhav1703/Evidence-Atlas" in install
    assert f"/plugin install evidence-atlas@{MARKETPLACE['name']}" in install
    assert MARKETPLACE["name"] == "evidence-atlas"


def test_local_wheel_instructions_live_only_in_the_development_guide():
    assert ".whl" not in README
    assert "--require-hashes -r requirements-release.txt" not in README
    guide = (ROOT / "docs" / "development.md").read_text(encoding="utf-8")
    wheel = section("Install a locally built wheel", guide)
    assert f"evidence_atlas-{VERSION}-py3-none-any.whl" in wheel
    assert "--require-hashes -r requirements-release.txt" in wheel
    assert "uv run --locked pytest -q" in section("Contributing")


def test_production_sections_appear_in_order():
    titles = [line[3:] for line in LINES if line.startswith("## ")]
    assert titles == [
        "How it works",
        "Installation",
        "The basic workflow",
        "What's inside",
        "Updating",
        "Uninstall",
        "Security",
        "Evidence and benchmarks",
        "Documentation",
        "Contributing",
        "License",
    ]


def test_badges_are_ci_and_license_only():
    top = README[: README.index("\n## How it works\n")]
    badges = re.findall(r"!\[[^\]]*\]\((https://[^)]+)\)", top)
    assert len(badges) == 2, badges
    ci, license_badge = badges
    assert "sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg" in ci
    assert "license" in license_badge.lower()
    assert "pypi" not in top.lower()


def table_rows(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("| ") and not line.startswith("| ---")
    ]


def agent_rows() -> dict[str, dict[str, str]]:
    header, *rows = table_rows(section("Supported agents", AGENTS_DOC))
    assert header == ["Harness", "Skill install", "Plugin install", "Status"]
    found = {}
    for harness, skills, plugin, status in rows:
        match = STATUS.fullmatch(status)
        assert match, (harness, status)
        found[harness] = {
            "skills": skills,
            "plugin": plugin,
            "Skills": match.group(1),
            "Plugin": match.group(2),
        }
    return found


def test_supported_agents_table_lists_every_harness_once():
    rows = agent_rows()
    assert list(rows) == list(HARNESSES)
    for name, folder in FOLDERS.items():
        assert f"~/{folder}" in rows[name]["skills"], (name, folder)
    assert set(SETUP_NAMES.values()) <= set(FOLDERS)


def test_not_supported_cells_give_a_reason():
    for name, row in agent_rows().items():
        for kind, cell in (("Skills", row["skills"]), ("Plugin", row["plugin"])):
            if row[kind] == "Not supported":
                assert cell.startswith("Not supported: "), (name, kind)
                assert len(cell.split()) >= 8, (name, kind, cell)
            else:
                assert not cell.startswith("Not supported"), (name, kind)


# Their plugin PASS rows predate the root plugin layout and were not re-run
# (docs/evidence/root-plugin-layout.md), so docs/agents.md lists them untested.
NESTED_LAYOUT_ONLY = {("GitHub Copilot CLI", "Plugin"), ("Factory Droid", "Plugin")}


def test_every_tested_cell_has_a_recorded_passing_host_check():
    checks = HOSTS.split("\n## Host checks\n", 1)[1].split("\n## ", 1)[0]
    rows = table_rows(checks)
    assert rows[0][:2] == ["Harness", "Kind"]
    tested = 0
    for name, row in agent_rows().items():
        for kind in ("Skills", "Plugin"):
            recorded = [r for r in rows[1:] if r[0] == name and r[1] == kind]
            if row[kind] == "Tested":
                tested += 1
                assert recorded and all(r[-1] == "PASS" for r in recorded), (name, kind)
            elif (name, kind) not in NESTED_LAYOUT_ONLY:
                assert not any(r[-1] == "PASS" for r in recorded), (name, kind)
    assert tested >= 4


def agents_section(name: str) -> str:
    start = AGENTS_DOC.index(f"\n## {name}\n")
    end = AGENTS_DOC.find("\n## ", start + 1)
    return AGENTS_DOC[start : end if end != -1 else len(AGENTS_DOC)]


def test_uninstall_section_covers_cli_plugins_and_the_tool():
    text = section("Uninstall")
    for command in (
        "`eatlas uninstall` previews",
        "eatlas uninstall --yes",
        "eatlas uninstall --purge --yes",
        "/plugin uninstall evidence-atlas@evidence-atlas",
        "codex plugin remove evidence-atlas@evidence-atlas",
        "uv tool uninstall evidence-atlas",
    ):
        assert command in text, command


def test_agents_doc_gives_install_update_remove_and_a_doc_link_for_each_harness():
    rows = agent_rows()
    for name in HARNESSES:
        body = agents_section(name)
        for label in ("**Install:**", "**Update:**", "**Remove:**", "**Docs:**"):
            assert label in body, (name, label)
        assert re.search(r"\*\*Docs:\*\*.*\]\(https://[^)]+\)", body), name
        if rows[name]["Skills"] != "Not supported":
            assert "eatlas uninstall --yes" in body, name
            assert f"~/{FOLDERS[name]}" in body, name
        if name in PLUGIN_REMOVAL:
            assert PLUGIN_REMOVAL[name] in body, name
            assert rows[name]["Plugin"] != "Not supported", name
    assert "docs/agents.md" in README


def prose(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", "", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    return re.sub(r"!\[[^\]]*\]", "", text)


def test_every_number_in_the_readme_comes_from_a_result_file():
    numbers = set(re.findall(NUMBER, prose(README)))
    missing = sorted(n for n in numbers if n not in EVIDENCE)
    assert missing == []


def test_no_unmeasured_speed_claim():
    lowered = README.lower()
    assert "30 seconds" not in lowered and "30-second" not in lowered


def test_gif_follow_up_is_tracked_in_docs_dev():
    todo = (ROOT / "docs" / "dev" / "TODO.md").read_text(encoding="utf-8")
    assert "GIF" in todo and "exit code 4" in todo


def test_links_work_on_the_pypi_page():
    # README.md becomes the permanent PyPI description, where relative links 404.
    targets = re.findall(r"\]\(([^)\s]+)\)", README)
    relative = [t for t in targets if not re.match(r"^(https?:|mailto:|#)", t)]
    assert relative == []


def test_absolute_repository_links_point_at_real_paths():
    base = "https://github.com/sumitjadhav1703/Evidence-Atlas/"
    paths = re.findall(re.escape(base) + r"(?:blob|tree)/main/([^)#\s`]+)", README)
    assert paths
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == []
