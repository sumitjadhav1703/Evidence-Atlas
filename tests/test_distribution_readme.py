"""Distribution: the README states the problem, shows a caught quote, and installs in two lines.

README.md is also the permanent PyPI page, so every link and image is absolute, and
every claim, number and demo traces to a committed file or a real run. The full
per-agent table lives in docs/agents.md; the README's "Works with" table copies it.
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
# The latest host-check run; every "Tested" cell must have a PASS row in it.
HOSTS_PATH = ROOT / "docs" / "evidence" / "agent-compat.md"
HOSTS = HOSTS_PATH.read_text(encoding="utf-8") if HOSTS_PATH.exists() else ""
HARNESSES = (
    "Claude Code",
    "Codex",
    "GitHub Copilot CLI",
    "Gemini CLI",
    "Antigravity CLI",
    "Goose",
    "OpenClaw",
    "Hermes Agent",
    "Qwen Code",
    "Factory Droid",
    "OpenCode",
    "Amp",
    "Grok Build (formerly Cursor)",
    "Kiro",
    "Windsurf (Devin Desktop)",
    "Mistral Vibe",
    "Cline",
    "Letta Code",
    "Qoder",
    "Roo Code",
)
SETUP_NAMES = {
    "claude": "Claude Code",
    "codex": "Codex",
    "cursor": "Grok Build (formerly Cursor)",
    "gemini": "Gemini CLI",
    "copilot": "GitHub Copilot CLI",
    "opencode": "OpenCode",
    "kiro": "Kiro",
    "cline": "Cline",
    "hermes": "Hermes Agent",
    "letta": "Letta Code",
    "qoder": "Qoder",
}
# Folder each harness reads from setup: its own, or the shared ~/.agents/skills.
FOLDERS = {SETUP_NAMES[key]: folder.as_posix() for key, _, _, folder in _AGENT_ROOTS}
FOLDERS |= {
    name: ".agents/skills"
    for name in (
        "Windsurf (Devin Desktop)",
        "Goose",
        "Amp",
        "Factory Droid",
        "OpenClaw",
        "Qwen Code",
        "Mistral Vibe",
    )
}
# Antigravity CLI reads the folder setup writes for Gemini CLI.
FOLDERS["Antigravity CLI"] = ".gemini/skills"
STATUSES = ("Tested", "Documented, untested", "Not supported")
STATUS = re.compile(
    r"Skills: (Tested|Documented, untested|Not supported)\. "
    r"Plugin: (Tested|Documented, untested|Not supported)\."
)
# The command that removes each native package.
PLUGIN_REMOVAL = {
    "Claude Code": "/plugin uninstall evidence-atlas@evidence-atlas",
    "Codex": "codex plugin remove evidence-atlas@evidence-atlas",
    "Antigravity CLI": "agy plugin uninstall evidence-atlas",
    "Gemini CLI": "gemini extensions uninstall evidence-atlas",
    "OpenClaw": "openclaw plugins uninstall evidence-atlas",
    "Qwen Code": "qwen extensions uninstall evidence-atlas",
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


RAW = "https://raw.githubusercontent.com/sumitjadhav1703/Evidence-Atlas/main/"
TOP = README[: README.index("\n## Why\n")]


def test_the_top_names_the_tool_states_the_problem_and_the_fix():
    assert LINES[0] == '<h1 align="center">'
    assert 'alt="Evidence Atlas"' in README[: README.index("</h1>")]
    assert "<strong>Spellcheck for made-up quotes.</strong>" in TOP
    [pitch] = [line for line in LINES if line.startswith("AI research agents")]
    lowered = pitch.lower()
    assert "invent" in lowered and "quote" in lowered and "citation" in lowered
    assert "exit code 4" in lowered
    for banned in ("lie detector", "fact-check", "proves", "guarantee"):
        assert banned not in TOP.lower(), banned


def test_the_caught_quote_example_is_real_recorded_output():
    example = section("Try it")
    for line in (
        "The field team counted 12 herons at dawn on the north marsh.",
        "eatlas capture notes.txt --format text --out demo-run",
        "eatlas show demo-run --source S1 --block B1",
        'The team "counted 15 herons at dawn" [S1#B1].',
        "$ eatlas check report.md --run demo-run",
        "1:10 quote_mismatch [S1#B1]",
        "1:10 verified [S1#B1]",
    ):
        assert line in example, line
        assert line in TRANSCRIPT, line
    assert "exits with code 4" in example and "exits 0" in example


def test_the_hero_gif_is_the_vhs_recording_and_nothing_is_a_placeholder():
    assert f'src="{RAW}docs/assets/hero.gif"' in TOP
    assert "docs/assets/tapes/hero.tape" in TOP
    assert "docs/assets/demo-transcript.txt" in TOP
    assert "demo.gif" not in README
    assert "placeholder" not in README.lower()
    assert "TODO" not in README


def images() -> list[tuple[str, str]]:
    """(tag, url) for every <img src> and <source srcset> in the README."""
    found = re.findall(r'<(img|source)\b[^>]*?\b(?:src|srcset)="([^"]+)"', README)
    assert found
    return found


def test_every_image_is_absolute_tracked_and_described():
    for tag, url in images():
        assert url.startswith(RAW), url
        path = ROOT / url[len(RAW) :]
        assert path.is_file(), url
        assert path.stat().st_size < 3_000_000, url
    for img in re.findall(r"<img\b[^>]*>", README):
        alt = re.search(r'\balt="([^"]+)"', img)
        assert alt and len(alt.group(1)) >= 12 or 'alt="Evidence Atlas"' in img, img
    # Light and dark variants come in pairs.
    for dark in [u for _, u in images() if "-dark." in u]:
        assert dark.replace("-dark.", "-light.") in README, dark


def test_install_is_two_lines_and_works_with_has_both_paths():
    assert "```text\nuv tool install evidence-atlas\neatlas setup --yes\n```" in TOP
    works = section("Works with")
    for text in (
        "eatlas setup --dry-run",
        "eatlas doctor --json",
        "uv tool update-shell",
        "/plugin marketplace add sumitjadhav1703/Evidence-Atlas",
        f"/plugin install evidence-atlas@{MARKETPLACE['name']}",
    ):
        assert text in works, text
    assert MARKETPLACE["name"] == "evidence-atlas"
    # Each main agent's plugin commands are shown, not folded away.
    assert "<details>" not in works
    for agent in ("Claude Code", "Codex", "GitHub Copilot CLI", "Antigravity CLI"):
        assert f"\n### {agent}\n\n```text\n" in works, agent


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
        "Why",
        "How it works",
        "Try it",
        "Works with",
        "What's inside",
        "Security and privacy",
        "Limitations",
        "FAQ",
        "Evidence and benchmarks",
        "Updating",
        "Uninstall",
        "Documentation",
        "Contributing",
        "License",
    ]
    assert len(LINES) <= 250


def test_limitations_name_what_the_check_does_not_prove():
    limits = section("Limitations")
    assert "not a true claim" in limits
    assert "Paraphrases are not checked" in limits
    assert "synthetic" in limits and "one macOS arm64 machine" in limits
    assert "untested" in limits


def test_badges_are_ci_license_and_pypi_only():
    # Added only after evidence-atlas was published to PyPI.
    badges = re.findall(r"!\[[^\]]*\]\((https://[^)]+)\)", TOP)
    assert len(badges) == 4, badges
    ci, license_badge, version, python = badges
    assert "sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg" in ci
    assert "license" in license_badge.lower()
    assert version == "https://img.shields.io/pypi/v/evidence-atlas.svg"
    assert python == "https://img.shields.io/pypi/pyversions/evidence-atlas.svg"
    requires = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["requires-python"]
    assert requires == ">=3.11,<3.15"


def table_rows(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("| ") and not line.startswith("| ---")
    ]


def agent_rows() -> dict[str, dict[str, str]]:
    supported = section("Supported agents", AGENTS_DOC).split("\n### ", 1)[0]
    header, *rows = table_rows(supported)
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


# Short names in the README table for the docs/agents.md harness names.
README_NAMES = {
    "Grok Build": "Grok Build (formerly Cursor)",
    "Windsurf": "Windsurf (Devin Desktop)",
}


def test_works_with_table_copies_the_status_from_docs_agents():
    rows = agent_rows()
    header, *table = table_rows(section("Works with"))
    assert header == ["Agent", "Plugin", "Skill install"]
    listed = set()
    for names, plugin, skills in table:
        for short in names.split(", "):
            name = README_NAMES.get(short, short)
            assert name in rows, name
            assert (plugin, skills) == (rows[name]["Plugin"], rows[name]["Skills"]), (
                name
            )
            listed.add(name)
    # Only a harness with nothing to install may be left out.
    for name in set(rows) - listed:
        assert rows[name]["Plugin"] == rows[name]["Skills"] == "Not supported", name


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
            else:
                assert not any(r[-1] == "PASS" for r in recorded), (name, kind)
    assert tested >= 16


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
    text = re.sub(r"!\[[^\]]*\]", "", text)
    return re.sub(r"<[^>]+>", "", text)


def test_every_number_in_the_readme_comes_from_a_result_file():
    numbers = set(re.findall(NUMBER, prose(README)))
    missing = sorted(n for n in numbers if n not in EVIDENCE)
    assert missing == []


def test_no_unmeasured_speed_claim():
    lowered = README.lower()
    for claim in ("30 seconds", "30-second", "60 seconds", "60-second", "a minute"):
        assert claim not in lowered, claim
    assert not re.search(r"\b\d+ (second|minute)s?\b", lowered)
    for word in ("blazing", "lightning", "instant"):
        assert word not in lowered, word


def test_links_work_on_the_pypi_page():
    # README.md becomes the permanent PyPI description, where relative links 404.
    targets = re.findall(r"\]\(([^)\s]+)\)", README)
    relative = [t for t in targets if not re.match(r"^(https?:|mailto:|#)", t)]
    assert relative == []


def test_absolute_repository_links_point_at_real_paths():
    base = "https://github.com/sumitjadhav1703/Evidence-Atlas/"
    paths = re.findall(re.escape(base) + r'(?:blob|tree)/main/([^)#\s`"]+)', README)
    assert paths
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == []
