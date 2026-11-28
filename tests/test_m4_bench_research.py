"""M4 research-workflow measurement on deterministic synthetic sites."""

from __future__ import annotations

import errno
import json
import socket

import pytest
from _tools import load_bench


@pytest.fixture(scope="module")
def research():
    return load_bench("research")


@pytest.fixture(scope="module")
def run():
    return load_bench("run")


def test_there_are_ten_fixed_topics_with_distinct_hosts(research):
    topics = research.TOPICS
    assert len(topics) == 10
    assert len({topic["host"] for topic in topics}) == 10
    assert len({topic["phrase"] for topic in topics}) == 10
    assert all(topic["host"].endswith(".test") for topic in topics)


def test_site_has_eight_seeds_and_fifty_six_relevant_pages(research):
    pages, facts = research.site(0)
    relevant = [path for path in pages if research.is_relevant(path)]
    assert len(relevant) == 56 and len(facts) == 56
    assert len({fact for fact in facts.values()}) == 56
    assert [path for path in relevant if path.count("/") == 1] == [
        f"/s{n}" for n in range(1, 9)
    ]
    assert any(not research.is_relevant(path) for path in pages)
    for path, fact in facts.items():
        assert fact in pages[path].decode("utf-8")


def test_site_is_deterministic_and_distinct_per_topic(research):
    assert research.site(3) == research.site(3)
    first, second = research.site(0)[1], research.site(1)[1]
    assert not set(first.values()) & set(second.values())


def test_seeds_link_to_relevant_and_irrelevant_pages(research):
    pages, _ = research.site(0)
    seed = pages["/s1"].decode("utf-8")
    assert 'href="/s1/a"' in seed and 'href="/s1/b"' in seed
    assert 'href="/x/11"' in seed and 'href="/x/12"' in seed
    deepest = pages["/s1/a/1"].decode("utf-8")
    assert "<a " not in deepest


def evidence(blocks):
    return {"sources": [{"id": "S2", "blocks": blocks}]}


def test_facts_are_found_by_exact_block_text(research):
    blocks = [
        {"id": "B1", "text": "Heading"},
        {"id": "B2", "text": "At the marsh, volunteers recorded 41 birds on day 3."},
    ]
    found = research.facts_in_evidence(
        {
            "/a": "At the marsh, volunteers recorded 41 birds on day 3.",
            "/b": "Absent fact.",
        },
        evidence(blocks),
    )
    assert found == {"/a": "S2#B2"}


def test_report_cites_each_found_fact_with_its_anchor(research):
    report = research.build_report({"/a": "S2#B2"}, {"/a": "Fact A.", "/b": "Fact B."})
    assert report == '"Fact A." [S2#B2]\n'
    assert research.build_report({}, {"/a": "Fact A."}) == ""


def test_summary_averages_by_depth(research):
    rows = [
        {
            "topic": "t1",
            "depth": "quick",
            "sources_collected": 8,
            "relevance": 1.0,
            "fact_coverage": 0.1,
            "claims_total": 8,
            "claims_verified": 8,
            "elapsed_seconds": 1.0,
            "requests_total": 9,
            "index_tokens": 100,
            "pack_tokens": 1000,
        },
        {
            "topic": "t2",
            "depth": "quick",
            "sources_collected": 8,
            "relevance": 0.5,
            "fact_coverage": 0.3,
            "claims_total": 8,
            "claims_verified": 6,
            "elapsed_seconds": 3.0,
            "requests_total": 11,
            "index_tokens": 200,
            "pack_tokens": 3000,
        },
        {
            "topic": "t1",
            "depth": "deep",
            "sources_collected": 40,
            "relevance": 1.0,
            "fact_coverage": 0.7,
            "claims_total": 40,
            "claims_verified": 40,
            "elapsed_seconds": 5.0,
            "requests_total": 45,
            "index_tokens": None,
            "pack_tokens": None,
        },
    ]
    summary = research.summarize(rows)
    assert list(summary) == ["quick", "deep"]
    quick = summary["quick"]
    assert quick["topics"] == 2
    assert quick["sources_collected_mean"] == 8.0
    assert quick["relevance_mean"] == 0.75
    assert quick["fact_coverage_mean"] == 0.2
    assert quick["claims_verified_share"] == 0.875
    assert quick["elapsed_seconds_mean"] == 2.0
    assert quick["index_tokens_mean"] == 150.0
    assert summary["deep"]["index_tokens_mean"] is None


def loopback_available():
    try:
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        probe.close()
    except OSError as error:
        if error.errno in {errno.EPERM, errno.EACCES}:
            return False
        raise
    return True


@pytest.mark.skipif(
    not loopback_available(), reason="loopback binds are forbidden here"
)
def test_smoke_run_collects_each_depth_and_verifies_its_claims(run, tmp_path):
    out = tmp_path / "research.json"
    code = run.main(["research", "--smoke", "--no-tokens", "--out", str(out)])
    report = json.loads(out.read_bytes())
    assert code == 0
    assert report["schema"] == "bench-research/1"
    assert "synthetic" in report["label"]
    rows = {row["depth"]: row for row in report["rows"]}
    assert list(rows) == ["quick", "standard", "deep"]
    assert rows["quick"]["sources_collected"] == 8
    assert 8 < rows["standard"]["sources_collected"] <= 20
    assert (
        rows["standard"]["sources_collected"] < rows["deep"]["sources_collected"] <= 40
    )
    for row in rows.values():
        assert row["relevance"] == 1.0
        assert row["claims_total"] > 0 and row["claims_verified"] == row["claims_total"]
        assert row["requests_total"] >= row["sources_collected"]
        assert row["index_tokens"] is None
    assert rows["quick"]["fact_coverage"] < rows["deep"]["fact_coverage"]
    assert report["tokens"]["status"].startswith("not measured")
    assert sorted(report["summary"]) == ["deep", "quick", "standard"]
