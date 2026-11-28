import json
import os
import re
import shutil
import tempfile
from importlib.metadata import version
from pathlib import Path, PurePosixPath

import pytest
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from evidence_atlas.capture import capture_source
from evidence_atlas.cli import main
from evidence_atlas.models import Evidence, Limits
from evidence_atlas.pack import create

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "evidence-atlas"
SKILLS = ("evidence-atlas", "eatlas-research")
STAMP = "2026-11-01T13:00:00Z"
VERSION = version("evidence-atlas")


def cli(*args, expected=0):
    result = CliRunner().invoke(main, [*map(str, args), "--json"])
    assert result.exit_code == expected, (result.output, result.exception)
    return json.loads(result.stdout or result.stderr)


def typed_error(payload):
    assert payload["code"] and payload["message"] and payload["next_action"]
    assert isinstance(payload["retryable"], bool)


@pytest.fixture
def profile(monkeypatch, tmp_path):
    home = tmp_path / "été profile"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    for name in (
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
        "TMPDIR",
        "TEMP",
        "TMP",
    ):
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setenv(name, str(path))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    for name in (".claude", ".codex"):
        (home / name).mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmpdir"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / ("uv.exe" if os.name == "nt" else "uv")
    uv.touch()
    monkeypatch.setenv("PATH", str(bin_dir))
    if os.name == "nt":
        monkeypatch.setenv("PATHEXT", ".EXE;.CMD")
    else:
        uv.chmod(0o700)
    monkeypatch.chdir(tmp_path)
    return home, uv


def installed_paths(home):
    return [
        home / agent / "skills" / skill / "SKILL.md"
        for agent in (".claude", ".agents")
        for skill in SKILLS
    ]


def test_setup_preview_install_demo_and_idempotence(profile, tmp_path):
    home, _ = profile
    paths = installed_paths(home)
    before = set(tmp_path.rglob("*"))

    preview = cli("setup", "--dry-run")

    assert preview["status"] == "dry_run"
    assert preview["demo"] is None
    assert set(paths) <= {Path(change["path"]) for change in preview["changes"]}
    assert set(tmp_path.rglob("*")) == before

    installed = cli("setup", "--yes")
    assert installed["status"] == "ok"
    assert installed["demo"] == {"capture": "ok", "check": "verified"}
    before_install = {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths
    }
    for path in paths:
        assert (
            path.read_bytes()
            == (PLUGIN / "skills" / path.parent.name / path.name).read_bytes()
        )

    repeated = cli("setup", "--yes")
    assert repeated["status"] == "ok"
    assert {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths
    } == before_install
    assert cli("doctor")["status"] == "ok"


def test_doctor_repairs_owned_state_and_uninstall_preserves_user_files(
    profile, tmp_path
):
    home, _ = profile
    cli("setup", "--yes")
    paths = installed_paths(home)
    managed = cli("doctor")["paths"]
    assert all(
        Path(managed[key]).resolve().is_relative_to(tmp_path.resolve())
        for key in ("cache", "quarantine", "runs")
    )
    cache = Path(managed["cache"])
    quarantine = Path(managed["quarantine"])
    corrupt_run = Path(managed["runs"]) / "broken run"
    corrupt_run.mkdir(parents=True)
    corrupt = b"deliberately invalid run JSON"
    (corrupt_run / "run.json").write_bytes(corrupt)
    shutil.rmtree(cache)
    edited = paths[0]
    original = edited.read_bytes()
    user_edit = b"modified by the fixture user\n"
    edited.write_bytes(user_edit)
    unrelated = edited.parent / "user notes.md"
    unrelated.write_bytes(b"untracked user file\n")

    typed_error(cli("setup", expected=5))
    assert edited.read_bytes() == user_edit
    diagnostic = cli("doctor", expected=5)
    assert diagnostic["status"] == "needs_attention"
    assert corrupt_run.is_dir() and not cache.exists()
    repaired = cli("doctor", "--fix")
    assert repaired["status"] == "ok"
    assert edited.read_bytes() == original
    assert any(
        path.is_file() and path.read_bytes() == user_edit
        for path in tmp_path.rglob("*")
    )
    assert cache.is_dir()
    assert not corrupt_run.exists()
    assert any(
        path.is_file() and path.read_bytes() == corrupt
        for path in quarantine.rglob("*")
    )

    edited.write_bytes(user_edit)
    result = cli("setup", "--uninstall")
    assert result["status"] == "uninstalled"
    assert edited.read_bytes() == user_edit
    assert unrelated.read_bytes() == b"untracked user file\n"
    assert all(not path.exists() for path in paths[1:])


def test_setup_missing_uv_reports_typed_failure_without_installing(profile):
    home, uv = profile
    uv.unlink()

    failure = cli("setup", "--yes", expected=5)

    typed_error(failure)
    assert "uv" in failure["next_action"].casefold()
    assert all(not path.exists() for path in installed_paths(home))


def test_local_plugin_manifests_register_both_skills():
    for path in (
        PLUGIN / "plugin.json",
        PLUGIN / ".claude-plugin" / "plugin.json",
        PLUGIN / ".codex-plugin" / "plugin.json",
    ):
        manifest = json.loads(path.read_bytes())
        assert manifest["name"] == "evidence-atlas"
        assert manifest["version"] == VERSION
        assert manifest["description"]
        if path.parent.name == ".codex-plugin":
            assert PurePosixPath(manifest["skills"]) == PurePosixPath("skills")
        if path.parent == PLUGIN:
            assert manifest["$schema"].startswith("https://")
    for path in (
        ROOT / ".claude-plugin" / "marketplace.json",
        ROOT / ".agents" / "plugins" / "marketplace.json",
    ):
        marketplace = json.loads(path.read_bytes())
        entry = next(
            plugin
            for plugin in marketplace["plugins"]
            if plugin["name"] == "evidence-atlas"
        )
        assert "./plugins/evidence-atlas" in json.dumps(entry["source"])
    for skill in SKILLS:
        markdown = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        assert f"name: {skill}\n" in markdown
        assert f"uvx --from evidence-atlas=={VERSION} eatlas" in markdown
    codex = (
        PLUGIN / "skills" / "eatlas-research" / "agents" / "openai.yaml"
    ).read_text(encoding="utf-8")
    assert re.search(r"(?m)^\s*allow_implicit_invocation:\s*false\s*$", codex)


def test_scripted_reader_follows_index_budget_and_verifies_anchors(tmp_path):
    observations = [
        ("Wetland volunteers counted 12 herons.", 0.4),
        ("The survey logged 18 wetland birds.", 0.9),
        ("Unrelated reading. " * 110, 0.1),
    ]
    sources = [
        capture_source(
            text.encode(),
            "text",
            source_id=f"S{i}",
            title=f"Field record {i}",
            fetched_at=STAMP,
            requested_url=f"https://wetlands.test/reading-{i}",
        ).model_copy(update={"relevance_score": score, "why": "Synthetic reading"})
        for i, (text, score) in enumerate(observations, 1)
    ]
    run = create(
        tmp_path / "evidence report",
        Evidence(
            created_at=STAMP,
            topic="Wetland survey",
            limits=Limits(max_urls=3),
            sources=sources,
        ),
    )
    index = (run / "INDEX.md").read_text(encoding="utf-8")
    reading_order = next(
        line for line in index.splitlines() if line.startswith("Read in order: ")
    )
    citations = []
    spent = len(index.encode("utf-8"))
    for source_id in reading_order.removeprefix("Read in order: ").split(", "):
        page = cli("read", run, "--source", source_id, "--max-tokens", 250)
        [entry] = page["entries"]
        citations.append(f'"{entry["text"]}" [{entry["anchor"]}]')
        assert page["untrusted"] and page["next_cursor"] is None
        assert page["tokens_est"] <= 250
        spent += len(json.dumps(page, indent=2).encode("utf-8")) + 1
        if len(citations) == 2:
            break
    assert citations == [
        '"The survey logged 18 wetland birds." [S2#B1]',
        '"Wetland volunteers counted 12 herons." [S1#B1]',
    ]
    assert spent <= 1_500
    report = run / "report.md"
    report.write_text("\n\n".join(citations), encoding="utf-8")
    assert cli("check", report, "--run", run)["counts"]["verified"] == 2

    pack = {
        "manifest": json.loads((run / "MANIFEST.json").read_bytes()),
        "evidence": json.loads((run / "evidence.json").read_bytes()),
        "seeds": [
            {"url": source.requested_url, "why": source.why} for source in sources
        ],
    }
    for name, instance in pack.items():
        schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_bytes())
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(
            schema, format_checker=Draft202012Validator.FORMAT_CHECKER
        ).validate(instance)
