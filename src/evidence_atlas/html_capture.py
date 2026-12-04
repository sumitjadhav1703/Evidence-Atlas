"""Select primary HTML content and retain blocks in original DOM order."""

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import partial
from heapq import merge
from urllib.parse import urljoin, urlsplit

from lxml import etree, html
from lxml.html import HtmlElement
from trafilatura import extract

from .anchors import _SCRIPTS, injection_text, normalize_text, text_sha256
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
# Elements whose content a browser never renders. Unlike _DISCARD they are
# hidden text: excluded, but reported, so text planted in them is flagged.
# ``title`` only reaches the walk when it sits in <body> (the head is skipped,
# and <svg> titles are discarded with their svg).
_NEVER_RENDERED = {
    "noframes",
    "noembed",
    "datalist",
    "video",
    "audio",
    "rp",
    "title",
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
# Every CSS pattern below must stay linear on hostile input: an unterminated
# comment consumes the rest of the text (as in CSS) instead of rescanning, and
# function arguments exclude "(" so a run of "scale(" cannot backtrack.
_CSS_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.DOTALL)
_CSS_NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)")
_RGBA = re.compile(r"(?:rgba?|hsla?|hwb)\(([^()]*)\)", re.IGNORECASE)
# #rgba or #rrggbbaa with a zero alpha digit pair.
_HEX_CLEAR = re.compile(r"#(?:[0-9a-f]{3}0|[0-9a-f]{6}00)", re.IGNORECASE)
_SCALE = re.compile(r"scale(?:[xy]|3d)?\(([^()]*)\)", re.IGNORECASE)
_TRANSLATE = re.compile(r"translate(?:[xy]|3d)?\(([^()]*)\)", re.IGNORECASE)
_INSET = re.compile(r"inset\(([^()]*)\)", re.IGNORECASE)
_BRACE = re.compile(r"[{}]")
# Upper bound on <style> text inspected for hiding rules, across the document.
_STYLE_SCAN_LIMIT = 256 * 1024
_SIMPLE_SELECTOR = re.compile(r"([.#])([\w-]+)")
# C0 controls, space, and U+FFFD (libxml2's stand-in for a raw NUL); str.strip
# keeps the trim linear on long whitespace runs.
_URL_TRIM = "".join(map(chr, range(0x21))) + "\ufffd"
_UNSAFE_SCHEME = re.compile(r"^(?:javascript|data|vbscript):", re.IGNORECASE)
# A large negative offset (text-indent / off-screen positioning) hides content.
# -100px (a common layout nudge) must not trip this threshold.
_OFFSCREEN = -1000.0
# Box offsets (left/top/right/bottom) of -100 or more move text away whether
# or not ``position`` is declared; main flagged these too. Smaller nudges such
# as ``left:-20px`` stay visible.
_OFFSET_HIDDEN = -100.0


def _leading_number(value: str | None) -> float | None:
    if not value:
        return None
    match = _CSS_NUMBER.match(value.strip())
    return float(match[0]) if match else None


def _is_zero_length(value: str | None) -> bool:
    number = _leading_number(value)
    return number is not None and number == 0


def _is_large_negative(value: str | None, limit: float = _OFFSCREEN) -> bool:
    number = _leading_number(value)
    return number is not None and number <= limit


def _at_most_zero(value: str | None) -> bool:
    # CSS clamps a negative alpha or opacity to 0.
    number = _leading_number(value)
    return number is not None and number <= 0


def _is_transparent(value: str | None) -> bool:
    if not value:
        return False
    if value.strip() == "transparent" or _HEX_CLEAR.fullmatch(value.strip()):
        return True
    match = _RGBA.search(value)
    if not match:
        return False
    # Legacy ``rgba(r, g, b, a)`` or modern ``rgb(r g b / a)``.
    channels, slash, alpha = match[1].partition("/")
    if not slash:
        parts = channels.split(",")
        if len(parts) != 4:
            return False
        alpha = parts[3]
    return _at_most_zero(alpha)


def _is_zero_scale(value: str | None) -> bool:
    if not value:
        return False
    for call in _SCALE.finditer(value):
        # Only the x and y factors can collapse text; scale3d's z cannot.
        if any(float(item) == 0 for item in _CSS_NUMBER.findall(call[1])[:2]):
            return True
    return False


def _is_offscreen_translate(value: str | None) -> bool:
    """Whether a ``translate*()`` moves the box at or beyond ``_OFFSCREEN``."""
    if not value:
        return False
    for call in _TRANSLATE.finditer(value):
        # Only the x and y shifts move text off-screen; translate3d's z does not.
        if any(_is_large_negative(item) for item in _CSS_NUMBER.findall(call[1])[:2]):
            return True
    return False


def _is_zero_clip(value: str | None) -> bool:
    """Whether ``clip: rect(top, right, bottom, left)`` leaves no area."""
    if not value:
        return False
    match = re.match(r"\s*rect\(([^()]*)\)", value, re.IGNORECASE)
    if not match:
        return False
    edges = match[1].replace(",", " ").split()
    if len(edges) != 4:
        return False
    # ``auto`` is the box edge: 0 for top/left, unbounded for right/bottom.
    top, right, bottom, left = (_leading_number(edge) for edge in edges)
    return (bottom is not None and bottom <= (top or 0)) or (
        right is not None and right <= (left or 0)
    )


def _is_full_inset(value: str | None) -> bool:
    """Whether ``clip-path: inset()`` percentages meet across the box."""
    match = _INSET.search(value or "")
    if not match:
        return False
    # Lengths cannot be compared without the box size, so only % counts. Any
    # other token makes the value invalid, so it hides nothing.
    sizes = []
    for item in match[1].split(" round ")[0].split():
        if percent := _CSS_PERCENT.fullmatch(item):
            sizes.append(float(percent[1]))
        elif _CSS_LENGTH.fullmatch(item):
            sizes.append(0.0)
        else:
            return False
    if not 1 <= len(sizes) <= 4:
        return False
    top, right = sizes[0], sizes[1 % len(sizes)]
    bottom = sizes[2] if len(sizes) > 2 else top
    left = sizes[3] if len(sizes) > 3 else right
    return top + bottom >= 100 or left + right >= 100


_CSS_WIDE = {"inherit", "initial", "unset", "revert", "revert-layer"}
_DISPLAY_WORDS = {
    "none",
    "block",
    "inline",
    "inline-block",
    "flex",
    "inline-flex",
    "grid",
    "inline-grid",
    "flow",
    "flow-root",
    "list-item",
    "contents",
    "run-in",
    "table",
    "inline-table",
    "table-row-group",
    "table-header-group",
    "table-footer-group",
    "table-row",
    "table-cell",
    "table-column-group",
    "table-column",
    "table-caption",
    "ruby",
    "ruby-base",
    "ruby-text",
    "ruby-base-container",
    "ruby-text-container",
    "math",
    "-webkit-box",
    "-webkit-inline-box",
    "-ms-flexbox",
    "-ms-grid",
}
_FONT_SIZE_WORDS = {
    "xx-small",
    "x-small",
    "small",
    "medium",
    "large",
    "x-large",
    "xx-large",
    "xxx-large",
    "smaller",
    "larger",
    "math",
}
_CSS_UNITS = (
    "px|em|rem|ex|rex|ch|rch|cap|rcap|ic|ric|lh|rlh|vw|vh|vi|vb|vmin|vmax|"
    "svw|svh|svi|svb|svmin|svmax|lvw|lvh|lvi|lvb|lvmin|lvmax|dvw|dvh|dvi|dvb|"
    "dvmin|dvmax|cqw|cqh|cqi|cqb|cqmin|cqmax|cm|mm|q|in|pt|pc"
)
_CSS_NUMBER_ONLY = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)"
_CSS_LENGTH = re.compile(rf"{_CSS_NUMBER_ONLY}(?:{_CSS_UNITS}|%)?")
_CSS_ALPHA = re.compile(rf"{_CSS_NUMBER_ONLY}%?")
_CSS_PERCENT = re.compile(rf"({_CSS_NUMBER_ONLY})%")
_OFFSET_PROPERTIES = frozenset(
    ["left", "right", "top", "bottom", "text-indent"]
    + [f"margin-{side}" for side in ("left", "right", "top", "bottom")]
)


def _valid_value(name: str, value: str) -> bool:
    """Whether a browser would surely accept ``value`` for a property we inspect.

    A browser drops an invalid declaration, so an earlier hiding value keeps
    applying; an invalid later value must not un-hide text here either. Values
    that cannot be proven valid without evaluating them (``calc()``, ``var()``
    and other functions) are treated as invalid, which keeps any earlier
    hiding value: fail closed.
    """
    if not value:
        return False
    if value in _CSS_WIDE:
        return True
    strict = name in _OFFSET_PROPERTIES or name in {
        "display",
        "visibility",
        "content-visibility",
        "opacity",
        "font-size",
    }
    if strict and "(" in value:
        return False
    if name == "display":
        words = value.split()
        return (
            0 < len(words) <= 3
            and len(set(words)) == len(words)
            and all(word in _DISPLAY_WORDS for word in words)
        )
    if name == "visibility":
        return value in {"visible", "hidden", "collapse"}
    if name == "content-visibility":
        return value in {"visible", "auto", "hidden"}
    if name == "opacity":
        return _CSS_ALPHA.fullmatch(value) is not None
    if name == "font-size":
        # A negative size is invalid, so it cannot replace an earlier size.
        return value in _FONT_SIZE_WORDS or (
            _CSS_LENGTH.fullmatch(value) is not None and not value.startswith("-")
        )
    if name in _OFFSET_PROPERTIES:
        return value == "auto" or _CSS_LENGTH.fullmatch(value) is not None
    return True


def _declarations(style: str) -> dict[str, str]:
    """Resolve one declaration block into its winning ``property: value`` pairs.

    A trailing ``!important`` is dropped from the value so it cannot mask a
    hiding value. As in the CSS cascade, an important declaration beats any
    normal one for the same property regardless of order; otherwise the later
    declaration wins.
    """
    pairs: dict[str, str] = {}
    important: set[str] = set()
    for declaration in _CSS_COMMENT.sub("", style).split(";"):
        name, separator, value = declaration.partition(":")
        if separator:
            name = name.strip().lower()
            value = value.strip().lower()
            is_important = False
            if value.endswith("important"):
                head = value[: -len("important")].rstrip()
                if head.endswith("!"):
                    value, is_important = head[:-1].rstrip(), True
            if name in important and not is_important:
                continue
            if not _valid_value(name, value):
                continue
            pairs[name] = value
            if is_important:
                important.add(name)
    return pairs


# Font sizes that scale the parent's size, so a zero parent size stays zero.
_RELATIVE_FONT = re.compile(rf"{_CSS_NUMBER_ONLY}(?:em|ex|ch|cap|ic|lh|%)?")
_RELATIVE_FONT_WORDS = {"smaller", "larger", "math"}
Inherited = tuple[bool | None, bool | None]


def _inherited_hiding(declarations: dict[str, str]) -> Inherited:
    """``(zero font size, invisible)`` set by the two inherited hiding properties.

    ``True`` hides the element and its descendants, ``False`` resets the
    property so a descendant of a hidden element shows again, and ``None``
    keeps the parent's value.
    """
    size = declarations.get("font-size")
    if size is None or size in _CSS_WIDE - {"initial"}:
        zero = None
    elif _is_zero_length(size):
        zero = True
    elif size in _RELATIVE_FONT_WORDS or _RELATIVE_FONT.fullmatch(size):
        zero = None
    else:
        zero = False
    visibility = declarations.get("visibility")
    if visibility in {"hidden", "collapse"}:
        invisible = True
    elif visibility in {"visible", "initial"}:
        invisible = False
    else:
        invisible = None
    return zero, invisible


def _merge_inherited(first: Inherited, second: Inherited) -> Inherited:
    """Combine two sources for one element, failing closed: hiding wins."""

    def pick(one: bool | None, other: bool | None) -> bool | None:
        if one is None or other is None:
            return other if one is None else one
        return one or other

    return pick(first[0], second[0]), pick(first[1], second[1])


# Vendor-prefixed aliases browsers still honour.
_TRANSFORM_NAMES = ("transform", "-webkit-transform", "-ms-transform")
_CLIP_PATH_NAMES = ("clip-path", "-webkit-clip-path")


def _style_pruned(declarations: dict[str, str]) -> bool:
    """Whether these declarations hide the element and every descendant.

    Inherited ``visibility`` and ``font-size`` are left to
    ``_inherited_hiding``, since a descendant can reset them.
    """
    if declarations.get("display") == "none":
        return True
    if declarations.get("content-visibility") == "hidden":
        return True
    if "opacity" in declarations and _at_most_zero(declarations["opacity"]):
        return True
    if _is_transparent(declarations.get("color")):
        return True
    if "text-indent" in declarations and _is_large_negative(
        declarations["text-indent"]
    ):
        return True
    if any(_is_full_inset(declarations.get(name)) for name in _CLIP_PATH_NAMES):
        return True
    if _is_zero_clip(declarations.get("clip")):
        return True
    transforms = [
        declarations[name] for name in _TRANSFORM_NAMES if name in declarations
    ]
    if any(
        _is_zero_scale(value) or _is_offscreen_translate(value) for value in transforms
    ):
        return True
    if "scale" in declarations and _is_zero_scale(f"scale({declarations['scale']})"):
        return True
    if "translate" in declarations and _is_offscreen_translate(
        f"translate({declarations['translate']})"
    ):
        return True
    if any(
        _is_large_negative(declarations.get(side), _OFFSET_HIDDEN)
        for side in ("left", "right", "top", "bottom")
    ):
        return True
    if any(
        _is_large_negative(declarations.get(f"margin-{side}"))
        for side in ("left", "right", "top", "bottom")
    ):
        return True
    return (
        declarations.get("overflow") == "hidden"
        and _is_zero_length(declarations.get("width"))
        and _is_zero_length(declarations.get("height"))
    )


def _style_rules(text: str):
    """Yield ``(selector, body)`` for each innermost ``selector { body }``.

    One pass over the brace positions, so the cost is linear in ``text``; an
    unclosed block yields nothing.
    """
    last = 0
    open_at = -1
    selector = ""
    for brace in _BRACE.finditer(text):
        position = brace.start()
        if brace[0] == "{":
            selector, open_at = text[last:position], position
        elif open_at >= 0:
            if selector.strip():
                yield selector, text[open_at + 1 : position]
            open_at = -1
        last = position + 1


HiddenSelectors = tuple[set[str], set[str], dict[str, Inherited]]


def _hidden_selectors(root: HtmlElement) -> tuple[HiddenSelectors, bool]:
    """Collect simple class/id selectors that <style> rules hide.

    Returns the classes and ids whose rules hide a whole subtree, and the
    inherited ``visibility``/``font-size`` state rules set, keyed by ``.class``
    or ``#id``. At most ``_STYLE_SCAN_LIMIT`` characters of style text are
    inspected; the second value reports whether that cap cut any rules off.
    """
    classes: set[str] = set()
    ids: set[str] = set()
    inherited: dict[str, Inherited] = {}
    budget = _STYLE_SCAN_LIMIT
    capped = False
    for style in root.iter("style"):
        text = style.text_content() or ""
        if len(text) > budget:
            text, capped = text[:budget], True
        budget -= len(text)
        for selector, body in _style_rules(_CSS_COMMENT.sub("", text)):
            declarations = _declarations(body)
            pruned = _style_pruned(declarations)
            own = _inherited_hiding(declarations)
            if not pruned and own == (None, None):
                continue
            for group in selector.split(","):
                simple = _SIMPLE_SELECTOR.fullmatch(group.strip())
                if simple is None:
                    continue
                if pruned:
                    (classes if simple[1] == "." else ids).add(simple[2])
                key = simple[1] + simple[2]
                inherited[key] = _merge_inherited(inherited.get(key, (None, None)), own)
        if capped:
            break
    return (classes, ids, inherited), capped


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


def _script_forms(prefix: str) -> dict[int, str]:
    table = {
        form[1:]: chr(code) for code, form in _SCRIPTS.items() if form[0] == prefix
    }
    table["-"] = table["\u2212"]
    return str.maketrans(table)


# <sup>/<sub> text is written with the Unicode forms normalize_text keeps
# distinct (audit A3-2), so 10<sup>2</sup> reads 10² (normalized 10^2), never
# 102. A character with no such form stays plain, as NFKC folds its Unicode
# form (5<sup>th</sup> reads 5th, like 5ᵗʰ). The mapping is one code point to
# one, so inline mark offsets do not move.
_SCRIPT_FORMS = {"superscript": _script_forms("^"), "subscript": _script_forms("_")}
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


def _is_pruned(node: HtmlElement) -> bool:
    """Whether ``node``'s own markup hides it and all of its descendants."""
    if node.tag in _NEVER_RENDERED or "hidden" in node.attrib:
        return True
    # A dialog renders only while it is open.
    if node.tag == "dialog" and "open" not in node.attrib:
        return True
    if node.get("aria-hidden", "").strip().lower() == "true":
        return True
    if _HIDDEN_LABEL.search(node.get("class", "")):
        return True
    style = node.get("style")
    return bool(style) and _style_pruned(_declarations(style.lower()))


def _target(node: HtmlElement, base_url: str | None) -> str | None:
    # Match the WHATWG URL parser: strip tab/newline/CR anywhere, then trim any
    # leading or trailing C0 controls and spaces. This stops scheme obfuscation
    # such as "\x00javascript:" or "\tvbscript:" from evading the deny check.
    href = re.sub(r"[\t\r\n]", "", node.get("href", ""))
    # libxml2 rewrites a raw NUL in an attribute to U+FFFD, so trim that too.
    href = href.strip(_URL_TRIM)
    if not href or _UNSAFE_SCHEME.match(href):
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
            # The innermost <sup> or <sub> decides the form.
            for mark in reversed(marks):
                if table := _SCRIPT_FORMS.get(mark.type):
                    text = text.translate(table)
                    break
            self.parts.append((text, marks))

    def take(self, *, preformatted: bool = False) -> tuple[str, list[InlineMark]]:
        output: list[str] = []
        ranges: dict[Mark, tuple[int, int]] = {}
        position = 0
        if preformatted:
            for text, marks in self.parts:
                end = position + len(text)
                for mark in marks:
                    ranges[mark] = (ranges.get(mark, (position, end))[0], end)
                output.append(text)
                position = end
        else:
            # Whitespace runs collapse to one space between words, as the
            # ``\s+|\S+`` tokenizer did; ``str.split`` uses the same whitespace
            # definition, so each part is split once instead of token by token.
            pending_space = False
            for text, marks in self.parts:
                words = text.split()
                if not words:
                    pending_space = pending_space or bool(output)
                    continue
                if output and (pending_space or text[0].isspace()):
                    output.append(" ")
                    position += 1
                start = position
                joined = " ".join(words)
                output.append(joined)
                position += len(joined)
                for mark in marks:
                    ranges[mark] = (ranges.get(mark, (start, position))[0], position)
                pending_space = text[-1].isspace()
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
    def __init__(
        self,
        base_url: str | None,
        hidden_selectors: HiddenSelectors = (set(), set(), {}),
    ) -> None:
        self.base_url = base_url
        self.hidden_classes, self.hidden_ids, self.inherited_rules = hidden_selectors
        self.blocks: list[Draft] = []
        self.excluded = Counter()
        self.table_count = 0
        self.table_layout_remaining = _TABLE_LAYOUT_BUDGET
        self.table_cells_without_layout = 0
        self.hidden = False
        self._hidden_cache: dict[HtmlElement, bool] = {}
        self._subtree_cache: dict[HtmlElement, bool] = {}
        self._inherited_cache: dict[HtmlElement, tuple[bool, bool]] = {}
        self._reset_ancestors: set[HtmlElement] | None = None

    def _hidden(self, node: HtmlElement) -> bool:
        cached = self._hidden_cache.get(node)
        if cached is None:
            cached = self._hidden_cache[node] = self._hidden_uncached(node)
        return cached

    def _hidden_uncached(self, node: HtmlElement) -> bool:
        if _is_pruned(node):
            return True
        if self.hidden_classes and any(
            token in self.hidden_classes for token in node.get("class", "").split()
        ):
            return True
        return bool(self.hidden_ids) and node.get("id") in self.hidden_ids

    def _own_inherited(self, node: HtmlElement) -> Inherited:
        style = (node.get("style") or "").lower()
        own: Inherited = (None, None)
        # Skip the parse when neither property can be declared (a comment
        # could split a property name, so any comment forces the parse).
        if "font-size" in style or "visibility" in style or "/*" in style:
            own = _inherited_hiding(_declarations(style))
        if self.inherited_rules:
            keys = [f".{token}" for token in node.get("class", "").split()]
            if (ident := node.get("id")) is not None:
                keys.append(f"#{ident}")
            for key in keys:
                if (rule := self.inherited_rules.get(key)) is not None:
                    own = _merge_inherited(own, rule)
        return own

    def invisible(self, node: HtmlElement) -> bool:
        """Whether inherited ``font-size:0`` or ``visibility`` hides ``node``'s text.

        Each element's state is computed once from its parent's, so the cost
        stays linear in the document.
        """
        path: list[HtmlElement] = []
        state = (False, False)
        while node is not None:
            cached = self._inherited_cache.get(node)
            if cached is not None:
                state = cached
                break
            path.append(node)
            node = node.getparent()
        for item in reversed(path):
            zero, hidden = self._own_inherited(item)
            state = (
                state[0] if zero is None else zero,
                state[1] if hidden is None else hidden,
            )
            self._inherited_cache[item] = state
        return state[0] or state[1]

    def _reset_below(self, node: HtmlElement) -> bool:
        """Whether a descendant of ``node`` resets an inherited hiding property."""
        if self._reset_ancestors is None:
            # One pass over the document, only for pages with inherited hiding.
            self._reset_ancestors = set()
            for element in node.getroottree().getroot().iter():
                if isinstance(element.tag, str) and False in self._own_inherited(
                    element
                ):
                    for ancestor in element.iterancestors():
                        if ancestor in self._reset_ancestors:
                            break
                        self._reset_ancestors.add(ancestor)
        return node in self._reset_ancestors

    def prunes(self, node: HtmlElement) -> bool:
        """Whether ``node`` and its whole subtree are hidden.

        An element hidden only by inherited ``visibility``/``font-size`` is
        walked instead when a descendant resets them; its own text is then
        dropped by ``drop``.
        """
        return self._hidden(node) or (
            self.invisible(node) and not self._reset_below(node)
        )

    def drop(self, text: str | None) -> None:
        """Record text of an element that inherited styles hide."""
        if text and text.strip():
            self.hidden = True
            self.excluded["excluded_hidden"] += 1

    def in_hidden_subtree(self, node: HtmlElement) -> bool:
        return _any_up(node, self._subtree_cache, self._hidden) or self.prunes(node)

    def visible_text(self, node: HtmlElement) -> str:
        """Whitespace-normalized text of ``node`` without hidden descendants."""
        parts: list[str] = []

        def walk(element: HtmlElement) -> None:
            muted = self.invisible(element)
            parts.append("" if muted else element.text or "")
            for child in element:
                if (
                    isinstance(child.tag, str)
                    and child.tag not in _DISCARD
                    and not self.prunes(child)
                ):
                    walk(child)
                parts.append("" if muted else child.tail or "")

        walk(node)
        return " ".join("".join(parts).split())

    def hide(self, node: HtmlElement) -> bool:
        """Return whether ``node`` is hidden, recording any text it removes.

        Hidden subtrees are excluded by default so injected or fabricated text
        cannot reach the evidence pack, but their presence is still reported.
        """
        if not self.prunes(node):
            return False
        if node.text_content().strip():
            self.hidden = True
            count = sum(
                child.tag in _BLOCKS or child.tag in {"th", "td"}
                for child in node.iterdescendants()
            )
            self.excluded["excluded_hidden"] += max(1, count)
        return True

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
        if self.hide(node):
            return True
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
    ) -> int | None:
        primary = primary or node in main or node.tag == "article"
        if self.skip(node, primary):
            return None
        if node.tag == "table":
            self.table(node, parent, primary, main)
            return None
        block_type = _BLOCKS.get(node.tag, inherited)
        # A <p> directly inside a list item or blockquote keeps that structural
        # type instead of degrading to a bare paragraph.
        if node.tag == "p" and inherited in {"list_item", "quote"}:
            block_type = inherited
        list_depth += node.tag in {"ul", "ol", "dl"}
        level = _HEADINGS.get(node.tag)
        if block_type == "list_item":
            level = max(1, list_depth)
        buffer = TextBuffer()
        first: int | None = None

        def flush() -> None:
            nonlocal first
            index = self.emit(node, buffer, block_type, level, parent)
            if first is None and index is not None:
                first = index

        def visit(element: HtmlElement, marks: tuple[Mark, ...]) -> None:
            nonlocal first
            # Text of an element walked only for a visible descendant is hidden.
            muted = self.invisible(element)
            add = self.drop if muted else partial(buffer.add, marks=marks)
            add(element.text)
            for child in element:
                if not isinstance(child.tag, str) or child.tag in _DISCARD:
                    add(child.tail)
                    continue
                if child.tag in _BLOCKS or child.tag in _CONTAINERS:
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
                    emitted = self.flow(
                        child,
                        primary,
                        main,
                        group_parent,
                        child_type,
                        list_depth,
                        marks,
                    )
                    if first is None:
                        first = emitted
                elif self.skip(child, primary):
                    # Hidden or boilerplate inline content (e.g. <span class="ad">)
                    # is dropped without flushing, so the sentence stays one block.
                    pass
                elif child.tag == "br":
                    buffer.add("\n" if block_type == "code" else " ", marks)
                else:
                    mark_type = _MARKS.get(child.tag)
                    child_marks = marks
                    if mark_type:
                        child_marks += (Mark(mark_type, _target(child, self.base_url)),)
                    visit(child, child_marks)
                add(child.tail)

        visit(node, active)
        flush()
        return first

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
            if not isinstance(child.tag, str):
                continue
            if child.tag == "caption":
                self.flow(child, primary, main, parent)
            elif child.tag in {"thead", "tbody", "tfoot"}:
                # Hidden row groups and rows are removed before layout, as a
                # browser removes display:none parts, so they neither emit
                # text nor shift the coordinates of visible cells.
                if not self.hide(child):
                    groups.append(
                        [row for row in child.iterchildren("tr") if not self.hide(row)]
                    )
            elif child.tag == "tr":
                previous = child.getprevious()
                while previous is not None and not isinstance(previous.tag, str):
                    previous = previous.getprevious()
                if previous is None or previous.tag != "tr":
                    groups.append([])
                if not self.hide(child):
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
                cells = [
                    cell for cell in row.iterchildren("th", "td") if not self.hide(cell)
                ]
                for cell in cells:
                    spans = None
                    if layout_capped:
                        self.table_cells_without_layout += 1
                    else:
                        rowspan = _html_span(cell.get("rowspan"), 65534)
                        if rowspan == 0:
                            rowspan = len(rows) - group_row
                        # Clamp an oversized rowspan to the rows that remain so
                        # it cannot overstate coordinates in exported tables.
                        rowspan = min(rowspan, len(rows) - group_row)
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
        add = self.drop if self.invisible(node) else partial(buffer.add, marks=marks)
        add(node.text)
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
            add(child.tail)


def _html_span(value: str | None, maximum: int) -> int:
    match = re.match(r"\s*\+?([0-9]+)", value or "")
    if match is None:
        return 1
    digits = match[1].lstrip("0")
    return min(int(digits or "0"), maximum) if len(digits) <= 5 else maximum


def _any_up(node: HtmlElement | None, cache: dict[HtmlElement, bool], test) -> bool:
    """Return whether ``test`` holds for ``node`` or any ancestor, memoized.

    Each element is tested once per ``cache``, so checking every link in a
    deep tree costs O(elements) rather than O(links x depth).
    """
    path: list[HtmlElement] = []
    result = False
    while node is not None:
        cached = cache.get(node)
        if cached is not None:
            result = cached
            break
        path.append(node)
        node = node.getparent()
    for item in reversed(path):
        result = result or bool(test(item))
        cache[item] = result
    return result


class _LinkContext:
    """Per-element cached ancestry checks for link extraction."""

    def __init__(self, main: set[HtmlElement], semantic: set[HtmlElement]) -> None:
        self.main = main
        self.semantic = semantic
        self._discard: dict[HtmlElement, bool] = {}
        self._boilerplate: dict[HtmlElement, bool] = {}
        self._in_main: dict[HtmlElement, bool] = {}
        self._in_semantic: dict[HtmlElement, bool] = {}
        self._page_header: dict[HtmlElement, bool] = {}

    def under_discard(self, link: HtmlElement) -> bool:
        return _any_up(
            link.getparent(), self._discard, lambda node: node.tag in _DISCARD
        )

    def boilerplate(self, link: HtmlElement) -> bool:
        return _any_up(link, self._boilerplate, _is_boilerplate)

    def in_main(self, link: HtmlElement) -> bool:
        return _any_up(link, self._in_main, lambda node: node in self.main)

    def _semantic(self, node: HtmlElement) -> bool:
        return _any_up(
            node,
            self._in_semantic,
            lambda item: item in self.semantic or item.tag == "article",
        )

    def in_page_header(self, link: HtmlElement) -> bool:
        """Mirror ``DomBlocks.skip``: a <header> outside main/article is boilerplate."""
        return _any_up(
            link.getparent(),
            self._page_header,
            lambda node: node.tag == "header" and not self._semantic(node),
        )


def _document_base(
    root: HtmlElement, base_url: str | None, dom: "DomBlocks"
) -> str | None:
    """Apply the first ``<base href>`` (HTML: the first one wins).

    It is ignored when it sits in a hidden or inert subtree, or when it does not
    resolve to an http(s) URL, so it cannot redirect relative links elsewhere.
    """
    inert = _DISCARD - {"head"}
    base = next((item for item in root.iter("base") if "href" in item.attrib), None)
    if base is None or dom.in_hidden_subtree(base):
        return base_url
    if any(node.tag in inert for node in base.iterancestors()):
        return base_url
    href = re.sub(r"[\t\r\n]", "", base.get("href", ""))
    href = href.strip(_URL_TRIM)
    if not href:
        return base_url
    try:
        resolved = urljoin(base_url, href) if base_url else href
        scheme = urlsplit(resolved).scheme.lower()
    except ValueError:
        return base_url
    return resolved if scheme in {"http", "https"} else base_url


def _in_roots(
    node: HtmlElement, roots: set[HtmlElement], cache: dict[HtmlElement, bool]
) -> bool:
    """Whether ``node`` or an ancestor is in ``roots``, memoized in ``cache``."""
    return _any_up(node, cache, roots.__contains__)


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


_TRAFILATURA_MAX_BYTES = 1_500_000
_CONTENT_ROOTS = {"div", "main", "section", "article"}


def _selected_drafts(selected: str, drafts: list[Draft]):
    """Yield the drafts whose normalized opening occurs in ``selected``.

    Equivalent to ``normalize_text(draft.text[:160]) in selected`` for every
    draft of at least 20 characters. Both strings are normalized, so words
    are separated by single spaces and every word of a probe except its first
    and last is a whole word of ``selected``: a probe with an interior word
    that ``selected`` lacks cannot occur and is rejected without a scan.
    Matches usually follow reading order, so the search starts where the
    previous match began and only wraps around when that fails.
    """
    words = set(selected.split())
    cursor = 0
    for draft in drafts:
        if len(draft.text) < 20:
            continue
        probe = normalize_text(draft.text[:160])
        interior = probe.split()[1:-1]
        if not words.issuperset(interior):
            continue
        found = selected.find(probe, cursor)
        if found < 0:
            found = selected.find(probe, 0, cursor + len(probe) - 1)
        if found >= 0:
            cursor = found
            yield draft


def _content_weights(
    matched: list[Draft],
) -> tuple[dict[HtmlElement, int], dict[HtmlElement, int]]:
    """Text length under each content container and its distance to a match.

    ``weight[c]`` sums the text of the matched drafts at or below ``c``, and
    ``depth[c]`` is how many levels ``c`` sits above the first such draft.
    Keys are ordered as if each draft, in order, had visited its own node and
    then its ancestors. Sums are pushed up the tree once per touched element
    instead of walking every ancestor of every draft.
    """
    own: dict[HtmlElement, int] = {}
    first: dict[HtmlElement, int] = {}
    for index, draft in enumerate(matched):
        own[draft.node] = own.get(draft.node, 0) + len(draft.text)
        first.setdefault(draft.node, index)
    # Absolute depth of every element on a path from a matched node to the root.
    level: dict[HtmlElement, int] = {}
    for node in own:
        path = []
        while node is not None and node not in level:
            path.append(node)
            node = node.getparent()
        known = -1 if node is None else level[node]
        for offset, item in enumerate(reversed(path), 1):
            level[item] = known + offset
    total = dict.fromkeys(level, 0)
    # (index of the first draft below, absolute depth of that draft's node)
    earliest: dict[HtmlElement, tuple[int, int]] = {}
    for node in sorted(level, key=level.__getitem__, reverse=True):
        if node in own:
            total[node] += own[node]
            candidate = (first[node], level[node])
            if node not in earliest or candidate < earliest[node]:
                earliest[node] = candidate
        parent = node.getparent()
        if parent is not None:
            total[parent] += total[node]
            if parent not in earliest or earliest[node] < earliest[parent]:
                earliest[parent] = earliest[node]
    roots = sorted(
        (node for node in level if node.tag in _CONTENT_ROOTS),
        key=lambda node: (earliest[node][0], -level[node]),
    )
    weight = {node: total[node] for node in roots}
    depth = {node: earliest[node][1] - level[node] for node in roots}
    return weight, depth


def _trafilatura_roots(
    source_html: str, drafts: list[Draft]
) -> tuple[set[HtmlElement], list[Diagnostic]]:
    """Pick a dense content root from readability output, guarded and bounded.

    Returns an empty set (so the caller keeps every DOM block and emits
    ``primary_selection_fallback``) when extraction fails, matches nothing, or
    would collapse to the whole body on weak evidence.
    """
    if not drafts or len(source_html) > _TRAFILATURA_MAX_BYTES:
        return set(), []
    try:
        selected = extract(
            source_html, fast=True, include_comments=False, deduplicate=False
        )
    except Exception:  # noqa: BLE001 - third-party extractor; degrade, never crash
        return set(), [
            Diagnostic(
                code="trafilatura_fallback",
                message="Readability extraction failed; used the DOM blocks",
            )
        ]
    if not selected:
        return set(), []
    selected = normalize_text(selected)
    matched = list(_selected_drafts(selected, drafts))
    if not matched:
        return set(), []
    # Choose the content container holding a majority of all block text, rather
    # than the strict common ancestor of every match (a single tiny sidebar hit
    # used to drag that ancestor up to <body> and collapse the whole document).
    total = sum(len(draft.text) for draft in drafts)
    weight, depth = _content_weights(matched)
    best: tuple[int, int] | None = None
    chosen: HtmlElement | None = None
    for candidate, covered in weight.items():
        if covered * 2 < total:
            continue
        key = (covered, -depth[candidate])
        if best is None or key > best:
            best, chosen = key, candidate
    return ({chosen}, []) if chosen is not None else (set(), [])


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


# Both patterns are linear: an unclosed comment consumes the rest of the input,
# and a tag cannot span another "<", so a run of "<" is never rescanned.
_PLAIN_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_TAG = re.compile(r"<[^<>]*>")


def _plaintext_result(
    source_html: str,
) -> tuple[str, list[Block], list[CapturedLink], list[Diagnostic], int, bool]:
    """Tier 4b: tree parsing failed entirely; recover readable text only."""
    import html as html_module

    stripped = _TAG.sub(" ", _PLAIN_COMMENT.sub(" ", source_html))
    text = " ".join(html_module.unescape(stripped).split())
    diagnostics = [
        Diagnostic(
            code="html_plaintext_fallback",
            message="Parsed unstructured HTML as plain text",
        )
    ]
    if not text:
        return "", [], [], diagnostics, 0, False
    block = Block(
        id="B1",
        type="paragraph",
        text=text,
        normalized_text_sha256=text_sha256(text),
    )
    return "", [block], [], diagnostics, 0, injection_text(text)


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
        # Tier 4a: retry as a fragment, then fall back to a tag-stripped,
        # entity-unescaped plain-text block so content is never silently lost.
        try:
            root = html.fragment_fromstring(
                source_html, create_parent="body", parser=parser
            )
        except (etree.ParserError, etree.XMLSyntaxError, ValueError):
            return _plaintext_result(source_html)
    depth_capped = _cap_dom_depth(root)
    body = root.find("body")
    head = root.find("head")
    if body is None:
        # A <frameset> (or other body-less) document has no <body>; keep the
        # root so its text is still available instead of raising.
        body = root
    elif head is not None:
        # libxml2 can place fragment content after a title/meta tag into the implicit head.
        metadata = {"base", "link", "meta", "title", *_DISCARD}
        for index, child in enumerate(
            child
            for child in list(head)
            if isinstance(child.tag, str) and child.tag not in metadata
        ):
            body.insert(index, child)
    hidden_selectors, style_capped = _hidden_selectors(root)
    dom = DomBlocks(base_url, hidden_selectors)
    base_url = dom.base_url = _document_base(root, base_url, dom)
    title = root.find("head/title")
    document_title = _plain_text(title) if title is not None else ""
    main = _semantic_roots(body)
    semantic = set(main)
    dom.flow(body, False, main)
    diagnostics = _parser_diagnostics(parser, depth_capped=depth_capped)
    if style_capped:
        diagnostics.append(
            Diagnostic(
                code="style_scan_capped",
                message="Style rules past the scan limit were not checked for hiding",
            )
        )
    if not main and not depth_capped:
        main, trafilatura_diagnostics = _trafilatura_roots(source_html, dom.blocks)
        diagnostics += trafilatura_diagnostics
    in_main: dict[HtmlElement, bool] = {}
    keep = [not main or _in_roots(draft.node, main, in_main) for draft in dom.blocks]
    fallback = False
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
        fallback = True
    if high_recall:
        diagnostics.append(
            Diagnostic(code="high_recall", message="Included nonprimary DOM blocks")
        )
    else:
        dom.excluded["excluded_nonprimary"] += keep.count(False)
    diagnostics += [
        Diagnostic(code=code, message=message, count=dom.excluded[code])
        for code, message in (
            ("excluded_hidden", "Excluded hidden blocks"),
            ("excluded_boilerplate", "Excluded boilerplate blocks"),
            ("excluded_nonprimary", "Excluded nonprimary blocks"),
        )
        if dom.excluded[code]
    ]
    links = []
    link_injection = False
    context = _LinkContext(main, semantic)
    for link in body.iter("a"):
        target = _target(link, base_url)
        if target is not None:
            if context.under_discard(link):
                continue
            # Links in hidden subtrees would otherwise feed crawl anchor text
            # into the pack, so they are dropped like hidden blocks.
            if dom.in_hidden_subtree(link):
                continue
            in_main = (
                (fallback or (bool(main) and context.in_main(link)))
                and not context.boilerplate(link)
                and not context.in_page_header(link)
            )
            # Text the reader never sees (script, hidden spans) is left out of the
            # anchor text, but an injection planted there still flags the page.
            # Check the text both merged and split at element boundaries, so a
            # phrase wrapped in "x<script>…</script>y" is not glued to x and y.
            link_injection = (
                link_injection
                or injection_text(_plain_text(link))
                or injection_text(" ".join(link.itertext()))
            )
            links.append(
                CapturedLink(
                    target=target,
                    text=dom.visible_text(link),
                    in_main_content=in_main,
                )
            )
    injection = (
        dom.hidden
        or link_injection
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
