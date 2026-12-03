"""Verify plain report citations against canonical evidence blocks."""

import html
import re
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from heapq import nsmallest
from itertools import accumulate, chain, product
from string import punctuation

from markdown_it import MarkdownIt, rules_inline
from markdown_it.common.html_re import HTML_TAG_RE
from markdown_it.helpers import parseLinkLabel
from markdown_it.rules_inline import StateInline

from .anchors import CITATION, anchor, normalize_text
from .models import Evidence

_STATUSES = ("verified", "not_found", "anchor_missing", "quote_mismatch")
_ESCAPE = rf"\\([{re.escape(punctuation)}“”„])"
_ESCAPED_PUNCTUATION = re.compile(_ESCAPE)
_LINE_END = re.compile(r"\r\n?|\n")
_QUOTE_OPENERS = '["“„«»‹›「『❝]'
# Where each opener other than “ closes: the next live mark of this set.
_CLOSERS = {
    '"': '"',
    "„": "“”",
    "«": "»",
    "»": "«»",
    "‹": "›",
    "›": "‹›",
    "「": "」",
    "『": "』",
    "❝": "❞",
}
# Openers that are read as text when unclosed: an inch or ditto mark, or a
# reversed guillemet used as an arrow. Any other unclosed opener fails closed.
_LONE = frozenset('"»›')
_PROSE_BREAK = re.compile(r"(?m)^[^\S\n]*\n|\x01+")
_ITEM = re.compile(
    rf"{_ESCAPE}|(?P<quote>{_QUOTE_OPENERS})|(?P<citation>{CITATION.pattern})"
)
# GitHub's tag filter renders these tags as text, so they are not masked.
_FILTERED_TAG = re.compile(
    r"</?(?:title|textarea|style|xmp|iframe|noembed|noframes|script|plaintext)"
    r"(?=[\s/>])",
    re.IGNORECASE,
)
_LITERALS = "evidence_atlas.check.literals"
# Quotation marks that close a phrase, each with the marks that may open it.
_OPENERS = {
    '"': '"',
    "”": "“”„",
    "“": "“”„",
    "»": "«»",
    "«": "«»",
    "›": "‹›",
    "‹": "‹›",
    "」": "「",
    "』": "『",
    "❞": "❝",
}
_OTHER_MARKS = "“”„«»‹›「」『』❝❞"
_MARK_CHARACTERS = frozenset(_OPENERS)
_MARKS = re.compile(
    rf"{_ESCAPE}|(?P<wide>\uff02)"
    r"|(?P<entity>&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});)"
)
_GAP = frozenset(".,;:()\u2014\u2013-")  # _LINK_GAP without whitespace
# Also skipped when looking back from an anchor for a closing mark: masked
# literals (code, tags, comments, link destinations) and emphasis markers.
_INVISIBLE_GAP = frozenset("\0*_~")
# Scripts written without spaces between words, where letters on both sides
# of a quote do not make it a partial word (audit B4 review): Thai, Lao,
# Tibetan, Myanmar, Khmer, Han (with 々 〆 〇), Hiragana, Katakana (with
# halfwidth forms) and the Myanmar and CJK extensions. Hangul is spaced.
# Built from code points: CodeQL reads astral escapes such as \U00020000 in a
# literal class as U+FFFD and reports the ranges as overlapping (alerts #1, #2).
_UNSPACED_RANGES = (
    (0x0E00, 0x0EFF),
    (0x0F00, 0x0FFF),
    (0x1000, 0x109F),
    (0x1780, 0x17FF),
    (0x19E0, 0x19FF),
    (0x2E80, 0x2FDF),
    (0x3005, 0x3007),
    (0x3021, 0x3029),
    (0x3031, 0x3035),
    (0x3038, 0x303C),
    (0x3040, 0x30FF),
    (0x31F0, 0x31FF),
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xA9E0, 0xA9FF),
    (0xAA60, 0xAA7F),
    (0xF900, 0xFAFF),
    (0xFF66, 0xFF9F),
    (0x16FE0, 0x16FFF),
    (0x1B000, 0x1B16F),
    (0x20000, 0x3134F),
)
_UNSPACED = re.compile(
    "["
    + "".join(f"{re.escape(chr(a))}-{re.escape(chr(b))}" for a, b in _UNSPACED_RANGES)
    + "]"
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
    * a low quote „ closes at the next “ or ” (German and Polish styles);
    * guillemets « and ‹ close at the next » and ›, and reversed » and ›
      at the next guillemet of their kind (Danish, German, Swedish styles);
    * corner brackets 「 and 『 and ornaments ❝ close at 」, 』 and ❞.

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
        self.live = live
        self.size = size
        # _next(marks)[i]: first live mark of ``marks`` at or after i, built
        # on first use. curly[i]: the ” that closes a “ whose content starts
        # at i.
        self.tables: dict[str, list[int]] = {}
        self.curly = [-1] * (size + 1)
        for index in range(size - 1, -1, -1):
            char = text[start + index] if live[index] else ""
            if char == "”":
                self.curly[index] = index
            elif char == "“":
                inner = self.curly[index + 1]
                self.curly[index] = -1 if inner < 0 else self.curly[inner + 1]
            else:
                self.curly[index] = self.curly[index + 1]

    def _next(self, marks: str) -> list[int]:
        table = self.tables.get(marks)
        if table is None:
            table = self.tables[marks] = [-1] * (self.size + 1)
            text, start, live = self.text, self.start, self.live
            for index in range(self.size - 1, -1, -1):
                found = live[index] and text[start + index] in marks
                table[index] = index if found else table[index + 1]
        return table

    def end(self, position: int) -> int | None:
        """Return the end of the quote opened at ``position``, or None."""
        opener = self.text[position]
        table = self.curly if opener == "“" else self._next(_CLOSERS[opener])
        close = table[position - self.start + 1]
        return None if close < 0 else self.start + close + 1


@dataclass(frozen=True)
class _Reference:
    offset: int
    anchor: str | None = None
    quote: str | None = None


def _html_end(text: str, start: int, end: int) -> int:
    """Return where a browser ends the HTML construct CommonMark matched.

    HTML parsers end a processing instruction, CDATA section or declaration
    at its first ``>``, and a comment at its first ``-->`` or ``--!>``, so
    text after that is visible even when CommonMark's terminator comes later.
    """
    if text.startswith("<!--", start):
        if text.startswith(("<!-->", "<!--->"), start):
            return text.index(">", start) + 1
        stops = [
            found + len(mark)
            for mark in ("-->", "--!>")
            if (found := text.find(mark, start + 4, end)) >= 0
        ]
        return min(stops, default=end)
    if text.startswith(("<?", "<!"), start):
        found = text.find(">", start, end)
        return end if found < 0 else found + 1
    return end


def _record(name: str, rule):
    """Wrap an inline rule so it reports the literal span it consumed.

    Positions are offsets into the inline source of the block being parsed.
    Image alt text is parsed in a nested state with its own source and is
    ignored, so only spans in the block's own source are recorded.
    """

    def recorded(state: StateInline, silent: bool) -> bool:
        start, count = state.pos, len(state.tokens)
        if not rule(state, silent):
            return False
        literals = state.env.get(_LITERALS)
        if silent or literals is None or state.src is not literals[0]:
            return True
        if name == "backticks":
            # An unmatched backtick run is plain text, not a code span.
            if len(state.tokens) > count and state.tokens[-1].type == "code_inline":
                literals[1].append((start, state.pos))
        elif name == "html_inline":
            if not _FILTERED_TAG.match(state.src, start):
                literals[1].append((start, _html_end(state.src, start, state.pos)))
        elif name == "autolink":
            literals[1].append((start, state.pos))
        else:
            # Link text stays visible; the destination, title or reference
            # label after it does not.
            label = parseLinkLabel(state, start + (name == "image"), name == "link")
            if label >= 0:
                literals[1].append((label, state.pos))
        return True

    return recorded


_MARKDOWN = MarkdownIt("commonmark").enable("table").disable("inline")
for _name, _rule in (
    ("backticks", rules_inline.backtick),
    ("link", rules_inline.link),
    ("image", rules_inline.image),
    ("autolink", rules_inline.autolink),
    ("html_inline", rules_inline.html_inline),
):
    _MARKDOWN.inline.ruler.at(_name, _record(_name, _rule))


def _locate(raw: str, line: str) -> tuple[int, int] | None:
    """Return where a content line starts in its report line, and its padding.

    Block parsing removes container markers and indentation, trims the
    paragraph and may pad a line whose tab it split with spaces.
    """
    for text in (raw, raw.rstrip()):
        if text.endswith(line):
            return len(text) - len(line), 0
    tail = line.lstrip(" ")
    for text in (raw, raw.rstrip()):
        if tail and text.endswith(tail):
            return len(text) - len(tail), len(line) - len(tail)
    found = raw.find(line)  # an ATX heading without its closing sequence
    return None if found < 0 else (found, 0)


def _content_map(text: str, offsets: list[int], token, cell_from: int | None):
    """Map an inline token's content offsets to report offsets.

    Returns sorted (content offset, report offset) breakpoints, between which
    both advance together, and the container prefixes (block quote markers,
    list indentation) of continuation lines, or None when the content cannot
    be placed.
    """
    content = token.content
    first = token.map[0]
    if first + 1 >= len(offsets):
        return None
    if cell_from is not None:
        # A GFM table cell; markdown-it removed the backslash of each \\|.
        found = text.find(content.replace("|", "\\|"), cell_from, offsets[first + 1])
        if found < 0:
            return None
        points = [(0, found)]
        for index, char in enumerate(content):
            if char == "|":
                found += 1
                points.append((index, found + index))
        return points, []
    points = []
    prefixes = []
    index = 0
    row = first - 1
    for number, line in enumerate(content.split("\n")):
        row += 1
        located = None
        while row + 1 < len(offsets):
            start = offsets[row]
            raw = text[start : offsets[row + 1]].rstrip("\n")
            located = _locate(raw, line)
            # Trimming drops leading lines of Unicode whitespace, such as a
            # no-break space, that CommonMark does not count as blank.
            if located or number or raw.replace(">", "").strip():
                break
            row += 1
        if located is None:
            return None
        at, pad = located
        if number and at:
            prefixes.append((start, start + at))
        if pad:
            points.append((index, start + at))
        points.append((index + pad, start + at))
        index += len(line) + 1
    return points, prefixes


def _place(points: list[tuple[int, int]], keys: list[int], offset: int) -> int:
    index = bisect_right(keys, offset) - 1
    return points[index][1] + offset - points[index][0]


def _html_tags(text: str, start: int, end: int):
    """Yield the tags and comments in raw HTML, as CommonMark recognizes them.

    A construct is tried only when its terminator occurs later in the block,
    as markdown-it's html_inline does, so runs of unclosed openers stay linear.
    """
    last: dict[str, int] = {}
    position = start
    while (position := text.find("<", position, end)) >= 0:
        if text.startswith("<!--", position):
            terminator = "-->"
        elif text.startswith("<![CDATA[", position):
            terminator = "]]>"
        elif text.startswith("<?", position):
            terminator = "?>"
        else:
            terminator = ">"
        if terminator not in last:
            last[terminator] = text.rfind(terminator, start, end)
        match = (
            HTML_TAG_RE.match(text, position, end)
            if last[terminator] > position
            else None
        )
        if match is None or _FILTERED_TAG.match(text, position):
            position += 1
            continue
        # Text after a construct's browser end is visible and scanned again.
        position = _html_end(text, position, match.end())
        yield match.start(), position


def _literal_ranges(report: str):
    """Yield (start, end, marker) for literal Markdown, from a CommonMark parse.

    Block literals (fenced and indented code) get ``\\x01``, which also ends a
    prose section. Inline literals get ``\\0``: code spans, raw HTML (tags and
    comments), autolinks and link destinations and titles, each exactly as
    markdown-it parses it with GFM tables, so a backtick or ``<!--`` that a
    reader sees as text masks nothing. Raw HTML blocks keep their text
    visible; only their tags and comments are masked. Tags that GitHub's tag
    filter shows as text are never masked. Container prefixes of a
    paragraph's continuation lines get spaces (audit B6).
    """
    # markdown-it replaces NUL with U+FFFD; doing it first keeps offsets.
    text = report.replace("\0", "�")
    offsets = [0, *(match.end() for match in _LINE_END.finditer(text)), len(text)]
    env: dict = {}
    row = 0  # where the next table cell of the current row may start
    in_cell = False
    for token in _MARKDOWN.parse(text, env):
        if token.type == "tr_open" and token.map:
            row = offsets[token.map[0]]
        in_cell = token.type in {"th_open", "td_open"} or (
            in_cell and token.type not in {"th_close", "td_close"}
        )
        if token.map is None:
            continue
        cell_from = row if in_cell else None
        first, last = token.map
        if token.type in {"fence", "code_block"}:
            yield offsets[first], offsets[last], "\x01"
        elif token.type == "html_block":
            for start, end in _html_tags(text, offsets[first], offsets[last]):
                yield start, end, "\0"
        elif token.type == "inline" and token.content:
            placed = _content_map(text, offsets, token, cell_from)
            if placed is None:
                # Unplaceable content is checked unmasked, which fails closed.
                continue
            points, prefixes = placed
            for start, end in prefixes:
                yield start, end, " "
            if in_cell:
                row = points[-1][1] + len(token.content) - points[-1][0]
            spans: list[tuple[int, int]] = []
            state = StateInline(token.content, _MARKDOWN, env, [])
            env[_LITERALS] = (state.src, spans)
            try:
                _MARKDOWN.inline.tokenize(state)
            finally:
                del env[_LITERALS]
            keys = [point[0] for point in points]
            for start, end in spans:
                if end > start:
                    yield (
                        _place(points, keys, start),
                        _place(points, keys, end - 1) + 1,
                        "\0",
                    )


def _quote_marks(report: str):
    """Yield (start, end, mark) for quotation marks a reader sees as such.

    Character references such as ``&quot;`` and ``&ldquo;`` render as
    quotation marks, and a fullwidth ＂ reads as a straight one. Backslash
    escapes are consumed first, so ``\\&quot;`` stays literal text.
    """
    if "&" not in report and "\uff02" not in report:
        return
    for match in _MARKS.finditer(report):
        if match.lastgroup == "wide":
            yield match.start(), match.end(), '"'
        elif match.lastgroup == "entity":
            mark = html.unescape(match[0]).replace("\uff02", '"')
            if mark in _MARK_CHARACTERS:
                yield match.start(), match.end(), mark


def _prose(report: str) -> tuple[str, dict[int, int], list[tuple[int, int]]]:
    """Return the report as the quote scanner reads it, where marks start,
    and the container prefixes that quote text leaves out.

    Literals become slot-for-slot placeholders, which keep columns intact and
    prevent artificial adjacency; block literals also end the prose section.
    A character reference becomes its quotation mark in its last slot, after
    ``\\0`` placeholders, and the returned map gives that slot's raw start.
    """
    edits = [
        (start, end, marker * (end - start))
        for start, end, marker in _literal_ranges(report)
    ]
    prefixes = sorted((start, end) for start, end, marker in edits if marker[0] == " ")
    edits.extend(
        (start, end, "\0" * (end - start - 1) + mark)
        for start, end, mark in _quote_marks(report)
    )
    parts = []
    starts = {}
    offset = 0
    for start, end, replacement in sorted(edits):
        if start < offset:
            continue
        parts.extend((report[offset:start], replacement))
        if replacement[-1] in _MARK_CHARACTERS:
            starts[end - 1] = start
        offset = end
    parts.append(report[offset:])
    return "".join(parts), starts, prefixes


def _excerpt(report: str, start: int, end: int, prefixes) -> str:
    """Return quoted text without container prefixes or Markdown escapes."""
    parts = []
    index = bisect_right(prefixes, (start, start))
    while index < len(prefixes) and prefixes[index][0] < end:
        parts.append(report[start : prefixes[index][0]])
        start = max(start, prefixes[index][1])
        index += 1
    parts.append(report[start:end])
    return _ESCAPED_PUNCTUATION.sub(r"\1", "".join(parts))


def _closing_mark(prose: str, start: int, bound: int) -> int | None:
    """Return the quotation mark that ends just before an anchor, if any."""
    end = start
    while end > bound and (
        prose[end - 1].isspace()
        or prose[end - 1] in _GAP
        or prose[end - 1] in _INVISIBLE_GAP
        or unicodedata.category(prose[end - 1]) == "Cf"
    ):
        end -= 1
    if end > bound and prose[end - 1] in _OPENERS:
        return end - 1
    return None


def _references(report: str):
    prose, starts, prefixes = _prose(report)
    breaks = ((match.start(), match.end()) for match in _PROSE_BREAK.finditer(prose))
    section_start = 0
    for section_end, next_section in chain(breaks, ((len(report), len(report)),)):
        pending = None
        linked = False
        previous_end = section_start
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
                if close is None and prose[start] in _LONE:
                    # A lone straight quote is usually an inch or ditto mark.
                    continue
                if close is None:
                    # Any other unclosed opener fails closed: its text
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
                end = starts.get(position - 1, position - 1) if closed else position
                quote = _excerpt(report, start + 1, end, prefixes)
                pending = _Reference(starts.get(start, start), quote=quote)
                linked = False
            elif pending:
                yield _Reference(pending.offset, item["citation"][1:-1], pending.quote)
                linked = True
            else:
                yield _unparsed(
                    prose, report, starts, prefixes, start, previous_end, item
                )
            previous_end = position
        if pending and not linked:
            yield pending
        section_start = next_section


def _unparsed(prose, report, starts, prefixes, start, bound, item) -> "_Reference":
    """Check an anchor that no parsed quote reaches (audit B3).

    A quotation mark the scanner does not open with (an escaped mark, ”…”,
    a lone reversed guillemet) may still end a phrase just before the anchor,
    across link-gap punctuation, emphasis markers, masked literals and
    invisible format characters. The phrase back to the nearest mark of the
    same family is checked as a quote. With no such mark the anchor fails
    closed with an empty quote, except after a straight mark with no other
    quotation mark before it, which is read as an inch or ditto mark.
    """
    anchor_id = item["citation"][1:-1]
    close = _closing_mark(prose, start, bound)
    if close is None:
        return _Reference(start, anchor_id)
    opener = max(prose.rfind(mark, bound, close) for mark in _OPENERS[prose[close]])
    end = starts.get(close, close)
    if end == close:
        backslashes = close
        while backslashes > bound and prose[backslashes - 1] == "\\":
            backslashes -= 1
        end -= (close - backslashes) % 2
    if opener < 0:
        if prose[close] == '"' and not any(
            prose.find(mark, bound, close) >= 0 for mark in _OTHER_MARKS
        ):
            return _Reference(start, anchor_id)
        return _Reference(end, anchor_id, "")
    quote = _excerpt(report, opener + 1, end, prefixes)
    return _Reference(starts.get(opener, opener), anchor_id, quote)


def _word(char: str) -> bool:
    # A combining mark continues the word of the letter it follows.
    return char.isalnum() or char == "_" or unicodedata.category(char)[0] == "M"


def _joined(edge: str, neighbor: str) -> bool:
    """Whether a quote edge and its neighbor are letters of one spaced word."""
    return (
        _word(edge)
        and _word(neighbor)
        and not _UNSPACED.match(edge)
        and not _UNSPACED.match(neighbor)
    )


def _find(text: str, phrase: str, start: int = 0) -> int:
    """Return the first match of ``phrase`` at word boundaries, or -1 (B4).

    The character before (after) the match must not continue the word that
    the phrase's first (last) character belongs to: both are word characters
    and neither is in a script written without spaces between words. Every
    occurrence is tried, so a later bounded match still counts.
    """
    head, tail = phrase[0], phrase[-1]
    while (found := text.find(phrase, start)) >= 0:
        end = found + len(phrase)
        if not (found and _joined(head, text[found - 1])) and not (
            end < len(text) and _joined(tail, text[end])
        ):
            return found
        start = found + 1
    return -1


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
                if _find(text, phrase) >= 0:
                    yield key
            return
        joined = self._join()
        position = 0
        while (found := _find(joined, phrase, position)) >= 0:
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
            not phrase or _find(blocks[reference.anchor], phrase) < 0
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
