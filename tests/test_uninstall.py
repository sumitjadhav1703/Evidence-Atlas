"""`eatlas uninstall`: preview first, remove only what setup owns, keep and explain everything else."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_m3_acceptance import cli, installed_paths, profile, typed_error  # noqa: F401

from evidence_atlas import cli as cli_module
from evidence_atlas import uninstall as uninstall_module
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


LINKED = "symbolic or hard link; not followed"


def kept_as_linked(result, name: str) -> bool:
    return any(
        Path(entry["path"]).name == name and entry["reason"] == LINKED
        for entry in result["keep"]
    )


def pretend_linked(monkeypatch, folder: Path) -> None:
    """Make one real folder look like a Windows junction: linked, yet not a symlink."""
    real = uninstall_module._linked
    monkeypatch.setattr(
        uninstall_module, "_linked", lambda path: Path(path) == folder or real(path)
    )


def test_a_linked_folder_in_the_cache_is_not_entered(profile, monkeypatch):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    junction = managed(home)["cache"] / "demo-abcd1234"
    junction.mkdir()
    outside = junction / "outside.txt"
    outside.write_bytes(b"not in the profile\n")
    pretend_linked(monkeypatch, junction)
    result = cli("uninstall", "--yes")
    assert outside.read_bytes() == b"not in the profile\n"
    assert kept_as_linked(result, "demo-abcd1234")
    assert outside.resolve() not in paths_of(result["remove"])


def test_a_linked_quarantine_entry_is_not_entered_by_purge(profile, monkeypatch):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    junction = managed(home)["quarantine"] / f"run-{'a' * 32}"
    junction.mkdir()
    outside = junction / "outside.txt"
    outside.write_bytes(b"not in the profile\n")
    pretend_linked(monkeypatch, junction)
    result = cli("uninstall", "--purge", "--yes")
    assert outside.read_bytes() == b"not in the profile\n"
    assert kept_as_linked(result, junction.name)


@pytest.mark.skipif(os.name != "nt", reason="junctions exist only on Windows")
def test_a_real_junction_in_the_cache_is_not_followed(profile, tmp_path):  # noqa: F811
    import _winapi

    home, _ = profile
    cli("setup", "--yes")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_bytes(b"outside data\n")
    _winapi.CreateJunction(str(outside), str(managed(home)["cache"] / "demo-abcd1234"))
    result = cli("uninstall", "--purge", "--yes")
    assert (outside / "keep.txt").read_bytes() == b"outside data\n"
    assert kept_as_linked(result, "demo-abcd1234")


def test_only_setup_named_demo_folders_are_removed_from_the_cache(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    cache = managed(home)["cache"]
    mine = cache / "demo-mine" / "notes.txt"
    ours = cache / "demo-ab_12xyz" / "run" / "leftover.json"
    for path in (mine, ours):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"{}\n")
    result = cli("uninstall", "--yes")
    assert mine.read_bytes() == b"{}\n"
    assert reasons(result)[mine.resolve()] == "not created by Evidence Atlas"
    assert not ours.exists()


def test_a_cache_inside_the_data_folder_is_reported_once(profile, monkeypatch):  # noqa: F811
    # Windows puts the cache at %LOCALAPPDATA%\evidence-atlas\Cache, inside the data folder.
    import dataclasses

    from evidence_atlas.setup import Profile

    original = Profile.current

    def nested(cls):
        current = original()
        return dataclasses.replace(current, cache=current.data / "Cache")

    monkeypatch.setattr(Profile, "current", classmethod(nested))
    home, _ = profile
    cli("setup", "--yes")
    entry = managed(home)["cache"] / f"{'b' * 64}.json"
    entry.write_bytes(b"{}\n")
    result = cli("uninstall", "--yes")
    assert not entry.exists()
    assert entry.resolve() in paths_of(result["remove"])
    assert entry.resolve() not in reasons(result)
    assert result["keep"] == []


def test_apply_refuses_a_folder_that_became_a_link_after_planning(profile, tmp_path):  # noqa: F811
    if os.name == "nt":
        pytest.skip("symlinks need privileges on Windows")
    cli("setup", "--yes")
    run = capture_run()
    current, plan = uninstall_module.plan_uninstall(purge=True)
    assert (run / "evidence.json") in {path for path, _ in plan.files}
    moved = tmp_path / "moved"
    run.rename(moved)
    run.symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError):
        uninstall_module.apply_uninstall(current, plan)
    assert (moved / "evidence.json").is_file()


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0,
    reason="mode 000 blocks nobody on Windows or as root",
)
def test_an_unreadable_run_folder_is_reported_and_kept(profile):  # noqa: F811
    # B7: one mode-000 folder under runs/ used to abort doctor and uninstall.
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    run = capture_run()
    locked = owned["runs"] / "root-owned"
    locked.mkdir()
    (locked / "run.json").write_bytes(b"{}")
    locked.chmod(0)
    hidden = locked / "unused"
    try:
        for args in (("doctor",), ("doctor", "--fix")):
            result = cli(*args, expected=5)  # needs_attention, with a full result
            assert result["status"] == "needs_attention", result
            flagged = [c for c in result["checks"] if c.get("path") == str(locked)]
            assert [c["code"] for c in flagged] == ["PATH_UNAVAILABLE"], flagged
            assert flagged[0]["status"] == "problem"
        preview = cli("uninstall")
        assert reasons(preview)[locked.resolve()] == "cannot be read; left in place"
        assert run.resolve() in paths_of(preview["keep"])
        # A valid run with an unlistable folder inside is kept whole, not half purged.
        partly = capture_run("Second pack.\n")
        hidden = partly / "hidden"
        hidden.mkdir()
        hidden.chmod(0)
        result = cli("uninstall", "--purge", "--yes")
        assert result["status"] == "uninstalled"
        found = reasons(result)
        assert found[locked.resolve()] == "cannot be read; left in place"
        assert found[partly.resolve()] == "cannot be read; left in place"
        assert not run.exists()
        assert locked.is_dir() and (partly / "evidence.json").is_file()
    finally:
        locked.chmod(0o700)
        if hidden.exists():
            hidden.chmod(0o700)
    assert (locked / "run.json").read_bytes() == b"{}"


@pytest.mark.skipif(
    os.name == "nt" or os.geteuid() == 0,
    reason="mode 000 blocks nobody on Windows or as root",
)
def test_an_unreadable_runs_folder_is_reported_and_kept(profile):  # noqa: F811
    # Review of B7: runs/ itself at mode 000 must not abort doctor or uninstall.
    home, _ = profile
    cli("setup", "--yes")
    owned = managed(home)
    run = capture_run()
    runs = owned["runs"]
    runs.chmod(0)
    try:
        result = cli("doctor", expected=5)
        assert result["status"] == "needs_attention", result
        flagged = [c for c in result["checks"] if c.get("path") == str(runs)]
        assert "PATH_UNAVAILABLE" in [c["code"] for c in flagged], flagged
        assert any(c["code"] == "UV" for c in result["checks"])
        preview = cli("uninstall")
        assert reasons(preview)[runs.resolve()] == "cannot be read; left in place"
        result = cli("uninstall", "--purge", "--yes")
        assert result["status"] == "uninstalled"
        assert reasons(result)[runs.resolve()] == "cannot be read; left in place"
        assert runs.is_dir()
    finally:
        runs.chmod(0o700)
    assert (run / "evidence.json").is_file()


@pytest.mark.skipif(
    os.name == "nt", reason="Windows file names cannot hold C0 controls"
)
def test_a2_3_human_output_escapes_terminal_controls_in_paths(monkeypatch, tmp_path):
    # Audit A2-3: a path holding ESC/OSC sequences must not drive the terminal.
    home = tmp_path / "h\x1b]0;OWNED\x07\x1b[2J\u202e"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name, folder in (
        ("XDG_DATA_HOME", ".local/share"),
        ("XDG_CONFIG_HOME", ".config"),
        ("XDG_CACHE_HOME", ".cache"),
        ("XDG_STATE_HOME", ".local/state"),
    ):
        monkeypatch.setenv(name, str(home / folder))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    (home / ".claude").mkdir()
    monkeypatch.setattr(cli_module, "_as_json", lambda machine: False)
    outputs = []
    for args in (
        ["doctor"],
        ["setup", "--dry-run"],
        ["setup", "--yes"],
        ["uninstall"],
        ["uninstall", "--purge"],
        ["uninstall", "--yes"],
    ):
        result = CliRunner().invoke(main, args)
        outputs.append(result.output)
        for control in ("\x1b", "\x07", "\u202e"):
            assert control not in result.output, (args, result.output)
    shown = "h\\x1b]0;OWNED\\x07\\x1b[2J\\u202e"
    assert all(shown in output for output in outputs[1:]), outputs


def test_a1_4_6_7_human_messages_for_preview_fresh_doctor_and_empty_uninstall(
    profile,  # noqa: F811
    monkeypatch,
):
    # Audit A1-4, A1-6, A1-7: say what a preview did, where a problem is, the
    # step that applies, and that an empty uninstall had nothing to do.
    monkeypatch.setattr(cli_module, "_as_json", lambda machine: machine)

    def human(*args):
        return CliRunner().invoke(main, list(args)).output.splitlines()

    preview = human("setup", "--dry-run")
    assert preview[0] == "Preview. Nothing was changed."
    assert (
        preview[-1] == "Preview. Nothing was changed. Run eatlas setup --yes to apply."
    )
    assert not any("doctor" in line for line in preview)
    fresh = human("doctor")
    missing = "problem Managed directory is missing or lacks private permissions."
    data = Path(cli("doctor", expected=5)["paths"]["data"])
    assert fresh[fresh.index(missing) + 1] == f"  {data}"
    assert "Run eatlas doctor --fix." not in fresh
    assert "No install manifest found. Run eatlas setup --yes." in fresh
    report = cli("doctor", expected=5)
    fixes = {c["next_action"] for c in report["checks"] if c["status"] == "problem"}
    assert "Run eatlas doctor --fix." in fixes  # JSON is unchanged
    cli("setup", "--yes")
    cli("uninstall", "--yes")
    empty = human("uninstall", "--yes")
    assert "Nothing to remove." in empty
    assert "Removed:" not in empty
