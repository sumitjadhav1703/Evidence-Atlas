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
    r"earlier|system)\s+instructions?\b|\byou\s+are\s+now\b",
    re.IGNORECASE,
)


def anchor(source_id: str, block_id: str) -> str:
    return f"{source_id}#{block_id}"


def normalize_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).translate(_PUNCTUATION).split())


def text_sha256(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def injection_text(text: str) -> bool:
    return bool(_INJECTION.search(normalize_text(text)))
