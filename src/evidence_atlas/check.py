"""Verify plain report citations against canonical evidence blocks."""

import re
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from heapq import merge, nsmallest
from itertools import accumulate, chain, product
from string import punctuation

from markdown_it import MarkdownIt

from .anchors import CITATION, anchor, normalize_text
from .models import Evidence

_STATUSES = ("verified", "not_found", "anchor_missing", "quote_mismatch")
_ESCAPE = rf"\\([{re.escape(punctuation)}“”„])"
_ESCAPED_PUNCTUATION = re.compile(_ESCAPE)
_MARKDOWN = MarkdownIt("commonmark").disable("inline")
_LINE_END = re.compile(r"\r\n?|\n")
_QUOTE_OPENERS = '["“„]'
_BLANK_LINE = re.compile(r"(?m)^[ \t]*\r?\n")
_TICKS = re.compile(r"`+")
_INLINE = re.compile(rf"{_ESCAPE}|(?P<code>`+)|(?P<comment><!--)")
_PROSE_BREAK = re.compile(r"(?m)^[^\S\n]*\n|\x01+")
_ITEM = re.compile(
    rf"{_ESCAPE}|(?P<quote>{_QUOTE_OPENERS})|(?P<citation>{CITATION.pattern})"
)
# Trivial punctuation that may sit between a closing quote and its anchor.
_LINK_GAP = re.compile(r"[\s.,;:()\u2014\u2013-]*")
# Approximate suggestions are advisory and bounded (audit M10). Each quote
# gets its own work and shared-word budgets, capped again per report.
_MAX_FUZZY_QUOTE = 160
_MAX_FUZZY_SAMPLE = 2 * _MAX_FUZZY_QUOTE
_MAX_FUZZY_BLOCKS = 64
_MAX_FUZZY_ALIGNMENTS = 4  # best word alignments tried in each block
# Work is counted in characters. Pre-checking quote a against window b
# costs len(a) + len(b); SequenceMatcher.ratio() costs len(a) * len(b),
# which tracks its running time on low-entropy text. The report cap is
# below main's nominal worst case of 1,024 ratios of 160 by 160 characters.
_MAX_FUZZY_WORK = 1 << 20  # per quote: about 40 ratios of 160 by 160
_MAX_FUZZY_REPORT_WORK = 1 << 24
_MAX_FUZZY_VOTES = 8_192  # shared-word positions examined per quote
_MAX_FUZZY_REPORT_VOTES = 262_144
_WORD_EDGES = punctuation + "“”‘’"


class _Quotes:
    """Where the quote opened at each offset of one prose section would end.

    Every opener's span depends only on the text after it, so the earliest
    opener in reading order wins and nothing inside its span can open,
    close or steal a quote outside it:

    * a straight quote closes at the next unescaped straight quote;
    * a curly quote “ closes at the matching ”, with inner “…” pairs nested
      and „ read as an ordinary character;
    * a low quote „ closes at the next “ or ” (German and Polish styles).

    Spans are computed right to left in one pass per section, so adversarial
    runs of unclosed quotes stay linear and no quote crosses a section.
    """

    def __init__(self, text: str, start: int, end: int) -> None:
        self.text = text
        self.start = start
        size = end - start
        live = [True] * size  # False for a backslash and the character it escapes
        index = 0
        while index < size:
            if text[start + index] == "\\":
                live[index] = False
                if index + 1 < size:
                    live[index + 1] = False
                index += 2
            else:
                index += 1
        # next_straight[i] / next_high[i]: first live " / “” at or after i.
        # curly[i]: the ” that closes a “ whose content starts at i.
        self.next_straight = [-1] * (size + 1)
        self.next_high = [-1] * (size + 1)
        self.curly = [-1] * (size + 1)
        for index in range(size - 1, -1, -1):
            char = text[start + index] if live[index] else ""
            self.next_straight[index] = (
                index if char == '"' else self.next_straight[index + 1]
            )
            self.next_high[index] = (
                index if char in ("“", "”") else self.next_high[index + 1]
            )
            if char == "”":
                self.curly[index] = index
            elif char == "“":
                inner = self.curly[index + 1]
                self.curly[index] = -1 if inner < 0 else self.curly[inner + 1]
            else:
                self.curly[index] = self.curly[index + 1]

    def end(self, position: int) -> int | None:
        """Return the end of the quote opened at ``position``, or None."""
        opener = self.text[position]
        if opener == '"':
            table = self.next_straight
        elif opener == "„":
            table = self.next_high
        else:
            table = self.curly
        close = table[position - self.start + 1]
        return None if close < 0 else self.start + close + 1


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
    """Yield literal spans in order, giving precedence to their opening marker.

    Code spans pair backticks exactly as CommonMark does, regardless of
    quotes, so the checker masks what a reader sees as code and nothing else.
    A quote whose backtick pairs outside it therefore fails closed; authors
    escape such backticks (\\`) to quote them.
    """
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
    comment_closers = True
    for start, end, kind, value in merge(blocks, inline, key=lambda event: event[0]):
        if start < covered_until:
            continue
        if kind == "comment":
            # An unclosed opener is literal text, never a mask for the rest
            # of the report. Once no closer remains, later openers skip the
            # search so many unclosed openers stay linear.
            close = report.find("-->", end) if comment_closers else -1
            if close >= 0:
                covered_until = close + 3
                yield start, covered_until, "\0"
            else:
                comment_closers = False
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
        position = section_start
        quotes = _Quotes(prose, section_start, section_end)
        while item := _ITEM.search(prose, position, section_end):
            start = item.start()
            position = item.end()
            kind = item.lastgroup
            if kind is None:
                continue
            closed = True
            if kind == "quote":
                close = quotes.end(start)
                if close is None and prose[start] == '"':
                    # A lone straight quote is usually an inch or ditto mark.
                    continue
                if close is None:
                    # An unclosed curly or low quote fails closed: its text
                    # runs to the section end and is reported, so an inner
                    # quote cannot verify in its place.
                    close, closed = section_end, False
                position = close
            if pending and (
                kind == "quote" or not _LINK_GAP.fullmatch(prose, previous_end, start)
            ):
                if not linked:
                    yield pending
                pending = None
            if kind == "quote":
                quote = _ESCAPED_PUNCTUATION.sub(
                    r"\1", report[start + 1 : position - 1 if closed else position]
                )
                pending = _Reference(start, quote=quote)
                linked = False
            elif pending:
                yield _Reference(pending.offset, item["citation"][1:-1], pending.quote)
                linked = True
            else:
                yield _Reference(start, item["citation"][1:-1])
            previous_end = position
        if pending and not linked:
            yield pending
        section_start = next_section


class _Blocks(Mapping[str, str]):
    """Normalized block text by anchor, in pack order, normalized on first use.

    A verified report reads only the blocks it cites. The first search over
    every block (``matches``) tests each block in turn. Later searches join
    all normalized texts once with newlines, which no normalized text or
    phrase contains, so one ``str.find`` pass replaces a substring test per
    block and a match never spans two blocks.
    """

    def __init__(self, evidence: Evidence) -> None:
        self._raw = {
            anchor(source.id, block.id): block.text
            for source in evidence.sources
            for block in source.blocks
        }
        self._normalized: dict[str, str] = {}
        self._joined: str | None = None
        self._keys: list[str] = []
        self._starts: list[int] = []
        self._lengths: list[int] = []
        self._index: dict[str, int] = {}
        self._searched = False

    def __getitem__(self, key: str) -> str:
        if self._joined is not None:
            if not self._index:
                self._index = {key: index for index, key in enumerate(self._keys)}
            index = self._index[key]
            start = self._starts[index]
            end = start + self._lengths[index]
            return self._joined[start:end]
        text = self._normalized.get(key)
        if text is None:
            text = self._normalized[key] = normalize_text(self._raw[key])
        return text

    def __contains__(self, key: object) -> bool:
        return key in self._raw

    def __iter__(self):
        return iter(self._raw)

    def __len__(self) -> int:
        return len(self._raw)

    def _join(self) -> str:
        if self._joined is None:
            normalized = self._normalized
            texts = [
                normalized[key] if key in normalized else normalize_text(text)
                for key, text in self._raw.items()
            ]
            self._keys = list(self._raw)
            self._lengths = [len(text) for text in texts]
            self._starts = list(
                accumulate((length + 1 for length in self._lengths), initial=0)
            )[:-1]
            self._joined = "\n".join(texts)
            # The joined text now holds the only copy of each normalized block.
            normalized.clear()
        return self._joined

    def matches(self, phrase: str):
        """Yield, in pack order, every anchor whose block contains ``phrase``."""
        if not phrase:
            return
        if self._joined is None and (not self._searched or "\n" in phrase):
            # A single search (find_anchors, or a report with one unmatched
            # quote) reads the blocks once and stops at the first hit when
            # only that is needed. Normalized phrases never contain "\n".
            self._searched = True
            normalized = self._normalized
            for key, raw in self._raw.items():
                text = normalized.get(key)
                if text is None:
                    text = normalized[key] = normalize_text(raw)
                if phrase in text:
                    yield key
            return
        joined = self._join()
        position = 0
        while (found := joined.find(phrase, position)) >= 0:
            index = bisect_right(self._starts, found) - 1
            yield self._keys[index]
            if index + 1 == len(self._starts):
                break
            position = self._starts[index + 1]


def _fold(word: str) -> str:
    return word.strip(_WORD_EDGES).casefold()


@dataclass
class _Approximate:
    """Suggest the block whose word window best matches a failed quote.

    Windows are aligned on words the quote shares with a block, anywhere in
    the block, and are one word shorter, equal and one word longer than the
    quote. ``real_quick_ratio()`` and ``quick_ratio()`` discard a window
    before the costly ``ratio()``. Every quote has its own budget, so one
    mismatch cannot starve the rest of the report. A suggestion never
    changes a status.
    """

    threshold: float
    work: int = _MAX_FUZZY_REPORT_WORK
    votes: int = _MAX_FUZZY_REPORT_VOTES
    _words: dict[str, tuple[list[str], dict[str, list[int]]]] = field(
        default_factory=dict
    )
    _seen: dict[tuple[str, str | None], dict | None] = field(default_factory=dict)

    def _indexed(self, key: str, text: str) -> tuple[list[str], dict[str, list[int]]]:
        cached = self._words.get(key)
        if cached is None:
            words = text.split()
            positions: dict[str, list[int]] = defaultdict(list)
            for position, word in enumerate(words):
                positions[_fold(word)].append(position)
            cached = self._words[key] = (words, dict(positions))
        return cached

    def suggest(
        self, phrase: str, cited: str | None, blocks: Mapping[str, str]
    ) -> dict | None:
        if not 0 < len(phrase) <= _MAX_FUZZY_QUOTE:
            return None
        if (phrase, cited) in self._seen:
            return self._seen[phrase, cited]
        if self.work <= 0:
            return None
        quote = phrase.split()
        count = len(quote)
        offsets: dict[str, list[int]] = defaultdict(list)
        for offset, word in enumerate(quote):
            if folded := _fold(word):
                offsets[folded].append(offset)
        widths = [count] + ([count - 1] if count > 1 else []) + [count + 1]
        budget = work_left = min(_MAX_FUZZY_WORK, self.work)
        votes_left = min(_MAX_FUZZY_VOTES, self.votes)
        candidates = blocks.items()
        if cited in blocks:
            candidates = chain(((cited, blocks[cited]),), candidates)
        best = None
        best_score = self.threshold
        matcher = SequenceMatcher(None, phrase, autojunk=False)
        characters = Counter(phrase)
        for index, (key, text) in enumerate(candidates):
            if index >= _MAX_FUZZY_BLOCKS or work_left <= 0:
                break
            if index and key == cited:
                continue
            words, positions = self._indexed(key, text)
            # Vote for the alignment each shared word implies, rarest word
            # first, so common words cannot exhaust the budget.
            alignment: dict[int, int] = defaultdict(int)
            shared = sorted(
                (len(positions[word]), word) for word in offsets if word in positions
            )
            for _, word in shared:
                for position in positions[word]:
                    if votes_left < len(offsets[word]):
                        break
                    votes_left -= len(offsets[word])
                    for offset in offsets[word]:
                        alignment[max(0, position - offset)] += 1
            starts = nsmallest(
                _MAX_FUZZY_ALIGNMENTS,
                alignment,
                key=lambda start: (-alignment[start], start),
            )
            if not starts and len(words) <= count + 1:
                starts = [0]
            for start, width in product(starts, widths):
                sample = " ".join(words[start : start + width])
                if not sample or len(sample) > _MAX_FUZZY_SAMPLE:
                    continue
                # A window the budget cannot pay for ends this quote's search.
                cost = len(phrase) + len(sample)
                if work_left < cost:
                    work_left = 0
                    break
                work_left -= cost
                # SequenceMatcher's real_quick_ratio() and quick_ratio(),
                # computed without set_seq2(), whose index of the window is
                # needed only by ratio() and dominated the search.
                length = len(phrase) + len(sample)
                if 2.0 * min(len(phrase), len(sample)) / length < best_score:
                    continue
                window = Counter(sample)
                common = sum(
                    min(number, window[char]) for char, number in characters.items()
                )
                if 2.0 * common / length < best_score:
                    continue
                cost = len(phrase) * len(sample)
                if work_left < cost:
                    work_left = 0
                    break
                work_left -= cost
                matcher.set_seq2(sample)
                score = matcher.ratio()
                if score > best_score or (best is None and score == best_score):
                    best = {"anchor": key, "score": score}
                    best_score = score
        self.work -= budget - work_left
        self.votes -= min(_MAX_FUZZY_VOTES, self.votes) - votes_left
        self._seen[phrase, cited] = best
        return best


def verify_report(evidence: Evidence, report: str, fuzzy: float | None = None) -> dict:
    if fuzzy is not None and not 0 < fuzzy <= 1:
        raise ValueError(
            "The approximate similarity threshold must be greater than 0 and at most 1."
        )
    # Line and column positions are unchanged by folding CR and CRLF to LF,
    # and every downstream scanner then sees one line-ending style.
    report = _LINE_END.sub("\n", report)
    blocks = _Blocks(evidence)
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
                suggested[phrase] = next(blocks.matches(phrase), None)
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
    matches = list(_Blocks(evidence).matches(normalize_text(quote)))
    return {
        "quote": quote,
        "anchors": matches,
        "status": "verified" if matches else "not_found",
    }
