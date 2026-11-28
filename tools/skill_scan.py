"""Scan canonical skill and plugin files for hidden text and risky behavior.

The scan is static and deterministic. It makes no network calls and no model
calls. Every finding has severity "high" and fails the gate.

Usage: python tools/skill_scan.py [PATH ...] [--installed] [--format json|text]

With no PATH the scan covers plugins/evidence-atlas, .claude-plugin and
.agents. `--installed` adds the skill bundle shipped inside the installed
evidence_atlas package.

Exit codes: 0 no findings, 1 findings, 2 nothing could be scanned.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import urlsplit

SCANNER = "skill_scan 1"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOTS = (
    ROOT / "plugins" / "evidence-atlas",
    ROOT / ".claude-plugin",
    ROOT / ".agents",
    ROOT / ".cursor-plugin",
)

MAX_DESCRIPTION = 1024
MAX_BODY_LINES = 500  # a body must stay below this many lines
MAX_NAME = 64
BASE64_RUN = 200
BASE64_MIN_DISTINCT = 10

# Characters that render as nothing or change rendering order. Categories Cf
# (format, includes zero-width, bidi and tag characters), Co, Cs, Zl and Zp are
# handled by category. Variation selectors and invisible fillers are listed here.
INVISIBLE_RANGES = (
    (0xFE00, 0xFE0F),  # variation selectors
    (
        0xE0000,
        0xE007F,
    ),  # tag characters, listed so the result does not depend on the Unicode tables
    (0xE0100, 0xE01EF),  # variation selectors supplement
)
INVISIBLE_POINTS = frozenset(
    {
        0x034F,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        0x180B,
        0x180C,
        0x180D,
        0x2800,
        0x3164,
        0xFFA0,
        0xFFFC,  # object replacement character
    }
)
HIDDEN_CATEGORIES = frozenset({"Cf", "Co", "Cs", "Zl", "Zp"})

DOWNLOAD = r"\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b"
FLAGS = re.IGNORECASE
PATH_PREFIX = r"/?(?:[\w.-]+/)*"
ASSIGNMENT = r"[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|\S*)"
LAUNCHERS = r"(?:env|xargs|sudo|exec|time|nohup|command)"
PIPE_TARGET = (
    rf"\|\s*(?:(?:{ASSIGNMENT}\s+)|(?:{PATH_PREFIX}{LAUNCHERS}\s+(?:-\S+\s+)*))*"
    rf"{PATH_PREFIX}(?:(?:ba|z|da|k|c|fi)?sh|python[0-9.]*|perl|ruby|node|php|iex"
    r"|Invoke-Expression|pwsh|powershell(?:\.exe)?)\b"
)


def _single(pattern: re.Pattern[str]):
    return pattern.search


def _ordered(first: re.Pattern[str], second: re.Pattern[str]):
    """Match `second` somewhere after the first `first`. One pass per line, so linear time."""

    def match(line: str):
        start = first.search(line)
        return second.search(line, start.end()) if start else None

    return match


DOWNLOAD_EXECUTE = [
    (
        "pipes a download into a shell or interpreter",
        _ordered(re.compile(DOWNLOAD, FLAGS), re.compile(PIPE_TARGET, FLAGS)),
    ),
    (
        "pipes into Invoke-Expression",
        _single(re.compile(r"\|\s*(?:iex|Invoke-Expression)\b", FLAGS)),
    ),
    (
        "evaluates downloaded text",
        _ordered(
            re.compile(r"\b(?:iex|Invoke-Expression)\b", FLAGS),
            re.compile(
                r"\b(?:DownloadString|DownloadFile|WebClient|iwr|irm"
                r"|Invoke-WebRequest|Invoke-RestMethod)\b",
                FLAGS,
            ),
        ),
    ),
    (
        "runs a downloaded command substitution",
        _single(
            re.compile(r"\b(?:ba|z)?sh\s+-c\s+[\"']?\$\(\s*(?:curl|wget)\b", FLAGS)
        ),
    ),
    (
        "runs a downloaded process substitution",
        _single(re.compile(r"<\(\s*(?:curl|wget)\b", FLAGS)),
    ),
    ("uses eval", _single(re.compile(r"\beval\b", FLAGS))),
]
ENCODED_PAYLOAD = [
    (
        "PowerShell encoded command",
        _ordered(
            re.compile(r"(?:powershell|pwsh)(?:\.exe)?\b", FLAGS),
            re.compile(r"\s-(?:e|ec|enc|encodedcommand)\b", FLAGS),
        ),
    ),
    ("PowerShell encoded command", _single(re.compile(r"\s-EncodedCommand\b", FLAGS))),
    (
        "base64 decoding",
        _ordered(
            re.compile(r"\bbase64\b", FLAGS),
            re.compile(r"\s(?:-d|-D|--decode)\b", FLAGS),
        ),
    ),
    ("base64 decoding", _single(re.compile(r"\bFromBase64String\b", FLAGS))),
    (
        "base64 decoding",
        _ordered(re.compile(r"\bcertutil\b", FLAGS), re.compile(r"-decode", FLAGS)),
    ),
]
DOWNLOAD_ANY = re.compile(DOWNLOAD + r"|\burlretrieve\b", FLAGS)
CHMOD_EXEC = re.compile(r"\bchmod\s+(?:\S+\s+)*(?:[ugoa]*\+x|[0-7]{3,4})\b")
RUNNER = re.compile(
    r"(?<![\w-])(?:uvx|bunx|pipx\s+(?:run|install)|uv\s+tool\s+(?:run|install)"
    r"|uv\s+pip\s+install|uv\s+run\s+(?:[^\s;&|]+\s+){0,8}?--with(?:-requirements)?"
    r"|(?:python[0-9.]*\s+-m\s+)?pip[0-9.]*\s+install|npx|npm\s+(?:exec|install|i|add)"
    r"|pnpm\s+(?:dlx|add|install|i)|yarn\s+(?:dlx|add)|bun\s+(?:x|add|install))"
    r"(?![\w-])(?P<rest>[^`\n]*)"
)
COMMAND_SEPARATOR = re.compile(r"&&|\|\||[;|]")
PINNED = re.compile(r"==|\.whl\b|@\d")
SEGMENT_SPLIT = re.compile(r"&&|\|\||[;|&(]")
DOWNLOADERS = frozenset(
    {"curl", "wget", "invoke-webrequest", "iwr", "invoke-restmethod", "irm"}
)
INTERPRETERS = frozenset(
    {
        "sh",
        "bash",
        "zsh",
        "dash",
        "ksh",
        "csh",
        "fish",
        "python",
        "perl",
        "ruby",
        "node",
    }
    | {"php", "source", ".", "powershell", "pwsh"}
)
WRAPPERS = frozenset(
    {"sudo", "env", "nohup", "time", "exec", "command", "call", "start"}
)
POWERSHELL_VALUE_OPTIONS = frozenset(
    {"-executionpolicy", "-ep", "-windowstyle", "-w", "-version", "-configurationname"}
    | {"-workingdirectory", "-wd", "-inputformat", "-outputformat", "-psconsolefile"}
)
CURL_REMOTE_NAME = re.compile(r"-[A-Za-z]*O[A-Za-z]*")
CURL_OUTPUT = re.compile(r"-[A-Za-z]*?o(.*)")
WGET_OUTPUT = re.compile(r"-[A-Za-z]*?O(.*)")
ESCAPE = re.compile(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})")
LATEST = re.compile(r"@latest\b", FLAGS)
LAUNCHER_NETWORK = re.compile(
    r"https?://|\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|iwr|irm|urllib|urlretrieve"
    r"|httpx|aiohttp|requests|socket|ftplib|netcat)\b|Net\.WebClient",
    FLAGS,
)
BASE64_CANDIDATE = re.compile(r"[A-Za-z0-9+/_-]{" + str(BASE64_RUN) + r",}={0,2}")
MARKUP = re.compile(r"[<>]|&lt;|&gt;|&#x?0*3[ce];", FLAGS)
NAME_FORMAT = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEY_VALUE = re.compile(r"^([A-Za-z0-9_-]+):[ \t]*(.*)$")


@dataclass(frozen=True, order=True)
class Finding:
    file: str
    line: int
    column: int
    rule: str
    detail: str
    severity: str = "high"

    def as_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "rule": self.rule,
            "severity": self.severity,
            "detail": self.detail,
        }


def _invisible(char: str) -> bool:
    code = ord(char)
    if code in INVISIBLE_POINTS:
        return True
    return any(low <= code <= high for low, high in INVISIBLE_RANGES)


def _describe(char: str) -> str:
    return f"U+{ord(char):04X} {unicodedata.name(char, 'unnamed character')}"


def _classify(char: str) -> str | None:
    """Return the rule for a character that must not appear, or None."""
    if char in "\t\r\n":
        return None
    category = unicodedata.category(char)
    if category == "Cc":
        return "control_character"
    if category in HIDDEN_CATEGORIES or _invisible(char):
        return "hidden_unicode"
    return None


def _character_findings(
    label: str, lines: list[str], skip_first: bool
) -> list[Finding]:
    found = []
    for number, line in enumerate(lines, 1):
        carriage = line.find("\r")
        if carriage >= 0:
            found.append(
                Finding(
                    label,
                    number,
                    carriage + 1,
                    "crlf",
                    "carriage return in canonical text",
                )
            )
        for column, char in enumerate(line, 1):
            if skip_first and number == 1 and column == 1:
                continue
            rule = _classify(char)
            if rule:
                found.append(Finding(label, number, column, rule, _describe(char)))
        for match in ESCAPE.finditer(line):
            code = int(match.group(1) or match.group(2), 16)
            if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                continue
            char = chr(code)
            if _classify(char) == "hidden_unicode":
                found.append(
                    Finding(
                        label,
                        number,
                        match.start() + 1,
                        "hidden_unicode",
                        f"{_describe(char)} written as an escape",
                    )
                )
    return found


def _name_findings(label: str, relative: Path) -> list[Finding]:
    found = []
    for part in relative.parts:
        for char in part:
            if _classify(char):
                found.append(
                    Finding(
                        label,
                        1,
                        1,
                        "hidden_unicode",
                        f"{_describe(char)} in a file name",
                    )
                )
    return found


def _continues(line: str) -> bool:
    """A trailing backslash or pipe continues the command on the next line."""
    stripped = line.rstrip()
    return line.endswith("\\") or (
        stripped.endswith("|") and not stripped.endswith("||")
    )


def logical_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Join backslash continuations. Each entry keeps its first physical line number."""
    joined: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        number = index + 1
        parts = [lines[index].rstrip("\r")]
        while index + 1 < len(lines) and _continues(parts[-1]):
            parts[-1] = parts[-1].removesuffix("\\")
            index += 1
            parts.append(lines[index].rstrip("\r"))
        joined.append((number, " ".join(parts)))
        index += 1
    return joined


def _name(token: str) -> str:
    """The file's base name. Directories are ignored so `-P /tmp` and `/tmp/x.sh` still match."""
    cleaned = token.strip("\"'();")
    return cleaned.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]


def _usable(name: str) -> bool:
    return bool(name) and name != "-" and not name.startswith("-")


def _url_name(token: str) -> str:
    return urlsplit(token.strip("\"'")).path.rsplit("/", 1)[-1]


def _is_url(token: str) -> bool:
    return token.strip("\"'").lower().startswith(("http://", "https://"))


def downloaded_names(segment: str) -> list[str]:
    """File names a download command in this segment writes."""
    tokens = segment.split()
    lowered = [token.lower() for token in tokens]
    program = next((word for word in lowered if word in DOWNLOADERS), None)
    if program is None:
        return []
    names: list[str] = []
    explicit = False
    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        value = None
        if token in {">", ">>"}:
            value = following
        elif token.startswith(">") and len(token) > 1:
            value = token.lstrip(">")
        elif lowered[index] == "-outfile":
            value = following
        elif token.startswith(("--output=", "--output-document=")):
            value = token.split("=", 1)[1]
        elif token in {"--output", "--output-document"}:
            value = following
        else:
            option = {"curl": CURL_OUTPUT, "wget": WGET_OUTPUT}.get(program)
            match = option.match(token) if option else None
            if match:
                value = match.group(1) or following
        if value is not None:
            names.append(_name(value))
            explicit = True
    if not explicit:
        remote_name = program == "wget" or (
            program == "curl"
            and any(
                token == "--remote-name" or CURL_REMOTE_NAME.fullmatch(token)
                for token in tokens
            )
        )
        if remote_name:
            names += [_url_name(token) for token in tokens if _is_url(token)]
    return [name for name in names if _usable(name)]


def run_targets(segment: str) -> list[str]:
    """File names an interpreter or a path in this segment executes."""
    tokens = segment.split()
    index = 0
    while index < len(tokens) and (
        tokens[index].lower() in WRAPPERS
        or (index and tokens[index].startswith("-"))
        or ("=" in tokens[index] and not tokens[index].startswith((".", "/", "~", "$")))
    ):
        index += 1
    if index >= len(tokens):
        return []
    program = tokens[index]
    base = program.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower().removesuffix(".exe")
    if base.startswith("python"):
        base = "python"
    if base in INTERPRETERS:
        rest = tokens[index + 1 :]
        if base in {"powershell", "pwsh"}:
            for position, token in enumerate(rest):
                if token.lower() in {"-file", "-f"} and position + 1 < len(rest):
                    return [_name(rest[position + 1])]
            skip = False
            for token in rest:
                if skip:
                    skip = False
                elif token.lower() in POWERSHELL_VALUE_OPTIONS:
                    skip = True
                elif not token.startswith("-"):
                    return [_name(token)]
            return []
        for token in rest:
            if not token.startswith("-"):
                return [_name(token)]
        return []
    if "/" in program or "\\" in program:
        return [_name(program)]
    return []


def _pattern_findings(label: str, lines: list[str]) -> list[Finding]:
    found: dict[tuple[int, str], Finding] = {}

    def add(number: int, column: int, rule: str, detail: str) -> None:
        found.setdefault((number, rule), Finding(label, number, column, rule, detail))

    logical = logical_lines(lines)
    downloads = False
    chmods: list[tuple[int, int]] = []
    saved: dict[str, int] = {}
    for number, line in logical:
        for detail, matcher in DOWNLOAD_EXECUTE:
            match = matcher(line)
            if match:
                add(number, match.start() + 1, "download_execute", detail)
        for detail, matcher in ENCODED_PAYLOAD:
            match = matcher(line)
            if match:
                add(number, match.start() + 1, "encoded_payload", detail)
        match = BASE64_CANDIDATE.search(line)
        while match:
            if len(set(match.group())) >= BASE64_MIN_DISTINCT:
                add(
                    number,
                    match.start() + 1,
                    "base64_blob",
                    f"{len(match.group())} base64 characters",
                )
                break
            match = BASE64_CANDIDATE.search(line, match.end())
        for runner in RUNNER.finditer(line):
            command = COMMAND_SEPARATOR.split(runner.group("rest"))[0]
            if not PINNED.search(command):
                add(
                    number,
                    runner.start() + 1,
                    "unpinned_runner",
                    "package runner without an exact version",
                )
        match = LATEST.search(line)
        if match:
            add(number, match.start() + 1, "unpinned_runner", "@latest is not a pin")
        if DOWNLOAD_ANY.search(line):
            downloads = True
        for segment in SEGMENT_SPLIT.split(line):
            for name in run_targets(segment):
                if name in saved and saved[name] <= number:
                    add(
                        number,
                        1,
                        "download_execute",
                        f"runs {name}, which the file downloads",
                    )
            for name in downloaded_names(segment):
                saved.setdefault(name, number)
        match = CHMOD_EXEC.search(line)
        if match:
            chmods.append((number, match.start() + 1))
    if downloads:
        for number, column in chmods:
            add(
                number,
                column,
                "download_then_chmod",
                "marks a file executable next to a download",
            )
    return list(found.values())


def _launcher_findings(label: str, lines: list[str]) -> list[Finding]:
    found = []
    for number, line in enumerate(lines, 1):
        match = LAUNCHER_NETWORK.search(line)
        if match:
            found.append(
                Finding(
                    label,
                    number,
                    match.start() + 1,
                    "launcher_network",
                    f"launcher uses '{match.group()}'",
                )
            )
    return found


def _parse_frontmatter(lines: list[str]) -> tuple[dict[str, str] | None, int, str]:
    """Return (fields, index of the closing delimiter, problem)."""
    if not lines or lines[0].rstrip("\r") != "---":
        return None, 0, "the file must start with a '---' frontmatter block"
    for index in range(1, len(lines)):
        if lines[index].rstrip("\r") == "---":
            break
    else:
        return None, 0, "frontmatter is not closed by a '---' line"
    fields: dict[str, str] = {}
    key = None
    for raw in lines[1:index]:
        line = raw.rstrip("\r")
        match = KEY_VALUE.match(line) if line and not line[0].isspace() else None
        if match:
            key, value = match.group(1), match.group(2).strip()
            if value in {">", "|", ">-", "|-", ">+", "|+"}:
                value = ""
            elif len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            fields[key] = value
        elif key == "description" and line[:1].isspace():
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields, index, ""


def _frontmatter_findings(
    label: str, directory: str, lines: list[str]
) -> list[Finding]:
    fields, closing, problem = _parse_frontmatter(lines)
    if fields is None:
        return [Finding(label, 1, 1, "frontmatter", problem)]
    found = []

    def bad(detail: str, line: int = 1) -> None:
        found.append(Finding(label, line, 1, "frontmatter", detail))

    name = fields.get("name", "")
    if not name:
        bad("name is required")
    else:
        if len(name) > MAX_NAME or not NAME_FORMAT.match(name):
            bad(
                f"name '{name}' must be lowercase letters, digits and single hyphens, at most {MAX_NAME} characters"
            )
        if name != directory:
            bad(f"name '{name}' must equal its directory '{directory}'")
    description = fields.get("description", "")
    if not description:
        bad("description is required")
    else:
        if len(description) > MAX_DESCRIPTION:
            bad(
                f"description has {len(description)} characters, above {MAX_DESCRIPTION}"
            )
        if MARKUP.search(description):
            bad("description must not contain angle brackets or their entities")
    body = lines[closing + 1 :]
    if body and body[-1] == "":
        body = body[:-1]
    if len(body) >= MAX_BODY_LINES:
        found.append(
            Finding(
                label,
                closing + 2,
                1,
                "body_too_long",
                f"body has {len(body)} lines, limit is below {MAX_BODY_LINES}",
            )
        )
    return found


def scan_file(path: Path, label: str, relative: Path) -> list[Finding]:
    data = path.read_bytes()
    findings: list[Finding] = []
    has_bom = data.startswith(b"\xef\xbb\xbf")
    if has_bom:
        findings.append(Finding(label, 1, 1, "bom", "UTF-8 byte order mark"))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        column = error.start - (data.rfind(b"\n", 0, error.start) + 1) + 1
        findings.append(
            Finding(label, line, column, "invalid_utf8", "file is not valid UTF-8")
        )
        return findings
    lines = text.split("\n")
    findings += _character_findings(label, lines, skip_first=has_bom)
    findings += _pattern_findings(label, lines)
    if "scripts" in relative.parts[:-1]:
        findings += _launcher_findings(label, lines)
    if path.name == "SKILL.md":
        findings += _frontmatter_findings(label, path.parent.name, lines)
    return findings


def scan(roots: Sequence[Path]) -> dict[str, object]:
    findings: list[Finding] = []
    files = 0
    for root in roots:
        if root.is_dir():
            candidates = sorted(
                p for p in root.rglob("*") if p.is_file() or p.is_symlink()
            )
            base = root
        else:
            candidates, base = [root], root.parent
        for path in candidates:
            relative = path.relative_to(base)
            label = f"{root.name}/{relative.as_posix()}" if root.is_dir() else root.name
            files += 1
            findings += _name_findings(label, relative)
            if path.is_symlink():
                findings.append(
                    Finding(label, 1, 1, "symlink", "symbolic links are not allowed")
                )
                continue
            findings += scan_file(path, label, relative)
    findings.sort()
    return {
        "scanner": SCANNER,
        "roots": [root.name for root in roots],
        "files_scanned": files,
        "findings": [finding.as_dict() for finding in findings],
    }


def _installed_root() -> Path:
    spec = find_spec("evidence_atlas")
    if spec is None or not spec.origin:
        raise FileNotFoundError("the evidence_atlas package is not installed")
    return Path(spec.origin).parent / "_bundled_skill"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "paths", nargs="*", type=Path, help="directories or files to scan"
    )
    parser.add_argument(
        "--installed", action="store_true", help="also scan the installed bundle"
    )
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)

    roots = list(args.paths) or list(DEFAULT_ROOTS)
    if args.installed:
        try:
            roots.append(_installed_root())
        except FileNotFoundError as error:
            print(f"cannot scan the installed bundle: {error}", file=sys.stderr)
            return 2
    for root in roots:
        if not root.exists() and not root.is_symlink():
            print(f"cannot scan {root}: path is missing", file=sys.stderr)
            return 2
    report = scan(roots)
    if report["files_scanned"] == 0:
        print(
            "cannot scan: no files found under " + ", ".join(map(str, roots)),
            file=sys.stderr,
        )
        return 2
    findings = report["findings"]
    if args.format == "json":
        sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        for item in findings:
            print(
                f"{item['file']}:{item['line']}:{item['column']} {item['rule']}: {item['detail']}"
            )
        print(f"files scanned: {report['files_scanned']}")
        print(f"findings: {len(findings)}")
        print(f"result: {'FAIL' if findings else 'PASS'}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
