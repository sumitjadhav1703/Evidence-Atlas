"""Robots Exclusion Protocol rules for the EvidenceAtlas product token."""

import re
import string
from dataclasses import dataclass
from urllib.parse import quote

from yarl import URL

PRODUCT_TOKEN = "EvidenceAtlas"
ROBOTS_LIMIT = 500 * 1024
ROBOTS_PATH = "/robots.txt"
# The product token is the leading run of letters, "_" and "-", so
# "GPTBot/1.0" names "gptbot" and "EvidenceAtlas/1.0" names this crawler.
# "*" is the wildcard only on its own or before whitespace, never in "*bot".
_USER_AGENT = re.compile(r"[A-Za-z_-]+|\*(?=[ \t]|$)")
_PERCENT = re.compile(r"%([a-fA-F0-9]{2})|%")
_UNRESERVED = frozenset(string.ascii_letters + string.digits + "-._~")
_URI_DELIMITERS = ":/?[]@!&'()+,;=%"


def _normalize(value: str, *, pattern: bool) -> str:
    def escaped(match: re.Match[str]) -> str:
        hex_digits = match.group(1)
        if hex_digits is None:
            return "%25"
        character = chr(int(hex_digits, 16))
        return character if character in _UNRESERVED else f"%{hex_digits.upper()}"

    safe = _URI_DELIMITERS + ("*" if pattern else "")
    return _PERCENT.sub(escaped, quote(value, safe=safe))


@dataclass(frozen=True, slots=True)
class _Rule:
    prefix: str
    pieces: tuple[str, ...]
    suffix: str | None
    anchored: bool
    priority: int
    allow: bool

    @classmethod
    def from_pattern(cls, pattern: str, allow: bool) -> "_Rule":
        anchored = pattern.endswith("$")
        literal = _normalize(pattern.removesuffix("$"), pattern=True)
        prefix, separator, remainder = literal.partition("*")
        priority = len(literal) + anchored
        if not separator:
            return cls(prefix, (), None, anchored, priority, allow)
        parts = remainder.split("*")
        suffix = parts.pop() if anchored else None
        return cls(
            prefix, tuple(filter(None, parts)), suffix, anchored, priority, allow
        )

    def matches(self, path: str) -> bool:
        if not path.startswith(self.prefix):
            return False
        if self.suffix is None and self.anchored:
            return len(path) == len(self.prefix)
        start, end = len(self.prefix), len(path)
        if self.suffix is not None:
            if not path.endswith(self.suffix):
                return False
            end -= len(self.suffix)
            if start > end:
                return False
        # Find literal pieces in order. Each successful search advances past
        # the piece, and a failed search ends the match without backtracking.
        for piece in self.pieces:
            index = path.find(piece, start, end)
            if index < 0:
                return False
            start = index + len(piece)
        return True


@dataclass(frozen=True, slots=True)
class RobotsRules:
    rules: tuple[_Rule, ...] = ()

    def allows(self, url: URL) -> bool:
        if url.raw_path == ROBOTS_PATH:
            return True
        path = _normalize(url.raw_path_qs, pattern=False)
        return next((rule.allow for rule in self.rules if rule.matches(path)), True)


def parse_robots(data: bytes) -> RobotsRules:
    """Match exact user-agent groups, falling back to the wildcard groups."""
    token = PRODUCT_TOKEN.lower()
    rules: dict[str, set[tuple[str, bool]]] = {token: set(), "*": set()}
    group = set()
    saw_rule = False
    has_exact_group = False
    # Surrogate escapes identify invalid UTF-8 without discarding valid lines.
    text = data.decode("utf-8-sig", errors="surrogateescape").replace("\r", "\n")
    for line in text.split("\n"):
        directive, separator, value = line.partition("#")[0].partition(":")
        if not separator:
            continue
        directive, value = directive.strip(" \t").lower(), value.strip(" \t")
        if directive == "user-agent":
            # Any user-agent line after a rule starts a new group, even when
            # its token (such as "GPTBot/1.0") is not one this crawler
            # matches, so that group's rules never bleed into ours.
            if saw_rule:
                group = set()
                saw_rule = False
            match = _USER_AGENT.match(value)
            if match is None:
                continue
            value = match[0].lower()
            has_exact_group |= value == token
            if value in rules:
                group.add(value)
        elif directive in {"allow", "disallow"}:
            if value and (
                not value.startswith(("/", "*"))
                or any(
                    ord(c) <= 32 or ord(c) == 127 or 0xDC80 <= ord(c) <= 0xDCFF
                    for c in value
                )
            ):
                continue
            saw_rule = True
            if value:
                for agent in group:
                    rules[agent].add((value, directive == "allow"))
    selected = rules[token if has_exact_group else "*"]
    compiled = (_Rule.from_pattern(pattern, allow) for pattern, allow in selected)
    return RobotsRules(
        tuple(
            sorted(compiled, key=lambda rule: (rule.priority, rule.allow), reverse=True)
        )
    )
