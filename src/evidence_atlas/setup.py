"""Install bundled skills into the current user's agent directories."""

import json
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from platformdirs import PlatformDirs
from pydantic import Field, StringConstraints, ValidationError

from .errors import Problem
from .models import Record
from .pack import json_bytes
from .storage import atomic_write, directory_path, file_exists

_APP = "evidence-atlas"
_SKILLS = (_APP, "eatlas-research")
_AGENT_ROOTS = (
    ("claude", ("claude",), Path(".claude"), Path(".claude/skills")),
    ("codex", ("codex",), Path(".codex"), Path(".agents/skills")),
    ("cursor", ("cursor", "cursor-agent"), Path(".cursor"), Path(".cursor/skills")),
    ("gemini", ("gemini",), Path(".gemini"), Path(".gemini/skills")),
    ("copilot", ("copilot",), Path(".copilot"), Path(".copilot/skills")),
    (
        "opencode",
        ("opencode",),
        Path(".config/opencode"),
        Path(".config/opencode/skills"),
    ),
)
_DEFAULT_AGENTS = {"claude", "codex"}
_CONFIG = {"schema_version": 1}
_STATE_NEXT = "Run eatlas doctor --fix, then retry."


@dataclass(frozen=True, slots=True)
class Profile:
    home: Path
    data: Path
    cache: Path
    config: Path

    @classmethod
    def current(cls) -> "Profile":
        home = directory_path(Path.home())
        dirs = PlatformDirs(_APP, appauthor=False, roaming=False)
        return cls(
            home,
            *(
                in_home(home, path)
                for path in (
                    dirs.user_data_path,
                    dirs.user_cache_path,
                    dirs.user_config_path,
                )
            ),
        )

    @property
    def manifest(self) -> Path:
        return self.data / "install-manifest.json"

    @property
    def lock(self) -> Path:
        return self.data / "install.lock"

    @property
    def config_file(self) -> Path:
        return self.config / "config.json"

    @property
    def runs(self) -> Path:
        return self.data / "runs"

    @property
    def quarantine(self) -> Path:
        return self.data / "quarantine"

    def managed_dirs(self) -> tuple[Path, ...]:
        return tuple(
            dict.fromkeys(
                (self.data, self.cache, self.config, self.runs, self.quarantine)
            )
        )

    def paths(self) -> dict[str, str]:
        return {
            name: str(getattr(self, name))
            for name in (
                "home",
                "data",
                "cache",
                "config",
                "runs",
                "quarantine",
                "manifest",
                "config_file",
            )
        }


def in_home(home: Path, path: Path) -> Path:
    path = directory_path(path)
    if not path.is_relative_to(home) or path == home:
        raise Problem(
            "UNSAFE_PATH",
            f"Path is outside the current profile: {path}",
            "Point the platform state directory to this user's home.",
        )
    return path


def ensure_private(path: Path) -> None:
    directory_path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory_path(path)
    if os.name != "nt" and stat.S_IMODE(path.stat().st_mode) != 0o700:
        path.chmod(0o700)


def read_file(path: Path) -> bytes | None:
    directory_path(path.parent)
    return path.read_bytes() if file_exists(path) else None


class Ownership(Record):
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    created: bool


class InstallManifest(Record):
    schema_version: Literal[1] = 1
    tool_version: str = Field(min_length=1)
    files: dict[str, Ownership] = Field(default_factory=dict)


def read_manifest(profile: Profile) -> InstallManifest:
    raw = read_file(profile.manifest)
    if raw is None:
        return InstallManifest(tool_version=version(_APP))
    try:
        return InstallManifest.model_validate_json(raw)
    except ValidationError as exc:
        raise Problem(
            "ENV_STATE_CORRUPT",
            "The install ownership manifest is invalid.",
            _STATE_NEXT,
        ) from exc


def save_manifest(profile: Profile, manifest: InstallManifest) -> None:
    atomic_write(profile.manifest, json_bytes(manifest.model_dump()))


@contextmanager
def install_lock(profile: Profile) -> Iterator[None]:
    ensure_private(profile.data)
    if not file_exists(profile.lock):
        try:
            with profile.lock.open("xb") as stream:
                stream.write(b"\0")
        except FileExistsError:
            pass
    file_exists(profile.lock)
    with profile.lock.open("r+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Problem(
                "INSTALL_BUSY",
                "Evidence Atlas setup or repair is already in progress.",
                "Wait for the other command to finish, then retry.",
                retryable=True,
            ) from exc
        yield


def uv_problem() -> Problem | None:
    if shutil.which("uv"):
        return None
    command = (
        'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
        if os.name == "nt"
        else "curl -LsSf https://astral.sh/uv/install.sh | sh"
    )
    return Problem("UV_MISSING", "uv was not found on PATH.", command)


def bundle_files() -> dict[Path, bytes]:
    module = Path(__file__).parent
    packaged = module / "_bundled_skill"
    # Installers may hardlink wheel assets to their cache. Only this read-only
    # bundle can share an inode. Profile destinations still use strict checks.
    from_wheel = packaged.exists() or packaged.is_symlink()
    tree = packaged if from_wheel else (module.parents[1] / "plugins" / _APP / "skills")
    tree = directory_path(tree)
    assets = {}
    for skill in _SKILLS:
        directory = directory_path(tree / skill)
        if not file_exists(directory / "SKILL.md", allow_hardlinks=from_wheel):
            raise Problem(
                "BUNDLE_MISSING",
                f"The bundled {skill} skill is missing.",
                "Reinstall Evidence Atlas from its official wheel.",
            )
        for source in sorted(directory.rglob("*")):
            if source.is_dir():
                directory_path(source)
                continue
            directory_path(source.parent)
            if file_exists(source, allow_hardlinks=from_wheel):
                assets[source.relative_to(tree)] = source.read_bytes()
    return assets


def detect_agents(profile: Profile) -> list[dict[str, str | bool]]:
    return [
        {
            "id": name,
            "detected": (profile.home / config).is_dir()
            or any(shutil.which(binary) for binary in binaries),
            "path": str(profile.home / target),
        }
        for name, binaries, config, target in _AGENT_ROOTS
    ]


def allowed_files(
    profile: Profile, assets: dict[Path, bytes]
) -> dict[str, tuple[Path, bytes]]:
    return {
        (root / asset).as_posix(): (profile.home / root / asset, data)
        for _, _, _, root in _AGENT_ROOTS
        for asset, data in assets.items()
    }


def backup(profile: Profile, path: Path, data: bytes, *, write: bool) -> Path:
    relative = path.relative_to(profile.home)
    saved = profile.data / "backups" / relative
    saved = saved.with_name(f"{saved.name}.{sha256(data).hexdigest()[:16]}.bak")
    current = read_file(saved)
    if current is not None and current != data:
        raise Problem(
            "BACKUP_EXISTS",
            f"The backup path is already occupied: {saved}",
            "Move the conflicting backup and retry.",
        )
    if write and current is None:
        saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write(saved, data)
    return saved


def _change(path: Path, action: str) -> dict[str, str]:
    return {"path": str(path), "action": action}


def _setup_changes(
    profile: Profile,
    agents: list,
    assets: dict[Path, bytes],
    manifest: InstallManifest,
    *,
    write: bool,
    yes: bool,
) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    modifications: list[tuple[Path, str, bytes, bytes | None]] = []
    directories = set(profile.managed_dirs())
    for agent in agents:
        if not agent["detected"] and agent["id"] not in _DEFAULT_AGENTS:
            continue
        root = in_home(profile.home, Path(agent["path"]))
        for relative, data in assets.items():
            path = root / relative
            directory_path(path.parent)
            current = read_file(path)
            key = path.relative_to(profile.home).as_posix()
            expected = manifest.files.get(key)
            if current == data:
                if yes and expected is None:
                    modifications.append((path, "adopt", data, current))
                else:
                    changes.append(_change(path, "unchanged"))
                continue
            if current is not None and (
                expected is None or sha256(current).hexdigest() != expected.sha256
            ):
                if not yes:
                    raise Problem(
                        "SKILL_CONFLICT",
                        f"Existing skill file has local edits: {path}",
                        "Review the file and rerun eatlas setup --yes to back it up and update it.",
                    )
                saved = backup(profile, path, current, write=False)
                modifications.append((saved, "backup", current, None))
                directories.add(saved.parent)
            modifications.append(
                (path, "create" if current is None else "update", data, current)
            )
            directories.add(path.parent)

    if read_file(profile.config_file) is None:
        modifications.insert(
            0, (profile.config_file, "initialize", json_bytes(_CONFIG), None)
        )
    manifest_exists = file_exists(profile.manifest)
    if not manifest_exists:
        changes.append(_change(profile.manifest, "create"))
    elif any(
        action in {"create", "update", "adopt"} for _, action, _, _ in modifications
    ):
        changes.append(_change(profile.manifest, "update"))
    if not file_exists(profile.lock):
        changes.append(_change(profile.lock, "create"))
    missing = {
        ancestor
        for path in directories
        for ancestor in (path, *path.parents)
        if ancestor != profile.home
        and ancestor.is_relative_to(profile.home)
        and not ancestor.is_dir()
    }
    changes += [
        _change(path, "mkdir")
        for path in sorted(missing, key=lambda path: (len(path.parts), path))
    ]
    changes += [_change(path, action) for path, action, _, _ in modifications]
    if not write:
        return changes

    for path in profile.managed_dirs():
        ensure_private(path)
    if not manifest_exists:
        save_manifest(profile, manifest)
    for path, action, data, previous in modifications:
        directory_path(path.parent)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if action == "backup":
            if read_file(path) is None:
                atomic_write(path, data)
            continue
        if action == "initialize":
            atomic_write(path, data)
            continue
        if read_file(path) != previous:
            raise Problem(
                "SKILL_CONFLICT",
                f"Skill changed during installation: {path}",
                "Review the current file, then rerun setup.",
                retryable=True,
            )
        key = path.relative_to(profile.home).as_posix()
        ownership = manifest.files.get(key)
        manifest.files[key] = Ownership(
            sha256=sha256(data).hexdigest(),
            created=ownership.created if ownership is not None else previous is None,
        )
        manifest.tool_version = version(_APP)
        save_manifest(profile, manifest)
        if action != "adopt":
            atomic_write(path, data)
    return changes


def _uninstall(profile: Profile, assets: dict[Path, bytes]) -> list[dict[str, str]]:
    if read_file(profile.manifest) is None:
        return []
    allowed = allowed_files(profile, assets)
    with install_lock(profile):
        manifest = read_manifest(profile)
        changes = []
        for key, ownership in tuple(manifest.files.items()):
            if key not in allowed:
                raise Problem(
                    "ENV_STATE_CORRUPT",
                    "Install manifest references an unknown skill file.",
                    _STATE_NEXT,
                )
            path, _ = allowed[key]
            current = read_file(path)
            if (
                ownership.created
                and current is not None
                and sha256(current).hexdigest() == ownership.sha256
            ):
                path.unlink()
                changes.append(_change(path, "remove"))
            elif current is not None:
                changes.append(_change(path, "preserve"))
            del manifest.files[key]
            save_manifest(profile, manifest)
        return changes


def _demo(profile: Profile) -> dict[str, str]:
    source = Path(__file__).with_name("_demo.txt")
    with TemporaryDirectory(dir=profile.cache, prefix="demo-") as scratch:
        path = Path(scratch)
        pack = path / "run"
        report = path / "report.md"
        quote = source.read_text(encoding="utf-8").strip()
        report.write_bytes(f'"{quote}" [S1#B1]\n'.encode())
        for command, field, expected in (
            (("capture", str(source), "--out", str(pack), "--json"), "outcome", "ok"),
            (
                ("check", str(report), "--run", str(pack), "--json"),
                "status",
                "verified",
            ),
        ):
            problem = Problem(
                "DEMO_FAILED",
                f"Offline demo did not complete {command[0]}.",
                "Run eatlas doctor --json to inspect the current profile.",
            )
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "evidence_atlas", *command],
                    cwd=path,
                    capture_output=True,
                    check=True,
                    timeout=30,
                )
                payload = json.loads(result.stdout)
            except (subprocess.SubprocessError, ValueError) as exc:
                raise problem from exc
            if not isinstance(payload, dict) or payload.get(field) != expected:
                raise problem
    return {"capture": "ok", "check": "verified"}


def setup_profile(*, dry_run: bool, yes: bool, uninstall: bool) -> dict:
    profile = Profile.current()
    if not uninstall and (problem := uv_problem()) is not None:
        raise problem
    agents = detect_agents(profile)
    assets = bundle_files()
    if uninstall:
        changes = _uninstall(profile, assets)
    elif dry_run:
        changes = _setup_changes(
            profile, agents, assets, read_manifest(profile), write=False, yes=True
        )
    else:
        # Detect conflicts before creating any state for an unapproved overwrite.
        _setup_changes(
            profile, agents, assets, read_manifest(profile), write=False, yes=yes
        )
        with install_lock(profile):
            changes = _setup_changes(
                profile, agents, assets, read_manifest(profile), write=True, yes=yes
            )
    return {
        "status": "dry_run" if dry_run else "uninstalled" if uninstall else "ok",
        "agents": agents,
        "changes": changes,
        "demo": None if dry_run or uninstall else _demo(profile),
        "next_action": "Run eatlas doctor --json to inspect this profile.",
    }
