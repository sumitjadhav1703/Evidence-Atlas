"""Inspect and repair only Evidence Atlas state in the current profile."""

import json
import os
import re
import shutil
import stat
import sys
import time
from contextlib import ExitStack, nullcontext
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import uuid4

from .collection_state import locked
from .errors import Problem, filesystem_problem
from .models import Evidence
from .pack import (
    EvidenceTooLarge,
    derived_files,
    json_bytes,
    load,
    rebuild,
    stale_sources,
)
from .setup import (
    _AGENT_ROOTS,
    _SKILLS,
    InstallManifest,
    Ownership,
    Profile,
    allowed_files,
    backup,
    bundle_files,
    ensure_private,
    install_lock,
    keep_script_runnable,
    read_file,
    read_manifest,
    save_manifest,
    uv_problem,
)
from .storage import UnsafePath, atomic_write, directory_path, is_link, replace_path
from .uninstall import STAGING_INDEX, read_staging_index, staging_folders

_FIX = "Run eatlas doctor --fix."
_CACHE_NAME = re.compile(r"[a-f0-9]{64}\.json")
_STAGE_NAME = re.compile(r"\.eatlas-collect-[a-f0-9]{24}")
# A collection stage taken out of service after its run was published. The
# collection removes it after releasing the lock; doctor sweeps leftovers.
_RETIRED_NAME = re.compile(r"\.eatlas-retired-[a-f0-9]{32}")
# Names made by atomic_write (mkstemp), pack.create and older collection
# initialization (TemporaryDirectory). Live collection stages and uninstall
# staging folders use longer names and never match.
_TEMP_NAME = re.compile(r"\.eatlas-(?:init-)?[a-z0-9_]{8}")
STALE_AFTER_SECONDS = 24 * 60 * 60
_SCAN_LIMIT = 20_000
_UNSAFE_NEXT = "Check where the link points, then move or remove it by hand."


def _first_line(exc: BaseException) -> str:
    """The first line of ``exc``'s message, or its type when the message is empty."""
    lines = str(exc).splitlines()
    return lines[0] if lines and lines[0].strip() else type(exc).__name__


def _check(
    code: str,
    status: str,
    message: str,
    path: Path | None = None,
    *,
    next_action: str = "",
    retryable: bool = False,
) -> dict:
    result = {
        "code": code,
        "status": status,
        "message": message,
        "retryable": retryable,
        "next_action": next_action,
    }
    if path is not None:
        result["path"] = str(path)
    return result


def _directory(path: Path, *, fix: bool) -> dict:
    directory_path(path)
    issue = None
    if not path.is_dir():
        issue = "MANAGED_DIRECTORY_MISSING"
    elif os.name != "nt" and stat.S_IMODE(path.stat().st_mode) != 0o700:
        issue = "MANAGED_PERMISSIONS"
    if issue is not None:
        if fix:
            ensure_private(path)
            return _check(
                issue, "fixed", "Created or secured the managed directory.", path
            )
        return _check(
            issue,
            "problem",
            "Managed directory is missing or lacks private permissions.",
            path,
            next_action=_FIX,
        )
    if not os.access(path, os.R_OK | os.W_OK):
        return _check(
            "PATH_UNAVAILABLE",
            "problem",
            "The current user cannot read and write this directory.",
            path,
            next_action="Check your profile permissions.",
            retryable=True,
        )
    message = (
        "Directory uses the Windows user profile ACL."
        if os.name == "nt"
        else "Directory mode is 0700."
    )
    return _check("MANAGED_DIRECTORY", "ok", message, path)


def _schema_version(raw: bytes) -> int:
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
        raise ValueError("Missing integer schema version")
    return data["schema_version"]


def _backup_config(path: Path, raw: bytes) -> Path:
    saved = path.with_suffix(".json.bak")
    previous = read_file(saved)
    if previous is not None and previous != raw:
        saved = path.with_name(f"{path.name}.{sha256(raw).hexdigest()}.bak")
        previous = read_file(saved)
    if previous is not None and previous != raw:
        raise Problem(
            "BACKUP_EXISTS",
            f"The config backup path is occupied: {saved}",
            "Move the conflicting backup and retry.",
        )
    if previous is None:
        atomic_write(saved, raw)
    return saved


def _config(profile: Profile, *, fix: bool) -> dict:
    path = profile.config_file
    raw = read_file(path)
    schema = None
    issue = "CONFIG_MISSING" if raw is None else "ENV_STATE_CORRUPT"
    if raw is not None:
        try:
            schema = _schema_version(raw)
            if schema == 1 and json.loads(raw) == {"schema_version": 1}:
                return _check("CONFIG", "ok", "Configuration is valid.", path)
            if schema != 1:
                issue = "SCHEMA_VERSION_MISMATCH"
        except (UnicodeError, ValueError):
            pass
    if schema is not None and schema not in {0, 1}:
        return _check(
            issue,
            "problem",
            f"Unsupported config schema version {schema}.",
            path,
            next_action="Use the Evidence Atlas version that wrote the configuration.",
        )
    if not fix:
        return _check(
            issue,
            "problem",
            "Configuration needs initialization or repair.",
            path,
            next_action=_FIX,
        )
    saved = _backup_config(path, raw) if raw is not None else None
    atomic_write(path, json_bytes({"schema_version": 1}))
    message = (
        "Initialized the default configuration."
        if saved is None
        else f"Restored defaults and preserved the previous configuration at {saved}."
    )
    return _check(issue, "fixed", message, path)


def _quarantine(profile: Profile, path: Path, kind: str) -> Path:
    directory_path(path.parent)
    target = profile.quarantine / f"{kind}-{uuid4().hex}"
    directory_path(target, fresh=True)
    replace_path(path, target)
    return target


def _unsupported_run() -> Problem:
    return Problem(
        "SCHEMA_VERSION_MISMATCH",
        "The run uses an unsupported schema version.",
        "Use the Evidence Atlas version that wrote the run.",
    )


def _validate_run(path: Path) -> bool:
    """True when a run's canonical files are valid, False when it is not a run.

    Canonical files are ``run.json`` and ``evidence.json``. A problem with them
    raises ``ValueError`` (corrupt, quarantined by ``--fix``) or ``Problem``
    (``SCHEMA_VERSION_MISMATCH``, left alone), and links raise ``UnsafePath``.
    Rendered files are not checked here; see ``_derived_drift``. A
    ``MANIFEST.json`` that names another schema version is a
    ``SCHEMA_VERSION_MISMATCH``, because rebuilding it would overwrite it.
    """
    directory_path(path)
    state = read_file(path / "run.json")
    canonical = read_file(path / "evidence.json")
    if state is None and canonical is None:
        return False
    for raw in (state, canonical):
        if raw is not None and _schema_version(raw) != 1:
            raise _unsupported_run()
    if state is not None:
        from .crawl import Checkpoint

        Checkpoint.model_validate_json(state)
    if canonical is None:
        if _STAGE_NAME.fullmatch(path.name):
            return True
        raise ValueError("Canonical evidence is missing")
    load(path)
    manifest = read_file(path / "MANIFEST.json")
    if manifest is not None:
        try:
            data = json.loads(manifest)
        except ValueError:
            data = None  # unreadable: rebuilt as derived drift
        found = data.get("schema_version") if isinstance(data, dict) else None
        if type(found) is int and found != 1:
            raise _unsupported_run()
    return True


def _same_manifest(current: bytes, expected: bytes) -> bool:
    """Equal apart from tool_version, which records the CLI that built the pack."""
    try:
        have, want = json.loads(current), json.loads(expected)
    except ValueError:
        return False
    if not isinstance(have, dict) or not isinstance(have.get("tool_version"), str):
        return False
    have.pop("tool_version")
    want.pop("tool_version")
    return have == want


def _derived_drift(path: Path, evidence: Evidence) -> list[Path]:
    """Rendered files that are missing, stale, or left over from removed sources."""
    drifted = []
    for target, expected in derived_files(path, evidence).items():
        current = read_file(target)
        if target.name == "MANIFEST.json":
            same = current is not None and _same_manifest(current, expected)
        else:
            same = current == expected
        if not same:
            drifted.append(target)
    return drifted + stale_sources(path, evidence)


def _heal_run(profile: Profile, path: Path, drifted: list[Path]) -> Path | None:
    """Save every existing file that rebuild will replace or remove, then rebuild.

    REPORT_TEMPLATE.md is the user's to edit, so it is written only when it is
    missing.
    """
    previous = {item: read_file(item) for item in drifted}
    previous = {item: data for item, data in previous.items() if data is not None}
    saved = None
    if previous:
        saved = directory_path(profile.quarantine / f"run-{uuid4().hex}", fresh=True)
        saved.mkdir(mode=0o700)
        for item, data in previous.items():
            copy = saved / item.relative_to(path)
            copy.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            atomic_write(copy, data)
    rebuild(path, keep_template=True)
    return saved


def _checkpoint_shape(raw: bytes) -> bool:
    """Whether ``raw`` is a checkpoint the crawl could resume from."""
    from pydantic import ValidationError

    from .crawl import Checkpoint

    try:
        Checkpoint.model_validate_json(raw)
    except (ValidationError, ValueError):
        return False
    return True


def _resumable(path: Path) -> bool:
    """A collection stage whose run.json.bak still holds a checkpoint."""
    if not _STAGE_NAME.fullmatch(path.name) or read_file(path / "evidence.json"):
        return False
    backup = read_file(path / "run.json.bak")
    return backup is not None and _checkpoint_shape(backup)


def _run_checks(profile: Profile, path: Path, *, fix: bool) -> list[dict]:
    if not path.is_dir():
        return []
    try:
        if not _validate_run(path):
            return []
    except UnsafePath:
        raise
    except (UnicodeError, ValueError):
        if not _resumable(path):
            raise
        return [
            _check(
                "COLLECTION_RESUMABLE",
                "info",
                "run.json is damaged, but run.json.bak holds a valid checkpoint. "
                "Resuming the collection restores it; doctor left the stage alone.",
                path,
                next_action="Resume the collection with eatlas collect --resume.",
            )
        ]
    if read_file(path / "evidence.json") is None:
        return []  # a collection stage
    _, evidence, _ = load(path)
    drifted = _derived_drift(path, evidence)
    if not drifted:
        return []
    names = ", ".join(sorted(item.relative_to(path).as_posix() for item in drifted))
    if not fix:
        return [
            _check(
                "RUN_DERIVED_DRIFT",
                "problem",
                f"Rendered files are missing or stale: {names}. evidence.json is intact.",
                path,
                next_action=_FIX,
            )
        ]
    saved = _heal_run(profile, path, drifted)
    message = f"Rebuilt {names} from evidence.json."
    if saved is not None:
        message += f" Saved the previous copies at {saved}."
    return [_check("RUN_DERIVED_DRIFT", "fixed", message, path)]


def _hold_stage(stack: ExitStack, path: Path) -> bool:
    """Take a collection stage's lock for this check. False if a collection holds it."""
    if not (path / "lock").is_file() or is_link(path / "lock"):
        return True
    try:
        stack.enter_context(locked(path))
    except UnsafePath:
        raise
    except ValueError:
        return False
    return True


def _too_large(path: Path, exc: EvidenceTooLarge) -> dict:
    return _check(
        "EVIDENCE_TOO_LARGE",
        "problem",
        f"{_first_line(exc)}. Doctor left the run in place.",
        path,
        next_action=(
            "Check how this evidence.json was made. Move the run out of the "
            "profile by hand if you no longer need it."
        ),
    )


def _unsafe(path: Path, message: str) -> dict:
    return _check("UNSAFE_PATH", "problem", message, path, next_action=_UNSAFE_NEXT)


def _unavailable(path: Path, exc: OSError) -> dict:
    """A problem check for one entry doctor cannot read, so the rest still runs."""
    return {**filesystem_problem(exc).as_dict(), "status": "problem", "path": str(path)}


def _state_entries(
    profile: Profile, directory: Path, *, fix: bool, kind: str
) -> list[dict]:
    checks = []
    if not directory.is_dir():
        return checks
    try:
        entries = sorted(directory.iterdir())
    except OSError as exc:
        return [_unavailable(directory, exc)]
    for path in entries:
        if is_link(path):
            checks.append(
                _unsafe(
                    path, "This entry is a link. Doctor never follows or moves links."
                )
            )
            continue
        if kind == "run" and _RETIRED_NAME.fullmatch(path.name):
            continue  # swept by _stale_temporaries
        try:
            with ExitStack() as stack:
                stage = kind == "run" and _STAGE_NAME.fullmatch(path.name)
                # Read-only checks take no lock. A collection takes its lock
                # without waiting, so even a short probe here could make one
                # that starts at that moment fail with "already in progress".
                if stage and fix and not _hold_stage(stack, path):
                    checks.append(
                        _check(
                            "COLLECTION_IN_PROGRESS",
                            "info",
                            "A collection holds this staging folder; doctor left it alone.",
                            path,
                        )
                    )
                    continue
                if kind == "run":
                    checks.extend(_run_checks(profile, path, fix=fix))
                    continue
                if not _CACHE_NAME.fullmatch(path.name):
                    continue
                raw = read_file(path)
                if raw is None or _schema_version(raw) != 1:
                    raise ValueError("Cache entry is missing or invalid")
        except UnsafePath as exc:
            checks.append(_unsafe(path, _first_line(exc)))
        except EvidenceTooLarge as exc:
            checks.append(_too_large(path, exc))
        except Problem as exc:
            checks.append({**exc.as_dict(), "status": "problem", "path": str(path)})
        except OSError as exc:
            # One unreadable entry (say, left root-owned by sudo) must not hide the rest.
            checks.append(_unavailable(path, exc))
        except (UnicodeError, ValueError) as exc:
            problem = _first_line(exc)
            if fix:
                moved = _quarantine(profile, path, kind)
                checks.append(
                    _check(
                        "ENV_STATE_CORRUPT",
                        "fixed",
                        f"{problem}. Quarantined at {moved}.",
                        path,
                    )
                )
            else:
                checks.append(
                    _check(
                        "ENV_STATE_CORRUPT", "problem", problem, path, next_action=_FIX
                    )
                )
    return checks


def _salvaged_owners(raw: bytes | None) -> dict[tuple[str, str], bool]:
    """``created`` flags a damaged manifest still states, keyed by (file, sha256)."""
    try:
        files = json.loads(raw)["files"] if raw is not None else {}
        return {
            (key, value["sha256"]): value["created"]
            for key, value in files.items()
            if isinstance(value, dict)
            and isinstance(value.get("sha256"), str)
            and type(value.get("created")) is bool
        }
    except (UnicodeError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _rebuild_manifest(
    profile: Profile, raw: bytes | None, allowed: dict[str, tuple[Path, bytes]]
) -> dict:
    """Quarantine a damaged manifest and track the skill files that match the bundle.

    A file is tracked only while its bytes equal the bundled bytes, so an
    edited or unrelated file is never claimed. ``created`` comes from the
    damaged manifest when it still names that file with the same hash.
    Otherwise it is False, and uninstall keeps the file as existing before
    setup, because nothing proves setup wrote it.
    """
    owners = _salvaged_owners(raw)
    files: dict[str, Ownership] = {}
    for relative, (path, expected) in sorted(allowed.items()):
        try:
            current = read_file(path)
        except (OSError, ValueError, Problem):
            continue  # links and unreadable files are never claimed
        if current != expected:
            continue
        digest = sha256(expected).hexdigest()
        created = owners.get((relative, digest), False)
        files[relative] = Ownership(sha256=digest, created=created)
    moved = _quarantine(profile, profile.manifest, "install-manifest")
    save_manifest(
        profile, InstallManifest(tool_version=version("evidence-atlas"), files=files)
    )
    unconfirmed = sum(not owned.created for owned in files.values())
    message = (
        f"Preserved the damaged ownership manifest at {moved} and rebuilt it from "
        f"{len(files)} installed skill files that match the bundle."
    )
    if unconfirmed:
        message += (
            f" {unconfirmed} of them could not be confirmed as written by setup, "
            "so uninstall will keep them."
        )
    return _check("ENV_STATE_CORRUPT", "fixed", message, profile.manifest)


def _manifest_key_path(profile: Profile, key: str) -> Path | None:
    """The profile path a manifest key names, or None for an unsafe key."""
    posix = PurePosixPath(key)
    if (
        not key
        or "\\" in key
        or posix.is_absolute()
        or PureWindowsPath(key).drive
        or ".." in posix.parts
    ):
        return None
    return profile.home.joinpath(*posix.parts)


def _prune_unknown(
    profile: Profile, manifest: InstallManifest, unknown: list[str], *, fix: bool
) -> dict:
    """Drop manifest entries this release does not ship. Their files stay where they are."""
    present = []
    for key in unknown:
        path = _manifest_key_path(profile, key)
        if path is not None and os.path.lexists(path):
            present.append(str(path))
    names = ", ".join(unknown)
    if not fix:
        return _check(
            "ENV_STATE_CORRUPT",
            "problem",
            f"The ownership manifest references unknown skill files: {names}.",
            profile.manifest,
            next_action=_FIX,
        )
    raw = read_file(profile.manifest)
    saved = profile.quarantine / f"install-manifest-{uuid4().hex}"
    directory_path(saved, fresh=True)
    atomic_write(saved, raw if raw is not None else b"")
    for key in unknown:
        manifest.files.pop(key)
    save_manifest(profile, manifest)
    message = (
        f"Removed {len(unknown)} unknown entries from the ownership manifest and "
        f"saved the previous manifest at {saved}."
    )
    if present:
        message += (
            " These files were left in place and are no longer tracked: "
            + ", ".join(present)
            + "."
        )
    return _check("ENV_STATE_CORRUPT", "fixed", message, profile.manifest)


def _skills(profile: Profile, *, fix: bool) -> list[dict]:
    assets = bundle_files()
    allowed = allowed_files(profile, assets)
    try:
        manifest = read_manifest(profile)
    except Problem as exc:
        raw = read_file(profile.manifest)
        try:
            schema = _schema_version(raw) if raw is not None else None
        except (UnicodeError, ValueError):
            schema = None
        if schema is not None and schema not in {0, 1}:
            return [
                _check(
                    "SCHEMA_VERSION_MISMATCH",
                    "problem",
                    "The ownership manifest uses an unsupported schema.",
                    profile.manifest,
                    next_action="Use the Evidence Atlas version that wrote the manifest.",
                )
            ]
        if not fix:
            return [
                {**exc.as_dict(), "status": "problem", "path": str(profile.manifest)}
            ]
        return [_rebuild_manifest(profile, raw, allowed)]
    checks = []
    unknown = [key for key in manifest.files if key not in allowed]
    if unknown:
        checks.append(_prune_unknown(profile, manifest, unknown, fix=fix))
    cli_version = version("evidence-atlas")
    skew = manifest.tool_version != cli_version
    if skew and not fix:
        checks.append(
            _check(
                "SKILL_VERSION_SKEW",
                "problem",
                "The installed skill version differs from the CLI.",
                profile.manifest,
                next_action=_FIX,
            )
        )
    for relative, owned in list(manifest.files.items()):
        if relative not in allowed:
            continue  # reported above
        path, expected = allowed[relative]
        current = read_file(path)
        digest = sha256(expected).hexdigest()
        if current == expected and owned.sha256 == digest:
            continue
        if fix:
            saved = (
                backup(profile, path, current, write=True)
                if current is not None and current != expected
                else None
            )
            if current != expected:
                directory_path(path.parent)
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if read_file(path) != current:
                    raise Problem(
                        "SKILL_CONFLICT",
                        f"Skill changed during repair: {path}",
                        "Review the current file, then rerun eatlas doctor --fix.",
                        retryable=True,
                    )
                atomic_write(path, expected)
                keep_script_runnable(path)
            owned.sha256 = digest
            save_manifest(profile, manifest)
            message = (
                "Restored the bundled skill file."
                if saved is None
                else f"Restored the bundled skill file and saved prior bytes at {saved}."
            )
            checks.append(_check("SKILL_DRIFT", "fixed", message, path))
        else:
            checks.append(
                _check(
                    "SKILL_DRIFT",
                    "problem",
                    "An installed skill file differs from the bundle.",
                    path,
                    next_action=_FIX,
                )
            )
    if skew and fix and not any(check["status"] == "problem" for check in checks):
        manifest.tool_version = cli_version
        save_manifest(profile, manifest)
        checks.append(
            _check(
                "SKILL_VERSION_SKEW",
                "fixed",
                "Aligned installed skills and CLI version.",
                profile.manifest,
            )
        )
    return checks or [
        _check(
            "INSTALLED_SKILLS",
            "ok",
            "Tracked skill files match the bundle.",
            profile.manifest,
        )
    ]


def _staging(profile: Profile) -> list[dict]:
    """Report folders an interrupted uninstall left behind. Doctor never changes them."""
    checks = []
    for folder in staging_folders(profile):
        entries = read_staging_index(folder)
        if entries is None:
            message = (
                "An interrupted uninstall left files here without a readable index. "
                "They are named 0, 1, 2 and so on, in the order they were moved."
            )
            next_action = (
                "Inspect the files, move each back by hand, then delete the folder."
            )
        else:
            listed = "; ".join(
                f"{name} -> {original}" for name, original in entries[:20]
            )
            more = f"; and {len(entries) - 20} more" if len(entries) > 20 else ""
            message = (
                f"An interrupted uninstall left files here: {listed or 'none'}{more}."
            )
            next_action = (
                f"Move each file back to the path listed in {folder / STAGING_INDEX}, "
                "then delete the folder."
            )
        checks.append(
            _check(
                "UNINSTALL_STAGING_LEFT",
                "problem",
                message,
                folder,
                next_action=next_action,
            )
        )
    return checks


def _temp_roots(profile: Profile) -> list[Path]:
    roots = [profile.data, profile.config, profile.cache]
    roots += [
        profile.home / target / skill
        for _, _, _, target in _AGENT_ROOTS
        for skill in _SKILLS
    ]
    return list(dict.fromkeys(roots))


def _newest_change(entry: Path) -> float | None:
    """The latest mtime in a temporary entry, or None if it holds a link."""
    newest = entry.lstat().st_mtime
    if not entry.is_dir():
        return newest
    for directory, folders, names in os.walk(entry, followlinks=False):
        for name in [*folders, *names]:
            item = Path(directory) / name
            if is_link(item):
                return None
            newest = max(newest, item.lstat().st_mtime)
    return newest


def _stage_of(root: Path, entry: Path) -> Path | None:
    for parent in entry.parents:
        if parent == root or not parent.is_relative_to(root):
            return None
        if _STAGE_NAME.fullmatch(parent.name):
            return parent
    return None


def _temporaries(profile: Profile) -> list[tuple[Path, Path]]:
    """Temporary entries under the managed folders and skill folders, with their root.

    Links, quarantine, uninstall staging folders and the temporary entries
    themselves are not entered. The walk stops after a fixed number of entries.
    """
    found = []
    seen = 0
    skip = {profile.quarantine}
    for root in _temp_roots(profile):
        if not root.is_dir() or is_link(root):
            continue
        for directory, folders, names in os.walk(root, followlinks=False):
            base = Path(directory)
            kept = []
            for name in folders:
                path = base / name
                if _TEMP_NAME.fullmatch(name) or _RETIRED_NAME.fullmatch(name):
                    found.append((root, path))
                elif not (
                    path in skip
                    or name.startswith(".eatlas-uninstall-")
                    or is_link(path)
                ):
                    kept.append(name)
            folders[:] = kept
            found += [
                (root, base / name) for name in names if _TEMP_NAME.fullmatch(name)
            ]
            seen += len(folders) + len(names)
            if seen > _SCAN_LIMIT:
                return found
    return found


def _unlocked(path: Path) -> bool:
    """Probe a retired stage's lock and release it at once.

    No process locks a retired stage again: only the collection that retired
    it holds the lock, until it removes the folder. Once the probe succeeds the
    folder can be removed without holding the lock, which Windows requires to
    delete the lock file.
    """
    with ExitStack() as stack:
        return _hold_stage(stack, path)


def _stale_temporaries(profile: Profile, *, fix: bool) -> list[dict]:
    """Remove temporary entries older than a day that no live command can own.

    Every writer that uses these names finishes or is interrupted within
    seconds to minutes. Retired collection stages count as temporaries and
    are removed only when their lock is free. ``doctor --fix`` holds the install lock, which setup,
    uninstall and doctor take before writing. A temporary inside a collection
    stage is removed only while doctor holds that stage's lock. An entry that
    holds a link is reported and never removed.
    """
    checks = []
    cutoff = time.time() - STALE_AFTER_SECONDS
    for root, entry in _temporaries(profile):
        if is_link(entry):
            checks.append(
                _unsafe(
                    entry, "This temporary entry is a link; doctor never follows it."
                )
            )
            continue
        try:
            directory_path(entry.parent)
            newest = _newest_change(entry)
        except FileNotFoundError:
            continue
        except UnsafePath as exc:
            checks.append(_unsafe(entry, _first_line(exc)))
            continue
        if newest is None:
            checks.append(
                _unsafe(
                    entry, "This temporary folder holds a link; doctor left it alone."
                )
            )
            continue
        if newest > cutoff:
            continue
        if not fix:
            checks.append(
                _check(
                    "STALE_TEMP",
                    "problem",
                    "A temporary entry left by an interrupted write is older than a day.",
                    entry,
                    next_action=_FIX,
                )
            )
            continue
        if _RETIRED_NAME.fullmatch(entry.name) and not _unlocked(entry):
            continue  # the collection that retired it has not finished
        with ExitStack() as stack:
            stage = _stage_of(root, entry)
            if stage is not None and not _hold_stage(stack, stage):
                continue  # a running collection may still own it
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        checks.append(
            _check(
                "STALE_TEMP",
                "fixed",
                "Removed a temporary entry left by an interrupted write.",
                entry,
            )
        )
    return checks


def cli_location() -> dict:
    """Report whether eatlas is on PATH. Being off PATH is information, not a problem."""
    found = shutil.which("eatlas")
    if found:
        return _check("CLI_PATH", "ok", "eatlas is on PATH.", Path(found))
    return _check(
        "CLI_PATH",
        "info",
        "eatlas is not on PATH. The skill launchers also look in uv's tool bin directory.",
        next_action="Run uv tool update-shell and open a new terminal, or call eatlas by its full path.",
    )


def diagnose(*, fix: bool) -> dict:
    profile = Profile.current()
    issues = [_directory(path, fix=fix) for path in profile.managed_dirs()]
    with install_lock(profile) if fix else nullcontext():
        issues.append(_config(profile, fix=fix))
        issues.extend(_skills(profile, fix=fix))
        issues.extend(_state_entries(profile, profile.runs, fix=fix, kind="run"))
        issues.extend(_state_entries(profile, profile.cache, fix=fix, kind="cache"))
        issues.extend(_stale_temporaries(profile, fix=fix))
        issues.extend(_staging(profile))
    if (missing_uv := uv_problem()) is not None:
        issues.append({**missing_uv.as_dict(), "status": "problem"})
    else:
        issues.append(_check("UV", "ok", "uv is available on PATH."))
    issues.append(_check("PYTHON", "ok", f"Running Python {sys.version.split()[0]}."))
    issues.append(cli_location())
    issues.append(
        _check(
            "NETWORK",
            "not_checked",
            "Network and DNS probes were skipped in this offline check.",
        )
    )
    if profile.data.is_dir() and shutil.disk_usage(profile.data).free == 0:
        issues.append(
            _check(
                "DISK_FULL",
                "problem",
                "The profile volume has no free space.",
                profile.data,
                next_action="Free disk space and retry.",
                retryable=True,
            )
        )
    return {
        "status": "needs_attention"
        if any(item["status"] == "problem" for item in issues)
        else "ok",
        "checks": issues,
        "paths": profile.paths(),
    }
