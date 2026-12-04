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
# One attribute of a <meta> tag: name, then a double-quoted, single-quoted or
# unquoted value.
_ATTRIBUTE = re.compile(
    r"""([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>]*)))?"""
)
_NON_META = re.compile(
    r"<!--.*?(?:-->|\Z)|<(script|style)\b[^>]*>.*?(?:</\1\s*>|\Z)",
    re.DOTALL | re.IGNORECASE,
)
# The prescan window for an in-document <meta charset>. 4 KiB covers a padded
# <head> while staying bounded (HTML5 itself stops the sniff at 1024 bytes, but
# real documents place the declaration later behind comments or scripts).
_META_PRESCAN = 4096
_SURROGATE = re.compile(r"[\ud800-\udfff]")
_ASCII_WHITESPACE = "\t\n\f\r "
# A skipped label is echoed into warnings only when it has this shape: the
# server or page controls it (audit A2-2).
_ECHO_LABEL = re.compile(r"[A-Za-z0-9._:-]{1,40}")

# WHATWG Encoding Standard label table (https://encoding.spec.whatwg.org/,
# section 4.2 "Names and labels"), mapped to the Python codec that decodes each
# encoding. Labels absent here are refused, which includes the "replacement"
# labels (iso-2022-kr, hz-gb-2312, iso-2022-cn, ...), x-user-defined, and every
# non-WHATWG Python codec (utf-7, punycode, unicode-escape, ...).
_WHATWG_ENCODINGS: tuple[tuple[str, str], ...] = (
    (
        "utf-8",
        "unicode-1-1-utf-8 unicode11utf8 unicode20utf8 utf-8 utf8 x-unicode20utf8",
    ),
    ("cp866", "866 cp866 csibm866 ibm866"),
    (
        "iso8859-2",
        (
            "csisolatin2 iso-8859-2 iso-ir-101 iso8859-2 iso88592 iso_8859-2 "
            "iso_8859-2:1987 l2 latin2"
        ),
    ),
    (
        "iso8859-3",
        (
            "csisolatin3 iso-8859-3 iso-ir-109 iso8859-3 iso88593 iso_8859-3 "
            "iso_8859-3:1988 l3 latin3"
        ),
    ),
    (
        "iso8859-4",
        (
            "csisolatin4 iso-8859-4 iso-ir-110 iso8859-4 iso88594 iso_8859-4 "
            "iso_8859-4:1988 l4 latin4"
        ),
    ),
    (
        "iso8859-5",
        (
            "csisolatincyrillic cyrillic iso-8859-5 iso-ir-144 iso8859-5 iso88595 "
            "iso_8859-5 iso_8859-5:1988"
        ),
    ),
    (
        "iso8859-6",
        (
            "arabic asmo-708 csiso88596e csiso88596i csisolatinarabic ecma-114 "
            "iso-8859-6 iso-8859-6-e iso-8859-6-i iso-ir-127 iso8859-6 iso88596 "
            "iso_8859-6 iso_8859-6:1987"
        ),
    ),
    (
        "iso8859-7",
        (
            "csisolatingreek ecma-118 elot_928 greek greek8 iso-8859-7 iso-ir-126 "
            "iso8859-7 iso88597 iso_8859-7 iso_8859-7:1987 sun_eu_greek"
        ),
    ),
    (
        "iso8859-8",
        (
            "csiso88598e csisolatinhebrew hebrew iso-8859-8 iso-8859-8-e iso-ir-138 "
            "iso8859-8 iso88598 iso_8859-8 iso_8859-8:1988 visual "
            # ISO-8859-8-I decodes identically; only the display direction differs.
            "csiso88598i iso-8859-8-i logical"
        ),
    ),
    (
        "iso8859-10",
        "csisolatin6 iso-8859-10 iso-ir-157 iso8859-10 iso885910 l6 latin6",
    ),
    ("iso8859-13", "iso-8859-13 iso8859-13 iso885913"),
    ("iso8859-14", "iso-8859-14 iso8859-14 iso885914"),
    ("iso8859-15", "csisolatin9 iso-8859-15 iso8859-15 iso885915 iso_8859-15 l9"),
    ("iso8859-16", "iso-8859-16"),
    ("koi8-r", "cskoi8r koi koi8 koi8-r koi8_r"),
    ("koi8-u", "koi8-ru koi8-u"),
    ("mac-roman", "csmacintosh mac macintosh x-mac-roman"),
    ("cp874", "dos-874 iso-8859-11 iso8859-11 iso885911 tis-620 windows-874"),
    ("cp1250", "cp1250 windows-1250 x-cp1250"),
    ("cp1251", "cp1251 windows-1251 x-cp1251"),
    (
        "cp1252",
        (
            "ansi_x3.4-1968 ascii cp1252 cp819 csisolatin1 ibm819 iso-8859-1 "
            "iso-ir-100 iso8859-1 iso88591 iso_8859-1 iso_8859-1:1987 l1 latin1 "
            "us-ascii windows-1252 x-cp1252"
        ),
    ),
    ("cp1253", "cp1253 windows-1253 x-cp1253"),
    (
        "cp1254",
        (
            "cp1254 csisolatin5 iso-8859-9 iso-ir-148 iso8859-9 iso88599 iso_8859-9 "
            "iso_8859-9:1989 l5 latin5 windows-1254 x-cp1254"
        ),
    ),
    ("cp1255", "cp1255 windows-1255 x-cp1255"),
    ("cp1256", "cp1256 windows-1256 x-cp1256"),
    ("cp1257", "cp1257 windows-1257 x-cp1257"),
    ("cp1258", "cp1258 windows-1258 x-cp1258"),
    ("mac-cyrillic", "x-mac-cyrillic x-mac-ukrainian"),
    # WHATWG decodes GBK with the gb18030 decoder (a lone 0x80 byte is U+20AC,
    # handled by ``_gb_euro``), so four-byte sequences such as emoji in a
    # page labeled gb2312 decode instead of failing.
    (
        "gb18030",
        (
            "chinese csgb2312 csiso58gb231280 gb2312 gb_2312 gb_2312-80 gbk iso-ir-58 "
            "x-gbk gb18030"
        ),
    ),
    # WHATWG Big5 includes the HKSCS extensions.
    ("big5hkscs", "big5 big5-hkscs cn-big5 csbig5 x-x-big5"),
    ("euc_jp", "cseucpkdfmtjapanese euc-jp x-euc-jp"),
    ("iso2022_jp", "csiso2022jp iso-2022-jp"),
    # WHATWG Shift_JIS is the Windows-31J (cp932) superset.
    (
        "cp932",
        "csshiftjis ms932 ms_kanji shift-jis shift_jis sjis windows-31j x-sjis",
    ),
    # WHATWG EUC-KR is the Windows-949 (UHC) superset.
    (
        "cp949",
        (
            "cseuckr csksc56011987 euc-kr iso-ir-149 korean ks_c_5601-1987 "
            "ks_c_5601-1989 ksc5601 ksc_5601 windows-949"
        ),
    ),
    ("utf-16-be", "unicodefffe utf-16be"),
    (
        "utf-16-le",
        "csunicode iso-10646-ucs-2 ucs-2 unicode unicodefeff utf-16 utf-16le",
    ),
)
_LABELS = {
    label: codecs.lookup(codec).name
    for codec, labels in _WHATWG_ENCODINGS
    for label in labels.split()
}
_UTF16 = {codecs.lookup("utf-16-be").name, codecs.lookup("utf-16-le").name}
_UTF8 = codecs.lookup("utf-8").name


def _canonical(label: str, source: str) -> str | None:
    """Map a WHATWG encoding label to a Python codec name, or ``None``.

    Labels are ASCII case-insensitive with surrounding ASCII whitespace
    trimmed. A ``<meta>`` naming UTF-16 is read as UTF-8, as in the WHATWG
    prescan: an ASCII-compatible byte stream cannot actually be UTF-16.
    """
    key = label.strip(_ASCII_WHITESPACE)
    if not key.isascii():
        return None
    name = _LABELS.get(key.lower())
    if name in _UTF16 and source == "meta":
        return _UTF8
    return name


def _candidates(
    data: bytes, format_name: Format, http_charset: str | None
) -> tuple[list[tuple[str, str]], list[str]]:
    """Ordered ``(label, source)`` declarations (BOM, HTTP, meta) and fallbacks."""
    declared = [
        (encoding, "bom") for prefix, encoding in _BOMS if data.startswith(prefix)
    ]
    if http_charset:
        declared.append((http_charset, "http"))
    if format_name == "html":
        head = _NON_META.sub("", data[:_META_PRESCAN].decode("ascii", errors="replace"))
        for meta in _META.finditer(head):
            # WHATWG prescan (audit A3-3): a charset attribute, or the content
            # of an http-equiv="content-type" pragma. The first of a repeated
            # attribute wins. charset= in any other content is ordinary text.
            attributes: dict[str, str] = {}
            for name, *values in _ATTRIBUTE.findall(meta[0], 5):
                attributes.setdefault(name.lower(), "".join(values))
            label = attributes.get("charset")
            if label is None and attributes.get("http-equiv", "").lower() == (
                "content-type"
            ):
                match = _CHARSET.search(attributes.get("content", ""))
                label = match[1] if match else None
            if label:
                declared.append((label, "meta"))
    fallbacks = ["utf-8", "cp1252"] if format_name == "html" else ["utf-8"]
    return declared, fallbacks


def decode(
    data: bytes, format_name: Format, http_charset: str | None = None
) -> tuple[str, str, list[Diagnostic]]:
    diagnostics: list[Diagnostic] = []
    declared, fallbacks = _candidates(data, format_name, http_charset)

    # The first declaration (BOM, then HTTP, then <meta>) that names an allowed
    # encoding is authoritative, as in the WHATWG encoding sniffing algorithm.
    # Invalid bytes under it are replaced and reported; they never demote the
    # page to the cp1252 fallback, which decodes nearly any byte silently.
    for label, origin in declared:
        name = (
            codecs.lookup(label).name if origin == "bom" else _canonical(label, origin)
        )
        if name is None:
            diagnostics.append(
                Diagnostic(
                    code="unknown_charset",
                    message=f"Skipped charset {label}"
                    if _ECHO_LABEL.fullmatch(label)
                    else "Skipped an invalid charset label",
                )
            )
            continue
        decoded = _decode_strict(data, name)
        if decoded is None:
            decoded = _decode_lossy(data, name)
            diagnostics.append(_replacement())
        return _normalize(decoded), name, diagnostics

    # Nothing valid was declared (H6): accept the first fallback that decodes
    # without loss, so UTF-8 is tried strictly before cp1252.
    resolved = [codecs.lookup(label).name for label in fallbacks]
    for name in resolved:
        decoded = _decode_strict(data, name)
        if decoded is not None:
            return _normalize(decoded), name, diagnostics

    # Every strict fallback failed, so pick the one that loses the fewest bytes,
    # preferring utf-8 on ties.
    best: tuple[int, str, str] | None = None
    for name in resolved:
        decoded = _decode_lossy(data, name)
        key = decoded.count("\ufffd")
        if best is None or key < best[0]:
            best = (key, decoded, name)
    assert best is not None, "Built-in fallback codec was unavailable"
    _, decoded, name = best
    if "\ufffd" in decoded:
        diagnostics.append(_replacement())
    return _normalize(decoded), name, diagnostics


def _replacement() -> Diagnostic:
    return Diagnostic(
        code="decode_replacement", message="Decoder replaced invalid bytes"
    )


_GB18030 = codecs.lookup("gb18030").name


def _gb_euro(error: UnicodeError, *, strict: bool) -> tuple[str, int]:
    """WHATWG gb18030 decoder: a lone 0x80 byte decodes to U+20AC."""
    if isinstance(error, UnicodeDecodeError) and error.object[error.start] == 0x80:
        return "\u20ac", error.start + 1
    if strict:
        raise error
    return "\ufffd", error.end


codecs.register_error(
    "evidence-atlas-gb18030-strict", lambda error: _gb_euro(error, strict=True)
)
codecs.register_error(
    "evidence-atlas-gb18030-replace", lambda error: _gb_euro(error, strict=False)
)


def _errors(name: str, mode: str) -> str:
    return f"evidence-atlas-gb18030-{mode}" if name == _GB18030 else mode


def _decode_strict(data: bytes, name: str) -> str | None:
    """Decode with ``name``, or ``None`` if any byte is invalid."""
    try:
        decoded = data.decode(name, errors=_errors(name, "strict"))
    except UnicodeError:
        return None
    # Strict UTF-8 refuses encoded surrogates, and ASCII text has none, so
    # only other decoders' output is scanned for them.
    if name == _UTF8 or decoded.isascii():
        return decoded
    return None if _SURROGATE.search(decoded) else decoded


def _decode_lossy(data: bytes, name: str) -> str:
    """Decode with ``name``, replacing invalid bytes (and surrogates) by U+FFFD."""
    decoded = data.decode(name, errors=_errors(name, "replace"))
    return _SURROGATE.sub("\ufffd", decoded)


def _normalize(decoded: str) -> str:
    if "\r" not in decoded:
        return decoded
    return decoded.replace("\r\n", "\n").replace("\r", "\n")
