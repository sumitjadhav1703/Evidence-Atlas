"""M4 benchmark scoring functions, tested with synthetic labels."""

from __future__ import annotations

import pytest
from _tools import load_bench


@pytest.fixture(scope="module")
def s():
    return load_bench("scoring")


def test_normalize_collapses_whitespace_and_unicode_forms(s):
    assert s.normalize("  A\u00a0b\n\tc  ") == "A b c"
    assert s.normalize("\ufb01sh") == "fish"
    assert s.normalize("Case") == "Case"


def test_recall_counts_expected_strings_found_in_the_text(s):
    text = "First   claim here.\nSecond claim here. Third claim"
    assert s.recall(
        ["First claim here.", "Second claim here.", "Third claim"], text
    ) == (3, 3)
    assert s.recall(["First claim here.", "Missing claim"], text) == (1, 2)
    assert s.recall(["missing"], "") == (0, 1)
    assert s.recall([], text) == (0, 0)


def test_recall_is_case_sensitive(s):
    assert s.recall(["Alpha"], "alpha") == (0, 1)


def test_boilerplate_leaks_lists_the_labeled_strings_present(s):
    text = "Body text. Subscribe now! Footer line"
    assert s.boilerplate_leaks(
        ["Subscribe now!", "Cookie banner", "Footer line"], text
    ) == [
        "Footer line",
        "Subscribe now!",
    ]
    assert s.boilerplate_leaks([], text) == []


def test_clean_unit_share_counts_units_free_of_boilerplate(s):
    units = [
        "Real paragraph.",
        "Home | About",
        "Another real paragraph.",
        "Footer text here",
    ]
    assert s.clean_units(units, ["Home | About", "Footer text"]) == (2, 4)
    assert s.clean_units([], ["x"]) == (0, 0)
    assert s.clean_units(units, []) == (4, 4)


def test_ratio_returns_none_for_an_empty_denominator(s):
    assert s.ratio(3, 4) == 0.75
    assert s.ratio(0, 0) is None
    assert s.ratio(1, 3) == 0.3333


def evidence(blocks):
    return {"sources": [{"blocks": blocks}]}


def cell(table, row, col, text, rowspan=1, colspan=1, header=False, block="B1"):
    return {
        "id": block,
        "type": "table_cell",
        "text": text,
        "table_id": table,
        "spans": {
            "row": row,
            "col": col,
            "rowspan": rowspan,
            "colspan": colspan,
            "header": header,
        },
    }


def test_evidence_units_returns_block_texts_in_order(s):
    blocks = [
        {"id": "B1", "type": "heading", "text": "Title"},
        {"id": "B2", "type": "paragraph", "text": "Body"},
    ]
    assert s.evidence_units(evidence(blocks)) == ["Title", "Body"]
    assert s.evidence_units({"sources": []}) == []


def test_table_cells_groups_cells_by_table_in_block_order(s):
    blocks = [
        cell(1, 1, 1, "Station", rowspan=2, header=True),
        cell(1, 1, 2, "Readings", colspan=2, header=True),
        {"id": "B3", "type": "paragraph", "text": "between"},
        cell(2, 1, 1, "Other"),
    ]
    tables = s.table_cells(evidence(blocks))
    assert tables == [
        [(1, 1, 2, 1, True, "Station"), (1, 2, 1, 2, True, "Readings")],
        [(1, 1, 1, 1, False, "Other")],
    ]


def test_score_tables_reports_exact_tables_and_cell_matches(s):
    expected = [
        [(1, 1, 1, 1, True, "A"), (1, 2, 1, 1, True, "B")],
        [(1, 1, 1, 1, False, "C")],
    ]
    perfect = s.score_tables(expected, [list(table) for table in expected])
    assert perfect == {
        "tables_expected": 2,
        "tables_exact": 2,
        "tables_extra": 0,
        "cells_expected": 3,
        "cells_matched": 3,
    }
    wrong_span = [
        [(1, 1, 1, 2, True, "A"), (1, 2, 1, 1, True, "B")],
        [(1, 1, 1, 1, False, "C")],
    ]
    partial = s.score_tables(expected, wrong_span)
    assert partial["tables_exact"] == 1 and partial["cells_matched"] == 2
    missing = s.score_tables(expected, [expected[0]])
    assert missing["tables_exact"] == 1 and missing["cells_matched"] == 2
    assert s.score_tables([], []) == {
        "tables_expected": 0,
        "tables_exact": 0,
        "tables_extra": 0,
        "cells_expected": 0,
        "cells_matched": 0,
    }


def test_markdown_units_skip_blank_lines_and_table_separators(s):
    markdown = (
        "# Title\n\nParagraph one.\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\n- item\n"
    )
    assert s.markdown_units(markdown) == [
        "# Title",
        "Paragraph one.",
        "| a | b |",
        "| 1 | 2 |",
        "- item",
    ]
    assert s.markdown_units("") == []


def test_mean_ignores_none_and_rounds(s):
    assert s.mean([1.0, None, 0.5]) == 0.75
    assert s.mean([None]) is None
    assert s.mean([]) is None
    assert s.mean([1, 0, 0]) == 0.3333


def test_count_tokens_uses_the_encoder_and_reports_none_without_one(s):
    class Encoder:
        def encode(self, text, **_options):
            return text.split()

    assert s.count_tokens("one two three", Encoder()) == 3
    assert s.count_tokens("one two three", None) is None
