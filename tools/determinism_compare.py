"""Compare determinism manifests from CI lanes and fail on any difference.

Usage: python tools/determinism_compare.py LANES_DIR [--expect N]

LANES_DIR holds one directory per lane, each with a `determinism.json`. The
directory name, minus a `determinism-` prefix, names the lane.

Exit codes: 0 all lanes identical, 1 a difference or a missing lane,
2 the comparison could not run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

MANIFEST = "determinism.json"
PREFIX = "determinism-"
ABSENT = "(absent)"
SHA256 = re.compile(r"[0-9a-f]{64}")


class ManifestError(Exception):
    """A lane manifest is unreadable or malformed."""


def load_lanes(root: Path) -> dict[str, dict]:
    lanes: dict[str, dict] = {}
    sources: dict[str, str] = {}
    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        path = directory / MANIFEST
        if not path.is_file():
            continue
        try:
            manifest = json.loads(path.read_bytes())
        except (OSError, ValueError) as error:
            raise ManifestError(f"cannot read {path}: {error}") from error
        problem = manifest_problem(manifest)
        if problem:
            raise ManifestError(f"{path} is not a determinism manifest: {problem}")
        name = directory.name.removeprefix(PREFIX)
        if name in sources:
            raise ManifestError(
                f"lane name {name!r} comes from both {sources[name]} and {directory.name}"
            )
        sources[name] = directory.name
        lanes[name] = manifest
    return lanes


def manifest_problem(manifest: object) -> str | None:
    """Why the manifest does not have the determinism-manifest/1 shape, or None."""
    if not isinstance(manifest, dict):
        return "not an object"
    if not isinstance(manifest.get("schema"), str):
        return "schema must be a string"
    if not isinstance(manifest.get("clock"), str):
        return "clock must be a string"
    cases = manifest.get("cases")
    if not isinstance(cases, dict):
        return "cases must be an object"
    for case, entry in cases.items():
        if not isinstance(entry, dict):
            return f"case {case!r} must be an object"
        code = entry.get("exit_code")
        if not isinstance(code, int) or isinstance(code, bool):
            return f"case {case!r} exit_code must be an integer"
        expected = entry.get("expected_exit", 0)
        if not isinstance(expected, int) or isinstance(expected, bool):
            return f"case {case!r} expected_exit must be an integer"
        files = entry.get("files")
        if not isinstance(files, dict):
            return f"case {case!r} files must be an object"
        for name, item in files.items():
            if not isinstance(item, dict):
                return f"case {case!r} file {name!r} must be an object"
            digest, size = item.get("sha256"), item.get("bytes")
            if not isinstance(digest, str) or not SHA256.fullmatch(digest):
                return f"case {case!r} file {name!r} needs a sha256 hex digest"
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                return f"case {case!r} file {name!r} needs a byte count"
    return None


def _groups(values: dict[str, str]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for lane, value in values.items():
        grouped[value].append(lane)
    return {value: sorted(names) for value, names in sorted(grouped.items())}


def _report(title: str, values: dict[str, str]) -> list[str] | None:
    grouped = _groups(values)
    if len(grouped) <= 1:
        return None
    lines = [f"DIFFERENT {title}"]
    for value, names in grouped.items():
        lines.append(f"  {value}: {', '.join(names)}")
    return lines


def compare(lanes: dict[str, dict]) -> tuple[list[list[str]], int, int]:
    """Return difference blocks, the number of cases, and the number of files."""
    differences: list[list[str]] = []

    def check(title: str, values: dict[str, str]) -> None:
        block = _report(title, values)
        if block:
            differences.append(block)

    check("schema", {lane: str(m.get("schema")) for lane, m in lanes.items()})
    check("clock", {lane: str(m.get("clock")) for lane, m in lanes.items()})
    all_cases = sorted({case for m in lanes.values() for case in m["cases"]})
    file_count = 0
    for case in all_cases:
        check(
            f"case={case} presence",
            {
                lane: "present" if case in m["cases"] else ABSENT
                for lane, m in lanes.items()
            },
        )
        present = {
            lane: m["cases"][case] for lane, m in lanes.items() if case in m["cases"]
        }
        check(
            f"case={case} exit_code",
            {lane: str(c.get("exit_code")) for lane, c in present.items()},
        )
        names = sorted({f for c in present.values() for f in c.get("files", {})})
        file_count += len(names)
        for name in names:
            values = {}
            for lane, c in present.items():
                entry = c.get("files", {}).get(name)
                values[lane] = (
                    ABSENT
                    if entry is None
                    else f"sha256 {entry.get('sha256')} ({entry.get('bytes')} bytes)"
                )
            check(f"case={case} file={name}", values)
    for case in all_cases:
        for lane, manifest in sorted(lanes.items()):
            entry = manifest["cases"].get(case)
            if entry is None:
                continue
            expected = entry.get("expected_exit", 0)
            if entry.get("exit_code") != expected:
                differences.append(
                    [
                        (
                            f"BAD case={case}: exit code {entry.get('exit_code')} "
                            f"(expected {expected}) in {lane}"
                        )
                    ]
                )
            elif not entry.get("files"):
                differences.append([f"BAD case={case}: no pack files in {lane}"])
    return differences, len(all_cases), file_count


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path, help="directory holding one folder per lane")
    parser.add_argument(
        "--expect", type=int, help="number of lanes that must be present"
    )
    args = parser.parse_args(argv)
    try:
        lanes = load_lanes(args.root)
    except (OSError, ManifestError) as error:
        print(str(error), file=sys.stderr)
        return 2
    if not lanes:
        print(
            f"no lane manifests ({MANIFEST}) found under {args.root}", file=sys.stderr
        )
        return 2
    failed = False
    if args.expect is not None and len(lanes) != args.expect:
        print(
            f"expected {args.expect} lanes, found {len(lanes)}: {', '.join(sorted(lanes))}",
            file=sys.stderr,
        )
        failed = True
    elif args.expect is None and len(lanes) < 2:
        print("at least two lanes are needed to compare", file=sys.stderr)
        return 2
    differences, cases, files = compare(lanes)
    for block in differences:
        print("\n".join(block))
    if differences:
        print(f"FAIL {len(differences)} differences across {len(lanes)} lanes")
        return 1
    if failed:
        return 1
    print(f"OK {len(lanes)} lanes identical ({cases} cases, {files} files hashed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
