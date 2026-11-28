"""M4 benchmark runner: quality report and the seeded citation record."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from _tools import BENCH, ROOT, load_bench

KINDS = ["article", "card", "docs", "table"]


@pytest.fixture(scope="module")
def run():
    return load_bench("run")


@pytest.fixture(scope="module")
def quality(run, tmp_path_factory):
    target = tmp_path_factory.mktemp("quality") / "quality.json"
    code = run.main(["quality", "--per-kind", "2", "--no-tokens", "--out", str(target)])
    assert code == 0
    return target, json.loads(target.read_bytes())


def test_quality_report_has_both_systems_for_every_kind(quality):
    _, report = quality
    assert report["schema"] == "bench-quality/1"
    assert report["corpus"]["fixtures"] == 8
    assert sorted(report["corpus"]["kinds"]) == KINDS
    for system in ("evidence_atlas", "trafilatura_baseline"):
        data = report["systems"][system]
        assert sorted(data["by_kind"]) == KINDS
        for part in (data["overall"], *data["by_kind"].values()):
            assert set(part) >= {
                "block_recall",
                "boilerplate_precision",
                "boilerplate_leaks",
                "units_retained",
            }
            assert 0 <= part["block_recall"] <= 1
            assert (
                part["boilerplate_precision"] is None
                or 0 <= part["boilerplate_precision"] <= 1
            )


def test_quality_report_scores_the_table_goldens(quality):
    _, report = quality
    tables = report["tables"]
    assert tables["tables_expected"] >= 2
    assert 0 <= tables["tables_exact"] <= tables["tables_expected"]
    assert 0 <= tables["cells_matched"] <= tables["cells_expected"]


def test_quality_report_marks_tokens_not_measured_when_disabled(quality):
    _, report = quality
    assert report["tokens"]["status"].startswith("not measured")
    assert "label" in report["tokens"] and "indicative" in report["tokens"]["label"]


def test_quality_report_lists_each_fixture_in_sorted_order(quality):
    _, report = quality
    files = [item["file"] for item in report["per_fixture"]]
    assert files == sorted(files) and len(files) == 8
    assert all(
        "evidence_atlas" in item and "trafilatura_baseline" in item
        for item in report["per_fixture"]
    )


def test_quality_report_records_the_environment_and_stays_portable(quality):
    path, report = quality
    env = report["environment"]
    assert {"python", "platform", "evidence_atlas", "trafilatura"} <= set(env)
    data = path.read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    text = data.decode("utf-8")
    assert text == json.dumps(report, indent=2, sort_keys=True) + "\n"
    assert str(ROOT) not in text


def test_quality_report_is_repeatable(run, quality, tmp_path):
    first, _ = quality
    second = tmp_path / "again.json"
    assert (
        run.main(["quality", "--per-kind", "2", "--no-tokens", "--out", str(second)])
        == 0
    )
    assert second.read_bytes() == first.read_bytes()


def test_unavailable_tokenizer_is_reported_not_substituted(run, monkeypatch):
    def fail():
        raise RuntimeError("no network for the tokenizer data")

    monkeypatch.setattr(run, "load_encoder", fail)
    encoder, status = run.token_encoder(enabled=True)
    assert encoder is None
    assert status.startswith("not measured") and "no network" in status


def test_a_working_tokenizer_reports_measured(run, monkeypatch):
    class Encoder:
        def encode(self, text):
            return text.split()

    monkeypatch.setattr(run, "load_encoder", Encoder)
    encoder, status = run.token_encoder(enabled=True)
    assert encoder is not None and status == "measured"


LINE = (
    "100 seeded reports: 100 injected errors correctly detected, 0 invalid claims "
    "marked verified, 100 valid controls verified, 0 false alarms, precision=100.0%, "
    "recall=100.0%"
)


def test_seeded_citation_summary_line_is_parsed(run):
    assert run.parse_citation_summary(f"noise\n{LINE}\n.") == {
        "reports": 100,
        "errors_detected": 100,
        "false_verifications": 0,
        "controls_verified": 100,
        "false_alarms": 0,
        "precision_percent": 100.0,
        "recall_percent": 100.0,
    }


def test_missing_citation_summary_is_an_error(run):
    with pytest.raises(ValueError, match="summary line"):
        run.parse_citation_summary("no summary here")


def test_command_line_entry_point_lists_subcommands():
    result = subprocess.run(
        [sys.executable, str(BENCH / "run.py"), "--help"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0
    assert "quality" in result.stdout and "citations" in result.stdout
