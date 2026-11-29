"""Setup rolls back on failure; uninstall verifies, stages, then commits (audit SH-01, M19, M20)."""

from __future__ import annotations

import errno
import os
import stat
from contextlib import contextmanager
from pathlib import Path

import pytest
from test_m3_acceptance import cli, installed_paths, profile, typed_error  # noqa: F401

from evidence_atlas import setup as eatlas_setup
from evidence_atlas import uninstall as uninstall_module
from evidence_atlas.errors import Problem

SKILL_ROOTS = (Path(".claude/skills"), Path(".agents/skills"))
LINKED = "symbolic or hard link; not followed"
NOT_EMPTY = "folder still holds files"


def tree(root: Path) -> dict[str, tuple]:
    """Every entry under root by type and content. Folder mtimes are ignored."""
    state = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            entry = ("link", os.readlink(path))
        elif stat.S_ISDIR(info.st_mode):
            entry = ("dir", None)
        else:
            entry = ("file", path.read_bytes())
        state[path.relative_to(root).as_posix()] = entry
    return state


def managed() -> dict[str, Path]:
    return {key: Path(value) for key, value in cli("doctor")["paths"].items()}


def is_skill(home: Path, path: Path) -> bool:
    return any(Path(path).is_relative_to(home / root) for root in SKILL_ROOTS)


def fail_on_nth_skill_write(monkeypatch, home: Path, nth: int) -> list[Path]:
    """Make setup's nth skill-file write fail as if the disk filled up."""
    real = eatlas_setup.atomic_write
    seen: list[Path] = []

    def flaky(path, data):
        if is_skill(home, path):
            seen.append(Path(path))
            if len(seen) == nth:
                raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return real(path, data)

    monkeypatch.setattr(eatlas_setup, "atomic_write", flaky)
    return seen


def paths_of(entries) -> set[Path]:
    return {Path(entry["path"]).resolve() for entry in entries}


def reasons(result) -> dict[Path, str]:
    return {Path(entry["path"]).resolve(): entry["reason"] for entry in result["keep"]}


def skill_entries(plan) -> list[Path]:
    return [path for path, kind in plan.files if kind == "skill"]


# --- SH-01: setup writes skills first, commits the manifest last, rolls back on failure


def test_sh01_fresh_setup_failing_on_the_second_skill_leaves_the_profile_untouched(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    home, _ = profile
    before = tree(tmp_path)
    seen = fail_on_nth_skill_write(monkeypatch, home, 2)
    failure = cli("setup", "--yes", expected=5)
    typed_error(failure, "DISK_FULL")
    assert len(seen) == 2
    assert tree(tmp_path) == before


def test_sh01_failed_update_restores_edited_files_and_keeps_the_manifest(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    for path in installed_paths(home):
        path.write_bytes(b"my local edits\n")
    manifest = owned["manifest"].read_bytes()
    before = tree(tmp_path)
    fail_on_nth_skill_write(monkeypatch, home, 2)
    failure = cli("setup", "--yes", expected=5)
    typed_error(failure, "DISK_FULL")
    assert owned["manifest"].read_bytes() == manifest
    for path in installed_paths(home):
        assert path.read_bytes() == b"my local edits\n"
    assert not (owned["data"] / "backups").exists()
    assert tree(tmp_path) == before


def test_sh01_a_failed_manifest_commit_rolls_back_every_skill_file(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    _home, _ = profile
    before = tree(tmp_path)
    real = eatlas_setup.atomic_write

    def no_manifest(path, data):
        if Path(path).name == "install-manifest.json":
            raise OSError(errno.EIO, "Input/output error", str(path))
        return real(path, data)

    monkeypatch.setattr(eatlas_setup, "atomic_write", no_manifest)
    cli("setup", "--yes", expected=5)
    assert tree(tmp_path) == before


def test_sh01_rollback_never_overwrites_a_file_changed_by_someone_else(
    profile,  # noqa: F811
    monkeypatch,
):
    home, _ = profile
    first = installed_paths(home)[0]
    real = eatlas_setup.atomic_write
    count = {"skills": 0}

    def interfere(path, data):
        result = real(path, data)
        if is_skill(home, path):
            count["skills"] += 1
            if count["skills"] == 1:
                Path(path).write_bytes(b"someone else wrote this\n")
            elif count["skills"] == 2:
                raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return result

    monkeypatch.setattr(eatlas_setup, "atomic_write", interfere)
    cli("setup", "--yes", expected=5)
    changed = [p for p in first.parent.parent.rglob("*") if p.is_file()]
    assert [p.read_bytes() for p in changed] == [b"someone else wrote this\n"]


# --- M20: dry run tells the truth about plain setup, and setup --uninstall lists everything


def test_m20_dry_run_without_yes_reports_a_conflict_like_setup(profile, tmp_path):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    installed_paths(home)[0].write_bytes(b"my local edits\n")
    real = cli("setup", expected=5)
    typed_error(real, "SKILL_CONFLICT")
    before = tree(tmp_path)
    preview = cli("setup", "--dry-run", expected=5)
    assert preview["code"] == real["code"] == "SKILL_CONFLICT"
    assert tree(tmp_path) == before


def test_m20_dry_run_does_not_promise_an_adopt_that_setup_would_not_do(profile):  # noqa: F811
    home, _ = profile
    bundle = eatlas_setup.bundle_files()
    for root in SKILL_ROOTS:
        for relative, data in bundle.items():
            path = home / root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    preview = cli("setup", "--dry-run")
    actions = {change["action"] for change in preview["changes"]}
    assert "adopt" not in actions
    applied = cli("setup")
    skill_actions = {
        (change["path"], change["action"])
        for change in applied["changes"]
        if is_skill(home, Path(change["path"]))
    }
    assert skill_actions == {
        (change["path"], change["action"])
        for change in preview["changes"]
        if is_skill(home, Path(change["path"]))
    }


def test_m20_dry_run_with_yes_previews_the_backup_path(profile, tmp_path):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    installed_paths(home)[0].write_bytes(b"my local edits\n")
    before = tree(tmp_path)
    result = eatlas_setup.setup_profile(dry_run=True, yes=True, uninstall=False)
    assert result["status"] == "dry_run"
    assert "backup" in {change["action"] for change in result["changes"]}
    assert tree(tmp_path) == before


def test_m20_cli_dry_run_with_yes_previews_the_backup_path(profile, tmp_path):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    installed_paths(home)[0].write_bytes(b"my local edits\n")
    before = tree(tmp_path)
    result = cli("setup", "--dry-run", "--yes")
    assert result["status"] == "dry_run"
    assert "backup" in {change["action"] for change in result["changes"]}
    assert tree(tmp_path) == before


def test_setup_uninstall_still_cannot_combine_with_other_options(profile):  # noqa: F811
    cli("setup", "--uninstall", "--dry-run", expected=2)
    cli("setup", "--uninstall", "--yes", expected=2)


def test_m20_setup_uninstall_reports_removed_state_files_and_folders(profile):  # noqa: F811
    _home, _ = profile
    cli("setup", "--yes")
    owned = managed()
    result = cli("setup", "--uninstall")
    removed = {
        Path(change["path"]).resolve()
        for change in result["changes"]
        if change["action"] == "remove"
    }
    assert paths_of(result["remove"]) == removed
    for key in ("manifest", "config_file", "runs", "quarantine"):
        assert owned[key].resolve() in removed, key


# --- Two-phase uninstall: verify everything, stage, commit, then clean up


def test_staged_a_skill_edited_after_planning_means_nothing_is_removed(
    profile,  # noqa: F811
    tmp_path,
):
    _home, _ = profile
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    skill_entries(plan)[-1].write_bytes(b"edited after the preview\n")
    before = tree(tmp_path)
    with pytest.raises(Problem) as caught:
        uninstall_module.apply_uninstall(current, plan)
    assert caught.value.code == "SKILL_CONFLICT"
    assert tree(tmp_path) == before


def test_staged_a_hardlink_made_after_planning_means_nothing_is_removed(
    profile,  # noqa: F811
    tmp_path,
):
    _home, _ = profile
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    os.link(skill_entries(plan)[-1], tmp_path / "second-name.md")
    before = tree(tmp_path)
    with pytest.raises(ValueError):
        uninstall_module.apply_uninstall(current, plan)
    assert tree(tmp_path) == before


def test_staged_a_symlink_swapped_in_for_a_skill_means_nothing_is_removed(
    profile,  # noqa: F811
    tmp_path,
):
    if os.name == "nt":
        pytest.skip("symlinks need privileges on Windows")
    _home, _ = profile
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    sentinel = tmp_path / "sentinel.md"
    sentinel.write_bytes(b"outside data\n")
    last = skill_entries(plan)[-1]
    last.unlink()
    last.symlink_to(sentinel)
    before = tree(tmp_path)
    with pytest.raises(ValueError):
        uninstall_module.apply_uninstall(current, plan)
    assert tree(tmp_path) == before


@pytest.mark.parametrize("code", [errno.EIO, errno.EXDEV])
def test_staged_a_failure_on_the_second_removal_restores_every_file(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
    code,
):
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    planned = {path for path, _ in plan.files}
    before = tree(tmp_path)
    calls = {"n": 0}
    real_rename, real_unlink = os.rename, Path.unlink

    def count(path):
        if Path(path) in planned:
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError(code, os.strerror(code), str(path))

    def rename(src, dst):
        count(src)
        return real_rename(src, dst)

    def unlink(self, missing_ok=False):
        count(self)
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(os, "rename", rename)
    monkeypatch.setattr(Path, "unlink", unlink)
    with pytest.raises(OSError):
        uninstall_module.apply_uninstall(current, plan)
    assert calls["n"] == 2
    assert tree(tmp_path) == before


def test_staged_files_move_to_a_private_same_volume_folder_that_is_then_removed(
    profile,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    home, _ = profile
    cli("setup", "--yes")
    moves: list[tuple[Path, Path, int]] = []
    real_rename = os.rename

    def rename(src, dst):
        staging = Path(dst).parent
        mode = stat.S_IMODE(staging.stat().st_mode)
        same = Path(src).lstat().st_dev == staging.stat().st_dev
        moves.append((Path(src), staging, mode if same else -1))
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", rename)
    cli("uninstall", "--yes")
    assert moves
    for source, staging, mode in moves:
        assert staging.name.startswith(".eatlas-uninstall-")
        assert mode != -1, f"{source} staged on another volume"
        if os.name != "nt":
            assert mode == 0o700
    assert not [p for p in tmp_path.rglob(".eatlas-uninstall-*")]
    for path in installed_paths(home):
        assert not path.exists()


def test_staged_uninstall_takes_the_lock_even_when_the_lock_file_is_missing(
    profile,  # noqa: F811
    monkeypatch,
):
    cli("setup", "--yes")
    owned = managed()
    (owned["data"] / "install.lock").unlink()
    entered = []
    real = uninstall_module.install_lock

    @contextmanager
    def spy(current):
        with real(current):
            entered.append(current)
            yield

    monkeypatch.setattr(uninstall_module, "install_lock", spy)
    current, plan = uninstall_module.plan_uninstall(purge=False)
    uninstall_module.apply_uninstall(current, plan)
    assert entered
    assert not owned["data"].exists()


def test_staged_uninstall_waits_for_nobody_and_changes_nothing_when_busy(
    profile,  # noqa: F811
    tmp_path,
):
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    before = tree(tmp_path)
    with eatlas_setup.install_lock(current), pytest.raises(Problem) as caught:
        uninstall_module.apply_uninstall(current, plan)
    assert caught.value.code == "INSTALL_BUSY"
    assert tree(tmp_path) == before


# --- M19: folders are rechecked before rmdir, and reported once


def pretend_linked(monkeypatch, folder: Path) -> None:
    real = uninstall_module._linked
    monkeypatch.setattr(
        uninstall_module, "_linked", lambda path: Path(path) == folder or real(path)
    )


def test_m19_a_folder_that_became_a_junction_after_planning_is_not_removed(
    profile,  # noqa: F811
    monkeypatch,
):
    cli("setup", "--yes")
    runs = managed()["runs"]
    current, plan = uninstall_module.plan_uninstall(purge=False)
    assert runs in plan.directories
    pretend_linked(monkeypatch, runs)
    uninstall_module.apply_uninstall(current, plan)
    assert runs.is_dir()
    assert runs not in plan.directories
    assert (runs, LINKED) in plan.keep


def test_m19_a_symlink_swapped_in_for_a_folder_is_not_followed_or_reported_removed(
    profile,  # noqa: F811
    tmp_path,
):
    if os.name == "nt":
        pytest.skip("symlinks need privileges on Windows")
    cli("setup", "--yes")
    runs = managed()["runs"]
    current, plan = uninstall_module.plan_uninstall(purge=False)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_bytes(b"outside data\n")
    runs.rmdir()
    runs.symlink_to(outside, target_is_directory=True)
    uninstall_module.apply_uninstall(current, plan)
    assert (outside / "keep.txt").read_bytes() == b"outside data\n"
    assert runs.is_symlink()
    removed = set(plan.directories)
    kept = {path for path, _ in plan.keep}
    assert runs not in removed and runs in kept
    assert not removed & kept


@pytest.mark.skipif(os.name != "nt", reason="junctions exist only on Windows")
def test_m19_a_real_junction_swapped_in_for_a_folder_is_left_alone(profile, tmp_path):  # noqa: F811
    import _winapi

    cli("setup", "--yes")
    runs = managed()["runs"]
    current, plan = uninstall_module.plan_uninstall(purge=False)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_bytes(b"outside data\n")
    runs.rmdir()
    _winapi.CreateJunction(str(outside), str(runs))
    uninstall_module.apply_uninstall(current, plan)
    assert (outside / "keep.txt").read_bytes() == b"outside data\n"
    assert os.path.lexists(runs)
    assert runs not in plan.directories


def test_m19_a_folder_that_gained_a_file_is_kept_and_not_also_reported_removed(
    profile,  # noqa: F811
):
    cli("setup", "--yes")
    owned = managed()
    current, plan = uninstall_module.plan_uninstall(purge=False)
    late = owned["quarantine"] / "arrived-late.txt"
    late.write_bytes(b"user data\n")
    uninstall_module.apply_uninstall(current, plan)
    assert late.read_bytes() == b"user data\n"
    removed = set(plan.directories)
    kept = {path for path, _ in plan.keep}
    assert owned["quarantine"] in kept
    assert owned["data"] in kept
    assert not removed & kept
    for directory in removed:
        assert not directory.exists()


def test_m19_the_cli_result_reports_each_folder_once(profile, monkeypatch):  # noqa: F811
    cli("setup", "--yes")
    owned = managed()
    late = owned["quarantine"] / "arrived-late.txt"
    real = uninstall_module.install_lock

    @contextmanager
    def drop_a_file(current):
        with real(current):
            yield
        late.write_bytes(b"user data\n")

    monkeypatch.setattr(uninstall_module, "install_lock", drop_a_file)
    result = cli("uninstall", "--yes")
    assert late.read_bytes() == b"user data\n"
    assert not paths_of(result["remove"]) & set(reasons(result))
    assert reasons(result)[owned["quarantine"].resolve()] == NOT_EMPTY


def test_staged_a_refused_uninstall_without_a_lock_file_leaves_no_lock_behind(
    profile,  # noqa: F811
    tmp_path,
):
    cli("setup", "--yes")
    (managed()["data"] / "install.lock").unlink()
    current, plan = uninstall_module.plan_uninstall(purge=False)
    skill_entries(plan)[-1].write_bytes(b"edited after the preview\n")
    before = tree(tmp_path)
    with pytest.raises(Problem):
        uninstall_module.apply_uninstall(current, plan)
    assert tree(tmp_path) == before


def test_staged_restore_never_overwrites_a_file_that_took_the_original_place(
    profile,  # noqa: F811
    monkeypatch,
):
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    targets = [path for path, _ in plan.files if path.name != "install.lock"]
    first = targets[0]
    original = first.read_bytes()
    real_rename = os.rename
    calls = {"n": 0}

    def rename(src, dst):
        if Path(src) in targets:
            calls["n"] += 1
            if calls["n"] == 2:
                first.write_bytes(b"new user file\n")
                raise OSError(errno.EIO, "Input/output error", str(src))
        return real_rename(src, dst)

    monkeypatch.setattr(os, "rename", rename)
    with pytest.raises(Problem) as caught:
        uninstall_module.apply_uninstall(current, plan)
    assert caught.value.code == "UNINSTALL_INCOMPLETE"
    assert first.read_bytes() == b"new user file\n"
    [staging] = current.home.rglob(".eatlas-uninstall-*")
    staged = [p for p in staging.iterdir() if p.name != "index.json"]
    assert [p.read_bytes() for p in staged] == [original]
    for path in targets[1:]:
        assert path.is_file()


def test_staged_a_file_added_to_a_skill_folder_after_planning_is_kept(profile):  # noqa: F811
    home, _ = profile
    cli("setup", "--yes")
    current, plan = uninstall_module.plan_uninstall(purge=False)
    stranger = installed_paths(home)[0].parent / "my notes.md"
    stranger.write_bytes(b"mine\n")
    uninstall_module.apply_uninstall(current, plan)
    assert stranger.read_bytes() == b"mine\n"
    assert stranger.parent not in plan.directories
    assert (stranger.parent, NOT_EMPTY) in plan.keep
    for path in installed_paths(home)[1:]:
        assert not path.exists()
