"""Every number in bench/README.md comes from a committed result file."""

from __future__ import annotations

import json

import pytest
from _tools import BENCH, load_bench

RESULTS = BENCH / "results"
BEGIN, END = "<!-- results:begin -->\n", "<!-- results:end -->"


@pytest.fixture(scope="module")
def render():
    return load_bench("render")


def test_every_result_file_exists_and_is_sorted_json_with_lf():
    for name in ("quality", "citations", "perf", "research", "install"):
        data = (RESULTS / f"{name}.json").read_bytes()
        assert b"\r" not in data and data.endswith(b"\n"), name
        loaded = json.loads(data)
        assert (
            data.decode("utf-8") == json.dumps(loaded, indent=2, sort_keys=True) + "\n"
        )
        assert loaded["environment"]["python"], name


def test_rendered_tables_quote_the_result_files(render):
    text = render.render_results(RESULTS)
    quality = json.loads((RESULTS / "quality.json").read_text(encoding="utf-8"))
    overall = quality["systems"]["evidence_atlas"]["overall"]
    assert f"{overall['block_recall']:.3f}" in text
    assert "results/quality.json" in text and "results/perf.json" in text
    assert "results/research.json" in text and "results/install.json" in text
    assert "results/citations.json" in text
    assert "synthetic" in text.lower()
    # L17: each section states its own token status; the old check was vacuous.
    tokens = quality["tokens"]
    if tokens["status"] == "measured":
        assert f"Tokens ({tokens['tokenizer']}, indicative): raw HTML " in text
    else:
        assert f"Tokens: {tokens['status']}." in text
    research = json.loads((RESULTS / "research.json").read_text(encoding="utf-8"))
    assert f"Tokens: {research['tokens']['status']}." in text


def test_readme_results_block_matches_the_committed_results(render):
    readme = (BENCH / "README.md").read_text(encoding="utf-8")
    start = readme.index(BEGIN) + len(BEGIN)
    stop = readme.index(END)
    assert readme[start:stop] == render.render_results(RESULTS), (
        "bench/README.md is stale; run python bench/render.py"
    )


def test_readme_states_method_limits_and_the_commands(render):
    readme = (BENCH / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "indicative",
        "synthetic",
        "python bench/run.py quality",
        "python bench/run.py perf",
        "python bench/run.py research",
        "python bench/run.py install",
        "python bench/make_corpus.py",
    ):
        assert phrase in readme, phrase
