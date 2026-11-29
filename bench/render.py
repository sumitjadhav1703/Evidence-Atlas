"""Render the results block of bench/README.md from the committed result files.

python bench/render.py        # rewrites the block between the results markers
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent
RESULTS = BENCH / "results"
BEGIN, END = "<!-- results:begin -->\n", "<!-- results:end -->"


def load(results: Path, name: str) -> dict:
    return json.loads((results / f"{name}.json").read_text(encoding="utf-8"))


def num(value, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def quality_section(data: dict) -> list[str]:
    env = data["environment"]
    lines = [
        "### Extraction quality and token cost",
        "",
        (
            f"Source: [results/quality.json](results/quality.json). {data['corpus']['fixtures']} "
            f"synthetic pages, `trafilatura` {env['trafilatura']}, CPython {env['python']}, "
            f"{env['platform']}."
        ),
        "",
        "| System | Kind | Block recall | Boilerplate precision | Labeled chrome strings kept | Units kept |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    names = {
        "evidence_atlas": "Evidence Atlas",
        "trafilatura_baseline": "Trafilatura baseline",
    }
    for key, label in names.items():
        system = data["systems"][key]
        rows = [("all", system["overall"]), *sorted(system["by_kind"].items())]
        for kind, part in rows:
            lines.append(
                f"| {label} | {kind} | {num(part['block_recall'])} | "
                f"{num(part['boilerplate_precision'])} | {part['boilerplate_leaks']} | "
                f"{part['units_retained']} |"
            )
    tables = data["tables"]
    lines += [
        "",
        (
            f"Golden tables: {tables['tables_exact']} of {tables['tables_expected']} exact, "
            f"{tables['cells_matched']} of {tables['cells_expected']} cells matched "
            "(row, column, spans, header flag, text)."
        ),
        "",
    ]
    tokens = data["tokens"]
    if tokens["status"] == "measured":
        totals = tokens["totals"]
        lines += [
            (
                f"Tokens ({tokens['tokenizer']}, {tokens['label'].split(':')[0]}): raw HTML "
                f"{totals['raw_html']:,}; `evidence.md` {totals['evidence_md']:,} "
                f"({num(tokens['evidence_md_per_raw_html'])} of raw); Trafilatura Markdown "
                f"{totals['trafilatura_markdown']:,} ({num(tokens['trafilatura_markdown_per_raw_html'])} "
                "of raw)."
            ),
            "",
        ]
    else:
        lines += [f"Tokens: {tokens['status']}.", ""]
    return lines


def citations_section(data: dict) -> list[str]:
    summary = data["summary"]
    return [
        "### Seeded citation errors",
        "",
        (
            f"Source: [results/citations.json](results/citations.json). {summary['reports']} seeded "
            f"reports: {summary['errors_detected']} injected errors detected, "
            + (
                ""
                if summary.get("misclassified") is None
                else f"{summary['misclassified']} reported with the wrong status, "
            )
            + f"{summary['false_verifications']} invalid claims marked verified, "
            f"{summary['controls_verified']} valid controls verified, {summary['false_alarms']} false "
            f"alarms, precision {summary['precision_percent']}%, recall {summary['recall_percent']}%."
        ),
        "",
    ]


def perf_section(data: dict) -> list[str]:
    startup, capture, collect = (
        data["cli_startup"],
        data["capture_500kb"],
        data["collect_20"],
    )
    lines = [
        "### Performance",
        "",
        f"Source: [results/perf.json](results/perf.json). {data['note']}.",
        "",
        "| Measure | Result | Target | Met |",
        "| --- | --- | --- | --- |",
        (
            f"| `{startup['command']}` ({startup['runs']} runs after one warm-up) | median "
            f"{startup['median_ms']} ms, p95 {startup['p95_ms']} ms | under {startup['target_ms']} ms | "
            f"{startup['met']} |"
        ),
        (
            f"| Offline capture of {capture['input_bytes']:,} bytes, in process | "
            f"{capture['in_process_seconds']} s (median of {capture['in_process_runs']}) | "
            f"under {capture['target_seconds']} s | {capture['met']} |"
        ),
        (
            f"| The same capture through the CLI | {capture['cli_wall_seconds']} s, peak "
            f"{num(capture['peak_rss_mib'], 1)} MiB | n/a | n/a |"
        ),
    ]
    if collect["status"] == "measured":
        lines += [
            (
                f"| {collect['urls_requested']} URLs on {collect['origins']} controlled origins "
                f"({collect['delay_ms']} ms per response) | {collect['elapsed_seconds']} s, "
                f"{collect['requests_total']} requests, peak {collect['peak_global_concurrency']} "
                f"in flight overall and {collect['peak_origin_concurrency']} per origin | "
                f"limits {data['limits']['global_concurrency']} and "
                f"{data['limits']['per_origin_concurrency']} | n/a |"
            ),
            (
                f"| Peak memory of that collection | {num(collect['peak_rss_mib'], 1)} MiB | "
                f"under {collect['target_peak_mib']} MiB | {collect['met_memory']} |"
            ),
        ]
    else:
        lines.append(f"| Collection | {collect['status']} | n/a | n/a |")
    return [*lines, ""]


def research_section(data: dict) -> list[str]:
    lines = [
        "### Research flow",
        "",
        f"Source: [results/research.json](results/research.json). {data['label']}.",
        "",
        (
            "| Depth | Topics | Sources collected | Relevance | Fact coverage | Claims verified | "
            "Mean seconds | Mean requests | INDEX tokens | Pack tokens |"
        ),
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for depth in ("quick", "standard", "deep"):
        part = data["summary"][depth]
        lines.append(
            f"| {depth} | {part['topics']} | {num(part['sources_collected_mean'], 1)} | "
            f"{num(part['relevance_mean'])} | {num(part['fact_coverage_mean'])} | "
            f"{num(part['claims_verified_share'])} | {num(part['elapsed_seconds_mean'])} | "
            f"{num(part['requests_mean'], 1)} | {num(part['index_tokens_mean'], 0)} | "
            f"{num(part['pack_tokens_mean'], 0)} |"
        )
    status = data["tokens"]["status"]
    return [*lines, "", f"Tokens: {status}.", ""]


def step_cell(step: dict) -> str:
    """Seconds for a passing step; the status is shown for any other step."""
    status = step.get("status", "ok")
    if status == "ok":
        return "n/a" if step["seconds"] is None else str(step["seconds"])
    if step["seconds"] is None:
        return status
    return f"{step['seconds']} ({status}, exit {step.get('exit_code')})"


def install_section(data: dict) -> list[str]:
    lines = [
        "### Clean-profile install timing",
        "",
        (
            f"Source: [results/install.json](results/install.json). Path tested: {data['path_tested']}. "
            f"uv {data['environment']['uv'].split()[1]}."
        ),
        "",
        "| Step | " + " | ".join(f"{run['cache']} (s)" for run in data["runs"]) + " |",
        "| --- | " + " | ".join("---:" for _ in data["runs"]) + " |",
    ]
    for index, step in enumerate(data["runs"][0]["steps"]):
        cells = [step_cell(run["steps"][index]) for run in data["runs"]]
        lines.append(f"| {step['step']} | " + " | ".join(cells) + " |")
    totals = " | ".join(str(run["total_seconds"]) for run in data["runs"])
    lines += ["| **total** | " + totals + " |", "", "Untested install paths:", ""]
    lines += [f"- {item}" for item in data["untested"]]
    return [*lines, ""]


def render_results(results: Path = RESULTS) -> str:
    lines: list[str] = []
    lines += quality_section(load(results, "quality"))
    lines += citations_section(load(results, "citations"))
    lines += perf_section(load(results, "perf"))
    lines += research_section(load(results, "research"))
    lines += install_section(load(results, "install"))
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    """Replace the text between the one BEGIN marker and the END marker after it."""
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError("README must contain each results marker exactly once")
    start = text.index(BEGIN) + len(BEGIN)
    stop = text.index(END)
    if stop < start:
        raise ValueError("the results:end marker comes before results:begin")
    return text[:start] + block + text[stop:]


def write_atomic(path: Path, data: bytes) -> None:
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        # mkstemp creates 0600; keep the readable mode of a normal file.
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main() -> int:
    readme = BENCH / "README.md"
    text = readme.read_text(encoding="utf-8")
    updated = replace_block(text, render_results())
    write_atomic(readme, updated.encode("utf-8"))
    print(f"updated {readme}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
