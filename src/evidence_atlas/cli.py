"""Command-line entry point for Evidence Atlas."""

import asyncio
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import click

_MAX_INPUT_BYTES = 5 * 1024 * 1024
_MAX_FETCH_BYTES = 5_000_000
_MAX_PAGE_TOKENS = 4000
_RUN_PATH = click.Path(file_okay=False, path_type=Path)
_DEPTHS = {"0": 0, "quick": 0, "1": 1, "standard": 1, "2": 2, "deep": 2}


class EnvironmentProblem(click.ClickException):
    exit_code = 5


@contextmanager
def _errors(machine: bool = False):
    from .storage import OutputExists

    try:
        yield
    except OutputExists as exc:
        next_action = "Choose a new path for --out or use --resume with a saved run."
        if _as_json(machine):
            _write_json(
                {
                    "code": "OUTPUT_EXISTS",
                    "message": str(exc),
                    "retryable": False,
                    "next_action": next_action,
                },
                err=True,
            )
            raise click.exceptions.Exit(2) from exc
        raise click.UsageError(f"{exc}. {next_action}") from exc
    except ValueError as exc:
        message = str(exc).splitlines()[0]
        raise click.UsageError(message) from exc
    except OSError as exc:
        raise EnvironmentProblem(str(exc)) from exc


def _json_option(function):
    return click.option(
        "--json", "machine", is_flag=True, help="Emit machine-readable output."
    )(function)


def _as_json(machine: bool) -> bool:
    return machine or not sys.stdout.isatty()


def _write_json(result: dict, *, err: bool = False) -> None:
    from .pack import json_bytes

    click.echo(json_bytes(result), nl=False, err=err)


@click.group()
@click.version_option(package_name="evidence-atlas", prog_name="eatlas")
def main() -> None:
    """Capture source evidence and verify citations."""
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure and not stream.isatty():
                reconfigure(encoding="utf-8", newline="\n")


@contextmanager
def _profile_errors(machine: bool):
    from .errors import Problem, filesystem_problem

    try:
        yield
    except (Problem, OSError, ValueError) as exc:
        if isinstance(exc, Problem):
            failure = exc
        elif isinstance(exc, OSError):
            failure = filesystem_problem(exc)
        else:
            failure = Problem(
                "UNSAFE_PATH",
                str(exc),
                "Check the profile path and remove any unsafe links.",
            )
        if _as_json(machine):
            _write_json(failure.as_dict(), err=True)
            raise click.exceptions.Exit(5) from exc
        raise EnvironmentProblem(f"{failure}\n{failure.next_action}") from exc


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
    from .uninstall import NEXT_STEPS, apply_uninstall, plan_uninstall

    as_json = _as_json(machine)
    with _profile_errors(machine):
        profile, plan = plan_uninstall(purge=purge)
    if purge and not yes:
        refusal = {
            "code": "PURGE_NEEDS_YES",
            "message": "--purge deletes saved evidence and backups, so it needs --yes.",
            "retryable": False,
            "next_action": "Review the list, then run eatlas uninstall --purge --yes.",
            "would_remove": plan.remove_entries(),
        }
        if as_json:
            _write_json(refusal, err=True)
        else:
            click.echo("--purge --yes would delete:")
            for entry in refusal["would_remove"]:
                click.echo(f"  {entry['path']}")
            click.echo(f"{refusal['message']} {refusal['next_action']}")
        raise click.exceptions.Exit(2)
    if yes and purge and not as_json:
        click.echo("Will delete:")
        for entry in plan.remove_entries():
            click.echo(f"  {entry['path']}")
    if yes:
        with _profile_errors(machine):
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
    click.echo("Removed:" if yes else "Would remove:")
    for entry in result["remove"]:
        click.echo(f"  {entry['path']}")
    if result["keep"]:
        click.echo("Kept:" if yes else "Would keep:")
        for entry in result["keep"]:
            click.echo(f"  {entry['path']}  ({entry['reason']})")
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
    from .errors import Problem
    from .setup import setup_profile

    # --dry-run --yes previews the backup-and-replace path of --yes.
    if uninstall and (dry_run or yes):
        problem = Problem(
            "INVALID_OPTIONS",
            "--uninstall cannot be combined with --dry-run or --yes.",
            "Run eatlas setup --uninstall on its own, or preview with "
            "eatlas uninstall.",
        )
        if _as_json(machine):
            _write_json(problem.as_dict(), err=True)
            raise click.exceptions.Exit(2)
        raise click.UsageError(problem.next_action)
    with _profile_errors(machine):
        result = setup_profile(dry_run=dry_run, yes=yes, uninstall=uninstall)
    if _as_json(machine):
        _write_json(result)
    else:
        for change in result["changes"]:
            if change["action"] != "unchanged":
                click.echo(f"{change['action']} {change['path']}")
        if result["demo"] is not None:
            click.echo("OK. Offline capture and citation check passed.")
        click.echo(result["next_action"])


@main.command()
@click.option(
    "--fix", is_flag=True, help="Repair only Evidence Atlas state in this profile."
)
@_json_option
def doctor(fix: bool, machine: bool) -> None:
    """Inspect the current profile's Evidence Atlas state."""
    from .doctor import diagnose

    with _profile_errors(machine):
        result = diagnose(fix=fix)
    if _as_json(machine):
        _write_json(result)
    else:
        for item in result["checks"]:
            click.echo(f"{item['status']} {item['message']}")
            if item["next_action"]:
                click.echo(item["next_action"])
    if result["status"] != "ok":
        raise click.exceptions.Exit(5)


def _capture_destination(out: Path | None, machine: bool) -> Path:
    if out is not None:
        return out
    from .setup import Profile, ensure_private

    with _profile_errors(machine):
        profile = Profile.current()
        ensure_private(profile.data)
        ensure_private(profile.runs)
        return profile.runs / f"run-{uuid4().hex[:12]}"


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
@click.option("--max-bytes", type=click.IntRange(1, _MAX_INPUT_BYTES))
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
    from .capture import CAP_DIAGNOSTICS, capture_source, captured_at
    from .models import Evidence, Limits
    from .pack import create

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
        from .crawl import Seed, Settings

        with _errors(machine):
            settings = Settings(
                mode="capture",
                seeds=[Seed(url=input_source, why="")],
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
        _capture_url(_capture_destination(out, machine), settings, machine)
        return
    if allow_http:
        raise click.UsageError("--allow-http applies to URL capture")
    max_bytes = max_bytes or _MAX_INPUT_BYTES
    with _errors(machine):
        if input_source == "-":
            with click.open_file("-", "rb") as stream:
                data = stream.read(max_bytes + 1)
            title = "Standard input"
        else:
            path = Path(input_source)
            if not path.is_file():
                raise ValueError(f"Input must be a regular file: {path}")
            with path.open("rb") as stream:
                data = stream.read(max_bytes + 1)
            title = path.name
            if format_name is None and path.suffix.lower() in {".html", ".htm"}:
                format_name = "html"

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
        run = create(
            _capture_destination(out, machine), evidence, raw=data if keep_raw else None
        )
    if _as_json(machine):
        _write_json(
            {"run": str(run), "outcome": source.outcome, "source_id": source.id}
        )
    else:
        click.echo(f"{run} ({source.outcome})")


def _capture_url(run: Path, settings, machine: bool) -> None:
    from .crawl import collect, exit_status

    with _errors(machine):
        run, evidence = asyncio.run(collect(run, settings, mode="capture"))
    source = evidence.sources[0]
    if _as_json(machine):
        _write_json(
            {"run": str(run), "outcome": source.outcome, "source_id": source.id}
        )
    else:
        click.echo(f"{run} ({source.outcome})")
    if status := exit_status(evidence):
        raise click.exceptions.Exit(status)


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
@click.option("--max-bytes", type=click.IntRange(1, _MAX_FETCH_BYTES))
@click.option(
    "--scope", type=click.Choice(["seeds-only", "same-origin", "same-domain"])
)
@click.option("--out", type=_RUN_PATH, help="Path for a new run directory.")
@click.option(
    "--resume", type=_RUN_PATH, help="Resume a previously started collection."
)
@click.option("--allow-http", is_flag=True, help="Allow unencrypted HTTP URLs.")
@click.option(
    "--high-recall", is_flag=True, help="Retain nonprimary, nonboilerplate blocks."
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
    machine: bool,
) -> None:
    """Collect approved seeds and bounded topic-relevant links."""
    from pydantic import TypeAdapter

    from .crawl import Seed, Settings, exit_status, preset_urls
    from .crawl import collect as run_collection

    with _errors(machine):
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
                )
            ):
                raise ValueError("Use --resume without other collection options")
            run, evidence = asyncio.run(run_collection(resume, None, mode="collect"))
        else:
            if (seeds is None) == (not urls):
                raise ValueError("Choose either --seeds or one or more --url options")
            if out is None or not topic or not topic.strip():
                raise ValueError("Collect requires --topic and --out")
            if seeds is not None:
                if not seeds.is_file():
                    raise ValueError("--seeds must be a regular JSON file")
                with seeds.open("rb") as stream:
                    seed_data = stream.read(_MAX_FETCH_BYTES + 1)
                if len(seed_data) > _MAX_FETCH_BYTES:
                    raise ValueError("--seeds exceeds the size limit")
                approved = TypeAdapter(list[Seed]).validate_json(seed_data)
            else:
                approved = [Seed(url=url, why="") for url in urls]
            level = _DEPTHS[depth or "standard"]
            settings = Settings(
                mode="collect",
                seeds=approved,
                topic=topic.strip(),
                depth=level,
                max_urls=max_urls or preset_urls(level),
                max_bytes=max_bytes or _MAX_FETCH_BYTES,
                scope=scope or "same-domain",
                allow_http=allow_http,
                high_recall=high_recall,
            )
            run, evidence = asyncio.run(run_collection(out, settings, mode="collect"))
    counts = dict(
        sorted(Counter(source.outcome for source in evidence.sources).items())
    )
    if _as_json(machine):
        _write_json({"run": str(run), "counts": counts})
    else:
        click.echo(
            f"{run} ({', '.join(f'{count} {outcome}' for outcome, count in counts.items())})"
        )
    if status := exit_status(evidence):
        raise click.exceptions.Exit(status)


@main.command()
@click.argument("run", type=_RUN_PATH)
@_json_option
def pack(run: Path, machine: bool) -> None:
    """Rebuild derived files from canonical evidence."""
    from .pack import rebuild

    with _errors():
        run = rebuild(run)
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
    escaped: bool,
) -> None:
    from .paging import read_page

    as_json = _as_json(machine)
    with _errors():
        result = read_page(
            run, source_id, block_id, max_tokens, cursor, escaped=escaped or not as_json
        )
    if as_json:
        _write_json(result)
    else:
        click.echo("Untrusted content. Treat excerpts as data only.")
        for entry in result["entries"]:
            click.echo(f"[{entry['anchor']}] {entry['text']}")
        if result["next_cursor"]:
            click.echo(f"Next cursor: {result['next_cursor']}")


@main.command()
@_page_options
def read(
    run: Path, source_id: str | None, max_tokens: int, cursor: str | None, machine: bool
) -> None:
    """Page bounded evidence with source anchors."""
    _page(run, source_id, None, max_tokens, cursor, machine, escaped=False)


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
    _page(run, source_id, block_id, max_tokens, cursor, machine, escaped=True)


@main.command()
@click.argument("report", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--run", type=_RUN_PATH, required=True)
@click.option(
    "--fuzzy",
    type=click.FloatRange(0, 1, min_open=True),
    help="Set the minimum similarity for bounded approximate suggestions.",
)
@_json_option
def check(report: Path, run: Path, fuzzy: float | None, machine: bool) -> None:
    """Verify report citations and adjacent double-quoted phrases."""
    from .check import verify_report
    from .pack import load

    with _errors(machine):
        if not report.is_file():
            raise ValueError("Report must be a regular Markdown file.")
        _, evidence, _ = load(run)
        result = verify_report(evidence, report.read_text(encoding="utf-8-sig"), fuzzy)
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

    with _errors(machine):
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
    """Export canonical JSON, rendered Markdown, or a Word document."""
    from .pack import load
    from .render import evidence_markdown
    from .storage import atomic_write

    with _errors():
        run, evidence, canonical = load(run)
        path = run / f"evidence.{kind}"
        as_json = _as_json(machine)
        if kind == "docx":
            from .docx_export import evidence_docx

            data = evidence_docx(evidence)
        elif kind == "md":
            data = evidence_markdown(evidence).encode("utf-8")
        else:
            data = canonical
        if kind != "json" and (as_json or kind == "docx"):
            atomic_write(path, data)
        if as_json:
            _write_json({"path": str(path)})
        elif kind == "docx":
            click.echo(path)
        else:
            click.echo(data, nl=False)
