"""Run the Evidence Atlas CLI against controlled origins on loopback.

Usage: python bench/collect_cli.py PORT HOST[,HOST...] CLI_ARGS...

This uses the same technique as tests/fixtures/m2/collect_cli.py. Only the
resolver and the final dial change: each listed host resolves to a public
looking address that the production guard accepts, and the dial to that
address is redirected to 127.0.0.1:PORT. The guard, robots handling, limits
and scheduler are the production code. Nothing else can resolve or connect.
"""

from __future__ import annotations

import asyncio
import socket
import sys

from evidence_atlas import netguard

CANDIDATE = "1.1.1.1"


def run(port: int, hosts: set[str], args: list[str]) -> None:
    production_connector = netguard.create_guarded_connector
    violations: list[str] = []

    def no_egress(event, details):
        if event in {
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.gethostbyaddr",
        }:
            violations.append(f"attempted system DNS: {details!r}")
        elif event in {"socket.sendto", "socket.sendmsg"}:
            violations.append(f"attempted a connectionless send: {event}")
        elif event == "socket.connect":
            _, address = details
            # Windows may initialize asyncio's wakeup socket with a local connection.
            if not isinstance(address, tuple) or address[0] != "127.0.0.1":
                violations.append(f"attempted a non-loopback dial: {address!r}")
        if violations:
            raise AssertionError(violations[0])

    sys.addaudithook(no_egress)

    class ControlledResolver:
        async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
            if host not in hosts or requested_port != port:
                raise AssertionError(f"attempted resolution of {host}:{requested_port}")
            return [
                {
                    "hostname": host,
                    "host": CANDIDATE,
                    "port": port,
                    "family": socket.AF_INET,
                    "proto": socket.IPPROTO_TCP,
                    "flags": socket.AI_NUMERICHOST,
                }
            ]

        async def close(self):
            pass

    def controlled_connector(_resolver=None):
        loop = asyncio.get_running_loop()
        # Patch each loop once. A second connector on the same loop would wrap
        # the redirect in itself and reject its own 127.0.0.1 dial.
        if not getattr(loop.sock_connect, "eatlas_redirect", False):
            connect = loop.sock_connect

            async def redirect_dial(sock, address):
                if address != (CANDIDATE, port):
                    raise AssertionError(f"attempted a connection to {address}")
                await connect(sock, ("127.0.0.1", port))

            redirect_dial.eatlas_redirect = True
            loop.sock_connect = redirect_dial
        return production_connector(netguard.GuardedResolver(ControlledResolver()))

    netguard.create_guarded_connector = controlled_connector
    from evidence_atlas.cli import main

    try:
        main(args=args, prog_name="eatlas")
    finally:
        if violations:
            raise AssertionError(violations[0])


if __name__ == "__main__":
    run(int(sys.argv[1]), set(sys.argv[2].split(",")), sys.argv[3:])
