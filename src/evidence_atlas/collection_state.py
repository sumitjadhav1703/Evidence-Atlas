"""Manage the private, crash-resumable staging directory of a collection."""

import errno
import hashlib
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .pack import json_bytes
from .storage import atomic_write, directory_path, file_exists, replace_path


def stage_path(run: Path) -> Path:
    key = hashlib.sha256(os.fsencode(os.path.normcase(run.name))).hexdigest()[:24]
    return run.parent / f".eatlas-collect-{key}"


def initialize(stage: Path, state: object) -> None:
    directory_path(stage, fresh=True)
    stage.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=stage.parent, prefix=".eatlas-init-") as temporary:
        prepared = Path(temporary) / "collection"
        prepared.mkdir(mode=0o700)
        (prepared / "observations").mkdir(mode=0o700)
        atomic_write(prepared / "lock", b"\0")
        atomic_write(prepared / "run.json", json_bytes(state))
        directory_path(stage, fresh=True)
        try:
            replace_path(prepared, stage)
        except OSError:
            directory_path(stage, fresh=True)
            raise


@contextmanager
def locked(stage: Path) -> Iterator[None]:
    directory_path(stage)
    lockfile = stage / "lock"
    if not file_exists(lockfile):
        raise ValueError("Collection staging has no lock file")
    with lockfile.open("r+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise ValueError("This collection is already in progress") from exc
            raise
        yield


def clean_stage(stage: Path) -> None:
    # The complete pack is already durable. A transient failure to remove the
    # staging directory can be reconciled on a subsequent resume.
    shutil.rmtree(stage, ignore_errors=True)
