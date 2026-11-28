"""M4 dependency audit gate: interpret pip-audit JSON without network access."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from _tools import load_tool

TODAY = date(2026, 11, 28)
BASE = ["--tool-version", "pip-audit 2.10.1", "--source", "PyPI JSON API"]


@pytest.fixture(scope="module")
def tool():
    return load_tool("audit_report")


def dep(name, version, vulns=None, skip=None):
    item = {"name": name, "version": version}
    if skip is not None:
        item["skip_reason"] = skip
    else:
        item["vulns"] = vulns or []
    return item


def vuln(vuln_id, aliases=(), fixes=()):
    return {
        "id": vuln_id,
        "aliases": list(aliases),
        "fix_versions": list(fixes),
        "description": "synthetic advisory text",
    }


def write(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def run(tool, tmp_path, capsys, report, exceptions=None, extra=()):
    report_path = write(tmp_path / "audit.json", report)
    args = ["--report", str(report_path), *BASE, *extra]
    if exceptions is not None:
        args += ["--exceptions", str(write(tmp_path / "exceptions.json", exceptions))]
    code = tool.main(args, today=TODAY)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


CLEAN = {"dependencies": [dep("aiohttp", "3.14.5"), dep("click", "8.5.1")], "fixes": []}


def test_clean_report_passes_and_records_provenance(tool, tmp_path, capsys):
    code, out, _ = run(tool, tmp_path, capsys, CLEAN)
    assert code == 0
    assert "tool: pip-audit 2.10.1" in out
    assert "advisory source: PyPI JSON API" in out
    assert "date: 2026-11-28" in out
    assert "packages audited: 2" in out
    assert "vulnerabilities: 0" in out
    assert "result: PASS" in out


def test_vulnerability_fails_and_lists_details_sorted(tool, tmp_path, capsys):
    report = {
        "dependencies": [
            dep("zeta", "1.0", [vuln("PYSEC-2099-2", ["CVE-2099-2"], ["1.1"])]),
            dep(
                "alpha", "2.0", [vuln("PYSEC-2099-1", ["CVE-2099-1"], ["2.1", "2.0.1"])]
            ),
        ]
    }
    code, out, _ = run(tool, tmp_path, capsys, report)
    assert code == 1
    assert "result: FAIL" in out
    assert out.index("alpha 2.0") < out.index("zeta 1.0")
    assert "PYSEC-2099-1" in out and "CVE-2099-1" in out
    assert "fix versions: 2.0.1, 2.1" in out


def test_duplicate_advisories_are_reported_once(tool, tmp_path, capsys):
    same = vuln("PYSEC-1", ["CVE-1"], ["2.0"])
    report = {"dependencies": [dep("a", "1", [same, dict(same)])]}
    code, out, _ = run(tool, tmp_path, capsys, report)
    assert code == 1
    assert out.count("a 1 PYSEC-1") == 1
    assert "vulnerabilities: 1" in out


def test_output_is_independent_of_input_order(tool, tmp_path, capsys):
    one = {"dependencies": [dep("a", "1", [vuln("X-1")]), dep("b", "1", [vuln("X-2")])]}
    two = {"dependencies": list(reversed(one["dependencies"]))}
    assert run(tool, tmp_path, capsys, one)[1] == run(tool, tmp_path, capsys, two)[1]


def exception(vuln_id, expires="2027-01-31", rationale="not reachable in this tool"):
    return {"id": vuln_id, "rationale": rationale, "expires": expires}


def test_unexpired_exception_by_id_allows_finding_and_is_reported(
    tool, tmp_path, capsys
):
    report = {"dependencies": [dep("a", "1", [vuln("PYSEC-1", ["CVE-1"])])]}
    code, out, _ = run(
        tool, tmp_path, capsys, report, {"exceptions": [exception("PYSEC-1")]}
    )
    assert code == 0
    assert "excepted: 1" in out
    assert "not reachable in this tool" in out


def test_exception_matches_by_alias(tool, tmp_path, capsys):
    report = {"dependencies": [dep("a", "1", [vuln("PYSEC-1", ["CVE-1"])])]}
    code, _, _ = run(
        tool, tmp_path, capsys, report, {"exceptions": [exception("CVE-1")]}
    )
    assert code == 0


def test_exception_for_another_advisory_does_not_apply(tool, tmp_path, capsys):
    report = {"dependencies": [dep("a", "1", [vuln("PYSEC-1")])]}
    code, out, _ = run(
        tool, tmp_path, capsys, report, {"exceptions": [exception("PYSEC-9")]}
    )
    assert code == 1
    assert "result: FAIL" in out


def test_expired_exception_is_a_finding(tool, tmp_path, capsys):
    report = {"dependencies": [dep("a", "1", [vuln("PYSEC-1")])]}
    code, out, _ = run(
        tool,
        tmp_path,
        capsys,
        report,
        {"exceptions": [exception("PYSEC-1", "2026-11-27")]},
    )
    assert code == 1
    assert "exception expired 2026-11-27" in out


def test_exception_expires_at_end_of_its_date(tool, tmp_path, capsys):
    report = {"dependencies": [dep("a", "1", [vuln("PYSEC-1")])]}
    code, _, _ = run(
        tool,
        tmp_path,
        capsys,
        report,
        {"exceptions": [exception("PYSEC-1", "2026-11-28")]},
    )
    assert code == 0


def test_skipped_dependency_is_not_a_pass(tool, tmp_path, capsys):
    report = {
        "dependencies": [dep("a", "1"), dep("local-only", "0", skip="not on PyPI")]
    }
    code, out, _ = run(tool, tmp_path, capsys, report)
    assert code == 1
    assert "skipped: local-only" in out and "not on PyPI" in out


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        "[]",
        "{}",
        '{"dependencies": []}',
        '{"dependencies": [{"version": "1"}]}',
        '{"dependencies": [{"name": "a", "version": "1"}]}',
        '{"dependencies": [{"name": "a", "version": "1", "vulns": [{"aliases": []}]}]}',
    ],
)
def test_malformed_report_means_audit_unavailable(tool, tmp_path, capsys, payload):
    path = tmp_path / "audit.json"
    path.write_text(payload, encoding="utf-8")
    code = tool.main(["--report", str(path), *BASE], today=TODAY)
    captured = capsys.readouterr()
    assert code == 2
    assert "audit unavailable" in captured.err
    assert "PASS" not in captured.out


def test_missing_or_empty_report_means_audit_unavailable(tool, tmp_path, capsys):
    assert tool.main(["--report", str(tmp_path / "none.json"), *BASE], today=TODAY) == 2
    assert "audit unavailable" in capsys.readouterr().err
    empty = tmp_path / "empty.json"
    empty.write_bytes(b"")
    assert tool.main(["--report", str(empty), *BASE], today=TODAY) == 2
    assert "audit unavailable" in capsys.readouterr().err


@pytest.mark.parametrize(
    "exceptions",
    [
        "not json",
        {"exceptions": [{"id": "X", "expires": "2027-01-01"}]},
        {"exceptions": [{"id": "X", "rationale": " ", "expires": "2027-01-01"}]},
        {"exceptions": [{"id": "X", "rationale": "r", "expires": "tomorrow"}]},
        {"exceptions": [{"rationale": "r", "expires": "2027-01-01"}]},
        {"other": []},
    ],
)
def test_invalid_exceptions_file_is_rejected(tool, tmp_path, capsys, exceptions):
    report = write(tmp_path / "audit.json", CLEAN)
    path = tmp_path / "exceptions.json"
    path.write_text(
        exceptions if isinstance(exceptions, str) else json.dumps(exceptions),
        encoding="utf-8",
    )
    code = tool.main(
        ["--report", str(report), "--exceptions", str(path), *BASE], today=TODAY
    )
    assert code == 2
    assert "exceptions" in capsys.readouterr().err


def test_committed_exception_file_is_valid(tool):
    path = Path(tool.__file__).with_name("audit-exceptions.json")
    assert isinstance(tool.load_exceptions(path), list)


def test_required_provenance_arguments(tool, tmp_path):
    report = write(tmp_path / "audit.json", CLEAN)
    with pytest.raises(SystemExit) as stop:
        tool.main(["--report", str(report)], today=TODAY)
    assert stop.value.code == 2


PINS = (
    "aiohttp==3.14.5 \\\n"
    "    --hash=sha256:" + "a" * 64 + "\n"
    "    # via evidence-atlas\n"
    "click==8.5.1 \\\n"
    "    --hash=sha256:" + "b" * 64 + "\n"
)


def with_requirements(tool, tmp_path, report, pins=PINS):
    path = write(tmp_path / "audit.json", report)
    requirements = tmp_path / "requirements-release.txt"
    requirements.write_text(pins, encoding="utf-8", newline="\n")
    return tool.main(
        ["--report", str(path), *BASE, "--requirements", str(requirements)], today=TODAY
    )


def test_a_report_that_covers_every_pin_passes(tool, tmp_path, capsys):
    assert with_requirements(tool, tmp_path, CLEAN) == 0
    assert "pinned packages covered: 2" in capsys.readouterr().out


def test_a_report_missing_a_pinned_package_is_unavailable(tool, tmp_path, capsys):
    partial = {"dependencies": [dep("click", "8.5.1")]}
    assert with_requirements(tool, tmp_path, partial) == 2
    err = capsys.readouterr().err
    assert "audit unavailable" in err and "aiohttp" in err


def test_a_report_for_another_version_is_unavailable(tool, tmp_path, capsys):
    stale = {"dependencies": [dep("aiohttp", "3.14.4"), dep("click", "8.5.1")]}
    assert with_requirements(tool, tmp_path, stale) == 2
    assert "aiohttp==3.14.5" in capsys.readouterr().err


def test_names_compare_case_and_separator_insensitively(tool, tmp_path):
    pins = "Typing_Extensions==4.16.0 \\\n    --hash=sha256:" + "c" * 64 + "\n"
    report = {"dependencies": [dep("typing-extensions", "4.16.0")]}
    assert with_requirements(tool, tmp_path, report, pins) == 0


def test_an_empty_requirements_file_is_an_error(tool, tmp_path, capsys):
    assert with_requirements(tool, tmp_path, CLEAN, pins="# nothing pinned\n") == 2
    assert "no pinned packages" in capsys.readouterr().err
