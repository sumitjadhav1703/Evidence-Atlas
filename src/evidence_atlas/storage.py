"""Contained run paths and portable atomic writes."""

import errno
import os
import secrets
import stat
import tempfile
import time
from pathlib import Path


class OutputExists(ValueError):
    """A destination reserved for a new run is already occupied."""


class UnsafePath(ValueError):
    """A link, junction, hard link or unexpected entry sits where a plain one must."""


# Windows reparse tags with this bit redirect a path (symlinks, junctions).
# Others, such as OneDrive cloud placeholders or deduplicated files, do not.
_NAME_SURROGATE = 0x20000000
_MAX_LINKS = 40
_TEMP_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789_"
# A directory fsync that the platform or file system does not support.
_FSYNC_UNSUPPORTED = {
    errno.EINVAL,
    errno.ENOTSUP,
    getattr(errno, "EOPNOTSUPP", errno.ENOTSUP),
    errno.EBADF,
    errno.EISDIR,
}
# os.replace shares os.rename's dir_fd support, but only rename is listed.
_DIR_FD = os.name != "nt" and {os.open, os.rename, os.unlink, os.stat} <= set(
    os.supports_dir_fd
)


def _is_link(info: os.stat_result) -> bool:
    if stat.S_ISLNK(info.st_mode):
        return True
    if not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    tag = getattr(info, "st_reparse_tag", 0)
    # An unknown tag is treated as a link, so only known non-redirecting kinds pass.
    return not tag or bool(tag & _NAME_SURROGATE)


def is_link(path: Path) -> bool:
    """True for a symbolic link, junction or other path-redirecting reparse point."""
    try:
        return _is_link(path.lstat())
    except FileNotFoundError:
        return False


def _checked(
    info: os.stat_result, path: Path, *, directory: bool, allow_hardlinks: bool
) -> os.stat_result:
    if _is_link(info):
        raise UnsafePath(
            f"Symbolic links and reparse points are forbidden in run paths: {path}"
        )
    expected = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if not expected or (not directory and not allow_hardlinks and info.st_nlink != 1):
        raise UnsafePath(f"Unexpected filesystem entry in run path: {path}")
    return info


def _inspect(
    path: Path, *, directory: bool, allow_hardlinks: bool = False
) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return _checked(info, path, directory=directory, allow_hardlinks=allow_hardlinks)


def _homes() -> set[str]:
    home = os.path.abspath(os.path.expanduser("~"))
    return {os.path.normcase(home), os.path.normcase(os.path.realpath(home))}


def _within(entry: str, folder: str) -> bool:
    """True when ``entry`` is ``folder`` or inside it. Both are normcased."""
    folder = folder.rstrip("\\/")
    return entry == folder or entry.startswith(folder + os.sep)


def _above_home(path: Path) -> bool:
    """The home folder or one of its ancestors."""
    entry = os.path.normcase(str(path)).rstrip("\\/")
    return any(_within(home, entry) for home in _homes())


def _layout_link(path: Path) -> bool:
    """A link position that belongs to the operating system's layout.

    It is the home folder or one of its ancestors, so a strict ancestor of
    every state and skill root, which all sit inside the home folder. On POSIX
    it may also be an entry directly under the file system root outside the
    home folder, such as ``/tmp`` and ``/var`` on macOS or ``/home`` on Linux.
    Such an entry is a system folder: state and skill roots sit inside the
    home folder, and eatlas creates runs as new folders below it. A link
    anywhere else, which includes every link at or below a run, state or skill
    root, is refused whoever owns it: a process running as root owns every
    link it makes there.
    """
    if _above_home(path):
        return True
    if os.name == "nt" or path.parent != Path(path.anchor):
        return False
    entry = os.path.normcase(str(path))
    return not any(_within(entry, home) for home in _homes())


def _trusted_parent(path: Path, info: os.stat_result) -> bool:
    """A folder that only an administrator can change.

    On POSIX it is owned by root and not writable by its group or others. On
    Windows ownership is not modelled here; ``_trusted_link`` decides alone.
    """
    if os.name == "nt":
        return True
    return info.st_uid == 0 and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)


def _trusted_link(path: Path, info: os.stat_result) -> bool:
    """A link that belongs to the operating system's layout, not to a user.

    On POSIX the link is owned by root. On Windows it is the user's profile
    folder or one of its ancestors, for example a relocated ``C:\\Users``.
    """
    if os.name == "nt":
        return _above_home(path)
    return info.st_uid == 0


def _target(link: Path, folder: Path) -> tuple[str, ...]:
    if os.name == "nt":
        return Path(os.path.realpath(link)).parts
    target = Path(os.readlink(link))
    return target.parts if target.is_absolute() else (*folder.parts, *target.parts)


def _resolve(path: Path) -> Path:
    """Follow trusted links above the trusted root and refuse every other link.

    The walk goes from the file system root down. It stays trusted while each
    folder passes ``_trusted_parent``. A link is followed only while the walk
    is trusted, the link sits where ``_layout_link`` allows (at or above the
    home folder, or directly under the file system root), and the link passes
    ``_trusted_link``. The walk then restarts at the link's target, so the
    target's own ancestors are checked the same way. The first folder that a
    user (or anyone but an administrator) can change ends the trusted part for
    good. Every link at or below a run, state or skill root raises
    ``UnsafePath`` whoever owns it, so running as root changes nothing there.
    """
    parts = path.parts
    hops = 0
    while True:
        current = Path(parts[0])
        trusted = _trusted_parent(current, current.lstat())
        restart = None
        for index in range(1, len(parts)):
            name = parts[index]
            if name in {"", "."}:
                continue
            if name == "..":
                # current holds no links, so its lexical parent is its real parent.
                current = current.parent
                continue
            candidate = current / name
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                return Path(os.path.normpath(Path(current, *parts[index:])))
            if _is_link(info):
                if (
                    not (
                        trusted
                        and _layout_link(candidate)
                        and _trusted_link(candidate, info)
                    )
                    or hops >= _MAX_LINKS
                ):
                    raise UnsafePath(
                        "Symbolic links and reparse points are forbidden in run paths: "
                        f"{candidate}"
                    )
                hops += 1
                restart = (*_target(candidate, current), *parts[index + 1 :])
                break
            if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
                raise UnsafePath(
                    f"Unexpected filesystem entry in run path: {candidate}"
                )
            trusted = trusted and _trusted_parent(candidate, info)
            current = candidate
        if restart is None:
            return current
        parts = restart


def directory_path(path: Path, *, fresh: bool = False) -> Path:
    """Return the real, link-free form of a folder path, or raise ``UnsafePath``.

    Links that belong to the operating system above the trusted root are
    followed, for example ``/home -> /mnt/home`` on Linux, ``/tmp`` and
    ``/var`` on macOS, or a relocated profile folder on Windows. Any link a
    user could have made, and every link at or below a run, state or skill
    folder, is refused, even one owned by root. See ``_resolve`` for the
    exact rule. Windows reparse points that
    do not redirect the path, such as OneDrive placeholders, are not links.

    The path may not exist yet. With ``fresh=True`` it must not exist, and a
    link in its place counts as an existing entry.
    """
    path = Path(os.path.abspath(path))
    if fresh:
        parent = _resolve(path.parent)
        _inspect(parent, directory=True)
        path = parent / path.name
        if os.path.lexists(path):
            raise OutputExists(f"Output path already exists: {path}")
        return path
    path = _resolve(path)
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


def _sync_directory(directory: int) -> None:
    try:
        os.fsync(directory)
    except OSError as exc:
        if exc.errno not in _FSYNC_UNSUPPORTED:
            raise


def _temporary(directory: int) -> tuple[int, str]:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    for _ in range(100):
        name = ".eatlas-" + "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(8))
        try:
            return os.open(name, flags, 0o600, dir_fd=directory), name
        except FileExistsError:
            continue
    raise FileExistsError(errno.EEXIST, "No free temporary file name")


def _write_through_folder(parent: Path, name: str, data: bytes) -> bool:
    """Write, replace and fsync relative to one open folder handle (POSIX).

    False when the folder cannot be opened for reading, so the caller falls
    back to path-based writing.
    """
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        directory = os.open(parent, flags)
    except PermissionError:
        return False
    try:
        opened = os.fstat(directory)
        checked = directory_path(parent).lstat()
        if (opened.st_dev, opened.st_ino) != (checked.st_dev, checked.st_ino):
            raise UnsafePath(f"Folder changed while it was opened: {parent}")
        fd, staged = _temporary(directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                _checked(info, parent / name, directory=False, allow_hardlinks=False)
            os.replace(staged, name, src_dir_fd=directory, dst_dir_fd=directory)
            staged = None
            _sync_directory(directory)
        finally:
            if staged is not None:
                try:
                    os.unlink(staged, dir_fd=directory)
                except FileNotFoundError:
                    pass
    finally:
        os.close(directory)
    return True


def atomic_write(path: Path, data: bytes) -> None:
    """Replace path with data through a private temporary file in its folder.

    The folder is checked for links, then, on POSIX, opened once. Creating the
    temporary file, checking the target, the rename and the folder fsync all go
    through that handle, so a folder swapped for a link after the check cannot
    redirect the write. The rename replaces the target entry and never follows
    it: a link or hard link placed there after the check is replaced, and the
    file it pointed to is untouched. On Windows, which has no folder handles
    here, the folder and target are checked again just before the replace;
    that leaves a short check-then-replace window, open only to the same user.
    """
    parent = directory_path(path.parent)
    file_exists(parent / path.name)
    if _DIR_FD and _write_through_folder(parent, path.name, data):
        return
    fd, name = tempfile.mkstemp(dir=parent, prefix=".eatlas-")
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        directory_path(parent)
        file_exists(parent / path.name)
        replace_path(staged, parent / path.name)
    finally:
        staged.unlink(missing_ok=True)
