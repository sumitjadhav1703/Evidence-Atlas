"""Performance measurements: startup, a 500 KB capture, and a 20-URL collection.

Timing varies between runs and machines. Reports say what was measured and
where. The collection uses controlled loopback origins and the production
network guard, so it measures the scheduler and parser, not a real network.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BENCH = Path(__file__).resolve().parent
CLOCK = "2025-05-11T12:30:00Z"
LIMITS = {"global_concurrency": 6, "per_origin_concurrency": 2}
TARGETS = {"startup_ms": 300, "capture_seconds": 1.5, "peak_memory_mib": 300}

# Runs the measured command and writes its peak RSS and wall time to the file
# named by argv[1], so the measurement never mixes with the child's stderr.
WRAPPER = """
import json, subprocess, sys, time
try:
    import resource
except ImportError:
    resource = None
started = time.perf_counter()
result = subprocess.run(sys.argv[2:], check=False)
wall = time.perf_counter() - started
rss = None
if resource is not None:
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
with open(sys.argv[1], "w", encoding="utf-8") as stream:
    json.dump({"rss": rss, "wall": wall}, stream)
sys.exit(result.returncode)
"""


# --- timing and memory math -------------------------------------------------


def percentile(values: Sequence[float], percent: float) -> float:
    """Nearest-rank percentile."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    rank = max(1, math.ceil(percent / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize_seconds(values: Sequence[float]) -> dict:
    millis = [value * 1000 for value in values]
    return {
        "runs": len(millis),
        "min_ms": round(min(millis), 1),
        "median_ms": round(statistics.median(millis), 1),
        "p95_ms": round(percentile(millis, 95), 1),
        "max_ms": round(max(millis), 1),
    }


def rss_to_mib(raw: int, platform_name: str) -> float:
    """ru_maxrss is bytes on macOS and KiB elsewhere."""
    size = raw if platform_name == "darwin" else raw * 1024
    return round(size / (1024 * 1024), 1)


def memory_status(raw: int | None, platform_name: str) -> tuple[float | None, str]:
    if raw is None:
        return None, "not measured: no portable peak-memory method on this platform"
    return rss_to_mib(raw, platform_name), "measured"


class PeakCounter:
    """Thread-safe count of active items with global and per-key peaks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: Counter[str] = Counter()
        self.current = 0
        self.global_peak = 0
        self.key_peaks: dict[str, int] = {}

    def enter(self, key: str) -> None:
        with self._lock:
            self._active[key] += 1
            self.current += 1
            self.global_peak = max(self.global_peak, self.current)
            self.key_peaks[key] = max(self.key_peaks.get(key, 0), self._active[key])

    def exit(self, key: str) -> None:
        with self._lock:
            if self._active[key] <= 0:
                raise ValueError(f"{key} is not active")
            self._active[key] -= 1
            self.current -= 1


# --- synthetic inputs -------------------------------------------------------


def synthetic_page(target_bytes: int) -> bytes:
    """A deterministic article of at least target_bytes."""
    head = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        "<title>Synthetic field report</title></head>\n<body><main><article>"
        "<h1>Synthetic field report</h1>\n"
    )
    parts = [head]
    size = len(parts[0].encode())
    number = 0
    while size < target_bytes:
        number += 1
        paragraph = (
            f"<p>Paragraph {number}: volunteers logged {number * 7 % 101} observations "
            f"near station {number % 13} and compared them with record {number * 3 % 89}. "
            f"Notes for day {number % 31} mention light wind and clear sky over the marsh.</p>\n"
        )
        parts.append(paragraph)
        size += len(paragraph.encode())
    parts.append("</article></main></body></html>\n")
    return "".join(parts).encode("utf-8")


def workload_seeds(hosts: Sequence[str], per_origin: int, port: int) -> list[dict]:
    return [
        {"url": f"http://{host}:{port}/page-{number}", "why": "benchmark seed"}
        for host in hosts
        for number in range(1, per_origin + 1)
    ]


def default_page(host: str, path: str) -> bytes | None:
    if not path.startswith("/page-"):
        return None
    label = path.removeprefix("/page-")
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>Benchmark page {label} on {host}</title></head><body><main><article>"
        f"<h1>Benchmark page {label} on {host}</h1>"
        f"<p>This controlled page {label} on {host} reports synthetic survey counts "
        "and explains how volunteers repeated the route on separate mornings.</p>"
        "<p>The text exists only to give the parser and scheduler real work.</p>"
        "</article></main></body></html>\n"
    ).encode()


# --- controlled origin ------------------------------------------------------


class OriginServer(ThreadingHTTPServer):
    """A threading server with a listen backlog deep enough for bursts of dials."""

    daemon_threads = True
    request_queue_size = 64


class Origin:
    """Loopback HTTP server that answers for several virtual hosts and counts overlap."""

    def __init__(
        self,
        hosts: Sequence[str],
        delay: float = 0.0,
        page_for: Callable[[str, str], bytes | None] = default_page,
    ) -> None:
        self.hosts = {host.lower() for host in hosts}
        self.delay = delay
        self.page_for = page_for
        self.port = 0
        self._counter = PeakCounter()
        self._lock = threading.Lock()
        self._requests: Counter[str] = Counter()
        self._unknown = 0
        self._server: OriginServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        origin = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def do_GET(self):
                host = self.headers.get("Host", "").rsplit(":", 1)[0].lower()
                if host not in origin.hosts:
                    with origin._lock:
                        origin._unknown += 1
                    self._reply(404, b"unknown host", "text/plain")
                    return
                origin._counter.enter(host)
                try:
                    with origin._lock:
                        origin._requests[host] += 1
                    if origin.delay:
                        time.sleep(origin.delay)
                    if self.path == "/robots.txt":
                        self._reply(200, b"User-agent: *\nDisallow:\n", "text/plain")
                        return
                    body = origin.page_for(host, self.path)
                    if body is None:
                        self._reply(404, b"not found", "text/plain")
                    else:
                        self._reply(200, body, "text/html; charset=utf-8")
                finally:
                    origin._counter.exit(host)

            def _reply(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self._server = OriginServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def stats(self) -> dict:
        return {
            "requests_total": sum(self._requests.values()),
            "requests_by_host": dict(sorted(self._requests.items())),
            "unknown_host_requests": self._unknown,
            "peak_global_concurrency": self._counter.global_peak,
            "peak_origin_concurrency": dict(sorted(self._counter.key_peaks.items())),
        }


# --- measurements -----------------------------------------------------------


def run_with_peak_rss(
    command: Sequence[str], env: dict | None = None, timeout: int = 300
):
    """Run a command and return (returncode, stdout, stderr, peak raw ru_maxrss or None)."""
    code, stdout, stderr, measured = run_measured(command, env, timeout)
    return code, stdout, stderr, measured["rss"]


def run_measured(command: Sequence[str], env: dict | None = None, timeout: int = 300):
    """Run a command through the wrapper. Return (code, stdout, stderr, measurement).

    The measurement holds the peak RSS (None without the resource module) and
    the child's own wall time, read from a temporary file.
    """
    handle, report = tempfile.mkstemp(prefix="eatlas-perf-", suffix=".json")
    os.close(handle)
    try:
        result = subprocess.run(
            [sys.executable, "-c", WRAPPER, report, *command],
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=timeout,
        )
        text = Path(report).read_text(encoding="utf-8")
    finally:
        Path(report).unlink(missing_ok=True)
    measured = json.loads(text) if text else {"rss": None, "wall": None}
    return result.returncode, result.stdout, result.stderr, measured


def cli_command() -> tuple[list[str], str]:
    script = Path(sys.executable).parent / (
        "eatlas.exe" if os.name == "nt" else "eatlas"
    )
    if script.exists():
        return [str(script)], "eatlas"
    return [sys.executable, "-m", "evidence_atlas"], "python -m evidence_atlas"


def measure_startup(runs: int) -> dict:
    command, label = cli_command()
    durations = []
    for _ in range(runs + 1):
        started = time.perf_counter()
        result = subprocess.run(
            [*command, "--version"], capture_output=True, check=False, timeout=60
        )
        durations.append(time.perf_counter() - started)
        if result.returncode != 0:
            raise RuntimeError(f"{label} --version exited {result.returncode}")
    first, rest = durations[0], durations[1:]
    summary = summarize_seconds(rest)
    return {
        "command": f"{label} --version",
        "first_run_ms": round(first * 1000, 1),
        **summary,
        "target_ms": TARGETS["startup_ms"],
        "met": summary["median_ms"] <= TARGETS["startup_ms"],
    }


def measure_capture(target_bytes: int, repeats: int, workdir: Path) -> dict:
    from evidence_atlas.capture import capture_source
    from evidence_atlas.models import Evidence, Limits
    from evidence_atlas.pack import create

    data = synthetic_page(target_bytes)
    durations = []
    blocks = 0
    for index in range(repeats):
        started = time.perf_counter()
        source = capture_source(
            data,
            "html",
            source_id="S1",
            title="synthetic.html",
            fetched_at=CLOCK,
            capped=False,
            high_recall=False,
        )
        evidence = Evidence(
            created_at=CLOCK,
            limits=Limits(max_bytes=5 * 1024 * 1024, caps_applied=[]),
            sources=[source],
        )
        create(workdir / f"in-process-{index}", evidence)
        durations.append(time.perf_counter() - started)
        blocks = len(source.blocks)
    page = workdir / "synthetic.html"
    page.write_bytes(data)
    command, _ = cli_command()
    # Wall time is measured inside the wrapper, around the CLI process only.
    code, _, stderr, measured = run_measured(
        [*command, "capture", str(page), "--out", str(workdir / "cli-run"), "--json"],
        env={**os.environ, "EATLAS_FIXED_CLOCK": CLOCK},
    )
    wall, raw = measured["wall"], measured["rss"]
    if code != 0:
        raise RuntimeError(f"capture exited {code}: {stderr}")
    peak, status = memory_status(raw, sys.platform)
    median = statistics.median(durations)
    return {
        "input_bytes": len(data),
        "blocks": blocks,
        "in_process_runs": repeats,
        "in_process_seconds": round(median, 3),
        "cli_wall_seconds": round(wall, 3),
        "peak_rss_mib": peak,
        "memory": status,
        "target_seconds": TARGETS["capture_seconds"],
        "met": median <= TARGETS["capture_seconds"],
    }


def collect_failure_status(code: int, stderr: str) -> str:
    return f"failed: collect exited {code}: {stderr.strip()[-300:]}"


def measure_collect(origins: int, per_origin: int, delay: float, workdir: Path) -> dict:
    hosts = [f"origin{number}.test" for number in range(1, origins + 1)]
    urls = origins * per_origin
    result = {
        "urls_requested": urls,
        "origins": origins,
        "delay_ms": round(delay * 1000),
        "depth": "standard with --scope seeds-only",
        "transport": "controlled loopback origins through the production network guard",
    }
    server = Origin(hosts, delay)
    try:
        server.start()
    except OSError as error:
        return {**result, "status": f"not measured: loopback bind failed ({error})"}
    try:
        seeds = workdir / "seeds.json"
        seeds.write_text(
            json.dumps(workload_seeds(hosts, per_origin, server.port)), encoding="utf-8"
        )
        command = [
            sys.executable,
            str(BENCH / "collect_cli.py"),
            str(server.port),
            ",".join(hosts),
            "collect",
            "--seeds",
            str(seeds),
            "--topic",
            "benchmark pages",
            "--depth",
            "standard",
            "--scope",
            "seeds-only",
            "--max-urls",
            str(urls),
            "--allow-http",
            "--out",
            str(workdir / "collect-run"),
            "--json",
        ]
        code, stdout, stderr, measured = run_measured(
            command, env={**os.environ, "EATLAS_FIXED_CLOCK": CLOCK}
        )
        elapsed, raw = measured["wall"], measured["rss"]
    finally:
        server.stop()
    if code != 0:
        return {**result, "status": collect_failure_status(code, stderr)}
    counts = json.loads(stdout)["counts"]
    stats = server.stats()
    peak, memory = memory_status(raw, sys.platform)
    return {
        **result,
        "status": "measured",
        "elapsed_seconds": round(elapsed, 3),
        "includes": "interpreter start, robots checks and page fetches",
        "pages_ok": counts.get("ok", 0),
        "requests_total": stats["requests_total"],
        "requests_by_host": stats["requests_by_host"],
        "peak_global_concurrency": stats["peak_global_concurrency"],
        "peak_origin_concurrency": max(
            stats["peak_origin_concurrency"].values(), default=0
        ),
        "peak_rss_mib": peak,
        "memory": memory,
        "target_peak_mib": TARGETS["peak_memory_mib"],
        "met_memory": None if peak is None else peak <= TARGETS["peak_memory_mib"],
    }


def run_perf(smoke: bool, env: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="eatlas-perf-") as directory:
        workdir = Path(directory)
        startup = measure_startup(3 if smoke else 20)
        capture = measure_capture(
            50 * 1024 if smoke else 500 * 1024, 3 if smoke else 5, workdir
        )
        collect = (
            measure_collect(2, 3, 0.05, workdir)
            if smoke
            else measure_collect(5, 4, 0.15, workdir)
        )
    return {
        "schema": "bench-perf/1",
        "smoke": smoke,
        "environment": env,
        "note": "timings vary by machine and load; compare with the targets, not with other runs",
        "limits": dict(LIMITS),
        "cli_startup": startup,
        "capture_500kb": capture,
        "collect_20": collect,
    }
