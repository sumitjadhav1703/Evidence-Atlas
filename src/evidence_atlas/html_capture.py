"""Select primary HTML content and retain blocks in original DOM order."""

import re
from collections import Counter
from dataclasses import dataclass, field
from heapq import merge
from urllib.parse import urljoin

from lxml import etree, html
from lxml.html import HtmlElement
from trafilatura import extract

from .anchors import injection_text, normalize_text, text_sha256
from .models import (
    Block,
    BlockType,
    CapturedLink,
    Diagnostic,
    InlineMark,
    InlineType,
    TableSpan,
)

_HEADINGS = {f"h{level}": level for level in range(1, 7)}
_BLOCKS: dict[str, BlockType] = {
    **dict.fromkeys(_HEADINGS, "heading"),
    "p": "paragraph",
    "li": "list_item",
    "dt": "list_item",
    "dd": "list_item",
    "pre": "code",
    "blockquote": "quote",
}
_CONTAINERS = {
    "address",
    "article",
    "body",
    "caption",
    "dd",
    "details",
    "dialog",
    "div",
    "dl",
    "fieldset",
    "figcaption",
    "figure",
    "header",
    "hr",
    "main",
    "ol",
    "section",
    "summary",
    "table",
    "ul",
}
_DISCARD = {
    "head",
    "script",
    "style",
    "template",
    "noscript",
    "svg",
    "canvas",
    "iframe",
    "object",
}
_BOILERPLATE = {"nav", "footer", "aside", "form"}
_BOILERPLATE_ROLE = {"banner", "complementary", "contentinfo", "navigation", "search"}
_BOILERPLATE_LABEL = re.compile(
    r"(?:^|[\s_-])(?:ads?|advertisement|breadcrumb|cookie-banner|cookie-consent|"
    r"footer|navbar|newsletter|sidebar|site-header|social-share)(?:$|[\s_-])",
    re.IGNORECASE,
)
_HIDDEN_LABEL = re.compile(
    r"(?:^|\s)(?:hidden|sr-only|visually-hidden)(?:$|\s)", re.IGNORECASE
)
_HIDDEN_STYLE = re.compile(
    r"(?:display:none|visibility:hidden|opacity:0(?:[;!]|$)|font-size:0(?:[a-z%;!]|$)|"
    r"(?:left|top):-[1-9][0-9]{2,})"
)
_MARKS: dict[str, InlineType] = {
    "a": "link",
    "b": "strong",
    "strong": "strong",
    "em": "emphasis",
    "i": "emphasis",
    "code": "code",
    "kbd": "code",
    "samp": "code",
    "sub": "subscript",
    "sup": "superscript",
    "s": "strike",
    "del": "strike",
}
_TOKENS = re.compile(r"\s+|\S+")
_TABLE_LAYOUT_BUDGET = 100_000
_MAX_DOM_DEPTH = 240


def _is_boilerplate(node: HtmlElement) -> bool:
    return (
        node.tag in _BOILERPLATE
        or node.get("role", "").strip().lower() in _BOILERPLATE_ROLE
        or bool(
            _BOILERPLATE_LABEL.search(f"{node.get('id', '')} {node.get('class', '')}")
        )
    )


def _is_hidden(node: HtmlElement) -> bool:
    return (
        "hidden" in node.attrib
        or node.get("aria-hidden", "").strip().lower() == "true"
        or bool(_HIDDEN_LABEL.search(node.get("class", "")))
        or bool(_HIDDEN_STYLE.search(re.sub(r"\s+", "", node.get("style", "").lower())))
    )


def _target(node: HtmlElement, base_url: str | None) -> str | None:
    href = node.get("href", "").strip()
    if not href:
        return None
    try:
        return urljoin(base_url, href) if base_url else href
    except ValueError:
        return href


def _plain_text(node: HtmlElement) -> str:
    return " ".join(node.text_content().split())


@dataclass(eq=False)
class Mark:
    type: InlineType
    target: str | None


@dataclass
class TextBuffer:
    parts: list[tuple[str, tuple[Mark, ...]]] = field(default_factory=list)

    def add(self, text: str | None, marks: tuple[Mark, ...]) -> None:
        if text:
            self.parts.append((text, marks))

    def take(self, *, preformatted: bool = False) -> tuple[str, list[InlineMark]]:
        output: list[str] = []
        ranges: dict[Mark, tuple[int, int]] = {}
        position = 0
        pending_space = False
        for text, marks in self.parts:
            tokens = (
                (text,)
                if preformatted
                else (item[0] for item in _TOKENS.finditer(text))
            )
            for token in tokens:
                if not preformatted and token.isspace():
                    pending_space = bool(output)
                    continue
                if pending_space:
                    output.append(" ")
                    position += 1
                    pending_space = False
                output.append(token)
                end = position + len(token)
                for mark in marks:
                    start = ranges.get(mark, (position, end))[0]
                    ranges[mark] = (start, end)
                position = end
        self.parts.clear()
        marks = [
            InlineMark(type=mark.type, start=start, end=end, target=mark.target)
            for mark, (start, end) in ranges.items()
        ]
        return "".join(output), marks


@dataclass
class Draft:
    node: HtmlElement
    type: BlockType
    text: str
    marks: list[InlineMark]
    level: int | None
    parent: int | None
    spans: TableSpan | None
    table_id: int | None


class DomBlocks:
    def __init__(self, base_url: str | None) -> None:
        self.base_url = base_url
        self.blocks: list[Draft] = []
        self.excluded = Counter()
        self.table_count = 0
        self.table_layout_remaining = _TABLE_LAYOUT_BUDGET
        self.table_cells_without_layout = 0
        self.hidden = False

    def emit(
        self,
        node: HtmlElement,
        buffer: TextBuffer,
        block_type: BlockType,
        level: int | None,
        parent: int | None,
        spans: TableSpan | None = None,
        table_id: int | None = None,
    ) -> int | None:
        text, marks = buffer.take(preformatted=block_type == "code")
        if not text.strip() and spans is None:
            return None
        position = len(self.blocks)
        self.blocks.append(
            Draft(node, block_type, text, marks, level, parent, spans, table_id)
        )
        return position

    def skip(self, node: HtmlElement, primary: bool) -> bool:
        if not isinstance(node.tag, str) or node.tag in _DISCARD:
            return True
        if _is_hidden(node) and node.text_content().strip():
            self.hidden = True
        if _is_boilerplate(node) or (node.tag == "header" and not primary):
            count = sum(
                child.tag in _BLOCKS or child.tag in {"th", "td"}
                for child in node.iterdescendants()
            )
            self.excluded["excluded_boilerplate"] += max(1, count)
            return True
        return False

    def flow(
        self,
        node: HtmlElement,
        primary: bool,
        main: set[HtmlElement],
        parent: int | None = None,
        inherited: BlockType = "paragraph",
        list_depth: int = 0,
        active: tuple[Mark, ...] = (),
    ) -> None:
        primary = primary or node in main or node.tag == "article"
        if self.skip(node, primary):
            return
        if node.tag == "table":
            self.table(node, parent, primary, main)
            return
        block_type = _BLOCKS.get(node.tag, inherited)
        list_depth += node.tag in {"ul", "ol", "dl"}
        level = _HEADINGS.get(node.tag)
        if block_type == "list_item":
            level = max(1, list_depth)
        buffer = TextBuffer()
        first = None

        def flush() -> None:
            nonlocal first
            index = self.emit(node, buffer, block_type, level, parent)
            if first is None:
                first = index

        def visit(element: HtmlElement, marks: tuple[Mark, ...]) -> None:
            buffer.add(element.text, marks)
            for child in element:
                if not isinstance(child.tag, str) or child.tag in _DISCARD:
                    buffer.add(child.tail, marks)
                    continue
                if (
                    child.tag in _BLOCKS
                    or child.tag in _CONTAINERS
                    or _is_boilerplate(child)
                ):
                    flush()
                    group_parent = (
                        first
                        if block_type == "list_item" and first is not None
                        else parent
                    )
                    child_type = (
                        block_type
                        if block_type in {"list_item", "quote"}
                        else "paragraph"
                    )
                    if child.tag in {"ul", "ol", "dl"}:
                        child_type = "paragraph"
                    self.flow(
                        child,
                        primary,
                        main,
                        group_parent,
                        child_type,
                        list_depth,
                        marks,
                    )
                elif not self.skip(child, primary):
                    if child.tag == "br":
                        buffer.add("\n" if block_type == "code" else " ", marks)
                    else:
                        mark_type = _MARKS.get(child.tag)
                        child_marks = marks
                        if mark_type:
                            child_marks += (
                                Mark(mark_type, _target(child, self.base_url)),
                            )
                        visit(child, child_marks)
                buffer.add(child.tail, marks)

        visit(node, active)
        flush()

    def table(
        self,
        node: HtmlElement,
        parent: int | None,
        primary: bool,
        main: set[HtmlElement],
    ) -> None:
        self.table_count += 1
        table_id = self.table_count
        row_number = 0
        layout_capped = False
        groups: list[list[HtmlElement]] = []
        for child in node:
            if child.tag == "caption":
                self.flow(child, primary, main, parent)
            elif child.tag in {"thead", "tbody", "tfoot"}:
                groups.append(list(child.iterchildren("tr")))
            elif child.tag == "tr":
                if child.getprevious() is None or child.getprevious().tag != "tr":
                    groups.append([])
                groups[-1].append(child)

        for rows in groups:
            occupied: list[tuple[int, int, int]] = []
            for group_row, row in enumerate(rows):
                row_number += 1
                if len(occupied) > self.table_layout_remaining:
                    layout_capped = True
                    occupied.clear()
                # Persistent rowspans can be visited on many rows. Bound these
                # repeated visits across the entire source, including nested tables.
                self.table_layout_remaining -= len(occupied)
                occupied = [entry for entry in occupied if entry[2] >= row_number]
                active = iter(occupied)
                segment = next(active, None)
                carried: list[tuple[int, int, int]] = []
                col = 1
                for cell in row.iterchildren("th", "td"):
                    spans = None
                    if layout_capped:
                        self.table_cells_without_layout += 1
                    else:
                        rowspan = _html_span(cell.get("rowspan"), 65534)
                        if rowspan == 0:
                            rowspan = len(rows) - group_row
                        colspan = max(1, _html_span(cell.get("colspan"), 1000))
                        while segment is not None and segment[0] < col + colspan:
                            col = max(col, segment[1])
                            segment = next(active, None)
                        spans = TableSpan(
                            row=row_number,
                            col=col,
                            rowspan=rowspan,
                            colspan=colspan,
                            header=cell.tag == "th",
                        )
                        if rowspan > 1:
                            carried.append(
                                (col, col + colspan, row_number + rowspan - 1)
                            )
                        col += colspan
                    buffer = TextBuffer()
                    nested_tables: list[HtmlElement] = []
                    self.cell_text(cell, buffer, (), nested_tables, primary)
                    if spans is None:
                        self.emit(cell, buffer, "paragraph", None, parent)
                    else:
                        self.emit(
                            cell, buffer, "table_cell", None, parent, spans, table_id
                        )
                    for nested in nested_tables:
                        self.table(nested, parent, primary, main)
                if carried:
                    occupied = list(merge(occupied, carried)) if occupied else carried

    def cell_text(
        self,
        node: HtmlElement,
        buffer: TextBuffer,
        marks: tuple[Mark, ...],
        nested_tables: list[HtmlElement],
        primary: bool,
    ) -> None:
        buffer.add(node.text, marks)
        for child in node:
            if not self.skip(child, primary):
                if child.tag == "table":
                    nested_tables.append(child)
                    buffer.add(" ", marks)
                elif child.tag == "br":
                    buffer.add(" ", marks)
                else:
                    child_marks = marks
                    if mark_type := _MARKS.get(child.tag):
                        child_marks += (Mark(mark_type, _target(child, self.base_url)),)
                    if child.tag in _BLOCKS or child.tag in _CONTAINERS:
                        buffer.add(" ", marks)
                    self.cell_text(child, buffer, child_marks, nested_tables, primary)
                    if child.tag in _BLOCKS or child.tag in _CONTAINERS:
                        buffer.add(" ", marks)
            buffer.add(child.tail, marks)


def _html_span(value: str | None, maximum: int) -> int:
    match = re.match(r"\s*\+?([0-9]+)", value or "")
    if match is None:
        return 1
    digits = match[1].lstrip("0")
    return min(int(digits or "0"), maximum) if len(digits) <= 5 else maximum


def _in_roots(node: HtmlElement, roots: set[HtmlElement]) -> bool:
    return node in roots or any(parent in roots for parent in node.iterancestors())


def _semantic_roots(body: HtmlElement) -> set[HtmlElement]:
    for xpath in (".//main | .//*[@role='main']", ".//article"):
        candidates = {
            item
            for item in body.xpath(xpath)
            if not any(_is_boilerplate(node) for node in (item, *item.iterancestors()))
        }
        if candidates:
            return candidates
    return set()


def _trafilatura_roots(
    source_html: str, drafts: list[Draft], body: HtmlElement
) -> set[HtmlElement]:
    if not drafts:
        return set()
    selected = extract(
        source_html, fast=True, include_comments=False, deduplicate=False
    )
    if not selected:
        return set()
    selected = normalize_text(selected)
    matches = [
        draft.node
        for draft in drafts
        if len(draft.text) >= 20 and normalize_text(draft.text[:160]) in selected
    ]
    if not matches:
        return set()
    shared = {matches[0], *matches[0].iterancestors()}
    for match in matches[1:]:
        shared.intersection_update((match, *match.iterancestors()))
    first = matches[0]
    for candidate in (first, *first.iterancestors()):
        if candidate in shared and candidate.tag in {
            "body",
            "div",
            "main",
            "section",
            "article",
        }:
            return {candidate}
    return {body}


def _finalize(drafts: list[Draft], keep: list[bool]) -> list[Block]:
    ids: dict[int, str] = {}
    headings: list[tuple[int, str]] = []
    blocks: list[Block] = []
    for index, draft in enumerate(drafts):
        if not keep[index]:
            continue
        block_id = f"B{len(blocks) + 1}"
        ids[index] = block_id
        if draft.type == "heading" and draft.level is not None:
            while headings and headings[-1][0] >= draft.level:
                headings.pop()
        parent = ids.get(draft.parent) if draft.parent is not None else None
        if parent is None and headings:
            parent = headings[-1][1]
        if draft.type == "heading" and draft.level is not None:
            headings.append((draft.level, block_id))
        blocks.append(
            Block(
                id=block_id,
                type=draft.type,
                level=draft.level,
                text=draft.text,
                normalized_text_sha256=text_sha256(draft.text),
                parent=parent,
                spans=draft.spans,
                table_id=draft.table_id,
                inline_marks=draft.marks,
            )
        )
    return blocks


def _cap_dom_depth(root: HtmlElement) -> bool:
    """Bound evidence traversal uniformly across libxml2 builds."""
    pending = [(root, 0)]
    capped = False
    while pending:
        node, depth = pending.pop()
        if depth < _MAX_DOM_DEPTH:
            pending.extend((child, depth + 1) for child in node if len(child))
        else:
            # Text following a deep child belongs to the retained parent.
            node.text = (node.text or "") + "".join(child.tail or "" for child in node)
            del node[:]
            capped = True
    return capped


def _parser_diagnostics(
    parser: html.HTMLParser, *, depth_capped: bool = False
) -> list[Diagnostic]:
    errors = list(parser.error_log)
    # libxml2 before 2.14 (the Windows lxml wheel bundles 2.11) reports HTML5 and
    # custom elements as invalid tags. Those are valid input, not recovered
    # markup, and reporting them made packs differ across operating systems.
    recoveries = [error for error in errors if error.type_name != "HTML_UNKNOWN_TAG"]
    if depth_capped or any(
        error.type_name == "ERR_RESOURCE_LIMIT"
        or "excessive depth" in error.message.lower()
        for error in errors
    ):
        return [
            Diagnostic(
                code="parser_limit", message="HTML exceeded the parser safety limits"
            )
        ]
    if recoveries:
        return [
            Diagnostic(
                code="parse_recovery",
                message="Recovered imperfect HTML",
                count=len(recoveries),
            )
        ]
    return []


def extract_html(
    source_html: str,
    base_url: str | None,
    *,
    high_recall: bool,
) -> tuple[str, list[Block], list[CapturedLink], list[Diagnostic], int, bool]:
    if not source_html.strip():
        return "", [], [], [], 0, False
    parser = html.HTMLParser(encoding="utf-8", no_network=True, recover=True)
    try:
        root = html.document_fromstring(
            source_html.encode("utf-8"),
            ensure_head_body=True,
            parser=parser,
        )
    except etree.ParserError:
        return "", [], [], _parser_diagnostics(parser), 0, False
    depth_capped = _cap_dom_depth(root)
    body = root.find("body")
    head = root.find("head")
    if head is not None:
        # libxml2 can place fragment content after a title/meta tag into the implicit head.
        metadata = {"base", "link", "meta", "title", *_DISCARD}
        for index, child in enumerate(
            child
            for child in list(head)
            if isinstance(child.tag, str) and child.tag not in metadata
        ):
            body.insert(index, child)
    title = root.find("head/title")
    document_title = _plain_text(title) if title is not None else ""
    main = _semantic_roots(body)
    dom = DomBlocks(base_url)
    dom.flow(body, False, main)
    if not main and not depth_capped:
        main = _trafilatura_roots(source_html, dom.blocks, body)
    keep = [not main or _in_roots(draft.node, main) for draft in dom.blocks]
    diagnostics = _parser_diagnostics(parser, depth_capped=depth_capped)
    if dom.table_cells_without_layout:
        diagnostics.append(
            Diagnostic(
                code="table_layout_capped",
                message="Table layout limit reached; remaining cell text retained without coordinates",
                count=dom.table_cells_without_layout,
            )
        )
    if dom.blocks and (not main or not any(keep)):
        diagnostics.append(
            Diagnostic(
                code="primary_selection_fallback",
                message="Used the available DOM blocks",
            )
        )
        main.clear()
        keep = [True] * len(dom.blocks)
    if high_recall:
        diagnostics.append(
            Diagnostic(code="high_recall", message="Included nonprimary DOM blocks")
        )
    else:
        dom.excluded["excluded_nonprimary"] += keep.count(False)
    diagnostics += [
        Diagnostic(code=code, message=message, count=dom.excluded[code])
        for code, message in (
            ("excluded_boilerplate", "Excluded boilerplate blocks"),
            ("excluded_nonprimary", "Excluded nonprimary blocks"),
        )
        if dom.excluded[code]
    ]
    links = []
    for link in body.iter("a"):
        target = _target(link, base_url)
        if target is not None:
            ancestors = tuple(link.iterancestors())
            if any(node.tag in _DISCARD for node in ancestors):
                continue
            in_main = (
                bool(main)
                and _in_roots(link, main)
                and not any(_is_boilerplate(node) for node in ancestors)
            )
            links.append(
                CapturedLink(
                    target=target, text=_plain_text(link), in_main_content=in_main
                )
            )
    injection = (
        dom.hidden
        or injection_text(document_title)
        or any(injection_text(draft.text) for draft in dom.blocks)
    )
    if dom.hidden:
        diagnostics.append(
            Diagnostic(code="hidden_text", message="HTML contains hidden text")
        )
    if not document_title:
        document_title = next(
            (
                draft.text
                for draft, selected in zip(dom.blocks, keep, strict=True)
                if draft.type == "heading" and selected
            ),
            "",
        )
    return (
        document_title,
        _finalize(dom.blocks, [True] * len(keep) if high_recall else keep),
        links,
        diagnostics,
        sum(dom.excluded.values()),
        injection,
    )
