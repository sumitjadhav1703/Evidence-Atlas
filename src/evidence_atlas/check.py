"""Verify plain report citations against canonical evidence blocks."""

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from heapq import merge
from itertools import chain
from string import punctuation

from markdown_it import MarkdownIt

from .anchors import CITATION, anchor, normalize_text
from .models import Evidence

_STATUSES = ("verified", "not_found", "anchor_missing", "quote_mismatch")
_ESCAPE = rf"\\([{re.escape(punctuation)}“”])"
_ESCAPED_PUNCTUATION = re.compile(_ESCAPE)
_MARKDOWN = MarkdownIt("commonmark").disable("inline")
_LINE_END = re.compile(r"\r\n?|\n")
_BLANK_LINE = re.compile(r"(?m)^[ \t]*\r?\n")
_TICKS = re.compile(r"`+")
_INLINE = re.compile(rf"{_ESCAPE}|(?P<code>`+)|(?P<comment><!--)")
_PROSE_BREAK = re.compile(r"(?m)^[^\S\n]*\n|\x01+")
_ITEM = re.compile(
    rf'{_ESCAPE}|(?P<quote>"(?:\\[\s\S]|[^"\\])*"|“(?:\\[\s\S]|[^“”\\])*”)'
    rf"|(?P<citation>{CITATION.pattern})"
)
_MAX_FUZZY_QUOTE = 160
_MAX_FUZZY_PREFIX = 640
_MAX_FUZZY_BLOCKS = 64
_MAX_FUZZY_COMPARISONS = 1024


@dataclass(frozen=True)
class _Reference:
    offset: int
    anchor: str | None = None
    quote: str | None = None


def _markdown_spans(report: str):
    """Map CommonMark code blocks and inline containers to report offsets."""
    offsets = [0, *(match.end() for match in _LINE_END.finditer(report)), len(report)]
    for token in _MARKDOWN.parse(report):
        if token.type in {"inline", "fence", "code_block"} and token.map is not None:
            start, end = token.map
            yield offsets[start], offsets[end], token.type


def _literal_ranges(report: str):
    """Yield literal spans in order, giving precedence to their opening marker."""
    blocks = []
    boundaries = {match.start() for match in _BLANK_LINE.finditer(report)}
    for start, end, kind in _markdown_spans(report):
        boundaries.update((start, end))
        if kind != "inline":
            blocks.append((start, end, "block", None))
    boundaries = sorted(boundaries)
    positions = defaultdict(list)
    for run in _TICKS.finditer(report):
        positions[len(run[0])].append(run.start())
    inline = (
        (token.start(), token.end(), token.lastgroup, token[0])
        for token in _INLINE.finditer(report)
        if token.lastgroup is not None
    )
    covered_until = 0
    for start, end, kind, value in merge(blocks, inline, key=lambda event: event[0]):
        if start < covered_until:
            continue
        if kind == "comment":
            close = report.find("-->", end)
            covered_until = close + 3 if close >= 0 else len(report)
            yield start, covered_until, "\0"
        elif kind == "block":
            covered_until = end
            yield start, end, "\x01"
        elif kind == "code":
            width = len(value)
            same_width = positions[width]
            next_tick = bisect_right(same_width, start)
            next_block = bisect_right(boundaries, start)
            boundary = (
                boundaries[next_block] if next_block < len(boundaries) else len(report)
            )
            if next_tick < len(same_width) and same_width[next_tick] < boundary:
                covered_until = same_width[next_tick] + width
                yield start, covered_until, "\0"


def _mask_literals(report: str) -> str:
    # Slot-for-slot placeholders keep columns intact and prevent artificial
    # adjacency. Block literals also terminate any open prose section.
    parts = []
    offset = 0
    for start, end, marker in _literal_ranges(report):
        parts.extend((report[offset:start], marker * (end - start)))
        offset = end
    parts.append(report[offset:])
    return "".join(parts)


def _references(report: str):
    prose = _mask_literals(report)
    breaks = ((match.start(), match.end()) for match in _PROSE_BREAK.finditer(prose))
    section_start = 0
    for section_end, next_section in chain(breaks, ((len(report), len(report)),)):
        pending = None
        linked = False
        previous_end = 0
        for item in _ITEM.finditer(prose, section_start, section_end):
            if item.lastgroup is None:
                continue
            if pending and (
                item.lastgroup == "quote" or prose[previous_end : item.start()].strip()
            ):
                if not linked:
                    yield pending
                pending = None
            if item.lastgroup == "quote":
                quote = _ESCAPED_PUNCTUATION.sub(
                    r"\1", report[item.start() + 1 : item.end() - 1]
                )
                pending = _Reference(item.start(), quote=quote)
                linked = False
            elif pending:
                yield _Reference(pending.offset, item["citation"][1:-1], pending.quote)
                linked = True
            else:
                yield _Reference(item.start(), item["citation"][1:-1])
            previous_end = item.end()
        if pending and not linked:
            yield pending
        section_start = next_section


def _blocks(evidence: Evidence) -> dict[str, str]:
    return {
        anchor(source.id, block.id): normalize_text(block.text)
        for source in evidence.sources
        for block in source.blocks
    }


def _matches(blocks: dict[str, str], phrase: str):
    if phrase:
        yield from (key for key, text in blocks.items() if phrase in text)


@dataclass
class _Approximate:
    threshold: float
    remaining: int = _MAX_FUZZY_COMPARISONS

    def suggest(
        self, phrase: str, cited: str | None, blocks: dict[str, str]
    ) -> dict | None:
        if not 0 < len(phrase) <= _MAX_FUZZY_QUOTE or not self.remaining:
            return None
        candidates = blocks.items()
        if cited in blocks:
            candidates = chain(((cited, blocks[cited]),), candidates)
        count = phrase.count(" ") + 1
        best = None
        best_score = self.threshold
        matcher = SequenceMatcher(None, phrase, autojunk=False)
        for index, (key, text) in enumerate(candidates):
            if index >= _MAX_FUZZY_BLOCKS or self.remaining == 0:
                break
            if index and key == cited:
                continue
            words = text[:_MAX_FUZZY_PREFIX].split()
            for start in range(max(1, len(words) - count + 1)):
                sample = " ".join(words[start : start + count])
                if len(sample) > _MAX_FUZZY_QUOTE:
                    continue
                self.remaining -= 1
                matcher.set_seq2(sample)
                if matcher.quick_ratio() >= best_score:
                    score = matcher.ratio()
                    if score > best_score or (best is None and score == best_score):
                        best = {"anchor": key, "score": score}
                        best_score = score
                if self.remaining == 0:
                    break
        return best


def verify_report(evidence: Evidence, report: str, fuzzy: float | None = None) -> dict:
    if fuzzy is not None and not 0 < fuzzy <= 1:
        raise ValueError(
            "The approximate similarity threshold must be greater than 0 and at most 1."
        )
    blocks = _blocks(evidence)
    fuzzy_search = _Approximate(fuzzy) if fuzzy is not None else None
    lines = [0, *(match.end() for match in re.finditer(r"\n", report))]
    counts = dict.fromkeys(_STATUSES, 0)
    checks = []
    suggested = {}
    for reference in _references(report):
        phrase = normalize_text(reference.quote) if reference.quote is not None else ""
        if reference.anchor is None:
            status = "not_found"
        elif reference.anchor not in blocks:
            status = "anchor_missing"
        elif reference.quote is not None and (
            not phrase or phrase not in blocks[reference.anchor]
        ):
            status = "quote_mismatch"
        else:
            status = "verified"

        suggestion = approximate = None
        if status != "verified" and phrase:
            if phrase not in suggested:
                suggested[phrase] = next(_matches(blocks, phrase), None)
            suggestion = suggested[phrase]
            if suggestion is None and fuzzy_search:
                approximate = fuzzy_search.suggest(phrase, reference.anchor, blocks)
        line = bisect_right(lines, reference.offset)
        counts[status] += 1
        checks.append(
            {
                "status": status,
                "line": line,
                "column": reference.offset - lines[line - 1] + 1,
                "anchor": reference.anchor,
                "quote": reference.quote,
                "suggested_anchor": suggestion,
                "approximate": approximate,
            }
        )
    status = "verified" if checks and counts["verified"] == len(checks) else "not_found"
    return {"status": status, "counts": counts, "checks": checks}


def find_anchors(evidence: Evidence, quote: str) -> dict:
    matches = list(_matches(_blocks(evidence), normalize_text(quote)))
    return {
        "quote": quote,
        "anchors": matches,
        "status": "verified" if matches else "not_found",
    }
