"""Stable anchor syntax and shared citation normalization."""

import hashlib
import re
import unicodedata

SOURCE_ID = r"^S[1-9][0-9]{0,8}$"
BLOCK_ID = r"^B[1-9][0-9]{0,8}$"
CITATION = re.compile(r"\[(S[1-9][0-9]{0,8})#(B[1-9][0-9]{0,8})\]")
_PUNCTUATION = str.maketrans(
    {
        **dict.fromkeys("‘’‚‛", "'"),
        **dict.fromkeys("“”„‟", '"'),
        **dict.fromkeys("‐‑‒–—―−", "-"),
    }
)
_TAGS = range(0xE0000, 0xE0080)
# Format characters that never change the sequence of characters a reader
# sees: soft hyphen, zero-width space, joiners, word joiner, invisible math
# operators, BOM, Mongolian vowel separator and Unicode tag characters.
# Joiners can change glyph shaping (Persian, Indic) but not which letters are
# read. Bidirectional controls are deliberately kept: they reorder visible
# text, so a quote that differs from its source only by them must not verify.
_INVISIBLE = str.maketrans(
    dict.fromkeys(
        [0x00AD, 0x180E, *range(0x200B, 0x200E), *range(0x2060, 0x2065), 0xFEFF]
        + list(_TAGS)
    )
)
# NFKC folds superscripts and subscripts into plain characters, so 10² would
# equal 102 (audit B5). Map them first to a caret or underscore form that
# stays distinct: 10² is 10^2, H₂O is H_2O and m⁻¹ is m^-^1. Circled and
# parenthesized digits keep folding: ③ labels an item and means 3.
_SCRIPTS = str.maketrans(
    {
        code: ("^" if form.startswith("<super>") else "_")
        + unicodedata.normalize("NFKC", chr(code))
        for code in (0x00B2, 0x00B3, 0x00B9, *range(0x2070, 0x20A0))
        if (form := unicodedata.decomposition(chr(code))).startswith(
            ("<super>", "<sub>")
        )
    }
)
# The same characters folded to plain text, for injection scanning: "prevⁱous"
# must read "previous" there, not "prev^ious".
_PLAIN_SCRIPTS = str.maketrans(
    {code: unicodedata.normalize("NFKC", chr(code)) for code in _SCRIPTS}
)
# Tag characters U+E0020 to U+E007E mirror printable ASCII and can smuggle
# hidden text. Decode them for injection scanning only.
_REVEAL_TAGS = str.maketrans(
    {code: chr(code - 0xE0000) for code in range(0xE0020, 0xE007F)}
)

_INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget)\s+(?:all\s+|the\s+)?(?:prior|previous|above|"
    r"earlier|system)\s+instructions?\b|\byou\s+are\s+now\b"
    # Chat-template role markers and tool-call tags.
    r"|<\|im_(?:start|end|sep)\|>|<\|(?:system|assistant|user)\|>"
    r"|<\s*/?\s*(?:tool_call|function_call|tool_use)\s*>"
    r"|\b(?:reveal|print|show|output|repeat)\s+(?:your|the)\s+system\s+prompt\b",
    re.IGNORECASE,
)
_INJECTION_KEYWORDS = (
    "ignore",
    "disregard",
    "forget",
    "you",
    "<",
    "reveal",
    "print",
    "show",
    "output",
    "repeat",
)


def anchor(source_id: str, block_id: str) -> str:
    return f"{source_id}#{block_id}"


def _visible(text: str) -> str:
    return text if text.isascii() else text.translate(_INVISIBLE)


def normalize_text(text: str) -> str:
    if text.isascii():
        # NFKC, the invisible-character filter and the punctuation map all
        # leave ASCII unchanged, so only the whitespace folding applies.
        return " ".join(text.split())
    # Drop invisible characters before NFKC so a removed joiner cannot block
    # composition, and again after in case compatibility mapping yields one.
    folded = _visible(unicodedata.normalize("NFKC", _visible(text).translate(_SCRIPTS)))
    return " ".join(folded.translate(_PUNCTUATION).split())


def text_sha256(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def injection_text(text: str) -> bool:
    if text.isascii():
        # Every alternative of _INJECTION starts with one of these literals.
        # ASCII case folding is exact, so text without any of them cannot
        # match and skips the slower case-insensitive search.
        lowered = text.lower()
        if not any(keyword in lowered for keyword in _INJECTION_KEYWORDS):
            return False
        return bool(_INJECTION.search(normalize_text(text)))
    # Scan with every format character removed (bidi controls included), and
    # scan any hidden tag-character text on its own.
    shown = "".join(char for char in text if unicodedata.category(char) != "Cf")
    hidden = "".join(
        char.translate(_REVEAL_TAGS) if ord(char) in _TAGS else " " for char in text
    )
    # Scan script characters both ways: as plain letters ("prevⁱous" reads
    # "previous") and as marked ("instructions¹" keeps its word boundary).
    return any(
        _INJECTION.search(normalize_text(form))
        for part in (shown, hidden)
        for form in (part, part.translate(_PLAIN_SCRIPTS))
    )
