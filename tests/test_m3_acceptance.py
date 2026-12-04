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
PLUGIN = ROOT
SKILLS = ("evidence-atlas", "eatlas-research")
STAMP = "2026-11-01T13:00:00Z"
VERSION = version("evidence-atlas")


def cli(*args, expected=0, stdin=None):
    result = CliRunner().invoke(main, [*map(str, args), "--json"], input=stdin)
    assert result.exit_code == expected, (result.output, result.exception)
    return json.loads(result.stdout or result.stderr)


def typed_error(payload, code):
    assert payload["code"] == code
    assert payload["message"] and payload["next_action"]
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
        path = home / name.lower()
        path.mkdir()
        monkeypatch.setenv(name, str(path))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    if os.name == "nt":
        monkeypatch.setenv("WIN_PD_OVERRIDE_APPDATA", str(home / "appdata"))
        monkeypatch.setenv("WIN_PD_OVERRIDE_LOCAL_APPDATA", str(home / "localappdata"))
    for name in (".claude", ".codex"):
        (home / name).mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(home / "tmpdir"))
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
    assert {agent["id"] for agent in preview["agents"] if agent["detected"]} == {
        "claude",
        "codex",
    }
    assert set(paths) <= {Path(change["path"]) for change in preview["changes"]}
    assert set(tmp_path.rglob("*")) == before

    installed = cli("setup", "--yes")
    assert installed["status"] == "ok"
    assert installed["demo"] == {"capture": "ok", "check": "verified"}
    canonical = PLUGIN / "skills"
    expected = {
        path.relative_to(canonical): path.read_bytes()
        for path in canonical.rglob("*")
        if path.is_file()
    }
    before_install = {}
    for agent in (".claude", ".agents"):
        root = home / agent / "skills"
        copied = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
        assert {
            path.relative_to(root): data for path, data in copied.items()
        } == expected
        before_install.update(
            {path: (data, path.stat().st_mtime_ns) for path, data in copied.items()}
        )

    repeated = cli("setup", "--yes")
    assert repeated["status"] == "ok"
    assert {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in before_install
    } == before_install
    assert cli("doctor")["status"] == "ok"


def test_setup_reads_hardlinked_bundle_but_rejects_hardlinked_destination(
    profile, monkeypatch, tmp_path
):
    from evidence_atlas import setup

    home, _ = profile
    module = tmp_path / "wheel" / "evidence_atlas"
    bundle = module / "_bundled_skill"
    shutil.copytree(PLUGIN / "skills", bundle)
    shutil.copyfile(Path(setup.__file__).with_name("_demo.txt"), module / "_demo.txt")
    monkeypatch.setattr(setup, "__file__", str(module / "setup.py"))
    source = bundle / SKILLS[0] / "SKILL.md"
    cached = tmp_path / "cached SKILL.md"
    os.link(source, cached)

    assert source.stat().st_nlink == 2
    assert cli("setup", "--yes")["status"] == "ok"
    installed = installed_paths(home)[0]
    assert installed.read_bytes() == cached.read_bytes() == source.read_bytes()
    assert installed.stat().st_nlink == 1

    unrelated = tmp_path / "unrelated user file"
    original = b"User data outside the install targets.\n"
    unrelated.write_bytes(original)
    installed.unlink()
    os.link(unrelated, installed)

    typed_error(cli("setup", "--yes", expected=5), "UNSAFE_PATH")
    assert unrelated.read_bytes() == installed.read_bytes() == original


def test_doctor_repairs_owned_state_and_uninstall_preserves_user_files(
    profile, tmp_path
):
    home, _ = profile
    paths = installed_paths(home)
    preexisting = paths[-1]
    canonical = (PLUGIN / "skills" / preexisting.parent.name / "SKILL.md").read_bytes()
    preexisting.parent.mkdir(parents=True)
    preexisting.write_bytes(canonical)
    cli("setup", "--yes")
    managed = cli("doctor")["paths"]
    assert all(
        Path(managed[key]).resolve().is_relative_to(tmp_path.resolve())
        for key in ("cache", "quarantine", "runs", "manifest")
    )
    cache = Path(managed["cache"])
    quarantine = Path(managed["quarantine"])
    runs = Path(managed["runs"])
    corrupt_run = runs / "broken run"
    corrupt_run.mkdir(parents=True)
    corrupt = b"deliberately invalid run JSON"
    (corrupt_run / "run.json").write_bytes(corrupt)
    reading = "Dryland station measurements were documented.\n"
    truncated_run = Path(cli("capture", "-", stdin=reading)["run"])
    healthy_run = Path(cli("capture", "-", stdin=reading)["run"])
    assert truncated_run != healthy_run
    assert truncated_run.parent == healthy_run.parent == runs
    explicit = tmp_path / "explicit run"
    assert (
        Path(cli("capture", "-", "--out", explicit, stdin=reading)["run"]) == explicit
    )
    cut_source = b"[S1#B1] Deliberately truncated"
    (truncated_run / "sources" / "S1.md").write_bytes(cut_source)
    manifest = Path(managed["manifest"])
    ownership = json.loads(manifest.read_bytes())
    ownership["tool_version"] = "0.0.0"
    manifest.write_bytes(json.dumps(ownership).encode("utf-8"))
    shutil.rmtree(cache)
    edited = paths[0]
    original = edited.read_bytes()
    user_edit = b"modified by the fixture user\n"
    edited.write_bytes(user_edit)
    unrelated = edited.parent / "user notes.md"
    unrelated.write_bytes(b"untracked user file\n")

    typed_error(cli("setup", expected=5), "SKILL_CONFLICT")
    assert edited.read_bytes() == user_edit
    diagnostic = cli("doctor", expected=5)
    assert diagnostic["status"] == "needs_attention"
    identified = [
        check for check in diagnostic["checks"] if check["status"] == "problem"
    ]
    assert {
        "ENV_STATE_CORRUPT",
        "MANAGED_DIRECTORY_MISSING",
        "SKILL_DRIFT",
        "SKILL_VERSION_SKEW",
    } <= {check["code"] for check in identified}
    for check in identified:
        typed_error(check, check["code"])
    assert corrupt_run.is_dir() and truncated_run.is_dir() and not cache.exists()
    assert json.loads(manifest.read_bytes())["tool_version"] == "0.0.0"
    repaired = cli("doctor", "--fix")
    assert repaired["status"] == "ok"
    assert edited.read_bytes() == original
    assert any(
        path.is_file() and path.read_bytes() == user_edit
        for path in tmp_path.rglob("*")
    )
    assert cache.is_dir()
    assert not corrupt_run.exists()
    # A truncated rendered file is derived drift: rebuilt in place, never quarantined.
    from evidence_atlas.pack import load
    from evidence_atlas.render import source_markdown

    [source] = load(truncated_run)[1].sources
    healed = (truncated_run / "sources" / "S1.md").read_bytes()
    assert healed == source_markdown(source).encode("utf-8")
    assert (healthy_run / "sources" / "S1.md").is_file()
    assert (explicit / "sources" / "S1.md").is_file()
    assert {corrupt, cut_source} <= {
        path.read_bytes() for path in quarantine.rglob("*") if path.is_file()
    }
    assert json.loads(manifest.read_bytes())["tool_version"] == VERSION

    edited.write_bytes(user_edit)
    result = cli("setup", "--uninstall")
    assert result["status"] == "uninstalled"
    assert edited.read_bytes() == user_edit
    assert unrelated.read_bytes() == b"untracked user file\n"
    assert preexisting.read_bytes() == canonical
    assert all(not path.exists() for path in paths[1:-1])


def test_setup_missing_uv_reports_typed_failure_without_installing(profile):
    home, uv = profile
    uv.unlink()

    failure = cli("setup", "--yes", expected=5)

    typed_error(failure, "UV_MISSING")
    assert "uv" in failure["next_action"].casefold()
    assert all(not path.exists() for path in installed_paths(home))


def test_doctor_preserves_an_edit_that_changes_after_backup(profile, monkeypatch):
    from evidence_atlas import doctor

    home, _ = profile
    cli("setup", "--yes")
    edited = installed_paths(home)[0]
    before = b"The original local edit.\n"
    newer = b"A later edit during doctor repair.\n"
    edited.write_bytes(before)
    backup = doctor.backup
    saved = []

    def backup_with_user_edit(current_profile, path, data, *, write):
        destination = backup(current_profile, path, data, write=write)
        if path == edited and write:
            saved.append(destination)
            path.write_bytes(newer)
        return destination

    monkeypatch.setattr(doctor, "backup", backup_with_user_edit)

    failure = cli("doctor", "--fix", expected=5)

    typed_error(failure, "SKILL_CONFLICT")
    assert edited.read_bytes() == newer
    [old_copy] = saved
    assert old_copy.read_bytes() == before


def test_setup_recovers_tracking_without_claiming_files_for_uninstall(profile):
    home, _ = profile
    cli("setup", "--yes")
    target = installed_paths(home)[0]
    canonical = target.read_bytes()
    managed = cli("doctor")["paths"]
    manifest = Path(managed["manifest"])
    assert manifest.resolve().is_relative_to(home.resolve())
    damaged = b"synthetic corrupt install manifest"
    manifest.write_bytes(damaged)

    assert cli("doctor", "--fix")["status"] == "ok"
    # Rebuilt from the files that match the bundle, none confirmed as created.
    rebuilt = json.loads(manifest.read_bytes())["files"]
    assert rebuilt and not any(owned["created"] for owned in rebuilt.values())
    assert any(
        path.is_file() and path.read_bytes() == damaged
        for path in Path(managed["quarantine"]).rglob("*")
    )

    cli("setup", "--yes")
    assert target.read_bytes() == canonical
    ownership = json.loads(manifest.read_bytes())["files"]
    assert ownership[target.relative_to(home).as_posix()]["created"] is False

    target.unlink()
    assert cli("doctor", "--fix")["status"] == "ok"
    assert target.read_bytes() == canonical

    cli("setup", "--uninstall")
    assert target.read_bytes() == canonical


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
        # The repository root is the plugin.
        assert entry["source"] in ("./", {"source": "local", "path": "./"})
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
