"""Interpret `pip-audit --format json` output for the release gate.

Exit codes: 0 no unexcepted findings, 1 findings or skipped packages,
2 the audit is unavailable (missing or malformed report) or the exceptions
file is invalid. An unavailable audit is never reported as a pass.

An exception needs an advisory ID (or alias), a rationale, and an expiry date.
It applies through the end of that date.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

DEFAULT_EXCEPTIONS = Path(__file__).with_name("audit-exceptions.json")
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)")


class AuditUnavailable(Exception):
    """The report cannot be trusted as an audit result."""


class ExceptionsError(Exception):
    """The exceptions file is invalid."""


@dataclass(frozen=True)
class AuditException:
    id: str
    rationale: str
    expires: date


@dataclass(frozen=True)
class Finding:
    package: str
    version: str
    id: str
    aliases: tuple[str, ...]
    fix_versions: tuple[str, ...]


def _strings(value: object, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise AuditUnavailable(f"{where} must be a list of strings")
    return tuple(value)


def parse_report(text: str) -> tuple[int, list[Finding], list[tuple[str, str, str]]]:
    """Return the package count, vulnerabilities, and skipped (name, version, reason)."""
    if not text.strip():
        raise AuditUnavailable("the report is empty")
    try:
        data = json.loads(text)
    except ValueError as error:
        raise AuditUnavailable(f"the report is not valid JSON ({error})") from error
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        raise AuditUnavailable("the report has no dependencies list")
    dependencies = data["dependencies"]
    if not dependencies:
        raise AuditUnavailable("the report lists no dependencies")
    findings: list[Finding] = []
    skipped: list[tuple[str, str, str]] = []
    for index, item in enumerate(dependencies):
        if not isinstance(item, dict):
            raise AuditUnavailable(f"dependency {index} is not an object")
        name, version = item.get("name"), item.get("version", "")
        if not isinstance(name, str) or not name or not isinstance(version, str):
            raise AuditUnavailable(f"dependency {index} has no name or version")
        if "skip_reason" in item:
            skipped.append((name, version, str(item["skip_reason"])))
            continue
        vulns = item.get("vulns")
        if not isinstance(vulns, list):
            raise AuditUnavailable(f"{name} has neither vulns nor skip_reason")
        for vuln in vulns:
            if not isinstance(vuln, dict) or not isinstance(vuln.get("id"), str):
                raise AuditUnavailable(f"{name} has a vulnerability without an id")
            findings.append(
                Finding(
                    name,
                    version,
                    vuln["id"],
                    _strings(vuln.get("aliases"), f"{name} aliases"),
                    _strings(vuln.get("fix_versions"), f"{name} fix_versions"),
                )
            )
    # Some advisory services repeat a record. Report each (package, version, id) once.
    unique = {(f.package, f.version, f.id): f for f in findings}
    findings = sorted(
        unique.values(), key=lambda f: (f.package.lower(), f.version, f.id)
    )
    skipped.sort()
    return len(dependencies), findings, skipped


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


class MarkerError(ValueError):
    """A PEP 508 environment marker this tool cannot evaluate."""


_MARKER_TOKEN = re.compile(
    r"\s*(?:(?P<string>'[^']*'|\"[^\"]*\")|(?P<op>===|==|!=|<=|>=|~=|<|>)"
    r"|(?P<paren>[()])|(?P<word>[A-Za-z_][A-Za-z0-9_]*))"
)
_VERSION = re.compile(r"\d+(?:\.\d+)*")


def marker_environment() -> dict[str, str]:
    """PEP 508 marker variables for the running interpreter."""
    import os
    import platform

    info = sys.implementation.version
    implementation = f"{info.major}.{info.minor}.{info.micro}"
    if info.releaselevel != "final":
        implementation += f"{info.releaselevel[0]}{info.serial}"
    return {
        "os_name": os.name,
        "sys_platform": sys.platform,
        "platform_machine": platform.machine(),
        "platform_python_implementation": platform.python_implementation(),
        "platform_release": platform.release(),
        "platform_system": platform.system(),
        "platform_version": platform.version(),
        "python_version": ".".join(platform.python_version_tuple()[:2]),
        "python_full_version": platform.python_version(),
        "implementation_name": sys.implementation.name,
        "implementation_version": implementation,
        "extra": "",
    }


def _compare(left: str, op: str, right: str) -> bool:
    if op == "in":
        return left in right
    if op == "not in":
        return left not in right
    if op == "===":
        return left == right
    if _VERSION.fullmatch(left) and _VERSION.fullmatch(right):
        a = [int(part) for part in left.split(".")]
        b = [int(part) for part in right.split(".")]
        if op == "~=":
            if len(b) < 2:
                raise MarkerError(f"'~={right}' needs at least two version parts")
            return _compare(left, ">=", right) and a[: len(b) - 1] == b[:-1]
        size = max(len(a), len(b))
        a, b = a + [0] * (size - len(a)), b + [0] * (size - len(b))
        left_key, right_key = tuple(a), tuple(b)
    elif op == "~=":
        raise MarkerError(f"'~=' needs versions, got {left!r} and {right!r}")
    else:
        left_key, right_key = (left,), (right,)
    return {
        "==": left_key == right_key,
        "!=": left_key != right_key,
        "<": left_key < right_key,
        "<=": left_key <= right_key,
        ">": left_key > right_key,
        ">=": left_key >= right_key,
    }[op]


def evaluate_marker(text: str, environment: dict[str, str] | None = None) -> bool:
    """Evaluate a PEP 508 marker. Anything outside the grammar raises MarkerError."""
    environment = marker_environment() if environment is None else environment
    tokens: list[tuple[str, str]] = []
    position = 0
    text = text.strip()
    while position < len(text):
        match = _MARKER_TOKEN.match(text, position)
        if not match or match.end() == position:
            raise MarkerError(f"cannot parse marker {text!r}")
        kind = match.lastgroup or ""
        tokens.append((kind, match.group(kind)))
        position = match.end()
        if not text[position:].strip():
            break
    index = 0

    def peek() -> tuple[str, str]:
        return tokens[index] if index < len(tokens) else ("end", "")

    def take() -> tuple[str, str]:
        nonlocal index
        token = peek()
        index += 1
        return token

    def value() -> str:
        kind, word = take()
        if kind == "string":
            return word[1:-1]
        if kind == "word" and word in environment:
            return environment[word]
        raise MarkerError(f"unknown marker value {word!r} in {text!r}")

    def expression() -> bool:
        if peek() == ("paren", "("):
            take()
            result = either()
            if take() != ("paren", ")"):
                raise MarkerError(f"unbalanced parentheses in {text!r}")
            return result
        left = value()
        kind, op = take()
        if (kind, op) == ("word", "not") and peek() == ("word", "in"):
            take()
            op = "not in"
        elif not (kind == "op" or (kind, op) == ("word", "in")):
            raise MarkerError(f"expected a comparison in {text!r}")
        return _compare(left, op, value())

    def both() -> bool:
        result = expression()
        while peek() == ("word", "and"):
            take()
            result = expression() and result
        return result

    def either() -> bool:
        result = both()
        while peek() == ("word", "or"):
            take()
            result = both() or result
        return result

    result = either()
    if index != len(tokens):
        raise MarkerError(f"unexpected text in marker {text!r}")
    return result


def load_pins(path: Path) -> dict[str, str]:
    """Return canonical package name to version for each `name==version` line.

    A pin whose PEP 508 marker is false here is skipped: pip-audit does not
    audit it on this platform either.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise AuditUnavailable(f"cannot read {path}: {error}") from error
    pins = {}
    for line in text.splitlines():
        match = PIN.match(line)
        if not match:
            continue
        _, separator, marker = line.partition(";")
        marker = marker.strip().removesuffix("\\").strip()
        if separator and marker:
            try:
                applies = evaluate_marker(marker)
            except MarkerError as error:
                raise AuditUnavailable(f"{path.name}: {error}") from error
            if not applies:
                continue
        pins[_canonical(match.group(1))] = match.group(2)
    if not pins:
        raise AuditUnavailable(f"no pinned packages found in {path}")
    return pins


def check_coverage(pins: dict[str, str], dependencies: list[dict]) -> int:
    """Require the report to audit exactly the pinned versions. Return the count covered."""
    audited = {
        _canonical(item["name"]): item.get("version", "") for item in dependencies
    }
    missing = [
        f"{name}=={version}"
        for name, version in sorted(pins.items())
        if audited.get(name) != version
    ]
    if missing:
        raise AuditUnavailable(
            "the report does not cover these pinned packages: " + ", ".join(missing)
        )
    return len(pins)


def load_exceptions(path: Path) -> list[AuditException]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ExceptionsError(f"cannot read exceptions file {path}: {error}") from error
    entries = data.get("exceptions") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ExceptionsError(f"{path} needs an 'exceptions' list")
    result = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ExceptionsError(f"exceptions entry {index} is not an object")
        advisory = entry.get("id")
        rationale = entry.get("rationale")
        expires = entry.get("expires")
        if not isinstance(advisory, str) or not advisory.strip():
            raise ExceptionsError(f"exceptions entry {index} needs an id")
        if not isinstance(rationale, str) or not rationale.strip():
            raise ExceptionsError(f"exceptions entry {index} needs a rationale")
        try:
            when = date.fromisoformat(str(expires))
        except ValueError as error:
            raise ExceptionsError(
                f"exceptions entry {index} needs an ISO expiry date (YYYY-MM-DD)"
            ) from error
        result.append(AuditException(advisory.strip(), rationale.strip(), when))
    return result


def _matching(
    finding: Finding, exceptions: list[AuditException]
) -> AuditException | None:
    names = {finding.id, *finding.aliases}
    matches = [item for item in exceptions if item.id in names]
    return max(matches, key=lambda item: item.expires, default=None)


def main(argv: Sequence[str] | None = None, today: date | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report", type=Path, required=True, help="pip-audit JSON file"
    )
    parser.add_argument(
        "--tool-version", required=True, help="for example 'pip-audit 2.10.1'"
    )
    parser.add_argument(
        "--source", required=True, help="advisory source used by the audit"
    )
    parser.add_argument("--exceptions", type=Path, default=DEFAULT_EXCEPTIONS)
    parser.add_argument(
        "--requirements",
        type=Path,
        help="pinned requirements file; the report must cover every pin at its version",
    )
    args = parser.parse_args(argv)
    today = today or datetime.now(UTC).date()

    try:
        exceptions = load_exceptions(args.exceptions)
    except ExceptionsError as error:
        print(f"invalid exceptions file: {error}", file=sys.stderr)
        return 2
    try:
        text = args.report.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"audit unavailable: cannot read {args.report}: {error}", file=sys.stderr)
        return 2
    try:
        packages, findings, skipped = parse_report(text)
    except AuditUnavailable as error:
        print(f"audit unavailable: {error}", file=sys.stderr)
        return 2

    covered = None
    if args.requirements is not None:
        try:
            covered = check_coverage(
                load_pins(args.requirements), json.loads(text)["dependencies"]
            )
        except AuditUnavailable as error:
            print(f"audit unavailable: {error}", file=sys.stderr)
            return 2

    blocking: list[str] = []
    excepted: list[str] = []
    for finding in findings:
        label = f"{finding.package} {finding.version} {finding.id}"
        if finding.aliases:
            label += f" ({', '.join(sorted(finding.aliases))})"
        if finding.fix_versions:
            label += f" fix versions: {', '.join(sorted(finding.fix_versions))}"
        match = _matching(finding, exceptions)
        if match is None:
            blocking.append(label)
        elif match.expires < today:
            blocking.append(f"{label}; exception expired {match.expires.isoformat()}")
        else:
            excepted.append(
                f"{label}; excepted until {match.expires.isoformat()}: {match.rationale}"
            )
    for name, version, reason in skipped:
        blocking.append(f"skipped: {name} {version} was not audited ({reason})")

    print("dependency audit report")
    print(f"tool: {args.tool_version}")
    print(f"advisory source: {args.source}")
    print(f"date: {today.isoformat()}")
    print(f"packages audited: {packages - len(skipped)}")
    print(f"packages skipped: {len(skipped)}")
    if covered is not None:
        print(f"pinned packages covered: {covered}")
    print(f"vulnerabilities: {len(findings)}")
    print(f"excepted: {len(excepted)}")
    if blocking:
        print("findings:")
        for line in blocking:
            print(f"  {line}")
    if excepted:
        print("excepted findings:")
        for line in excepted:
            print(f"  {line}")
    print(f"result: {'FAIL' if blocking else 'PASS'}")
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
