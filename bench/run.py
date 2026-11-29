"""Evidence Atlas benchmark runner.

Usage:
    python bench/run.py quality [--per-kind N] [--no-tokens] [--out FILE]
    python bench/run.py citations [--out FILE]
    python bench/run.py perf [--smoke] [--out FILE]
    python bench/run.py research [--smoke] [--no-tokens] [--out FILE]
    python bench/run.py install --wheel FILE [--out FILE]

Every number comes from a run of this script on the committed synthetic corpus.
Reports are sorted JSON with LF newlines. Regenerating on another machine
changes the `environment` block and nothing else for `quality`.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata
from pathlib import Path

import scoring

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
CORPUS = BENCH / "corpus"
RESULTS = BENCH / "results"
CLOCK = "2025-05-11T12:30:00Z"
TOKEN_LABEL = (
    "indicative: cl100k_base counts of raw HTML, evidence.md and a Trafilatura "
    "Markdown baseline on synthetic pages; other tokenizers will differ"
)
SYSTEMS = ("evidence_atlas", "trafilatura_baseline")
CITATION_TEST = "tests/test_m2_citations.py::test_seeded_fake_citation_detection_precision_and_recall"
SUMMARY = re.compile(
    r"(\d+) seeded reports: (\d+) injected errors correctly detected, "
    r"(?:(\d+) injected errors misclassified, )?"
    r"(\d+) invalid claims marked verified, (\d+) valid controls verified, "
    r"(\d+) false alarms, precision=([\d.]+)%, recall=([\d.]+)%"
)


def write_atomic(path: Path, data: bytes) -> None:
    """Write data to a sibling temporary file, then rename it over path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # mkstemp creates 0600; keep the readable mode of a normal file.
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def write_report(path: Path, report: dict) -> None:
    data = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
    write_atomic(path, data)


def version_of(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def source_commit(root: Path = ROOT) -> dict:
    """The commit the numbers came from, and whether the tree was clean.

    Result files and the README they feed are ignored: a run rewrites them.
    """
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
        status = subprocess.run(
            [
                "git",
                "status",
                "--porcelain",
                "--untracked-files=no",
                "--",
                ".",
                ":(exclude)bench/results",
                ":(exclude)bench/README.md",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "tree_clean": None}
    return {"commit": head, "tree_clean": not status}


def environment() -> dict:
    return {
        **source_commit(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "evidence_atlas": version_of("evidence-atlas"),
        "trafilatura": version_of("trafilatura"),
        "fixed_clock": CLOCK,
    }


# --- corpus -----------------------------------------------------------------


def load_labels(per_kind: int | None = None) -> list[dict]:
    data = json.loads((CORPUS / "labels.json").read_text(encoding="utf-8"))
    chosen: dict[str, list[dict]] = defaultdict(list)
    for item in sorted(data["fixtures"], key=lambda entry: entry["file"]):
        if per_kind is None or len(chosen[item["kind"]]) < per_kind:
            chosen[item["kind"]].append(item)
    return sorted(
        (item for items in chosen.values() for item in items), key=lambda e: e["file"]
    )


# --- tokens -----------------------------------------------------------------


def load_encoder():
    """Return the cl100k_base encoder. tiktoken verifies the data file's SHA-256."""
    import tiktoken
    from platformdirs import user_cache_dir

    os.environ.setdefault("TIKTOKEN_CACHE_DIR", user_cache_dir("evidence-atlas-bench"))
    return tiktoken.get_encoding("cl100k_base")


def token_encoder(enabled: bool):
    if not enabled:
        return None, "not measured: disabled with --no-tokens"
    try:
        return load_encoder(), "measured"
    except (
        ImportError,
        OSError,
        RuntimeError,
        ValueError,
    ) as error:  # optional tooling
        return None, f"not measured: {type(error).__name__}: {error}"


# --- capture and baseline ---------------------------------------------------


def capture(fixture: Path, run: Path) -> tuple[dict, str]:
    command = [
        sys.executable,
        "-m",
        "evidence_atlas",
        "capture",
        str(fixture),
        "--out",
        str(run),
        "--json",
    ]
    result = subprocess.run(
        command,
        env={**os.environ, "EATLAS_FIXED_CLOCK": CLOCK},
        capture_output=True,
        check=False,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"capture of {fixture.name} exited {result.returncode}")
    evidence = json.loads((run / "evidence.json").read_bytes())
    markdown = (run / "evidence.md").read_text(encoding="utf-8")
    return evidence, markdown


def trafilatura_markdown(html: str) -> str:
    import trafilatura

    extracted = trafilatura.extract(
        html,
        output_format="markdown",
        include_tables=True,
        include_comments=False,
        include_links=False,
        include_images=False,
    )
    return extracted or ""


# --- quality ----------------------------------------------------------------


def measure(item: dict, units: Sequence[str]) -> dict:
    text = "\n".join(units)
    found, total = scoring.recall(item["must_recall"], text)
    clean, retained = scoring.clean_units(units, item["boilerplate"])
    return {
        "recall_found": found,
        "recall_total": total,
        "leaks": scoring.boilerplate_leaks(item["boilerplate"], text),
        "units": retained,
        "clean_units": clean,
    }


def combine(rows: Sequence[dict]) -> dict:
    found = sum(row["recall_found"] for row in rows)
    total = sum(row["recall_total"] for row in rows)
    clean = sum(row["clean_units"] for row in rows)
    units = sum(row["units"] for row in rows)
    return {
        "block_recall": scoring.ratio(found, total),
        "boilerplate_precision": scoring.ratio(clean, units),
        "boilerplate_leaks": sum(len(row["leaks"]) for row in rows),
        "units_retained": units,
    }


def capture_workers() -> int:
    return max(1, min(8, os.cpu_count() or 1))


def run_quality(per_kind: int | None, tokens: bool, workdir: Path) -> dict:
    labels = load_labels(per_kind)
    encoder, token_status = token_encoder(tokens)
    rows: list[dict] = []
    table_scores = {
        "tables_expected": 0,
        "tables_exact": 0,
        "tables_extra": 0,
        "cells_expected": 0,
        "cells_matched": 0,
    }
    # The CLI captures run as parallel subprocesses. map() keeps label order,
    # and the baseline and scoring stay sequential in this thread.
    with ThreadPoolExecutor(max_workers=capture_workers()) as pool:
        captures = list(
            pool.map(
                lambda pair: capture(
                    CORPUS / pair[1]["file"], workdir / f"run-{pair[0]:03d}"
                ),
                enumerate(labels),
            )
        )
    for item, (evidence, markdown) in zip(labels, captures, strict=True):
        fixture = CORPUS / item["file"]
        html = fixture.read_text(encoding="utf-8")
        baseline = trafilatura_markdown(html)
        row = {
            "file": item["file"],
            "kind": item["kind"],
            "evidence_atlas": measure(item, scoring.evidence_units(evidence)),
            "trafilatura_baseline": measure(item, scoring.markdown_units(baseline)),
            "tokens": {
                "raw_html": scoring.count_tokens(html, encoder),
                "evidence_md": scoring.count_tokens(markdown, encoder),
                "trafilatura_markdown": scoring.count_tokens(baseline, encoder),
            },
        }
        if item["kind"] == "table":
            score = scoring.score_tables(item["tables"], scoring.table_cells(evidence))
            for key, value in score.items():
                table_scores[key] += value
            row["tables"] = score
        rows.append(row)

    kinds = sorted({row["kind"] for row in rows})
    systems = {}
    for system in SYSTEMS:
        systems[system] = {
            "overall": combine([row[system] for row in rows]),
            "by_kind": {
                kind: combine([row[system] for row in rows if row["kind"] == kind])
                for kind in kinds
            },
        }
    if encoder is not None:
        keys = ("raw_html", "evidence_md", "trafilatura_markdown")
        by_kind = {
            kind: {
                key: sum(r["tokens"][key] for r in rows if r["kind"] == kind)
                for key in keys
            }
            for kind in kinds
        }
        totals = {key: sum(part[key] for part in by_kind.values()) for key in keys}
        token_report = {
            "status": token_status,
            "tokenizer": "cl100k_base",
            "label": TOKEN_LABEL,
            "totals": totals,
            "by_kind": by_kind,
            "evidence_md_per_raw_html": scoring.ratio(
                totals["evidence_md"], totals["raw_html"]
            ),
            "trafilatura_markdown_per_raw_html": scoring.ratio(
                totals["trafilatura_markdown"], totals["raw_html"]
            ),
        }
        environment_extra = {"tiktoken": version_of("tiktoken")}
    else:
        token_report = {"status": token_status, "label": TOKEN_LABEL}
        environment_extra = {}
    for row in rows:
        if encoder is None:
            row.pop("tokens")
    return {
        "schema": "bench-quality/1",
        "environment": {**environment(), **environment_extra},
        "corpus": {
            "fixtures": len(rows),
            "kinds": {
                kind: sum(1 for row in rows if row["kind"] == kind) for kind in kinds
            },
            "labels": "synthetic pages; labels come from the generator that wrote them",
            "units": "evidence blocks for evidence_atlas; non-blank Markdown lines for the baseline",
        },
        "systems": systems,
        "tables": table_scores,
        "tokens": token_report,
        "per_fixture": rows,
    }


def print_quality(report: dict) -> None:
    print(f"fixtures: {report['corpus']['fixtures']}")
    print(
        f"{'system':<22}{'kind':<9}{'recall':>8}{'precision':>11}{'leaks':>7}{'units':>7}"
    )
    for system in SYSTEMS:
        data = report["systems"][system]
        rows = [("all", data["overall"]), *sorted(data["by_kind"].items())]
        for kind, part in rows:
            recall = (
                "n/a" if part["block_recall"] is None else f"{part['block_recall']:.3f}"
            )
            precision = (
                "n/a"
                if part["boilerplate_precision"] is None
                else f"{part['boilerplate_precision']:.3f}"
            )
            print(
                f"{system:<22}{kind:<9}{recall:>8}{precision:>11}"
                f"{part['boilerplate_leaks']:>7}{part['units_retained']:>7}"
            )
    tables = report["tables"]
    print(
        f"tables exact: {tables['tables_exact']}/{tables['tables_expected']}, "
        f"cells matched: {tables['cells_matched']}/{tables['cells_expected']}"
    )
    tokens = report["tokens"]
    if tokens["status"] == "measured":
        totals = tokens["totals"]
        print(
            "tokens (cl100k_base, indicative): "
            f"raw HTML {totals['raw_html']}, evidence.md {totals['evidence_md']}, "
            f"Trafilatura Markdown {totals['trafilatura_markdown']}"
        )
    else:
        print(f"tokens: {tokens['status']}")


# --- citations --------------------------------------------------------------


def parse_citation_summary(output: str) -> dict:
    match = SUMMARY.search(output)
    if match is None:
        raise ValueError("no seeded-citation summary line in the test output")
    (
        reports,
        detected,
        misclassified,
        false_verified,
        controls,
        alarms,
        precision,
        recall,
    ) = match.groups()
    return {
        "reports": int(reports),
        "errors_detected": int(detected),
        "misclassified": None if misclassified is None else int(misclassified),
        "false_verifications": int(false_verified),
        "controls_verified": int(controls),
        "false_alarms": int(alarms),
        "precision_percent": float(precision),
        "recall_percent": float(recall),
    }


def run_citations() -> dict:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-s",
        "-p",
        "no:cacheprovider",
        CITATION_TEST,
    ]
    result = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, check=False, timeout=300
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"seeded citation test failed:\n{result.stdout}{result.stderr}"
        )
    return {
        "schema": "bench-citations/1",
        "environment": environment(),
        "test": CITATION_TEST,
        "summary": parse_citation_summary(result.stdout),
    }


# --- performance ------------------------------------------------------------


def print_perf(report: dict) -> None:
    startup = report["cli_startup"]
    print(
        f"startup ({startup['command']}): median {startup['median_ms']} ms, "
        f"p95 {startup['p95_ms']} ms, first {startup['first_run_ms']} ms, "
        f"target {startup['target_ms']} ms, met {startup['met']}"
    )
    capture = report["capture_500kb"]
    print(
        f"capture of {capture['input_bytes']} bytes: {capture['in_process_seconds']} s in process "
        f"(target {capture['target_seconds']} s, met {capture['met']}), "
        f"{capture['cli_wall_seconds']} s through the CLI, peak {capture['peak_rss_mib']} MiB"
    )
    collect = report["collect_20"]
    if collect["status"] != "measured":
        print(f"collection: {collect['status']}")
        return
    print(
        f"collection of {collect['urls_requested']} URLs on {collect['origins']} origins: "
        f"{collect['elapsed_seconds']} s, {collect['requests_total']} requests, "
        f"peak concurrency {collect['peak_global_concurrency']} overall and "
        f"{collect['peak_origin_concurrency']} per origin, peak {collect['peak_rss_mib']} MiB"
    )


def shown(value) -> str:
    return "n/a" if value is None else str(value)


def print_research(report: dict) -> None:
    print(report["label"])
    header = (
        f"{'depth':<10}{'topics':>7}{'sources':>9}{'relevance':>11}"
        f"{'coverage':>10}{'verified':>10}{'seconds':>9}{'requests':>10}"
    )
    print(header)
    for depth, part in report["summary"].items():
        print(
            f"{depth:<10}{shown(part['topics']):>7}"
            f"{shown(part['sources_collected_mean']):>9}"
            f"{shown(part['relevance_mean']):>11}"
            f"{shown(part['fact_coverage_mean']):>10}"
            f"{shown(part['claims_verified_share']):>10}"
            f"{shown(part['elapsed_seconds_mean']):>9}"
            f"{shown(part['requests_mean']):>10}"
        )
    print(f"tokens: {report['tokens']['status']}")


# --- command line -----------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    quality = commands.add_parser(
        "quality", help="recall, boilerplate precision, tables, tokens"
    )
    quality.add_argument(
        "--per-kind", type=int, help="use only the first N fixtures of each kind"
    )
    quality.add_argument("--no-tokens", action="store_true", help="skip token counting")
    quality.add_argument("--out", type=Path, default=RESULTS / "quality.json")
    citations = commands.add_parser(
        "citations", help="rerun the seeded 100-error citation test"
    )
    citations.add_argument("--out", type=Path, default=RESULTS / "citations.json")
    perf_parser = commands.add_parser(
        "perf", help="startup, 500 KB capture, 20-URL collection"
    )
    perf_parser.add_argument(
        "--smoke", action="store_true", help="use the smallest sizes"
    )
    perf_parser.add_argument("--out", type=Path, default=RESULTS / "perf.json")
    research_parser = commands.add_parser(
        "research", help="ten synthetic topics at quick, standard and deep"
    )
    research_parser.add_argument("--smoke", action="store_true", help="one topic only")
    research_parser.add_argument(
        "--no-tokens", action="store_true", help="skip token counting"
    )
    research_parser.add_argument("--out", type=Path, default=RESULTS / "research.json")
    install_parser = commands.add_parser(
        "install", help="time a clean-profile uv tool install"
    )
    install_parser.add_argument("--wheel", type=Path, required=True)
    install_parser.add_argument("--out", type=Path, default=RESULTS / "install.json")
    args = parser.parse_args(argv)

    if args.command == "install":
        import install

        report = install.run_install(args.wheel, environment())
        write_report(args.out, report)
        for run in report["runs"]:
            print(f"-- {run['cache']}")
            for item in run["steps"]:
                print(f"{item['step']:<20}{item['status']:<9}{item['seconds']}")
            print(f"total {run['total_seconds']} s")
        print(report["path_tested"])
        return 0 if report["all_ok"] else 1
    if args.command == "research":
        import research

        encoder, token_status = token_encoder(not args.no_tokens)
        rows = research.run_research(args.smoke, encoder)
        report = {
            "schema": "bench-research/1",
            "label": research.LABEL,
            "smoke": args.smoke,
            "environment": environment(),
            "tokens": {
                "status": token_status,
                "tokenizer": "cl100k_base",
                "label": research.TOKEN_LABEL,
            },
            "rows": rows,
            "summary": research.summarize(rows),
        }
        write_report(args.out, report)
        print_research(report)
        return 0
    if args.command == "perf":
        import perf

        report = perf.run_perf(args.smoke, environment())
        write_report(args.out, report)
        print_perf(report)
        return 0
    if args.command == "quality":
        with tempfile.TemporaryDirectory(prefix="eatlas-bench-") as workdir:
            report = run_quality(args.per_kind, not args.no_tokens, Path(workdir))
        write_report(args.out, report)
        print_quality(report)
        return 0
    if args.command == "citations":
        report = run_citations()
        write_report(args.out, report)
        summary = report["summary"]
        print(
            f"{summary['reports']} seeded reports: {summary['errors_detected']} errors detected, "
            f"{summary['false_verifications']} false verifications, "
            f"precision {summary['precision_percent']}%, recall {summary['recall_percent']}%"
        )
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
