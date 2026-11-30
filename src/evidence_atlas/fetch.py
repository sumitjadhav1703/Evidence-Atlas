"""Bounded, robots-aware page transport for one research run."""

import asyncio
import random
import ssl
import time
import zlib
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field, replace
from datetime import UTC
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Protocol, Self

import aiohttp
from multidict import CIMultiDict
from yarl import URL

from .http_body import ENCODINGS, READ_CHUNK, ContentStream, read_payload
from .models import Outcome
from .netguard import (
    GuardedResolver,
    PolicyBlocked,
    create_guarded_connector,
    guard_url,
)
from .robots import PRODUCT_TOKEN, ROBOTS_LIMIT, ROBOTS_PATH, RobotsRules, parse_robots

USER_AGENT = f"{PRODUCT_TOKEN}/0.1 (+https://github.com/sumitjadhav1703/evidence-atlas)"
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 5
_PAGE_TYPES = frozenset(
    {"text/html", "application/xhtml+xml", "text/plain", "text/markdown"}
)
_TIME_EXPIRED = "The run deadline elapsed"
_RETRY_EXCEEDS_DEADLINE = "Retry-After exceeds the run deadline"
_BACKOFF_EXCEEDS_DEADLINE = "A retry would exceed the run deadline"
_CIRCUIT_OPEN = "The origin circuit breaker is open after repeated temporary failures"
_OUTSIDE_SCOPE = "The page URL is outside the crawl scope"
# Retries: at most three attempts per hop, with exponential backoff and jitter.
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_ATTEMPTS = 3
_BACKOFF_BASE = 0.5
_BACKOFF_CAP = 8.0
# Per-origin circuit breaker: open after three consecutive temporary failures.
_BREAKER_THRESHOLD = 3
_BREAKER_OPEN_SECONDS = 15.0
# A temporary robots.txt failure is retried after this many seconds.
_ROBOTS_FAILURE_TTL = 10.0


class _Deferred(TimeoutError):
    """Stop this fetch now and report it as deferred with ``reason``."""

    reason = _TIME_EXPIRED


class _RetryAfterPending(_Deferred):
    reason = _RETRY_EXCEEDS_DEADLINE


class _BackoffPastDeadline(_Deferred):
    reason = _BACKOFF_EXCEEDS_DEADLINE


class _CircuitOpen(_Deferred):
    reason = _CIRCUIT_OPEN


class Response(Protocol):
    @property
    def status(self) -> int: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def content(self) -> ContentStream: ...


Request = Callable[[URL], AbstractAsyncContextManager[Response]]


@dataclass(frozen=True, slots=True)
class FetchLimits:
    max_requests: int = 6
    per_origin: int = 2
    deadline_seconds: float = 120
    max_bytes: int = 5_000_000

    def __post_init__(self) -> None:
        for name, ceiling in (
            ("max_requests", 6),
            ("per_origin", 2),
            ("max_bytes", 5_000_000),
        ):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError(f"{name} must be an integer from 1 to {ceiling}")
        if (
            type(self.deadline_seconds) not in (int, float)
            or not 0 < self.deadline_seconds <= 240
        ):
            raise ValueError(
                "deadline_seconds must be greater than zero and at most 240"
            )


_DEFAULT_LIMITS = FetchLimits()


@dataclass(frozen=True, slots=True)
class FetchResult:
    outcome: Outcome
    requested_url: str
    final_url: str | None = None
    status: int | None = None
    content_type: str | None = None
    charset: str | None = None
    data: bytes = b""
    reason: str = ""
    redirect_chain: tuple[str, ...] = ()


PageScope = Callable[[URL], bool]
RedirectLookup = Callable[[URL], FetchResult | None]


@dataclass(slots=True)
class _Origin:
    requests: asyncio.Semaphore
    robots_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    rules: RobotsRules | None = None
    robots_failure: tuple[Outcome, str] | None = None
    # Monotonic time at which a temporary robots failure expires (None: never).
    robots_failure_until: float | None = None
    retry_at: float = 0
    # Circuit breaker: consecutive temporary failures, the end of the open
    # period, and whether the single half-open probe is in flight.
    failures: int = 0
    open_until: float = 0
    probing: bool = False


@dataclass(frozen=True, slots=True)
class _Reply:
    status: int
    location: str | None
    retry_after: str | None
    content_type: str | None
    charset: str | None
    data: bytes = b""
    capped: bool = False
    unsupported_encoding: bool = False


# A reply and the monotonic time its Retry-After ends, if it sent one.
_Hop = tuple[_Reply, float | None]


@dataclass(slots=True)
class _PageExchange:
    task: asyncio.Task[_Hop]
    waiters: int = 0


def _transient_error(error: BaseException) -> bool:
    """Whether a transport error is worth retrying on the same origin.

    Destination-policy refusals, TLS and certificate failures, malformed URLs
    and body decoding errors are never retried, even when aiohttp wraps them.
    """
    if not isinstance(
        error,
        (
            aiohttp.ServerTimeoutError,
            aiohttp.ClientConnectionError,
            aiohttp.ClientPayloadError,
        ),
    ):
        return False
    if isinstance(error, (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch)):
        return False
    seen: set[int] = set()
    cause: BaseException | None = error
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, (PolicyBlocked, ssl.SSLError, ssl.CertificateError)):
            return False
        os_error = getattr(cause, "os_error", None)
        if isinstance(os_error, (PolicyBlocked, ssl.SSLError)):
            return False
        cause = cause.__cause__ or cause.__context__
    return True


def _retry_delay(value: str | None, wall_time: float) -> float | None:
    if value is None:
        return None
    value = value.strip()
    if value.isascii() and value.isdigit():
        digits = value.lstrip("0") or "0"
        return float(digits) if len(digits) <= 9 else float("inf")
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0, date.timestamp() - wall_time)
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _content_type(value: str | None) -> tuple[str | None, str | None]:
    if not value:
        return None, None
    message = Message()
    message["Content-Type"] = value
    return value.partition(";")[0].strip().lower(), message.get_content_charset()


class Fetcher:
    """Use one context for all requests and the single deadline of a run."""

    def __init__(
        self,
        *,
        limits: FetchLimits = _DEFAULT_LIMITS,
        allow_http: bool = False,
        request: Request | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        jitter: Callable[[], float] = random.random,
        share_page_replies: bool = False,
        canonicalize_page: Callable[[URL], URL] | None = None,
    ) -> None:
        self.limits = limits
        self.allow_http = allow_http
        self._request_override = request
        self._monotonic = monotonic
        self._wall_clock = wall_clock
        self._sleep = sleep
        self._jitter = jitter
        self._deadline: float | None = None
        self._session: aiohttp.ClientSession | None = None
        self._resolver: GuardedResolver | None = None
        self._origins: dict[tuple[str, str, int | None], _Origin] = {}
        self._requests = asyncio.Semaphore(limits.max_requests)
        self._share_page_replies = share_page_replies
        self._canonicalize_page = canonicalize_page
        self._page_exchanges: dict[URL, _PageExchange] = {}
        self._recent_replies: OrderedDict[URL, _Hop] = OrderedDict()

    async def __aenter__(self) -> Self:
        if self._deadline is not None:
            raise RuntimeError("Fetcher is already active")
        self._origins.clear()
        self._requests = asyncio.Semaphore(self.limits.max_requests)
        if self._request_override is None:
            self._resolver = GuardedResolver()
            self._session = aiohttp.ClientSession(
                connector=create_guarded_connector(self._resolver),
                cookie_jar=aiohttp.DummyCookieJar(),
                trust_env=False,
                auto_decompress=False,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"},
                read_bufsize=READ_CHUNK,
                timeout=aiohttp.ClientTimeout(
                    total=None, connect=15, sock_connect=10, sock_read=20
                ),
            )
            # aiohttp 3.14.5 has no public toggle for its persistent-connection
            # retry. Force-close is set and this run accounts for retries here.
            self._session._retry_connection = False
        self._deadline = self._monotonic() + self.limits.deadline_seconds
        return self

    async def __aexit__(self, *_exc: object) -> None:
        self._deadline = None
        try:
            if self._session is not None:
                await self._session.close()
        finally:
            if self._resolver is not None:
                await self._resolver.close()
            self._session = None
            self._resolver = None
            self._origins.clear()
            self._recent_replies.clear()

    def _remaining(self) -> float:
        if self._deadline is None:
            raise RuntimeError("Use Fetcher as an async context manager")
        remaining = self._deadline - self._monotonic()
        if remaining <= 0:
            raise TimeoutError
        return remaining

    def _origin(self, url: URL) -> _Origin:
        key = (url.scheme, (url.raw_host or "").rstrip(".").lower(), url.port)
        origin = self._origins.get(key)
        if origin is None:
            origin = self._origins[key] = _Origin(
                asyncio.Semaphore(self.limits.per_origin)
            )
        return origin

    async def fetch(
        self,
        url: str,
        *,
        page_scope: PageScope | None = None,
        redirect_lookup: RedirectLookup | None = None,
    ) -> FetchResult:
        """Fetch a page, optionally admitting targets and reusing completed redirects."""
        try:
            target = guard_url(url, allow_http=self.allow_http)
            if self._canonicalize_page is not None:
                target = guard_url(
                    self._canonicalize_page(target), allow_http=self.allow_http
                )
        except PolicyBlocked as exc:
            return FetchResult("blocked_policy", url, reason=str(exc))
        if page_scope is not None and not page_scope(target):
            return FetchResult(
                "blocked_policy", url, str(target), reason=_OUTSIDE_SCOPE
            )
        try:
            async with asyncio.timeout(self._remaining()):
                result = await self._follow(
                    target,
                    robots=False,
                    page_scope=page_scope,
                    redirect_lookup=redirect_lookup,
                )
                self._remaining()
        except _Deferred as exc:
            return FetchResult("deferred", url, str(target), reason=exc.reason)
        except TimeoutError:
            return FetchResult("deferred", url, str(target), reason=_TIME_EXPIRED)
        return replace(result, requested_url=url)

    async def _attempt(self, url: URL, *, robots: bool) -> _Reply:
        origin = self._origin(url)
        # An open origin fails fast, before it can queue for any slot.
        self._admit(origin)
        # Never occupy a global slot while queued behind the same origin.
        async with origin.requests:
            while True:
                until = origin.retry_at
                delay = until - self._monotonic()
                if delay > 0:
                    if delay >= self._remaining():
                        raise _RetryAfterPending
                    await self._wait_cooldown(origin, until, delay)
                self._admit(origin)
                async with self._requests:
                    if origin.retry_at > self._monotonic():
                        continue
                    self._remaining()
                    # No await separates the claim from the exchange, so only
                    # one half-open probe can be in flight per origin.
                    probe = self._admit(origin, claim=True)
                    return await self._probed_exchange(origin, url, probe, robots)

    async def _probed_exchange(
        self, origin: _Origin, url: URL, probe: bool, robots: bool
    ) -> _Reply:
        try:
            reply = await self._exchange(url, robots=robots)
        except BaseException as exc:
            if _transient_error(exc):
                self._record_failure(origin)
            raise
        else:
            if self._is_unavailable(reply.status):
                self._record_failure(origin)
            else:
                origin.failures = 0
            return reply
        finally:
            if probe:
                origin.probing = False

    def _admit(self, origin: _Origin, *, claim: bool = False) -> bool:
        """Raise when the origin breaker is open; return True for a probe."""
        if origin.failures < _BREAKER_THRESHOLD:
            return False
        if origin.probing or self._monotonic() < origin.open_until:
            raise _CircuitOpen
        if claim:
            origin.probing = True
        return claim

    def _record_failure(self, origin: _Origin) -> None:
        origin.failures += 1
        if origin.failures >= _BREAKER_THRESHOLD:
            origin.open_until = self._monotonic() + _BREAKER_OPEN_SECONDS

    @classmethod
    def _should_retry(cls, status: int, delay: float | None) -> bool:
        # Other 5xx replies are retried only with a usable Retry-After.
        return status in _RETRY_STATUSES or (
            cls._is_unavailable(status) and delay is not None
        )

    def _backoff(self, attempt: int) -> float:
        # Exponential backoff with jitter in [cap / 2, cap] (audit F-05).
        cap = min(_BACKOFF_CAP, _BACKOFF_BASE * 2**attempt)
        return cap * (0.5 + 0.5 * self._jitter())

    async def _attempt_with_retry(self, url: URL, *, robots: bool) -> _Hop:
        origin = self._origin(url)
        attempt = 0
        while True:
            try:
                reply = await self._attempt(url, robots=robots)
            except Exception as exc:
                if not _transient_error(exc) or attempt + 1 >= _MAX_ATTEMPTS:
                    raise
                wait = self._backoff(attempt)
                if wait >= self._remaining():
                    raise _BackoffPastDeadline from exc
                attempt += 1
                await self._sleep(wait)
                continue
            delay = _retry_delay(reply.retry_after, self._wall_clock())
            until = None
            if delay is not None:
                until = self._monotonic() + delay
            if not self._should_retry(reply.status, delay):
                return reply, until
            if delay is not None:
                # Every request to this origin honors the Retry-After.
                until = self._cooldown(origin, delay)
            if attempt + 1 >= _MAX_ATTEMPTS:
                return reply, until
            wait = max(self._backoff(attempt), delay or 0)
            if wait >= self._remaining():
                return reply, until
            attempt += 1
            await self._wait_cooldown(origin, until, wait)

    async def _page_reply(self, url: URL, *, robots: bool) -> _Hop:
        if robots or not self._share_page_replies:
            return await self._attempt_with_retry(url, robots=robots)
        if cached := self._recent_replies.get(url):
            self._recent_replies.move_to_end(url)
            return cached
        exchange = self._page_exchanges.get(url)
        if exchange is None:
            # Share one hop. Each caller still applies its own redirect policy.
            task = asyncio.create_task(self._attempt_with_retry(url, robots=False))
            exchange = self._page_exchanges[url] = _PageExchange(task)
        exchange.waiters += 1
        try:
            reply = await asyncio.shield(exchange.task)
            # Bridge the interval between network completion and durable
            # parsing. Temporary failures are not kept, so a later fetch asks
            # the origin again (audit M2).
            if not self._is_unavailable(reply[0].status):
                self._recent_replies[url] = reply
                self._recent_replies.move_to_end(url)
                if len(self._recent_replies) > self.limits.max_requests:
                    self._recent_replies.popitem(last=False)
            return reply
        finally:
            exchange.waiters -= 1
            if exchange.waiters == 0:
                del self._page_exchanges[url]
                if not exchange.task.done():
                    exchange.task.cancel()
                await asyncio.gather(exchange.task, return_exceptions=True)

    async def _exchange(self, url: URL, *, robots: bool) -> _Reply:
        if self._request_override is not None:
            request = self._request_override(url)
        else:
            assert self._session is not None
            request = self._session.get(url, allow_redirects=False, proxy=None)
        async with request as response:
            headers = CIMultiDict(response.headers)
            content_type, charset = _content_type(headers.get("Content-Type"))
            reply = _Reply(
                response.status,
                headers.get("Location"),
                headers.get("Retry-After"),
                content_type,
                charset,
            )
            if not 200 <= reply.status < 300 or reply.status in {204, 205, 206}:
                return reply
            if not robots and content_type not in _PAGE_TYPES:
                return reply
            encoding = (
                ",".join(headers.getall("Content-Encoding", ())).lower().strip()
                or "identity"
            )
            # Normalize the legacy aliases before validating (RFC 7230, 4.2.2).
            encoding = {"x-gzip": "gzip", "x-deflate": "deflate"}.get(
                encoding, encoding
            )
            if encoding not in ENCODINGS:
                return replace(reply, unsupported_encoding=True)
            limit = ROBOTS_LIMIT if robots else self.limits.max_bytes
            data, capped = await read_payload(response.content, encoding, limit)
            return replace(reply, data=data, capped=capped)

    async def _rules_for(self, url: URL) -> tuple[Outcome, str] | None:
        if url.raw_path == ROBOTS_PATH:
            return None
        origin = self._origin(url)
        async with origin.robots_lock:
            expires = origin.robots_failure_until
            if expires is not None and self._monotonic() >= expires:
                origin.robots_failure = origin.robots_failure_until = None
            if origin.rules is None and origin.robots_failure is None:
                response = await self._follow(
                    url.origin().with_path(ROBOTS_PATH), robots=True
                )
                status = response.status
                if status in {401, 403}:
                    origin.robots_failure = (
                        "blocked_robots",
                        f"robots.txt returned HTTP {status}",
                    )
                elif status is not None and 400 <= status < 500 and status != 429:
                    # RFC 9309 section 2.3.1.3: an unavailable robots.txt
                    # (client error) places no restriction. Access errors
                    # (401, 403) stay blocked and 429 stays deferred.
                    origin.rules = RobotsRules()
                elif response.outcome in {"ok", "empty"}:
                    origin.rules = parse_robots(response.data)
                elif response.outcome == "size_capped":
                    # RFC 9309 section 2.5: parse at least the first 500 KiB.
                    # Drop the final line, which may be cut mid-rule. CR,
                    # LF and CRLF all end a line.
                    data = response.data
                    cut = max(data.rfind(b"\n"), data.rfind(b"\r"))
                    origin.rules = parse_robots(data[: max(cut, 0)])
                else:
                    outcome = (
                        "blocked_policy"
                        if response.outcome == "blocked_policy"
                        else "deferred"
                    )
                    origin.robots_failure = (outcome, f"robots.txt: {response.reason}")
                    if outcome == "deferred":
                        # A temporary failure must not defer the origin for
                        # the whole run (audit F-05).
                        origin.robots_failure_until = (
                            self._monotonic() + _ROBOTS_FAILURE_TTL
                        )
            if origin.robots_failure is not None:
                return origin.robots_failure
            if not origin.rules.allows(url):
                return "blocked_robots", "robots.txt disallows this URL"
        return None

    async def _follow(
        self,
        first: URL,
        *,
        robots: bool,
        page_scope: PageScope | None = None,
        redirect_lookup: RedirectLookup | None = None,
    ) -> FetchResult:
        url = first
        chain: list[str] = []
        while True:
            result = FetchResult(
                "network_error", str(first), str(url), redirect_chain=tuple(chain)
            )
            if redirect_lookup is not None and (chain or self._share_page_replies):
                completed = redirect_lookup(url)
                if completed is not None:
                    if page_scope is not None and completed.final_url is not None:
                        try:
                            final = guard_url(
                                completed.final_url, allow_http=self.allow_http
                            )
                        except PolicyBlocked as exc:
                            return replace(
                                result, outcome="blocked_policy", reason=str(exc)
                            )
                        if not page_scope(final):
                            return replace(
                                result, outcome="blocked_policy", reason=_OUTSIDE_SCOPE
                            )
                    return replace(completed, redirect_chain=tuple(chain))
            if not robots and (failure := await self._rules_for(url)) is not None:
                outcome, reason = failure
                return replace(result, outcome=outcome, reason=reason)
            try:
                reply, retry_until = await self._page_reply(url, robots=robots)
            except (PolicyBlocked, aiohttp.InvalidURL) as exc:
                return replace(result, outcome="blocked_policy", reason=str(exc))
            except aiohttp.ServerTimeoutError:
                return replace(result, reason="The HTTP connection or read timed out")
            except TimeoutError:
                raise
            except (aiohttp.ClientError, OSError, zlib.error) as exc:
                return replace(
                    result, reason=f"HTTP request failed ({type(exc).__name__})"
                )

            result = replace(
                result,
                status=reply.status,
                content_type=reply.content_type,
                charset=reply.charset,
            )
            if reply.status not in _REDIRECTS:
                return self._complete(result, reply, robots=robots)
            if len(chain) == _MAX_REDIRECTS or not reply.location:
                return replace(
                    result, reason="Redirect limit reached or Location is missing"
                )
            try:
                next_url = guard_url(
                    reply.location, allow_http=self.allow_http, base=url
                )
                if not robots and self._canonicalize_page is not None:
                    next_url = guard_url(
                        self._canonicalize_page(next_url), allow_http=self.allow_http
                    )
            except PolicyBlocked as exc:
                return replace(result, outcome="blocked_policy", reason=str(exc))
            if page_scope is not None and not page_scope(next_url):
                return replace(result, outcome="blocked_policy", reason=_OUTSIDE_SCOPE)
            if next_url == first or str(next_url) in chain:
                return replace(result, reason="Redirect loop detected")
            # Retry-After is absolute, so a reused reply never sleeps again.
            delay = 0 if retry_until is None else retry_until - self._monotonic()
            if delay > 0:
                if delay >= self._remaining():
                    return replace(
                        result,
                        outcome="deferred",
                        reason=_RETRY_EXCEEDS_DEADLINE,
                    )
                await self._sleep(delay)
            url = next_url
            chain.append(str(url))

    def _cooldown(self, origin: _Origin, delay: float) -> float:
        until = self._monotonic() + delay
        origin.retry_at = max(origin.retry_at, until)
        return until

    async def _wait_cooldown(
        self, origin: _Origin, until: float | None, delay: float
    ) -> None:
        if delay > 0:
            await self._sleep(delay)
        if until is not None and origin.retry_at == until:
            origin.retry_at = 0

    @staticmethod
    def _is_unavailable(status: int) -> bool:
        return status == 429 or 500 <= status <= 599

    def _complete(
        self, result: FetchResult, reply: _Reply, *, robots: bool
    ) -> FetchResult:
        status = reply.status
        if self._is_unavailable(status):
            return replace(
                result,
                outcome="deferred",
                reason=f"HTTP {status} indicates temporary unavailability",
            )
        if status in {401, 402, 403}:
            return replace(
                result,
                outcome="teaser",
                reason=f"HTTP {status} requires access to the full response",
            )
        if status in {204, 205}:
            return replace(
                result, outcome="empty", reason="The HTTP response has no content"
            )
        if not 200 <= status < 300 or status == 206:
            return replace(
                result,
                reason=f"HTTP {status} did not return a complete successful response",
            )
        if reply.unsupported_encoding:
            return replace(
                result,
                outcome="unsupported_type",
                reason="Unsupported HTTP content encoding",
            )
        if not robots and reply.content_type not in _PAGE_TYPES:
            return replace(
                result,
                outcome="unsupported_type",
                reason="Unsupported or missing HTTP media type",
            )
        if reply.capped:
            return replace(
                result,
                outcome="size_capped",
                data=reply.data,
                reason=f"Retained a bounded prefix of {len(reply.data)} bytes",
            )
        if not reply.data:
            return replace(
                result, outcome="empty", reason="The HTTP response body is empty"
            )
        return replace(result, outcome="ok", data=reply.data)
