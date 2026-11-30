"""Audit task 3.2a: fetch retries, circuit breaker and reply caching (M2, F-05).

Every request goes through a scripted, in-process transport. No test opens a
socket. A fake monotonic clock advances only when the fetcher sleeps or a
test moves it, so backoff, breaker and TTL timings are deterministic.
"""

import asyncio
import ssl
import zlib
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from types import SimpleNamespace

import aiohttp
import pytest

ORIGIN = "https://evidence.test"
PAGE = f"{ORIGIN}/research"
ROBOTS = f"{ORIGIN}/robots.txt"
OTHER_ORIGIN = "https://other.test"
KEY = SimpleNamespace(host="evidence.test", port=443, ssl=True, is_ssl=True)


@dataclass
class Response:
    status: int = 200
    data: bytes = b"<p>Fixture page.</p>"
    headers: dict[str, str] = field(
        default_factory=lambda: {"Content-Type": "text/html"}
    )

    @property
    def content(self):
        return self

    async def iter_chunked(self, size):
        for offset in range(0, len(self.data), size):
            yield self.data[offset : offset + size]


class TruncatedBody(Response):
    async def iter_chunked(self, size):
        yield b"<p>partial"
        raise aiohttp.ClientPayloadError("Response payload is not completed")


def unavailable(status=503, retry_after=None):
    headers = {"Content-Type": "text/html"}
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return Response(status, b"", headers)


class Script:
    """Serve scripted responses in order; an exception item is raised instead."""

    def __init__(self, routes):
        self.routes = {url: list(items) for url, items in routes.items()}
        self.calls = []

    @asynccontextmanager
    async def __call__(self, url):
        key = str(url)
        self.calls.append(key)
        assert self.routes.get(key), f"Unexpected request: {key}"
        item = self.routes[key].pop(0)
        if isinstance(item, BaseException):
            raise item
        yield item


class Clock:
    """A monotonic clock that moves only when the fetcher sleeps."""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds
        await asyncio.sleep(0)


def fetcher(request, clock, **kwargs):
    from evidence_atlas.fetch import Fetcher

    return Fetcher(request=request, monotonic=clock, sleep=clock.sleep, **kwargs)


def fetch_one(url, request, clock, **kwargs):
    async def run():
        async with fetcher(request, clock, **kwargs) as active:
            return await asyncio.wait_for(active.fetch(url), timeout=3)

    return asyncio.run(run())


def page_calls(request, url=PAGE):
    return request.calls.count(url)


# --- M2: unavailable replies and Retry-After in the shared-hop cache ---


def test_m2_unavailable_reply_is_not_reused_by_a_later_fetch() -> None:
    clock = Clock()
    request = Script(
        {
            ROBOTS: [Response(404)],
            PAGE: [unavailable(), unavailable(), unavailable(), Response()],
        }
    )

    async def run():
        async with fetcher(request, clock, share_page_replies=True) as active:
            first = await active.fetch(PAGE)
            clock.now += 20
            return first, await active.fetch(PAGE)

    first, second = asyncio.run(run())
    assert first.outcome == "deferred"
    assert second.outcome == "ok"
    assert page_calls(request) == 4


def test_m2_cached_redirect_does_not_sleep_a_stale_retry_after() -> None:
    target = f"{ORIGIN}/target"
    clock = Clock()
    request = Script(
        {
            ROBOTS: [Response(404)],
            PAGE: [Response(302, headers={"Location": target, "Retry-After": "5"})],
            target: [Response()],
        }
    )

    async def run():
        async with fetcher(request, clock, share_page_replies=True) as active:
            return await active.fetch(PAGE), await active.fetch(PAGE)

    first, second = asyncio.run(run())
    assert (first.outcome, second.outcome) == ("ok", "ok")
    assert clock.waits == [5]
    assert request.calls == [ROBOTS, PAGE, target]


# --- F-05: retries with exponential backoff and jitter ---


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_f05_retryable_statuses_are_retried_with_jittered_backoff(status) -> None:
    clock = Clock()
    request = Script(
        {
            ROBOTS: [Response(404)],
            PAGE: [unavailable(status), unavailable(status), Response()],
        }
    )
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == "ok"
    assert page_calls(request) == 3
    first, second = clock.waits
    assert 0.25 <= first <= 0.5
    assert 0.5 <= second <= 1.0


@pytest.mark.parametrize(
    ("draw", "expected"), [(0.0, [0.25, 0.5]), (0.5, [0.375, 0.75])]
)
def test_f05_backoff_uses_the_injected_random_source(draw, expected) -> None:
    clock = Clock()
    request = Script(
        {ROBOTS: [Response(404)], PAGE: [unavailable(), unavailable(), Response()]}
    )
    result = fetch_one(PAGE, request, clock, jitter=lambda: draw)
    assert result.outcome == "ok"
    assert clock.waits == expected


@pytest.mark.parametrize(
    "error",
    [
        aiohttp.ServerTimeoutError("read timed out"),
        aiohttp.ClientConnectorError(KEY, OSError(61, "Connection refused")),
        aiohttp.ClientConnectorDNSError(KEY, OSError(8, "Name not known")),
        aiohttp.ServerDisconnectedError(),
        aiohttp.ClientOSError(54, "Connection reset by peer"),
        aiohttp.ClientPayloadError("Response payload is not completed"),
        "truncated body",
    ],
    ids=[
        "server-timeout",
        "connector",
        "dns",
        "disconnected",
        "reset",
        "payload",
        "payload-in-body",
    ],
)
def test_f05_transient_transport_errors_are_retried(error) -> None:
    first = TruncatedBody() if error == "truncated body" else error
    clock = Clock()
    request = Script({ROBOTS: [Response(404)], PAGE: [first, first, Response()]})
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == "ok"
    assert page_calls(request) == 3
    assert len(clock.waits) == 2


def _policy_wrapped() -> Exception:
    from evidence_atlas.netguard import PolicyBlocked

    error = aiohttp.ClientConnectorError(KEY, OSError(1, "refused by policy"))
    error.__cause__ = PolicyBlocked("The destination is not a public unicast address")
    return error


def _policy() -> Exception:
    from evidence_atlas.netguard import PolicyBlocked

    return PolicyBlocked("The destination is not a public unicast address")


@pytest.mark.parametrize(
    ("make_error", "outcome"),
    [
        (_policy, "blocked_policy"),
        (_policy_wrapped, "network_error"),
        (lambda: aiohttp.InvalidURL("https://evidence.test:bad"), "blocked_policy"),
        (
            lambda: aiohttp.ClientConnectorCertificateError(
                KEY, ssl.SSLCertVerificationError("hostname mismatch")
            ),
            "network_error",
        ),
        (
            lambda: aiohttp.ClientSSLError(KEY, ssl.SSLError(1, "bad record")),
            "network_error",
        ),
        (
            lambda: aiohttp.ClientConnectorError(
                KEY, ssl.SSLCertVerificationError("certificate expired")
            ),
            "network_error",
        ),
        (
            lambda: aiohttp.ServerFingerprintMismatch(b"a", b"b", "evidence.test", 443),
            "network_error",
        ),
        (lambda: zlib.error("invalid stored block lengths"), "network_error"),
        (lambda: OSError(5, "Input/output error"), "network_error"),
    ],
    ids=[
        "policy",
        "policy-wrapped",
        "invalid-url",
        "certificate",
        "tls",
        "tls-in-connector",
        "fingerprint",
        "zlib",
        "os-error",
    ],
)
def test_f05_policy_tls_and_body_errors_are_never_retried(make_error, outcome) -> None:
    clock = Clock()
    request = Script({ROBOTS: [Response(404)], PAGE: [make_error()]})
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == outcome
    assert page_calls(request) == 1
    assert clock.waits == []


def test_f05_attempts_are_capped_at_three() -> None:
    clock = Clock()
    request = Script({ROBOTS: [Response(404)], PAGE: [unavailable()] * 3})
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == "deferred"
    assert result.reason == "HTTP 503 indicates temporary unavailability"
    assert page_calls(request) == 3
    assert len(clock.waits) == 2


@pytest.mark.parametrize(("retry_after", "minimum"), [("4", 4), ("0", 0.25)])
def test_f05_retry_waits_for_the_larger_of_retry_after_and_backoff(
    retry_after, minimum
) -> None:
    clock = Clock()
    request = Script(
        {ROBOTS: [Response(404)], PAGE: [unavailable(503, retry_after), Response()]}
    )
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == "ok"
    (wait,) = clock.waits
    assert minimum <= wait <= max(minimum, 0.5)


def test_f05_transport_retry_that_would_pass_the_deadline_is_deferred() -> None:
    from evidence_atlas.fetch import FetchLimits

    clock = Clock()
    request = Script(
        {ROBOTS: [Response(404)], PAGE: [aiohttp.ServerDisconnectedError()]}
    )
    result = fetch_one(PAGE, request, clock, limits=FetchLimits(deadline_seconds=0.2))
    assert result.outcome == "deferred"
    assert result.reason == "A retry would exceed the run deadline"
    assert page_calls(request) == 1
    assert clock.waits == []


def test_f05_status_retries_stop_before_the_deadline() -> None:
    from evidence_atlas.fetch import FetchLimits

    clock = Clock()
    request = Script({ROBOTS: [Response(404)], PAGE: [unavailable()] * 3})
    result = fetch_one(PAGE, request, clock, limits=FetchLimits(deadline_seconds=0.6))
    assert result.outcome == "deferred"
    assert sum(clock.waits) < 0.6
    assert page_calls(request) <= 3


def test_f05_retry_does_not_bypass_robots_on_a_later_redirect() -> None:
    private = f"{ORIGIN}/private"
    clock = Clock()
    request = Script(
        {
            ROBOTS: [
                Response(
                    data=b"User-agent: *\nDisallow: /private\n",
                    headers={"Content-Type": "text/plain"},
                )
            ],
            PAGE: [unavailable(), Response(302, headers={"Location": private})],
        }
    )
    result = fetch_one(PAGE, request, clock)
    assert result.outcome == "blocked_robots"
    assert private not in request.calls


def test_f05_shared_hop_retries_once_for_concurrent_callers() -> None:
    clock = Clock()
    request = Script({ROBOTS: [Response(404)], PAGE: [unavailable(), Response()]})

    async def run():
        async with fetcher(request, clock, share_page_replies=True) as active:
            return await asyncio.wait_for(
                asyncio.gather(active.fetch(PAGE), active.fetch(PAGE)), timeout=3
            )

    results = asyncio.run(run())
    assert [result.outcome for result in results] == ["ok", "ok"]
    assert request.calls == [ROBOTS, PAGE, PAGE]


def test_f05_cancelling_during_backoff_sends_no_further_request() -> None:
    from evidence_atlas.fetch import Fetcher

    request = Script({ROBOTS: [Response(404)], PAGE: [unavailable(), Response()]})

    async def run():
        sleeping = asyncio.Event()

        async def sleep(seconds):
            sleeping.set()
            await asyncio.Future()

        async with Fetcher(request=request, sleep=sleep) as active:
            task = asyncio.create_task(active.fetch(PAGE))
            await asyncio.wait_for(sleeping.wait(), timeout=2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
    assert request.calls == [ROBOTS, PAGE]


# --- F-05: per-origin circuit breaker ---


def _open_breaker(routes):
    """Routes that fail the first page three times, which opens the breaker."""
    return Script({ROBOTS: [Response(404)], PAGE: [unavailable()] * 3, **routes})


def test_f05_breaker_opens_after_three_failures_and_fails_fast() -> None:
    other = f"{ORIGIN}/other"
    clock = Clock()
    request = _open_breaker({})
    healthy = f"{OTHER_ORIGIN}/page"
    request.routes[f"{OTHER_ORIGIN}/robots.txt"] = [Response(404)]
    request.routes[healthy] = [Response()]

    async def run():
        async with fetcher(request, clock) as active:
            first = await active.fetch(PAGE)
            clock.now += 14
            return first, await active.fetch(other), await active.fetch(healthy)

    first, second, third = asyncio.run(run())
    assert first.outcome == "deferred"
    assert second.outcome == "deferred"
    assert "circuit breaker" in second.reason
    assert other not in request.calls
    assert third.outcome == "ok"


def test_f05_half_open_breaker_admits_one_probe_and_closes_on_success() -> None:
    one, two, three = (f"{ORIGIN}/{name}" for name in ("one", "two", "three"))
    clock = Clock()
    script = _open_breaker({one: [Response()], three: [Response()]})

    async def run():
        release = asyncio.Event()
        probing = asyncio.Event()

        @asynccontextmanager
        async def request(url):
            if str(url) == one:
                probing.set()
                await release.wait()
            async with script(url) as response:
                yield response

        async with fetcher(request, clock) as active:
            assert (await active.fetch(PAGE)).outcome == "deferred"
            clock.now += 16
            probe = asyncio.create_task(active.fetch(one))
            await asyncio.wait_for(probing.wait(), timeout=2)
            blocked = await asyncio.wait_for(active.fetch(two), timeout=2)
            release.set()
            return blocked, await probe, await active.fetch(three)

    blocked, probe, closed = asyncio.run(run())
    assert blocked.outcome == "deferred"
    assert "circuit breaker" in blocked.reason
    assert (probe.outcome, closed.outcome) == ("ok", "ok")
    assert two not in script.calls
    assert script.calls.count(one) == script.calls.count(three) == 1


def test_f05_failed_probe_reopens_the_breaker() -> None:
    one, two, three = (f"{ORIGIN}/{name}" for name in ("one", "two", "three"))
    clock = Clock()
    request = _open_breaker({one: [unavailable()], three: [Response()]})

    async def run():
        async with fetcher(request, clock) as active:
            await active.fetch(PAGE)
            clock.now += 16
            probe = await active.fetch(one)
            reopened = await active.fetch(two)
            clock.now += 16
            return probe, reopened, await active.fetch(three)

    probe, reopened, recovered = asyncio.run(run())
    assert probe.outcome == "deferred"
    assert request.calls.count(one) == 1
    assert reopened.outcome == "deferred"
    assert "circuit breaker" in reopened.reason
    assert two not in request.calls
    assert recovered.outcome == "ok"


@pytest.mark.parametrize(
    ("make_error", "outcome"),
    [
        (_policy, "blocked_policy"),
        (lambda: aiohttp.InvalidURL("https://evidence.test:bad"), "blocked_policy"),
        (lambda: zlib.error("invalid stored block lengths"), "network_error"),
    ],
    ids=["policy", "invalid-url", "zlib"],
)
def test_f05_probe_with_a_non_temporary_error_leaves_the_breaker_half_open(
    make_error, outcome
) -> None:
    """Such a probe frees the slot; the next request is the next probe."""
    one, two, three, four = (
        f"{ORIGIN}/{name}" for name in ("one", "two", "three", "four")
    )
    clock = Clock()
    script = _open_breaker({one: [make_error()], two: [Response()], four: [Response()]})

    async def run():
        release = asyncio.Event()
        probing = asyncio.Event()

        @asynccontextmanager
        async def request(url):
            if str(url) == two:
                probing.set()
                await release.wait()
            async with script(url) as response:
                yield response

        async with fetcher(request, clock) as active:
            assert (await active.fetch(PAGE)).outcome == "deferred"
            clock.now += 16
            first_probe = await active.fetch(one)
            # No time passes: the breaker neither reopened nor closed.
            second_probe = asyncio.create_task(active.fetch(two))
            await asyncio.wait_for(probing.wait(), timeout=2)
            blocked = await asyncio.wait_for(active.fetch(three), timeout=2)
            release.set()
            return first_probe, blocked, await second_probe, await active.fetch(four)

    first_probe, blocked, second_probe, closed = asyncio.run(run())
    assert first_probe.outcome == outcome
    assert blocked.outcome == "deferred"
    assert "circuit breaker" in blocked.reason
    assert three not in script.calls
    assert (second_probe.outcome, closed.outcome) == ("ok", "ok")
    assert [script.calls.count(url) for url in (one, two, four)] == [1, 1, 1]


def test_f05_cancelled_probe_releases_the_half_open_slot() -> None:
    one, two = f"{ORIGIN}/one", f"{ORIGIN}/two"
    clock = Clock()
    script = _open_breaker({one: [Response()], two: [Response()]})

    async def run():
        probing = asyncio.Event()

        @asynccontextmanager
        async def request(url):
            if str(url) == one:
                script.calls.append(one)
                probing.set()
                await asyncio.Future()
            async with script(url) as response:
                yield response

        async with fetcher(request, clock) as active:
            await active.fetch(PAGE)
            clock.now += 16
            probe = asyncio.create_task(active.fetch(one))
            await asyncio.wait_for(probing.wait(), timeout=2)
            probe.cancel()
            await asyncio.gather(probe, return_exceptions=True)
            return await asyncio.wait_for(active.fetch(two), timeout=2)

    assert asyncio.run(run()).outcome == "ok"
    assert script.calls.count(two) == 1


def test_f05_open_origin_fails_fast_without_waiting_for_a_shared_slot() -> None:
    from evidence_atlas.fetch import FetchLimits

    healthy = f"{OTHER_ORIGIN}/page"
    clock = Clock()
    script = _open_breaker(
        {f"{OTHER_ORIGIN}/robots.txt": [Response(404)], healthy: [Response()]}
    )

    async def run():
        holding = asyncio.Event()
        release = asyncio.Event()

        @asynccontextmanager
        async def request(url):
            async with script(url) as response:
                if str(url) == healthy:
                    holding.set()
                    await release.wait()
                yield response

        async with fetcher(
            request, clock, limits=FetchLimits(max_requests=1, per_origin=1)
        ) as active:
            await active.fetch(PAGE)
            slow = asyncio.create_task(active.fetch(healthy))
            await asyncio.wait_for(holding.wait(), timeout=2)
            # The only shared slot is busy; the open origin must not queue for it.
            fast = await asyncio.wait_for(active.fetch(f"{ORIGIN}/next"), timeout=1)
            release.set()
            return fast, await slow

    fast, slow = asyncio.run(run())
    assert fast.outcome == "deferred"
    assert "circuit breaker" in fast.reason
    assert slow.outcome == "ok"


def test_f05_retries_against_a_failing_origin_stay_bounded() -> None:
    pages = [f"{ORIGIN}/p{index}" for index in range(6)]
    clock = Clock()
    active_now = 0
    peak = 0
    sent = 0

    async def run():
        @asynccontextmanager
        async def request(url):
            nonlocal active_now, peak, sent
            if url.path == "/robots.txt":
                yield Response(404)
                return
            sent += 1
            active_now += 1
            peak = max(peak, active_now)
            try:
                await asyncio.sleep(0)
                yield unavailable()
            finally:
                active_now -= 1

        async with fetcher(request, clock) as active:
            return await asyncio.wait_for(
                asyncio.gather(*(active.fetch(page) for page in pages)), timeout=3
            )

    results = asyncio.run(run())
    assert {result.outcome for result in results} == {"deferred"}
    assert peak <= 2
    # Three failures open the breaker; at most one more was already in flight.
    assert sent <= 4


# --- F-05: transient robots.txt failures expire ---


def test_f05_transient_robots_failure_expires_after_ten_seconds() -> None:
    clock = Clock()
    request = Script(
        {ROBOTS: [Response(206), Response(404)], PAGE: [Response(), Response()]}
    )

    async def run():
        async with fetcher(request, clock) as active:
            first = await active.fetch(PAGE)
            clock.now += 9
            within = await active.fetch(PAGE)
            clock.now += 2
            return first, within, await active.fetch(PAGE)

    first, within, after = asyncio.run(run())
    assert (first.outcome, within.outcome, after.outcome) == (
        "deferred",
        "deferred",
        "ok",
    )
    assert request.calls == [ROBOTS, ROBOTS, PAGE]


def test_f05_robots_outage_recovers_after_the_breaker_reopens() -> None:
    clock = Clock()
    request = Script(
        {ROBOTS: [unavailable()] * 3 + [Response(404)], PAGE: [Response()]}
    )

    async def run():
        async with fetcher(request, clock) as active:
            first = await active.fetch(PAGE)
            clock.now += 11
            blocked = await active.fetch(PAGE)
            clock.now += 5
            return first, blocked, await active.fetch(PAGE)

    first, blocked, recovered = asyncio.run(run())
    assert (first.outcome, blocked.outcome, recovered.outcome) == (
        "deferred",
        "deferred",
        "ok",
    )
    assert request.calls == [ROBOTS] * 4 + [PAGE]


@pytest.mark.parametrize("status", [401, 403])
def test_f05_robots_access_errors_stay_blocked_after_the_ttl(status) -> None:
    clock = Clock()
    request = Script({ROBOTS: [Response(status)]})

    async def run():
        async with fetcher(request, clock) as active:
            first = await active.fetch(PAGE)
            clock.now += 60
            return first, await active.fetch(PAGE)

    first, later = asyncio.run(run())
    assert (first.outcome, later.outcome) == ("blocked_robots", "blocked_robots")
    assert request.calls == [ROBOTS]


def test_f05_robots_retry_after_beyond_the_deadline_is_not_refetched() -> None:
    clock = Clock()
    request = Script({ROBOTS: [unavailable(429, "9999")]})

    async def run():
        async with fetcher(request, clock) as active:
            first = await active.fetch(PAGE)
            clock.now += 11
            return first, await active.fetch(PAGE)

    first, later = asyncio.run(run())
    assert (first.outcome, later.outcome) == ("deferred", "deferred")
    assert request.calls == [ROBOTS]
