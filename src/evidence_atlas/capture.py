"""Turn bounded input bytes into a canonical captured source."""

import hashlib
import os
import re
from datetime import UTC, datetime

from .anchors import injection_text, text_sha256
from .decode import Format, decode
from .models import Block, Diagnostic, Source

PARSER_VERSION = "3"
CAP_DIAGNOSTICS = frozenset({"parser_limit", "table_layout_capped"})
_BLANK_LINE = re.compile(r"\n[^\S\n]*\n+")
_LONE_SURROGATES = re.compile("[\ud800-\udfff]")


def captured_at() -> str:
    value = os.environ.get("EATLAS_FIXED_CLOCK")
    if value is None:
        stamp = datetime.now(UTC)
    else:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError("EATLAS_FIXED_CLOCK must include a timezone")
    return stamp.astimezone(UTC).isoformat().replace("+00:00", "Z")


def capture_source(
    data: bytes,
    format_name: Format,
    *,
    source_id: str,
    title: str,
    fetched_at: str,
    capped: bool = False,
    high_recall: bool = False,
    requested_url: str | None = None,
    final_url: str | None = None,
    http_status: int | None = None,
    content_type: str | None = None,
    http_charset: str | None = None,
) -> Source:
    # A file name that is not UTF-8 arrives with lone surrogates; JSON needs text.
    title = _LONE_SURROGATES.sub("\ufffd", title)
    decoded, charset, diagnostics = decode(data, format_name, http_charset)
    links = []
    excluded = 0
    if format_name == "html":
        from .html_capture import extract_html

        document_title, blocks, links, additional, excluded, injection = extract_html(
            decoded,
            final_url or requested_url,
            high_recall=high_recall,
        )
        title = document_title or title
        diagnostics.extend(additional)
    else:
        paragraphs = (paragraph.strip() for paragraph in _BLANK_LINE.split(decoded))
        blocks = [
            Block(
                id=f"B{index}",
                type="paragraph",
                text=paragraph,
                normalized_text_sha256=text_sha256(paragraph),
            )
            for index, paragraph in enumerate(filter(None, paragraphs), 1)
        ]
        injection = any(injection_text(block.text) for block in blocks)
    # Detect injection phrases that straddle a block boundary (e.g. a payload
    # split across two paragraphs) by also scanning the joined block text.
    if not injection and blocks:
        injection = injection_text("\n".join(block.text for block in blocks))
    if capped:
        diagnostics.append(
            Diagnostic(
                code="size_capped",
                message="Retained and hashed a bounded input prefix",
                count=len(data),
            )
        )
    limited = capped or any(item.code in CAP_DIAGNOSTICS for item in diagnostics)
    outcome = "size_capped" if limited else ("ok" if blocks else "empty")
    return Source(
        id=source_id,
        title=title,
        requested_url=requested_url,
        final_url=final_url,
        fetched_at=fetched_at,
        http_status=http_status,
        content_type=content_type
        or ("text/html" if format_name == "html" else "text/plain"),
        charset=charset,
        parser_version=PARSER_VERSION,
        sha256_raw=hashlib.sha256(data).hexdigest(),
        outcome=outcome,
        bytes_kept=len(data),
        diagnostics=diagnostics,
        excluded_blocks=excluded,
        injection_suspected=injection or injection_text(title),
        links=links,
        text_sha256=text_sha256("\n".join(block.text for block in blocks)),
        blocks=blocks,
    )
