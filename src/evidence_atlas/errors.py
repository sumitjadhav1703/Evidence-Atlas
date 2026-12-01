"""Structured problems safe to return from the command line."""

import errno


class Problem(Exception):
    """A failure with a stable code and a next action for the caller.

    ``exit_code`` is what the CLI exits with. Profile problems from setup,
    doctor and uninstall are environment failures (5).
    """

    exit_code = 5

    def __init__(
        self,
        code: str,
        message: str,
        next_action: str,
        *,
        retryable: bool = False,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.next_action = next_action
        self.retryable = retryable
        self.details = details or None

    def as_dict(self) -> dict:
        """The four stable keys, plus ``details`` only when there are any.

        Doctor checks embed this dict, so it keeps its original shape. The
        CLI error envelope always carries ``details`` (see ``envelope``).
        """
        result = {
            "code": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "next_action": self.next_action,
        }
        if self.details:
            result["details"] = self.details
        return result

    def envelope(self) -> dict:
        """The CLI error object: the four keys and ``details`` (null if none)."""
        return {
            "code": self.code,
            "message": str(self),
            "retryable": self.retryable,
            "next_action": self.next_action,
            "details": self.details,
        }


class InputProblem(Problem, ValueError):
    """A problem with the arguments or input of one command (exit 2)."""

    exit_code = 2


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
