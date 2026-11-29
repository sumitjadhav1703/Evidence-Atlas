"""Measure the research flow on ten fixed synthetic topics at all three depth presets.

Each topic is a small deterministic website served by the controlled origin.
Relevance and facts are labeled by construction. The numbers describe this
synthetic setup. They do not describe live research on the public web.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

import scoring
from perf import CLOCK, Origin, cli_command

BENCH = Path(__file__).resolve().parent
DEPTHS = ("quick", "standard", "deep")
SEEDS = 8
LABEL = (
    "synthetic: ten generated sites with relevance and facts labeled by construction; "
    "not live research"
)
TOPICS = [
    {"host": "wetlands.test", "phrase": "wetland bird survey", "unit": "birds"},
    {
        "host": "meadows.test",
        "phrase": "alpine meadow bloom",
        "unit": "flowering plants",
    },
    {
        "host": "sediment.test",
        "phrase": "river sediment cores",
        "unit": "sediment layers",
    },
    {
        "host": "orchards.test",
        "phrase": "orchard pollinator visits",
        "unit": "bee visits",
    },
    {
        "host": "mussels.test",
        "phrase": "mussel bed recovery",
        "unit": "mussel clusters",
    },
    {
        "host": "fungi.test",
        "phrase": "woodland fungi fruiting",
        "unit": "fruiting bodies",
    },
    {
        "host": "prairies.test",
        "phrase": "prairie burrow counts",
        "unit": "active burrows",
    },
    {
        "host": "seagrass.test",
        "phrase": "seagrass edge mapping",
        "unit": "seagrass shoots",
    },
    {"host": "moths.test", "phrase": "night moth trapping", "unit": "moth species"},
    {"host": "wells.test", "phrase": "valley well levels", "unit": "monitoring wells"},
]
TOKEN_LABEL = (
    "indicative: cl100k_base counts of INDEX.md and of every .md and .json file in "
    "each evidence pack on synthetic sites; the report written for eatlas check is "
    "kept outside the pack and not counted; other tokenizers will differ"
)
CHECK_EXIT_CODES = frozenset({0, 4})  # all verified, or some claims failed
OFF_TOPIC = ("Garden furniture sale", "Privacy policy and cookies")


def is_relevant(path: str) -> bool:
    return not path.startswith("/x/")


def _page(
    title: str, paragraphs: Sequence[str], links: Sequence[tuple[str, str]]
) -> bytes:
    items = "".join(f'<li><a href="{href}">{text}</a></li>' for href, text in links)
    body = "".join(f"<p>{text}</p>" for text in paragraphs)
    listing = f"<ul>{items}</ul>" if items else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{title}</title></head><body><main><article><h1>{title}</h1>"
        f"{body}{listing}</article></main></body></html>\n"
    ).encode()


def site(index: int) -> tuple[dict[str, bytes], dict[str, str]]:
    """Return (path to page bytes, path to fact sentence) for one topic."""
    topic = TOPICS[index]
    phrase, unit = topic["phrase"], topic["unit"]
    pages: dict[str, bytes] = {}
    facts: dict[str, str] = {}

    def relevant_page(path: str, label: str, links: Sequence[tuple[str, str]]) -> None:
        count = 20 + (sum(map(ord, label)) * 7 + index * 13) % 80
        fact = f"At {phrase} station {label}, volunteers recorded {count} {unit} on day {count % 28 + 1}."
        facts[path] = fact
        title = f"{phrase} station {label}"
        filler = "Volunteers repeated the route on separate mornings and logged each reading."
        pages[path] = _page(title, [fact, filler], links)

    for seed in range(1, SEEDS + 1):
        children = [(f"/s{seed}/a", f"{phrase} station {seed}a report")]
        children.append((f"/s{seed}/b", f"{phrase} station {seed}b report"))
        noise = [(f"/x/{seed}1", OFF_TOPIC[0]), (f"/x/{seed}2", OFF_TOPIC[1])]
        relevant_page(f"/s{seed}", str(seed), children + noise)
    for seed in range(1, SEEDS + 1):
        for branch in "ab":
            label = f"{seed}{branch}"
            leaves = [
                (f"/s{seed}/{branch}/{leaf}", f"{phrase} station {label}{leaf} data")
                for leaf in (1, 2)
            ]
            relevant_page(
                f"/s{seed}/{branch}", label, [*leaves, (f"/x/{label}", OFF_TOPIC[0])]
            )
    for seed in range(1, SEEDS + 1):
        for branch in "ab":
            for leaf in (1, 2):
                relevant_page(f"/s{seed}/{branch}/{leaf}", f"{seed}{branch}{leaf}", [])
    off_paths = [
        f"/x/{seed}{suffix}"
        for seed in range(1, SEEDS + 1)
        for suffix in ("1", "2", "a", "b")
    ]
    for path in off_paths:
        pages[path] = _page(
            "Unrelated notice", ["Nothing here concerns the survey topic."], []
        )
    return pages, facts


def facts_in_evidence(facts: dict[str, str], evidence: dict) -> dict[str, str]:
    """Map each fact path to the anchor of the block holding its exact sentence."""
    found: dict[str, str] = {}
    blocks = [
        (f"{source['id']}#{block['id']}", scoring.normalize(block["text"]))
        for source in evidence.get("sources", [])
        for block in source["blocks"]
    ]
    for path, fact in facts.items():
        needle = scoring.normalize(fact)
        for anchor, text in blocks:
            if needle in text:
                found[path] = anchor
                break
    return found


def build_report(found: dict[str, str], facts: dict[str, str]) -> str:
    return "".join(f'"{facts[path]}" [{anchor}]\n' for path, anchor in found.items())


def summarize(rows: Sequence[dict]) -> dict:
    summary: dict[str, dict] = {}
    for depth in dict.fromkeys(row["depth"] for row in rows):
        part = [row for row in rows if row["depth"] == depth]
        claims = sum(row["claims_total"] for row in part)
        summary[depth] = {
            "topics": len(part),
            "sources_collected_mean": scoring.mean(
                [row["sources_collected"] for row in part]
            ),
            "relevance_mean": scoring.mean([row["relevance"] for row in part]),
            "fact_coverage_mean": scoring.mean([row["fact_coverage"] for row in part]),
            "claims_verified_share": scoring.ratio(
                sum(row["claims_verified"] for row in part), claims
            ),
            "elapsed_seconds_mean": scoring.mean(
                [row["elapsed_seconds"] for row in part]
            ),
            "requests_mean": scoring.mean([row["requests_total"] for row in part]),
            "index_tokens_mean": scoring.mean([row["index_tokens"] for row in part]),
            "pack_tokens_mean": scoring.mean([row["pack_tokens"] for row in part]),
        }
    return summary


def pack_tokens(run: Path, encoder) -> tuple[int | None, int | None]:
    if encoder is None:
        return None, None
    index = scoring.count_tokens(
        (run / "INDEX.md").read_text(encoding="utf-8"), encoder
    )
    total = sum(
        scoring.count_tokens(path.read_text(encoding="utf-8"), encoder)
        for path in sorted(run.rglob("*"))
        if path.is_file() and path.suffix in {".md", ".json"}
    )
    return index, total


def check_claims(report: Path, run: Path) -> int:
    """Run eatlas check and return the verified count, after checking its exit code."""
    command, _ = cli_command()
    check = subprocess.run(
        [*command, "check", str(report), "--run", str(run), "--json"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if check.returncode not in CHECK_EXIT_CODES:
        raise RuntimeError(
            f"check exited {check.returncode}: {check.stderr.strip()[-300:]}"
        )
    return json.loads(check.stdout)["counts"]["verified"]


def measure(index: int, depth: str, workdir: Path, encoder, origin) -> dict:
    """Collect one topic at one depth from an origin that is already serving it."""
    topic = TOPICS[index]
    _, facts = site(index)
    port = origin.port
    seeds = [
        {"url": f"http://{topic['host']}:{port}/s{n}", "why": "synthetic seed"}
        for n in range(1, SEEDS + 1)
    ]
    seeds_file = workdir / f"seeds-{index}.json"
    seeds_file.write_text(json.dumps(seeds), encoding="utf-8")
    run = workdir / f"run-{index}-{depth}"
    command = [
        sys.executable,
        str(BENCH / "collect_cli.py"),
        str(port),
        topic["host"],
        "collect",
        "--seeds",
        str(seeds_file),
        "--topic",
        topic["phrase"],
        "--depth",
        depth,
        "--allow-http",
        "--out",
        str(run),
        "--json",
    ]
    requests_before = origin.stats()["requests_total"]
    started = time.perf_counter()
    done = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
        env={**os.environ, "EATLAS_FIXED_CLOCK": CLOCK},
    )
    elapsed = time.perf_counter() - started
    requests = origin.stats()["requests_total"] - requests_before
    if done.returncode not in {0, 3}:
        raise RuntimeError(
            f"collect exited {done.returncode}: {done.stderr.strip()[-300:]}"
        )
    manifest = json.loads((run / "MANIFEST.json").read_bytes())
    evidence = json.loads((run / "evidence.json").read_bytes())
    ok = [source for source in manifest["sources"] if source["outcome"] == "ok"]
    relevant = [s for s in ok if is_relevant(urlsplit(s["final_url"] or s["url"]).path)]
    found = facts_in_evidence(facts, evidence)
    # Measure the pack before anything else is written near it. The report
    # lives outside the run directory so it is never counted as pack tokens.
    index_tokens, total_tokens = pack_tokens(run, encoder)
    claims_verified = 0
    if found:
        report = workdir / f"report-{index}-{depth}.md"
        report.write_text(build_report(found, facts), encoding="utf-8", newline="\n")
        claims_verified = check_claims(report, run)
    return {
        "topic": topic["phrase"],
        "depth": depth,
        "sources_collected": len(ok),
        "relevance": scoring.ratio(len(relevant), len(ok)),
        "fact_coverage": scoring.ratio(len(found), len(facts)),
        "claims_total": len(found),
        "claims_verified": claims_verified,
        "elapsed_seconds": round(elapsed, 3),
        "requests_total": requests,
        "index_tokens": index_tokens,
        "pack_tokens": total_tokens,
    }


def run_research(smoke: bool, encoder) -> list[dict]:
    import tempfile

    indexes = range(1) if smoke else range(len(TOPICS))
    rows = []
    with tempfile.TemporaryDirectory(prefix="eatlas-research-") as directory:
        for index in indexes:
            pages, _ = site(index)
            # One origin per topic serves all three depths.
            origin = Origin(
                [TOPICS[index]["host"]], 0.0, lambda host, path, p=pages: p.get(path)
            )
            origin.start()
            try:
                for depth in DEPTHS:
                    rows.append(measure(index, depth, Path(directory), encoder, origin))
            finally:
                origin.stop()
    return rows
