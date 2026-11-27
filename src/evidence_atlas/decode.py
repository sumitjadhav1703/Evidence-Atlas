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
_CHARSET = re.compile(r"""(?i)\bcharset\s*=\s*["']?([\w.-]+)""")
_META = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_NON_META = re.compile(
    r"<!--.*?(?:-->|\Z)|<(script|style)\b[^>]*>.*?(?:</\1\s*>|\Z)",
    re.DOTALL | re.IGNORECASE,
)
_NONPORTABLE_CODECS = {"unicode-escape", "raw-unicode-escape", "mbcs", "oem"}
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def decode(
    data: bytes, format_name: Format, http_charset: str | None = None
) -> tuple[str, str, list[Diagnostic]]:
    diagnostics: list[Diagnostic] = []
    declared = [encoding for prefix, encoding in _BOMS if data.startswith(prefix)]
    if http_charset:
        declared.append(http_charset)
    if format_name == "html":
        head = _NON_META.sub("", data[:1024].decode("ascii", errors="replace"))
        for meta in _META.finditer(head):
            match = _CHARSET.search(meta[0])
            if match:
                declared.append(match[1])
    declared.append("cp1252" if format_name == "html" else "utf-8")

    for encoding in declared:
        try:
            name = codecs.lookup(encoding).name
            if name in _NONPORTABLE_CODECS:
                raise LookupError(name)
            if name in {"utf-16", "utf-32"} and not any(
                name == bom_encoding and data.startswith(prefix)
                for prefix, bom_encoding in _BOMS
            ):
                raise LookupError(name)
            decoded = data.decode(name, errors="replace")
            if _SURROGATE.search(decoded):
                raise UnicodeError("Decoder returned a surrogate code point")
        except (LookupError, UnicodeError):
            diagnostics.append(
                Diagnostic(
                    code="unknown_charset", message=f"Skipped charset {encoding}"
                )
            )
            continue
        if "\ufffd" in decoded:
            try:
                data.decode(name, errors="strict")
            except UnicodeError:
                diagnostics.append(
                    Diagnostic(
                        code="decode_replacement",
                        message="Decoder replaced invalid bytes",
                    )
                )
        return decoded.replace("\r\n", "\n").replace("\r", "\n"), name, diagnostics
    raise AssertionError("Built-in fallback codec was unavailable")
