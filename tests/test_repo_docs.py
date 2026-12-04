"""Repository docs: one repository name, no stale handoff files, standalone contributor docs."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = "Frontier-" + "Atlas-Skill"  # split so this file does not match itself
DELETED = (
    "docs/STATUS.md",
    "docs/dev/HANDOFF.md",
    "docs/dev/CODEX_PLAN.md",
    "docs/dev/RENAME.md",
)
COMMANDS = (
    "uv lock --check",
    "uv run --locked ruff check .",
    "uv run --locked ruff format --check .",
    "uv run --locked pytest -q -W error",
    "python3 tools/check_release_lock.py",
    "tools/audit_report.py",
    "python3 tools/skill_scan.py --format text",
    "uv run --locked python tools/determinism_manifest.py",
    "python3 tools/check_artifacts.py",
    "claude plugin validate .",
)


def tracked(*pathspec: str) -> list[str]:
    return subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", *pathspec],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()


def test_live_files_use_the_current_repository_name():
    hits = []
    for name in tracked("--", ".", ":!docs/evidence", ":!uv.lock"):
        path = ROOT / name
        if not path.is_file() or path.suffix in {".gif", ".png", ".whl"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if OLD in text:
            hits.append(name)
    assert hits == []


def test_stale_handoff_documents_are_gone_and_unreferenced():
    for name in DELETED:
        assert not (ROOT / name).exists(), name
    live = [
        n
        for n in tracked("*.md", "*.py", "*.toml", "*.yml")
        if not n.startswith("docs/evidence/")
    ]
    for name in live:
        text = (ROOT / name).read_text(encoding="utf-8")
        for deleted in ("STATUS.md", "HANDOFF.md", "CODEX_PLAN.md", "RENAME.md"):
            if name == "tests/test_repo_docs.py":
                continue
            assert deleted not in text, (name, deleted)


def test_agents_and_contributing_carry_the_real_commands():
    for name in ("docs/dev/contributor-rules.md", "CONTRIBUTING.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        missing = [command for command in COMMANDS if command not in text]
        assert missing == [], (name, missing)


def test_agents_keeps_the_download_rule_verbatim():
    text = (ROOT / "docs" / "dev" / "contributor-rules.md").read_text(encoding="utf-8")
    assert "Never auto-download and execute software" in text
    for rule in (
        "synthetic or licensed fixtures",
        "provider calls, telemetry and credentials",
        "connect-time destination policy",
        "inert export",
        "atomic writes",
        "line endings",
    ):
        assert rule in text, rule
