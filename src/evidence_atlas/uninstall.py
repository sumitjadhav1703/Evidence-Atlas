"""Remove what Evidence Atlas created, and only that.

The plan is computed first and has no side effects. Applying it deletes only
files that setup installed and that are still byte-identical, plus the
program's own settings, lock and cache. Saved runs, backups and quarantine hold
user data and are removed only with ``purge``. Anything unrecognised is kept and
reported. A folder is removed only when every file inside it was removed.
Applying is all or nothing for files: every file is checked first, then staged,
and any failure puts every staged file back.
"""

from __future__ import annotations

import errno
import json
import os
import re
import stat
from contextlib import suppress
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .errors import Problem
from .setup import (
    _AGENT_ROOTS,
    _SKILLS,
    Profile,
    _drop_new_lock,
    _missing_folders,
    _remove_folders,
    allowed_files,
    bundle_files,
    install_lock,
    read_file,
    read_manifest,
    save_manifest,
)
from .storage import atomic_write, directory_path, file_exists

LAST_STEP = "uv tool uninstall evidence-atlas"
PLUGIN_STEP = (
    "If you installed the Claude Code plugin, remove it in Claude Code with "
    "/plugin uninstall evidence-atlas@evidence-atlas"
)
NEXT_STEPS = [LAST_STEP, PLUGIN_STEP]

_CACHE_ENTRY = re.compile(r"[a-f0-9]{64}\.json")
# setup's self-check scratch folder: TemporaryDirectory(prefix="demo-") adds 8 characters.
_DEMO_ENTRY = re.compile(r"demo-[a-z0-9_]{8}")
_QUARANTINE_ENTRY = re.compile(r"(?:run|cache|install-manifest)-[a-f0-9]{32}")
_BACKUP = re.compile(r".+\.[a-f0-9]{16}\.bak")
_CONFIG_BACKUP = re.compile(r"config\.json(?:\.[a-f0-9]{64})?\.bak")

MODIFIED = "modified since setup"
PREEXISTING = "existed before setup"
FOREIGN = "not created by Evidence Atlas"
RUN_KEPT = "saved evidence; use --purge"
BACKUP_KEPT = "backup of your edited file; use --purge"
QUARANTINE_KEPT = "quarantined data; use --purge"
INVALID_RUN = "not a valid evidence pack"
UNREADABLE = "cannot be read; left in place"
LINKED = "symbolic or hard link; not followed"
NOT_EMPTY = "folder still holds files"
STAGING_KEPT = "uninstall staging folder; delete it by hand"
STAGING_FOUND = "left by an interrupted uninstall; index.json inside lists each file's original path"
STAGING_PREFIX = ".eatlas-uninstall-"
STAGING_INDEX = "index.json"
_STAGING_NOTE = (
    "Files moved aside by eatlas uninstall. Each entry names a file in this "
    "folder and the path it came from. To restore one, move it back to that path."
)
_MAX_INDEX_BYTES = 1024 * 1024


@dataclass
class Plan:
    purge: bool
    files: list[tuple[Path, str]] = field(default_factory=list)
    directories: list[Path] = field(default_factory=list)
    keep: list[tuple[Path, str]] = field(default_factory=list)
    skill_owners: dict[Path, tuple[str, str]] = field(default_factory=dict)

    def remove_entries(self) -> list[dict[str, str]]:
        entries = [{"path": str(path), "kind": kind} for path, kind in self.files]
        entries += [{"path": str(path), "kind": "folder"} for path in self.directories]
        return entries

    def keep_entries(self) -> list[dict[str, str]]:
        return [{"path": str(path), "reason": reason} for path, reason in self.keep]


def _linked(path: Path) -> bool:
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
    )
    if stat.S_ISLNK(info.st_mode) or reparse:
        return True
    return stat.S_ISREG(info.st_mode) and info.st_nlink != 1


def _real_dir(path: Path) -> bool:
    """A folder that is not a symlink, junction or other reparse point."""
    return os.path.lexists(path) and not _linked(path) and path.is_dir()


def _tree(root: Path, onerror=None) -> tuple[list[Path], list[Path]]:
    """Regular files under root, and any links found (never followed).

    A folder that cannot be listed is skipped, or passed to ``onerror``.
    """
    files: list[Path] = []
    links: list[Path] = []
    for directory, subdirectories, names in os.walk(
        root, onerror=onerror, followlinks=False
    ):
        base = Path(directory)
        # os.walk enters Windows junctions even with followlinks=False, so prune them.
        entered = []
        for name in subdirectories:
            if _linked(base / name):
                links.append(base / name)
            else:
                entered.append(name)
        subdirectories[:] = entered
        for name in names:
            path = base / name
            (links if _linked(path) else files).append(path)
    return sorted(files), sorted(links)


def _collect_directories(root: Path, removed: set[Path], plan: Plan) -> bool:
    """Add root and its subfolders when every file below them will be removed."""
    if not _real_dir(root):
        return False
    try:
        entries = sorted(root.iterdir())
    except OSError:
        # Never remove what cannot be read; report it once.
        if (root, UNREADABLE) not in plan.keep:
            plan.keep.append((root, UNREADABLE))
        return False
    empty = True
    for entry in entries:
        if _real_dir(entry):
            if not _collect_directories(entry, removed, plan):
                empty = False
        elif entry not in removed:
            empty = False
    if empty and root not in plan.directories:
        plan.directories.append(root)
    return empty


def _listed(plan: Plan, folder: Path) -> list[Path]:
    """The entries of a real folder; one that cannot be listed is kept and reported."""
    if not _real_dir(folder):
        return []
    try:
        return sorted(folder.iterdir())
    except OSError:
        plan.keep.append((folder, UNREADABLE))
        return []


def _valid_run(path: Path) -> bool:
    from .doctor import _validate_run

    try:
        return _validate_run(path)
    except (Problem, ValueError, UnicodeError):
        return False


def staging_roots(profile: Profile) -> list[Path]:
    """Folders that can hold an uninstall staging folder: agent skill roots and state roots."""
    roots = [profile.home / target for _, _, _, target in _AGENT_ROOTS]
    roots += [profile.data, profile.config, profile.cache]
    return list(dict.fromkeys(roots))


def staging_folders(profile: Profile) -> list[Path]:
    """Every leftover ``.eatlas-uninstall-*`` folder, never following links."""
    found = []
    for root in staging_roots(profile):
        if not _real_dir(root):
            continue
        for entry in sorted(root.iterdir()):
            if entry.name.startswith(STAGING_PREFIX) and _real_dir(entry):
                found.append(entry)
    return found


def read_staging_index(folder: Path) -> list[tuple[str, str]] | None:
    """The (staged name, original path) pairs in a staging folder, or None if unreadable."""
    try:
        if not file_exists(folder / STAGING_INDEX):
            return None
        with (folder / STAGING_INDEX).open("rb") as stream:
            raw = stream.read(_MAX_INDEX_BYTES + 1)
        if len(raw) > _MAX_INDEX_BYTES:
            return None
        data = json.loads(raw)
        return [
            (entry["name"], entry["original"])
            for entry in data["files"]
            if isinstance(entry.get("name"), str)
            and isinstance(entry.get("original"), str)
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _remove(plan: Plan, removed: set[Path], path: Path, kind: str) -> None:
    plan.files.append((path, kind))
    removed.add(path)


def _plan_skills(profile: Profile, plan: Plan, removed: set[Path]) -> None:
    allowed = allowed_files(profile, bundle_files())
    manifest = read_manifest(profile)
    tracked: set[Path] = set()
    for key, ownership in manifest.files.items():
        if key not in allowed:
            # A stale entry, for example from an older release. Its file is not
            # tracked, so a copy inside a skill folder is kept as not ours.
            continue
        path, _ = allowed[key]
        tracked.add(path)
        current = read_file(path)  # raises UNSAFE_PATH for links
        if current is None:
            continue
        if not ownership.created:
            plan.keep.append((path, PREEXISTING))
        elif sha256(current).hexdigest() != ownership.sha256:
            plan.keep.append((path, MODIFIED))
        else:
            _remove(plan, removed, path, "skill")
            plan.skill_owners[path] = (key, ownership.sha256)
    for _, _, _, target in _AGENT_ROOTS:
        root = profile.home / target
        if _real_dir(root):
            for entry in sorted(root.iterdir()):
                if entry.name.startswith(STAGING_PREFIX) and _real_dir(entry):
                    plan.keep.append((entry, STAGING_FOUND))
        for skill in _SKILLS:
            folder = profile.home / target / skill
            if not os.path.lexists(folder):
                continue
            if _linked(folder):
                plan.keep.append((folder, LINKED))
                continue
            if not folder.is_dir():
                continue
            directory_path(folder)
            files, links = _tree(folder)
            plan.keep += [(path, LINKED) for path in links]
            plan.keep += [(path, FOREIGN) for path in files if path not in tracked]
            _collect_directories(folder, removed, plan)


def _plan_folder(
    plan: Plan, removed: set[Path], entry: Path, kind: str, kept_reason: str
) -> None:
    """A run or quarantine entry: all of it goes with --purge, or it is kept whole."""
    if _linked(entry):
        files, links = [], [entry]
    elif entry.is_dir():
        unreadable: list[OSError] = []
        files, links = _tree(entry, unreadable.append)
        if unreadable:  # kept whole: a partial purge would lose its unlisted files
            plan.keep.append((entry, UNREADABLE))
            return
    else:
        files, links = [entry], []
    if links:
        plan.keep.append((entry, LINKED))
    elif not plan.purge:
        plan.keep.append((entry, kept_reason))
    else:
        for path in files:
            _remove(plan, removed, path, kind)


def _plan_state(profile: Profile, plan: Plan, removed: set[Path]) -> None:
    roots = [
        r
        for r in dict.fromkeys((profile.data, profile.config, profile.cache))
        if r.is_dir()
    ]
    for root in roots:
        directory_path(root)
    runs, quarantine = profile.runs, profile.quarantine
    backups = profile.data / "backups"
    for path, kind in (
        (profile.config_file, "settings"),
        (profile.manifest, "manifest"),
        (profile.lock, "lock"),
    ):
        if file_exists(path):  # raises UNSAFE_PATH for links
            _remove(plan, removed, path, kind)
    claimed: set[Path] = set(removed)
    for root in roots:
        for entry in sorted(root.iterdir()):
            if entry.name.startswith(STAGING_PREFIX) and _real_dir(entry):
                claimed.add(entry)
                plan.keep.append((entry, STAGING_FOUND))

    for entry in _listed(plan, runs):
        claimed.add(entry)
        if not _real_dir(entry):
            plan.keep.append((entry, LINKED if _linked(entry) else FOREIGN))
            continue
        try:
            valid = _valid_run(entry)
        except OSError:
            plan.keep.append((entry, UNREADABLE))
            continue
        if not valid:
            plan.keep.append((entry, INVALID_RUN))
        else:
            _plan_folder(plan, removed, entry, "run", RUN_KEPT)
    for entry in _listed(plan, quarantine):
        claimed.add(entry)
        if _QUARANTINE_ENTRY.fullmatch(entry.name):
            _plan_folder(plan, removed, entry, "quarantine", QUARANTINE_KEPT)
        else:
            plan.keep.append((entry, FOREIGN))
    if _real_dir(backups):
        files, links = _tree(backups)
        plan.keep += [(path, LINKED) for path in links]
        claimed.update(files + links)
        for path in files:
            if not _BACKUP.fullmatch(path.name):
                plan.keep.append((path, FOREIGN))
            elif plan.purge:
                _remove(plan, removed, path, "backup")
            else:
                plan.keep.append((path, BACKUP_KEPT))

    for root in roots:
        # On Windows the cache folder sits inside the data folder; plan it only once.
        skip = claimed | {other for other in roots if root in other.parents}
        files, links = _tree(root)
        for path in links:
            if not any(parent in skip for parent in (path, *path.parents)):
                plan.keep.append((path, LINKED))
        for path in files:
            if any(parent in skip for parent in (path, *path.parents)):
                continue
            relative = path.relative_to(root)
            if root == profile.cache and (
                (len(relative.parts) == 1 and _CACHE_ENTRY.fullmatch(path.name))
                or (
                    len(relative.parts) > 1 and _DEMO_ENTRY.fullmatch(relative.parts[0])
                )
            ):
                _remove(plan, removed, path, "cache")
            elif path.parent == profile.config and _CONFIG_BACKUP.fullmatch(path.name):
                if plan.purge:
                    _remove(plan, removed, path, "backup")
                else:
                    plan.keep.append((path, BACKUP_KEPT))
            else:
                plan.keep.append((path, FOREIGN))
    for root in sorted(roots, key=lambda path: len(path.parts)):
        _collect_directories(root, removed, plan)


def plan_uninstall(*, purge: bool) -> tuple[Profile, Plan]:
    """Compute what uninstall would remove and keep. Changes nothing."""
    profile = Profile.current()
    plan = Plan(purge=purge)
    removed: set[Path] = set()
    _plan_skills(profile, plan, removed)
    _plan_state(profile, plan, removed)
    plan.keep = sorted(dict.fromkeys(plan.keep), key=lambda item: str(item[0]))
    return profile, plan


def _verify(path: Path, kind: str, digest: str | None, *, shown: Path) -> None:
    """Refuse a link, a hard link, or a skill whose bytes changed since planning."""
    # Raises UNSAFE_PATH if any folder above the file became a link after planning.
    directory_path(path.parent)
    if kind != "skill":
        file_exists(path)
        return
    current = read_file(path)
    if current is not None and sha256(current).hexdigest() != digest:
        raise Problem(
            "SKILL_CONFLICT",
            f"Skill changed during uninstall: {shown}",
            "Review the current file, then rerun eatlas uninstall.",
            retryable=True,
        )


def _anchor(profile: Profile, path: Path) -> Path:
    """The folder that holds the staging area for path, on the same volume."""
    for _, _, _, target in _AGENT_ROOTS:
        if path.is_relative_to(profile.home / target):
            return profile.home / target
    roots = [
        root
        for root in (profile.data, profile.config, profile.cache)
        if path.is_relative_to(root)
    ]
    return min(roots, key=lambda root: len(root.parts)) if roots else path.parent


class _Staging:
    """Files moved aside by rename, never copied, so they can all be put back."""

    def __init__(self) -> None:
        self.folders: dict[Path, Path] = {}
        self.moved: list[tuple[Path, Path]] = []
        self.index: dict[Path, list[dict[str, str]]] = {}

    def _folder(self, anchor: Path) -> Path:
        if anchor not in self.folders:
            directory_path(anchor)
            folder = anchor / f"{STAGING_PREFIX}{uuid4().hex}"
            folder.mkdir(mode=0o700)
            self.folders[anchor] = folder
            if os.name != "nt":
                folder.chmod(0o700)
            directory_path(folder)
        return self.folders[anchor]

    def move(self, path: Path, anchor: Path) -> Path:
        folder = self._folder(anchor)
        if path.lstat().st_dev != folder.stat().st_dev:
            raise OSError(
                errno.EXDEV, "Uninstall staging is on another volume", str(path)
            )
        staged = folder / str(len(self.moved))
        # The index is written before the move, so it always lists every file
        # that may be in the folder, even after a crash.
        entries = self.index.setdefault(folder, [])
        entries.append({"name": staged.name, "original": str(path)})
        index = {"schema_version": 1, "note": _STAGING_NOTE, "files": entries}
        atomic_write(
            folder / STAGING_INDEX,
            (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        )
        os.rename(path, staged)
        self.moved.append((path, staged))
        return staged

    def _drop_index(self, folder: Path) -> None:
        index = folder / STAGING_INDEX
        if os.path.lexists(index) and file_exists(index):
            index.unlink()

    def restore(self) -> bool:
        """Put every staged file back. False if any could not be restored."""
        complete = True
        for original, staged in reversed(self.moved):
            try:
                if os.path.lexists(original):
                    complete = False
                    continue
                directory_path(original.parent)
                os.rename(staged, original)
            except (OSError, ValueError):
                complete = False
        if complete:
            for folder in self.folders.values():
                with suppress(OSError, ValueError):
                    self._drop_index(folder)
                    folder.rmdir()
        return complete

    def discard(self, plan: Plan) -> None:
        """After the commit, delete what was staged and the staging folders."""
        for folder in self.folders.values():
            try:
                for _, staged in self.moved:
                    if staged.parent == folder:
                        staged.unlink(missing_ok=True)
                self._drop_index(folder)
                folder.rmdir()
            except (OSError, ValueError):
                plan.keep.append((folder, STAGING_KEPT))


def _commit(profile: Profile, plan: Plan, manifest, staged_skills: list[Path]) -> None:
    if any(path == profile.manifest for path, _ in plan.files):
        if file_exists(profile.manifest):
            profile.manifest.unlink()
        return
    if staged_skills:
        for path in staged_skills:
            manifest.files.pop(plan.skill_owners[path][0], None)
        save_manifest(profile, manifest)


def _remove_directories(plan: Plan) -> None:
    """Remove planned folders that are empty now, rechecking each for links first."""
    removed = []
    for directory in sorted(
        plan.directories, key=lambda path: len(path.parts), reverse=True
    ):
        if not os.path.lexists(directory):
            removed.append(directory)
            continue
        try:
            directory_path(directory)
            linked = _linked(directory)
        except (OSError, ValueError):
            linked = True
        if linked:
            plan.keep.append((directory, LINKED))
            continue
        try:
            directory.rmdir()
        except FileNotFoundError:
            pass
        except OSError:
            plan.keep.append((directory, NOT_EMPTY))
            continue
        removed.append(directory)
    plan.directories = [path for path in plan.directories if path in removed]
    plan.keep = sorted(dict.fromkeys(plan.keep), key=lambda item: str(item[0]))


def apply_uninstall(profile: Profile, plan: Plan) -> None:
    """Verify every planned file, stage them, commit, then remove empty folders.

    Under the install lock, every file is checked before anything changes. Files
    are then renamed into a private staging folder on their own volume. If any
    step fails, every staged file is put back. The staging folders are deleted
    only after the manifest is committed.
    """
    if not plan.files and not plan.directories:
        return
    deferred = {profile.manifest, profile.lock}
    targets = [(path, kind) for path, kind in plan.files if path not in deferred]
    digests = {path: digest for path, (_, digest) in plan.skill_owners.items()}
    created = _missing_folders(profile.data)
    lock_existed = os.path.lexists(profile.lock)
    staging = _Staging()
    acquired = False
    try:
        with install_lock(profile):
            acquired = True
            manifest = read_manifest(profile)
            for path, kind in targets:
                _verify(path, kind, digests.get(path), shown=path)
            try:
                staged_skills = []
                for path, kind in targets:
                    if not os.path.lexists(path):
                        continue
                    staged = staging.move(path, _anchor(profile, path))
                    _verify(staged, kind, digests.get(path), shown=path)
                    if kind == "skill":
                        staged_skills.append(path)
                _commit(profile, plan, manifest, staged_skills)
            except BaseException as exc:
                if not staging.restore():
                    folders = ", ".join(map(str, staging.folders.values()))
                    raise Problem(
                        "UNINSTALL_INCOMPLETE",
                        "Uninstall stopped and could not put every file back. "
                        f"They are in: {folders}. Each folder's {STAGING_INDEX} "
                        "lists the original path of every file in it.",
                        f"Move each file back to the path listed in {STAGING_INDEX}, "
                        "then rerun eatlas uninstall.",
                    ) from exc
                raise
            staging.discard(plan)
    except BaseException:
        # Only the holder cleans up; a busy lock belongs to the other command.
        if acquired and not lock_existed:
            _drop_new_lock(profile, created)
        raise
    # Windows cannot delete a file that is still locked, so the lock goes after release.
    planned_lock = any(path == profile.lock for path, _ in plan.files)
    if (planned_lock or not lock_existed) and file_exists(profile.lock):
        profile.lock.unlink()
    _remove_directories(plan)
    _remove_folders(created)
