"""Page canonical evidence with opaque cursors tied to a run and selector."""

import base64
import binascii
import hashlib
import json
from pathlib import Path
from typing import TypedDict

from .anchors import anchor
from .pack import json_bytes, load
from .render import escape_markdown

MAX_TOKENS = 4000


class Entry(TypedDict):
    source_id: str
    block_id: str
    anchor: str
    text: str
    offset: int


def _encode_cursor(scope: list[str | None], index: int, offset: int) -> str:
    return base64.urlsafe_b64encode(
        json_bytes([scope, index, offset], pretty=False)
    ).decode()


def _decode_cursor(cursor: str, scope: list[str | None]) -> tuple[int, int]:
    try:
        if len(cursor) > 256:
            raise ValueError
        prior_scope, index, offset = json.loads(
            base64.b64decode(cursor, altchars=b"-_", validate=True)
        )
        if (
            prior_scope == scope
            and type(index) is int
            and type(offset) is int
            and index >= 0
            and offset >= 0
        ):
            return index, offset
    except (ValueError, TypeError, binascii.Error):
        pass
    raise ValueError(
        "Invalid cursor or cursor belongs to different evidence or selector"
    )


def read_page(
    run: Path,
    source_id: str | None,
    block_id: str | None,
    max_tokens: int,
    cursor: str | None,
    *,
    escaped: bool,
) -> dict:
    _, evidence, data = load(run)
    sources = [
        source
        for source in evidence.sources
        if source_id is None or source.id == source_id
    ]
    if source_id is not None and not sources:
        raise ValueError(f"Unknown source: {source_id}")
    blocks = [
        (source.id, block.id, block.text)
        for source in sources
        for block in source.blocks
        if block_id is None or block.id == block_id
    ]
    if block_id is not None and not blocks:
        raise ValueError(f"Unknown block: {block_id}")
    scope = [
        hashlib.sha256(data).hexdigest(),
        source_id,
        block_id,
        "escaped" if escaped else "raw",
    ]
    index, offset = (0, 0)
    if cursor is not None:
        index, offset = _decode_cursor(cursor, scope)
        if index >= len(blocks) or offset >= max(1, len(blocks[index][2])):
            raise ValueError("Cursor position is outside the evidence")

    entries: list[Entry] = []
    total = 2
    while index < len(blocks):
        current_source, current_block, text = blocks[index]
        entry: Entry = {
            "source_id": current_source,
            "block_id": current_block,
            "anchor": anchor(current_source, current_block),
            "text": "",
            "offset": offset,
        }
        separator = bool(entries)
        available = max_tokens - total - separator
        low, high = 0, min(len(text) - offset, available)
        while low < high:
            size = (low + high + 1) // 2
            candidate = text[offset : offset + size]
            entry["text"] = escape_markdown(candidate) if escaped else candidate
            if len(json_bytes(entry, pretty=False)) <= available:
                low = size
            else:
                high = size - 1
        piece = text[offset : offset + low]
        entry["text"] = escape_markdown(piece) if escaped else piece
        cost = len(json_bytes(entry, pretty=False))
        if cost > available or (text and low == 0):
            break
        total += cost + separator
        entries.append(entry)
        offset += low
        if offset < len(text):
            break
        index += 1
        offset = 0

    if total > max_tokens or (index < len(blocks) and not entries):
        raise ValueError("Token budget is too small for one evidence entry")
    next_cursor = _encode_cursor(scope, index, offset) if index < len(blocks) else None
    return {
        "untrusted": True,
        "entries": entries,
        "next_cursor": next_cursor,
        "tokens_est": total,
        "token_estimate_method": "conservative UTF-8 bytes",
        "token_estimate_scope": "entries",
    }
