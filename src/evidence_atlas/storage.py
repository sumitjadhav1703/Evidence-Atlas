"""Contained run paths and portable atomic writes."""

import os
import stat
import tempfile
import time
from pathlib import Path


class OutputExists(ValueError):
    """A destination reserved for a new run is already occupied."""


def _inspect(
    path: Path, *, directory: bool, allow_hardlinks: bool = False
) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    reparse = getattr(info, "st_file_attributes", 0) & getattr(
        stat,
        "FILE_ATTRIBUTE_REPARSE_POINT",
        0,
    )
    if stat.S_ISLNK(info.st_mode) or reparse:
        raise ValueError(
            f"Symbolic links and reparse points are forbidden in run paths: {path}"
        )
    expected = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if not expected or (not directory and not allow_hardlinks and info.st_nlink != 1):
        raise ValueError(f"Unexpected filesystem entry in run path: {path}")
    return info


def directory_path(path: Path, *, fresh: bool = False) -> Path:
    path = Path(os.path.abspath(path))
    if os.name == "posix" and path.parts[:2] in {("/", "tmp"), ("/", "var")}:
        alias = Path(*path.parts[:2])
        private_alias = Path("/private") / alias.name
        if alias.is_symlink() and alias.resolve() == private_alias:
            path = private_alias.joinpath(*path.parts[2:])
    for ancestor in reversed(path.parents):
        _inspect(ancestor, directory=True)
    if fresh:
        try:
            path.lstat()
        except FileNotFoundError:
            return path
        raise OutputExists(f"Output path already exists: {path}")
    _inspect(path, directory=True)
    return path


def file_exists(path: Path, *, allow_hardlinks: bool = False) -> bool:
    return _inspect(path, directory=False, allow_hardlinks=allow_hardlinks) is not None


def replace_path(staged: Path, target: Path) -> None:
    for delay in (0.05, 0.1, 0.2, 0.4, None):
        try:
            os.replace(staged, target)
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def atomic_write(path: Path, data: bytes) -> None:
    directory_path(path.parent)
    file_exists(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".eatlas-")
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        directory_path(path.parent)
        file_exists(path)
        replace_path(staged, path)
    finally:
        staged.unlink(missing_ok=True)
