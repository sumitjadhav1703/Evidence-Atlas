"""Run the installed CLI against one authorized test server with no egress."""

import asyncio
import socket
import sys

from evidence_atlas import netguard

_HOST = "wetlands.test"
_CANDIDATE = "1.1.1.1"


def run(port: int, args: list[str]) -> None:
    production_connector = netguard.create_guarded_connector
    violations = []

    def no_egress(event, details):
        if event in {
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.gethostbyaddr",
        }:
            violations.append(f"Fixture attempted system DNS: {details!r}")
        elif event in {"socket.sendto", "socket.sendmsg"}:
            violations.append(f"Fixture attempted a connectionless send: {event}")
        elif event == "socket.connect":
            _, address = details
            # Windows may initialize asyncio's wakeup socket with a local connection.
            if not isinstance(address, tuple) or address[0] != "127.0.0.1":
                violations.append(f"Fixture attempted a non-loopback dial: {address!r}")
        if violations:
            raise AssertionError(violations[0])

    sys.addaudithook(no_egress)

    class FixtureResolver:
        async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
            if host != _HOST or requested_port != port:
                raise AssertionError(
                    f"Fixture attempted resolution of {host}:{requested_port}"
                )
            return [
                {
                    "hostname": host,
                    "host": _CANDIDATE,
                    "port": port,
                    "family": socket.AF_INET,
                    "proto": socket.IPPROTO_TCP,
                    "flags": socket.AI_NUMERICHOST,
                }
            ]

        async def close(self):
            pass

    def fixture_connector(_resolver=None):
        loop = asyncio.get_running_loop()
        # Patch each loop once; a second patch would reject its own loopback dial.
        if not getattr(loop.sock_connect, "eatlas_redirect", False):
            connect = loop.sock_connect

            async def redirect_fixture_dial(sock, address):
                if address != (_CANDIDATE, port):
                    raise AssertionError(f"Fixture attempted a connection to {address}")
                await connect(sock, ("127.0.0.1", port))

            redirect_fixture_dial.eatlas_redirect = True
            loop.sock_connect = redirect_fixture_dial
        return production_connector(netguard.GuardedResolver(FixtureResolver()))

    netguard.create_guarded_connector = fixture_connector
    from evidence_atlas.cli import main

    try:
        main(args=args, prog_name="eatlas")
    finally:
        if violations:
            raise AssertionError(violations[0])


if __name__ == "__main__":
    run(int(sys.argv[1]), sys.argv[2:])
