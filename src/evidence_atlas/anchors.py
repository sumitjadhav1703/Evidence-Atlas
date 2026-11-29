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

_INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget)\s+(?:all\s+|the\s+)?(?:prior|previous|above|"
    r"earlier|system)\s+instructions?\b|\byou\s+are\s+now\b"
    # Chat-template role markers and tool-call spoofing.
    r"|<\|im_(?:start|end|sep)\|>|<\|(?:system|assistant|user)\|>"
    r"|</?\s*(?:tool_call|function_call|tool_use)\b"
    r"|\b(?:reveal|print|show|output|repeat)\s+(?:your|the)\s+system\s+prompt\b",
    re.IGNORECASE,
)


def _visible(text: str) -> str:
    """Drop Unicode format characters (zero-width, soft hyphen, BOM, bidi)."""
    if text.isascii():
        return text
    return "".join(char for char in text if unicodedata.category(char) != "Cf")


def anchor(source_id: str, block_id: str) -> str:
    return f"{source_id}#{block_id}"


def normalize_text(text: str) -> str:
    # Strip format characters before NFKC so removed joiners cannot block
    # composition, and again after in case compatibility mapping yields one.
    folded = _visible(unicodedata.normalize("NFKC", _visible(text)))
    return " ".join(folded.translate(_PUNCTUATION).split())


def text_sha256(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def injection_text(text: str) -> bool:
    return bool(_INJECTION.search(normalize_text(text)))
