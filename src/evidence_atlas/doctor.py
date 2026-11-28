"""Inspect and repair only Evidence Atlas state in the current profile."""

import json
import os
import re
import shutil
import stat
import sys
from contextlib import nullcontext
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from .errors import Problem
from .pack import json_bytes, load
from .render import source_markdown
from .setup import (
    Profile,
    allowed_files,
    backup,
    bundle_files,
    ensure_private,
    install_lock,
    read_file,
    read_manifest,
    save_manifest,
    uv_problem,
)
from .storage import atomic_write, directory_path, replace_path

_FIX = "Run eatlas doctor --fix."
_CACHE_NAME = re.compile(r"[a-f0-9]{64}\.json")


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


def _validate_run(path: Path) -> bool:
    directory_path(path)
    state = read_file(path / "run.json")
    canonical = read_file(path / "evidence.json")
    if state is None and canonical is None:
        return False
    for raw in (state, canonical):
        if raw is not None and _schema_version(raw) != 1:
            raise Problem(
                "SCHEMA_VERSION_MISMATCH",
                "The run uses an unsupported schema version.",
                "Use the Evidence Atlas version that wrote the run.",
            )
    if state is not None:
        from .crawl import Checkpoint

        Checkpoint.model_validate_json(state)
    if canonical is None:
        if re.fullmatch(r"\.eatlas-collect-[a-f0-9]{24}", path.name):
            return True
        raise ValueError("Canonical evidence is missing")
    _, evidence, _ = load(path)
    manifest = read_file(path / "MANIFEST.json")
    if manifest is None or _schema_version(manifest) != 1:
        raise ValueError("The run manifest is missing or invalid")
    for source in evidence.sources:
        if read_file(path / "sources" / f"{source.id}.md") != source_markdown(
            source
        ).encode("utf-8"):
            raise ValueError(f"Derived source {source.id} failed its integrity check")
    return True


def _state_entries(
    profile: Profile, directory: Path, *, fix: bool, kind: str
) -> list[dict]:
    checks = []
    if not directory.is_dir():
        return checks
    for path in sorted(directory.iterdir()):
        if path.is_symlink():
            continue
        try:
            if kind == "run":
                if not path.is_dir() or not _validate_run(path):
                    continue
            else:
                if not _CACHE_NAME.fullmatch(path.name):
                    continue
                raw = read_file(path)
                if raw is None or _schema_version(raw) != 1:
                    raise ValueError("Cache entry is missing or invalid")
        except Problem as exc:
            checks.append({**exc.as_dict(), "status": "problem", "path": str(path)})
        except (UnicodeError, ValueError) as exc:
            problem = str(exc).splitlines()[0]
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
        moved = _quarantine(profile, profile.manifest, "install-manifest")
        return [
            _check(
                "ENV_STATE_CORRUPT",
                "fixed",
                f"Preserved the damaged ownership manifest at {moved}.",
                profile.manifest,
                next_action="Run eatlas setup --yes to track existing files that match the bundle.",
            )
        ]
    checks = []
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
    for relative, owned in manifest.files.items():
        if relative not in allowed:
            checks.append(
                _check(
                    "ENV_STATE_CORRUPT",
                    "problem",
                    "The ownership manifest references an unknown skill file.",
                    profile.manifest,
                    next_action="Review the install ownership manifest.",
                )
            )
            continue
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
