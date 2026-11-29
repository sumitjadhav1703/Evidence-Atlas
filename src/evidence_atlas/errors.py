"""Structured problems safe to return from the command line."""

import errno


class Problem(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        next_action: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.next_action = next_action
        self.retryable = retryable

    def as_dict(self) -> dict[str, str | bool]:
        return {
            "code": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "next_action": self.next_action,
        }


def filesystem_problem(exc: OSError) -> Problem:
    if exc.errno == errno.ENOSPC:
        return Problem(
            "DISK_FULL", str(exc), "Free disk space and retry.", retryable=True
        )
    if exc.errno == errno.ENAMETOOLONG or getattr(exc, "winerror", None) == 206:
        return Problem("PATH_TOO_LONG", str(exc), "Use a shorter path in your profile.")
    if exc.errno == errno.EROFS:
        return Problem(
            "READ_ONLY_FILESYSTEM",
            str(exc),
            "The folder is on a read-only volume. Choose a writable location and retry.",
        )
    # EACCES and EPERM arrive as PermissionError.
    if isinstance(exc, PermissionError):
        return Problem(
            "PATH_UNAVAILABLE",
            str(exc),
            "Check write permissions or close the program holding the file, then retry.",
            retryable=True,
        )
    return Problem("FILESYSTEM_ERROR", str(exc), "Check the profile path and retry.")
