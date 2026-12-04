"""Audit Wave 5, task 5.2: benchmark harness regressions (H19, L17, M28, Section 10).

Nothing here opens a network connection. The research, install and collect
harnesses are driven through fakes, or through a subprocess whose audit hook
rejects any non-loopback socket before it is used.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest
from _tools import BENCH, ROOT, load_bench


@pytest.fixture(scope="module")
def research():
    return load_bench("research")


@pytest.fixture(scope="module")
def run():
    return load_bench("run")


@pytest.fixture(scope="module")
def render():
    return load_bench("render")


@pytest.fixture(scope="module")
def scoring():
    return load_bench("scoring")


@pytest.fixture(scope="module")
def install():
    return load_bench("install")


@pytest.fixture(scope="module")
def demo():
    return load_bench("demo")


# --- H19 and L17: research harness ------------------------------------------


class CharEncoder:
    """One token per character, so token counts equal text lengths."""

    def encode(self, text, **_options):
        return list(text)


class FakeOrigin:
    created: ClassVar[list[FakeOrigin]] = []

    def __init__(self, hosts, delay=0.0, page_for=None):
        self.hosts = hosts
        self.page_for = page_for
        self.port = 40001
        self.requests = 0
        self.started = self.stopped = 0
        FakeOrigin.created.append(self)

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def stats(self):
        return {"requests_total": self.requests}


PACK_FILES = {
    "INDEX.md": "# Index\n",
    "MANIFEST.json": None,
    "evidence.json": None,
    "evidence.md": "# Evidence\n",
}


class FakeProcesses:
    """Stand-in for subprocess.run: a fake `collect` writes a pack, `check` answers."""

    def __init__(self, research, check_code=0, check_stdout=None):
        self.research = research
        self.check_code = check_code
        self.check_stdout = check_stdout
        self.reports: list[Path] = []
        self.runs: list[Path] = []
        self.pack_chars: dict[Path, int] = {}

    def run(self, command, **_options):
        if "collect" in command:
            out = Path(command[command.index("--out") + 1])
            self.runs.append(out)
            origin = FakeOrigin.created[-1]
            origin.requests += 9
            _, facts = self.research.site(0)
            path, fact = next(iter(facts.items()))
            manifest = {"sources": [{"outcome": "ok", "url": path, "final_url": None}]}
            evidence = {
                "sources": [{"id": "S1", "blocks": [{"id": "B1", "text": fact}]}]
            }
            out.mkdir(parents=True)
            files = dict(PACK_FILES)
            files["MANIFEST.json"] = json.dumps(manifest)
            files["evidence.json"] = json.dumps(evidence)
            for name, text in files.items():
                (out / name).write_text(text, encoding="utf-8", newline="\n")
            self.pack_chars[out] = sum(len(text) for text in files.values())
            return subprocess.CompletedProcess(command, 0, "", "")
        if "check" in command:
            self.reports.append(Path(command[command.index("check") + 1]))
            stdout = self.check_stdout
            if stdout is None:
                stdout = json.dumps({"counts": {"verified": 1}})
            return subprocess.CompletedProcess(command, self.check_code, stdout, "")
        raise AssertionError(f"unexpected command {command}")


@pytest.fixture
def fake_research(research, monkeypatch):
    def install_fakes(**options):
        FakeOrigin.created.clear()
        processes = FakeProcesses(research, **options)
        monkeypatch.setattr(research, "Origin", FakeOrigin)
        monkeypatch.setattr(research, "subprocess", SimpleNamespace(run=processes.run))
        monkeypatch.setattr(research, "cli_command", lambda: (["eatlas"], "eatlas"))
        return processes

    return install_fakes


def test_h19_pack_tokens_do_not_count_the_benchmark_report(research, fake_research):
    processes = fake_research()
    rows = research.run_research(True, CharEncoder())
    assert [row["depth"] for row in rows] == list(research.DEPTHS)
    for row, run_dir in zip(rows, processes.runs, strict=True):
        assert row["pack_tokens"] == processes.pack_chars[run_dir], row
        assert row["claims_verified"] == 1
    for report in processes.reports:
        assert all(run_dir not in report.parents for run_dir in processes.runs)


def test_section10_one_origin_serves_all_three_depths_of_a_topic(
    research, fake_research
):
    fake_research()
    rows = research.run_research(True, None)
    assert len(FakeOrigin.created) == 1
    origin = FakeOrigin.created[0]
    assert origin.started == 1 and origin.stopped == 1
    # Requests are counted per depth, not accumulated across depths.
    assert [row["requests_total"] for row in rows] == [9, 9, 9]


def test_l17_a_failed_check_is_reported_before_its_output_is_parsed(
    research, fake_research
):
    fake_research(check_code=2, check_stdout="")
    with pytest.raises(RuntimeError, match="check exited 2"):
        research.run_research(True, None)


def test_l17_research_report_labels_its_own_token_counts(run, monkeypatch, tmp_path):
    # run.main imports the sibling module by its plain name.
    import research as imported

    monkeypatch.setattr(imported, "run_research", lambda smoke, encoder: [])
    out = tmp_path / "research.json"
    assert run.main(["research", "--smoke", "--no-tokens", "--out", str(out)]) == 0
    label = json.loads(out.read_bytes())["tokens"]["label"]
    assert "Trafilatura" not in label and "raw HTML" not in label
    assert "indicative" in label and "INDEX.md" in label
    assert "report" in label


def test_m28_print_research_tolerates_missing_means(run, capsys):
    part = {
        "topics": 1,
        "sources_collected_mean": None,
        "relevance_mean": None,
        "fact_coverage_mean": None,
        "claims_verified_share": None,
        "elapsed_seconds_mean": None,
        "requests_mean": None,
        "index_tokens_mean": None,
        "pack_tokens_mean": None,
    }
    report = {
        "label": "synthetic",
        "summary": {"quick": part},
        "tokens": {"status": "not measured"},
    }
    run.print_research(report)
    out = capsys.readouterr().out
    assert "quick" in out and "n/a" in out


# --- M28: citation summary ----------------------------------------------------


def test_m28_citation_summary_records_misclassified_errors(run):
    line = (
        "100 seeded reports: 99 injected errors correctly detected, 1 injected "
        "errors misclassified, 0 invalid claims marked verified, 100 valid controls "
        "verified, 0 false alarms, precision=100.0%, recall=99.0%"
    )
    summary = run.parse_citation_summary(line)
    assert summary["misclassified"] == 1
    assert summary["errors_detected"] == 99


# --- M28 and L17: README renderer ---------------------------------------------


def install_data(status="failed"):
    steps = [
        {"step": "uv tool install", "status": "ok", "exit_code": 0, "seconds": 1.0},
        {"step": "eatlas --version", "status": status, "exit_code": 3, "seconds": 0.4},
        {"step": "doctor", "status": "not run", "exit_code": None, "seconds": None},
    ]
    return {
        "environment": {"uv": "uv 0.0.0"},
        "path_tested": "fake",
        "runs": [{"cache": "cold cache", "steps": steps, "total_seconds": 1.4}],
        "untested": [],
    }


def test_m28_install_table_shows_failed_and_skipped_steps(render):
    text = "\n".join(render.install_section(install_data()))
    version_row = next(line for line in text.splitlines() if "eatlas --version" in line)
    assert "failed" in version_row, version_row
    doctor_row = next(line for line in text.splitlines() if "| doctor" in line)
    assert "not run" in doctor_row, doctor_row


@pytest.mark.parametrize(
    "readme",
    [
        "intro\n<!-- results:end -->\nmiddle\n<!-- results:begin -->\nold\n",
        "intro\nno markers here\n",
        "<!-- results:begin -->\na\n<!-- results:end -->\n<!-- results:begin -->\n",
    ],
    ids=["reversed", "missing", "duplicated"],
)
def test_l17_render_refuses_misplaced_result_markers(
    render, monkeypatch, tmp_path, readme
):
    (tmp_path / "README.md").write_text(readme, encoding="utf-8")
    monkeypatch.setattr(render, "BENCH", tmp_path)
    monkeypatch.setattr(render, "render_results", lambda *args: "NEW\n")
    with pytest.raises(ValueError, match="marker"):
        render.main()
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == readme


# --- M28: scoring edge cases ----------------------------------------------------


def test_m28_empty_needles_are_ignored(scoring):
    units = ["Real paragraph.", "Another paragraph."]
    assert scoring.clean_units(units, ["", "   "]) == (2, 2)
    assert scoring.boilerplate_leaks(["", " "], "Real paragraph.") == []
    assert scoring.recall(["", "Real paragraph."], "Real paragraph.") == (1, 1)


def test_m28_table_ids_are_scoped_to_their_source(scoring):
    def cell(table, text):
        spans = {"row": 1, "col": 1, "rowspan": 1, "colspan": 1, "header": False}
        return {"type": "table_cell", "table_id": table, "spans": spans, "text": text}

    evidence = {
        "sources": [
            {"id": "S1", "blocks": [cell("T1", "first")]},
            {"id": "S2", "blocks": [cell("T1", "second")]},
        ]
    }
    assert scoring.table_cells(evidence) == [
        [(1, 1, 1, 1, False, "first")],
        [(1, 1, 1, 1, False, "second")],
    ]


def test_m28_extra_captured_tables_are_counted(scoring):
    golden = [[(1, 1, 1, 1, False, "A")]]
    score = scoring.score_tables(golden, [golden[0], [(1, 1, 1, 1, False, "Z")]])
    assert score["tables_exact"] == 1
    assert score["tables_extra"] == 1
    assert scoring.score_tables(golden, golden)["tables_extra"] == 0


def test_section10_clean_units_matches_the_plain_substring_rule(scoring):
    units = ["a b c", "xx Footer yy", "Home | About", "plain", "a.b", "a+b"]
    needles = ["Footer", "Home | About", "a.b", "a+", "c"]
    normalized = [scoring.normalize(n) for n in needles]
    expected = sum(
        1 for unit in units if not any(n in scoring.normalize(unit) for n in normalized)
    )
    assert scoring.clean_units(units, needles) == (expected, len(units))


def test_section10_token_counts_accept_special_token_text(scoring):
    seen = {}

    class Encoder:
        def encode(self, text, **options):
            seen.update(options)
            return text.split()

    assert scoring.count_tokens("a <|endoftext|> b", Encoder()) == 3
    assert seen == {"disallowed_special": ()}


# --- M28 and L17: install harness -----------------------------------------------


def test_l17_profile_env_isolates_windows_dirs_and_scrubs_host_settings(
    install, tmp_path
):
    host = {
        "PATH": "/usr/bin",
        "HOME": "/real",
        "APPDATA": "C:\\Users\\real\\AppData\\Roaming",
        "LOCALAPPDATA": "C:\\Users\\real\\AppData\\Local",
        "UV_INDEX_URL": "https://index.invalid/simple",
        "UV_PYTHON": "/real/python",
        "PIP_INDEX_URL": "https://index.invalid/simple",
        "VIRTUAL_ENV": "/real/venv",
        "PYTHONPATH": "/real/lib",
        "CONDA_PREFIX": "/real/conda",
        "XDG_STATE_HOME": "/real/state",
        "EATLAS_SOMETHING": "1",
        "GITHUB_TOKEN": "secret",
        "SYSTEMROOT": "C:\\Windows",
    }
    env = install.profile_env(tmp_path / "profile", host, "/real/cache")
    for key in ("APPDATA", "LOCALAPPDATA", "XDG_STATE_HOME"):
        assert str(tmp_path) in env[key], key
    for key in (
        "UV_INDEX_URL",
        "UV_PYTHON",
        "PIP_INDEX_URL",
        "VIRTUAL_ENV",
        "PYTHONPATH",
        "CONDA_PREFIX",
        "EATLAS_SOMETHING",
        "GITHUB_TOKEN",
    ):
        assert key not in env, key
    assert env["PATH"] == "/usr/bin" and env["SYSTEMROOT"] == "C:\\Windows"
    assert env["UV_CACHE_DIR"] == "/real/cache"
    assert env["EATLAS_FIXED_CLOCK"] == "2025-05-11T12:30:00Z"


class FakeInstallProcesses:
    def __init__(self, fail_step=None):
        self.fail_step = fail_step
        self.calls: list[dict] = []

    def run(self, command, **options):
        if command == ["uv", "--version"]:
            return subprocess.CompletedProcess(command, 0, "uv 0.0.0-test\n", "")
        self.calls.append({"command": command, **options})
        code = 7 if self.fail_step and self.fail_step in command else 0
        return subprocess.CompletedProcess(command, code, "", "boom" if code else "")


def test_m28_install_runs_every_step_twice_in_a_fresh_profile(
    install, monkeypatch, tmp_path
):
    wheel = tmp_path / "evidence_atlas-9.9.9-py3-none-any.whl"
    wheel.write_bytes(b"not a real wheel")
    processes = FakeInstallProcesses()
    monkeypatch.setattr(install, "subprocess", SimpleNamespace(run=processes.run))
    report = install.run_install(wheel, {"python": "3"})
    assert report["all_ok"] is True
    assert report["environment"] == {"python": "3", "uv": "uv 0.0.0-test"}
    assert report["wheel_sha256"] == hashlib.sha256(b"not a real wheel").hexdigest()
    assert [run_["cache"] for run_ in report["runs"]] == ["cold cache", "warm cache"]
    assert len(processes.calls) == 12
    first, second = processes.calls[:6], processes.calls[6:]
    assert first[0]["command"][:3] == ["uv", "tool", "install"]
    assert first[0]["command"][-1] == str(wheel)
    for batch in (first, second):
        profile = Path(batch[0]["cwd"])
        assert profile != Path.cwd()
        assert {call["env"]["UV_CACHE_DIR"] for call in batch} == {
            first[0]["env"]["UV_CACHE_DIR"]
        }
        for call in batch:
            assert Path(call["env"]["HOME"]).parent == profile
            assert call["timeout"] and call["check"] is False
        for call in batch[1:]:
            exe = Path(call["command"][0])
            assert exe.parent == profile / "bin"
            assert str(exe.parent) not in call["env"].get("PATH", "")
    assert Path(first[0]["cwd"]) != Path(second[0]["cwd"])
    assert not Path(first[0]["cwd"]).exists()


def test_m28_install_failure_stops_the_run_and_is_reported(
    install, monkeypatch, tmp_path, capsys
):
    wheel = tmp_path / "evidence_atlas-9.9.9-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    processes = FakeInstallProcesses(fail_step="--yes")
    monkeypatch.setattr(install, "subprocess", SimpleNamespace(run=processes.run))
    report = install.run_install(wheel, {})
    assert report["all_ok"] is False
    statuses = [step["status"] for step in report["runs"][0]["steps"]]
    assert statuses == ["ok", "ok", "ok", "failed", "not run", "not run"]
    assert "boom" in capsys.readouterr().err


# --- M28: collect_cli egress guard and the sock_connect patch ---------------------

DRIVER = r"""
import asyncio, json, socket, sys
sys.path.insert(0, sys.argv[1])
import importlib.util
from evidence_atlas import cli, netguard

spec = importlib.util.spec_from_file_location("guard", sys.argv[2])
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
action, port = sys.argv[3], 40123
CANDIDATE = getattr(guard, "CANDIDATE", None) or guard._CANDIDATE

def stub_connector(resolver=None):
    return resolver

netguard.create_guarded_connector = stub_connector

async def scenario():
    loop = asyncio.get_running_loop()
    dialed = []
    async def record(sock, address):
        dialed.append(address)
    loop.sock_connect = record
    if action == "double-patch":
        netguard.create_guarded_connector()
        netguard.create_guarded_connector()
        await loop.sock_connect(None, (CANDIDATE, port))
        print(json.dumps(dialed))
    elif action == "other-address":
        netguard.create_guarded_connector()
        await loop.sock_connect(None, ("203.0.113.9", port))
    elif action == "resolve-unlisted":
        resolver = netguard.create_guarded_connector()
        await resolver.resolve("unlisted.test", port)
    elif action == "resolve-listed":
        resolver = netguard.create_guarded_connector()
        print(json.dumps([r["host"] for r in await resolver.resolve(HOST, port)]))

def fake_main(args, prog_name):
    if action == "dns":
        socket.getaddrinfo("example.invalid", 80)
    elif action == "dial":
        with socket.socket() as probe:
            probe.connect(("203.0.113.9", 9))
    elif action == "sendto":
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.sendto(b"x", ("203.0.113.9", 9))
    elif action == "loopback":
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.socket() as probe:
            probe.connect(server.getsockname())
        server.close()
        print("loopback ok")
    else:
        asyncio.run(scenario())

cli.main = fake_main
HOST = sys.argv[4]
if sys.argv[5] == "bench":
    guard.run(port, {HOST}, [])
else:
    guard.run(port, [])
"""

GUARDS = {
    "bench": (BENCH / "collect_cli.py", "wetlands.test"),
    "fixture": (ROOT / "tests" / "fixtures" / "m2" / "collect_cli.py", "wetlands.test"),
}


def drive_guard(kind: str, action: str) -> subprocess.CompletedProcess:
    script, host = GUARDS[kind]
    return subprocess.run(
        [sys.executable, "-c", DRIVER, str(BENCH), str(script), action, host, kind],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        cwd=ROOT,
    )


@pytest.mark.parametrize("kind", sorted(GUARDS))
def test_m28_a_second_connector_does_not_stack_the_dial_redirect(kind):
    done = drive_guard(kind, "double-patch")
    assert done.returncode == 0, done.stderr[-800:]
    assert json.loads(done.stdout.splitlines()[-1]) == [["127.0.0.1", 40123]]


@pytest.mark.parametrize(
    ("action", "message"),
    [
        ("dns", "system DNS"),
        ("dial", "non-loopback dial"),
        ("sendto", "connectionless send"),
        ("other-address", "attempted a connection to"),
        ("resolve-unlisted", "attempted resolution of unlisted.test"),
    ],
)
def test_m28_bench_collect_guard_rejects_egress(action, message):
    done = drive_guard("bench", action)
    assert done.returncode != 0
    assert "AssertionError" in done.stderr and message in done.stderr, done.stderr[
        -800:
    ]


@pytest.mark.parametrize("action", ["loopback", "resolve-listed"])
def test_m28_bench_collect_guard_allows_loopback_and_listed_hosts(action):
    done = drive_guard("bench", action)
    if action == "loopback" and "PermissionError" in done.stderr:
        pytest.skip("this sandbox forbids loopback binds")
    assert done.returncode == 0, done.stderr[-800:]
    if action == "resolve-listed":
        assert json.loads(done.stdout.splitlines()[-1]) == ["1.1.1.1"]


# --- M28: demo recorder -------------------------------------------------------------

needs_terminal = pytest.mark.skipif(
    sys.platform == "win32", reason="recording needs a POSIX pseudo-terminal"
)


def open_fds() -> int:
    return len(os.listdir("/dev/fd"))


@needs_terminal
def test_m28_demo_read_is_bounded_and_closes_its_terminal(demo, monkeypatch, tmp_path):
    monkeypatch.setattr(demo, "PTY_TIMEOUT", 1.0, raising=False)
    before = open_fds()
    outcome: dict = {}

    def target():
        try:
            outcome["value"] = demo.run_in_terminal(
                [sys.executable, "-c", "import time; time.sleep(15)"],
                tmp_path,
                dict(os.environ),
            )
        except (TimeoutError, OSError) as error:  # recorded for the assertion
            outcome["error"] = error

    started = time.monotonic()
    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout=8)
    assert not worker.is_alive(), "run_in_terminal did not return within 8 s"
    assert time.monotonic() - started < 8
    assert isinstance(outcome.get("error"), TimeoutError), outcome
    assert open_fds() == before


@needs_terminal
def test_m28_demo_redacts_report_and_workdir_paths(demo, monkeypatch, tmp_path):
    workdir = tmp_path / "work dir"
    leaks = [
        str(workdir / "report.md"),
        str((tmp_path / "work dir").resolve() / "report.md"),
        str(workdir / "demo-run" / "evidence.json"),
        str(workdir / "other.txt"),
    ]

    def fake_terminal(command, cwd, env):
        return "\n".join(leaks) + "\n", 0

    monkeypatch.setattr(demo, "run_in_terminal", fake_terminal)
    transcript = demo.record_transcript(workdir)
    for leak in (str(tmp_path), str(tmp_path.resolve()), "work dir"):
        assert leak not in transcript, leak
    assert "report.md" in transcript and "demo-run/evidence.json" in transcript


# --- Section 10: atomic writes and perf harness ---------------------------------------


def test_section10_benchmark_reports_are_written_atomically(run, monkeypatch, tmp_path):
    target = tmp_path / "out" / "report.json"
    target.parent.mkdir()
    target.write_text("old\n", encoding="utf-8")
    replaced = []
    real_replace = os.replace

    def spy(source, destination):
        replaced.append((Path(source), Path(destination)))
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", spy)
    run.write_report(target, {"b": 1, "a": 2})
    assert target.read_text(encoding="utf-8") == '{\n  "a": 2,\n  "b": 1\n}\n'
    assert replaced and replaced[-1][1] == target
    assert replaced[-1][0].parent == target.parent
    assert sorted(p.name for p in target.parent.iterdir()) == ["report.json"]


def test_section10_origin_accepts_a_deep_listen_backlog():
    perf = load_bench("perf")
    assert perf.OriginServer.request_queue_size >= 64


def test_section10_peak_rss_survives_child_stderr_without_a_newline(tmp_path):
    perf = load_bench("perf")
    code, stdout, stderr, raw = perf.run_with_peak_rss(
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.write('out'); sys.stderr.write('EATLAS_RSS=1\\n')",
        ]
    )
    assert code == 0 and stdout == "out"
    # The child's own stderr comes back byte for byte; the measurement is separate.
    assert stderr == "EATLAS_RSS=1\n"
    if sys.platform != "win32":
        assert isinstance(raw, int) and raw > 1


def test_section10_quality_is_deterministic_when_parallel(run, tmp_path):
    first, second = tmp_path / "one.json", tmp_path / "two.json"
    args = ["quality", "--per-kind", "3", "--no-tokens", "--out"]
    assert run.main([*args, str(first)]) == 0
    assert run.main([*args, str(second)]) == 0
    assert first.read_bytes() == second.read_bytes()
    files = [row["file"] for row in json.loads(first.read_bytes())["per_fixture"]]
    assert files == sorted(files) and len(files) == 12
