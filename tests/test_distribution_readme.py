"""Distribution: the README states the problem, shows a caught quote, and installs in two lines."""

from __future__ import annotations

import json
import re
from pathlib import Path

from evidence_atlas.setup import _AGENT_ROOTS

ROOT = Path(__file__).resolve().parents[1]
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
PRODUCTION_PATH = ROOT / "docs" / "evidence" / "production.md"
PRODUCTION = (
    PRODUCTION_PATH.read_text(encoding="utf-8") if PRODUCTION_PATH.exists() else ""
)
NAMES = {
    "claude": "Claude Code",
    "codex": "Codex",
    "cursor": "Cursor",
    "gemini": "Gemini CLI",
    "copilot": "Copilot CLI",
    "opencode": "OpenCode",
}
AGENTS = {NAMES[key]: folder for key, _, _, folder in _AGENT_ROOTS}
STATUSES = {"Tested", "Documented, untested"}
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


def section(title: str) -> str:
    start = README.index(f"\n## {title}\n")
    end = README.find("\n## ", start + 1)
    return README[start : end if end != -1 else len(README)]


def test_first_three_lines_state_the_problem_and_the_fix():
    assert LINES[0] == "# Evidence Atlas"
    assert LINES[1] == ""
    pitch = LINES[2].lower()
    assert "invent" in pitch and "quote" in pitch and "citation" in pitch
    assert "exit code 4" in pitch or "fails" in pitch


def test_the_caught_quote_example_is_real_recorded_output():
    top = README[: README.index("\n## Install\n")]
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
    install = section("Install")
    assert "uv tool install evidence-atlas\n" in install
    assert "eatlas setup --yes" in install
    assert "uv tool update-shell" in install
    assert "/plugin marketplace add sumitjadhav1703/Evidence-Atlas" in install
    assert f"/plugin install evidence-atlas@{MARKETPLACE['name']}" in install
    assert MARKETPLACE["name"] == "evidence-atlas"


def test_local_wheel_instructions_live_only_in_development():
    before = README[: README.index("\n## Development\n")]
    assert ".whl" not in before
    assert "--require-hashes -r requirements-release.txt" not in before
    development = section("Development")
    assert "evidence_atlas-0.1.0-py3-none-any.whl" in development
    assert "--require-hashes -r requirements-release.txt" in development
    assert "uv run --locked pytest -q" in development


def test_production_sections_appear_in_order():
    titles = [line[3:] for line in LINES if line.startswith("## ")]
    assert titles == [
        "Install",
        "Supported agents",
        "Quick start",
        "How it works",
        "Uninstall",
        "Security",
        "Evidence and benchmarks",
        "Development",
        "Contributing",
        "License",
    ]


def test_badges_are_ci_and_license_only():
    top = README[: README.index("\n## Install\n")]
    badges = re.findall(r"!\[[^\]]*\]\((https://[^)]+)\)", top)
    assert len(badges) == 2, badges
    ci, license_badge = badges
    assert "sumitjadhav1703/Evidence-Atlas/actions/workflows/ci.yml/badge.svg" in ci
    assert "license" in license_badge.lower()
    assert "pypi" not in top.lower()


def agent_rows() -> dict[str, list[str]]:
    table = section("Supported agents")
    rows = {}
    for line in table.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 4 and cells[0] in AGENTS:
            rows[cells[0]] = cells
    return rows


def test_supported_agents_table_lists_the_six_setup_agents():
    rows = agent_rows()
    assert set(rows) == set(AGENTS)
    header = section("Supported agents").split("\n| ", 1)[1].split("\n", 1)[0]
    assert "Status" in header
    for name, cells in rows.items():
        assert STATUSES & set(cells), (name, cells)
        folder = f"~/{AGENTS[name].as_posix()}"
        assert folder in " ".join(cells), (name, folder)


def test_every_tested_row_has_a_recorded_host_check():
    checks = PRODUCTION.split("\n## Host checks\n", 1)[1].split("\n## ", 1)[0]
    tested = [name for name, cells in agent_rows().items() if "Tested" in cells]
    assert tested, "expected at least one tested agent"
    for name in tested:
        rows = [line for line in checks.splitlines() if line.startswith(f"| {name} |")]
        assert rows and all("PASS" in row for row in rows), name
    for name, cells in agent_rows().items():
        if "Tested" not in cells:
            assert "Documented, untested" in cells, name


def test_uninstall_section_covers_cli_plugins_and_the_tool():
    text = section("Uninstall")
    for command in (
        "eatlas uninstall\n",
        "eatlas uninstall --yes",
        "eatlas uninstall --purge --yes",
        "/plugin uninstall evidence-atlas@evidence-atlas",
        "codex plugin remove evidence-atlas@evidence-atlas",
        "uv tool uninstall evidence-atlas",
    ):
        assert command in text, command


def test_agents_doc_covers_each_agent_with_a_verified_link():
    for name, folder in AGENTS.items():
        start = AGENTS_DOC.index(f"\n## {name}\n")
        end = AGENTS_DOC.find("\n## ", start + 1)
        body = AGENTS_DOC[start : end if end != -1 else len(AGENTS_DOC)]
        assert f"~/{folder.as_posix()}" in body, name
        assert re.search(r"\]\(https://[^)]+\)", body), name
        assert "eatlas uninstall" in body, name
    assert "/plugin uninstall evidence-atlas@evidence-atlas" in AGENTS_DOC
    assert "codex plugin remove evidence-atlas@evidence-atlas" in AGENTS_DOC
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
    paths = re.findall(re.escape(base) + r"(?:blob|tree)/main/([^)#\s]+)", README)
    assert paths
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == []
