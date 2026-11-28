"""M4 performance harness: timing math, concurrency counters and the controlled origin."""

from __future__ import annotations

import errno
import http.client
import json
import threading

import pytest
from _tools import load_bench


@pytest.fixture(scope="module")
def perf():
    return load_bench("perf")


@pytest.fixture(scope="module")
def run():
    return load_bench("run")


def test_percentile_uses_nearest_rank(perf):
    values = [10, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert perf.percentile(values, 50) == 5
    assert perf.percentile(values, 95) == 10
    assert perf.percentile(values, 100) == 10
    assert perf.percentile([7], 95) == 7
    with pytest.raises(ValueError, match="no values"):
        perf.percentile([], 50)


def test_summarize_reports_milliseconds(perf):
    summary = perf.summarize_seconds([0.4, 0.1, 0.3, 0.2])
    assert summary == {
        "runs": 4,
        "min_ms": 100.0,
        "median_ms": 250.0,
        "p95_ms": 400.0,
        "max_ms": 400.0,
    }


def test_rss_units_differ_by_platform(perf):
    assert perf.rss_to_mib(104857600, "darwin") == 100.0
    assert perf.rss_to_mib(102400, "linux") == 100.0


def test_peak_counter_tracks_global_and_per_key_peaks(perf):
    counter = perf.PeakCounter()
    counter.enter("a")
    counter.enter("a")
    counter.enter("b")
    assert counter.global_peak == 3
    counter.exit("a")
    counter.enter("b")
    counter.exit("b")
    counter.exit("b")
    counter.exit("a")
    assert counter.global_peak == 3
    assert counter.key_peaks == {"a": 2, "b": 2}
    assert counter.current == 0
    with pytest.raises(ValueError, match="not active"):
        counter.exit("a")


def test_synthetic_page_is_deterministic_and_sized(perf):
    page = perf.synthetic_page(500 * 1024)
    assert 500 * 1024 <= len(page) <= 500 * 1024 * 1.02
    assert page == perf.synthetic_page(500 * 1024)
    text = page.decode("utf-8")
    assert "<h1>" in text and b"\r" not in page


def test_workload_seeds_spread_urls_across_origins(perf):
    seeds = perf.workload_seeds(["a.test", "b.test"], per_origin=3, port=8123)
    assert len(seeds) == 6
    assert seeds[0] == {"url": "http://a.test:8123/page-1", "why": "benchmark seed"}
    assert {seed["url"].split("/")[2] for seed in seeds} == {
        "a.test:8123",
        "b.test:8123",
    }
    assert len({seed["url"] for seed in seeds}) == 6


def test_memory_is_not_measured_without_the_resource_module(perf):
    value, status = perf.memory_status(None, "win32")
    assert value is None and status.startswith("not measured")
    value, status = perf.memory_status(104857600, "darwin")
    assert value == 100.0 and status == "measured"


def bind_or_skip(perf, **options):
    origin = perf.Origin(**options)
    try:
        origin.start()
    except OSError as error:
        if error.errno in {errno.EPERM, errno.EACCES}:
            pytest.skip("this sandbox forbids loopback binds")
        raise
    return origin


def fetch(port, host, path="/robots.txt"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request("GET", path, headers={"Host": f"{host}:{port}"})
    response = connection.getresponse()
    response.read()
    connection.close()
    return response.status


def test_origin_counts_requests_and_overlap_per_host(perf):
    origin = bind_or_skip(perf, hosts=["a.test", "b.test"], delay=0.2)
    try:
        statuses = []

        def worker(host):
            statuses.append(fetch(origin.port, host, "/page-1"))

        threads = [
            threading.Thread(target=worker, args=(host,))
            for host in ("a.test", "a.test", "a.test", "b.test")
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert statuses == [200] * 4
        assert fetch(origin.port, "unknown.test") == 404
    finally:
        origin.stop()
    stats = origin.stats()
    assert stats["requests_total"] == 4
    assert stats["requests_by_host"] == {"a.test": 3, "b.test": 1}
    assert stats["unknown_host_requests"] == 1
    assert stats["peak_global_concurrency"] >= 2
    assert stats["peak_origin_concurrency"]["a.test"] >= 2
    json.dumps(stats)


def test_origin_serves_robots_that_allow_everything(perf):
    origin = bind_or_skip(perf, hosts=["a.test"], delay=0.0)
    try:
        connection = http.client.HTTPConnection("127.0.0.1", origin.port, timeout=10)
        connection.request(
            "GET", "/robots.txt", headers={"Host": f"a.test:{origin.port}"}
        )
        body = connection.getresponse().read().decode()
        connection.close()
    finally:
        origin.stop()
    assert "User-agent: *" in body and "Disallow:" in body


def test_perf_smoke_measures_startup_capture_and_collection(run, tmp_path):
    out = tmp_path / "perf.json"
    code = run.main(["perf", "--smoke", "--out", str(out)])
    report = json.loads(out.read_bytes())
    assert code == 0
    assert report["schema"] == "bench-perf/1" and report["smoke"] is True
    startup = report["cli_startup"]
    assert startup["runs"] == 3 and startup["target_ms"] == 300
    assert isinstance(startup["met"], bool)
    capture = report["capture_500kb"]
    assert capture["target_seconds"] == 1.5 and capture["input_bytes"] > 0
    assert capture["in_process_seconds"] > 0
    collect = report["collect_20"]
    if collect["status"].startswith("not measured: loopback bind failed"):
        pytest.skip(collect["status"])
    assert collect["status"] == "measured", collect["status"]
    assert collect["urls_requested"] == 6 and collect["origins"] == 2
    assert collect["pages_ok"] == 6
    assert collect["requests_total"] >= 6
    assert 1 <= collect["peak_origin_concurrency"] <= 2
    assert 1 <= collect["peak_global_concurrency"] <= 6
    assert report["limits"] == {"global_concurrency": 6, "per_origin_concurrency": 2}


def test_a_failed_collection_is_reported_as_failed_not_unmeasured(perf):
    status = perf.collect_failure_status(3, "boom\n" * 200)
    assert status.startswith("failed: collect exited 3")
    assert len(status) < 400
    assert not status.startswith("not measured")
