# ADR 0001 — HTTP stack for guarded fetches

**Status** Accepted at M0 on 2026-11-27

## Decision

Use `aiohttp==3.14.5` for the M2 network layer. A custom resolver supplies numeric addresses, and the documented `TCPConnector(socket_factory=...)` hook checks the final socket address immediately before the dial. Preserve the URL authority for the HTTP `Host` header, TLS server name, and certificate validation. Version 3.14.5 was uploaded on 2026-10-11, 47 calendar days before this decision. [aiohttp client reference](https://docs.aiohttp.org/en/v3.14.5/client_reference.html#aiohttp.TCPConnector) · [PyPI release](https://pypi.org/project/aiohttp/3.14.5/)

## Guard contract for M2

- Apply the same destination policy before each request, including every redirect and `robots.txt`. The resolver filters DNS results to eligible numeric addresses and fails closed if none remain. Validate every candidate again in the socket factory before allocating the socket. aiohttp can handle numeric literals without calling the custom resolver, so the socket hook covers both literals and DNS results. The verified connector path passes the selected socket address directly to asyncio's dial and uses the URL hostname for TLS. [aiohttp connector source](https://docs.aiohttp.org/en/v3.14.5/_modules/aiohttp/connector.html#TCPConnector) · [aiohappyeyeballs 2.7.1 source](https://github.com/aio-libs/aiohappyeyeballs/blob/v2.7.1/src/aiohappyeyeballs/impl.py#L159)
- Apply the address policy to IPv4 and IPv6. Reject loopback, private, link-local, shared carrier-grade NAT, multicast, metadata and IPv4-mapped IPv6 addresses. Use explicit checks for the project deny rules so the classification is consistent across supported Python versions. Map a destination-policy refusal to `blocked_policy`. [Python 3.13 address classification](https://docs.python.org/3.13/library/ipaddress.html#ipaddress.IPv4Address.is_global)
- Disable automatic redirects and handle at most five through the same guarded entry point. Keep HTTPS as the default with explicit HTTP opt-in, set `trust_env=False`, use a `DummyCookieJar`, and keep certificate and hostname verification enabled. Start with connector DNS caching and connection reuse disabled so each hop receives a fresh destination check. This adds another connection and, for hostnames, another resolution when a hop revisits the same origin. [aiohttp client reference](https://docs.aiohttp.org/en/v3.14.5/client_reference.html) · [aiohttp TLS defaults](https://docs.aiohttp.org/en/v3.14.5/client_advanced.html#ssl-control-for-tcp-sockets)
- Put per-run, per-origin, timeout, and decoded-byte bounds around the same fetch path. Keep redirect, robots, and response-limit coverage in the M2 test suite. Rerun the transport checks on connector dependency upgrades because the dial order is a security boundary.

HTTPX documents an explicit-IP request with a separate `Host` header and `sni_hostname`. A guarded HTTPX transport would also need to preserve origin-specific TLS identity across connection reuse and handle candidate selection for each hop. aiohttp already keeps the URL authority intact while exposing the socket address immediately before the dial. [HTTPX request extensions](https://www.python-httpx.org/advanced/extensions/#sni_hostname) · [HTTPX custom transports](https://www.python-httpx.org/advanced/transports/#custom-transports)

## Feasibility spike

On macOS 27.2.1 arm64, the temporary fixture used cached native aiohttp 3.14.5 wheels and aiohappyeyeballs 2.7.1. It exercised `ClientSession`, a synthetic resolver and the documented socket factory. An intercepted asyncio dial recorded the numeric candidate. An anonymous socket pair carried real TLS and HTTP to a fixture server with a temporary certificate trusted by the fixture client. The test asserted that OS DNS was never invoked and made no external HTTP requests.

| Assertion | Observed result |
| --- | --- |
| Public DNS result | The exact numeric address and port reached the dial boundary. The original hostname reached asyncio with `CERT_REQUIRED` and hostname checking enabled. |
| Private DNS result | The socket factory refused the address before socket allocation or dialing. |
| Loopback IP literal | The socket factory refused the address before socket allocation or dialing. The resolver received no call. |
| Matching TLS hostname | The fixture observed the URL hostname as SNI and in `Host`. The HTTPS request returned 200. |
| Mismatched TLS hostname | aiohttp raised `ClientConnectorCertificateError` for the mismatch before the fixture received any HTTP request. |

The spike ran in `/private/tmp/evidence-atlas-transport.tZ0CiOj6`. These were the test commands and results.

```text
PYTHONPATH=site-cp311 python3.11 -B transport_spike.py -v
CPython 3.11.15, OpenSSL 3.5.5 — 5 passed, exit 0

/tmp/evidence-atlas-m0-wheel.D1LKuL/py3.12/bin/python -B transport_spike.py -v
CPython 3.12.13, OpenSSL 3.5.7 — 5 passed, exit 0

PYTHONPATH=site-cp313 python3.13 -B transport_spike.py -v
CPython 3.13.14, OpenSSL 3.5.7 — 5 passed, exit 0
```

## Wheel availability

The public release JSON was saved with `/usr/bin/curl --fail --silent --show-error --max-time 15 https://pypi.org/pypi/aiohttp/3.14.5/json --output aiohttp-3.14.5.json`. In the temporary directory, `python3 -B verify_wheels.py` found all 21 expected non-yanked native wheels with published SHA-256 digests and exited 0. [PyPI release metadata](https://pypi.org/pypi/aiohttp/3.14.5/json)

| CPython ABI | Windows x64 | macOS Intel | macOS arm64 | Linux x64 and arm64 |
| --- | --- | --- | --- | --- |
| 3.11 (`cp311`) | `win_amd64` | `macosx_10_9_x86_64` | `macosx_11_0_arm64` | glibc 2.17+ and musl 1.2+ |
| 3.12 (`cp312`) | `win_amd64` | `macosx_10_13_x86_64` | `macosx_11_0_arm64` | glibc 2.17+ and musl 1.2+ |
| 3.13 (`cp313`) | `win_amd64` | `macosx_10_13_x86_64` | `macosx_11_0_arm64` | glibc 2.17+ and musl 1.2+ |

This table records aiohttp's published artifacts. Runtime testing covered macOS arm64 on CPython 3.11, 3.12 and 3.13. Windows, macOS Intel and Linux runtime checks remain separate CI checks. The production guard and its redirect and robots integration are M2 work.
