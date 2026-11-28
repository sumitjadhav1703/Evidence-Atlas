"""Distribution: the README states the problem, shows a caught quote, and installs in two lines."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
LINES = README.splitlines()
TRANSCRIPT = (ROOT / "docs" / "assets" / "demo-transcript.txt").read_text(
    encoding="utf-8"
)
MARKETPLACE = json.loads(
    (ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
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
    assert "/plugin marketplace add sumitjadhav1703/Frontier-Atlas-Skill" in install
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


def test_existing_usage_sections_are_kept():
    for title in (
        "Try an offline evidence pack",
        "Verify a report",
        "Collect approved URLs",
        "Release checks and benchmarks",
        "Verified support",
        "Project guide",
    ):
        assert f"\n## {title}\n" in README, title


def test_no_unmeasured_speed_claim():
    lowered = README.lower()
    assert "30 seconds" not in lowered and "30-second" not in lowered


def test_gif_follow_up_is_tracked_in_docs_dev():
    todo = (ROOT / "docs" / "dev" / "TODO.md").read_text(encoding="utf-8")
    assert "GIF" in todo and "exit code 4" in todo


def test_links_work_on_the_pypi_page():
    # README.md becomes the permanent PyPI description, where relative links 404.
    import re

    targets = re.findall(r"\]\(([^)\s]+)\)", README)
    relative = [t for t in targets if not re.match(r"^(https?:|mailto:|#)", t)]
    assert relative == []


def test_absolute_repository_links_point_at_real_paths():
    import re

    base = "https://github.com/sumitjadhav1703/Frontier-Atlas-Skill/"
    paths = re.findall(re.escape(base) + r"(?:blob|tree)/main/([^)#\s]+)", README)
    assert paths
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == []
