"""`eatlas uninstall`: preview first, remove only what setup owns, keep and explain everything else."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_m3_acceptance import cli, installed_paths, profile, typed_error  # noqa: F401

from evidence_atlas import cli as cli_module
from evidence_atlas.cli import main

LAST_STEP = "uv tool uninstall evidence-atlas"
PLUGIN_STEP = "/plugin uninstall evidence-atlas@evidence-atlas"


def snapshot(root: Path) -> dict[str, tuple]:
    """Every path under root with its type, bytes and mtime."""
    state = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        data = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        state[path.relative_to(root).as_posix()] = (
            info.st_mode,
            info.st_mtime_ns,
            data,
        )
    return state


def managed(home: Path) -> dict[str, Path]:
    return {key: Path(value) for key, value in cli("doctor")["paths"].items()}


def paths_of(entries) -> set[Path]:
    return {Path(entry["path"]).resolve() for entry in entries}


def reasons(result) -> dict[Path, str]:
    return {Path(entry["path"]).resolve(): entry["reason"] for entry in result["keep"]}


def capture_run(text: str = "Wetland counts were recorded at dawn.\n") -> Path:
    return Path(cli("capture", "-", stdin=text)["run"])


def test_preview_changes_nothing_and_lists_the_plan(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    before = snapshot(home.parent)
    result = cli("uninstall")
    assert snapshot(home.parent) == before
    assert result["status"] == "preview"
    assert result["purge"] is False
    removed = paths_of(result["remove"])
    for path in installed_paths(home):
        assert path.resolve() in removed
    assert {owned["manifest"].resolve(), owned["config_file"].resolve()} <= removed
    assert LAST_STEP in result["next_steps"]
    assert any(PLUGIN_STEP in step for step in result["next_steps"])


def test_yes_removes_owned_files_and_empty_folders(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    result = cli("uninstall", "--yes")
    assert result["status"] == "uninstalled"
    for path in installed_paths(home):
        assert not path.exists()
    for skill in ("evidence-atlas", "eatlas-research"):
        assert not (home / ".agents" / "skills" / skill).exists()
        assert not (home / ".claude" / "skills" / skill).exists()
    for key in ("manifest", "config_file", "runs", "quarantine"):
        assert not owned[key].exists(), key
    for key in ("data", "config", "cache"):
        assert not owned[key].exists(), key
    assert result["keep"] == []
    assert (home / ".claude").is_dir() and (home / ".codex").is_dir()


def test_a_modified_skill_file_is_kept_and_reported(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    edited = installed_paths(home)[0]
    edited.write_bytes(b"my own notes\n")
    result = cli("uninstall", "--yes")
    assert edited.read_bytes() == b"my own notes\n"
    assert reasons(result)[edited.resolve()] == "modified since setup"
    assert edited.parent.is_dir()
    for path in installed_paths(home)[1:]:
        assert not path.exists()


def test_unrelated_files_are_kept_with_their_folders(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    strangers = [
        installed_paths(home)[0].parent / "user notes.md",
        owned["data"] / "my-file.txt",
        owned["config"] / "other.toml",
        owned["cache"] / "keep-me.bin",
    ]
    for path in strangers:
        path.write_bytes(b"not ours\n")
    result = cli("uninstall", "--yes")
    found = reasons(result)
    for path in strangers:
        assert path.read_bytes() == b"not ours\n"
        assert found[path.resolve()] == "not created by Evidence Atlas"
        assert path.parent.is_dir()
    assert not owned["manifest"].exists()


def test_runs_backups_and_quarantine_are_kept_without_purge(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    run = capture_run()
    edited = installed_paths(home)[0]
    edited.write_bytes(b"edited before repair\n")
    assert cli("doctor", "--fix")["status"] == "ok"
    backups = [p for p in (owned["data"] / "backups").rglob("*.bak")]
    assert backups
    broken = owned["runs"] / "broken run"
    broken.mkdir()
    (broken / "run.json").write_bytes(b"not json")
    cli("doctor", "--fix")
    quarantined = [p for p in owned["quarantine"].iterdir()]
    assert quarantined
    result = cli("uninstall", "--yes")
    found = reasons(result)
    assert found[run.resolve()] == "saved evidence; use --purge"
    for path in backups:
        assert path.is_file()
        assert found[path.resolve()] == "backup of your edited file; use --purge"
    for path in quarantined:
        assert path.exists()
        assert found[path.resolve()] == "quarantined data; use --purge"
    assert (run / "evidence.json").is_file()


def test_purge_without_yes_is_refused_and_lists_what_it_would_delete(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    run = capture_run()
    before = snapshot(home.parent)
    refused = cli("uninstall", "--purge", expected=2)
    typed_error(refused, "PURGE_NEEDS_YES")
    assert snapshot(home.parent) == before
    would = {Path(entry["path"]).resolve() for entry in refused["would_remove"]}
    assert run.resolve() in would
    assert (run / "evidence.json").resolve() in would


def test_purge_with_yes_removes_valid_runs_backups_and_quarantine_only(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    run = capture_run()
    installed_paths(home)[0].write_bytes(b"edited\n")
    cli("doctor", "--fix")
    stray = owned["runs"] / "not-a-run"
    stray.mkdir()
    (stray / "notes.txt").write_bytes(b"user data\n")
    result = cli("uninstall", "--purge", "--yes")
    assert not run.exists()
    assert not (owned["data"] / "backups").exists()
    assert (stray / "notes.txt").read_bytes() == b"user data\n"
    assert reasons(result)[stray.resolve()] == "not a valid evidence pack"
    assert run.resolve() in paths_of(result["remove"])


def test_symlinked_skill_file_is_refused_and_nothing_is_deleted(profile, tmp_path):  # noqa: F811
    if os.name == "nt":
        pytest.skip("symlinks need privileges on Windows")
    home, _ = profile
    cli("setup", "--yes")
    sentinel = tmp_path / "sentinel.md"
    sentinel.write_bytes(b"outside data\n")
    target = installed_paths(home)[0]
    target.unlink()
    target.symlink_to(sentinel)
    before = snapshot(home.parent)
    failure = cli("uninstall", "--yes", expected=5)
    typed_error(failure, "UNSAFE_PATH")
    assert sentinel.read_bytes() == b"outside data\n"
    assert snapshot(home.parent) == before


def test_hardlinked_skill_file_is_refused(profile, tmp_path):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    target = installed_paths(home)[0]
    os.link(target, tmp_path / "second-name.md")
    failure = cli("uninstall", "--yes", expected=5)
    typed_error(failure, "UNSAFE_PATH")
    assert target.is_file() and (tmp_path / "second-name.md").is_file()


def test_a_second_run_is_idempotent(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    cli("uninstall", "--yes")
    before = snapshot(home.parent)
    again = cli("uninstall", "--yes")
    assert again["status"] == "uninstalled"
    assert again["remove"] == [] and again["keep"] == []
    assert snapshot(home.parent) == before
    assert cli("uninstall")["remove"] == []


def test_setup_uninstall_is_an_alias_with_its_old_fields(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    result = cli("setup", "--uninstall")
    assert result["status"] == "uninstalled"
    assert {"agents", "changes", "demo", "next_action"} <= set(result)
    assert result["demo"] is None
    assert {change["action"] for change in result["changes"]} <= {"remove", "preserve"}
    for path in installed_paths(home):
        assert not path.exists()
    assert not owned["manifest"].exists()


def test_human_output_lists_each_path_and_the_last_steps(profile, monkeypatch):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    installed_paths(home)[0].write_bytes(b"edited\n")
    monkeypatch.setattr(cli_module, "_as_json", lambda machine: machine)
    output = CliRunner().invoke(main, ["uninstall", "--yes"]).output
    assert f"Last step: {LAST_STEP}" in output
    assert PLUGIN_STEP in output
    assert str(installed_paths(home)[0]) in output and "modified since setup" in output
    assert str(installed_paths(home)[1]) in output
    preview = CliRunner().invoke(main, ["uninstall"]).output
    assert "Nothing was changed" in preview


def test_purge_yes_prints_the_list_before_deleting(profile, monkeypatch):  # noqa: F811
    cli("setup", "--yes")
    run = capture_run()
    monkeypatch.setattr(cli_module, "_as_json", lambda machine: machine)
    output = CliRunner().invoke(main, ["uninstall", "--purge", "--yes"]).output
    head = output.partition("Removed:")[0]
    assert "Will delete:" in head and str(run) in head
    assert not run.exists()


def test_json_output_uses_native_path_separators(profile):  # noqa: F811
    cli("setup", "--yes")
    result = cli("uninstall")
    for entry in result["remove"]:
        assert entry["path"] == str(Path(entry["path"]))
        assert "kind" in entry
    json.dumps(result)
