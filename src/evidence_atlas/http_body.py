"""Read HTTP bodies with independent wire and decoded byte bounds."""

import zlib
from collections.abc import AsyncIterator
from typing import Protocol

READ_CHUNK = 16 * 1024
ENCODINGS = frozenset({"identity", "gzip", "deflate"})
_WIRE_OVERHEAD = 64 * 1024
# Wire bytes kept so a raw-deflate retry can replay the body from its start.
_RAW_RETRY_PREFIX = 64 * 1024


class ContentStream(Protocol):
    def iter_chunked(self, size: int) -> AsyncIterator[bytes]: ...


async def read_payload(
    content: ContentStream, encoding: str, limit: int
) -> tuple[bytes, bool]:
    """Return the decoded body or its bounded prefix and a truncation flag."""
    data = bytearray()
    wire_remaining = limit + _WIRE_OVERHEAD
    window = 16 + zlib.MAX_WBITS if encoding == "gzip" else zlib.MAX_WBITS
    decoder = None if encoding == "identity" else zlib.decompressobj(window)
    raw_deflate_tried = False
    # Until the zlib decoder yields output, keep the wire bytes it consumed so a
    # raw retry restarts at byte 0 even when the header spans several chunks.
    replay: bytearray | None = bytearray() if encoding == "deflate" else None
    async for chunk in content.iter_chunked(READ_CHUNK):
        wire_capped = len(chunk) > wire_remaining
        if wire_capped:
            chunk = chunk[:wire_remaining]
        wire_remaining -= len(chunk)
        if decoder is None:
            data.extend(chunk[: limit + 1 - len(data)])
        if replay is not None:
            if data or len(replay) + len(chunk) > _RAW_RETRY_PREFIX:
                replay = None
            else:
                replay.extend(chunk)
        while decoder is not None and chunk:
            if decoder.eof:
                if encoding != "gzip":
                    raise zlib.error("Bytes follow the end of the deflate stream")
                # Browsers ignore NUL padding after a member, as gzip(1) does.
                chunk = chunk.lstrip(b"\0")
                if not chunk:
                    break
                # RFC 1952 permits one or more concatenated gzip members.
                decoder = zlib.decompressobj(window)
            try:
                data.extend(decoder.decompress(chunk, limit + 1 - len(data)))
            except zlib.error:
                # Some origins label a raw RFC 1951 stream as "deflate". Retry
                # once with a raw window if the zlib wrapper failed before any
                # output byte was produced (RFC 7230, section 4.2.2).
                if replay is not None and not data and not raw_deflate_tried:
                    raw_deflate_tried = True
                    decoder = zlib.decompressobj(-zlib.MAX_WBITS)
                    chunk, replay = bytes(replay), None
                    continue
                raise
            if len(data) > limit:
                break
            chunk = decoder.unused_data
        if len(data) > limit or wire_capped:
            del data[limit:]
            return bytes(data), True
    # An encoded body with no wire bytes at all is an empty payload.
    received = wire_remaining < limit + _WIRE_OVERHEAD
    if decoder is not None and received and not decoder.eof:
        raise zlib.error("The compressed stream ended before its checksum")
    return bytes(data), False
