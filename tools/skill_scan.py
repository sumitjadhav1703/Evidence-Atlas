"""Scan canonical skill and plugin files for hidden text and risky behavior.

The scan is static and deterministic. It makes no network calls and no model
calls. Every finding has severity "high" and fails the gate.

Usage: python tools/skill_scan.py [PATH ...] [--installed] [--format json|text]

With no PATH the scan covers skills/, the plugin manifests (plugin.json,
.claude-plugin, .codex-plugin, .antigravity-plugin, gemini-extension.json) and the marketplaces in
.agents and .cursor-plugin, never the whole repository. `--installed` adds the skill bundle shipped inside the installed
evidence_atlas package.

Exit codes: 0 no findings, 1 findings, 2 nothing could be scanned.
"""

from __future__ import annotations

import argparse
import json
import os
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
# The repository root is the plugin, so the scan lists what a plugin install exposes.
DEFAULT_ROOTS = (
    ROOT / "skills",
    ROOT / "plugin.json",
    ROOT / ".claude-plugin",
    ROOT / ".codex-plugin",
    ROOT / ".antigravity-plugin",
    ROOT / "gemini-extension.json",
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
SHELLS = r"(?:ba|z|da|k|c|fi)?sh"
# Programs that run text piped into them. Matched against a whole token's base name.
PIPE_INTERPRETER = re.compile(
    rf"{SHELLS}|python[0-9.]*|perl|ruby|node|php|iex|invoke-expression|pwsh|powershell"
)
# Programs that run the next command on the line: `| sudo -u root sh`.
PIPE_WRAPPERS = frozenset(
    {"env", "xargs", "sudo", "doas", "exec", "eval", "time", "nohup", "command"}
)
ASSIGNMENT_TOKEN = re.compile(r"[A-Za-z_]\w*=")
# A shell word: quoted runs and bare characters, or one stray quote.
TOKEN = re.compile(r"(?:\"[^\"]*\"|'[^']*'|[^\s\"'])+|\S")
# `|&` pipes stderr too; the `&` is part of the pipe, not the end of the stage.
PIPE = re.compile(r"(?<!\|)\|(?!\|)&?")
STAGE_END = re.compile(r"[|;&]")


class _Hit:
    """A match position for rules implemented without one regular expression."""

    def __init__(self, start: int):
        self._start = start

    def start(self) -> int:
        return self._start


def _single(pattern: re.Pattern[str]):
    return pattern.search


def _ordered(first: re.Pattern[str], second: re.Pattern[str]):
    """Match `second` somewhere after the first `first`. One pass per line, so linear time."""

    def match(line: str):
        start = first.search(line)
        return second.search(line, start.end()) if start else None

    return match


def _program(token: str) -> str:
    """A command's base name: no directory, no `.exe`, lower case."""
    base = token.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
    return base.removesuffix(".exe")


def _stage_program(tokens: Sequence[str], wanted) -> tuple[int, str] | None:
    """The (index, base name) of the program a pipeline stage runs.

    Skips environment assignments, wrappers such as sudo or env, their flags and
    the values of those flags, and strips quotes, parentheses, braces and
    semicolons from each word, so `| { bash; }` names bash.
    A word for which `wanted(base)` is true is returned even where it could be
    a flag value, so `sudo -E bash` still names bash.
    """
    wrapped = after_flag = False
    for index, raw in enumerate(tokens):
        token = raw.strip("\"'(){};")
        if not token:
            continue
        base = _program(token)
        if wanted(base):
            return index, base
        if base in PIPE_WRAPPERS:
            wrapped, after_flag = True, False
        elif token.startswith("-"):
            after_flag = True
        elif ASSIGNMENT_TOKEN.match(raw):
            after_flag = False
        elif wrapped and after_flag:
            after_flag = False  # the value of a wrapper option, as in `sudo -u root`
        else:
            return index, base
    return None


def _stage_runs_input(stage: str) -> bool:
    """True when a pipeline stage hands its input to an interpreter."""
    found = _stage_program(TOKEN.findall(stage), PIPE_INTERPRETER.fullmatch)
    return found is not None and bool(PIPE_INTERPRETER.fullmatch(found[1]))


GROUP_OPEN = re.compile(r"[ \t]*[{(]")


def _download_pipe(line: str):
    """Find a pipe into an interpreter after a download. Linear in the line length."""
    download = re.search(DOWNLOAD, line, FLAGS)
    if download is None:
        return None
    for pipe in PIPE.finditer(line, download.end()):
        if GROUP_OPEN.match(line, pipe.end()):
            # A `{ …; }` or `( … )` group passes its input to every command in it.
            # Each command up to the line end is checked: over-detecting is the safe side.
            rest = line[pipe.end() :]
            hit = any(_stage_runs_input(stage) for stage in STAGE_END.split(rest))
            return _Hit(pipe.start()) if hit else None
        end = STAGE_END.search(line, pipe.end())
        stage = line[pipe.end() : end.start() if end else len(line)]
        if _stage_runs_input(stage):
            return _Hit(pipe.start())
    return None


# `bash -lc "$(curl ...)"`, `eval "$(curl ...)"` and the backtick form.
SUBSTITUTION = re.compile(
    rf"\b(?:eval|source|{SHELLS}|python[0-9.]*|perl|ruby|node|php)\b"
    rf"(?:\s+-\S+){{0,8}}\s+[\"']?(?:\$\(|`)\s*{PATH_PREFIX}(?:curl|wget)\b",
    FLAGS,
)
EVAL = re.compile(r"\beval\b", FLAGS)
# `eval` used as a shell command with an argument, found on any line whatever
# the Markdown structure around it: `eval` as a word (line start, or after
# whitespace or one of ;&|({`'") then a quote, `$`, a backtick, `(` or a
# backslash, or whitespace then one of those, a `-` option or `NAME=`. Plain
# English ("uses eval to parse", "avoid eval.", "eval's") does not match.
EVAL_SHELL = re.compile(
    r"(?<![^\s;&|({`'\"])eval"
    r"(?:[ \t]+(?:[\"'$`(\\-]|[A-Za-z_][A-Za-z0-9_]*=)|[\"$`(\\]|'(?!s\b))",
    FLAGS,
)
# `eval WORD ...` followed later on the line by shell syntax, as in
# `eval echo $(curl ...)` or `eval set -- $ARGS`. Checked in linear time by
# comparing the first such `eval` with the last shell character on the line.
# Backticks are left out because prose cites commands in inline code, and an
# apostrophe inside a word ("doesn't") is prose, not a quote.
EVAL_WORD = re.compile(r"(?<![^\s;&|({`'\"])eval[ \t]+\S", FLAGS)
SHELL_LATER = re.compile(
    rf"[$\"\\|]|(?<![A-Za-z])'|'(?![A-Za-z])|`\s*{PATH_PREFIX}(?:curl|wget)\b",
    FLAGS,
)


def _eval_shell(line: str):
    match = EVAL_SHELL.search(line)
    if match:
        return match
    word = EVAL_WORD.search(line)
    if word is None:
        return None
    last = -1
    for later in SHELL_LATER.finditer(line, word.end()):
        last = later.start()
    return word if last >= word.end() else None


INLINE_CODE = re.compile(r"`([^`\n]+)`")
# For the `eval` rule, Markdown code is matched loosely so nested code is not
# missed: blockquote markers (`>`, possibly nested) are stripped first, a fence
# line may have any indentation (list items), any line indented by four spaces
# or a tab counts as an indented code block, and <pre> blocks count as code.
# Over-detecting is the safe side. This is not a Markdown parser, so EVAL_SHELL
# above is checked on every line as well.
QUOTE_PREFIX = re.compile(r"(?:[ \t]*>[ \t]?)*")
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")
INDENTED_CODE = re.compile(r"(?: {4}| {0,3}\t)")
PRE_OPEN = re.compile(r"<pre\b[^>]*>", re.IGNORECASE)
PRE_CLOSE = re.compile(r"</pre\s*>", re.IGNORECASE)
MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})
# Binary assets allowed without a text scan, by extension, when the file starts
# with that format's signature. Anything else under these names fails.
BINARY_MAGIC = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}
# Every unambiguous prefix of -EncodedCommand, plus the documented -ec alias.
ENCODED_COMMAND = "|".join(
    ["ec", *("encodedcommand"[:size] for size in range(1, len("encodedcommand") + 1))]
)

PS_DOWNLOAD = re.compile(
    r"\b(?:DownloadString|DownloadFile|WebClient|iwr|irm"
    r"|Invoke-WebRequest|Invoke-RestMethod)\b",
    FLAGS,
)
# Ways to turn text into a script block or run it as script, other than iex.
SCRIPTBLOCK = re.compile(
    r"\[(?:(?:System\.)?Management\.Automation\.)?ScriptBlock\]::Create\b"
    r"|\$ExecutionContext\.InvokeCommand\.(?:NewScriptBlock|InvokeScript)\b",
    FLAGS,
)
DOWNLOAD_EXECUTE = [
    ("pipes a download into a shell or interpreter", _download_pipe),
    (
        "pipes into Invoke-Expression",
        _single(re.compile(r"\|\s*(?:iex|Invoke-Expression)\b", FLAGS)),
    ),
    (
        "evaluates downloaded text",
        _ordered(re.compile(r"\b(?:iex|Invoke-Expression)\b", FLAGS), PS_DOWNLOAD),
    ),
    (
        "evaluates downloaded text",
        _ordered(SCRIPTBLOCK, PS_DOWNLOAD),
    ),
    ("runs a downloaded command substitution", _single(SUBSTITUTION)),
    (
        "runs a downloaded process substitution",
        _single(re.compile(rf"<\(\s*{PATH_PREFIX}(?:curl|wget)\b", FLAGS)),
    ),
]
ENCODED_PAYLOAD = [
    (
        "PowerShell encoded command",
        _ordered(
            re.compile(r"(?:powershell|pwsh)(?:\.exe)?\b", FLAGS),
            re.compile(rf"\s(?:--?|/)(?:{ENCODED_COMMAND})\b", FLAGS),
        ),
    ),
    ("PowerShell encoded command", _single(re.compile(r"\s-EncodedCommand\b", FLAGS))),
    (
        "base64 decoding",
        _ordered(
            re.compile(r"\bbase64\b", FLAGS),
            # -d, -D, --decode and combined short flags such as -di.
            re.compile(r"\s(?:-[A-Za-z]*[dD][A-Za-z]*|--decode)\b"),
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
# Runners whose first positional argument is the package; later ones are its arguments.
EXEC_RUNNERS = ("uvx", "bunx", "pipx run", "uv tool run", "npx", "npm exec")
EXEC_RUNNERS += ("pnpm dlx", "yarn dlx", "bun x")
NPM_RUNNERS = ("npx", "npm", "pnpm", "yarn", "bun", "bunx")
# Options whose value is a package (or a source that cannot carry an exact pin).
PACKAGE_OPTIONS = frozenset(
    {"--from", "--with", "--spec", "--package", "-r", "--requirement"}
    | {"--requirements", "-e", "--editable", "--with-requirements", "--with-editable"}
)
# Options whose value is not a package. Unknown options take no value, so a
# value they might have is checked as a package: a miss reports, never passes.
VALUE_OPTIONS = frozenset(
    {"--python", "-p", "-i", "--index-url", "--extra-index-url", "--index"}
    | {"--default-index", "-c", "--constraint", "--constraints", "--override"}
    | {"--overrides", "-t", "--target", "--prefix", "--root", "--cache-dir"}
    | {"--python-version", "--platform", "--python-platform", "--abi"}
    | {"--implementation", "--registry", "--cwd", "--dir", "-C", "--directory"}
    | {"--project", "--resolution", "--prerelease", "--exclude-newer"}
    | {"--find-links", "-f", "--build-constraint", "--build-constraints"}
    | {"--trusted-host", "--proxy", "--timeout", "--retries", "--src", "--log"}
    | {"--keyring-provider", "--index-strategy", "--link-mode", "--color"}
)
PIP_PINNED = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9._,-]*\])?"
    r"(?:===?[A-Za-z0-9][A-Za-z0-9.+!_-]*|@\d[A-Za-z0-9.+!_-]*)"
)
NPM_PINNED = re.compile(r"(?:@[\w.-]+/)?[\w.-]+@v?\d+\.\d+\.\d+(?:[-+][\w.-]+)?")
END_PUNCTUATION = ",;:)"
COMMAND_SPLIT = re.compile(r"&&|\|\||[;&(]")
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
    {"sudo", "env", "nohup", "time", "exec", "eval", "command", "call", "start"}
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
    r"|httpx|aiohttp|requests|socket|ftplib|netcat|nc|ncat|TcpClient|HttpClient)\b"
    r"|Net\.WebClient|/dev/(?:tcp|udp)/",
    FLAGS,
)
BASE64_CANDIDATE = re.compile(r"[A-Za-z0-9+/_-]{" + str(BASE64_RUN) + r",}={0,2}")
MARKUP = re.compile(r"[<>]|&lt;|&gt;|&#x0*3[ce];|&#0*6[02];", FLAGS)
# Anything outside printable ASCII, tab, CR and LF. Only these characters need
# the Unicode category lookup, so plain ASCII lines skip the per-character loop.
_SUSPECT_CHAR = re.compile(r"[^\x20-\x7e\t\r\n]")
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
        for suspect in _SUSPECT_CHAR.finditer(line):
            column, char = suspect.start() + 1, suspect.group()
            if skip_first and number == 1 and column == 1:
                continue
            rule = _classify(char)
            if rule:
                found.append(Finding(label, number, column, rule, _describe(char)))
        if "\\u" not in line and "\\U" not in line:
            continue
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


def _continuation(line: str) -> tuple[str, str] | None:
    """How a line continues onto the next one: (text to keep, joiner), or None.

    A shell backslash-newline disappears, so "cu" + backslash-newline + "rl"
    is "curl". A trailing pipe, and a PowerShell backtick that follows
    whitespace, continue the command with a space. A backtick right after a
    word closes Markdown inline code, so it does not continue the line.
    """
    if line.endswith("\\"):
        return line[:-1], ""
    stripped = line.rstrip()
    if stripped.endswith("|") and not stripped.endswith("||"):
        return line, " "
    if (
        stripped.endswith("`")
        and stripped[-2:-1] in {" ", "\t"}
        and not stripped.lstrip().startswith("```")
    ):
        return stripped[:-1], " "
    return None


def logical_spans(lines: list[str]) -> list[tuple[int, int, str]]:
    """Join continued lines into (first line, last line, text)."""
    joined: list[tuple[int, int, str]] = []
    index = 0
    while index < len(lines):
        first = index + 1
        parts: list[str] = []
        current = lines[index].rstrip("\r")
        while index + 1 < len(lines):
            rule = _continuation(current)
            if rule is None:
                break
            parts += [rule[0], rule[1]]
            index += 1
            current = lines[index].rstrip("\r")
        parts.append(current)
        joined.append((first, index + 1, "".join(parts)))
        index += 1
    return joined


def logical_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Join continuations. Each entry keeps its first physical line number."""
    return [(first, text) for first, _, text in logical_spans(lines)]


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


def is_download(segment: str) -> bool:
    return any(_program(token.strip("\"'")) in DOWNLOADERS for token in segment.split())


def piped_names(stage: str) -> list[str]:
    """Files a later pipeline stage writes from a download: `| tee f` or `| cat > f`."""
    tokens = stage.split()
    names: list[str] = []
    found = _stage_program(tokens, lambda base: base == "tee")
    if found is not None and found[1] == "tee":
        names += [
            _name(token)
            for token in tokens[found[0] + 1 :]
            if not token.startswith(("-", ">", "<"))
        ]
    for index, token in enumerate(tokens):
        if token in {">", ">>"} and index + 1 < len(tokens):
            names.append(_name(tokens[index + 1]))
        elif token.startswith(">") and len(token.lstrip(">")) > 0:
            names.append(_name(token.lstrip(">")))
    return [name for name in names if _usable(name)]


def downloaded_names(segment: str) -> list[str]:
    """File names a download command in this segment writes."""
    tokens = segment.split()
    lowered = [token.lower() for token in tokens]
    program = next(
        (
            _program(word.strip("\"'"))
            for word in tokens
            if _program(word.strip("\"'")) in DOWNLOADERS
        ),
        None,
    )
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
    wrapped = after_flag = False
    while index < len(tokens):
        token = tokens[index]
        if _interpreter(token) in INTERPRETERS:
            break
        if token.lower() in WRAPPERS:
            wrapped, after_flag = True, False
        elif index and token.startswith("-"):
            after_flag = True
        elif "=" in token and not token.startswith((".", "/", "~", "$")):
            after_flag = False
        elif "/" in token or "\\" in token:
            break
        elif wrapped and after_flag:
            after_flag = False  # an option value such as `root` in `sudo -u root`
        else:
            break
        index += 1
    if index >= len(tokens):
        return []
    program = tokens[index]
    base = _interpreter(program)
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
        # Every word that is not a flag, so a flag value (`python3 -W ignore p.py`)
        # cannot hide the script that follows it.
        return [_name(token) for token in rest if not token.startswith("-")]
    if "/" in program or "\\" in program:
        return [_name(program)]
    return []


def _interpreter(token: str) -> str:
    base = _program(token.strip("\"'"))
    return "python" if base.startswith("python") else base


def _runner_tokens(rest: str) -> list[str]:
    """The words of one runner command, ending at a redirect, comment or sentence end."""
    words: list[str] = []
    for raw in TOKEN.findall(COMMAND_SEPARATOR.split(rest)[0]):
        if raw[0] in "<>#" or re.match(r"\d+>", raw):
            break
        token = raw.replace('"', "").replace("'", "")
        last = False
        if token[-1:] in tuple(END_PUNCTUATION):
            last, token = True, token.rstrip(END_PUNCTUATION)
        if len(token) > 1 and token.endswith("."):
            last, token = (
                True,
                token.rstrip("."),
            )  # `pip install x==1.0.` ends a sentence
        if token:
            words.append(token)
        if last:
            break
    return words


def unpinned_runner(head: str, rest: str) -> bool:
    """True unless every package the runner command names has an exact version.

    `head` is the runner (`pip install`, `uvx`, `uv run ... --with`), `rest`
    the text after it. Install runners treat every positional word as a
    package. Exec runners (uvx, npx, ...) take the package from --from, --spec
    or -p, or else from the first positional word. A command naming no package
    at all, such as `pip install -r file`, is not pinned.
    """
    head = " ".join(head.lower().split())
    npm = head.split(" ", 1)[0] in NPM_RUNNERS
    executes = head.startswith(EXEC_RUNNERS)
    with_value = head.startswith("uv run")
    pinned = NPM_PINNED.fullmatch if npm else PIP_PINNED.fullmatch

    def exact(package: str) -> bool:
        return bool(pinned(package)) or (not npm and package.endswith(".whl"))

    words = _runner_tokens(rest.removeprefix("="))
    packages: list[str] = []
    package_option = False
    index = 0
    if with_value:
        # The text after `--with` starts with that option's value.
        if not words:
            return True
        packages.append(words[0])
        package_option = True
        index = 1
    while index < len(words):
        word = words[index]
        option, _, inline = word.partition("=")
        if word.startswith("-"):
            takes_package = option in PACKAGE_OPTIONS or (npm and option == "-p")
            takes_value = option in VALUE_OPTIONS and not takes_package
            if takes_package or takes_value:
                value = inline if inline else None
                if value is None and index + 1 < len(words):
                    index += 1
                    value = words[index]
                if takes_package:
                    package_option = True
                    packages.append(value or "")
            index += 1
            continue
        if executes or with_value:
            if not package_option:
                packages.append(word)
            break  # later words are the command and its arguments
        packages.append(word)
        index += 1
    return not packages or not all(exact(package) for package in packages)


def _code_lines(lines: list[str]) -> set[int]:
    """Physical line numbers treated as Markdown code for the `eval` rule.

    Lines between fence lines (a fence line may have any indentation or
    blockquote depth), any line (inside a blockquote or not) indented by four
    spaces or a tab, and every line of a <pre> block. Fence tracking is line
    based, so input CommonMark reads differently can put it out of step;
    EVAL_SHELL covers that case.
    """
    inside = _pre_lines(lines)
    fence = None
    for number, raw in enumerate(lines, 1):
        line = raw.rstrip("\r")
        content = line[QUOTE_PREFIX.match(line).end() :]
        match = FENCE.match(content)
        if fence is None:
            if match:
                fence = match.group(1)
            elif INDENTED_CODE.match(line) or INDENTED_CODE.match(content):
                inside.add(number)
            continue
        if (
            match
            and match.group(1)[0] == fence[0]
            and len(match.group(1)) >= len(fence)
            and not content[match.end() :].strip()
        ):
            fence = None
        else:
            inside.add(number)
    return inside


def _pre_lines(lines: list[str]) -> set[int]:
    """Lines from a <pre> tag through its </pre>, case-insensitive.

    An unclosed <pre> runs to the end of the file.
    """
    inside: set[int] = set()
    open_pre = False
    for number, line in enumerate(lines, 1):
        touched = open_pre
        position = 0
        while True:
            tag = (PRE_CLOSE if open_pre else PRE_OPEN).search(line, position)
            if tag is None:
                break
            touched = True
            open_pre = not open_pre
            position = tag.end()
        if touched:
            inside.add(number)
    return inside


def _eval_match(line: str, code: bool):
    """`eval` in code, or `eval` with a shell argument anywhere.

    In Markdown prose, `eval` inside an inline code span counts too.
    """
    if code:
        return EVAL.search(line)
    match = _eval_shell(line)
    if match:
        return match
    for span in INLINE_CODE.finditer(line):
        match = EVAL.search(span.group(1))
        if match:
            return _Hit(span.start(1) + match.start())
    return None


def _eval_hit(
    lines: list[str], first: int, last: int, joined: str, code: set[int] | None
) -> tuple[int, int] | None:
    """(line, 0-based column) of `eval` in a logical span, or None.

    `code` is the set of Markdown code lines, or None for a file that is all
    code. Each physical line is checked first so the finding names the line
    the `eval` is on. The joined text is checked last, as code when any of
    its physical lines is code.
    """
    for number in range(first, last + 1):
        match = _eval_match(
            lines[number - 1].rstrip("\r"), code is None or number in code
        )
        if match:
            return number, match.start()
    span_code = code is None or any(n in code for n in range(first, last + 1))
    match = _eval_match(joined, span_code)
    return (first, match.start()) if match else None


def _pattern_findings(
    label: str, lines: list[str], markdown: bool = False
) -> list[Finding]:
    found: dict[tuple[int, str], Finding] = {}

    def add(number: int, column: int, rule: str, detail: str) -> None:
        found.setdefault((number, rule), Finding(label, number, column, rule, detail))

    code_lines = _code_lines(lines) if markdown else None
    downloads = False
    chmods: list[tuple[int, int]] = []
    saved: dict[str, int] = {}
    for number, last, line in logical_spans(lines):
        for detail, matcher in DOWNLOAD_EXECUTE:
            match = matcher(line)
            if match:
                add(number, match.start() + 1, "download_execute", detail)
        hit = _eval_hit(lines, number, last, line, code_lines)
        if hit:
            add(hit[0], hit[1] + 1, "download_execute", "uses eval")
        for detail, matcher in ENCODED_PAYLOAD:
            match = matcher(line)
            if match:
                add(number, match.start() + 1, "encoded_payload", detail)
        match = BASE64_CANDIDATE.search(line) if len(line) >= BASE64_RUN else None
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
            rest = runner.group("rest")
            head = runner.group()[: len(runner.group()) - len(rest)]
            if unpinned_runner(head, rest):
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
        for command in COMMAND_SPLIT.split(line):
            piped = False  # an earlier stage of this pipeline downloads
            for stage in command.split("|"):
                for name in run_targets(stage):
                    if name in saved and saved[name] <= number:
                        add(
                            number,
                            1,
                            "download_execute",
                            f"runs {name}, which the file downloads",
                        )
                names = downloaded_names(stage)
                if piped:
                    names += piped_names(stage)
                for name in names:
                    saved.setdefault(name, number)
                piped = piped or is_download(stage)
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
    """Network use in a launcher, on physical lines and on joined logical lines."""
    found: dict[int, Finding] = {}
    for number, line in enumerate(lines, 1):
        match = LAUNCHER_NETWORK.search(line)
        if match:
            found[number] = Finding(
                label,
                number,
                match.start() + 1,
                "launcher_network",
                f"launcher uses '{match.group()}'",
            )
    for first, last, line in logical_spans(lines):
        if any(number in found for number in range(first, last + 1)):
            continue
        match = LAUNCHER_NETWORK.search(line)
        if match:
            found[first] = Finding(
                label,
                first,
                match.start() + 1,
                "launcher_network",
                f"launcher uses '{match.group()}' across a line continuation",
            )
    return list(found.values())


def _in_scripts(path: Path, relative: Path) -> bool:
    """True for files in a skill's scripts/ folder, however the scan was started.

    A scan of the file itself or of the scripts/ folder has no `scripts` part in
    its relative path, so the resolved path is checked too: the file's own
    folder, or a `scripts` folder below a `skills` folder.
    """
    if "scripts" in relative.parts[:-1]:
        return True
    parts = path.resolve().parts[:-1]
    if parts and parts[-1] == "scripts":
        return True
    if "skills" in parts:
        below = parts[len(parts) - parts[::-1].index("skills") :]
        return "scripts" in below
    return False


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
    suffix = path.suffix.lower()
    # A skill's scripts/ folder holds launchers, so an image name there gets no allowance.
    if suffix in BINARY_MAGIC and not _in_scripts(path, relative):
        if data.startswith(BINARY_MAGIC[suffix]):
            return []
        detail = f"content does not match the {suffix} file signature"
        return [Finding(label, 1, 1, "binary_mismatch", detail)]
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
    markdown = suffix in MARKDOWN_SUFFIXES
    findings += _pattern_findings(label, lines, markdown=markdown)
    if _in_scripts(path, relative):
        findings += _launcher_findings(label, lines)
    if path.name == "SKILL.md":
        findings += _frontmatter_findings(label, path.parent.name, lines)
    return findings


def _walk(root: Path) -> list[Path]:
    """Files and symbolic links under root. Linked directories are listed, not entered."""
    found: list[Path] = []
    for directory, folders, files in os.walk(root, followlinks=False):
        here = Path(directory)
        found += [here / name for name in files]
        found += [here / name for name in folders if (here / name).is_symlink()]
    return found


def scan(roots: Sequence[Path]) -> dict[str, object]:
    findings: list[Finding] = []
    files = 0
    for root in roots:
        if root.is_dir():
            candidates = sorted(_walk(root))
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
