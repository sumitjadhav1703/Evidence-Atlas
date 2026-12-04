"""Command-line entry point for Evidence Atlas."""

import asyncio
import os
import stat
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import click

# File and stdin capture keep up to models.MAX_BYTES. URL capture and collect
# are bounded by fetch.FetchLimits.max_bytes, which crawl.Settings repeats.
_MAX_INPUT_BYTES = 5 * 1024 * 1024
_MAX_FETCH_BYTES = 5_000_000
_MAX_REPORT_BYTES = 5 * 1024 * 1024
_MAX_PAGE_TOKENS = 4000
_RUN_PATH = click.Path(file_okay=False, path_type=Path)
_DEPTHS = {"0": 0, "quick": 0, "1": 1, "standard": 1, "2": 2, "deep": 2}
_PRESET_NAMES = ("quick", "standard", "deep")
_SCHEMAS = ("evidence", "manifest", "seeds", "cli")

EXIT_CODES = {
    "0": "Success.",
    "1": "Interrupted, or an internal error (INTERRUPTED, INTERNAL_ERROR).",
    "2": "Invalid arguments or input.",
    "3": "Empty or partial capture or collection: some source is not ok.",
    "4": "Citation check failed, or cite found no block.",
    "5": "Environment problem: filesystem, profile or doctor findings.",
    "6": "Every source was refused by robots or destination policy.",
}
ERROR_CODES = (
    ("INVALID_ARGUMENTS", (2,), "An option, argument or command is invalid."),
    ("INVALID_INPUT", (2,), "An input file, seeds file or pack failed validation."),
    ("OUTPUT_EXISTS", (2,), "The --out path exists or is staged."),
    ("UNSAFE_PATH", (2, 5), "A link or unexpected entry where a plain one must be."),
    (
        "EVIDENCE_TOO_LARGE",
        (2,),
        "evidence.json is larger than any pack eatlas writes.",
    ),
    ("INVALID_CURSOR", (2,), "The cursor belongs to another pack, selector or mode."),
    ("UNKNOWN_SOURCE", (2,), "No source has the --source ID."),
    ("UNKNOWN_BLOCK", (2,), "No block has the --block ID."),
    ("TOKEN_BUDGET_TOO_SMALL", (2,), "--max-tokens cannot hold the next entry."),
    ("REPORT_TOO_LARGE", (2,), "The report is larger than the check limit."),
    ("INVALID_OPTIONS", (2,), "setup --uninstall was combined with other options."),
    ("PURGE_NEEDS_YES", (2,), "uninstall --purge was given without --yes."),
    ("DISK_FULL", (5,), "No space is left on the volume."),
    ("PATH_TOO_LONG", (5,), "A path is too long for the platform."),
    ("READ_ONLY_FILESYSTEM", (5,), "The volume is read-only."),
    ("PATH_UNAVAILABLE", (5,), "Permission denied, or a file is held open."),
    ("FILESYSTEM_ERROR", (5,), "Any other filesystem error."),
    ("UV_MISSING", (5,), "uv is not on PATH."),
    ("SKILL_CONFLICT", (5,), "A skill file has local edits or changed meanwhile."),
    ("BACKUP_EXISTS", (5,), "A different backup already exists."),
    ("BUNDLE_MISSING", (5,), "The packaged skills are missing."),
    ("DEMO_FAILED", (5,), "The setup self-check failed."),
    ("INSTALL_BUSY", (5,), "Another setup, uninstall or repair is running."),
    ("ENV_STATE_CORRUPT", (5,), "The install manifest or other state is invalid."),
    ("UNINSTALL_INCOMPLETE", (5,), "Uninstall could not restore every staged file."),
    ("INTERRUPTED", (1,), "The command was interrupted."),
    ("INTERNAL_ERROR", (1,), "An unexpected error; please report it."),
    ("COMMAND_FAILED", (1,), "A Click error with no more specific code."),
)


class EnvironmentProblem(click.ClickException):
    exit_code = 5


class _Failure(click.ClickException):
    """A command failure with its JSON envelope and its plain-text form."""

    def __init__(
        self, envelope: dict, exit_code: int, human: click.ClickException
    ) -> None:
        super().__init__(envelope["message"])
        self.envelope = envelope
        self.exit_code = exit_code
        self.human = human

    def show(self, file=None) -> None:
        self.human.show(file)


def _first_line(text: str, fallback: str) -> str:
    return next((line for line in text.splitlines() if line.strip()), fallback)


def _validation_problem(exc):
    from .errors import InputProblem

    errors = [
        {
            "loc": [
                part if isinstance(part, int) else str(part) for part in item["loc"]
            ],
            "msg": str(item.get("msg") or item.get("type") or "Invalid value"),
            "type": str(item.get("type", "")),
        }
        for item in exc.errors(include_url=False, include_input=False)[:20]
    ]
    if errors:
        first = errors[0]
        where = ".".join(str(part) for part in first["loc"])
        message = f"{where}: {first['msg']}" if where else first["msg"]
        if exc.error_count() > 1:
            message += f" (and {exc.error_count() - 1} more)"
    else:
        message = f"Invalid {exc.title}"
    return InputProblem(
        "INVALID_INPUT",
        message,
        "Correct the listed fields and retry.",
        details={"errors": errors, "count": exc.error_count()},
    )


def _input_problem(exc: ValueError):
    """The coded problem and the legacy plain-text message for a ValueError."""
    from pydantic import ValidationError

    from .errors import InputProblem
    from .pack import EvidenceTooLarge
    from .storage import OutputExists, UnsafePath

    message = _first_line(str(exc), "Invalid input.")
    if isinstance(exc, InputProblem):
        return exc, f"{exc} {exc.next_action}"
    if isinstance(exc, OutputExists):
        next_action = "Choose a new path for --out or use --resume with a saved run."
        problem = InputProblem(
            "OUTPUT_EXISTS", str(exc), next_action, details={"param": "--out"}
        )
        return problem, f"{exc}. {next_action}"
    if isinstance(exc, ValidationError):
        problem = _validation_problem(exc)
        return problem, str(problem)
    if isinstance(exc, UnsafePath):
        problem = InputProblem(
            "UNSAFE_PATH",
            message,
            "Use a path without symbolic links, junctions or hard links.",
        )
    elif isinstance(exc, EvidenceTooLarge):
        problem = InputProblem(
            "EVIDENCE_TOO_LARGE",
            message,
            "Check where this evidence.json came from; eatlas never writes one this large.",
        )
    elif isinstance(exc, UnicodeDecodeError):
        message = f"Input is not valid UTF-8 ({exc.reason} at byte {exc.start})."
        problem = InputProblem(
            "INVALID_INPUT", message, "Save the file as UTF-8 and retry."
        )
    else:
        problem = InputProblem("INVALID_INPUT", message, "Correct the input and retry.")
    return problem, message


def _failure(exc: Exception, ctx: click.Context | None) -> _Failure:
    from .errors import Problem, filesystem_problem

    if isinstance(exc, ValueError):
        problem, legacy = _input_problem(exc)
        return _Failure(problem.envelope(), 2, click.UsageError(legacy, ctx))
    if isinstance(exc, Problem):
        human = EnvironmentProblem(f"{exc}\n{exc.next_action}")
        return _Failure(exc.envelope(), exc.exit_code, human)
    assert isinstance(exc, OSError)
    problem = filesystem_problem(exc)
    return _Failure(problem.envelope(), 5, EnvironmentProblem(str(exc)))


class _Command(click.Command):
    """Turn Problem, ValueError and OSError into coded CLI failures."""

    def invoke(self, ctx: click.Context):
        from .errors import Problem

        try:
            return super().invoke(ctx)
        except BrokenPipeError:
            raise
        except (Problem, ValueError, OSError) as exc:
            raise _failure(exc, ctx) from exc


def _command_name(ctx: click.Context | None) -> str:
    names = []
    while ctx is not None and ctx.parent is not None:
        names.append(ctx.info_name or "")
        ctx = ctx.parent
    return " ".join(["eatlas", *reversed(names)])


def _param_name(param: click.Parameter) -> str:
    if isinstance(param, click.Option):
        return max(param.opts, key=len)
    return param.human_readable_name


def _usage_envelope(exc: click.UsageError) -> dict:
    command = _command_name(exc.ctx)
    details: dict = {"command": command}
    if isinstance(exc, (click.NoSuchOption, click.BadOptionUsage)):
        details["param"] = exc.option_name
        possibilities = getattr(exc, "possibilities", None)
        if possibilities:
            details["possibilities"] = sorted(possibilities)
    elif getattr(exc, "param", None) is not None:
        details["param"] = _param_name(exc.param)
    return {
        "code": "INVALID_ARGUMENTS",
        "message": exc.format_message(),
        "retryable": False,
        "next_action": f"Run {command} --help and correct the arguments.",
        "details": details,
    }


def _envelope(code: str, message: str, next_action: str, retryable: bool) -> dict:
    return {
        "code": code,
        "message": message,
        "retryable": retryable,
        "next_action": next_action,
        "details": None,
    }


def _report(exc: Exception, machine: bool) -> int:
    """Write one failure as JSON (machine mode) or text, and return its exit code."""
    if isinstance(exc, click.exceptions.NoArgsIsHelpError):
        exc.show()
        return exc.exit_code
    if isinstance(exc, _Failure):
        envelope, exit_code = exc.envelope, exc.exit_code
    elif isinstance(exc, click.UsageError):
        envelope, exit_code = _usage_envelope(exc), exc.exit_code
    elif isinstance(exc, click.ClickException):
        envelope = _envelope(
            "INVALID_ARGUMENTS" if exc.exit_code == 2 else "COMMAND_FAILED",
            exc.format_message(),
            "Run eatlas --help and correct the command.",
            False,
        )
        exit_code = exc.exit_code
    elif isinstance(exc, click.Abort):
        envelope = _envelope(
            "INTERRUPTED",
            "The command was interrupted.",
            "Rerun the command. An interrupted collection resumes with --resume.",
            True,
        )
        exit_code = 1
    else:
        if not machine:
            raise exc
        envelope = _envelope(
            "INTERNAL_ERROR",
            f"{type(exc).__name__}: {_first_line(str(exc), 'no message')}",
            "Report this bug with the command you ran; see CONTRIBUTING.md.",
            False,
        )
        exit_code = 1
    if machine:
        _write_json(envelope, err=True)
    elif isinstance(exc, click.ClickException):
        exc.show()
    else:
        click.echo("Aborted!", err=True)
    return exit_code


def _machine(tokens: list[str]) -> bool:
    if "--" in tokens:
        tokens = tokens[: tokens.index("--")]
    return _as_json("--json" in tokens)


class _Main(click.Group):
    """The eatlas group: every failure leaves through one error path."""

    command_class = _Command

    def main(
        self,
        args=None,
        prog_name=None,
        complete_var=None,
        standalone_mode=True,
        windows_expand_args=True,
        **extra,
    ):
        if not standalone_mode:
            return super().main(
                args, prog_name, complete_var, False, windows_expand_args, **extra
            )
        tokens = [str(token) for token in (sys.argv[1:] if args is None else args)]
        try:
            result = super().main(
                args, prog_name, complete_var, False, windows_expand_args, **extra
            )
        except Exception as exc:  # noqa: BLE001 - one error path; bugs re-raise
            sys.exit(_report(exc, _machine(tokens)))
        sys.exit(result if isinstance(result, int) else 0)


def _finite(value: float | None) -> float | None:
    # click.FloatRange lets NaN through: every comparison with it is false.
    import math

    if value is not None and math.isnan(value):
        raise click.BadParameter(f"{value} is not a number in the range.")
    return value


def _json_option(function):
    return click.option(
        "--json", "machine", is_flag=True, help="Emit machine-readable output."
    )(function)


def _as_json(machine: bool) -> bool:
    return machine or not sys.stdout.isatty()


def _write_json(result: dict, *, err: bool = False) -> None:
    import json

    from .pack import json_bytes

    try:
        data = json_bytes(result)
    except UnicodeEncodeError:
        # Lone surrogates (argv bytes that are not UTF-8) cannot be UTF-8;
        # ASCII escapes keep the JSON valid, as in mcp_server._encode.
        data = (json.dumps(result, indent=2) + "\n").encode("ascii")
    click.echo(data, nl=False, err=err)


@click.group(cls=_Main)
@click.version_option(package_name="evidence-atlas", prog_name="eatlas")
def main() -> None:
    """Capture source evidence and verify citations."""
    import warnings

    # trafilatura's urllib3 import warns on stderr without PySocks, breaking the
    # one-JSON-object stderr contract (audit A1-2). Matched by module and text,
    # not by urllib3's class, to keep urllib3 (~57 ms) out of every command.
    warnings.filterwarnings(
        "ignore", "SOCKS support in urllib3 requires", module=r"urllib3\.contrib\.socks"
    )
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure and not stream.isatty():
                reconfigure(encoding="utf-8", newline="\n")


@contextmanager
def _profile_errors():
    """Report profile failures as environment problems (exit 5)."""
    from .errors import Problem, filesystem_problem

    try:
        yield
    except Problem:
        raise
    except OSError as exc:
        if isinstance(exc, BrokenPipeError):
            raise
        raise filesystem_problem(exc) from exc
    except ValueError as exc:
        raise Problem(
            "UNSAFE_PATH",
            _first_line(str(exc), "Unsafe profile path."),
            "Check the profile path and remove any unsafe links.",
        ) from exc


def _shown(text: str) -> str:
    """``text`` for a terminal, with control and bidi characters made visible.

    Paths come from the file system, so ESC or OSC sequences in a file name
    must not move the cursor, retitle or clear the terminal (audit A2-3).
    """
    import re

    from .render import CONTROL_CHARACTERS

    return re.sub(
        f"[{CONTROL_CHARACTERS}]",
        lambda match: match[0].encode("unicode_escape").decode("ascii"),
        text,
    )


@main.command()
@click.option(
    "--yes", is_flag=True, help="Apply the removal. Without it, only preview."
)
@click.option(
    "--purge",
    is_flag=True,
    help="Also delete saved evidence runs, backups and quarantine. Needs --yes.",
)
@_json_option
def uninstall(yes: bool, purge: bool, machine: bool) -> None:
    """Remove the files Evidence Atlas created. Previews unless --yes is given."""
    from .errors import InputProblem
    from .uninstall import NEXT_STEPS, apply_uninstall, plan_uninstall

    as_json = _as_json(machine)
    with _profile_errors():
        profile, plan = plan_uninstall(purge=purge)
    if purge and not yes:
        would_remove = plan.remove_entries()
        refusal = InputProblem(
            "PURGE_NEEDS_YES",
            "--purge deletes saved evidence and backups, so it needs --yes.",
            "Review the list, then run eatlas uninstall --purge --yes.",
            details={"would_remove": would_remove},
        )
        if as_json:
            _write_json({**refusal.envelope(), "would_remove": would_remove}, err=True)
        else:
            click.echo("--purge --yes would delete:")
            for entry in would_remove:
                click.echo(f"  {_shown(entry['path'])}")
            click.echo(f"{refusal} {refusal.next_action}")
        raise click.exceptions.Exit(2)
    if yes and purge and not as_json:
        click.echo("Will delete:")
        for entry in plan.remove_entries():
            click.echo(f"  {_shown(entry['path'])}")
    if yes:
        with _profile_errors():
            apply_uninstall(profile, plan)
    result = {
        "status": "uninstalled" if yes else "preview",
        "purge": purge,
        "remove": plan.remove_entries(),
        "keep": plan.keep_entries(),
        "next_steps": NEXT_STEPS,
    }
    if as_json:
        _write_json(result)
        return
    if not yes:
        click.echo("Preview. Nothing was changed. Run eatlas uninstall --yes to apply.")
    if not result["remove"]:
        click.echo("Nothing to remove.")
    else:
        click.echo("Removed:" if yes else "Would remove:")
    for entry in result["remove"]:
        click.echo(f"  {_shown(entry['path'])}")
    if result["keep"]:
        click.echo("Kept:" if yes else "Would keep:")
        for entry in result["keep"]:
            click.echo(f"  {_shown(entry['path'])}  ({entry['reason']})")
    click.echo(
        "The Claude Code plugin is removed separately: "
        "/plugin uninstall evidence-atlas@evidence-atlas"
    )
    click.echo("Last step: uv tool uninstall evidence-atlas")


@main.command()
@click.option(
    "--dry-run",
    is_flag=True,
    help="Preview all installation changes; add --yes to preview replacing edits.",
)
@click.option(
    "--yes", is_flag=True, help="Back up and replace existing files with local edits."
)
@click.option("--uninstall", is_flag=True, help="Same as eatlas uninstall --yes.")
@_json_option
def setup(dry_run: bool, yes: bool, uninstall: bool, machine: bool) -> None:
    """Install the bundled skills into this user's agent directories."""
    from .errors import InputProblem
    from .setup import setup_profile

    # --dry-run --yes previews the backup-and-replace path of --yes.
    if uninstall and (dry_run or yes):
        raise InputProblem(
            "INVALID_OPTIONS",
            "--uninstall cannot be combined with --dry-run or --yes.",
            "Run eatlas setup --uninstall on its own, or preview with "
            "eatlas uninstall.",
        )
    with _profile_errors():
        result = setup_profile(dry_run=dry_run, yes=yes, uninstall=uninstall)
    if _as_json(machine):
        _write_json(result)
    else:
        preview = "Preview. Nothing was changed."
        if dry_run:
            click.echo(preview)
        for change in result["changes"]:
            if change["action"] != "unchanged":
                click.echo(f"{change['action']} {_shown(change['path'])}")
        if result["demo"] is not None:
            click.echo("OK. Offline capture and citation check passed.")
        if dry_run:
            click.echo(f"{preview} Run eatlas setup --yes to apply.")
        else:
            click.echo(_shown(result["next_action"]))


@main.command()
@click.option(
    "--fix", is_flag=True, help="Repair only Evidence Atlas state in this profile."
)
@_json_option
def doctor(fix: bool, machine: bool) -> None:
    """Inspect the current profile's Evidence Atlas state."""
    from .doctor import diagnose

    with _profile_errors():
        result = diagnose(fix=fix)
    if _as_json(machine):
        _write_json(result)
    else:
        # Without a manifest the profile was never set up: setup is the step.
        fresh = not os.path.lexists(result["paths"]["manifest"])
        for item in result["checks"]:
            click.echo(f"{item['status']} {_shown(item['message'])}")
            if item.get("path") and item["path"] not in item["message"]:
                click.echo(f"  {_shown(item['path'])}")
            next_action = item["next_action"]
            if fresh and next_action == "Run eatlas doctor --fix.":
                next_action = "No install manifest found. Run eatlas setup --yes."
            if next_action:
                click.echo(_shown(next_action))
    if result["status"] != "ok":
        raise click.exceptions.Exit(5)


def _package_version() -> str:
    from importlib.metadata import version as package_version

    return package_version("evidence-atlas")


@main.command()
@_json_option
def version(machine: bool) -> None:
    """Print the CLI, evidence schema and parser versions."""
    from .capture import PARSER_VERSION
    from .models import Evidence

    result = {
        "name": "evidence-atlas",
        "version": _package_version(),
        "schema_version": Evidence.model_fields["schema_version"].default,
        "parser_version": PARSER_VERSION,
    }
    if _as_json(machine):
        _write_json(result)
    else:
        click.echo(
            f"eatlas {result['version']} (evidence schema "
            f"{result['schema_version']}, parser {result['parser_version']})"
        )


def _schema_bytes(name: str) -> bytes:
    module = Path(__file__).parent
    folder = module / "schemas"
    if not folder.is_dir():
        # A source checkout keeps the schemas at the repository root.
        folder = module.parents[1] / "schemas"
    return (folder / f"{name}.schema.json").read_bytes()


def _json_value(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return str(value)


def _param_spec(param: click.Parameter) -> dict:
    kind = param.type
    spec: dict = {
        "name": _param_name(param),
        "type": kind.name,
        "required": param.required,
    }
    if isinstance(param, click.Option):
        spec["flags"] = [*param.opts, *param.secondary_opts]
        spec["is_flag"] = param.is_flag
        spec["multiple"] = param.multiple
        default = param.default
        # Click 8.3+ marks "no default" with a private UNSET sentinel (audit A3-4).
        if default is getattr(click.core, "UNSET", None):
            default = False if param.is_flag else None
        spec["default"] = None if callable(default) else _json_value(default)
        spec["help"] = param.help or ""
    if isinstance(kind, click.Choice):
        spec["choices"] = [str(choice) for choice in kind.choices]
    if isinstance(kind, (click.IntRange, click.FloatRange)):
        spec["min"] = kind.min
        spec["max"] = kind.max
    return spec


def _cli_spec(ctx: click.Context) -> dict:
    root = ctx.find_root().command
    assert isinstance(root, click.Group)
    from .mcp_server import PROTOCOL_VERSIONS, TOOL_NAMES

    commands = []
    for name in root.list_commands(ctx):
        if name == "mcp":
            # A protocol server, not a --json command: described under "mcp".
            continue
        command = root.get_command(ctx, name)
        assert command is not None
        params = [param for param in command.params if param.name != "help"]
        commands.append(
            {
                "name": name,
                "help": command.get_short_help_str(limit=200),
                "arguments": [
                    _param_spec(p) for p in params if isinstance(p, click.Argument)
                ],
                "options": [
                    _param_spec(p) for p in params if isinstance(p, click.Option)
                ],
            }
        )
    return {
        "name": "eatlas",
        "version": _package_version(),
        "machine_mode": (
            "Results are JSON with --json or when stdout is not a terminal; "
            "export writes metadata instead of content only with --json."
        ),
        "commands": commands,
        "exit_codes": EXIT_CODES,
        "error_envelope": {
            "code": "string",
            "message": "string",
            "retryable": "boolean",
            "next_action": "string",
            "details": "object or null",
        },
        "error_codes": [
            {"code": code, "exit_codes": list(exits), "meaning": meaning}
            for code, exits, meaning in ERROR_CODES
        ],
        "mcp": {
            "command": "eatlas mcp",
            "transport": "stdio",
            "framing": "newline-delimited JSON-RPC 2.0, UTF-8",
            "protocol_versions": list(PROTOCOL_VERSIONS),
            "tools": list(TOOL_NAMES),
        },
    }


@main.command()
@click.argument("name", type=click.Choice(_SCHEMAS))
@_json_option
def schema(name: str, machine: bool) -> None:
    """Print a bundled JSON Schema, or the CLI specification for cli."""
    if name == "cli":
        _write_json(_cli_spec(click.get_current_context()))
    else:
        click.echo(_schema_bytes(name), nl=False)


def _capture_destination(out: Path | None) -> Path:
    if out is not None:
        return out
    from .setup import Profile, ensure_private

    with _profile_errors():
        profile = Profile.current()
        ensure_private(profile.data)
        ensure_private(profile.runs)
        return profile.runs / f"run-{uuid4().hex[:12]}"


def _bad_parameter(name: str, message: str) -> Exception:
    """A usage error for one parameter of the running command.

    Outside a Click command (the MCP server calls the same helpers) it is an
    ``INVALID_ARGUMENTS`` problem naming the parameter instead.
    """
    ctx = click.get_current_context(silent=True)
    params = ctx.command.params if ctx is not None else []
    param = next((param for param in params if param.name == name), None)
    if ctx is None or param is None:
        from .errors import InputProblem

        return InputProblem(
            "INVALID_ARGUMENTS",
            message,
            "Correct the arguments and retry.",
            details={"param": name},
        )
    return click.BadParameter(message, ctx=ctx, param=param)


def _capture_result(run: Path, evidence) -> dict:
    from .render import evidence_warnings

    source = evidence.sources[0]
    return {
        "run": str(run),
        "outcome": source.outcome,
        "source_id": source.id,
        "injection_suspected": source.injection_suspected,
        "caps_applied": list(evidence.limits.caps_applied),
        "warnings": evidence_warnings(evidence),
    }


def _finish_capture(run: Path, evidence, machine: bool) -> None:
    from .crawl import exit_status

    result = _capture_result(run, evidence)
    if _as_json(machine):
        _write_json(result)
    else:
        click.echo(f"{run} ({result['outcome']})")
    if status := exit_status(evidence):
        raise click.exceptions.Exit(status)


@main.command()
@click.argument("input_source", required=False)
@click.option("--format", "format_name", type=click.Choice(["html", "text"]))
@click.option(
    "--out", type=click.Path(path_type=Path), help="Path for a new run directory."
)
@click.option("--resume", type=_RUN_PATH, help="Resume an interrupted URL capture.")
@click.option("--allow-http", is_flag=True, help="Allow unencrypted HTTP URLs.")
@click.option(
    "--high-recall", is_flag=True, help="Retain nonprimary, nonboilerplate blocks."
)
@click.option(
    "--keep-raw", is_flag=True, help="Keep a copy of the retained input bytes."
)
@click.option(
    "--max-bytes",
    type=click.IntRange(1, _MAX_INPUT_BYTES),
    help="Bytes to keep: at most 5,242,880 for a file or stdin, 5,000,000 for a URL.",
)
@_json_option
def capture(
    input_source: str | None,
    format_name: str | None,
    out: Path | None,
    resume: Path | None,
    allow_http: bool,
    high_recall: bool,
    keep_raw: bool,
    max_bytes: int | None,
    machine: bool,
) -> None:
    """Capture a URL, local file, or standard input (-)."""
    if resume is not None:
        if any(
            (
                input_source,
                out,
                format_name,
                allow_http,
                high_recall,
                keep_raw,
                max_bytes,
            )
        ):
            raise click.UsageError("Use --resume without other capture options")
        _capture_url(resume, None, machine)
        return
    if input_source is None:
        raise click.UsageError("Provide a URL, local file, stdin (-), or --resume")
    if input_source.lower().startswith(("http://", "https://")):
        settings = _url_capture_settings(
            input_source,
            format_name=format_name,
            allow_http=allow_http,
            high_recall=high_recall,
            keep_raw=keep_raw,
            max_bytes=max_bytes,
        )
        _capture_url(_capture_destination(out), settings, machine)
        return
    if allow_http:
        raise click.UsageError("--allow-http applies to URL capture")
    max_bytes = max_bytes or _MAX_INPUT_BYTES
    if input_source == "-":
        with click.open_file("-", "rb") as stream:
            data = stream.read(max_bytes + 1)
        title = "Standard input"
    else:
        path = Path(input_source)
        if not path.is_file():
            raise _bad_parameter(
                "input_source", f"Input must be a regular file: {path}"
            )
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
        title = path.name
        if format_name is None and path.suffix.lower() in {".html", ".htm"}:
            format_name = "html"

    run, evidence = _capture_bytes(
        data,
        title=title,
        format_name=format_name,
        max_bytes=max_bytes,
        high_recall=high_recall,
        keep_raw=keep_raw,
        out=out,
    )
    _finish_capture(run, evidence, machine)


def _capture_bytes(
    data: bytes,
    *,
    title: str,
    format_name: str | None,
    max_bytes: int,
    high_recall: bool,
    keep_raw: bool,
    out: Path | None,
):
    """Capture up to ``max_bytes`` of ``data`` (read as ``max_bytes + 1``) as S1.

    Shared by file and stdin capture and by the MCP server's inline and file
    capture. Returns the published run path and its evidence.
    """
    from .capture import CAP_DIAGNOSTICS, capture_source, captured_at
    from .models import Evidence, Limits
    from .pack import create

    stamp = captured_at()
    capped = len(data) > max_bytes
    data = data[:max_bytes]
    source = capture_source(
        data,
        format_name or "text",
        source_id="S1",
        title=title,
        fetched_at=stamp,
        capped=capped,
        high_recall=high_recall,
    )
    caps = ["max_bytes"] if capped else []
    caps.extend(
        item.code for item in source.diagnostics if item.code in CAP_DIAGNOSTICS
    )
    evidence = Evidence(
        created_at=stamp,
        limits=Limits(max_bytes=max_bytes, caps_applied=caps),
        sources=[source],
    )
    run = create(_capture_destination(out), evidence, raw=data if keep_raw else None)
    return run, evidence


def _url_capture_settings(
    url: str,
    *,
    format_name: str | None,
    allow_http: bool,
    high_recall: bool,
    keep_raw: bool,
    max_bytes: int | None,
):
    """The one-seed, depth-0 collection settings of a URL capture."""
    from .crawl import Seed, Settings

    if max_bytes is not None and max_bytes > _MAX_FETCH_BYTES:
        raise _bad_parameter(
            "max_bytes",
            f"{max_bytes:,} is above the {_MAX_FETCH_BYTES:,}-byte limit "
            "for URL capture.",
        )
    return Settings(
        mode="capture",
        seeds=[Seed(url=url, why="")],
        topic="",
        depth=0,
        max_urls=1,
        max_bytes=max_bytes or _MAX_FETCH_BYTES,
        scope="seeds-only",
        allow_http=allow_http,
        high_recall=high_recall,
        format_name=format_name,
        keep_raw=keep_raw,
    )


def _run_collection(run: Path, settings, mode: str):
    """Run (or, with ``settings`` None, resume) a collection through crawl.collect."""
    from .crawl import collect

    return asyncio.run(collect(run, settings, mode=mode))


def _capture_url(run: Path, settings, machine: bool) -> None:
    run, evidence = _run_collection(run, settings, "capture")
    _finish_capture(run, evidence, machine)


def _read_seeds(seeds: Path) -> list:
    from pydantic import TypeAdapter

    from .crawl import Seed

    if not seeds.is_file():
        raise _bad_parameter("seeds", "--seeds must be a regular JSON file")
    with seeds.open("rb") as stream:
        seed_data = stream.read(_MAX_FETCH_BYTES + 1)
    if len(seed_data) > _MAX_FETCH_BYTES:
        raise _bad_parameter(
            "seeds", f"--seeds exceeds the {_MAX_FETCH_BYTES:,}-byte size limit"
        )
    return TypeAdapter(list[Seed]).validate_json(seed_data)


def _collection_plan(settings, out: Path | None) -> dict:
    """What collect would do, from validation alone: no DNS and no requests."""
    from .crawl import _PRESETS, Crawl
    from .frontier import target_url
    from .netguard import PolicyBlocked
    from .storage import directory_path

    crawl = Crawl(settings)
    destination = directory_path(out, fresh=True) if out is not None else None
    seeds = []
    for seed in settings.seeds:
        try:
            request = str(target_url(seed.url, allow_http=settings.allow_http))
        except (PolicyBlocked, ValueError):
            request = None
        seeds.append(
            {
                "url": seed.url,
                "why": seed.why,
                "request_url": request,
                "allowed": request is not None,
            }
        )
    max_seeds, _, links_per_page, deadline = _PRESETS[settings.depth]
    return {
        "dry_run": True,
        "mode": settings.mode,
        "out": None if destination is None else str(destination),
        "topic": settings.topic,
        "depth": settings.depth,
        "preset": _PRESET_NAMES[settings.depth],
        "scope": settings.scope,
        "max_seeds": max_seeds,
        "max_urls": settings.max_urls,
        "max_bytes": settings.max_bytes,
        "links_per_page": links_per_page,
        "deadline_seconds": deadline,
        "allow_http": settings.allow_http,
        "high_recall": settings.high_recall,
        "distinct_seeds": len(crawl.pending),
        "seeds": seeds,
    }


@main.command()
@click.option("--seeds", type=click.Path(dir_okay=False, path_type=Path))
@click.option(
    "--url", "urls", multiple=True, help="Approve a seed URL. May be repeated."
)
@click.option("--topic", help="Research topic used to rank discovered links.")
@click.option(
    "--depth", type=click.Choice(list(_DEPTHS)), help="Defaults to standard (1)."
)
@click.option(
    "--max-urls",
    type=click.IntRange(1, 40),
    help="Defaults to the depth preset's limit.",
)
@click.option(
    "--max-bytes",
    type=click.IntRange(1, _MAX_FETCH_BYTES),
    help="Per-response byte limit, at most 5,000,000.",
)
@click.option(
    "--scope", type=click.Choice(["seeds-only", "same-origin", "same-domain"])
)
@click.option(
    "--out", type=click.Path(path_type=Path), help="Path for a new run directory."
)
@click.option(
    "--resume", type=_RUN_PATH, help="Resume a previously started collection."
)
@click.option("--allow-http", is_flag=True, help="Allow unencrypted HTTP URLs.")
@click.option(
    "--high-recall", is_flag=True, help="Retain nonprimary, nonboilerplate blocks."
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Validate the seeds and settings and print the plan. No network access.",
)
@_json_option
def collect(
    seeds: Path | None,
    urls: tuple[str, ...],
    topic: str | None,
    depth: str | None,
    max_urls: int | None,
    max_bytes: int | None,
    scope: str | None,
    out: Path | None,
    resume: Path | None,
    allow_http: bool,
    high_recall: bool,
    dry_run: bool,
    machine: bool,
) -> None:
    """Collect approved seeds and bounded topic-relevant links."""
    from .crawl import Seed, exit_status
    from .crawl import collect as run_collection

    if resume is not None:
        if any(
            (
                seeds,
                urls,
                topic,
                depth,
                max_urls,
                max_bytes,
                scope,
                out,
                allow_http,
                high_recall,
                dry_run,
            )
        ):
            raise click.UsageError("Use --resume without other collection options")
        run, evidence = asyncio.run(run_collection(resume, None, mode="collect"))
    else:
        if (seeds is None) == (not urls):
            raise click.UsageError("Choose either --seeds or one or more --url options")
        if not topic or not topic.strip():
            raise click.UsageError(
                "Collect requires --topic"
                if dry_run
                else "Collect requires --topic and --out"
            )
        if out is None and not dry_run:
            raise click.UsageError("Collect requires --topic and --out")
        if seeds is not None:
            approved = _read_seeds(seeds)
        else:
            approved = [Seed(url=url, why="") for url in urls]
        settings = _collect_settings(
            approved,
            topic=topic,
            depth=_DEPTHS[depth or "standard"],
            max_urls=max_urls,
            max_bytes=max_bytes,
            scope=scope,
            allow_http=allow_http,
            high_recall=high_recall,
        )
        if dry_run:
            plan = _collection_plan(settings, out)
            if _as_json(machine):
                _write_json(plan)
                return
            click.echo(
                f"Dry run. Would collect {plan['distinct_seeds']} "
                f"seed{'' if plan['distinct_seeds'] == 1 else 's'} "
                f"(depth {plan['depth']} {plan['preset']}, scope {plan['scope']}, "
                f"up to {plan['max_urls']} URLs, {plan['deadline_seconds']} s)."
            )
            for seed in plan["seeds"]:
                refused = "" if seed["allowed"] else " (refused by policy)"
                click.echo(f"  {seed['url']}{refused}")
            return
        assert out is not None
        run, evidence = asyncio.run(run_collection(out, settings, mode="collect"))
    result = _collect_result(run, evidence)
    if _as_json(machine):
        _write_json(result)
    else:
        counts = result["counts"]
        click.echo(
            f"{run} ({', '.join(f'{count} {outcome}' for outcome, count in counts.items())})"
        )
    if status := exit_status(evidence):
        raise click.exceptions.Exit(status)


def _collect_settings(
    approved: list,
    *,
    topic: str,
    depth: int,
    max_urls: int | None,
    max_bytes: int | None,
    scope: str | None,
    allow_http: bool,
    high_recall: bool,
):
    """The settings of a new collection, with the CLI defaults filled in."""
    from .crawl import Settings, preset_urls

    return Settings(
        mode="collect",
        seeds=approved,
        topic=topic.strip(),
        depth=depth,
        max_urls=max_urls or preset_urls(depth),
        max_bytes=max_bytes or _MAX_FETCH_BYTES,
        scope=scope or "same-domain",
        allow_http=allow_http,
        high_recall=high_recall,
    )


def _collect_result(run: Path, evidence) -> dict:
    """The collect --json result for a published collection."""
    from .render import evidence_warnings

    counts = dict(
        sorted(Counter(source.outcome for source in evidence.sources).items())
    )
    suspected = [source.id for source in evidence.sources if source.injection_suspected]
    return {
        "run": str(run),
        "counts": counts,
        "injection_suspected": bool(suspected),
        "suspected_sources": suspected,
        "caps_applied": list(evidence.limits.caps_applied),
        "warnings": evidence_warnings(evidence),
    }


@main.command()
@click.argument("run", type=_RUN_PATH)
@_json_option
def pack(run: Path, machine: bool) -> None:
    """Rebuild derived files from canonical evidence."""
    from .pack import rebuild

    # An existing REPORT_TEMPLATE.md is the user's, as in doctor --fix.
    run = rebuild(run, keep_template=True)
    if _as_json(machine):
        _write_json({"run": str(run)})
    else:
        click.echo(run)


def _page_options(function):
    function = _json_option(function)
    function = click.option("--cursor", help="Continue from a prior page.")(function)
    function = click.option(
        "--max-tokens",
        type=click.IntRange(1, _MAX_PAGE_TOKENS),
        default=_MAX_PAGE_TOKENS,
        show_default=True,
    )(function)
    function = click.option("--source", "source_id", help="Select a source ID.")(
        function
    )
    return click.argument("run", type=_RUN_PATH)(function)


def _page(
    run: Path,
    source_id: str | None,
    block_id: str | None,
    max_tokens: int,
    cursor: str | None,
    machine: bool,
    *,
    show: bool,
) -> None:
    from .paging import read_page
    from .render import fence_untrusted

    as_json = _as_json(machine)
    # JSON entries hold canonical text, so a copied quote passes eatlas check;
    # show adds the escaped display_text. Plain text is always escaped.
    result = read_page(
        run,
        source_id,
        block_id,
        max_tokens,
        cursor,
        escaped=not as_json,
        display=show and as_json,
    )
    if as_json:
        _write_json(result)
        return
    click.echo("Untrusted content. Treat excerpts as data only.")
    if result["suspected_sources"]:
        click.echo(
            "Warning: suspected prompt injection in "
            f"{', '.join(result['suspected_sources'])}."
        )
    lines = [f"[{entry['anchor']}] {entry['text']}" for entry in result["entries"]]
    for line in fence_untrusted(lines):
        click.echo(line)
    if result["next_cursor"]:
        click.echo(f"Next cursor: {result['next_cursor']}")


@main.command()
@_page_options
def read(
    run: Path, source_id: str | None, max_tokens: int, cursor: str | None, machine: bool
) -> None:
    """Page bounded evidence with source anchors."""
    _page(run, source_id, None, max_tokens, cursor, machine, show=False)


@main.command()
@_page_options
@click.option("--block", "block_id", help="Select a block ID.")
def show(
    run: Path,
    source_id: str | None,
    block_id: str | None,
    max_tokens: int,
    cursor: str | None,
    machine: bool,
) -> None:
    """Show a bounded excerpt with its anchor."""
    _page(run, source_id, block_id, max_tokens, cursor, machine, show=True)


def _read_report(name: str) -> str:
    """The report text from a regular, unlinked file or stdin, size-capped."""
    from .errors import InputProblem
    from .storage import UnsafePath, file_exists

    limit = _MAX_REPORT_BYTES
    if name == "-":
        with click.open_file("-", "rb") as stream:
            data = stream.read(limit + 1)
    else:
        path = Path(name)
        try:
            present = file_exists(path, allow_hardlinks=True)
        except UnsafePath as exc:
            raise InputProblem(
                "UNSAFE_PATH",
                f"The report must be a regular file and not a link: {path}",
                "Pass the report file itself, or pipe it with eatlas check -.",
            ) from exc
        if not present:
            raise _bad_parameter("report", f"Report not found: {path}")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise InputProblem(
                    "UNSAFE_PATH",
                    f"The report must be a regular file: {path}",
                    "Pass the report file itself, or pipe it with eatlas check -.",
                )
            data = stream.read(limit + 1)
    return _report_text(data)


def _report_text(data: bytes) -> str:
    """Decode report bytes as UTF-8 (BOM ignored), refusing reports over the cap."""
    from .errors import InputProblem

    limit = _MAX_REPORT_BYTES
    if len(data) > limit:
        raise InputProblem(
            "REPORT_TOO_LARGE",
            f"The report is larger than the {limit:,}-byte limit.",
            "Split the report and check each part.",
            details={"limit": limit},
        )
    return data.decode("utf-8-sig")


@main.command()
@click.argument(
    "report",
    type=click.Path(exists=True, dir_okay=False, allow_dash=True),
)
@click.option("--run", type=_RUN_PATH, required=True)
@click.option(
    "--fuzzy",
    type=click.FloatRange(0, 1, min_open=True),
    callback=lambda ctx, param, value: _finite(value),
    help="Set the minimum similarity for bounded approximate suggestions.",
)
@_json_option
def check(report: str, run: Path, fuzzy: float | None, machine: bool) -> None:
    """Verify report citations and adjacent double-quoted phrases.

    REPORT is a Markdown file, or - to read it from standard input.
    """
    from .check import verify_report
    from .pack import load

    text = _read_report(report)
    _, evidence, _ = load(run)
    result = verify_report(evidence, text, fuzzy)
    if _as_json(machine):
        _write_json(result)
    elif not result["checks"]:
        click.echo("No citations or quotes found.")
    else:
        for item in result["checks"]:
            target = f" [{item['anchor']}]" if item["anchor"] else ""
            click.echo(f"{item['line']}:{item['column']} {item['status']}{target}")
            if item["suggested_anchor"]:
                click.echo(f"  Exact match in [{item['suggested_anchor']}]")
            if match := item["approximate"]:
                click.echo(
                    f"  Approximate match in [{match['anchor']}] ({match['score']:.4f})"
                )
    if result["status"] != "verified":
        raise click.exceptions.Exit(4)


@main.command()
@click.argument("run", type=_RUN_PATH)
@click.argument("quote")
@_json_option
def cite(run: Path, quote: str, machine: bool) -> None:
    """Find all source blocks containing a verbatim phrase."""
    from .check import find_anchors
    from .pack import load

    if not quote:
        # The MCP schema's minLength refuses "" too (audit A3-6).
        raise _bad_parameter("quote", "The quote must not be empty.")
    _, evidence, _ = load(run)
    result = find_anchors(evidence, quote)
    if _as_json(machine):
        _write_json(result)
    elif result["anchors"]:
        for anchor in result["anchors"]:
            click.echo(f"[{anchor}]")
    else:
        click.echo("No exact match found.")
    if result["status"] != "verified":
        raise click.exceptions.Exit(4)


@main.command()
@click.argument("run", type=_RUN_PATH)
@click.option("--to", "kind", type=click.Choice(["md", "json", "docx"]), required=True)
@_json_option
def export(run: Path, kind: str, machine: bool) -> None:
    """Export canonical JSON, rendered Markdown, or a Word document.

    md and json print the content to stdout, and docx writes evidence.docx
    into the pack. With --json, md and docx are written into the pack and
    only {path, kind, bytes} is printed. A pipe never changes the output.
    """
    from .storage import atomic_write

    _, path, data = _export_content(run, kind)
    # Only an explicit --json selects metadata output (audit H12).
    if (machine or kind == "docx") and kind != "json":
        atomic_write(path, data)
    if machine:
        _write_json({"path": str(path), "kind": kind, "bytes": len(data)})
    elif kind == "docx":
        click.echo(path)
    else:
        click.echo(data, nl=False)


def _export_content(run: Path, kind: str):
    """The loaded evidence, the in-pack export path and the bytes for ``kind``."""
    from .pack import load
    from .render import evidence_markdown

    run, evidence, canonical = load(run)
    path = run / f"evidence.{kind}"
    if kind == "docx":
        from .docx_export import evidence_docx

        data = evidence_docx(evidence)
    elif kind == "md":
        data = evidence_markdown(evidence).encode("utf-8")
    else:
        data = canonical
    return evidence, path, data


@main.command()
def mcp() -> None:
    """Serve MCP over stdio for an agent host (opt-in; see docs/cli-and-mcp.md).

    Reads newline-delimited JSON-RPC 2.0 on standard input and writes only
    JSON-RPC messages on standard output. Diagnostics go to standard error.
    Exits when standard input closes.
    """
    from .mcp_server import run_stdio

    status = run_stdio()
    if status:
        raise click.exceptions.Exit(status)
