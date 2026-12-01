"""Page canonical evidence with opaque cursors tied to a run and selector."""

import base64
import binascii
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from .anchors import anchor
from .errors import InputProblem
from .models import Evidence
from .pack import _read_capped, json_bytes
from .render import escape_boundary, escape_markdown, escape_pieces
from .storage import _inspect, directory_path

MAX_TOKENS = 4000

# Parsed packs kept by this process, most recently used last. Both bounds
# apply: a long-lived caller, such as an MCP server, holds at most this many
# packs and this many evidence.json bytes. A larger pack is not kept. A
# parsed pack takes about 2.2 times its file size in memory.
_CACHE_ENTRIES = 8
_CACHE_BYTES = 128 * 1024 * 1024
# A file read less than this long after its last change may change again
# without a visible stat change: FAT keeps modification times to 2 seconds,
# and other file systems round to a second. Such "racy" entries are hashed
# again on every hit, the rule Git applies to its index.
_RACY_NS = 2 * 10**9
_INVALID_CURSOR = "Invalid cursor or cursor belongs to different evidence or selector"
_CURSOR_ACTION = (
    "Pass the next_cursor from the same command, pack and selectors, "
    "or start again without --cursor."
)
# UTF-8 bytes json.dumps(ensure_ascii=False) writes for each ASCII character.
_ASCII_JSON_BYTES = tuple(
    len(json.dumps(chr(code), ensure_ascii=False)) - 2 for code in range(128)
)


class Entry(TypedDict):
    source_id: str
    block_id: str
    anchor: str
    text: str
    display_text: NotRequired[str]
    offset: int


class _Cached(NamedTuple):
    key: tuple
    read_ns: int
    size: int
    digest: str
    evidence: Evidence


_CACHE: "OrderedDict[Path, _Cached]" = OrderedDict()
_LOCK = threading.Lock()


def _now_ns() -> int:
    return time.time_ns()


# Whether st_ctime is a change time (POSIX) rather than a creation time.
_CHANGE_TIME = os.name == "posix"


def _stat_key(info: os.stat_result) -> tuple:
    # On Windows st_ctime is the creation time, so it adds nothing there.
    change = info.st_ctime_ns if _CHANGE_TIME else 0
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, change)


def _settled(info: os.stat_result, read_ns: int) -> bool:
    """True when a change after ``read_ns`` must alter the stat key.

    Without a change time (Windows), an in-place rewrite that restores the
    modification time keeps the key, so no entry counts as settled there and
    every hit re-hashes the bytes before reusing the parse.
    """
    if not _CHANGE_TIME:
        return False
    changed = max(info.st_mtime_ns, info.st_ctime_ns)
    return read_ns - changed > _RACY_NS


def _cached(path: Path, key: tuple) -> _Cached | None:
    with _LOCK:
        entry = _CACHE.get(path)
        if entry is None or entry.key != key:
            _CACHE.pop(path, None)
            return None
        _CACHE.move_to_end(path)
        return entry


def _remember(path: Path, entry: _Cached | None) -> None:
    """Store ``entry`` for ``path``, or forget ``path`` when it is None."""
    with _LOCK:
        _CACHE.pop(path, None)
        if entry is None or entry.size > _CACHE_BYTES:
            return
        _CACHE[path] = entry
        while (
            len(_CACHE) > _CACHE_ENTRIES
            or sum(item.size for item in _CACHE.values()) > _CACHE_BYTES
        ):
            _CACHE.popitem(last=False)


def _load(run: Path) -> tuple[Evidence, str]:
    """The validated evidence of ``run`` and the SHA-256 of its bytes.

    The run folder and evidence.json pass the same link and file checks as
    ``pack.load`` on every call. A cached pack is reused while the file's
    stat key is unchanged; a racy entry is reused only when its bytes still
    hash the same. Only evidence that passed validation is cached.
    """
    run = directory_path(run)
    path = run / "evidence.json"
    info = _inspect(path, directory=False)
    if info is None:
        _remember(path, None)
        raise ValueError(f"Evidence pack has no evidence.json: {run}")
    key = _stat_key(info)
    cached = _cached(path, key)
    if cached is not None and _settled(info, cached.read_ns):
        return cached.evidence, cached.digest
    read_ns = _now_ns()
    data = _read_capped(path)
    digest = hashlib.sha256(data).hexdigest()
    if cached is not None and cached.digest == digest:
        evidence = cached.evidence
    else:
        _remember(path, None)
        evidence = Evidence.model_validate_json(data)
    # Keep the bytes only if the file still has the stat key read before.
    after = _inspect(path, directory=False)
    if after is not None and _stat_key(after) == key:
        _remember(path, _Cached(key, read_ns, len(data), digest, evidence))
    else:
        _remember(path, None)
    return evidence, digest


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
    raise _cursor_problem(_INVALID_CURSOR)


def _cursor_problem(message: str) -> InputProblem:
    return InputProblem("INVALID_CURSOR", message, _CURSOR_ACTION)


def _json_size(text: str) -> int:
    """len(json_bytes(text, pretty=False)) - 2, one pass, no serialization."""
    return sum(
        _ASCII_JSON_BYTES[code] if (code := ord(char)) < 128 else len(char.encode())
        for char in text
    )


def _raw_pieces(text: str, start: int) -> Iterator[tuple[int, str]]:
    for index in range(start, len(text)):
        yield index + 1, text[index]


def _display_pieces(text: str, start: int) -> Iterator[tuple[int, str, str]]:
    """``(end, raw, escaped)``: each escape piece with the source text it covers."""
    position = start
    for end, piece in escape_pieces(text, start):
        yield end, text[position:end], piece
        position = end


def _too_small(max_tokens: int, needed: int) -> InputProblem:
    needed = max(needed, 2)
    if needed > MAX_TOKENS:
        advice = f"No budget up to {MAX_TOKENS} fits the next entry."
    else:
        advice = f"Use --max-tokens {needed} or more."
    return InputProblem(
        "TOKEN_BUDGET_TOO_SMALL",
        f"Token budget is too small for one evidence entry. {advice}",
        "Rerun the same command with a larger --max-tokens; the cursor stays valid.",
        details={"max_tokens": max_tokens, "minimum": needed},
    )


def read_page(
    run: Path,
    source_id: str | None,
    block_id: str | None,
    max_tokens: int,
    cursor: str | None,
    *,
    escaped: bool,
    display: bool = False,
) -> dict:
    """One page of entries whose compact JSON fits in ``max_tokens`` bytes.

    Escaped text is cut from one escape of the whole block, between pieces
    from ``escape_pieces``, so pages join to ``escape_markdown(block.text)``
    and no page holds part of an escapable token. Offsets and cursors count
    source characters in both modes.

    With ``display``, pages are cut like escaped pages, ``text`` holds the
    raw source text and ``display_text`` its escaped form, and both count
    toward the budget. Display and escaped pages share cursors.
    """
    cut_escaped = escaped or display
    evidence, digest = _load(run)
    sources = [
        source
        for source in evidence.sources
        if source_id is None or source.id == source_id
    ]
    if source_id is not None and not sources:
        raise InputProblem(
            "UNKNOWN_SOURCE",
            f"Unknown source: {source_id}",
            "Use a source ID listed in INDEX.md or MANIFEST.json.",
            details={"source": source_id},
        )
    flagged = {source.id for source in sources if source.injection_suspected}
    blocks = [
        (source.id, block.id, block.text)
        for source in sources
        for block in source.blocks
        if block_id is None or block.id == block_id
    ]
    if block_id is not None and not blocks:
        raise InputProblem(
            "UNKNOWN_BLOCK",
            f"Unknown block: {block_id}",
            "Use a block ID from the anchors that eatlas read prints.",
            details={"block": block_id},
        )
    scope = [digest, source_id, block_id, "escaped" if cut_escaped else "raw"]
    index, offset = (0, 0)
    if cursor is not None:
        index, offset = _decode_cursor(cursor, scope)
        if index >= len(blocks) or offset >= max(1, len(blocks[index][2])):
            raise _cursor_problem("Cursor position is outside the evidence")
        if cut_escaped and not escape_boundary(blocks[index][2], offset):
            raise _cursor_problem(_INVALID_CURSOR)

    entries: list[Entry] = []
    total = 2
    needed = 0
    while index < len(blocks):
        current_source, current_block, text = blocks[index]
        separator = bool(entries)
        available = max_tokens - total - separator
        entry: Entry = {
            "source_id": current_source,
            "block_id": current_block,
            "anchor": anchor(current_source, current_block),
            "text": "",
        }  # type: ignore[typeddict-item]
        if display:
            entry["display_text"] = ""
        entry["offset"] = offset
        end = len(text)
        # Fast path: every character costs at least one byte, so only a rest
        # this short can fit. One serialization prices the whole entry.
        if end - offset <= available:
            if not cut_escaped:
                entry["text"] = text[offset:]
            else:
                shown = (
                    escape_markdown(text)
                    if offset == 0
                    else "".join(p for _, p in escape_pieces(text, offset))
                )
                if display:
                    entry["text"] = text[offset:]
                    entry["display_text"] = shown
                else:
                    entry["text"] = shown
            cost = len(json_bytes(entry, pretty=False))
            fits = cost <= available
            if not fits:
                base = cost - _json_size(entry["text"])
                if display:
                    base -= _json_size(entry["display_text"])
        else:
            fits = False
            base = len(json_bytes(entry, pretty=False))
        if not fits:
            # Split block: add whole pieces while they fit, one pass.
            room, used, end, parts, next_size = available - base, 0, offset, [], 0
            if display:
                raw_parts = []
                for piece_end, raw, piece in _display_pieces(text, offset):
                    size = _json_size(raw) + _json_size(piece)
                    if used + size > room:
                        next_size = size
                        break
                    used += size
                    end = piece_end
                    raw_parts.append(raw)
                    parts.append(piece)
                entry["text"] = "".join(raw_parts)
                entry["display_text"] = "".join(parts)
            else:
                pieces = (
                    escape_pieces(text, offset)
                    if escaped
                    else _raw_pieces(text, offset)
                )
                for piece_end, piece in pieces:
                    size = _json_size(piece)
                    if used + size > room:
                        next_size = size
                        break
                    used += size
                    end = piece_end
                    parts.append(piece)
                entry["text"] = "".join(parts)
            cost = base + used
            if cost > available or (text and end == offset):
                if not entries:
                    needed = 2 + base + next_size
                break
        total += cost + separator
        entries.append(entry)
        offset = end
        if offset < len(text):
            break
        index += 1
        offset = 0

    if total > max_tokens or (index < len(blocks) and not entries):
        raise _too_small(max_tokens, needed)
    next_cursor = _encode_cursor(scope, index, offset) if index < len(blocks) else None
    suspected = list(
        dict.fromkeys(
            entry["source_id"] for entry in entries if entry["source_id"] in flagged
        )
    )
    return {
        "untrusted": True,
        "injection_suspected": bool(suspected),
        "suspected_sources": suspected,
        "entries": entries,
        "next_cursor": next_cursor,
        "tokens_est": total,
        "token_estimate_method": "conservative UTF-8 bytes",
        "token_estimate_scope": "entries",
    }
