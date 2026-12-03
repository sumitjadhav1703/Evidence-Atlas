"""Robots Exclusion Protocol rules for the EvidenceAtlas product token."""

import re
import string
from dataclasses import dataclass, field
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


# Characters that make a rule value invalid: controls, DEL and the surrogate
# escapes that stand for undecodable bytes. RFC 9309 allows a space, which
# _normalize percent-encodes as "%20", the form a request path carries.
_INVALID_RULE = re.compile("[\x00-\x1f\x7f\udc80-\udcff]")


def _escaped(match: re.Match[str]) -> str:
    hex_digits = match.group(1)
    if hex_digits is None:
        return "%25"
    character = chr(int(hex_digits, 16))
    return character if character in _UNRESERVED else f"%{hex_digits.upper()}"


def _normalize(value: str, *, pattern: bool) -> str:
    quoted = quote(value, safe=_URI_DELIMITERS + "*" if pattern else _URI_DELIMITERS)
    # quote() leaves "%" alone, so without one there is nothing to rewrite.
    return _PERCENT.sub(_escaped, quoted) if "%" in quoted else quoted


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
    # Positions in ``rules`` grouped by literal prefix, and the distinct
    # prefix lengths in ascending order.
    _by_prefix: dict[str, list[int]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _lengths: list[int] = field(
        default_factory=list, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        for position, rule in enumerate(self.rules):
            self._by_prefix.setdefault(rule.prefix, []).append(position)
        self._lengths.extend(sorted({len(prefix) for prefix in self._by_prefix}))

    def allows(self, url: URL) -> bool:
        if url.raw_path == ROBOTS_PATH:
            return True
        path = _normalize(url.raw_path_qs, pattern=False)
        # A rule can match only a path that starts with its literal prefix,
        # so only the rules filed under a prefix of ``path`` are tested, in
        # priority order: the first match is the one a full scan finds.
        candidates: list[int] = []
        for length in self._lengths:
            if length > len(path):
                break
            candidates += self._by_prefix.get(path[:length], ())
        candidates.sort()
        rules = self.rules
        return next(
            (rules[i].allow for i in candidates if rules[i].matches(path)), True
        )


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
            # Even a rejected rule ends the group's user-agent run.
            saw_rule = True
            if value and (
                not value.startswith(("/", "*")) or _INVALID_RULE.search(value)
            ):
                continue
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
