"""Scoring functions for the Evidence Atlas benchmark. Pure and deterministic."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$")


def normalize(text: str) -> str:
    """NFKC, collapse all whitespace, keep case."""
    return " ".join(unicodedata.normalize("NFKC", text).split())


def recall(expected: Sequence[str], text: str) -> tuple[int, int]:
    """Return (expected strings found in text, expected strings)."""
    haystack = normalize(text)
    found = sum(1 for item in expected if normalize(item) in haystack)
    return found, len(expected)


def boilerplate_leaks(boilerplate: Sequence[str], text: str) -> list[str]:
    """Labeled boilerplate strings that appear in the output, sorted."""
    haystack = normalize(text)
    return sorted({item for item in boilerplate if normalize(item) in haystack})


def clean_units(units: Sequence[str], boilerplate: Sequence[str]) -> tuple[int, int]:
    """Return (units free of labeled boilerplate, all units)."""
    needles = [normalize(item) for item in boilerplate]
    clean = 0
    for unit in units:
        text = normalize(unit)
        if not any(needle in text for needle in needles):
            clean += 1
    return clean, len(units)


def ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def mean(values: Sequence[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return round(sum(present) / len(present), 4)


def evidence_units(evidence: dict) -> list[str]:
    """Block texts in document order from an evidence.json document."""
    return [
        block["text"]
        for source in evidence.get("sources", [])
        for block in source["blocks"]
    ]


Cell = tuple[int, int, int, int, bool, str]


def table_cells(evidence: dict) -> list[list[Cell]]:
    """Table cells grouped by table in order of first appearance."""
    tables: dict[int, list[Cell]] = {}
    for source in evidence.get("sources", []):
        for block in source["blocks"]:
            if block.get("type") != "table_cell":
                continue
            spans = block["spans"]
            cell = (
                spans["row"],
                spans["col"],
                spans["rowspan"],
                spans["colspan"],
                bool(spans["header"]),
                block["text"],
            )
            tables.setdefault(block["table_id"], []).append(cell)
    return list(tables.values())


def score_tables(
    expected: Sequence[Sequence[Cell]], actual: Sequence[Sequence[Cell]]
) -> dict:
    """Compare golden tables with captured tables by order."""
    exact = 0
    matched = 0
    for index, golden in enumerate(expected):
        golden_cells = [tuple(cell) for cell in golden]
        if index >= len(actual):
            continue
        found = [tuple(cell) for cell in actual[index]]
        if found == golden_cells:
            exact += 1
        matched += sum((Counter(golden_cells) & Counter(found)).values())
    return {
        "tables_expected": len(expected),
        "tables_exact": exact,
        "cells_expected": sum(len(table) for table in expected),
        "cells_matched": matched,
    }


def markdown_units(markdown: str) -> list[str]:
    """Non-blank lines, without table separator rows."""
    units = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped and not TABLE_SEPARATOR.match(stripped):
            units.append(stripped)
    return units


def count_tokens(text: str, encoder) -> int | None:
    if encoder is None:
        return None
    return len(encoder.encode(text))
