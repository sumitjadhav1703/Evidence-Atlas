"""Decode evidence bytes using deterministic, format-specific precedence."""

import codecs
import re
from typing import Literal

from .models import Diagnostic

Format = Literal["html", "text"]

_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
_CHARSET = re.compile(r"""(?i)\bcharset\s*=\s*["']?([\w.:-]+)""")
_META = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_NON_META = re.compile(
    r"<!--.*?(?:-->|\Z)|<(script|style)\b[^>]*>.*?(?:</\1\s*>|\Z)",
    re.DOTALL | re.IGNORECASE,
)
# The prescan window for an in-document <meta charset>. 4 KiB covers a padded
# <head> while staying bounded (HTML5 itself stops the sniff at 1024 bytes, but
# real documents place the declaration later behind comments or scripts).
_META_PRESCAN = 4096
_SURROGATE = re.compile(r"[\ud800-\udfff]")
_BOM_ONLY = {"utf-16", "utf-32"}


def _whatwg_allowlist() -> set[str]:
    """Canonical Python codec names for the WHATWG Encoding Standard labels.

    Replaces the previous denylist so non-WHATWG codecs (``utf-7`` smuggling,
    ``punycode``, ``unicode-escape``) can never be selected from attacker input.
    """
    labels = (
        # Unicode (utf-16/utf-32 are gated on a matching BOM below).
        "ascii",
        "utf-8",
        "utf-16",
        "utf-16le",
        "utf-16be",
        "utf-32",
        "utf-32le",
        "utf-32be",
        # Legacy single-byte encodings.
        "ibm866",
        "iso-8859-2",
        "iso-8859-3",
        "iso-8859-4",
        "iso-8859-5",
        "iso-8859-6",
        "iso-8859-7",
        "iso-8859-8",
        "iso-8859-10",
        "iso-8859-13",
        "iso-8859-14",
        "iso-8859-15",
        "iso-8859-16",
        "koi8-r",
        "koi8-u",
        "macintosh",
        "windows-874",
        "windows-1250",
        "windows-1251",
        "windows-1252",
        "windows-1253",
        "windows-1254",
        "windows-1255",
        "windows-1256",
        "windows-1257",
        "windows-1258",
        "x-mac-cyrillic",
        # Legacy multi-byte encodings.
        "gbk",
        "gb18030",
        "big5",
        "euc-jp",
        "iso-2022-jp",
        "shift_jis",
        "euc-kr",
    )
    allowed = {codecs.lookup("utf-8-sig").name}
    for label in labels:
        try:
            allowed.add(codecs.lookup(label).name)
        except LookupError:
            continue
    return allowed


_ALLOWED = _whatwg_allowlist()


def _canonical(label: str, data: bytes) -> str | None:
    """Return an allowlisted canonical codec name, or ``None`` if rejected."""
    try:
        name = codecs.lookup(label).name
    except LookupError:
        return None
    if name not in _ALLOWED:
        return None
    if name in _BOM_ONLY and not any(
        name == bom and data.startswith(prefix) for prefix, bom in _BOMS
    ):
        return None
    return name


def _candidates(
    data: bytes, format_name: Format, http_charset: str | None
) -> tuple[list[str], list[str]]:
    """Ordered declared labels (BOM, HTTP, in-document meta) plus the fallbacks."""
    declared = [encoding for prefix, encoding in _BOMS if data.startswith(prefix)]
    if http_charset:
        declared.append(http_charset)
    if format_name == "html":
        head = _NON_META.sub("", data[:_META_PRESCAN].decode("ascii", errors="replace"))
        for meta in _META.finditer(head):
            match = _CHARSET.search(meta[0])
            if match:
                declared.append(match[1])
    fallbacks = ["utf-8", "cp1252"] if format_name == "html" else ["utf-8"]
    return declared, fallbacks


def decode(
    data: bytes, format_name: Format, http_charset: str | None = None
) -> tuple[str, str, list[Diagnostic]]:
    diagnostics: list[Diagnostic] = []
    declared, fallbacks = _candidates(data, format_name, http_charset)

    resolved: list[str] = []
    seen: set[str] = set()
    for label in declared:
        name = _canonical(label, data)
        if name is None:
            diagnostics.append(
                Diagnostic(code="unknown_charset", message=f"Skipped charset {label}")
            )
            continue
        if name not in seen:
            seen.add(name)
            resolved.append(name)
    for label in fallbacks:
        name = codecs.lookup(label).name
        if name not in seen:
            seen.add(name)
            resolved.append(name)

    # Pass 1: accept the first candidate that decodes without loss.
    for name in resolved:
        try:
            decoded = data.decode(name, errors="strict")
        except UnicodeError:
            continue
        if _SURROGATE.search(decoded):
            continue
        return _normalize(decoded), name, diagnostics

    # Pass 2: every strict decode failed, so pick the candidate that loses the
    # fewest bytes, preferring utf-8 and then declaration order on ties.
    utf8 = codecs.lookup("utf-8").name
    best: tuple[tuple[int, int, int], str, str] | None = None
    for order, name in enumerate(resolved):
        decoded = data.decode(name, errors="replace")
        key = (decoded.count("\ufffd"), 0 if name == utf8 else 1, order)
        if best is None or key < best[0]:
            best = (key, decoded, name)
    assert best is not None, "Built-in fallback codec was unavailable"
    _, decoded, name = best
    if "\ufffd" in decoded:
        diagnostics.append(
            Diagnostic(
                code="decode_replacement", message="Decoder replaced invalid bytes"
            )
        )
    return _normalize(decoded), name, diagnostics


def _normalize(decoded: str) -> str:
    return decoded.replace("\r\n", "\n").replace("\r", "\n")
