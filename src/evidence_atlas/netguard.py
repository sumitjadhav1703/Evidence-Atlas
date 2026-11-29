"""Keep URL authority for TLS while allowing only public numeric dial addresses."""

import ipaddress
import socket

from aiohappyeyeballs import AddrInfoType
from aiohttp import TCPConnector, ThreadedResolver
from aiohttp.abc import AbstractResolver, ResolveResult
from yarl import URL

_MAX_URL_LENGTH = 8192
_DENIED_V4 = tuple(
    ipaddress.IPv4Network(value)
    # CGNAT, IETF protocol assignments and the deprecated 6to4 relay anycast.
    for value in ("100.64.0.0/10", "192.0.0.0/24", "192.88.99.0/24")
)
# Only native global unicast is eligible. Exclude transition and special-use
# ranges whose treatment differs across supported ipaddress versions.
_GLOBAL_UNICAST = ipaddress.IPv6Network("2000::/3")
_DENIED_V6 = tuple(
    ipaddress.IPv6Network(value) for value in ("2001::/23", "2002::/16", "3fff::/20")
)


class PolicyBlocked(RuntimeError):
    """The URL or destination is outside the permitted network policy."""


def _check_address(value: str) -> None:
    try:
        address = ipaddress.ip_address(value)
    except ValueError as exc:
        raise PolicyBlocked(
            "The dial destination must be a numeric IP address"
        ) from exc
    if isinstance(address, ipaddress.IPv4Address):
        allowed_range = not any(address in network for network in _DENIED_V4)
    else:
        allowed_range = (
            address.scope_id is None
            and address.ipv4_mapped is None
            and address in _GLOBAL_UNICAST
            and not any(address in network for network in _DENIED_V6)
        )
    if (
        not allowed_range
        or not address.is_global
        or address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_multicast
    ):
        raise PolicyBlocked("The destination is not a public unicast address")


def guard_url(
    value: str | URL, *, allow_http: bool = False, base: URL | None = None
) -> URL:
    """Validate each request target before handing it to the resolver."""
    text = str(value)
    if (
        not text
        or len(text) > _MAX_URL_LENGTH
        or text != text.strip()
        or any(ord(c) < 32 or ord(c) == 127 for c in text)
    ):
        raise PolicyBlocked("The request URL is empty, oversized, or malformed")
    try:
        url = URL(value)
        if base is not None and not url.scheme:
            url = base.join(url)
        host = url.raw_host
        port = url.port
    except ValueError as exc:
        raise PolicyBlocked("The request URL is malformed") from exc
    if url.scheme != "https" and not (allow_http and url.scheme == "http"):
        raise PolicyBlocked("HTTPS is required unless HTTP has been explicitly enabled")
    if not host or port is None or not 1 <= port <= 65535:
        raise PolicyBlocked("The request URL requires a host and a valid port")
    if url.raw_user is not None or url.raw_password is not None:
        raise PolicyBlocked("Credentials in URLs are forbidden")
    if "%" in host or host.rstrip(".").lower().split(".")[-1] == "localhost":
        raise PolicyBlocked("Scoped and local destinations are forbidden")
    try:
        numeric_address = ipaddress.ip_address(host)
    except ValueError:
        # Legacy numeric names are resolved by the OS or rejected by aiohttp.
        # Neither can reach a socket without passing the numeric address check.
        pass
    else:
        _check_address(str(numeric_address))
    target = url.with_fragment(None)
    if len(str(target)) > _MAX_URL_LENGTH:
        raise PolicyBlocked("The normalized request URL is oversized")
    return target


class GuardedResolver(AbstractResolver):
    """Return only eligible numeric addresses from the underlying resolution."""

    def __init__(self, resolver: AbstractResolver | None = None):
        self._resolver = resolver if resolver is not None else ThreadedResolver()

    async def resolve(
        self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_INET
    ) -> list[ResolveResult]:
        results = await self._resolver.resolve(host, port, family=family)
        eligible = []
        for result in results:
            try:
                _check_address(result["host"])
            except PolicyBlocked:
                continue
            eligible.append(result)
        if not eligible:
            raise PolicyBlocked("DNS returned no permitted public address")
        return eligible

    async def close(self) -> None:
        await self._resolver.close()


def guarded_socket(addr_info: AddrInfoType) -> socket.socket:
    """Check the actual chosen address before allocating a dial socket."""
    family, socktype, proto, _, address = addr_info
    if family not in (socket.AF_INET, socket.AF_INET6):
        raise PolicyBlocked("Only IPv4 and IPv6 sockets are permitted")
    if family == socket.AF_INET6 and len(address) == 4 and address[3]:
        raise PolicyBlocked("Scoped destinations are forbidden")
    # aiohappyeyeballs carries RuntimeError subclasses through parallel dials.
    _check_address(address[0])
    return socket.socket(family=family, type=socktype, proto=proto)


class _OwningConnector(TCPConnector):
    """Close the guarded resolver this module created along with the pool."""

    def __init__(self, *, owned: GuardedResolver, **kwargs) -> None:
        super().__init__(resolver=owned, **kwargs)
        self._owned_resolver = owned

    async def close(self, *args, **kwargs) -> None:
        try:
            await super().close(*args, **kwargs)
        finally:
            await self._owned_resolver.close()


def create_guarded_connector(resolver: GuardedResolver | None = None) -> TCPConnector:
    """Build the guarded pool. A caller-supplied resolver stays the caller's."""
    if resolver is None:
        return _OwningConnector(
            owned=GuardedResolver(),
            socket_factory=guarded_socket,
            ssl=True,
            use_dns_cache=False,
            force_close=True,
            limit=0,
        )
    return TCPConnector(
        resolver=resolver,
        socket_factory=guarded_socket,
        ssl=True,
        use_dns_cache=False,
        force_close=True,
        limit=0,
    )
