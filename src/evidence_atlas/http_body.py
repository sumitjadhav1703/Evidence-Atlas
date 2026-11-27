"""Read HTTP bodies with independent wire and decoded byte bounds."""

import zlib
from collections.abc import AsyncIterator
from typing import Protocol

READ_CHUNK = 16 * 1024
ENCODINGS = frozenset({"identity", "gzip", "deflate"})
_WIRE_OVERHEAD = 64 * 1024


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
    async for chunk in content.iter_chunked(READ_CHUNK):
        wire_capped = len(chunk) > wire_remaining
        if wire_capped:
            chunk = chunk[:wire_remaining]
        wire_remaining -= len(chunk)
        if decoder is None:
            data.extend(chunk[: limit + 1 - len(data)])
        while decoder is not None and chunk:
            if decoder.eof:
                if encoding != "gzip":
                    raise zlib.error("Bytes follow the end of the deflate stream")
                # RFC 1952 permits one or more concatenated gzip members.
                decoder = zlib.decompressobj(window)
            data.extend(decoder.decompress(chunk, limit + 1 - len(data)))
            if len(data) > limit:
                break
            chunk = decoder.unused_data
        if len(data) > limit or wire_capped:
            del data[limit:]
            return bytes(data), True
    if decoder is not None and not decoder.eof:
        raise zlib.error("The compressed stream ended before its checksum")
    return bytes(data), False
